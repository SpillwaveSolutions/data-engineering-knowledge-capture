#!/usr/bin/env python3
"""Retrieval ladder: index → rg → scan. Scores and pack graphs stay identical."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from dekc_common import find_rg  # noqa: E402
from dekc_doctor import doctor  # noqa: E402
from dekc_index import drop_index, refresh, status  # noqa: E402
from dekc_pack import pack  # noqa: E402
from dekc_search import candidate_files, search  # noqa: E402

FAKE_RG = ROOT / "tests/fixtures/fake_rg.py"
SAMPLE = ROOT / "sample-knowledge"


class TestRipgrepAccelerator(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.get("DEKC_RG_PATH")
        FAKE_RG.chmod(0o755)
        os.environ["DEKC_RG_PATH"] = str(FAKE_RG)

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("DEKC_RG_PATH", None)
        else:
            os.environ["DEKC_RG_PATH"] = self._saved

    def test_find_rg_honors_env(self):
        self.assertEqual(Path(find_rg()).resolve(), FAKE_RG.resolve())

    def test_search_rg_matches_scan_ranking(self):
        scan, scan_engine = search(SAMPLE, "revenue", limit=10, use_rg=False, use_index=False, rank="terms")
        accel, accel_engine = search(SAMPLE, "revenue", limit=10, use_rg=True, use_index=False, rank="terms")
        self.assertGreaterEqual(len(scan), 1)
        self.assertEqual([h["path"] for h in scan], [h["path"] for h in accel])
        self.assertEqual([h["score"] for h in scan], [h["score"] for h in accel])
        self.assertEqual(accel_engine, "rg")
        self.assertEqual(scan_engine, "scan")

    def test_search_and_terms_intersect(self):
        files, engine = candidate_files(
            SAMPLE, ["revenue", "zzzz-no-such-term"], use_rg=True, use_index=False
        )
        self.assertEqual(engine, "rg")
        self.assertEqual(files, [])

    def test_pack_rg_matches_scan_graph(self):
        # Sample 2-hop subgraph is >20 nodes; cap would make BFS order a
        # false identity failure. Identity is the set, not the clip.
        scan = pack(SAMPLE, "tables/gold-order-daily.md", hops=2, max_nodes=80, use_rg=False, use_index=False)
        accel = pack(SAMPLE, "tables/gold-order-daily.md", hops=2, max_nodes=80, use_rg=True, use_index=False)
        self.assertEqual(scan["node_count"], accel["node_count"])
        self.assertEqual(
            sorted(n["path"] for n in scan["nodes"]),
            sorted(n["path"] for n in accel["nodes"]),
        )
        self.assertEqual(accel["reverse_index"], "rg")
        self.assertEqual(scan["reverse_index"], "scan")
        self.assertGreaterEqual(scan["node_count"], 5)

    def test_lineage_pack_survives_a_symlink_aliased_bundle(self):
        """rg_list_files resolves its hits, so relative_to raised on an aliased
        bundle and the lineage neighbor was dropped — while the pack still
        reported `reverse_index: rg`.

        The symlink is built here rather than leaned on: mkdtemp yields the
        /var alias on macOS but a plain /tmp path on Linux, which would make an
        alias-dependent test inert on CI — the platform this must not regress on.
        """
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        real = tmp / "real"
        real.mkdir()
        bundle = tmp / "alias"
        bundle.symlink_to(real, target_is_directory=True)
        self.assertNotEqual(bundle.resolve(), bundle)
        (bundle / "index.md").write_text(
            "---\ntype: Bundle\ntitle: T\n---\n\n# T\n", encoding="utf-8"
        )
        tables = bundle / "tables"
        tables.mkdir()
        (tables / "root.md").write_text(
            "---\ntype: Table\ntitle: Root\n---\n\n# Root\n", encoding="utf-8"
        )
        (tables / "caller.md").write_text(
            "---\ntype: Table\ntitle: Caller\nlinks:\n"
            "  - target: /tables/root.md\n    rel: reads_from\n---\n\n# Caller\n",
            encoding="utf-8",
        )
        scan = pack(bundle, "tables/root.md", hops=1, max_nodes=8, use_rg=False, use_index=False)
        accel = pack(bundle, "tables/root.md", hops=1, max_nodes=8, use_rg=True, use_index=False)
        scan_paths = {n["path"] for n in scan["nodes"]}
        accel_paths = {n["path"] for n in accel["nodes"]}
        self.assertIn("/tables/caller.md", scan_paths)
        self.assertEqual(scan_paths, accel_paths)
        self.assertEqual(accel["reverse_index"], "rg")


class TestSqliteIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "index.md").write_text(
            '---\nokf_version: "0.2"\ntitle: t\n---\n', encoding="utf-8"
        )
        (self.tmp / "log.md").write_text("# log\n", encoding="utf-8")
        tables = self.tmp / "tables"
        tables.mkdir()
        (tables / "root.md").write_text(
            "---\n"
            "type: Table\n"
            "title: Lumenfield Orders\n"
            "description: gold revenue fact\n"
            "layer: gold\n"
            "tags: [orders, revenue]\n"
            "links:\n"
            "  - target: /tables/neighbor.md\n"
            "    rel: feeds\n"
            "---\n"
            "# Lumenfield Orders\n\nDaily GMV.\n",
            encoding="utf-8",
        )
        (tables / "neighbor.md").write_text(
            "---\n"
            "type: Table\n"
            "title: Neighbor\n"
            "description: upstream bronze\n"
            "layer: bronze\n"
            "---\n"
            "# Neighbor\n",
            encoding="utf-8",
        )

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_refresh_then_noop(self):
        first = refresh(self.tmp, force=True)
        self.assertIsNotNone(first)
        self.assertTrue(first.ok)
        self.assertEqual(first.parsed, 2)
        second = refresh(self.tmp)
        self.assertEqual(second.parsed, 0)
        self.assertEqual(second.unchanged, 2)

    def test_search_index_matches_scan(self):
        scan, scan_engine = search(self.tmp, "revenue", use_index=False, use_rg=False, rank="terms")
        idx, idx_engine = search(self.tmp, "revenue", use_index=True, use_rg=False, rank="terms")
        self.assertEqual(idx_engine, "index")
        self.assertEqual(scan_engine, "scan")
        self.assertGreaterEqual(len(scan), 1)
        self.assertEqual([h["path"] for h in scan], [h["path"] for h in idx])
        self.assertEqual([h["score"] for h in scan], [h["score"] for h in idx])

    def test_pack_index_matches_scan(self):
        scan = pack(self.tmp, "tables/root.md", hops=1, max_nodes=8, use_rg=False, use_index=False)
        idx = pack(self.tmp, "tables/root.md", hops=1, max_nodes=8, use_rg=False, use_index=True)
        self.assertEqual(idx["reverse_index"], "index")
        self.assertEqual(scan["reverse_index"], "scan")
        self.assertEqual(
            sorted(n["path"] for n in scan["nodes"]),
            sorted(n["path"] for n in idx["nodes"]),
        )
        self.assertIn("/tables/neighbor.md", [n["path"] for n in idx["nodes"]])

    def test_touch_reparses_one_file(self):
        refresh(self.tmp, force=True)
        target = self.tmp / "tables/root.md"
        target.write_text(target.read_text(encoding="utf-8") + "\nmore\n", encoding="utf-8")
        stats = refresh(self.tmp)
        self.assertEqual(stats.parsed, 1)
        self.assertEqual(stats.unchanged, 1)

    def test_delete_drops_row(self):
        refresh(self.tmp, force=True)
        (self.tmp / "tables/neighbor.md").unlink()
        stats = refresh(self.tmp)
        self.assertEqual(stats.deleted, 1)
        self.assertEqual(status(self.tmp)["nodes"], 1)

    def test_drop_removes_sqlite(self):
        refresh(self.tmp, force=True)
        self.assertTrue(status(self.tmp)["present"])
        self.assertTrue(drop_index(self.tmp))
        self.assertFalse(status(self.tmp)["present"])

    def test_no_json_index_written(self):
        refresh(self.tmp, force=True)
        self.assertFalse((self.tmp / ".index").exists())
        self.assertTrue((self.tmp / ".dekc" / "index.sqlite").is_file())


class TestDoctorToolchain(unittest.TestCase):
    def test_doctor_reports_sqlite_index(self):
        report = doctor(SAMPLE)
        self.assertIn("toolchain", report)
        self.assertIn("fts5", report["toolchain"]["sqlite"])
        self.assertIn("index", report)
        self.assertTrue(str(report["index"]["path"]).endswith("index.sqlite"))


class TestSampleSearchCompat(unittest.TestCase):
    def test_revenue_still_hits(self):
        hits, engine = search(SAMPLE, "revenue", limit=5)
        self.assertTrue(hits)
        self.assertIn(engine, {"index", "rg", "scan"})



class TestWholeWordBM25(unittest.TestCase):
    """planning-board #406: whole words, stop words, metadata inert; terms default, BM25 opt-in."""

    def _bundle(self, meta: str) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "tables").mkdir()
        rows = {
            "orders": ("Orders", "Gold orders table with daily revenue per region."),
            "catalog": ("Catalog", "Product catalog and dialog copy."),
            "returns": ("Returns", "Revenue reversals: revenue, revenue, refunds."),
        }
        for slug, (title, body) in rows.items():
            (tmp / f"tables/{slug}.md").write_text(
                f"---\ntype: Table\ntitle: {title}\n{meta}---\n# {title}\n{body}\n", encoding="utf-8"
            )
        return tmp

    def test_bm25_is_or_semantics(self):
        b = self._bundle("")
        hits, engine = search(b, "what is the daily revenue", limit=5, rank="bm25")
        self.assertEqual(engine, "scan")
        self.assertEqual(hits[0]["path"], "/tables/orders.md")
        self.assertIn("/tables/returns.md", [h["path"] for h in hits])

    def test_default_is_whole_word_terms(self):
        """#406 lab score: terms stays the default; bm25 ranked below it."""
        b = self._bundle("")
        hits, _ = search(b, "what is the daily revenue", limit=5, use_index=False, use_rg=False)
        self.assertEqual([h["path"] for h in hits], ["/tables/orders.md"])
        import subprocess
        script = Path(__file__).resolve().parents[1] / "scripts" / "dekc_search.py"
        out = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True).stdout
        self.assertIn("terms (default)", " ".join(out.split()))

    def test_substrings_and_stop_words_match_nothing(self):
        b = self._bundle("verified: false\n")
        for rank in ("bm25", "terms"):
            for q in ("log", "if the", "verified"):
                self.assertEqual(search(b, q, limit=5, rank=rank, use_index=False, use_rg=False)[0], [], (rank, q))

    def test_trust_frontmatter_is_inert(self):
        old = self._bundle("status: draft\nverified: false\ngenerated: true\n")
        new = self._bundle("status: stable\ngenerated:\n  by: dekc/capture\n  at: 2026-12-08T00:00:00Z\n")
        for q in ("what if revenue is draft", "daily revenue"):
            a, _ = search(old, q, limit=5)
            b, _ = search(new, q, limit=5)
            self.assertEqual([(h["path"], h["score"]) for h in a], [(h["path"], h["score"]) for h in b], q)


    def test_bad_or_missing_bundle_is_an_error(self):
        """#406: search never falls back to another folder (such as
        sample-knowledge) and never answers from a missing bundle."""
        import subprocess
        script = Path(__file__).resolve().parents[1] / "scripts" / "dekc_search.py"
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, empty, True)
        (empty / "sample-knowledge").mkdir()
        (empty / "sample-knowledge" / "index.md").write_text("---\ntitle: S\n---\n")
        for args in (["--repo", str(empty)], ["--bundle", str(empty / "nowhere")]):
            proc = subprocess.run([sys.executable, str(script), "anything", *args],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1, (args, proc.stdout, proc.stderr))
            self.assertIn("bundle not found", proc.stderr)

    def test_explicit_bundle_without_root_index_is_searched(self):
        """#406 Council 9c M3: an explicit --bundle folder is searched as on
        main even with no root index.md; only the implicit root needs one."""
        import json
        import subprocess
        script = Path(__file__).resolve().parents[1] / "scripts" / "dekc_search.py"
        b = self._bundle("")
        self.assertFalse((b / "index.md").exists())
        proc = subprocess.run([sys.executable, str(script), "daily revenue", "--bundle", str(b),
                               "--json", "--engine", "scan"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("/tables/orders.md", proc.stdout)


class TestStemmingAndWholeWords(unittest.TestCase):
    """Porter2 stemming on index and query; "if" never matches notify/diff;
    identifiers stay whole next to their stemmed parts."""

    PAIRS = [("table", "tables"), ("pipeline", "pipelines"), ("class", "classes"),
             ("process", "processes"), ("create", "created"), ("query", "queries"),
             ("source", "sources"), ("database", "databases"), ("schedule", "scheduled"),
             ("use", "used"), ("run", "running"), ("status", "statuses")]

    def test_frozen_porter2_stems(self):
        import okf_stem
        frozen = {"tables": "tabl", "table": "tabl", "pipelines": "pipelin", "databases": "databas",
                  "scheduled": "schedul", "queries": "queri", "created": "creat", "orders": "order",
                  "notify": "notifi", "diff": "diff", "logging": "log", "catalog": "catalog"}
        for word, want in frozen.items():
            self.assertEqual(okf_stem.stem(word), want, word)

    def test_inflections_share_one_token(self):
        import dekc_rank
        for a, b in self.PAIRS:
            self.assertEqual(dekc_rank.tokenize(a), dekc_rank.tokenize(b), (a, b))
        self.assertEqual(dekc_rank.tokenize("if it is a"), [])
        toks = dekc_rank.tokenize("fct_orders gold.orders dbt-core")
        for t in ("fct_orders", "gold.orders", "dbt-core", "fct", "order", "gold", "dbt", "core"):
            self.assertIn(t, toks, t)

    def _bundle(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "tables").mkdir()
        rows = {"notifier": ("Notifier", "We notify owners and diff the tables nightly."),
                "gate": ("Gate", "Runs if the pipeline was created."),
                "geo": ("Geo", "One city under a clear sky.")}
        for slug, (title, body) in rows.items():
            (tmp / f"tables/{slug}.md").write_text(
                f"---\ntype: Table\ntitle: {title}\n---\n# {title}\n{body}\n", encoding="utf-8")
        return tmp

    def test_if_never_matches_notify_or_diff(self):
        b = self._bundle()
        for rank in ("bm25", "terms"):
            for q in ("if", "ie", "tif"):
                self.assertEqual(search(b, q, limit=5, rank=rank, use_index=False, use_rg=False)[0], [], (rank, q))

    def test_search_matches_inflected_forms(self):
        b = self._bundle()
        hits, _ = search(b, "table", limit=5, use_index=False, use_rg=False)
        self.assertEqual([h["path"] for h in hits], ["/tables/notifier.md"])
        hits, _ = search(b, "pipelines", limit=5, use_index=False, use_rg=False)
        self.assertEqual([h["path"] for h in hits], ["/tables/gate.md"])

    def test_index_prefilter_keeps_inflected_forms(self):
        """The default terms ranker matches by stem, so the index prefilter must
        not drop a page that holds only another form of the word."""
        b = self._bundle()
        for q in ("table", "pipelines", "tables", "cities", "skies", "skies cities"):
            scan, _ = search(b, q, limit=5, use_index=False, use_rg=False)
            idx, engine = search(b, q, limit=5, use_index=True, use_rg=False)
            self.assertEqual([h["path"] for h in idx], [h["path"] for h in scan], (q, engine))
            if q != "table" and "pipelines" != q and q != "tables":
                self.assertEqual([h["path"] for h in idx], ["/tables/geo.md"], q)

    def test_prefilter_is_shared_by_every_form(self):
        from dekc_search import _prefilter_term
        for a, b in (("cities", "city"), ("skies", "sky"), ("pipelines", "pipeline"), ("daily", "dailies")):
            p = _prefilter_term(a)
            self.assertTrue(p is None or b.startswith(p), (a, p, b))


class TestTablesFirst(unittest.TestCase):
    """Lever dD (#392 loop 2): a table page ranks above its query and SQL siblings."""

    def _page(self, root, rel, ctype, title, body):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"---\ntype: {ctype}\ntitle: {title}\ndescription: d\ntimestamp: 2026-01-01\n---\n\n{body}\n")

    def _bundle(self, table_body="orders", extra_table=None):
        root = Path(tempfile.mkdtemp())
        (root / "index.md").write_text("---\ntype: Bundle\ntitle: T\n---\n\n# T\n")
        self._page(root, "queries/orders.md", "Query", "orders", "q")
        for i in range(1, 5):
            self._page(root, f"queries/d{i}.md", "Query", f"orders d{i}", "q")
        self._page(root, "tables/gold-orders.md", "Table", "gold table", table_body)
        if extra_table:
            self._page(root, extra_table, "Table", "other table", "orders")
        return root

    def _paths(self, root, limit=5):
        hits, _ = search(root, "orders", limit=limit, use_index=False, use_rg=False)
        return [h["path"] for h in hits]

    def test_rank_six_table_moves_above_its_query(self):
        root = self._bundle()
        hits, _ = search(root, "orders", limit=20, use_index=False, use_rg=False)
        scores = {h["path"]: h["score"] for h in hits}
        # By score alone the table ranks 6th: below the query and all four decoys.
        self.assertEqual(sum(v > scores["/tables/gold-orders.md"] for v in scores.values()), 5)
        self.assertEqual(self._paths(root), ["/tables/gold-orders.md", "/queries/orders.md",
                                             "/queries/d1.md", "/queries/d2.md", "/queries/d3.md"])

    def test_filtered_table_stays_out(self):
        root = self._bundle(table_body="no match here")
        self.assertNotIn("/tables/gold-orders.md", self._paths(root, 20))
        self.assertEqual(self._paths(root)[0], "/queries/orders.md")

    def test_same_base_name_in_two_layers_changes_nothing(self):
        root = self._bundle(extra_table="tables/silver-orders.md")
        self.assertEqual(self._paths(root)[0], "/queries/orders.md")

    def test_writes_to_wins_over_the_stem(self):
        root = self._bundle(extra_table="tables/silver-orders.md")
        q = root / "queries/orders.md"
        q.write_text(q.read_text().replace("timestamp: 2026-01-01\n",
                     "timestamp: 2026-01-01\nlinks:\n- target: /tables/gold-orders.md\n  rel: writes_to\n"))
        self.assertEqual(self._paths(root)[:2], ["/tables/gold-orders.md", "/queries/orders.md"])

    def _links(self, root, links):
        q = root / "queries/orders.md"
        q.write_text(q.read_text().replace("timestamp: 2026-01-01\n", f"timestamp: 2026-01-01\nlinks:\n{links}"))

    def test_table_moves_above_its_sql_page(self):
        root = self._bundle()
        self._page(root, "sql/orders.md", "SourceFile", "orders sql", "orders q")
        got = self._paths(root, 20)
        self.assertLess(got.index("/tables/gold-orders.md"), got.index("/sql/orders.md"))
        self.assertLess(got.index("/tables/gold-orders.md"), got.index("/queries/orders.md"))

    def test_filtered_writes_to_target_changes_nothing(self):
        root = self._bundle()
        self._page(root, "tables/gold-x.md", "Table", "x", "no match here")
        self.assertEqual(self._paths(root)[0], "/tables/gold-orders.md")  # stem match moves it
        self._links(root, "- target: /tables/gold-x.md\n  rel: writes_to\n")
        got = self._paths(root, 20)
        self.assertNotIn("/tables/gold-x.md", got)
        self.assertEqual(got[0], "/queries/orders.md")  # no fallback to the stem

    def test_plain_string_link_does_not_crash(self):
        root = self._bundle()
        self._links(root, "- /tables/gold-orders.md\n")
        self.assertEqual(self._paths(root)[0], "/tables/gold-orders.md")


if __name__ == "__main__":
    unittest.main()
