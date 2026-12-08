#!/usr/bin/env python3
"""OKF v0.3 writers, readers and migration for DEKC (planning-board #391).

Covers #363 (YAML-safe frontmatter), #364 (index and log pages), #365 (trust
shapes and the save trap), #366 (status words), #369 (edges as body links)
and the one-pass migration with the shared second-brain-core script.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import dekc_common as d  # noqa: E402
import dekc_migrate as m  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

AUTHOR = "claude-code/okf-v03-test"


def _table(**extra):
    fm = {
        "type": "Table",
        "title": "orders",
        "description": "Silver orders",
        "layer": "silver",
        "timestamp": "2026-01-01T00:00:00Z",
        "status": "active",
        "verified": True,
        "generated": True,
        "truth_state": "current",
        "links": [{"target": "/layers/silver.md", "rel": "layered_as"}],
    }
    fm.update(extra)
    return fm


class WriterShapes(unittest.TestCase):
    def setUp(self):
        self.bundle = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.bundle, ignore_errors=True)

    def write(self, fm, body="# orders\n\nSilver orders.\n", author=AUTHOR):
        return d.write_knowledge(self.bundle, "tables/orders.md", fm, body, author=author)

    def read(self):
        return d.parse_frontmatter((self.bundle / "tables/orders.md").read_text(encoding="utf-8"))

    def test_v03_shapes(self):
        self.write(_table())
        fm, body = self.read()
        for legacy in ("timestamp", "author"):
            self.assertNotIn(legacy, fm)
        self.assertEqual(fm["generated"], {"by": AUTHOR, "at": "2026-01-01T00:00:00Z"})
        self.assertEqual(fm["verified"], [{"by": d.EVIDENCE_ACTOR, "at": "2026-01-01T00:00:00Z"}])
        self.assertEqual(fm["status"], "stable")
        self.assertEqual(fm["truth_state"], "current")  # DEKC field kept
        self.assertEqual(fm["links"], [{"target": "/layers/silver.md", "to": "/layers/silver.md", "rel": "layered_as"}])
        self.assertIn("## Related", body)
        self.assertIn("- layered_as: [silver](/layers/silver.md)", body)

    def test_never_writes_human_verification(self):
        self.write(_table(), author="human:rick")
        fm, _ = self.read()
        self.assertEqual(fm["generated"]["by"], "human:rick")
        self.assertFalse(any(e["by"].startswith("human:") for e in fm["verified"]))

    def test_unverified_capture_has_no_event(self):
        self.write(_table(verified=False))
        fm, _ = self.read()
        self.assertNotIn("verified", fm)

    def test_save_trap(self):
        self.write(_table())
        first, _ = self.read()
        review = {"by": "human:rick", "at": "2026-02-01T00:00:00Z"}
        path = self.bundle / "tables/orders.md"
        meta, body = d.parse_frontmatter(path.read_text(encoding="utf-8"))
        meta["verified"].append(review)
        d.save_concept(path, meta, body)
        # Same meaning, new run time: skipped, the review stays current.
        _, action = self.write(_table(timestamp="2026-03-01T00:00:00Z"))
        self.assertEqual(action, "skipped")
        again, _ = self.read()
        self.assertEqual(again["generated"], first["generated"])
        self.assertIn(review, again["verified"])
        # Changed meaning: generated.at moves past the review, which is history.
        _, action = self.write(_table(description="Silver orders, deduplicated", timestamp="2026-02-01T00:00:00Z"))
        self.assertEqual(action, "updated")
        changed, _ = self.read()
        self.assertGreater(changed["generated"]["at"], review["at"])
        self.assertIn(review, changed["verified"])

    def test_run_words_move_to_x_key(self):
        fm = d.to_v03({"type": "AgentNode", "title": "walk", "status": "completed"})
        self.assertEqual((fm["status"], fm[d.RUN_KEY]), ("stable", "completed"))
        fm = d.to_v03({"type": "Table", "title": "t", "status": "recorded"})
        self.assertEqual((fm["status"], fm[d.RECORD_KEY]), ("stable", "recorded"))
        with self.assertRaises(ValueError):
            d.to_v03({"type": "Table", "title": "t", "status": "mystery"})

    def test_legacy_verified_carried_forward(self):
        legacy = {"type": "Table", "title": "t", "timestamp": "2026-01-01T00:00:00Z", "verified": True}
        fm = d.to_v03({"type": "Table", "title": "t2", "author": AUTHOR}, legacy)
        self.assertEqual(fm["verified"], [{"by": d.MIGRATION_ACTOR, "at": "2026-01-01T00:00:00Z"}])

    def test_add_edge_moves_generated(self):
        self.write(_table())
        path = self.bundle / "tables/orders.md"
        self.assertTrue(d.add_edge(path, "/tables/gold.md", "feeds", author=AUTHOR))
        self.assertFalse(d.add_edge(path, "/tables/gold.md", "feeds", author=AUTHOR))
        fm, body = self.read()
        self.assertNotEqual(fm["generated"]["at"], "2026-01-01T00:00:00Z")
        self.assertIn("- feeds: [gold](/tables/gold.md)", body)

    def test_reading_body_hides_mirror(self):
        self.write(_table())
        fm, body = self.read()
        self.assertNotIn("## Related", d.reading_body(fm, body))
        self.assertIn("Silver orders.", d.reading_body(fm, body))


class Frontmatter(unittest.TestCase):
    def test_nested_maps_end_at_their_indent(self):
        fm = {
            "type": "Table",
            "title": "007",
            "generated": {"by": AUTHOR, "at": "2026-01-01T00:00:00Z"},
            "verified": [{"by": d.EVIDENCE_ACTOR, "at": "2026-01-01T00:00:00Z"}],
            "status": "stable",
            "x-sbc-legacy": {"null_keys": ["a"], "author": "Bob: X"},
            "note": "a: b #c",
            "flag": "yes",
        }
        text = d.dump_frontmatter(fm)
        self.assertEqual(d.parse_frontmatter(text + "\nbody")[0], fm)
        if yaml is not None:
            self.assertEqual(yaml.safe_load(text.split("---\n")[1]), fm)


class Pages(unittest.TestCase):
    def setUp(self):
        self.bundle = Path(tempfile.mkdtemp()) / "knowledge"

    def tearDown(self):
        shutil.rmtree(self.bundle.parent, ignore_errors=True)

    def test_new_bundle_is_strictly_valid(self):
        if yaml is None:
            self.skipTest("OKF's validator needs PyYAML")
        d.ensure_bundle(self.bundle)
        d.append_log(self.bundle, "second entry")
        errors, warnings, summary = m.validate(self.bundle)
        self.assertEqual((errors, warnings), (0, 0), summary)
        self.assertFalse((self.bundle / "tables/index.md").read_text().startswith("---"))
        self.assertIn('okf_version: "0.3"', (self.bundle / "index.md").read_text())

    def test_legacy_pages_keep_every_line(self):
        self.bundle.mkdir(parents=True)
        (self.bundle / "tables").mkdir()
        (self.bundle / "tables/a.md").write_text("---\ntype: Table\ntitle: a\n---\n\n# a\n")
        (self.bundle / "tables/index.md").write_text(
            "---\ntype: Catalog\ntitle: Tables\ntags: [catalog, tables, dekc]\n---\n\n# Tables\n\n"
            "Concepts in this catalog:\n\n- [a](/tables/a.md)\n"
        )
        d.refresh_catalog_index(self.bundle, "tables")
        page = (self.bundle / "tables/index.md").read_text()
        self.assertFalse(page.startswith("---"))
        self.assertIn('<!-- x-sbc-legacy: {"tags": ["catalog", "tables", "dekc"], "title": "Tables", "type": "Catalog"} -->', page)
        d.refresh_catalog_index(self.bundle, "tables")
        self.assertEqual((self.bundle / "tables/index.md").read_text(), page)
        log = "---\ntitle: Change log\ntags: [dekc, log]\n---\n\n# Change log\n\n## 2026-01-01\n\n- old\n\n## 2026-02-01\n\n- new\n"
        out = d.upgrade_log(log)
        self.assertLess(out.index("## 2026-02-01"), out.index("## 2026-01-01"))
        self.assertEqual(d.upgrade_log(out), out)
        for line in ("- old", "- new", "# Change log"):
            self.assertIn(line, out)


def _sbc() -> Path | None:
    return m.find_sbc()


class Migration(unittest.TestCase):
    """End to end on a copy of the v0.5.3 sample bundle, with the shared script."""

    def setUp(self):
        if yaml is None or _sbc() is None:
            self.skipTest("needs PyYAML and second-brain-core (set SBC_ROOT)")
        self.tmp = Path(tempfile.mkdtemp())
        self.bundle = self.tmp / "knowledge"
        legacy = ROOT / "tests" / "fixtures" / "okf-v02-sample"
        shutil.copytree(legacy, self.bundle)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "dekc_migrate.py"), *args],
            capture_output=True, text=True, check=False, env={**os.environ},
        )

    def test_one_pass_then_declare(self):
        b = str(self.bundle)
        self.assertEqual(self.cli("detect", "--bundle", b).returncode, 10)
        self.assertEqual(self.cli("declare", "--bundle", b, "--apply").returncode, 1)  # not valid yet
        self.assertEqual(self.cli("prepare", "--bundle", b, "--apply").returncode, 0)
        apply = self.cli("sbc", "--bundle", b, "--", "apply", "--summary")
        report = json.loads(apply.stdout)
        self.assertIn(apply.returncode, (0, 1), apply.stderr)
        self.assertTrue(report["retrieval_check"]["ok"])
        self.assertEqual(report["unmapped_status"], {})
        errors, warnings, summary = m.validate(self.bundle)
        self.assertEqual((errors, warnings), (0, 0), summary)
        self.assertEqual(self.cli("declare", "--bundle", b, "--apply").returncode, 0)
        self.assertEqual(self.cli("detect", "--bundle", b).returncode, 0)
        rerun = json.loads(self.cli("sbc", "--bundle", b, "--", "plan", "--summary").stdout)
        self.assertEqual(rerun["changed"], 0)
        self.assertEqual(json.loads(self.cli("prepare", "--bundle", b, "--apply").stdout)["changes"], [])


if __name__ == "__main__":
    unittest.main()
