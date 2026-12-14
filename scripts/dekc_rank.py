#!/usr/bin/env python3
"""BM25 ranking for DEKC search (opt-in ``dekc_search.py --rank bm25``; the
default is ``--rank terms`` since the #406 lab score).

Planning-board #406 found the same defects in every second-brain retriever:
AND-matched raw substrings ("log" matched "catalog"), no stop words, and
frontmatter metadata that could reorder results. This ranker fixes them:

- Whole word tokens with Porter2 stemming (``okf_stem.py``, same stemmer
  on index and query). Identifiers keep their whole
  form too (``fct_orders``, ``gold.orders``, ``dbt-core``) and are split into
  words, so ``fct_orders`` matches "fct orders".
- English stop words are dropped.
- Only title, description, tags and body are scored. Lifecycle, trust and
  layer keys (status, verified, generated, confidence) are metadata.
- OR semantics with collection statistics from every concept in the bundle,
  so a page's score never depends on which other words the query holds.

Zero dependencies: stdlib only, like every DEKC script.
"""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import okf_stem  # noqa: E402

# English stop words (the common NLTK list plus question words).
STOP = frozenset(
    """a about above after again against all am an and any are aren as at be because
been before being below between both but by can cannot could couldn did didn do does
doesn doing don down during each few for from further had hadn has hasn have haven
having he her here hers herself him himself his how i if in into is isn it its itself
just ll me more most my myself no nor not now of off on once only or other ought our
ours ourselves out over own re same shan she should shouldn so some such than that the
their theirs them themselves then there these they this those through to too under
until up ve very was wasn we were weren what when where which while who whom why will
with won would wouldn you your yours yourself yourselves""".split()
)


def stem(t: str) -> str:
    """Porter2 stem (``okf_stem``). Index and query both call this, so
    "table"/"tables" and "pipeline"/"pipelines" land on one token."""
    return okf_stem.stem(t)


# A ticket-style reference (IF-123, PR-123, JIRA-42) is one token, matched whole,
# and is never split: its letter part can be a stop word ("if"), and its number
# alone would match PR-123 or "if 123 rows" (planning-board #406 IF probe).
REF_RE = re.compile(r"(?<![A-Za-z0-9_.-])[A-Za-z][A-Za-z0-9]{0,15}-\d+(?![A-Za-z0-9_-])")


def tokenize(text: str) -> list[str]:
    """Whole-word tokens: stemmed words (stop words dropped) plus identifiers
    (snake_case, dotted, hyphenated) kept whole. References (IF-123) are kept
    whole and not split."""
    refs = [m.group(0).lower() for m in REF_RE.finditer(text)]
    low = REF_RE.sub(" ", text).lower()
    out = [stem(t) for t in re.findall(r"[a-z0-9]+", low) if t not in STOP and len(t) > 1]
    out += re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)+", low)
    return out + refs


def as_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        return "; ".join(f"{k}: {as_text(x)}" for k, x in v.items())
    if isinstance(v, list):
        return ", ".join(as_text(x) for x in v)
    return str(v)


# Field weights (#406 lab score, L5): main weighted a title hit 10x and a
# description hit 5x; plain BM25 over one blob lost that and let long pages
# that mention a word in passing beat the page named for it. Title and
# description tokens are counted this many times (a BM25F-style boost).
TITLE_WEIGHT = 3
DESCRIPTION_WEIGHT = 2


def doc_text(fm: dict[str, Any], body: str) -> str:
    return "\n".join([as_text(fm.get("title")), as_text(fm.get("description")), as_text(fm.get("tags")), body])


def doc_tokens(fm: dict[str, Any], body: str) -> list[str]:
    """Scored tokens of a concept: body and tags once, description
    DESCRIPTION_WEIGHT times, title TITLE_WEIGHT times."""
    title = tokenize(as_text(fm.get("title")))
    desc = tokenize(as_text(fm.get("description")))
    rest = tokenize("\n".join([as_text(fm.get("tags")), body]))
    return title * TITLE_WEIGHT + desc * DESCRIPTION_WEIGHT + rest


def query_terms(query: str, df: Counter) -> list[str]:
    """Query tokens found in the bundle. An identifier the bundle holds whole
    (``order_daily``) replaces its split parts, so ``order`` and ``daily``
    cannot pull in every page that says either word (#406 lab score, L5)."""
    toks = tokenize(query)
    low = REF_RE.sub(" ", query).lower()
    drop: set[str] = set()
    for ident in re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)+", low):
        if df.get(ident):
            parts = [stem(t) for t in re.findall(r"[a-z0-9]+", ident)]
            drop.update(parts)
    seen: list[str] = []
    for t in toks:
        if t in drop or not df.get(t) or t in seen:
            continue
        seen.append(t)
    return seen


def rank(notes: dict[str, tuple[dict[str, Any], str]], query: str,
         k1: float = 1.5, b: float = 0.75) -> list[tuple[str, float]]:
    """Rank ``notes`` (path -> (frontmatter, body)) for ``query``, best first, score > 0."""
    docs = {p: doc_tokens(fm, body) for p, (fm, body) in notes.items()}
    n = len(docs)
    if not n:
        return []
    avgdl = (sum(len(t) for t in docs.values()) / n) or 1.0
    df: Counter = Counter()
    for toks in docs.values():
        df.update(set(toks))
    q = query_terms(query, df)
    if not q:
        return []
    out: list[tuple[str, float]] = []
    for p, toks in docs.items():
        tf = Counter(t for t in toks if t in df and t in q)
        if not tf:
            continue
        dl = len(toks)
        s = 0.0
        for t in q:
            f = tf.get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
        if s > 0:
            out.append((p, s))
    return sorted(out, key=lambda x: (-x[1], x[0]))
