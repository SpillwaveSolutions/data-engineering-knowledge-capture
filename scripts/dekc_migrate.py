#!/usr/bin/env python3
"""Migrate a DEKC bundle to OKF v0.3 with the shared second-brain-core migration.

DEKC does not fork the migration (planning-board #391). It adds one DEKC pass
before it and one declaration after it:

1. ``prepare`` fixes what only DEKC can prove, and nothing else:

   * DEKC catalog ``index.md`` pages and ``log.md``. DEKC wrote them, and the
     shared migration holds them because DEKC added ``tags``. The DEKC v0.3
     writers rewrite them with no frontmatter. The old frontmatter is kept,
     whole, in the same trailing ``x-sbc-legacy`` comment the shared migration
     writes. A page that would lose a body line is held unchanged.
   * Walk and grade records with ``status: completed`` or ``failed``. Those are
     run outcomes, not lifecycle words: ``status: stable`` and the word under
     ``x-dekc-run``. Only that one line changes.

2. The shared ``okf_migrate.py`` (second-brain-core) does the rest: YAML,
   trust, edges and lifecycle, all files or none, with its own checks.

3. ``declare`` runs OKF's own validator with no baseline. Only when the bundle
   has no error and no warning does it set ``okf_version: "0.3"`` on the root
   ``index.md`` (#368). It never declares a bundle that needs a legacy fallback.

Usage::

    dekc_migrate.py detect  --bundle knowledge            # exit 10 when work is left
    dekc_migrate.py prepare --bundle knowledge [--apply]  # DEKC pass, JSON report
    dekc_migrate.py sbc     --bundle knowledge -- plan --summary
    dekc_migrate.py declare --bundle knowledge [--apply]

``sbc`` finds second-brain-core from ``--sbc``, ``$SBC_ROOT``, or the plugin
cache next to this plugin, and passes the rest of the arguments to its
``okf_migrate.py``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dekc_common import (  # noqa: E402
    CATALOGS,
    RUN_KEY,
    RUN_WORDS,
    parse_frontmatter,
    refresh_catalog_index,
    upgrade_log,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VALIDATOR = ROOT / "tools" / "okf-conformance" / "validate.py"
_STATUS_LINE = re.compile(r"^status:[ \t]*(\S+)[ \t]*$", re.M)
_VERSION_LINE = re.compile(r"^okf_version:.*$", re.M)


_ENTRY = re.compile(r"^- \[.*\]\((/[^)\s]+)\)(?: · \S+)?$")


def _lines(text: str) -> Counter:
    """Non-blank lines. A catalog entry counts by its target: the renderer
    drops the layer note on catalogs a sibling plugin shares, and that note
    is derived from the concept's own ``layer``, so no fact is lost."""
    out = Counter()
    for line in text.splitlines():
        line = line.strip()
        if line:
            m = _ENTRY.match(line)
            out[("entry", m.group(1)) if m else line] += 1
    return out


def _body_lines(text: str) -> Counter:
    _, body = parse_frontmatter(text)
    return _lines(body)


def _prepare_index(bundle: Path, catalog: str) -> dict | None:
    index = bundle / catalog / "index.md"
    if not index.is_file():
        return None
    before = index.read_text(encoding="utf-8")
    if not before.startswith("---"):
        return None
    refresh_catalog_index(bundle, catalog)
    after = index.read_text(encoding="utf-8")
    lost = _body_lines(before) - _lines(after)
    if lost:
        index.write_text(before, encoding="utf-8")
        return {"path": f"{catalog}/index.md", "held": "a body line would be lost", "lines": len(lost)}
    return {"path": f"{catalog}/index.md", "changed": True}


def _prepare_log(bundle: Path) -> dict | None:
    log = bundle / "log.md"
    if not log.is_file():
        return None
    before = log.read_text(encoding="utf-8")
    if not before.startswith("---"):
        return None
    after = upgrade_log(before)
    lost = _body_lines(before) - _lines(after)
    if lost:
        return {"path": "log.md", "held": "a body line would be lost", "lines": len(lost)}
    log.write_text(after, encoding="utf-8")
    return {"path": "log.md", "changed": True}


