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
        fm = d.to_v03({"type": "AgentNode", "role": "data-lake-walker", "title": "walk", "status": "completed"})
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
        index, _, page = d.render_catalog_index(self.bundle, "tables", upgrade=True)
        index.write_text(page)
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

    def _core_plan(self, log: str) -> dict:
        """Core's full migration plan for a v0.3 bundle that holds this log."""
        (self.bundle / "log.md").write_text(log)
        out = subprocess.run(
            [sys.executable, str(m.find_sbc() / "okf_migrate.py"), "plan", "--bundle", str(self.bundle)],
            capture_output=True, text=True, check=False,
        ).stdout
        return json.loads(out)

    def test_log_is_in_core_form(self):
        """Core 0.4.0 rewrites a v0.3 log in any other form, and holds one
        that has our legacy comment. Every DEKC log shape must plan clean."""
        if m.find_sbc() is None:
            self.skipTest("needs second-brain-core (set SBC_ROOT)")
        d.ensure_bundle(self.bundle)
        today = d.utc_now()[:10]
        log = self.bundle / "log.md"
        legacy = (f"---\ntitle: Change log\n---\n\n# Change log\n\n## 2026-01-01\n\n"
                  f"- 2026-01-01T09:00:00Z: first\n\n- 2026-01-01T10:00:00Z: second\n\n"
                  f"- 2026-01-01T10:00:00Z: third\n\n## {today}\n\nWhy today matters.\n\n"
                  f"- {today}T00:00:00Z: early\n")
        upgraded = d.upgrade_log(legacy)
        self.assertTrue(upgraded.rstrip().endswith("-->"))  # the comment Core holds on stays in
        self.assertLess(upgraded.index("second"), upgraded.index("third"))
        self.assertLess(upgraded.index("third"), upgraded.index("first"))
        loose = ("# Change log\n\n## 2026-01-01\n\n- 2026-01-01T09:00:00Z: a\n\n"
                 "- 2026-01-01T10:00:00Z: b\n\n" + upgraded.splitlines()[-1] + "\n")
        for start in (upgraded, loose):
            plan = self._core_plan(start if start is upgraded else loose)
            if start is upgraded:
                self.assertEqual((plan["changed"], plan["holds"]), (0, []), plan["holds"])
            d.append_log(self.bundle, "one")  # same day as the upgraded log's last day
            d.append_log(self.bundle, "two")
            text = log.read_text()
            plan = self._core_plan(text)
            self.assertEqual((plan["changed"], plan["holds"]), (0, []), plan["holds"])
            self.assertTrue(text.rstrip().endswith("-->"))
            self.assertLess(text.index(": two"), text.index(": one"))
            if start is upgraded:
                self.assertLess(text.index("Why today matters."), text.index(": two"))

    def test_log_with_a_fence_is_not_sorted(self):
        fenced = ("# Change log\n\n## 2026-01-01\n\n- 2026-01-01T09:00:00Z: example\n\n"
                  "```\n- 2026-01-01T01:00:00Z: inside\n- 2026-01-01T02:00:00Z: inside too\n```\n")
        with self.assertRaises(ValueError):
            d.upgrade_log(fenced)
        d.ensure_bundle(self.bundle)
        (self.bundle / "log.md").write_text(fenced)
        d.append_log(self.bundle, "new")
        text = (self.bundle / "log.md").read_text()
        self.assertIn("```\n- 2026-01-01T01:00:00Z: inside\n- 2026-01-01T02:00:00Z: inside too\n```", text)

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


