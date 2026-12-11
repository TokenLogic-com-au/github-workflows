#!/usr/bin/env python3
"""Lists events the diff renderer could not decode, from the CI-generated diff report.

`undecoded_events.py REPORT [BOOK_ROOT]` prints one `emitter|topic0|topics|fix` row per distinct
(emitter, topic0, chain). The chain id comes from the `# Payload report: <Pool>_...` heading's
pool prefix, read as CHAIN_ID from BOOK_ROOT/src/ts/<Pool>.ts; without it the fix is empty.
"""
import os
import re
import sys

PAYLOAD_HEADING = "# Payload report:"
EMITTER_RE = re.compile(r"^#{2,4}\s+(0x[0-9a-fA-F]{40})(?:\s|$)")
ROW_RE = re.compile(r"^\|\s*\d+\s*\|\s*topics: (`0x[0-9a-fA-F]{64}`(?:, `0x[0-9a-fA-F]{64}`)*), data: `0x[0-9a-fA-F]*(?:\.\.\.)?`\s*\|\s*$")
POOL_RE = re.compile(r"^[A-Za-z0-9]+$")
CHAIN_ID_RE = re.compile(r"^export const CHAIN_ID = (\d+);", re.MULTILINE)
FIX = "npx tsx scripts/add-events.ts {chain} {emitter}"


def chain_id(payload_name, book_root):
    """CHAIN_ID of the payload's pool library, or None."""
    pool = payload_name.split("_", 1)[0]
    if not book_root or not POOL_RE.match(pool):
        return None
    try:
        with open(os.path.join(book_root, "src", "ts", pool + ".ts"), encoding="utf-8") as f:
            m = CHAIN_ID_RE.search(f.read())
    except OSError:
        return None
    return m.group(1) if m else None


def undecoded_rows(report_text, book_root=None):
    seen = {}
    chain = emitter = None
    for line in report_text.splitlines():
        if line.startswith(PAYLOAD_HEADING):
            chain = chain_id(line[len(PAYLOAD_HEADING):].strip(), book_root)
            emitter = None
        elif line.startswith("#"):
            m = EMITTER_RE.match(line)
            emitter = m.group(1).lower() if m else None
        elif emitter and (m := ROW_RE.match(line)):
            topics = re.findall(r"0x[0-9a-fA-F]{64}", m.group(1))
            key = (emitter, topics[0].lower(), chain)
            seen.setdefault(key, len(topics))
    return [
        f"{emitter}|{topic0}|{count}|{FIX.format(chain=chain, emitter=emitter) if chain else ''}"
        for (emitter, topic0, chain), count in seen.items()
    ]


def main(argv):
    if len(argv) not in (2, 3):
        sys.stderr.write("usage: undecoded_events.py REPORT [BOOK_ROOT]\n")
        return 2
    with open(argv[1], encoding="utf-8", errors="replace") as f:
        text = f.read()
    for row in undecoded_rows(text, argv[2] if len(argv) == 3 else None):
        print(row)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
