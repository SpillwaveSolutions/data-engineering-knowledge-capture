#!/usr/bin/env python3
"""#406 lab score (L5): the BM25 ranker keeps main's preference for the page
named for a term (title and description weight) and ranks an identifier the
bundle holds whole above pages that only share its parts."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import dekc_rank  # noqa: E402


def note(title: str, body: str, description: str = "") -> tuple[dict, str]:
    fm = {"title": title}
    if description:
        fm["description"] = description
    return fm, body


class TitleWeight(unittest.TestCase):
    def test_page_named_for_term_beats_long_passing_mention(self):
        filler = " ".join(f"word{i}" for i in range(60))
        notes = {
            "/glossary/settlement.md": note("Settlement", "Final transfer of funds."),
            "/runbooks/ops.md": note("Nightly operations",
                                     f"{filler} settlement {filler} settlement check {filler}"),
        }
        got = [p for p, _ in dekc_rank.rank(notes, "settlement")]
        self.assertEqual(got[0], "/glossary/settlement.md", got)

    def test_description_counts_more_than_body(self):
        notes = {
            "/a.md": note("Alpha", "Unrelated body text here.", description="Holds refund ledger rows."),
            "/b.md": note("Beta", "Unrelated body text with refund once and more words to pad it."),
        }
        got = [p for p, _ in dekc_rank.rank(notes, "refund")]
        self.assertEqual(got[0], "/a.md", got)


class IntactIdentifier(unittest.TestCase):
    def notes(self):
        n = {"/tables/order_daily.md": note("order_daily", "Daily rollup table.")}
        for i in range(12):
            n[f"/misc/p{i}.md"] = note(f"Page {i}", "Each order ships daily from the warehouse; order daily totals.")
        return n

    def test_whole_identifier_ranks_first(self):
        got = [p for p, _ in dekc_rank.rank(self.notes(), "order_daily")]
        self.assertEqual(got[0], "/tables/order_daily.md", got)

    def test_parts_dropped_only_when_identifier_present(self):
        order, daily = dekc_rank.stem("order"), dekc_rank.stem("daily")
        df = {"order_daily": 1, order: 13, daily: 13}
        self.assertEqual(dekc_rank.query_terms("order_daily", df), ["order_daily"])
        df2 = {order: 13, daily: 13}
        self.assertEqual(dekc_rank.query_terms("order_daily", df2), [order, daily])


if __name__ == "__main__":
    unittest.main()
