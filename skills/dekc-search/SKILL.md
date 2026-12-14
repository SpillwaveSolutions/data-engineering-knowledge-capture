---
name: dekc-search
description: Full-text search over the DEKC knowledge bundle (whole-word terms rank by default, Porter2 on plain words, type filters). Use when finding tables, lineage, or metrics by keyword.
---

# Search

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" "revenue" --repo .
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --type Table,Metric --json
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --rank terms --engine index
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/dekc_search.py" revenue --rank terms --no-index --rg
```

Default `--rank terms`: AND match on whole words (never substrings; plain
words match by Porter2 stem, identifiers as written), stop
words dropped, `title×10 / description×5 / tags×4 / min(body,8)`.

`--rank bm25` (`scripts/dekc_rank.py`) is opt-in: OR-semantics BM25 over every
concept with whole-bundle statistics, whole word tokens (identifiers such as
`fct_orders` kept whole), English stop words dropped. Only title,
description, tags and body are scored; status and trust keys never are. The
#406 lab score found it ranked below `terms` on the lab's DEKC question sets,
so it is not the default. Its ladder is SQLite
index → ripgrep → full scan. Ranking stays in Python, so
`--engine scan` and the index path return the same scores. `--engine fts`
uses FTS5 MATCH (prefix tokens; not score-identical). Missing index or rg
is not an error. See `/dekc-index`.

After hits on a table, offer `/dekc-context` (2-hop pack).

For parent Q&A, do **not** run this skill in the parent. Spawn **data-retriever** via `/dekc-retrieve`. Search + pack stay in that sub-agent; the parent gets a retrieval card only.