def _prepare_run(path: Path, rel: str) -> dict | None:
    text = path.read_text(encoding="utf-8")
    fm, _ = parse_frontmatter(text)
    word = fm.get("status")
    if not (isinstance(word, str) and word.lower() in RUN_WORDS):
        return None
    if RUN_KEY in fm:
        return {"path": rel, "held": f"{RUN_KEY} is already set"}
    end = text.find("\n---", 3)
    head = text[:end]
    found = list(_STATUS_LINE.finditer(head))
    if len(found) != 1 or found[0].group(1) != word:
        return {"path": rel, "held": "status line is not one plain word"}
    m = found[0]
    new = text[: m.start()] + f"status: stable\n{RUN_KEY}: {word}" + text[m.end():]
    check, _ = parse_frontmatter(new)
    want = {**fm, "status": "stable", RUN_KEY: word}
    if check != want:
        return {"path": rel, "held": "frontmatter would not read back the same"}
    path.write_text(new, encoding="utf-8")
    return {"path": rel, "changed": True}


def prepare(bundle: Path, apply: bool) -> dict:
    """The DEKC pass. Dry run unless apply: it then writes nothing at all."""
    report: dict = {"bundle": str(bundle), "applied": apply, "changes": [], "holds": []}
    if not apply:
        for catalog in CATALOGS:
            index = bundle / catalog / "index.md"
            if index.is_file() and index.read_text(encoding="utf-8").startswith("---"):
                report["changes"].append({"path": f"{catalog}/index.md", "step": "index"})
        log = bundle / "log.md"
        if log.is_file() and log.read_text(encoding="utf-8").startswith("---"):
            report["changes"].append({"path": "log.md", "step": "log"})
        for path in sorted(bundle.rglob("*.md")):
            fm, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
            word = fm.get("status")
            if isinstance(word, str) and word.lower() in RUN_WORDS:
                report["changes"].append({"path": str(path.relative_to(bundle)), "step": "run"})
        return report
    results = [_prepare_index(bundle, c) for c in CATALOGS] + [_prepare_log(bundle)]
    for path in sorted(bundle.rglob("*.md")):
        if path.name in ("index.md", "log.md") or ".dekc" in path.parts:
            continue
        results.append(_prepare_run(path, str(path.relative_to(bundle))))
    for item in results:
        if item is None:
            continue
        (report["holds"] if "held" in item else report["changes"]).append(item)
    return report


def find_sbc(explicit: str | None = None) -> Path | None:
    """second-brain-core's scripts folder that has the v0.3 migration."""
    candidates = []
    for root in (explicit, os.environ.get("SBC_ROOT")):
        if root:
            candidates.append(Path(root).expanduser())
    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(ROOT)
    cache = Path(plugin_root).resolve().parent.parent / "second-brain-core"
    if cache.is_dir():
        def version(p: Path) -> tuple:
            return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", p.name))
        candidates.extend(sorted(cache.iterdir(), key=version, reverse=True))
    for root in candidates:
        if (root / "scripts" / "okf_migrate.py").is_file():
            return root / "scripts"
    return None


def validate(bundle: Path) -> tuple[int, int, str]:
    """(errors, warnings, summary line) from OKF's own validator, no baseline."""
    out = subprocess.run(
        [sys.executable, str(VALIDATOR), str(bundle)], capture_output=True, text=True, check=False
    ).stdout
    summary = out.strip().splitlines()[-1] if out.strip() else ""
    m = re.search(r"(\d+) errors?, (\d+) warnings?", summary)
    if not m:
        return -1, -1, summary or "validator printed nothing"
    return int(m.group(1)), int(m.group(2)), summary


