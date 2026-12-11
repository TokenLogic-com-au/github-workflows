#!/usr/bin/env python3
"""Builds the proposal-checks summary comment; never fails, so it still posts when upstream jobs errored."""
import re
import sys
from urllib.parse import quote

from sanitize import sanitize_markdown

CHECK_ORDER = ["address-book", "spelling", "undecoded-events", "coverage", "advisory"]
BLOCKING = {"coverage"}
WARNING = {"address-book", "spelling", "undecoded-events"}


def _icon(name: str, result: str, has_findings: bool, advisory_has_issues: bool) -> str:
    if name == "advisory":
        if result != "success":
            return "❌"
        return "⚠️" if advisory_has_issues else "✅"
    if name in WARNING:
        if result != "success":
            return "❌"
        return "⚠️" if has_findings else "✅"
    return "✅" if result == "success" else "❌"


def _blob_link(repo: str, head_sha: str, file: str, line: str) -> str:
    if not repo or not head_sha or not file:
        return file or "?"
    short = file.rsplit("/", 1)[-1]
    url = f"https://github.com/{repo}/blob/{head_sha}/{file}#L{line}"
    return f"[{short}:{line}]({url})"


ADDRESS_BOOK_NOTICE = "notice"


def _address_book_rows(raw_detail: str):
    """(kind, file, line, message) for each `file|line|kind|message` row;
    kind is "warning" or ADDRESS_BOOK_NOTICE."""
    rows = []
    for line in raw_detail.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            file, ln, kind, msg = parts
            rows.append((kind, file, ln, msg))
    return rows


def _address_book_kind_detail(raw_detail: str, notice: bool) -> str:
    return "\n".join(
        f"{file}|{ln}|{kind}|{msg}"
        for kind, file, ln, msg in _address_book_rows(raw_detail)
        if (kind == ADDRESS_BOOK_NOTICE) == notice
    )


def _render_address_book_table(raw_detail: str, repo: str, head_sha: str) -> str:
    rows = []
    for _kind, file, ln, msg in _address_book_rows(raw_detail):
        link = _blob_link(repo, head_sha, file, ln)
        rows.append(f"| {link} | {sanitize_markdown(msg, 200)} |")
    if not rows:
        return "(no details captured)"
    return "| File:Line | Issue |\n|---|---|\n" + "\n".join(rows)


def _render_spelling_table(raw_detail: str, repo: str, head_sha: str) -> str:
    rows = []
    for line in raw_detail.splitlines():
        if not line.strip():
            continue
        parts = line.split("|", 4)
        if len(parts) != 5:
            continue
        file, ln, word, sugg, context = parts
        link = _blob_link(repo, head_sha, file, ln)
        sugg = sugg or "—"
        marked_context = context.replace(word, f"**{word}**") if word else context
        rows.append(
            f"| {link} | **{sanitize_markdown(word, 60)}** | {sanitize_markdown(sugg, 60)} | "
            f"{sanitize_markdown(marked_context, 80)} |"
        )
    if not rows:
        return "(no details captured)"
    return "| File:Line | Word | Suggestion | Context |\n|---|---|---|---|\n" + "\n".join(rows)


DELEGATECALL_NOTE = (
    "Events emitted through delegatecall show the executor as emitter, so add the payload or implementation ABI instead."
)


def _render_undecoded_events_table(raw_detail: str) -> str:
    rows = []
    tail = []
    for line in raw_detail.splitlines():
        if line.startswith("error: "):
            return sanitize_markdown(line, 200)
        if re.fullmatch(r"\+\d+ more", line):
            tail = ["", line]
            continue
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        emitter, topic0, topics, fix = parts
        fix_cell = f"`{sanitize_markdown(fix, 120)}`" if fix else "—"
        rows.append(f"| `{sanitize_markdown(emitter, 42)}` | `{sanitize_markdown(topic0, 66)}` | {sanitize_markdown(topics, 3)} | {fix_cell} |")
    if not rows:
        return "(no details captured)"
    return "| Emitter | topic0 | Topics | Fix (aave-helpers-js) |\n|---|---|---|---|\n" + "\n".join(rows + tail)