class CouncilFixes(unittest.TestCase):
    """Tech council round 1 on PR 60: each test fails on the code before the fix."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bundle = self.tmp / "knowledge"
        self.bundle.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, fm, body="# orders\n\nSilver orders.\n", force=False):
        return d.write_knowledge(self.bundle, "tables/orders.md", fm, body, author=AUTHOR, force=force)

    def read(self):
        return d.parse_frontmatter((self.bundle / "tables/orders.md").read_text(encoding="utf-8"))

    def legacy(self):
        shutil.rmtree(self.bundle)
        shutil.copytree(ROOT / "tests" / "fixtures" / "okf-v02-sample", self.bundle)

    def test_since_reads_generated_at(self):  # B1
        self.write(_table())
        found = d.list_concepts(self.bundle, types={"Table"}, since="2025-12-31")
        self.assertEqual(len(found), 1)
        self.assertEqual(d.list_concepts(self.bundle, types={"Table"}, since="2026-02-01"), [])

    def test_readers_get_the_body_without_the_mirror(self):  # F8
        self.write(_table())
        [(_, _, body)] = d.list_concepts(self.bundle, types={"Table"})
        self.assertNotIn("## Related", body)

    def test_stable_update_keeps_the_new_check_current(self):  # B2
        self.write(_table(stable_timestamp=True))
        self.write(_table(stable_timestamp=True, description="Silver orders, deduplicated"))
        fm, _ = self.read()
        newest = fm["verified"][-1]
        self.assertEqual(newest["by"], d.EVIDENCE_ACTOR)
        self.assertGreaterEqual(newest["at"], fm["generated"]["at"])
        self.assertGreater(fm["generated"]["at"], fm["verified"][0]["at"])  # old check is history

    def _add_human_check(self, at="2026-06-01T00:00:00Z"):
        fm, body = self.read()
        fm["verified"] = fm["verified"] + [{"by": "human:rick", "at": at}]
        d.save_concept(self.bundle / "tables/orders.md", fm, body)

    def test_forced_meaning_change_moves_past_every_check(self):  # F3
        self.write(_table())
        self._add_human_check()
        fm, body = self.read()
        d.add_typed_link(fm, "/schemas/silver.md", "contains")
        self.write(fm, d.reading_body(fm, body), force=True)
        fm, _ = self.read()
        self.assertGreater(fm["generated"]["at"], "2026-06-01T00:00:00Z")

    def test_forced_same_meaning_keeps_the_check_current(self):  # F3
        self.write(_table())
        self._add_human_check()
        fm, body = self.read()
        before = fm["generated"]["at"]
        self.write(fm, d.reading_body(fm, body), force=True)
        fm, _ = self.read()
        self.assertEqual(fm["generated"]["at"], before)

    def test_quoted_list_item_with_a_colon_is_a_string(self):  # F15
        self.write(_table(tags=["region: us", "silver"]))
        fm, _ = self.read()
        self.assertEqual(fm["tags"], ["region: us", "silver"])

    def test_run_word_only_on_receipts(self):  # F11
        with self.assertRaises(ValueError):
            d.to_v03({"type": "IngestionJob", "title": "x", "status": "failed"})
        fm = d.to_v03({"type": "AgentNode", "role": "data-lake-walker", "title": "x", "status": "failed"})
        self.assertEqual((fm["status"], fm[d.RUN_KEY]), ("stable", "failed"))

    def test_edges_read_to(self):  # F9
        fm = {"links": [{"to": "/tables/a.md", "rel": "feeds"}]}
        self.assertEqual(d.iter_typed_edges(fm), [("/tables/a.md", "feeds")])
        d.add_typed_link(fm, "/tables/a.md", "feeds")
        self.assertEqual(len(fm["links"]), 1)

    def test_populated_folder_does_not_declare(self):  # F5
        (self.bundle / "tables").mkdir()
        (self.bundle / "tables/x.md").write_text("---\ntype: Table\ntitle: x\n---\n# x\n", encoding="utf-8")
        d.ensure_bundle(self.bundle)
        fm, _ = d.parse_frontmatter((self.bundle / "index.md").read_text(encoding="utf-8"))
        self.assertEqual(fm["okf_version"], "0.2")
        empty = self.tmp / "empty"
        d.ensure_bundle(empty)
        fm, _ = d.parse_frontmatter((empty / "index.md").read_text(encoding="utf-8"))
        self.assertEqual(fm["okf_version"], "0.3")

    def test_captures_leave_legacy_pages_alone(self):  # F6
        self.legacy()
        d.append_log(self.bundle, "a capture")
        d.refresh_catalog_index(self.bundle, "tables")
        log = (self.bundle / "log.md").read_text(encoding="utf-8")
        self.assertTrue(log.startswith("---"))
        self.assertIn("a capture", log)
        self.assertTrue((self.bundle / "tables/index.md").read_text(encoding="utf-8").startswith("---"))

    def test_prepare_holds_match_in_dry_run_and_apply(self):  # F4, F10, F11
        self.legacy()
        job = self.bundle / "ingestion/broken.md"
        job.write_text("---\ntype: IngestionJob\ntitle: broken\nstatus: failed\n---\n# broken\n", encoding="utf-8")
        index = self.bundle / "tables/index.md"
        text = index.read_text(encoding="utf-8")
        first = text.index("- [") + 3
        index.write_text(text[:first] + "Certified " + text[first:], encoding="utf-8")
        log = self.bundle / "log.md"
        log.write_text(log.read_text(encoding="utf-8") + f"\n<!-- {d.LEGACY_KEY}: {{}} -->\n", encoding="utf-8")
        frozen = {p: p.read_text(encoding="utf-8") for p in (job, index, log)}
        dry = m.prepare(self.bundle, apply=False)
        held = {h["path"] for h in dry["holds"]}
        self.assertEqual(held, {"ingestion/broken.md", "tables/index.md", "log.md"})
        applied = m.prepare(self.bundle, apply=True)
        self.assertEqual(dry["changes"], applied["changes"])
        self.assertEqual(dry["holds"], applied["holds"])
        for path, before in frozen.items():
            self.assertEqual(path.read_text(encoding="utf-8"), before)
        self.assertEqual(m.prepare(self.bundle, apply=False)["changes"], [])

    def test_declare_refuses_a_root_without_frontmatter(self):  # F13
        (self.bundle / "index.md").write_text("# Root\n\n---\n\nText\n", encoding="utf-8")
        real, real_open = m.validate, m._open_work
        m.validate = lambda bundle: (0, 0, "0 errors, 0 warnings")
        m._open_work = lambda bundle, sbc: None
        try:
            report = m.declare(self.bundle, apply=True)
        finally:
            m.validate, m._open_work = real, real_open
        self.assertIn("no frontmatter", report["reason"])
        self.assertFalse(report["declared"])
        self.assertEqual((self.bundle / "index.md").read_text(encoding="utf-8"), "# Root\n\n---\n\nText\n")

    def hook(self, **env):
        return subprocess.run(
            ["bash", str(SCRIPTS / "dekc-hook-migrate-offer.sh")],
            input=json.dumps({"cwd": str(self.tmp)}), capture_output=True, text=True,
            env={**os.environ, **env}, check=False,
        )

    def test_hook_offers_on_a_legacy_bundle_only(self):  # F7
        self.legacy()
        out = self.hook()
        self.assertEqual(out.returncode, 0)
        self.assertIn("/dekc-migrate", out.stdout)
        self.assertEqual(self.hook(DEKC_MIGRATE_OFFER="0").stdout, "")
        shutil.rmtree(self.bundle)
        d.ensure_bundle(self.bundle)
        self.assertEqual(self.hook().stdout, "")


class CouncilRound2(unittest.TestCase):
    """Tech council round 2 on PR 60."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bundle = self.tmp / "knowledge"
        shutil.copytree(ROOT / "tests" / "fixtures" / "okf-v02-sample", self.bundle)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_offset_check_is_compared_in_utc(self):  # B1
        at = d._after_events("2026-01-01T05:00:00Z", [{"by": "human:rick", "at": "2026-01-01T01:00:00-05:00"}])
        self.assertEqual(at, "2026-01-01T06:00:01Z")

    def test_single_mapping_check_is_kept(self):  # B2
        check = {"by": "human:rick", "at": "2026-03-01T00:00:00Z"}
        fm = d.to_v03({"type": "Table", "title": "t"}, {"verified": check})
        self.assertEqual(fm["verified"], [check])
        fm = d.to_v03({"type": "Table", "title": "t", "verified": check})
        self.assertEqual(fm["verified"], [check])

    def test_duplicate_catalog_key_is_held(self):  # B3
        index = self.bundle / "tables/index.md"
        text = index.read_text(encoding="utf-8")
        index.write_text(text.replace("---\n", "---\ntitle: First\ntitle: Second\n", 1), encoding="utf-8")
        before = index.read_text(encoding="utf-8")
        report = m.prepare(self.bundle, apply=True)
        held = {h["path"]: h["held"] for h in report["holds"]}
        self.assertIn("duplicate frontmatter key: title", held["tables/index.md"])
        self.assertEqual(index.read_text(encoding="utf-8"), before)

    def test_legacy_log_takes_a_backslash_twice_a_day(self):  # F1
        d.append_log(self.bundle, r"path C:\data\1 and \d")
        d.append_log(self.bundle, r"again \1")
        log = (self.bundle / "log.md").read_text(encoding="utf-8")
        self.assertIn(r"path C:\data\1 and \d", log)
        self.assertIn(r"again \1", log)
        self.assertTrue(log.startswith("---"))

    def test_add_edge_holds_an_unmapped_status(self):  # F3
        page = self.bundle / "tables/odd.md"
        page.write_text("---\ntype: Table\ntitle: odd\nstatus: open\n---\n# odd\n", encoding="utf-8")
        before = page.read_text(encoding="utf-8")
        self.assertFalse(d.add_edge(page, "/layers/silver.md", "layered_as", author=AUTHOR))
        self.assertEqual(page.read_text(encoding="utf-8"), before)

    def test_schema_contains_moves_past_a_human_check(self):  # F4
        sys.path.insert(0, str(SCRIPTS))
        import dekc_capture as c
        schema = next((self.bundle / "schemas").glob("*.md"), None) if (self.bundle / "schemas").is_dir() else None
        name = d.parse_frontmatter(schema.read_text())[0]["title"] if schema and schema.name != "index.md" else "sales"
        srel = d.path_for_type("Schema", d.slugify(name))
        d.write_knowledge(self.bundle, srel, {"type": "Schema", "title": name, "description": "x",
                                              "timestamp": "2026-01-01T00:00:00Z", "status": "active"},
                          f"# {name}\n", author=AUTHOR)
        fm, body = d.parse_frontmatter((self.bundle / srel).read_text())
        fm["verified"] = [{"by": "human:rick", "at": "2026-06-01T00:00:00Z"}]
        d.save_concept(self.bundle / srel, fm, body)
        token = d._AUTHOR.set(AUTHOR)
        try:
            c.merge_schema_contains(self.bundle, name, "tables/new-child.md", "new_child")
        finally:
            d._AUTHOR.reset(token)
        fm, _ = d.parse_frontmatter((self.bundle / srel).read_text())
        self.assertGreater(fm["generated"]["at"], "2026-06-01T00:00:00Z")
        self.assertEqual(fm["generated"]["by"], AUTHOR)

    def test_legacy_page_with_links_saves_as_skipped(self):  # F7
        rel = "tables/silver-orders.md"
        fm, body = d.parse_frontmatter((self.bundle / rel).read_text())
        d.write_concept(self.bundle, rel, dict(fm), body)  # converts once
        _, action = d.write_concept(self.bundle, rel, dict(fm), body)
        self.assertEqual(action, "skipped")

    def test_new_status_drops_an_old_record_word(self):  # F8
        fm = d.to_v03({"type": "Table", "title": "t", "status": "active"},
                      {"status": "stable", d.RECORD_KEY: "recorded"})
        self.assertNotIn(d.RECORD_KEY, fm)


