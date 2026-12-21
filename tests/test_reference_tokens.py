#!/usr/bin/env python3
"""planning-board #406 IF-reference probe: a ticket reference (IF-123) is one
token matched whole; its letter part is not dropped as the stop word "if" and
its number alone is not evidence (PR-123, "if 123 rows")."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import dekc_rank  # noqa: E402

PAGES = {
    "if-ref": ("Payment retry rollout for IF-123", "IF-123 raises the payment gateway retry timeout from 5 to 15 seconds."),
    "if-word": ("Gateway fallback rule", "Retry the payment gateway call if it times out, and stop if it fails three times."),
    "if-substr": ("Notify verified users of config diff", "Notify verified users when the configuration diff is ready. Specify the identifier."),
    "if-near-id": ("Refund export IF-1234", "IF-1234 adds a nightly refund export. It does not touch payment retries."),
    "other-ref": ("Docs fix PR-123", "PR-123 fixes a typo in the README."),
    "if-split": ("Batch row check", "Reject the batch if 123 rows or more fail validation."),
}


class ReferenceTokenUnit(unittest.TestCase):
    def test_reference_is_one_token(self):
        self.assertEqual(dekc_rank.tokenize("IF-123"), ["if-123"])
        self.assertNotIn("123", dekc_rank.tokenize("What does IF-123 change?"))
        self.assertNotIn("if-123", dekc_rank.tokenize("IF-1234 and PR-123"))
        self.assertIn("orders_daily", dekc_rank.tokenize("orders_daily"))  # identifiers unchanged


class ReferenceSearch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / "knowledge"
        shutil.copytree(REPO / "sample-knowledge", self.d)
        (self.d / "tables").mkdir(exist_ok=True)
        for pid, (t, b) in PAGES.items():
            (self.d / "tables" / f"{pid}.md").write_text(
                f"---\ntype: Table\ntitle: {t}\ndescription: {t}\ntimestamp: \"2026-08-03T19:00:00Z\"\n"
                f"verified:\n  - by: okf-migrate/0.3\n    at: \"2026-08-03T19:00:00Z\"\n---\n\n# {t}\n\n{b}\n")

    def ids(self, q, rank="terms"):
        p = subprocess.run([sys.executable, str(REPO / "scripts/dekc_search.py"), q, "--bundle", str(self.d),
                            "--limit", "8", "--json", "--rebuild", "--rank", rank],
                           capture_output=True, text=True, check=True)
        j = json.loads(p.stdout)
        return [Path(r["path"]).stem for r in j.get("hits", j.get("results", []))]

    def test_reference_found_first_and_matched_whole(self):
        # terms (default) ANDs every word, so the natural-language question
        # ("change" is on no page) runs under bm25 only.
        for rank, qs in (("terms", ("IF-123", "IF-123 payment retry timeout")),
                         ("bm25", ("IF-123", "What does IF-123 change?", "IF-123 payment retry timeout"))):
            for q in qs:
                got = self.ids(q, rank)
                self.assertTrue(got and got[0] == "if-ref", (rank, q, got))
        for rank in ("terms", "bm25"):
            got = self.ids("IF-123", rank)
            for bad in ("other-ref", "if-split", "if-near-id", "if-word", "if-substr"):
                self.assertNotIn(bad, got, rank)

    def test_plain_if_and_absent_reference_return_nothing(self):
        for rank in ("terms", "bm25"):
            self.assertEqual(self.ids("if", rank), [], rank)
            self.assertEqual(self.ids("IF-999", rank), [], rank)


if __name__ == "__main__":
    unittest.main()
