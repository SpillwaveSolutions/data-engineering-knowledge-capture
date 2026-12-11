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
import datetime
import json
import os
import re
import subprocess
import sys
from collections import Counter

from pathlib import Path

try:
    import yaml
except ImportError:  # the shared migration needs PyYAML; without it, doubt every multi-line value
    yaml = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dekc_common import (  # noqa: E402
    CATALOGS,
    FRONTMATTER_RE,
    RUN_KEY,
    RUN_WORDS,
    is_run_receipt,
    parse_frontmatter,
    render_catalog_index,
    upgrade_log,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VALIDATOR = ROOT / "tools" / "okf-conformance" / "validate.py"
_STATUS_LINE = re.compile(r"^status:[ \t]*(\S+)[ \t]*$", re.M)
_VERSION_LINE = re.compile(r"^okf_version:.*$", re.M)


_ENTRY = re.compile(r"^(- \[.*\]\(/[^)\s]+\))(?: · \S+)?$")


def _lines(text: str) -> Counter:
    """Non-blank lines. A catalog entry counts with its label and target, so a
    changed label is a lost line. Only the layer note may go: the renderer drops
    it on catalogs a sibling plugin shares, and it comes from the concept's own
    ``layer``, so no fact is lost."""
    out = Counter()
    for line in text.splitlines():
        line = line.strip()
        if line:
            m = _ENTRY.match(line)
            out[m.group(1) if m else line] += 1
    return out


def _body_lines(text: str) -> Counter:
    _, body = parse_frontmatter(text)
    return _lines(body)


_TOP_KEY = re.compile(r"^([A-Za-z_][\w.-]*)[ \t]*:(?:[ \t]|$)")


def _frontmatter_doubt(text: str) -> str | None:
    """Why the lenient reader may not hold all of this frontmatter, or None.

    The migration moves a legacy page's frontmatter into a comment. A duplicate
    key or a line the reader cannot place would be lost there, so hold it."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return None
    fm, _ = parse_frontmatter(text)
    keys: list[str] = []
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        if line[:1] in (" ", "\t", "-"):
            if not keys:
                return f"frontmatter line before the first key: {line[:40]!r}"
            if yaml is None:
                # ponytail: without a reference parser, hold every multi-line value; install PyYAML to migrate them
                return f"frontmatter value of {keys[-1]!r} spans lines (install PyYAML to check it)"
            continue
        if line.startswith("#"):
            continue
        found = _TOP_KEY.match(line)
        raw = line[found.end():].strip() if found else ""
        if yaml is None and raw[:1] in ("'", '"') and (len(raw) < 2 or raw[-1] != raw[0]):
            return f"frontmatter value of {found.group(1)!r} opens a quote it does not close"
        val = fm.get(found.group(1)) if found else None
        if isinstance(val, (int, float)) and not isinstance(val, bool) and str(val) != raw:
            return f"frontmatter number {found.group(1)!r} would not keep its text {raw[:20]!r}"
        if not found:
            return f"frontmatter line the reader cannot place: {line[:40]!r}"
        keys.append(found.group(1))
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    if dupes:
        return f"duplicate frontmatter key: {', '.join(dupes)}"
    if set(fm) != set(keys):
        return "frontmatter would not read back the same"
    if yaml is not None:
        # #391 review: the lenient reader can drop wrapped, nested or list text
        # without an error. YAML is the reference: hold on any difference.
        try:
            same = _plain(yaml.load(m.group(1), Loader=_StrictLoader)) == _plain(fm)
        except Exception as exc:  # bad YAML, an invalid date, a duplicate or recursive key: hold
            return f"frontmatter YAML check failed: {type(exc).__name__}"
        if not same:
            return "the reader would drop or change frontmatter text"
    return None


if yaml is not None:
    class _StrictLoader(yaml.BaseLoader):
        """Reads every scalar as its source text, and refuses a duplicate key at any depth and any alias."""

        def construct_mapping(self, node, deep=False):
            keys = [self.construct_object(k, deep=True) for k, _ in node.value]
            if len(keys) != len(set(map(str, keys))):
                raise ValueError("duplicate key")
            return super().construct_mapping(node, deep)

        def compose_node(self, parent, index):
            if self.check_event(yaml.AliasEvent):
                raise ValueError("alias")
            return super().compose_node(parent, index)


def _plain(value):
    """Compare YAML and the lenient reader as text: dates, numbers, and bools become strings."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, str):
        return value[:-1] if value.endswith("\n") else value  # a | or > block keeps one final newline
    return str(value)


def _plan_index(bundle: Path, catalog: str) -> tuple[dict, Path, str] | None:
    index = bundle / catalog / "index.md"
    if not index.is_file() or not index.read_text(encoding="utf-8").startswith("---"):
        return None
    rel = f"{catalog}/index.md"
    doubt = _frontmatter_doubt(index.read_text(encoding="utf-8"))
    if doubt:
        return {"path": rel, "held": doubt}, index, ""
    try:
        found = render_catalog_index(bundle, catalog, upgrade=True)
    except ValueError as exc:
        return {"path": rel, "held": str(exc)}, index, ""
    if found is None:
        return None
    _, before, after = found
    lost = _body_lines(before) - _lines(after)
    if lost:
        return {"path": rel, "held": "a body line would be lost", "lines": sum(lost.values())}, index, ""
    return {"path": rel, "step": "index"}, index, after


def _plan_log(bundle: Path) -> tuple[dict, Path, str] | None:
    log = bundle / "log.md"
    if not log.is_file():
        return None
    before = log.read_text(encoding="utf-8")
    if not before.startswith("---"):
        return None
    doubt = _frontmatter_doubt(before)
    if doubt:
        return {"path": "log.md", "held": doubt}, log, ""
    try:
        after = upgrade_log(before)
    except ValueError as exc:
        return {"path": "log.md", "held": str(exc)}, log, ""
    lost = _body_lines(before) - _lines(after)
    if lost:
        return {"path": "log.md", "held": "a body line would be lost", "lines": sum(lost.values())}, log, ""
    return {"path": "log.md", "step": "log"}, log, after


def _plan_run(path: Path, rel: str) -> tuple[dict, Path, str] | None:
    text = path.read_text(encoding="utf-8")
    fm, _ = parse_frontmatter(text)
    word = fm.get("status")
    if not (isinstance(word, str) and word.lower() in RUN_WORDS):
        return None
    if not is_run_receipt(fm):
        return {"path": rel, "held": f"status {word!r} on a concept that is not a walk or grade receipt"}, path, ""
    if RUN_KEY in fm:
        return {"path": rel, "held": f"{RUN_KEY} is already set"}, path, ""
    head = text[: text.find("\n---", 3)]
    found = list(_STATUS_LINE.finditer(head))
    if len(found) != 1 or found[0].group(1) != word:
        return {"path": rel, "held": "status line is not one plain word"}, path, ""
    m = found[0]
    new = text[: m.start()] + f"status: stable\n{RUN_KEY}: {word}" + text[m.end():]
    check, _ = parse_frontmatter(new)
    if check != {**fm, "status": "stable", RUN_KEY: word}:
        return {"path": rel, "held": "frontmatter would not read back the same"}, path, ""
    return {"path": rel, "step": "run"}, path, new


def prepare(bundle: Path, apply: bool) -> dict:
    """The DEKC pass. It plans every change in memory first, with the same
    files and the same holds in a dry run and in apply. Apply then writes only
    the planned changes; a held file is never written."""
    report: dict = {"bundle": str(bundle), "applied": apply, "changes": [], "holds": []}
    plans = [_plan_index(bundle, c) for c in CATALOGS] + [_plan_log(bundle)]
    for path in sorted(bundle.rglob("*.md")):
        if path.name in ("index.md", "log.md") or any(p.startswith(".") for p in path.relative_to(bundle).parts):
            continue
        if path.is_file():
            plans.append(_plan_run(path, str(path.relative_to(bundle))))
    for plan in plans:
        if plan is None:
            continue
        item, path, text = plan
        if "held" in item:
            report["holds"].append(item)
            continue
        if apply:
            path.write_text(text, encoding="utf-8")
        report["changes"].append(item)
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


_CORE_VERSION_HOLD = re.compile(
    r"legacy writer spelling is ambiguous: ambiguous legacy spelling of okf_version at line \d+")


def _open_work(bundle: Path, sbc: Path | None) -> str | None:
    """Why the migration is not finished, or None. A held record may still pass
    the validator (unknown keys are only info), so check the plans too."""
    plan = prepare(bundle, apply=False)
    if plan["holds"] or plan["changes"]:
        return f"the DEKC pass has {len(plan['holds'])} held and {len(plan['changes'])} pending pages"
    if sbc is None:
        return "second-brain-core is not installed, so its plan cannot be checked"
    proc = subprocess.run(
        [sys.executable, str(sbc / "okf_migrate.py"), "plan", "--bundle", str(bundle)],
        capture_output=True, text=True, check=False,
    )
    try:
        shared = json.loads(proc.stdout)
    except json.JSONDecodeError:
        shared = None
    # Fail closed (#391 review): exit 0 is clean and exit 1 means holds; any other
    # exit, or an error report, is open work, never "no holds".
    if not isinstance(shared, dict):
        return f"the shared plan failed (exit {proc.returncode}): {proc.stderr.strip()[-200:] or 'no report'}"
    failed = [k for k in ("error", "rollback", "warning") if shared.get(k)]
    if proc.returncode not in (0, 1) or failed:
        why = f"{failed[0]}: {str(shared[failed[0]])[:200]}" if failed else "no error key"
        return f"the shared plan failed (exit {proc.returncode}): {why}"
    holds, changed, held = shared.get("holds"), shared.get("changed"), shared.get("held")
    counts = (changed, held)
    if not isinstance(holds, list) or not all(isinstance(h, dict) for h in holds) \
            or not all(isinstance(c, int) and not isinstance(c, bool) for c in counts) or held != len(holds):
        return "the shared plan failed: its report has no consistent holds list and counts"
    if (proc.returncode == 1) != bool(holds):
        return f"the shared plan failed: exit {proc.returncode} does not match {len(holds)} holds"
    # The root okf_version line is the one hold that declare itself resolves.
    # Core holds it even after declare, so declare refuses a commented line itself.
    holds = [h for h in holds
             if not (h.get("path") == "/index.md" and _CORE_VERSION_HOLD.fullmatch(str(h.get("reason"))))]
    if holds or shared.get("changed"):
        return f"the shared plan has {len(holds)} held and {shared.get('changed')} pending files"
    return None


def declare(bundle: Path, apply: bool, sbc: Path | None = None) -> dict:
    index = bundle / "index.md"
    errors, warnings, summary = validate(bundle)
    report = {"bundle": str(bundle), "errors": errors, "warnings": warnings, "validator": summary}
    open_work = _open_work(bundle, sbc)
    if open_work:
        report["declared"] = False
        report["reason"] = f"{open_work}; nothing declared"
        return report
    if errors != 0 or warnings != 0:
        report["declared"] = False
        report["reason"] = "the bundle is not strictly valid yet; nothing declared"
        return report
    text = index.read_text(encoding="utf-8")
    if not text.startswith("---\n") or text.find("\n---", 3) < 0:
        report["declared"] = False
        report["reason"] = "root index.md has no frontmatter; nothing declared"
        return report
    found = list(_VERSION_LINE.finditer(text[: text.find("\n---", 3)]))
    if len(found) > 1:
        report["declared"] = False
        report["reason"] = "root index.md has more than one okf_version line"
        return report
    if found and "#" in found[0].group(0):
        report["declared"] = False
        report["reason"] = "root okf_version line has a comment; edit it by hand"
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
    if sbc is None:
        # Not valid yet, and the shared migration is not installed to say why.
        print(json.dumps({"needs_migration": True, "sbc_missing": True}))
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
        report = declare(bundle, args.apply, sbc)
        print(json.dumps(report, indent=2))
        return 0 if report.get("declared") or (not args.apply and "reason" not in report) else 1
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
