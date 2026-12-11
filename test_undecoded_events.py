import os
import tempfile
import unittest

import undecoded_events as ue

EMITTER = "0x8145eddDf43f50276641b55bd3AD95944510021E"
EMITTER_LC = EMITTER.lower()
OTHER = "0xa97684ead0e402dC232d5A977953DF7ECBaB3CDb"
T1 = "0x" + "11" * 32
T2 = "0x" + "22" * 32
T3 = "0x" + "33" * 32
DATA = "0x" + "00" * 32

REPORT = f"""# Payload report: AaveV3Arbitrum_Foo_20260101_before_AaveV3Arbitrum_Foo_20260101_after

## Event logs

#### {EMITTER} (AaveV3Arbitrum.POOL_CONFIGURATOR)

| index | event |
| --- | --- |
| 1 | Paused() |
| 2 | topics: `{T1}`, `{T2}`, data: `{DATA}` |
| 3 | topics: , data: `0x` |
| 5 | topics: `{T3}`, data: `0x{"00" * 32}...` |

#### {EMITTER_LC}

| index | event |
| --- | --- |
| 9 | topics: `{T1}`, data: `0x` |

#### {OTHER}

| index | event |
| --- | --- |
| 4 | topics: `{T2}`, data: `0x` |
"""
FIX = "npx tsx scripts/add-events.ts 42161 "


class UndecodedRowsTests(unittest.TestCase):
    def setUp(self):
        self.book = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.book.name, "src", "ts"))
        with open(os.path.join(self.book.name, "src", "ts", "AaveV3Arbitrum.ts"), "w") as f:
            f.write("export const CHAIN_ID = 42161;\n")
        self.addCleanup(self.book.cleanup)

    def test_decoded_and_empty_topic_rows_skipped_and_duplicates_collapsed(self):
        self.assertEqual(
            ue.undecoded_rows(REPORT, self.book.name),
            [
                f"{EMITTER_LC}|{T1}|2|{FIX}{EMITTER_LC}",
                f"{EMITTER_LC}|{T3}|1|{FIX}{EMITTER_LC}",
                f"{OTHER.lower()}|{T2}|1|{FIX}{OTHER.lower()}",
            ],
        )

    def test_unknown_chain_leaves_the_fix_empty(self):
        self.assertEqual(
            ue.undecoded_rows(REPORT),
            [f"{EMITTER_LC}|{T1}|2|", f"{EMITTER_LC}|{T3}|1|", f"{OTHER.lower()}|{T2}|1|"],
        )

    def test_same_emitter_and_topic_on_two_chains_stays_two_rows(self):
        with open(os.path.join(self.book.name, "src", "ts", "AaveV3Base.ts"), "w") as f:
            f.write("export const CHAIN_ID = 8453;\n")
        body = REPORT.split("\n", 1)[1]
        two = REPORT + "\n# Payload report: AaveV3Base_Bar_1_before_x\n" + body
        rows = ue.undecoded_rows(two, self.book.name)
        self.assertEqual(len(rows), 6)
        self.assertEqual(sum("scripts/add-events.ts 8453 " in r for r in rows), 3)

    def test_row_outside_an_emitter_section_is_ignored(self):
        text = f"# Payload report: AaveV3Arbitrum_X\n\n#### rsETH\n\n| 2 | topics: `{T1}`, data: `0x` |\n"
        self.assertEqual(ue.undecoded_rows(text, self.book.name), [])


if __name__ == "__main__":
    unittest.main()
