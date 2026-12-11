#!/usr/bin/env python3
"""Full-text search over a DEKC knowledge bundle (Git stays source of truth).

Ladder: SQLite index → ripgrep prefilter → linear scan. Ranking is always
computed in Python over the candidate files, so scores stay identical to a
full scan. `--no-index` / `--no-rg` force a lower rung.

Usage:
  python3 scripts/dekc_search.py revenue --bundle sample-knowledge
  python3 scripts/dekc_search.py "gold orders" --json
  python3 scripts/dekc_search.py revenue --no-rg --no-index
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dekc_common import (  # noqa: E402
    LAYER_ORDER,
    find_rg,
    is_concept_path,
    iter_concept_paths,
    parse_frontmatter,
    reading_body,
    resolve_knowledge_root,
    rg_list_files,
)
from dekc_index import open_graph  # noqa: E402
import dekc_rank  # noqa: E402


def tokenize(q: str) -> list[str]:
    """Whole-word terms for ``--rank terms``: word tokens, stop words dropped."""
    out = [t for t in re.findall(r"[a-z0-9][a-z0-9_.-]*[a-z0-9]|[a-z0-9]", q.lower()) if t not in dekc_rank.STOP]
    return list(dict.fromkeys(out))


def _count(hay: str, term: str) -> int:
    """Whole-word occurrences of ``term`` in ``hay`` (both lowercase). A plain
    word matches every word with the same Porter2 stem ("pipelines" matches
    "pipeline"); an identifier or reference (``fct_orders``, ``if-123``)
    matches only as written."""
    if re.search(r"[._-]", term):
        return len(re.findall(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", hay))
    want = dekc_rank.stem(term)
    return sum(1 for w in re.findall(r"[a-z0-9]+", hay) if w == term or dekc_rank.stem(w) == want)


def _prefilter_term(term: str) -> str | None:
    """Substring the index/rg prefilter looks for, or None when no safe one
    exists. A plain word is matched by stem in ``_count``, so the prefilter
    must hold for every word with the same Porter2 stem. Porter2 only changes
    the last letter of a stem between forms (city/cities -> "citi", y -> i,
    e dropped), so the stem minus its last letter, cut to the part the word
    shares, is common to all of them ("pipelines" -> "pipelin", "cities" ->
    "cit"). Checked on the 42,633-word Snowball vocabulary with no miss.
    Shorter than 3 letters ("skies" -> "sk") gives None: the term is then left
    out of the prefilter and found by the ranker. Identifiers stay whole."""
    if re.search(r"[._-]", term):
        return term
    s = dekc_rank.stem(term)
    common = os.path.commonprefix([term, s[:-1] if len(s) > 1 else s])
    return common if len(common) >= 3 else None


def candidate_files(
    bundle: Path,
    terms: list[str],
    *,
    path_prefix: str | None = None,
    use_rg: bool | None = None,
    use_index: bool | None = None,
    index_engine: str = "index",
) -> tuple[list[Path], str]:
    """Return (files, engine) where engine is 'index', 'rg', or 'scan'."""
    universe = iter_concept_paths(bundle)
    if path_prefix:
        prefix = path_prefix.lstrip("/")
        universe = [
            p
            for p in universe
            if ("/" + p.relative_to(bundle).as_posix()).lstrip("/").startswith(prefix)
        ]

    def _filter(paths: list[Path]) -> list[Path]:
        allowed = {p.resolve() for p in paths}
        return [
            p
            for p in universe
            if p.resolve() in allowed and is_concept_path(bundle, p)
        ]

    if use_index is not False:
        graph = open_graph(bundle)
        if graph is not None:
            try:
                hits = graph.candidates(terms, engine=index_engine)
                return _filter(hits), "index"
            finally:
                graph.close()
        if use_index is True:
            pass

    if use_rg is False:
        return universe, "scan"
    if use_rg is None and not find_rg():
        return universe, "scan"
    hits = rg_list_files(bundle, terms, ignore_case=True, fixed_string=False)
    if hits is None:
        return universe, "scan"
    return _filter(hits), "rg"


def search(
    bundle: Path,
    query: str,
    *,
    types: list[str] | None = None,
    limit: int = 20,
    path_prefix: str | None = None,
    use_rg: bool | None = None,
    use_index: bool | None = None,
    index_engine: str = "index",
    rank: str = "terms",
) -> tuple[list[dict[str, Any]], str]:
    if rank == "bm25":
        return _search_bm25(bundle, query, types=types, limit=limit, path_prefix=path_prefix), "scan"
    terms = tokenize(query)
    if not terms:
        return [], "scan"

    type_filter = {t.lower() for t in (types or []) if t}
    results: list[dict[str, Any]] = []
    prefilter = [p for p in (_prefilter_term(t) for t in terms) if p]
    files, engine = candidate_files(
        bundle,
        prefilter,
        path_prefix=path_prefix,
        use_rg=use_rg if prefilter else False,
        use_index=use_index if prefilter else False,
        index_engine=index_engine,
    )

    for path in files:
        rel = "/" + path.relative_to(bundle).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        fm, body = parse_frontmatter(text)
        body = reading_body(fm, body)
        ctype = str(fm.get("type") or "Unknown")
        if type_filter and ctype.lower() not in type_filter:
            continue

        hay_title = str(fm.get("title") or path.stem).lower()
        hay_desc = str(fm.get("description") or "").lower()
        hay_tags = " ".join(str(t) for t in (fm.get("tags") or [])).lower()
        hay_body = body.lower()
        full = f"{hay_title}\n{hay_desc}\n{hay_tags}\n{hay_body}"

        score = 0
        hits: list[str] = []
        missing = False
        for term in terms:
            if not _count(full, term):
                missing = True
                break
            c_title = _count(hay_title, term)
            c_desc = _count(hay_desc, term)
            c_tags = _count(hay_tags, term)
            c_body = _count(hay_body, term)
            score += c_title * 10 + c_desc * 5 + c_tags * 4 + min(c_body, 8)
            if c_title:
                hits.append("title")
            if c_desc:
                hits.append("description")
            if c_tags:
                hits.append("tags")
            if c_body:
                hits.append("body")
        if missing or score <= 0:
            continue

        snippet = _snippet(body or hay_desc, terms)
        results.append(
            {
                "path": rel,
                "type": ctype,
                "title": fm.get("title") or path.stem,
                "description": fm.get("description") or "",
                "status": fm.get("status"),
                "layer": fm.get("layer"),
                "score": score,
                "hits": sorted(set(hits)),
                "snippet": snippet,
            }
        )

    results.sort(key=lambda r: (-r["score"], r["title"]))
    return _tables_first(bundle, results)[:limit], engine


def _same_file_table(bundle: Path, stem: str, tables: list[str]) -> str | None:
    """The table page that the SQL file behind /queries/<stem>.md writes, or None."""
    query = bundle / "queries" / f"{stem}.md"
    if query.is_file():
        fm, _ = parse_frontmatter(query.read_text(encoding="utf-8"))
        for link in fm.get("links") or []:
            if link.get("rel") == "writes_to" and str(link.get("target", "")).startswith("/tables/"):
                return link["target"]
    prefix = re.compile(rf"^({'|'.join(LAYER_ORDER)})-")
    match = [t for t in tables if prefix.sub("", Path(t).stem) == stem]
    return match[0] if len(match) == 1 else None


def _tables_first(bundle: Path, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Move a table page just above its query and SQL siblings (#392 loop 2, lever dD).

    Only pages that passed the term filter move. The order of every other hit
    stays as ranked. An ambiguous stem (two tables match) changes nothing.
    """
    paths = {r["path"] for r in results}
    tables = ["/tables/" + p.name for p in sorted((bundle / "tables").glob("*.md"))]
    owner: dict[str, str] = {}
    for r in results:
        if r["path"].startswith(("/queries/", "/sql/")):
            table = _same_file_table(bundle, Path(r["path"]).stem, tables)
            if table in paths:
                owner[r["path"]] = table
    if not owner:
        return results
    by_path = {r["path"]: r for r in results}
    out: list[dict[str, Any]] = []
    placed: set[str] = set()
    for r in results:
        table = owner.get(r["path"])
        if table and table not in placed:
            out.append(by_path[table])
            placed.add(table)
        if r["path"] not in placed:
            out.append(r)
            placed.add(r["path"])
    return out