class CouncilRound3(unittest.TestCase):
    """Tech council round 3 on PR 60."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bundle = self.tmp / "knowledge"
        shutil.copytree(ROOT / "tests" / "fixtures" / "okf-v02-sample", self.bundle)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def link(self, src, tgt, rel="feeds"):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "dekc_link.py"), src, tgt, "--rel", rel,
             "--repo", str(self.tmp), "--bundle", "knowledge", "--author", AUTHOR],
            capture_output=True, text=True, check=False,
        )

    def test_link_reports_held_and_already_linked(self):  # B1
        page = self.bundle / "tables/odd.md"
        page.write_text("---\ntype: Table\ntitle: odd\nstatus: open\n---\n# odd\n", encoding="utf-8")
        log_before = (self.bundle / "log.md").read_text(encoding="utf-8")
        held = self.link("tables/odd.md", "/tables/silver-orders.md")
        self.assertEqual(held.returncode, 3, held.stderr)
        self.assertEqual((self.bundle / "log.md").read_text(encoding="utf-8"), log_before)
        first = self.link("tables/silver-orders.md", "/tables/gold-order-daily.md", "transforms_to")
        self.assertEqual(first.returncode, 0, first.stderr)
        again = self.link("tables/silver-orders.md", "/tables/gold-order-daily.md", "transforms_to")
        self.assertIn("already linked", again.stdout)

    def test_newline_and_tab_round_trip(self):  # B2
        fm = _table(description="line one\nline two\tend", stable_timestamp=True)
        d.write_knowledge(self.bundle, "tables/nl.md", fm, "# nl\n", author=AUTHOR)
        read, _ = d.parse_frontmatter((self.bundle / "tables/nl.md").read_text(encoding="utf-8"))
        self.assertEqual(read["description"], "line one\nline two\tend")
        _, action = d.write_knowledge(self.bundle, "tables/nl.md",
                                      _table(description="line one\nline two\tend", stable_timestamp=True),
                                      "# nl\n", author=AUTHOR)
        self.assertEqual(action, "skipped")

    def test_same_meaning_records_a_new_check_once(self):  # H2, M1
        rel = "tables/ev.md"
        d.write_knowledge(self.bundle, rel, _table(verified=False), "# ev\n", author=AUTHOR)
        _, action = d.write_knowledge(self.bundle, rel, _table(verified=True), "# ev\n", author=AUTHOR)
        self.assertEqual(action, "updated")
        fm, _ = d.parse_frontmatter((self.bundle / rel).read_text(encoding="utf-8"))
        self.assertEqual([e["by"] for e in fm["verified"]].count(d.EVIDENCE_ACTOR), 1)
        self.assertEqual(fm["verified"][-1]["at"], fm["generated"]["at"])
        for _ in range(2):
            d.write_knowledge(self.bundle, rel, _table(verified=True), "# ev\n", author=AUTHOR, force=True)
        fm, _ = d.parse_frontmatter((self.bundle / rel).read_text(encoding="utf-8"))
        self.assertEqual([e["by"] for e in fm["verified"]].count(d.EVIDENCE_ACTOR), 1)

    def test_detect_offers_when_sbc_is_missing(self):  # M2
        self.assertEqual(m.prepare(self.bundle, apply=True)["holds"], [])
        self.assertEqual(m.detect(self.bundle, None), 10)

    def test_declare_needs_finished_plans(self):  # H1
        real = m.validate
        m.validate = lambda bundle: (0, 0, "0 errors, 0 warnings")
        try:
            report = m.declare(self.bundle, apply=True, sbc=None)
        finally:
            m.validate = real
        self.assertFalse(report["declared"])
        self.assertIn("pending", report["reason"])


class SimonReview(unittest.TestCase):
    """PR 60 review (#391): the declare gate fails closed, and wrapped legacy text is held."""

    def _fake_sbc(self, code: int, out: str) -> Path:
        root = Path(tempfile.mkdtemp())
        (root / "okf_migrate.py").write_text(f"import sys\nprint({out!r})\nsys.exit({code})\n")
        return root

    def test_a_failed_shared_plan_is_open_work(self):
        bundle = Path(tempfile.mkdtemp())
        real = m.prepare
        m.prepare = lambda bundle, apply: {"holds": [], "changes": []}
        try:
            for code, out in ((2, '{"error": "boom"}'), (4, '{"error": "boom"}'), (0, '{"error": "boom"}'),
                              (3, '{"warning": "w", "holds": []}'), (1, "not json"), (0, "[]"), (0, "{}"),
                              (0, '{"holds": [], "held": 0, "changed": "3"}'), (1, '{"holds": [], "held": 0, "changed": 0}'),
                              (0, '{"holds": [{"path": "/x.md"}], "held": 1, "changed": 0}'),
                              (1, '{"holds": [], "held": 2, "changed": 0}'),
                              (1, '{"holds": ["x"], "held": 1, "changed": 0}'),
                              (0, '{"holds": [], "changed": 0}')):
                why = m._open_work(bundle, self._fake_sbc(code, out))
                self.assertIsNotNone(why, (code, out))
                self.assertIn("failed", why)
            ok = '{"holds": [], "held": 0, "changed": 0}'
            self.assertIsNone(m._open_work(bundle, self._fake_sbc(0, ok)))
            reason = "legacy writer spelling is ambiguous: ambiguous legacy spelling of okf_version at line 2"
            version = '{"holds": [{"path": "/index.md", "reason": "%s"}], "held": 1, "changed": 0}' % reason
            self.assertIsNone(m._open_work(bundle, self._fake_sbc(1, version)))
            other = version.replace('"/index.md"', '"/tables/x.md"')
            self.assertIn("held", m._open_work(bundle, self._fake_sbc(1, other)))
            bad = version.replace(reason, "okf_version has a comment")
            self.assertIn("held", m._open_work(bundle, self._fake_sbc(1, bad)))
        finally:
            m.prepare = real

    def test_declare_does_not_set_the_version_when_the_plan_fails(self):
        bundle = Path(tempfile.mkdtemp())
        (bundle / "index.md").write_text("---\ntitle: x\n---\n")
        real_p, real_v = m.prepare, m.validate
        m.prepare = lambda bundle, apply: {"holds": [], "changes": []}
        m.validate = lambda bundle: (0, 0, "0 errors, 0 warnings")
        try:
            report = m.declare(bundle, apply=True, sbc=self._fake_sbc(2, '{"error": "boom"}'))
        finally:
            m.prepare, m.validate = real_p, real_v
        self.assertFalse(report["declared"])
        self.assertNotIn("okf_version", (bundle / "index.md").read_text())

    def test_a_commented_version_line_is_not_rewritten(self):
        bundle = Path(tempfile.mkdtemp())
        (bundle / "index.md").write_text('---\nokf_version: "0.2"  # pinned\n---\n')
        real_o, real_v = m._open_work, m.validate
        m._open_work = lambda bundle, sbc: None
        m.validate = lambda bundle: (0, 0, "0 errors, 0 warnings")
        try:
            report = m.declare(bundle, apply=True, sbc=None)
        finally:
            m._open_work, m.validate = real_o, real_v
        self.assertFalse(report["declared"])
        self.assertIn("# pinned", (bundle / "index.md").read_text())

    @unittest.skipUnless(m.yaml, "needs PyYAML")
    def test_wrapped_values_are_held(self):
        for fm in ("description: first part\n  second part", "description:\n  first part\n  second part",
                   "meta:\n  k: first\n    second", "meta:\n  notes: first\n    second", "tags:\n  - a long\n    wrapped", "  stray: 1\nx: 2",
                   "meta:\n  k: 1\n  k: 2", "a: &x 1\nb: *x",
                   "description: |+\n  kept\n\n", "version: 1.10", "id: 007",
                   "meta:\n  version: 1.10", "tags:\n  - 007"):
            self.assertIsNotNone(m._frontmatter_doubt(f"---\n{fm}\ntitle: X\n---\nbody\n"), fm)

    @unittest.skipUnless(m.yaml, "needs PyYAML")
    def test_block_scalars_the_reader_keeps_are_not_held(self):
        for fm in ("description: >\n  folded text", "description: |\n  line one\n  line two", "name: 'padded  '",
                   "timestamp: 2026-02-30"):
            self.assertIsNone(m._frontmatter_doubt(f"---\ntitle: X\n{fm}\n---\nbody\n"), fm)

    def test_without_pyyaml_every_multi_line_scalar_is_held(self):
        real, m.yaml = m.yaml, None
        try:
            self.assertIsNotNone(m._frontmatter_doubt("---\ndescription:\n  first part\n---\nb\n"))
            for fm in ("meta:\n  k: first\n    second", "tags:\n  - a", "description: |\n  # heading", 'title: "first\n# second"'):
                self.assertIsNotNone(m._frontmatter_doubt(f"---\n{fm}\n---\nb\n"), fm)
        finally:
            m.yaml = real

    @unittest.skipUnless(m.yaml, "needs PyYAML")
    def test_lists_and_nested_maps_are_not_held(self):
        self.assertIsNone(m._frontmatter_doubt("---\ntitle: X\ntags:\n  - a\n  - b\nmeta:\n  k: v\n---\nb\n"))


if __name__ == "__main__":
    unittest.main()
