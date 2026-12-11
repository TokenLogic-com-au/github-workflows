import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_summary_comment as rsc

REPO = "TokenLogic-com-au/example-proposals"
SHA = "abc123"


class RenderTests(unittest.TestCase):
    def test_all_pass_shows_all_checkmarks_no_tables(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "https://x/pull/1#issuecomment-1", False, REPO, SHA)
        self.assertEqual(out.count("✅"), 5)
        self.assertNotIn("❌", out)
        self.assertNotIn("[!CAUTION]", out)

    def test_advisory_success_with_issues_shows_warning_icon(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "https://x", True, REPO, SHA)
        self.assertIn("⚠️ **advisory**", out)
        self.assertNotIn("✅ **advisory**", out)

    def test_advisory_success_without_issues_shows_checkmark(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "https://x", False, REPO, SHA)
        self.assertIn("✅ **advisory**", out)

    def test_address_book_findings_render_table_with_blob_link_as_warning(self):
        # address-book job always succeeds now; findings are non-blocking warnings.
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {"address-book": "src/x/Foo.sol|12|warning|raw address 0xabc not in the address book"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("⚠️ **address-book**", out)
        self.assertNotIn("❌ **address-book**", out)
        self.assertIn("[!WARNING]", out)
        self.assertIn("address-book: warnings", out)
        self.assertNotIn("address-book failed", out)
        self.assertIn("| File:Line | Issue |", out)
        self.assertIn(f"https://github.com/{REPO}/blob/{SHA}/src/x/Foo.sol#L12", out)
        self.assertIn("Foo.sol:12", out)

    def test_notice_only_address_book_is_not_a_warning_and_renders_distinctly(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {"address-book": "src/x/Foo.sol|12|notice|0x8B56\u20266a57: USDG underlying, not in the address book yet"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("\u2705 **address-book**", out)
        self.assertNotIn("\u26a0\ufe0f **address-book**", out)
        self.assertNotIn("[!WARNING]", out)
        self.assertNotIn("address-book: warnings", out)
        self.assertIn("[!NOTE]", out)
        self.assertIn("address-book: notices", out)
        self.assertIn("USDG underlying, not in the address book yet", out)
        self.assertIn("Foo.sol:12", out)

    def test_mixed_notice_and_warning_rows_render_in_separate_tables(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {
            "address-book": (
                "src/x/Foo.sol|12|notice|0x8B56\u20266a57: USDG underlying, not in the address book yet\n"
                "src/x/Bar.sol|34|warning|raw address 0xdef not in the address book"
            )
        }
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("\u26a0\ufe0f **address-book**", out)
        warn_at = out.index("address-book: warnings")
        note_at = out.index("address-book: notices")
        self.assertLess(out.index("Bar.sol:34"), note_at)
        self.assertGreater(out.index("Bar.sol:34"), warn_at)
        self.assertGreater(out.index("Foo.sol:12"), note_at)
        self.assertEqual(out.count("Foo.sol:12"), 1)
        self.assertEqual(out.count("Bar.sol:34"), 1)

    def test_address_book_two_findings_render_two_rows(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {
            "address-book": (
                "src/x/Foo.sol|12|warning|raw address 0xabc not in the address book\n"
                "src/x/Bar.sol|34|warning|raw address 0xdef not in the address book"
            )
        }
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertEqual(out.count("Foo.sol:12"), 1)
        self.assertEqual(out.count("Bar.sol:34"), 1)
        self.assertEqual(out.count("\n| ["), 2)

    def test_undecoded_events_render_warning_table_with_fix_and_delegatecall_note(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        em, t0 = "0x" + "ab" * 20, "0x" + "cd" * 32
        details = {"undecoded-events": f"{em}|{t0}|2|npx tsx scripts/add-events.ts 1 {em}\n{em}|{t0}|1|"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("\u26a0\ufe0f **undecoded-events**", out)
        self.assertIn("undecoded-events: warnings", out)
        self.assertIn(f"| `{em}` | `{t0}` | 2 | `npx tsx scripts/add-events.ts 1 {em}` |", out)
        self.assertIn(f"| `{em}` | `{t0}` | 1 | \u2014 |", out)
        self.assertIn("show the executor as emitter", out)

    def test_undecoded_events_cap_marker_and_parser_error_render(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        em, t0 = "0x" + "ab" * 20, "0x" + "cd" * 32
        out = rsc.render(results, {"undecoded-events": f"{em}|{t0}|2|\n+7 more"}, "100", "100", "", False, REPO, SHA)
        self.assertTrue(out.split("\n| `0x")[-1].endswith("\n\n+7 more\n\n" + rsc.DELEGATECALL_NOTE))
        out = rsc.render(results, {"undecoded-events": "error: undecoded-events parser failed"}, "100", "100", "", False, REPO, SHA)
        self.assertIn("\u26a0\ufe0f **undecoded-events**", out)
        self.assertNotIn("\u2705 **undecoded-events**", out)
        self.assertIn("error: undecoded-events parser failed", out)

    def test_no_undecoded_events_shows_checkmark_and_no_section(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA)
        self.assertIn("\u2705 **undecoded-events**", out)
        self.assertNotIn("undecoded-events: warnings", out)

    def test_spelling_findings_render_table_with_word_bold_and_context_as_warning(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {"spelling": "src/x.md|9|liqudity|liquidity|for DEX liqudity on Aave"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("⚠️ **spelling**", out)
        self.assertNotIn("❌ **spelling**", out)
        self.assertIn("[!WARNING]", out)
        self.assertIn("spelling: warnings", out)
        self.assertNotIn("spelling failed", out)
        self.assertIn("| File:Line | Word | Suggestion | Context |", out)
        self.assertIn("**liqudity**", out)
        self.assertIn("liquidity", out)
        self.assertIn(f"https://github.com/{REPO}/blob/{SHA}/src/x.md#L9", out)

    def test_spelling_two_findings_render_two_rows(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {
            "spelling": (
                "src/x.md|9|liqudity|liquidity|for DEX liqudity on Aave\n"
                "src/y.md|3|recieve|receive|will recieve funds"
            )
        }
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("**liqudity**", out)
        self.assertIn("**recieve**", out)
        self.assertEqual(out.count("\n| ["), 2)

    def test_spelling_missing_suggestion_shows_dash(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {"spelling": "src/x.md|10|allownace||some allownace text"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("—", out)

    def test_address_book_and_spelling_findings_do_not_fail_overall_result(self):
        # Both jobs report "success" (they exit 0 even with findings) --
        # the summary must never show ❌ for them, only ⚠️.
        results = {k: "success" for k in rsc.CHECK_ORDER}
        details = {
            "address-book": "src/x/Foo.sol|12|warning|raw address 0xabc not in the address book",
            "spelling": "src/x.md|9|liqudity|liquidity|for DEX liqudity on Aave",
        }
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertNotIn("❌", out)
        self.assertIn("⚠️ **address-book**", out)
        self.assertIn("⚠️ **spelling**", out)

    def test_coverage_failure_still_renders_red_and_fails(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        out = rsc.render(results, {"coverage": "src/x/Foo.sol|1|20"}, "83", "100", "", False, REPO, SHA)
        self.assertIn("❌ **coverage**", out)
        self.assertIn("🔴", out)
        self.assertIn("[!CAUTION]", out)

    def test_address_book_job_error_shows_failure_not_warning(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "address-book": "failure"}
        details = {"address-book": "address book not found"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertIn("❌ **address-book**", out)
        self.assertNotIn("⚠️ **address-book**", out)
        self.assertIn("[!CAUTION]", out)
        self.assertIn("address-book failed", out)

    def test_spelling_job_error_with_no_details_shows_failure(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "spelling": "failure"}
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA)
        self.assertIn("❌ **spelling**", out)
        self.assertNotIn("⚠️ **spelling**", out)
        self.assertIn("[!CAUTION]", out)
        self.assertIn("spelling failed", out)
        self.assertIn("(no details captured)", out)

    def test_address_book_cancelled_shows_failure_icon(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "address-book": "cancelled"}
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA)
        self.assertIn("❌ **address-book**", out)

    def test_spelling_skipped_shows_failure_icon(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "spelling": "skipped"}
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA)
        self.assertIn("❌ **spelling**", out)

    def test_coverage_failure_shows_measured_vs_required(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        out = rsc.render(results, {"coverage": "src/x/Foo.sol|1|20"}, "83", "100", "", False, REPO, SHA)
        self.assertIn("83% measured", out)
        self.assertIn("100% required", out)
        self.assertIn(f"[Foo.sol](https://github.com/{REPO}/blob/{SHA}/src/x/Foo.sol#L20): 20 (1 line)", out)

    def test_coverage_renders_one_line_per_file_with_its_ranges(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        details = {"coverage": "src/x/Bar.sol|3|5-7\nsrc/x/Foo.sol|21|63-104,110,+2 more"}
        out = rsc.render(results, details, "83", "100", "", False, REPO, SHA, coverage_tests="4 0 4")
        self.assertIn("> 🔴 uncovered lines:", out)
        self.assertIn(f"[Bar.sol](https://github.com/{REPO}/blob/{SHA}/src/x/Bar.sol#L5): 5-7 (3 lines)", out)
        self.assertIn(f"[Foo.sol](https://github.com/{REPO}/blob/{SHA}/src/x/Foo.sol#L63): 63-104,110,+2 more (21 lines)", out)
        self.assertNotIn("skipped", out)

    def test_coverage_link_path_cannot_close_the_link_or_mention(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        details = {"coverage": "src/dir) @reviewer [x](https://evil.example/)/Foo.sol|1|20"}
        out = rsc.render(results, details, "83", "100", "", False, REPO, SHA)
        self.assertIn(
            f"(https://github.com/{REPO}/blob/{SHA}/src/dir%29%20%40reviewer%20%5Bx%5D%28https%3A//evil.example/%29/Foo.sol#L20)",
            out)
        self.assertNotIn("@reviewer", out)
        self.assertNotIn("](https://evil.example", out)

    def test_coverage_row_with_a_pipe_in_the_path_keeps_count_and_ranges(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        out = rsc.render(results, {"coverage": "src/a|b.sol|1|20"}, "83", "100", "", False, REPO, SHA)
        self.assertIn(f"/src/a%7Cb.sol#L20): 20 (1 line)", out)

    def test_coverage_row_not_in_the_awk_format_is_dropped(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        for row in ("src/x/Foo.sol|1|x)", "src/x/Foo.sol|1)|20", "src/x/Foo.sol|1|20,<b>"):
            with self.subTest(row=row):
                out = rsc.render(results, {"coverage": row}, "83", "100", "", False, REPO, SHA)
                self.assertNotIn("Foo.sol", out)

    def test_coverage_labels_keep_only_file_name_characters_across_rows(self):
        """Two crafted basenames on adjacent rows must not combine into HTML, a link or code."""
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        details = {"coverage": 'src/A<a href="https:&sol;&sol;evil.example&sol;a.sol|1|20\n'
                               'src/B">click.sol|1|30\nsrc/`C\\.sol|1|40\nsrc/@reviewer.sol|1|50'}
        out = rsc.render(results, details, "83", "100", "", False, REPO, SHA)
        labels = re.findall(r"🔴   \[([^\]]*)\]\(", out)
        self.assertEqual(len(labels), 4)
        for label in labels:
            self.assertRegex(label, r"^[A-Za-z0-9._-]+$")
        for bad in ("<", ">", '"', "`", "\\", "@", "&"):
            self.assertNotIn(bad, "".join(labels))
        self.assertNotIn("evil.example/", out)

    def test_coverage_with_every_test_skipped_says_so_instead_of_listing_lines(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        details = {"coverage": "src/x/Foo.sol|20|63-104"}
        out = rsc.render(results, details, "0", "100", "", False, REPO, SHA, coverage_tests="0 3 3")
        self.assertIn("0% measured, 100% required. All 3 tests were skipped (vm.skip), so no test ran the payload.", out)
        self.assertNotIn("uncovered lines", out)

    def test_coverage_with_some_tests_skipped_counts_them(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        out = rsc.render(results, {"coverage": "src/x/Foo.sol|1|20"}, "83", "100", "", False, REPO, SHA,
                         coverage_tests="2 1 3")
        self.assertIn("83% measured, 100% required (1 of 3 tests skipped)", out)
        self.assertIn("Foo.sol", out)

    def test_coverage_main_reads_the_tests_tally_from_the_payload(self):
        import io
        import json
        from contextlib import redirect_stdout
        from unittest import mock

        payload = {"results": {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"},
                   "details": {"coverage": ""}, "coverage_pct": "0", "coverage_min": "100",
                   "coverage_tests": "0 1 1", "repo": REPO, "head_sha": SHA}
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), redirect_stdout(io.StringIO()) as out:
            rsc.main()
        self.assertIn("All 1 test was skipped (vm.skip)", out.getvalue())

    def test_advisory_link_included_when_present(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "https://github.com/x/y/pull/1#issuecomment-99", False, REPO, SHA)
        self.assertIn("https://github.com/x/y/pull/1#issuecomment-99", out)

    def test_details_are_sanitized(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "address-book": "failure"}
        details = {"address-book": "src/x.sol|3|warning|<script>alert(1)</script> not in book"}
        out = rsc.render(results, details, "100", "100", "", False, REPO, SHA)
        self.assertNotIn("<script>", out)

    def test_missing_details_does_not_crash(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "coverage": "failure"}
        out = rsc.render(results, {}, "", "", "", False, REPO, SHA)
        self.assertIn("[!CAUTION]", out)

    def test_upstream_pr_line_appended_when_present(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        line = "Upstream PR: [open a prefilled PR on aave-dao/aave-proposals-v3](https://github.com/x)"
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA, upstream_pr_line=line)
        self.assertIn(line, out)

    def test_no_upstream_pr_line_when_absent(self):
        results = {k: "success" for k in rsc.CHECK_ORDER}
        out = rsc.render(results, {}, "100", "100", "", False, REPO, SHA, upstream_pr_line="")
        self.assertNotIn("Upstream PR", out)

    def test_no_repo_or_sha_falls_back_to_plain_filename(self):
        results = {**{k: "success" for k in rsc.CHECK_ORDER}, "address-book": "failure"}
        details = {"address-book": "src/x.sol|3|warning|not in book"}
        out = rsc.render(results, details, "100", "100", "", False, "", "")
        self.assertIn("src/x.sol", out)
        self.assertNotIn("https://github.com", out)


if __name__ == "__main__":
    unittest.main()