def _search_bm25(
    bundle: Path,
    query: str,
    *,
    types: list[str] | None,
    limit: int,
    path_prefix: str | None,
) -> list[dict[str, Any]]:
    """OR-semantics BM25 over every concept (dekc_rank). Statistics cover the
    whole bundle; type and prefix filters apply to the ranked list."""
    type_filter = {t.lower() for t in (types or []) if t}
    prefix = (path_prefix or "").lstrip("/")
    notes: dict[str, tuple[dict, str]] = {}
    stems: dict[str, str] = {}
    for path in iter_concept_paths(bundle):
        rel = "/" + path.relative_to(bundle).as_posix()
        try:
            fm, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        notes[rel] = (fm, body)
        stems[rel] = path.stem
    terms = tokenize(query)
    results: list[dict[str, Any]] = []
    for rel, score in dekc_rank.rank(notes, query):
        if prefix and not rel.lstrip("/").startswith(prefix):
            continue
        fm, body = notes[rel]
        ctype = str(fm.get("type") or "Unknown")
        if type_filter and ctype.lower() not in type_filter:
            continue
        results.append(
            {
                "path": rel,
                "type": ctype,
                "title": fm.get("title") or stems[rel],
                "description": fm.get("description") or "",
                "status": fm.get("status"),
                "layer": fm.get("layer"),
                "score": round(score, 4),
                "hits": [],
                "snippet": _snippet(body or str(fm.get("description") or ""), terms),
            }
        )
        if len(results) >= limit:
            break
    return results