def declare(bundle: Path, apply: bool) -> dict:
    index = bundle / "index.md"
    errors, warnings, summary = validate(bundle)
    report = {"bundle": str(bundle), "errors": errors, "warnings": warnings, "validator": summary}
    if errors != 0 or warnings != 0:
        report["declared"] = False
        report["reason"] = "the bundle is not strictly valid yet; nothing declared"
        return report
    text = index.read_text(encoding="utf-8")
    found = list(_VERSION_LINE.finditer(text[: text.find("\n---", 3)]))
    if len(found) > 1:
        report["declared"] = False
        report["reason"] = "root index.md has more than one okf_version line"
        return report
    if found and found[0].group(0) == 'okf_version: "0.3"':
        report["declared"] = True
        report["changed"] = False
        return report
    line = 'okf_version: "0.3"'
    new = (text[: found[0].start()] + line + text[found[0].end():]) if found else text.replace("---\n", f"---\n{line}\n", 1)
    if apply:
        index.write_text(new, encoding="utf-8")
        errors, warnings, summary = validate(bundle)
        if errors or warnings:
            index.write_text(text, encoding="utf-8")
            return {**report, "declared": False, "reason": f"declaring broke validation: {summary}"}
    report.update(declared=apply, changed=apply)
    return report


def detect(bundle: Path, sbc: Path | None) -> int:
    """Exit 10 when the bundle needs any step. Cheap on a declared bundle."""
    fm, _ = parse_frontmatter((bundle / "index.md").read_text(encoding="utf-8"))
    if str(fm.get("okf_version")) == "0.3":
        return 0
    pending = prepare(bundle, apply=False)["changes"]
    if pending:
        print(json.dumps({"needs_migration": True, "dekc_pending": len(pending)}))
        return 10
    if sbc is not None:
        rc = subprocess.run(
            [sys.executable, str(sbc / "okf_migrate.py"), "detect", "--quick", "--bundle", str(bundle)],
            capture_output=True, text=True, check=False,
        ).returncode
        if rc == 10:
            print(json.dumps({"needs_migration": True}))
            return 10
    errors, warnings, _ = validate(bundle)
    if errors == 0 and warnings == 0:
        print(json.dumps({"needs_migration": True, "declare": True}))
        return 10
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    passthrough: list[str] = []
    if "--" in argv:
        cut = argv.index("--")
        argv, passthrough = argv[:cut], argv[cut + 1:]
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("cmd", choices=["detect", "prepare", "sbc", "declare"])
    parser.add_argument("--bundle", default=os.environ.get("SECOND_BRAIN_ROOT", "knowledge"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--sbc", help="second-brain-core checkout or plugin folder")
    args = parser.parse_args(argv)
    bundle = Path(args.bundle).resolve()
    if not (bundle / "index.md").is_file():
        print(json.dumps({"error": f"no bundle at {bundle}"}))
        return 2
    if (bundle / ".okf-migrate-journal").exists() and args.cmd in ("prepare", "declare"):
        print(json.dumps({"error": "an interrupted migration left a journal; run: sbc -- recover"}))
        return 3
    sbc = find_sbc(args.sbc)
    if args.cmd == "detect":
        return detect(bundle, sbc)
    if args.cmd == "prepare":
        report = prepare(bundle, args.apply)
        print(json.dumps(report, indent=2))
        return 1 if report["holds"] else 0
    if args.cmd == "declare":
        report = declare(bundle, args.apply)
        print(json.dumps(report, indent=2))
        return 0 if report.get("declared") or (not args.apply and report["errors"] == 0 and report["warnings"] == 0) else 1
    if sbc is None:
        print(json.dumps({"error": "second-brain-core with okf_migrate.py not found",
                          "hint": "install second-brain-core, or pass --sbc / set SBC_ROOT"}))
        return 2
    cmd, *rest = passthrough or ["plan", "--summary"]
    return subprocess.run(
        [sys.executable, str(sbc / "okf_migrate.py"), cmd, "--bundle", str(bundle), *rest], check=False
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
