#!/usr/bin/env python3
"""Shared helpers for Data Engineering Knowledge Capture (DEKC).

DEKC extends Project Knowledge Capture (PKC) and stores everything as OKF
concepts (Markdown + YAML frontmatter). It specializes catalogs for data
platforms: schemas, tables, views, queries, lineage, medallion layers,
semantic models, SQL/DAX, dashboards, diagrams/wireframes (Mermaid/PlantUML), data lakes/marts/catalogs, DQ rules, business objects, and glossary.
"""

from __future__ import annotations

import argparse
import contextvars
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Shared OKF v0.3 helpers, copied byte for byte from second-brain-core
# v0.4.0 (0c45aec). Do not edit them here.
from okf_edges import edge_target, mirror_body, strip_mirror, transition_links  # noqa: E402
from okf_lifecycle import RECORD_KEY, write_status  # noqa: E402
from okf_v03 import dump_frontmatter as _dump_v03  # noqa: E402

# OKF v0.3 trust and lifecycle (planning-board #365, #366).
# A capture that read SQL, columns or a source URI checked the asset itself.
# That is a machine check, so it is recorded under this actor, never under
# the session's own (possibly human:) identity.
EVIDENCE_ACTOR = "dekc-evidence/1"
# Writes with no claimed identity (bundle scaffolding) are by this actor.
SCAFFOLD_ACTOR = "dekc-init/1"
# Walk and grade run outcomes are not lifecycle words. They move here.
RUN_KEY = "x-dekc-run"
MIGRATION_ACTOR = "okf-migrate/0.3"
RUN_WORDS = ("completed", "failed")
# The only concepts whose status word is a run outcome: walk and grade receipts.
RUN_RECEIPT_ROLES = ("data-lake-walker", "dekc_grade_automated")
_MEANING_SKIP = {"generated", "verified", "timestamp", "author"}

CATALOGS = (
    "sources",
    "lakes",
    "marts",
    "catalogs",
    "domains",
    "products",
    "streams",
    "storage",
    "layers",
    "schemas",
    "tables",
    "views",
    "queries",
    "columns",
    "sql",
    "dax",
    "transformations",
    "workflows",
    "ingestion",
    "lineage",
    "contracts",
    "quality",
    "semantic",
    "metrics",
    "reports",
    "dashboards",
    "diagrams",
    "wireframes",
    "business-objects",
    "glossary",
    "packs",
    "agents",
    "write-events",
)

TYPE_TO_DIR = {
    "SourceSystem": "sources",
    "DataLake": "lakes",
    "DataMart": "marts",
    "DataCatalog": "catalogs",
    "DataDomain": "domains",
    "DataProduct": "products",
    "Stream": "streams",
    "StorageLocation": "storage",
    "Layer": "layers",
    "Schema": "schemas",
    "Table": "tables",
    "View": "views",
    "Query": "queries",
    "Column": "columns",
    "SqlArtifact": "sql",
    "DaxArtifact": "dax",
    "Transformation": "transformations",
    "Workflow": "workflows",
    "IngestionJob": "ingestion",
    "LineagePath": "lineage",
    "DataContract": "contracts",
    "DQRule": "quality",
    "SemanticModel": "semantic",
    "Metric": "metrics",
    "Report": "reports",
    "Dashboard": "dashboards",
    "Diagram": "diagrams",
    "Wireframe": "wireframes",
    "BusinessObject": "business-objects",
    "GlossaryTerm": "glossary",
    "ContextPack": "packs",
    "AgentNode": "agents",
    "Dataset": "tables",
    "DesignPattern": "packs",
    "WriteEvent": "write-events",
}

DEFAULT_RELATIONS = (
    "depends_on",
    "routes_to",
    "implements",
    "documents",
    "uses",
    "owns",
    "supersedes",
    "related_to",
    "tracks",
    "maps_to",
    "lands_as",
    "feeds",
    "transforms_to",
    "promotes_to",
    "derived_from",
    "reads_from",
    "writes_to",
    "defines",
    "contains",
    "queries",
    "joins",
    "models",
    "measures",
    "visualizes",
    "part_of_mart",
    "part_of_lake",
    "quality_of",
    "validates",
    "ingested_by",
    "lands_into",
    "ingests_from",
    "consumes_stream",
    "publishes",
    "belongs_to_domain",
    "cataloged_in",
    "stored_in",
    "documents_diagram",
    "implements_contract",
    "glosses",
    "businessizes",
    "sourced_from",
    "layered_as",
    "computes",
    "aggregates",
    "refreshes",
)

LAYER_ORDER = ("raw", "bronze", "silver", "gold", "platinum")

SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"(?i)\b(sk|pk|api[_-]?key|token|secret|password|passwd|pwd)[-_]?[a-z0-9]*\s*[:=]\s*['\"]?[^\s'\"\n]{8,}"
        ),
        "[REDACTED_SECRET]",
    ),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{10,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
]

PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (
        re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b"),
        "[REDACTED_PHONE]",
    ),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def slugify(text: str, max_len: int = 80) -> str:
    """Stable filename slug.

    `|` is kept as a `pipe` token so ``Operations | Executive`` and
    ``Operations  Executive`` (two spaces) do not collide (#29).
    """
    text = text.strip().lower().replace("_", "-")
    text = text.replace("|", "-pipe-")
    text = re.sub(r"[^\w\s.-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[.\s_]+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    if not text:
        text = "untitled"
    return text[:max_len].rstrip("-")


DEKC_OWNED_TYPES = frozenset(
    {
        "BusinessObject",
        "Column",
        "DQRule",
        "Dashboard",
        "DataCatalog",
        "DataContract",
        "DataDomain",
        "DataLake",
        "DataMart",
        "DataProduct",
        "Dataset",
        "DaxArtifact",
        "DesignPattern",
        "GlossaryTerm",
        "IngestionJob",
        "Layer",
        "LineagePath",
        "Metric",
        "Query",
        "Report",
        "Schema",
        "SemanticModel",
        "SourceSystem",
        "SqlArtifact",
        "StorageLocation",
        "Stream",
        "Table",
        "Transformation",
        "View",
    }
)

VIEW_NAME_RE = re.compile(r"(?i)^(x[_-]?)?vw[_-]?")


def looks_like_view(name: str, sql: str = "", kind: str | None = None) -> bool:
    """Warehouse gold `vw*` / `x_vw*` and CREATE VIEW are Views, not Tables (#42)."""
    k = (kind or "auto").strip().lower()
    if k == "view":
        return True
    if k == "table":
        return False
    if sql and re.search(r"(?i)create\s+(or\s+replace\s+)?view\b", sql):
        return True
    return bool(VIEW_NAME_RE.search((name or "").strip()))


def capture_verified(*, verified: bool | None, sql: str = "", columns: Any = None, evidence: bool = False) -> bool:
    """Existence-only captures default unverified. SQL/columns/evidence auto-verify (#30)."""
    if verified is not None:
        return bool(verified)
    return bool(sql) or bool(columns) or evidence


def capture_truth_state(verified: bool, truth_state: str = "") -> str:
    if truth_state:
        return truth_state
    return "current" if verified else "snapshot"


def attach_identity(fm: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """Copy optional Fabric / Power BI identity keys when non-empty (#41)."""
    mapping = {
        "fabric_item_id": ("fabric_item_id", "fabric_id", "id"),
        "fabric_workspace": ("fabric_workspace", "workspace"),
        "fabric_workspace_id": ("fabric_workspace_id", "workspace_id"),
        "pbi_dataset_id": ("pbi_dataset_id", "dataset_id"),
        "datasources_status": ("datasources_status",),
        "fabric_type": ("fabric_type",),
    }
    for dest, keys in mapping.items():
        for k in keys:
            val = fields.get(k)
            if val not in (None, ""):
                fm[dest] = val
                break
    return fm


def slug_for_capture(
    name: str,
    *,
    slug: str = "",
    fabric_item_id: str = "",
    prefix: str = "",
    max_len: int = 80,
) -> str:
    if slug:
        return slugify(slug, max_len=max_len)
    base = slugify(f"{prefix}-{name}" if prefix else name, max_len=max_len if not fabric_item_id else max_len - 9)
    if fabric_item_id:
        short = re.sub(r"[^a-fA-F0-9]", "", fabric_item_id)[:8].lower()
        if short:
            return slugify(f"{base}-{short}", max_len=max_len)
    return base


def write_events_enabled(explicit: bool | None = None) -> bool:
    """WriteEvents are opt-in. Default off so bulk capture does not flood git (#37)."""
    if explicit is not None:
        return bool(explicit)
    val = (os.environ.get("DEKC_WRITE_EVENTS") or "0").strip().lower()
    return val in ("1", "true", "yes", "on")


def as_text(value: Any) -> str:
    """Coerce frontmatter fields to str so mixed-bundle dicts cannot crash graders (#27)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return ""
    return str(value)


def iter_typed_edges(fm: dict[str, Any]) -> list[tuple[str, str]]:
    """Yield (target, rel) from OKF `links[]` and PKC `rel:` maps (#40)."""
    out: list[tuple[str, str]] = []
    for link in fm.get("links") or []:
        if isinstance(link, dict):
            tgt = edge_target(link) or ""
            if tgt:
                out.append((tgt, link.get("rel") or "related_to"))
        elif isinstance(link, str) and link:
            out.append((link, "related_to"))
    rel_map = fm.get("rel")
    if isinstance(rel_map, dict):
        for rel, targets in rel_map.items():
            if isinstance(targets, str):
                targets = [targets]
            if not isinstance(targets, list):
                continue
            for t in targets:
                if isinstance(t, str) and t:
                    tgt = t if t.startswith("/") else "/" + t.lstrip("/")
                    out.append((tgt, rel))
                elif isinstance(t, dict) and edge_target(t):
                    out.append((edge_target(t), rel))
    return out


def scrub_text(text: str, *, pii: bool = True, secrets: bool = True) -> tuple[str, list[str]]:
    found: list[str] = []
    out = text
    if secrets:
        for pat, repl in SECRET_PATTERNS:
            if pat.search(out):
                found.append(repl)
            out = pat.sub(repl, out)
    if pii:
        for pat, repl in PII_PATTERNS:
            if pat.search(out):
                found.append(repl)
            out = pat.sub(repl, out)
    labels: list[str] = []
    seen: set[str] = set()
    for f in found:
        if f not in seen:
            seen.add(f)
            labels.append(f)
    return out, labels


def _fold_block(lines: list[str]) -> str:
    """YAML `>` folding: newlines → spaces, blank lines → paragraph breaks."""
    paragraphs: list[str] = []
    para: list[str] = []
    for line in lines:
        if line == "":
            if para:
                paragraphs.append(" ".join(para))
                para = []
            # keep paragraph break; consecutive blanks collapse later
            if paragraphs and paragraphs[-1] != "":
                paragraphs.append("")
        else:
            para.append(line.rstrip())
    if para:
        paragraphs.append(" ".join(para))
    while paragraphs and paragraphs[-1] == "":
        paragraphs.pop()
    return "\n\n".join(p for p in paragraphs if p != "" or True).replace("\n\n\n", "\n\n").strip()


def _read_block_scalar(
    lines: list[str], start: int, parent_indent: int, *, folded: bool
) -> tuple[str, int]:
    """Collect a `|` / `>` block. Returns (value, next_index)."""
    i = start
    collected: list[str] = []
    content_indent: int | None = None
    while i < len(lines):
        raw = lines[i]
        if not raw.strip():
            if content_indent is None:
                i += 1
                continue
            collected.append("")
            i += 1
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent <= parent_indent:
            break
        if content_indent is None:
            content_indent = indent
        collected.append(raw[content_indent:] if len(raw) >= content_indent else raw.lstrip())
        i += 1
    while collected and collected[-1] == "":
        collected.pop()
    if folded:
        return _fold_block(collected), i
    return "\n".join(collected), i


def _is_block_scalar(v: str) -> str | None:
    """Return 'folded' / 'literal' / None. Accepts `>`, `|`, `>-`, `|+`, etc."""
    if not v:
        return None
    m = re.match(r"^([|>])[+-]?\d*$", v)
    if not m:
        return None
    return "folded" if m.group(1) == ">" else "literal"


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Minimal YAML subset parser (maps, lists, scalars) — no PyYAML required.

    Supports OKF frontmatter list shapes::

        links:
        - target: /tables/foo.md
          rel: feeds

    And PKC folded/literal scalars (#26)::

        description: >
          Graph mailbox collection lands outlook_messages.
        rel:
          related_to:
            - /tables/outlook-messages.md
    """
    raw_lines = text.splitlines()
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    pending_key: str | None = None
    pending_indent = -1
    i = 0
    n = len(raw_lines)

    while i < n:
        raw = raw_lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()

        if line.startswith("- "):
            item = line[2:].strip()
            while len(stack) > 1 and isinstance(stack[-1][1], dict) and stack[-1][0] >= indent:
                if stack[-1][0] < 0:
                    break
                stack.pop()
            parent = stack[-1][1]

            if pending_key is not None and indent >= pending_indent:
                owner = None
                for _ind, node in reversed(stack):
                    if isinstance(node, dict) and pending_key in node:
                        owner = node
                        break
                if owner is None and isinstance(parent, dict):
                    owner = parent
                if owner is not None:
                    existing = owner.get(pending_key)
                    if isinstance(existing, list):
                        lst = existing
                    else:
                        lst = []
                        owner[pending_key] = lst
                    while len(stack) > 1 and stack[-1][1] is existing:
                        stack.pop()
                    stack.append((indent, lst))
                    parent = lst
                    pending_key = None

            if isinstance(parent, dict) and len(parent) == 0 and len(stack) >= 2:
                grand = stack[-2][1]
                empty = parent
                if isinstance(grand, dict):
                    for gk, gv in list(grand.items()):
                        if gv is empty:
                            lst = []
                            grand[gk] = lst
                            stack.pop()
                            stack.append((indent, lst))
                            parent = lst
                            pending_key = None
                            break

            if not isinstance(parent, list):
                i += 1
                continue

            if ":" in item and not item.startswith(("{", '"', "'")):
                k, _, v = item.partition(":")
                k, v = k.strip(), v.strip()
                style = _is_block_scalar(v)
                obj: dict[str, Any]
                if style:
                    block, i = _read_block_scalar(
                        raw_lines, i + 1, indent, folded=style == "folded"
                    )
                    obj = {k: block}
                    parent.append(obj)
                    stack.append((indent, obj))
                    continue
                obj = {k: _scalar(v) if v else None}
                parent.append(obj)
                stack.append((indent, obj))
            else:
                parent.append(_scalar(item))
            i += 1
            continue

        if ":" not in line:
            i += 1
            continue
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()

        parent = stack[-1][1]

        if isinstance(parent, dict) and len(stack) >= 2 and isinstance(stack[-2][1], list):
            item_indent = stack[-1][0]
            if indent > item_indent:
                style = _is_block_scalar(v)
                if style:
                    block, i = _read_block_scalar(
                        raw_lines, i + 1, indent, folded=style == "folded"
                    )
                    parent[k] = block
                    pending_key = None
                    continue
                if v == "":
                    child: dict[str, Any] = {}
                    parent[k] = child
                    stack.append((indent, child))
                    pending_key = k
                    pending_indent = indent
                elif v.startswith("[") and v.endswith("]"):
                    inner = v[1:-1].strip()
                    items = [_scalar(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
                    parent[k] = items
                    pending_key = None
                else:
                    parent[k] = _scalar(v)
                    pending_key = None
                i += 1
                continue

        while len(stack) > 1:
            top_ind, top = stack[-1]
            if isinstance(top, dict) and len(stack) >= 2 and isinstance(stack[-2][1], list):
                if indent <= top_ind:
                    stack.pop()
                    continue
            if isinstance(top, list) and indent <= top_ind:
                stack.pop()
                continue
            # A nested map ends at a key no deeper than its own key. Without
            # this, `generated: {by, at}` in block style swallowed every
            # later top-level key (OKF v0.3 trust shapes, #365).
            if isinstance(top, dict) and top_ind >= 0 and indent <= top_ind:
                stack.pop()
                continue
            if top_ind > indent:
                stack.pop()
                continue
            break
        parent = stack[-1][1]

        if isinstance(parent, list):
            i += 1
            continue

        if not isinstance(parent, dict):
            i += 1
            continue

        style = _is_block_scalar(v)
        if style:
            block, i = _read_block_scalar(
                raw_lines, i + 1, indent, folded=style == "folded"
            )
            parent[k] = block
            pending_key = None
            continue
        if v == "":
            child = {}
            parent[k] = child
            stack.append((indent, child))
            pending_key = k
            pending_indent = indent
        elif v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            items = [_scalar(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
            parent[k] = items
            pending_key = None
        else:
            parent[k] = _scalar(v)
            pending_key = None
        i += 1
    return root



def _unescape(s: str) -> str:
    """Reverse the escaping the dumper applies to a quoted scalar.

    Without this, `parse(dump(x)) != x` for any value containing a quote or a
    backslash: the dumper escapes, the reader only strips the quotes, and every
    read-modify-write cycle re-escapes what was already escaped. Backslash count
    doubles per pass, so a script that edits one field corrupts every quoted
    string in the file -- and `write_concept` and `refresh_catalog_index` both
    do exactly that read-modify-write.

    Self-concealing: reading the file back with this same parser returns a value
    that looks right, so the damage lives only in the bytes on disk.

    Single-pass, so a literal backslash-quote in the source survives intact.
    """
    out: list[str] = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] in ('"', "'", "\\"):
            out.append(s[i + 1])
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def _scalar(v: str) -> Any:
    if v in ("true", "True"):
        return True
    if v in ("false", "False"):
        return False
    if v in ("null", "Null", "~", ""):
        return None
    if v == "{}":
        return {}
    if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
        # The shared writer escapes with JSON rules (\n, \t, \uXXXX).
        try:
            decoded = json.loads(v)
        except json.JSONDecodeError:
            return _unescape(v[1:-1])
        return decoded if isinstance(decoded, str) else _unescape(v[1:-1])
    if len(v) >= 2 and v.startswith("'") and v.endswith("'"):
        return _unescape(v[1:-1])
    try:
        if "." in v:
            return float(v)
        return int(v)
    except ValueError:
        return v


def load_config(repo_root: Path) -> dict[str, Any]:
    for path in (
        repo_root / ".dekc" / "config.yml",
        repo_root / ".dekc" / "config.yaml",
        repo_root / ".pkc" / "config.yml",
        repo_root / ".work" / "config.yml",
    ):
        if path.is_file():
            data = _parse_simple_yaml(path.read_text(encoding="utf-8"))
            return data.get("dekc") or data.get("pkc") or {}
    return {}


def resolve_knowledge_root(repo_root: Path, override: str | None = None, *, strict: bool = False) -> Path:
    """The bundle to use. ``strict`` (search, #406): never fall through to
    another folder such as ``sample-knowledge/``; return the intended root so
    the caller's "bundle not found" check fires."""
    if override:
        root = Path(override)
        return root if root.is_absolute() else (repo_root / root)
    cfg = load_config(repo_root)
    name = cfg.get("knowledge_root") or "knowledge"
    intended = repo_root / name
    if strict:
        return intended
    for candidate in (
        intended,
        repo_root / "sample-knowledge",
        repo_root / ".okf",
        repo_root / "knowledge",
    ):
        if candidate.is_dir() and (candidate / "index.md").is_file():
            # Say so when we did NOT land on the intended root. There are 16
            # call sites and only dekc_doctor announced the bundle it used, so
            # with any other command you could not tell. This repo ships a
            # sample-knowledge/, so a capture run inside a clone before
            # initializing a bundle silently wrote there.
            if candidate != intended:
                print(
                    f"dekc: '{intended}' is not an initialized bundle; "
                    f"using '{candidate}' instead. Pass --bundle to be explicit.",
                    file=sys.stderr,
                )
            return candidate
    return repo_root / name


def path_for_type(type_name: str, slug: str) -> str:
    directory = TYPE_TO_DIR.get(type_name, "tables")
    return f"{directory}/{slug}.md"


def concept_ref(target: str, default_catalog: str = "tables") -> str:
    t = target.strip()
    if t.startswith("/"):
        return t
    if "/" in t and t.endswith(".md"):
        return "/" + t.lstrip("/")
    if t.endswith(".md"):
        return f"/{default_catalog}/{slugify(t[:-3])}.md"
    return f"/{default_catalog}/{slugify(t)}.md"


def resolve_concept_ref(
    bundle: Path | None,
    target: str,
    default_catalog: str = "tables",
) -> str:
    """Resolve a name or path. Absolute paths win; else search catalogs (#32, #41)."""
    t = target.strip()
    if t.startswith("/") or ("/" in t and t.endswith(".md")):
        return concept_ref(t, default_catalog)
    if bundle is None:
        return concept_ref(t, default_catalog)
    slug = slugify(t)
    catalogs = [
        default_catalog,
        "tables",
        "views",
        "lakes",
        "semantic",
        "reports",
        "dashboards",
        "sources",
        "ingestion",
        "metrics",
        "layers",
    ]
    seen: set[str] = set()
    for cat in catalogs:
        if cat in seen:
            continue
        seen.add(cat)
        d = bundle / cat
        if not d.is_dir():
            continue
        exact = d / f"{slug}.md"
        if exact.is_file():
            return f"/{cat}/{exact.name}"
        for p in d.glob("*.md"):
            if p.name == "index.md":
                continue
            if p.stem == slug or p.stem.endswith("-" + slug):
                return f"/{cat}/{p.name}"
    return concept_ref(t, default_catalog)


def dump_frontmatter(fm: dict[str, Any]) -> str:
    """YAML-safe frontmatter (OKF v0.3 section 4, #363), via the shared writer."""
    # Fail closed on corrupted description maps (#26): never write a nested
    # description back out and swallow timestamp/rel/status.
    safe = dict(fm)
    desc = safe.get("description")
    if desc is not None and not isinstance(desc, str):
        safe["description"] = as_text(desc)
    return _dump_v03(safe)


FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    fm = _parse_simple_yaml(m.group(1))
    body = text[m.end() :]
    return fm, body


def same_identity(old_fm: dict[str, Any], new_fm: dict[str, Any]) -> bool:
    old_id = old_fm.get("fabric_item_id") or ""
    new_id = new_fm.get("fabric_item_id") or ""
    if old_id and new_id:
        return old_id == new_id
    return (old_fm.get("title") or "") == (new_fm.get("title") or "")


def unique_rel_path(bundle: Path, rel_path: str, frontmatter: dict[str, Any]) -> str:
    """If dest exists with a different title / fabric_item_id, suffix -2, -3 (#29)."""
    rel_path = rel_path.lstrip("/")
    path = Path(rel_path)
    stem, suffix, parent = path.stem, path.suffix, path.parent
    candidate = rel_path
    n = 2
    while n <= 50:
        dest = bundle / candidate
        if not dest.is_file():
            return candidate
        old_fm, _ = parse_frontmatter(dest.read_text(encoding="utf-8"))
        if same_identity(old_fm, frontmatter):
            return candidate
        candidate = str(parent / f"{stem}-{n}{suffix}")
        n += 1
    return candidate


def _moment(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        text += "T00:00:00+00:00"
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _after_events(at: str, events: list[Any]) -> str:
    """A changed meaning makes every earlier review stale: move past the newest one."""
    moment, latest = _moment(at), None
    for event in events:
        when = _moment(event.get("at")) if isinstance(event, dict) else None
        if when is not None and (latest is None or when > latest):
            latest = when
    if moment is None or latest is None or latest < moment:
        return at
    return (latest + timedelta(seconds=1)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _event_list(value: Any) -> list[Any]:
    """``verified`` as a list of events. OKF also accepts one mapping."""
    if isinstance(value, dict):
        return [value]
    return list(value) if isinstance(value, list) else []


def is_run_receipt(fm: dict[str, Any]) -> bool:
    """A walk or grade receipt: the one place where completed/failed is a run outcome."""
    return fm.get("type") == "AgentNode" and fm.get("role") in RUN_RECEIPT_ROLES


def to_v03(fm: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """Turn a writer's legacy dict into OKF v0.3 shapes (#365, #366, #369).

    The writers keep building ``timestamp``, ``author``, boolean ``generated``
    and ``verified``, and ``status: active``. One conversion at write time
    covers them all:

    * ``generated: {by, at}``. ``by`` is the claimed author, else the
      scaffolding actor. ``at`` is the legacy timestamp, else now.
    * ``verified: true`` becomes an event by ``EVIDENCE_ACTOR``, never a
      ``human:`` one. Earlier events in ``previous`` are kept as history.
    * ``status`` maps to draft, stable or deprecated. A record word other
      than ``active`` stays under ``x-sbc-record``. Run outcomes move to
      ``x-dekc-run``. An unknown word raises: callers must not guess.
    * Each link carries ``target`` and ``to`` for one release.
    * ``x-`` keys of ``previous`` that the writer did not set are kept.
    """
    out = dict(fm)
    previous = previous or {}
    author = out.pop("author", None)
    stamp = out.pop("timestamp", None)
    generated = out.pop("generated", None)
    verified = out.pop("verified", None)
    word = out.get("status")
    if isinstance(word, str) and word.strip().lower() in RUN_WORDS:
        if not is_run_receipt(out):
            raise ValueError(f"status {word!r} on a concept that is not a walk or grade receipt")
        out["status"], out[RUN_KEY] = "stable", word
    elif isinstance(word, str) and word:
        status, keep = write_status(word)
        if status is None:
            raise ValueError(f"unknown status word {word!r}; map it before writing")
        out["status"] = status
        if keep:
            out[RECORD_KEY] = keep
    events = _event_list(previous.get("verified"))
    if previous.get("verified") is True and _moment(previous.get("timestamp")):
        # Legacy machine check, carried forward as the shared migration does.
        events = [{"by": MIGRATION_ACTOR, "at": str(previous["timestamp"])}]
    if isinstance(generated, dict) and generated.get("by"):
        gen = dict(generated)
    else:
        at = str(stamp) if stamp else utc_now()
        gen = {"by": str(author or SCAFFOLD_ACTOR), "at": _after_events(at, events)}
    out["generated"] = gen
    if isinstance(verified, (list, dict)):
        events = _event_list(verified)
    elif verified is True:
        events.append({"by": EVIDENCE_ACTOR, "at": gen["at"]})
    if events:
        out["verified"] = events
    for key, value in previous.items():
        if key == RECORD_KEY and word:
            continue  # the writer gave a status: its own record word, or none, wins
        if str(key).startswith("x-") and key not in out:
            out[key] = value
    if isinstance(out.get("links"), list):
        out["links"] = transition_links(out["links"])
    return out


def _meaning(fm: dict[str, Any], body: str) -> str:
    kept = {k: v for k, v in fm.items() if k not in _MEANING_SKIP and not str(k).startswith("x-")}
    return json.dumps(kept, sort_keys=True, default=str) + "\n" + body.strip()


def reading_body(fm: dict[str, Any], body: str) -> str:
    """Body without the generated ``## Related`` edge mirror (#369).

    The mirror repeats ``links`` for OKF-only readers. Search, the index and
    packs already read ``links``, so they read the body without it: scores
    and pack tokens stay as they were before the mirror.
    """
    return strip_mirror(body, fm.get("links"))


def save_concept(path: Path, fm: dict[str, Any], body: str) -> None:
    """Rewrite one concept in v0.3 shapes, with a body link per typed edge (#369)."""
    if isinstance(fm.get("links"), list):
        fm = {**fm, "links": transition_links(fm["links"])}
        body, _ = mirror_body(body, fm["links"])
    path.write_text(dump_frontmatter(fm) + "\n" + body.rstrip() + "\n", encoding="utf-8")


def _has_current_evidence(fm: dict[str, Any]) -> bool:
    """A ``dekc-evidence/1`` check at or after ``generated.at`` is already there."""
    at = _moment((fm.get("generated") or {}).get("at"))
    return any(
        isinstance(e, dict) and e.get("by") == EVIDENCE_ACTOR
        and at is not None and (_moment(e.get("at")) or at) >= at
        for e in fm.get("verified") or []
    )


def write_concept(
    bundle: Path,
    rel_path: str,
    frontmatter: dict[str, Any],
    body: str,
    *,
    force: bool = False,
) -> tuple[Path, str]:
    """Write one concept in OKF v0.3 shapes.

    Save trap (#365): saving the same meaning again keeps ``generated.at``,
    so a recorded review stays current. A changed meaning moves it past
    every earlier review, which then reads as history. That holds for forced
    writes too. A new ``verified: true`` check is stamped last, at the final
    ``generated.at``, so it is current when it is written.
    """
    path = bundle / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    stable = frontmatter.pop("stable_timestamp", False)
    old_fm: dict[str, Any] = {}
    old_body = None
    if path.is_file():
        old_fm, old_body = parse_frontmatter(path.read_text(encoding="utf-8"))
        if stable and "wiki_key" in old_fm and "wiki_key" in frontmatter:
            frontmatter["wiki_key"] = old_fm["wiki_key"]
    fresh_check = frontmatter.get("verified") is True
    fm = to_v03({k: v for k, v in frontmatter.items() if not (k == "verified" and fresh_check)}, old_fm)
    links = fm.get("links") if isinstance(fm.get("links"), list) else []
    body, _ = mirror_body(body, links)
    action = "created"
    if old_body is not None:
        action = "updated"
        try:
            old_v03 = to_v03(old_fm)
        except ValueError:
            old_v03 = old_fm
        if _meaning(old_v03, reading_body(old_v03, old_body)) != _meaning(fm, reading_body(fm, body)):
            old_gen = old_fm.get("generated")
            old_at = old_gen.get("at") if isinstance(old_gen, dict) else old_fm.get("timestamp")
            base = str(old_at) if stable and old_at else fm["generated"]["at"]
            fm["generated"]["at"] = _after_events(base, fm.get("verified") or [])
        else:
            # Same meaning: keep generated.at, so a recorded check stays current.
            if isinstance(old_v03.get("generated"), dict) and old_v03["generated"].get("at"):
                fm["generated"]["at"] = old_v03["generated"]["at"]
            if not force and not (fresh_check and not _has_current_evidence(fm)):
                return path, "skipped"
    if fresh_check and not _has_current_evidence(fm):
        fm["verified"] = list(fm.get("verified") or []) + [{"by": EVIDENCE_ACTOR, "at": fm["generated"]["at"]}]
    save_concept(path, fm, body)
    return path, action


_AUTHOR: contextvars.ContextVar[str] = contextvars.ContextVar("dekc_author", default="")


def resolve_author(explicit: str | None = None) -> str:
    """Fail-closed identity claim. Prefer --author, else SECOND_BRAIN_IDENTITY."""
    author = (explicit or os.environ.get("SECOND_BRAIN_IDENTITY") or "").strip()
    if not author:
        print(
            json.dumps(
                {
                    "error": "claim an identity first",
                    "hint": "pass --author or set SECOND_BRAIN_IDENTITY",
                }
            )
        )
        raise SystemExit(1)
    _AUTHOR.set(author)
    return author


def emit_write_event(
    bundle: Path,
    *,
    author: str,
    typ: str,
    dest: Path,
    host: str = "",
) -> Path | None:
    """Record a WriteEvent node for a successful knowledge write. Skip self."""
    if typ == "WriteEvent":
        return None
    try:
        rel = "/" + str(dest.relative_to(bundle)).replace("\\", "/")
    except ValueError:
        rel = "/" + dest.name
    event_id = f"{int(datetime.now(timezone.utc).timestamp())}-{secrets.token_hex(3)}"
    ev_rel = f"write-events/{event_id}.md"
    fm = {
        "type": "WriteEvent",
        "title": f"write {typ} {dest.name}",
        "status": "recorded",
        "timestamp": utc_now(),
        "author": author,
        "tags": ["write-event", typ.lower()],
        "links": [{"target": rel, "rel": "documents"}],
    }
    body = (
        f"# Write {typ}\n\n"
        f"- actor: `{author}`\n"
        f"- host: `{host or 'unknown'}`\n"
        f"- path: `{rel}`\n"
        f"- type: `{typ}`\n"
    )
    write_concept(bundle, ev_rel, fm, body, force=True)
    ensure_catalog_index(bundle, "write-events", "Write Events")
    return bundle / ev_rel


def write_knowledge(
    bundle: Path,
    rel_path: str,
    frontmatter: dict[str, Any],
    body: str,
    *,
    author: str | None = None,
    host: str | None = None,
    force: bool = False,
    emit_event: bool | None = None,
) -> tuple[Path, str]:
    """Stamp author, write via write_concept, emit WriteEvent on created/updated.

    write_concept stays pure. Callers that own a knowledge write go through here.
    WriteEvents are opt-in (`DEKC_WRITE_EVENTS=1` or emit_event=True) so a 67-item
    Fabric capture does not mint 70 gitignored-or-not files (#37).
    """
    claimed = (author or "").strip() or _AUTHOR.get()
    if not claimed:
        claimed = resolve_author(author)
    fm = {**frontmatter, "author": claimed}
    rel_path = unique_rel_path(bundle, rel_path, fm)
    path, action = write_concept(bundle, rel_path, fm, body, force=force)
    if write_events_enabled(emit_event) and action in ("created", "updated"):
        emit_write_event(
            bundle,
            author=claimed,
            typ=str(fm.get("type") or "Concept"),
            dest=path,
            host=host if host is not None else os.environ.get("SECOND_BRAIN_HOST", ""),
        )
    return path, action


def add_edge(path: Path, target: str, rel: str, *, author: str | None = None) -> bool:
    """Add one typed edge to an existing concept and save it in v0.3 shapes.

    A new edge changes the meaning, so ``generated`` moves to now under the
    claimed author (else the previous one). Returns False when the edge was
    already there; the file is then left as it is.
    """
    if not path.is_file():
        return False
    fm, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    before = list(fm.get("links") or [])
    add_typed_link(fm, target, rel)
    if fm.get("links") == before:
        return False
    old_gen = fm.get("generated") if isinstance(fm.get("generated"), dict) else {}
    fresh = {k: v for k, v in fm.items() if k not in _MEANING_SKIP}
    fresh["author"] = (author or "").strip() or _AUTHOR.get() or old_gen.get("by") or SCAFFOLD_ACTOR
    try:
        new_fm = to_v03(fresh, fm)
    except ValueError as exc:
        # Hold: a status DEKC cannot map. Leave the page as it is; the capture goes on.
        print(f"held {path}: {exc}", file=sys.stderr)
        return False
    save_concept(path, new_fm, body)
    return True


def add_typed_link(fm: dict[str, Any], target: str, rel: str) -> dict[str, Any]:
    links = list(fm.get("links") or [])
    target = target if target.startswith("/") else f"/{target.lstrip('/')}"
    for link in links:
        if isinstance(link, dict) and edge_target(link) == target and link.get("rel") == rel:
            return fm
    links.append({"target": target, "rel": rel})
    fm["links"] = links
    return fm


LEGACY_KEY = "x-sbc-legacy"


def legacy_comment(meta: dict[str, Any]) -> str:
    """Old index or log frontmatter, kept whole in one trailing comment.

    Same line the shared migration writes (second-brain-core okf_migrate.py,
    #364), so a DEKC rewrite and a migration leave the same page.
    """
    data = json.dumps(meta, sort_keys=True, ensure_ascii=False, default=str).replace("--", "-\\u002d")
    return f"<!-- {LEGACY_KEY}: {data} -->"


def _first_paragraph(body: str) -> str | None:
    """The line under the first heading of a v0.3 catalog page: its description."""
    lines = [ln.strip() for ln in body.splitlines()]
    for i, line in enumerate(lines):
        if line.startswith("# "):
            for nxt in lines[i + 1:]:
                if not nxt:
                    continue
                if nxt.startswith(("- [", "_None", "<!--", "#")) or nxt == "Concepts in this catalog:":
                    return None
                return nxt
    return None


def _first_heading(body: str) -> str | None:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None


def ensure_catalog_index(bundle: Path, catalog: str, title: str | None = None) -> Path:
    """Catalog page below the bundle root: no frontmatter (OKF v0.3 section 8, #364)."""
    cat_dir = bundle / catalog
    cat_dir.mkdir(parents=True, exist_ok=True)
    index = cat_dir / "index.md"
    if index.is_file():
        return index
    t = title or catalog.replace("-", " ").title()
    body = f"# {t}\n\nCatalog of {t.lower()} concepts\n\nConcepts in this catalog:\n\n_None yet._\n"
    index.write_text(body, encoding="utf-8")
    return index


# Catalogs the sibling capture plugins also declare. Their renderers emit a bare
# `- [label](path)` with no annotation, so adding ours to a shared catalog makes
# the file flip on every alternation between plugins. Scope the annotation to
# catalogs only this plugin owns; correctness of a shared bundle beats a nicety.
_SAC_SHARED_CATALOGS = frozenset(
    {"agents", "diagrams", "domains", "glossary", "packs", "products",
     "storage", "workflows"}
)


def _escape_link_label(label: Any) -> str:
    """Make a concept title safe to use as a Markdown link label.

    An unescaped `[AREA]` title renders as `[[AREA]](/cat/x.md)`, which the OKF
    graph reader's link regex cannot match. That yields a MISSING edge rather
    than a broken one, and validate reports only broken edges -- so the concept
    silently loses its catalog backlink.

    YAML titles may also be typed scalars (for example integers or booleans),
    so normalize to text at this rendering boundary. Untyped, one bad title
    aborts the whole catalog refresh after ingestion already wrote concepts.
    """
    return str(label).replace("[", "\\[").replace("]", "\\]")


def refresh_catalog_index(bundle: Path, catalog: str) -> None:
    """Rewrite one catalog page. A legacy page keeps its legacy shape: only
    ``/dekc-migrate`` converts it (#364), after the user says yes."""
    found = render_catalog_index(bundle, catalog)
    if found and found[1] != found[2]:
        found[0].write_text(found[2], encoding="utf-8")


def render_catalog_index(bundle: Path, catalog: str, *, upgrade: bool = False) -> tuple[Path, str, str] | None:
    """(page, text now, text to write), in memory. ``upgrade`` converts a legacy
    page to v0.3; it raises ValueError when the page cannot convert safely."""
    # Refuse catalogs this plugin does not declare, so an outside caller cannot
    # drive this renderer over a sibling plugin's catalog. Note this alone does
    # NOT stabilise a shared bundle -- for a catalog two plugins both declare it
    # passes in both. That is what the annotation scoping below is for.
    if catalog not in CATALOGS:
        return None
    cat_dir = bundle / catalog
    if not cat_dir.is_dir():
        return None
    index = cat_dir / "index.md"
    if not index.is_file():
        ensure_catalog_index(bundle, catalog)
    text = index.read_text(encoding="utf-8")
    fm, old_body = parse_frontmatter(text)
    legacy = bool(fm) and not upgrade
    title = fm.get("title") or _first_heading(old_body) or catalog.replace("-", " ").title()
    description = fm.get("description") or (None if fm else _first_paragraph(old_body)) \
        or f"Catalog of {str(title).lower()} concepts"
    keep = re.findall(rf"^<!-- {LEGACY_KEY}: .* -->$", old_body, re.M)
    if fm and not legacy:
        # A legacy page: its frontmatter moves, whole, into the comment (#364).
        if keep:
            raise ValueError(f"{index}: legacy frontmatter and an {LEGACY_KEY} comment; fix by hand")
        keep = [legacy_comment(fm)]
    entries = []
    for p in sorted(cat_dir.glob("*.md")):
        if p.name == "index.md":
            continue
        fm_c, _ = parse_frontmatter(p.read_text(encoding="utf-8"))
        # `or` alone sends a falsy-but-real title (`0`, `false`) to the stem.
        title_value = fm_c.get("title")
        label = _escape_link_label(
            p.stem if title_value is None or title_value == "" else title_value
        )
        layer = fm_c.get("layer")
        # Only annotate catalogs no sibling plugin renders. On a shared catalog
        # the annotation is what makes the file churn back and forth.
        suffix = (
            f" · {layer}" if layer and catalog not in _SAC_SHARED_CATALOGS else ""
        )
        entries.append(f"- [{label}](/{catalog}/{p.name}){suffix}")
    listing = "\n".join(entries) + ("\n" if entries else "_None yet._\n")
    if legacy:
        return index, text, dump_frontmatter(fm) + f"\n# {title}\n\nConcepts in this catalog:\n\n" + listing
    body = f"# {title}\n\n{description}\n\nConcepts in this catalog:\n\n" + listing
    if keep:
        body += "\n" + "\n".join(keep) + "\n"
    return index, text, body


_DAY = re.compile(r"^## (\d{4}-\d{2}-\d{2})[ \t]*$", re.M)
_ENTRY = re.compile(r"^[-*] +(\d{4}-\d{2}-\d{2}(?:T[0-9:.]+(?:Z|[+-]\d{2}:?\d{2})?)?)")
_LEGACY = re.compile(rf"^<!-- {LEGACY_KEY}: .* -->$", re.M)
_FENCE = re.compile(r"^ {0,3}(```|~~~)", re.M)


def _tidy_day(section: str) -> str:
    """One day in second-brain-core v0.4.0's log form (okf_migrate.step_log).

    Text before the first entry stays on top. Entries follow, newest first,
    with no blank line between them. The sort key is the entry's date and time
    as written, which is the key Core uses, so equal times keep their order.
    Core rewrites a log in any other form and holds one with our legacy comment.
    """
    lines = section.strip("\n").split("\n")
    intro: list[str] = []
    blocks: list[list[str]] = []
    for line in lines[1:]:
        if _ENTRY.match(line):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
        elif intro or line.strip():
            intro.append(line)
    for block in (intro, *blocks):
        while block and not block[-1].strip():
            block.pop()
    blocks.sort(key=lambda b: _ENTRY.match(b[0]).group(1), reverse=True)  # stable for ties
    body = intro + [ln for b in blocks for ln in b]
    return "\n".join([lines[0], "", *body]) if body else lines[0]


def upgrade_log(text: str) -> str:
    """A log.md in OKF v0.3 section 9 form: no frontmatter, newest date first.

    Blank lines between entries go. Every other line is kept. Legacy
    frontmatter goes into the trailing comment. Lines before the first date
    heading stay on top. A log with a code fence raises ValueError, because
    sorting could move a line into or out of the fence.
    """
    fm, body = parse_frontmatter(text)
    if _FENCE.search(body):
        raise ValueError("log.md has a code fence; sorting could move lines across it; fix by hand")
    comments = _LEGACY.findall(body)
    body = re.sub(rf"^<!-- {LEGACY_KEY}: .* -->\n?", "", body, flags=re.M)
    if fm:
        if comments:
            raise ValueError(f"log.md: legacy frontmatter and an {LEGACY_KEY} comment; fix by hand")
        comments = [legacy_comment(fm)]
    starts = [m.start() for m in _DAY.finditer(body)]
    head = body[: starts[0]] if starts else body
    sections = [body[a:b] for a, b in zip(starts, starts[1:] + [len(body)])]
    sections.sort(key=lambda sec: _DAY.match(sec).group(1), reverse=True)  # stable for equal days
    head = head.strip("\n") or "# Change log"
    if not head.lstrip().startswith("# ") and not head.startswith("# "):
        head = "# Change log\n\n" + head
    out = head + "\n\n" + "\n\n".join(_tidy_day(sec) for sec in sections)
    out = out.rstrip("\n") + "\n"
    if comments:
        out += "\n" + "\n".join(comments) + "\n"
    return out


def _words(text: str) -> Counter:
    return Counter(ln for ln in text.splitlines() if ln.strip())


def append_log(bundle: Path, message: str) -> None:
    """Add an entry under today's heading. Newest date first (OKF v0.3 section 9)."""
    log = bundle / "log.md"
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entry = f"- {utc_now()}: {message}"
    text = log.read_text(encoding="utf-8") if log.is_file() else "# Change log\n"
    if text.startswith("---"):
        # A legacy log keeps its shape and order until /dekc-migrate (#364).
        heading = f"## {today}"
        if re.search(rf"^{heading}[ \t]*$", text, re.M):
            text = re.sub(rf"^{heading}[ \t]*\n", lambda _m: f"{heading}\n\n{entry}\n", text, count=1, flags=re.M)
            text = re.sub(r"\n{3,}", "\n\n", text)
        else:
            text = text.rstrip() + f"\n\n{heading}\n\n{entry}\n"
        log.write_text(text, encoding="utf-8")
        return
    found = re.search(rf"^## {today}[ \t]*$", text, re.M)
    if found:
        # Before today's first entry: after any text that opens the day, and
        # first among entries with the same time.
        ends = [m.start() for m in (_DAY.search(text, found.end()), _LEGACY.search(text, found.end())) if m]
        day_end = min(ends, default=len(text))
        first = re.compile(r"^[-*] +\d{4}-", re.M).search(text, found.end(), day_end)
        cut = first.start() if first else day_end
        text = f"{text[:cut].rstrip(chr(10))}\n{entry}\n{text[cut:]}"
    else:
        first = _DAY.search(text) or _LEGACY.search(text)
        cut = first.start() if first else len(text)
        text = f"{text[:cut].rstrip(chr(10))}\n\n## {today}\n\n{entry}\n\n{text[cut:]}"
    try:
        tidy = upgrade_log(text)  # the whole log, so an older day in the old form is fixed too
    except ValueError:
        tidy = text
    if _words(tidy) != _words(text):  # tidying only drops blank lines
        tidy = text
    log.write_text(tidy if tidy.endswith("\n") else tidy + "\n", encoding="utf-8")


def ensure_bundle(bundle: Path, title: str = "Data Engineering Knowledge") -> None:
    # Only an empty folder declares 0.3 at once. A folder that already holds
    # pages declares it after /dekc-migrate validates them (#368).
    empty = not bundle.is_dir() or not any(bundle.rglob("*.md"))
    bundle.mkdir(parents=True, exist_ok=True)
    for catalog in CATALOGS:
        ensure_catalog_index(bundle, catalog)
    for layer in ("bronze", "silver", "gold"):
        rel = path_for_type("Layer", layer)
        if not (bundle / rel).is_file():
            fm = {
                "type": "Layer",
                "title": f"{layer.title()} layer",
                "description": f"Medallion {layer} zone",
                "layer": layer,
                "tags": ["layer", "medallion", layer],
                "timestamp": utc_now(),
                "status": "active",
                "verified": True,
                "wiki_key": f"layer-{layer}",
                "truth_state": "current",
            }
            body = f"# {layer.title()} layer\n\nMedallion **{layer}** zone for curated data products.\n"
            write_concept(bundle, rel, fm, body)
    refresh_catalog_index(bundle, "layers")

    index = bundle / "index.md"
    if not index.is_file():
        catalogs_md = "\n".join(
            f"- [{c.replace('-', ' ').title()}](/{c}/index.md)" for c in CATALOGS if c != "packs"
        )
        root_fm = {
            "okf_version": "0.3" if empty else "0.2",
            "title": title,
            "description": "Data Engineering Knowledge Capture bundle — schemas, lineage, medallion layers, semantic models, and business glossary as an OKF graph. Depends on PKC + OKF.",
            "tags": ["dekc", "pkc", "okf", "data-engineering", "medallion"],
            "depends_on": ["project-knowledge-capture", "okf-graph-eng"],
        }
        # An empty bundle is written by v0.3 writers only, so it declares 0.3 (#368).
        content = dump_frontmatter(root_fm) + f"""

# {title}

Git-native second brain for data platforms. Agents walk lakes and warehouses,
capture technical assets, reconstruct lineage, and materialize **business objects**
with glossary definitions.

## Stack

| Layer | Role |
|-------|------|
| **OKF** | Graph format + impact / pack / validate |
| **PKC** | Project reasoning capture (meetings, decisions, features) |
| **DEKC (this)** | Data assets, lineage, semantic layer, business glossary |

## Medallion

- [Bronze](/layers/bronze.md) · [Silver](/layers/silver.md) · [Gold](/layers/gold.md)

## Catalogs

{catalogs_md}

## Change log

See [log.md](/log.md).
"""
        index.write_text(content, encoding="utf-8")
    if not (bundle / "log.md").is_file():
        append_log(bundle, "Bundle created for Data Engineering Knowledge Capture")


# ── ripgrep accelerator (optional; never a dependency) ──────────────────

RG_ENV_VARS = ("DEKC_RG_PATH", "PKC_RG_PATH", "OKF_RG_PATH", "SECOND_BRAIN_RG_PATH")

RG_INSTALL_HINTS = {
    "darwin": ["brew install ripgrep"],
    "linux": [
        "sudo apt-get install -y ripgrep",
        "sudo dnf install -y ripgrep",
        "cargo install ripgrep",
    ],
    "win32": ["winget install BurntSushi.ripgrep.MSVC"],
}

RG_DEFAULT_GLOBS = ["*.md", "!**/packs/**"]


def find_rg(*, env_vars: tuple[str, ...] = RG_ENV_VARS) -> str | None:
    """Return an rg binary path, or None. Override with DEKC_RG_PATH / OKF_RG_PATH."""
    for var in env_vars:
        override = (os.environ.get(var) or "").strip()
        if not override:
            continue
        p = Path(override)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p.resolve())
        found = shutil.which(override)
        if found:
            return found
    return shutil.which("rg")


def rg_install_hints() -> list[str]:
    if sys.platform == "darwin":
        return list(RG_INSTALL_HINTS["darwin"])
    if sys.platform.startswith("linux"):
        return list(RG_INSTALL_HINTS["linux"])
    if sys.platform == "win32":
        return list(RG_INSTALL_HINTS["win32"])
    return ["cargo install ripgrep"]


def toolchain_report() -> dict[str, Any]:
    """Doctor payload: python, rg, sqlite FTS5. Zero pip deps."""
    rg = find_rg()
    fts5 = False
    sqlite_version = None
    try:
        import sqlite3

        sqlite_version = sqlite3.sqlite_version
        con = sqlite3.connect(":memory:")
        opts = [row[0] for row in con.execute("pragma compile_options")]
        fts5 = any("FTS5" in opt.upper() for opt in opts)
        con.close()
    except Exception:
        pass
    return {
        "python": sys.version.split()[0],
        "rg": {
            "found": bool(rg),
            "path": rg,
            "hints": rg_install_hints(),
        },
        "sqlite": {"version": sqlite_version, "fts5": fts5},
    }


def is_concept_path(bundle: Path, path: Path) -> bool:
    """Same skip rules as iter_concept_paths: not index.md, log.md, packs/, or cache dirs."""
    if path.suffix.lower() not in {".md", ".markdown"}:
        return False
    if path.name in {"index.md", "log.md"}:
        return False
    try:
        parts = path.resolve().relative_to(bundle.resolve()).parts
    except ValueError:
        return False
    if any(part in {".index", ".dekc", ".pkc", "packs"} for part in parts):
        return False
    return True


def iter_concept_paths(bundle: Path) -> list[Path]:
    """Markdown concept files. Skips catalogs (index.md), logs, packs, disposable caches."""
    files: list[Path] = []
    skip_names = {"index.md", "log.md"}
    skip_dirs = {".index", ".dekc", ".pkc", "packs"}
    for p in sorted(bundle.rglob("*.md")):
        if p.name in skip_names or p.name.startswith("."):
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        files.append(p)
    return files


def rg_list_files(
    root: Path,
    patterns: list[str],
    *,
    fixed_string: bool = False,
    ignore_case: bool = True,
    globs: list[str] | None = None,
    timeout: float = 30.0,
) -> list[Path] | None:
    """AND-intersect `rg -l` results.

    Returns None when rg is missing or the process fails (caller must full-scan).
    Returns [] when rg ran and matched nothing — that is a real empty hit set,
    not a fallback.
    """
    rg = find_rg()
    if not rg:
        return None
    terms = [p for p in patterns if p]
    if not terms:
        return None
    root = root.resolve()
    use_globs = list(RG_DEFAULT_GLOBS if globs is None else globs)
    matched: set[Path] | None = None
    for pat in terms:
        cmd = [rg, "-l", "--no-messages", "--color", "never"]
        if ignore_case:
            cmd.append("-i")
        if fixed_string:
            cmd.append("-F")
        for g in use_globs:
            cmd.extend(["--glob", g])
        cmd.extend(["--", pat, str(root)])
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout, check=False
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        # 0 = hits, 1 = no matches, anything else = rg error → fall back
        if proc.returncode not in (0, 1):
            return None
        files: set[Path] = set()
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            p = Path(line)
            p = p.resolve() if p.is_absolute() else (root / p).resolve()
            files.add(p)
        matched = files if matched is None else (matched & files)
        if not matched:
            return []
    return sorted(matched or [])


def list_concepts(
    bundle: Path,
    *,
    types: set[str] | frozenset[str] | None = None,
    prefixes: list[str] | None = None,
    tags: list[str] | None = None,
    since: str | None = None,
) -> list[tuple[Path, dict[str, Any], str]]:
    out: list[tuple[Path, dict[str, Any], str]] = []
    prefix_list = [p.lstrip("/") for p in (prefixes or []) if p]
    tag_set = {t.lower() for t in (tags or []) if t}
    for path in sorted(bundle.rglob("*.md")):
        if path.name in ("log.md",) or path.name.startswith("."):
            continue
        rel = path.relative_to(bundle).as_posix()
        if rel == "index.md":
            continue
        if any(part in {".index", ".dekc", ".pkc"} for part in path.parts):
            continue
        if prefix_list and not any(rel.startswith(p) for p in prefix_list):
            continue
        text = path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(text)
        if not fm:
            continue
        if fm.get("type") == "Catalog":
            continue
        t = fm.get("type") or ""
        if types is not None and t not in types:
            continue
        if tag_set:
            fm_tags = {str(x).lower() for x in (fm.get("tags") or [])}
            if not (fm_tags & tag_set):
                continue
        if since:
            gen = fm.get("generated")
            ts = str((gen.get("at") if isinstance(gen, dict) else None) or fm.get("timestamp") or "")
            if ts < since:
                continue
        out.append((path, fm, reading_body(fm, body)))
    return out


def cmd_init_bundle(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    bundle = repo / args.bundle
    ensure_bundle(bundle, title=args.title)
    print(f"Initialized DEKC bundle at {bundle}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEKC common utilities")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init-bundle", help="Scaffold a DEKC OKF knowledge bundle")
    p.add_argument("--repo", default=".")
    p.add_argument("--bundle", default="knowledge")
    p.add_argument("--title", default="Data Engineering Knowledge")
    p.set_defaults(func=cmd_init_bundle)
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