# Coverage rows are repo content: keep only file-name characters and the shapes coverage.awk writes.
_LABEL_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._-]")
_RANGES_RE = re.compile(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*(?:,\+\d+ more)?")


def _coverage_tests(raw: str):
    """(passed, skipped, total) from the gate's "<passed> <skipped> <total>", or None."""
    parts = raw.split()
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def _coverage_body(raw_detail: str, pct: str, minimum: str, tests: str, repo: str, head_sha: str) -> list:
    """The coverage CAUTION lines: measured vs required, why when no test ran,
    then one line per file with its uncovered line ranges."""
    header = f"coverage: {pct or '?'}% measured, {minimum or '?'}% required"
    tally = _coverage_tests(tests)
    if tally and tally[2] and tally[0] == 0 and tally[1] == tally[2]:
        noun = "test was" if tally[2] == 1 else "tests were"
        return [f"{header}. All {tally[2]} {noun} skipped (vm.skip), so no test ran the payload."]
    if tally and tally[1]:
        header += f" ({tally[1]} of {tally[2]} tests skipped)"
    body = [header]
    # a path may hold "|", count and ranges never do: split from the right
    rows = [row.rsplit("|", 2) for row in raw_detail.splitlines() if row.strip()]
    rows = [r for r in rows if len(r) == 3 and r[1].isdigit() and _RANGES_RE.fullmatch(r[2])]
    if rows:
        body.append("uncovered lines:")
    for file, count, ranges in rows:
        first = ranges.split(",", 1)[0].split("-", 1)[0]
        short = _LABEL_UNSAFE_RE.sub("_", file.rsplit("/", 1)[-1])[:120] or "?"
        if repo and head_sha:
            url = f"https://github.com/{repo}/blob/{head_sha}/{quote(file, safe='/')}#L{first}"
            name = f"[{short}]({url})"
        else:
            name = short
        plural = "line" if count == "1" else "lines"
        body.append(f"  {name}: {ranges} ({count} {plural})")
    return body


def render(
    results: dict,
    details: dict,
    coverage_pct: str,
    coverage_min: str,
    advisory_url: str,
    advisory_has_issues: bool = False,
    repo: str = "",
    head_sha: str = "",
    upstream_pr_line: str = "",
    coverage_tests: str = "",
) -> str:
    lines = ["**Check summary**", ""]
    for name in CHECK_ORDER:
        result = results.get(name, "unknown")
        has_findings = bool(details.get(name, "").strip())
        if name == "address-book":
            has_findings = bool(_address_book_kind_detail(details.get(name, ""), notice=False))
        lines.append(f"- {_icon(name, result, has_findings, advisory_has_issues)} **{name}**")

    for name in CHECK_ORDER:
        result = results.get(name, "unknown")
        raw_detail = details.get(name, "").strip()
        if name == "coverage":
            if result == "success":
                continue
            lines.append("")
            body_lines = _coverage_body(raw_detail, coverage_pct, coverage_min, coverage_tests, repo, head_sha)
            block = "\n".join(f"> 🔴 {line}" for line in body_lines)
            lines.append(f"> [!CAUTION]\n> **{name} failed**\n{block}")
        elif name == "undecoded-events":
            if raw_detail:
                lines.append("")
                lines.append(
                    "> [!WARNING]\n> **undecoded-events: warnings**\n\n"
                    + _render_undecoded_events_table(raw_detail)
                    + "\n\n"
                    + DELEGATECALL_NOTE
                )
        elif name in ("address-book", "spelling"):
            table_fn = _render_address_book_table if name == "address-book" else _render_spelling_table
            if result != "success":
                lines.append("")
                table = table_fn(raw_detail, repo, head_sha) if raw_detail else "(no details captured)"
                lines.append(f"> [!CAUTION]\n> **{name} failed**\n\n" + table)
            elif name == "address-book":
                warnings = _address_book_kind_detail(raw_detail, notice=False)
                notices = _address_book_kind_detail(raw_detail, notice=True)
                if warnings:
                    lines.append("")
                    lines.append(f"> [!WARNING]\n> **{name}: warnings**\n\n" + table_fn(warnings, repo, head_sha))
                if notices:
                    lines.append("")
                    lines.append(f"> [!NOTE]\n> **{name}: notices**\n\n" + table_fn(notices, repo, head_sha))
            elif raw_detail:
                lines.append("")
                lines.append(f"> [!WARNING]\n> **{name}: warnings**\n\n" + table_fn(raw_detail, repo, head_sha))

    if results.get("advisory") and advisory_url:
        lines.append("")
        lines.append(f"Advisory comment (forum-vs-payload spec check): {advisory_url}")

    if upstream_pr_line:
        lines.append("")
        lines.append(upstream_pr_line)

    return "\n".join(lines)


def main():
    import json

    payload = json.load(sys.stdin)
    out = render(
        payload["results"],
        payload["details"],
        payload.get("coverage_pct", ""),
        payload.get("coverage_min", ""),
        payload.get("advisory_url", ""),
        payload.get("advisory_has_issues", False),
        payload.get("repo", ""),
        payload.get("head_sha", ""),
        payload.get("upstream_pr_line", ""),
        payload.get("coverage_tests", ""),
    )
    sys.stdout.write(out)


if __name__ == "__main__":
    main()
