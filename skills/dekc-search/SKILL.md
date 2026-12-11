---
name: dekc-search
description: Full-text search over the DEKC knowledge bundle (BM25 over whole words, type filters). Use when finding tables, lineage, or metrics by keyword.
---

# Search

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" "revenue" --repo .
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --type Table,Metric --json
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --rank terms --engine index
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --rank terms --no-index --rg
```

Default `--rank bm25` (`scripts/dekc_rank.py`): OR-semantics BM25 over every
concept with whole-bundle statistics, whole word tokens (identifiers such as
`fct_orders` kept whole and split), English stop words dropped. Only title,
description, tags and body are scored; status and trust keys never are.

`--rank terms` is the legacy AND match: whole words, stop words dropped,
`title×10 / description×5 / tags×4 / min(body,8)`. Its ladder is SQLite
index → ripgrep → full scan. Ranking stays in Python, so
`--engine scan` and the index path return the same scores. `--engine fts`
uses FTS5 MATCH (prefix tokens; not score-identical). Missing index or rg
is not an error. See `/dekc-index`.

After hits on a table, offer `/dekc-context` (2-hop pack).

For parent Q&A, do **not** run this skill in the parent. Spawn **data-retriever** via `/dekc-retrieve`. Search + pack stay in that sub-agent; the parent gets a retrieval card only.