def _snippet(body: str, terms: list[str], width: int = 160) -> str:
    low = body.lower()
    pos = -1
    for t in terms:
        m = re.search(r"(?<![a-z0-9])" + re.escape(t), low)
        if m:
            pos = m.start()
            break
    if pos < 0:
        text = re.sub(r"\s+", " ", body).strip()
        return text[:width] + ("…" if len(text) > width else "")
    start = max(0, pos - 40)
    end = min(len(body), pos + width)
    frag = re.sub(r"\s+", " ", body[start:end]).strip()
    if start > 0:
        frag = "…" + frag
    if end < len(body):
        frag = frag + "…"
    return frag


def render(results: list[dict[str, Any]], query: str) -> str:
    lines = [f"# Search: {query}", "", f"{len(results)} hit(s)", ""]
    if not results:
        lines.append("_No matches._")
        return "\n".join(lines) + "\n"
    for r in results:
        lines.append(f"## [{r['title']}]({r['path']}) · `{r['type']}` · score {r['score']}")
        if r.get("description"):
            lines.append("")
            lines.append(str(r["description"]))
        if r.get("snippet"):
            lines.append("")
            lines.append(f"> {r['snippet']}")
        lines.append("")
        lines.append(f"_hits: {', '.join(r['hits'])}_")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DEKC full-text search")
    parser.add_argument("query", help="Search question or terms")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--bundle", default=None)
    parser.add_argument("--type", dest="types", default=None, help="Comma-separated types")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--prefix", default=None, help="Path prefix filter e.g. tables/")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--rebuild", action="store_true", help="Force-rebuild the SQLite index first")
    parser.add_argument(
        "--rank",
        choices=("bm25", "terms"),
        default="terms",
        help="terms (default): AND-matched whole-word counts (title x10, description x5, "
        "tags x4, body up to 8), stop words dropped, over index/rg candidates. bm25: "
        "opt-in OR-semantics BM25 over every concept with whole-bundle statistics "
        "(#406 lab score: it ranked worse than terms on the lab's DEKC sets).",
    )
    parser.add_argument(
        "--rg",
        action="store_true",
        help="Use ripgrep to prefilter candidate files (default when rg is on PATH)",
    )
    parser.add_argument(
        "--no-rg",
        action="store_true",
        help="Disable ripgrep; fall through to a full scan (unless the index is used)",
    )
    parser.add_argument(
        "--no-index",
        action="store_true",
        help="Disable the SQLite index; fall through to rg then scan",
    )
    parser.add_argument(
        "--engine",
        choices=("auto", "index", "fts", "rg", "scan"),
        default="auto",
        help="Force a retrieval rung. 'fts' uses FTS5 MATCH (not score-identical).",
    )
    args = parser.parse_args(argv)

    bundle = resolve_knowledge_root(Path(args.repo).resolve(), args.bundle, strict=True)
    # An explicit --bundle folder is searched as given, as on main; only the
    # implicit root must prove itself with index.md (#406 Council 9c M3).
    if not bundle.is_dir() or (not args.bundle and not (bundle / "index.md").is_file()):
        print(f"error: bundle not found: {bundle} (no index.md). Pass --bundle; "
              "search never falls back to another folder.", file=sys.stderr)
        return 1

    if args.rg and args.no_rg:
        print("error: --rg and --no-rg are mutually exclusive", file=sys.stderr)
        return 2

    if args.rebuild:
        from dekc_index import refresh

        refresh(bundle, force=True)

    use_index: bool | None = None
    use_rg: bool | None = None
    index_engine = "index"
    if args.engine == "scan":
        use_index = False
        use_rg = False
    elif args.engine == "rg":
        use_index = False
        use_rg = True
    elif args.engine == "index":
        use_index = True
        use_rg = False
    elif args.engine == "fts":
        use_index = True
        use_rg = False
        index_engine = "fts"
    else:
        if args.no_index:
            use_index = False
        if args.no_rg:
            use_rg = False
        elif args.rg:
            use_rg = True
            if not find_rg():
                print(
                    "dekc_search: rg not found; falling back. "
                    "Install ripgrep or pass --no-rg.",
                    file=sys.stderr,
                )

    types = [t.strip() for t in (args.types or "").split(",") if t.strip()] or None
    results, engine = search(
        bundle,
        args.query,
        types=types,
        limit=args.limit,
        path_prefix=args.prefix,
        use_rg=use_rg,
        use_index=use_index,
        index_engine=index_engine,
        rank=args.rank,
    )

    if args.json:
        print(
            json.dumps(
                {
                    "query": args.query,
                    "count": len(results),
                    "engine": engine,
                    "hits": results,
                    "results": results,
                },
                indent=2,
            )
        )
    else:
        print(render(results, args.query))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
