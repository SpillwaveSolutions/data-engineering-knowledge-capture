# AGENTS.md — data-engineering-knowledge-capture

Agent-facing instructions for **Claude Code**, **Grok Build**, **Codex**, and **OpenCode**.

## Ask with a decision card

Whenever you need anything from the user (a question, an approval, a merge, a restart, a choice, any "needs you" item),
ask with a decision card. This is the default in every session. The user runs many projects at once and should be able to
see what you need and answer it with one tap.

- **Use the card tool you have.** In a project thread that is `request_decision`. In a Claude Code session it is
  `AskUserQuestion`. In another agent, use its multiple-choice question tool.
- **Never leave the ask in plain text.** Do not end a turn with "let me know", "waiting on you", or an open-ended
  question, and never ask the user to type a reply such as "go" or "1".
- **Write the card so it makes sense on its own.** Ask one question that names the thing to decide. Give two to four
  options, say in one sentence what happens with each, and mark the one you recommend. Leave URLs out of the options.
- **Turn an open-ended question into choices.** Work out the most likely answers yourself and offer those.
- **Post the card as soon as you know you need the answer.** Keep working on the recommended option while you wait,
  unless that step cannot be undone.
- **Ask once.** Do not repeat the question in a message next to the card.
- **If the choice is small and easy to undo, do not ask.** Do it and say what you did.

If you cannot post a card (a Remote Control session, a subagent, a headless run), do not ask the user in text. Give the
question, the options, and your recommendation to the thread or agent that manages you. The thread that will act on the
answer posts the card. If nothing manages you, end with the same question as a short numbered list, recommended option first.

## Host compatibility

| Host | How this plugin loads |
|------|------------------------|
| **Claude Code** | Native plugin (`.claude-plugin/plugin.json`, skills, agents, hooks, commands) |
| **Grok Build** | Zero-config Claude plugin compatibility |
| **Codex** | `.codex-plugin/plugin.json` + skills + `hooks/codex-hooks.json` |
| **OpenCode** | Skills + policy via this file; `.opencode/plugin/dekc.json` registration |
| **Agent Plugins 1.0** | Root `plugin.json` |
| **Grok Bot** | Skills + `docs/GROK_BOT.md` (not a Claude-style install) |
| **LangChain Deep Agents** | `skills=` / SkillsMiddleware — `docs/LANG_CHAIN_DEEP_AGENTS.md` |

Write isolation: `docs/ISOLATION.md`. Open `/dekc-session` before writing a shared second brain.

One plugin tree, multiple hosts. Do not diverge packaging without updating [PORTS.md](./PORTS.md).

## Docs

- [User guide](./docs/user_guide/user-guide.md) — install, walks, streams/jobs, multi-cloud recipes
- [Retrieval ladder](./docs/designs/retrieval-ladder.md) — SQLite index → rg → scan; Git stays truth
- [Design doc](./docs/designs/current_design_doc.md) — AGER agent loops, adversarial rubrics, Azure Fabric / AWS / GCP
- [Typed edges](./docs/typed-edges.md)
- [PORTS](./PORTS.md)
- [Evaluation rubrics](./evaluation/index.md)

Agent loops follow [okf-agent-graph (AGER)](https://github.com/SpillwaveSolutions/okf-agent-graph): **orchestrators**, producer workers, **adversarial skeptics with rubrics**, and a lead **re-adversary-judge**. Parallel workers **append** ScratchPad lists.

## Second brain

Goal: maintain a **standard OKF schema set** for data engineering concepts and an indexed second brain used when **designing reports**, **landing data**, **defining metrics**, and **impact analysis**.

```bash
python3 scripts/dekc_brain.py "<topic>" --intent design-report|land-data|design-metric|impact
python3 scripts/dekc_schemas.py validate --bundle knowledge
```

Schemas: `schemas/okf-concepts/`. Skills: `dekc-second-brain`, `dekc-design-report`, `dekc-land-data`.

## Mission

Turn data-platform reality into a durable OKF knowledge graph: walk lakes, capture technical assets, reconstruct lineage across medallion layers, materialize **business objects + glossary**, and **grade reverse engineering** before claiming done.

**Depends on:** [project-knowledge-capture](https://github.com/SpillwaveSolutions/project-knowledge-capture), [okf-plugin](https://github.com/SpillwaveSolutions/okf-plugin), preferably [okf-agent-graph](https://github.com/SpillwaveSolutions/okf-agent-graph).

## Component map

- **Skills** — `skills/*/SKILL.md` (includes `dekc-grade`)
- **Commands** — `commands/*.md`
- **Agents** — `agents/*.md` (orchestrators + producers + adversarial judges)
- **Evaluation** — `evaluation/*-rubric.md`
- **Hooks** — `hooks/hooks.json` / `hooks/codex-hooks.json` → `scripts/dekc-curate.sh`
- **Scripts** — `scripts/dekc_*.py` (includes `dekc_grade.py`)
- **Sample** — `sample-knowledge/`
- **Config** — `.dekc/config.example.yml`

Plugin root: `${CLAUDE_PLUGIN_ROOT}`.

## Operating principles

1. OKF format only (frontmatter + body + absolute links + `links[].rel`).
2. Prefer deterministic scripts; agents extract structure from free text / SQL.
3. Idempotent writes; never invent lineage edges.
4. Direction matters: bronze → silver → gold; business objects `derived_from` tables.
5. After walks: grade (`dekc_grade.py` + adversarial judges) then `dekc_doctor.py`. Search/pack refresh `knowledge/.dekc/index.sqlite` themselves; `dekc_index.py build` is optional (`refresh --force`).
6. Progressive disclosure: 2-hop packs (~20 nodes).
7. Scrub secrets/PII on capture.
8. **No RE success without re-adversary-judge pass** (threshold 0.75) unless user waives.
9. On fail: capture missing evidence or **retract** unproven claims — never invent to raise scores.
10. Never install ripgrep (or any package) from a hook. rg is optional. `DEKC_NO_INDEX=1` / `--no-index` fall through to rg then scan.

## Orchestrators

| Agent | Role |
|-------|------|
| **data-lake-walker** | Default orchestrator: plan → produce → adversarial grade → index |
| **reverse-engineering-orchestrator** | Multi-cloud RE (Fabric/AWS/GCP), plan + LoopPolicy + fan-out |

## Query-time retrieval

Orthogonal to reverse engineering. Search, score, pack, and deepen stay in the sub-agent. The parent sees a **summary card only**.

| Agent | Role |
|-------|------|
| **data-retriever** | Query-time data-plane context. Spawn via `/dekc-retrieve`. Never dump hit lists or pack markdown into the parent. |

When the question also needs project decisions or system topology, fan out PKC **knowledge-retriever** and/or SAC **architecture-retriever** in parallel. Do not run `dekc_search.py` / `dekc_pack.py` / `dekc_brain.py` in the parent for Q&A.

## Producer workers

| Agent | Role |
|-------|------|
| **schema-scout** | Schemas, tables, columns, contracts |
| **lineage-tracer** | SQL/job lineage edges |
| **stream-job-scout** | Streams + jobs landing data (`orchestration`, `elt` plan areas) |
| **semantic-mapper** | Business objects, glossary, metrics |
| **report-cataloger** | Dashboards, reports, DAX |
| **airflow-scout** / **glue-job-scout** / **fabric-pipeline-scout** | Signal-gated orch (plan must list them) |
| **dbt-elt-scout** / **duckdb-scout** / **notebook-scout** / **dq-scout** | Signal-gated ELT / DQ |

## Adversarial subagents (rubric graders)

| Agent | Rubric | Threshold |
|-------|--------|-----------|
| **lineage-skeptic** | lineage-integrity | 0.80 |
| **business-skeptic** | business-fidelity | 0.72 |
| **stream-job-skeptic** | stream-job-landing | 0.70 |
| **coverage-skeptic** | structural / evidence slices | — |
| **layer-auditor** | doctor/validate health baseline | — |
| **re-adversary-judge** | reverse-engineering (aggregate) | **0.75** |

Hard fails: invented lineage, secrets in bodies, gold without BO when promotion claimed.

## Common commands

```bash
python3 scripts/dekc_common.py init-bundle --repo . --bundle knowledge
python3 scripts/dekc_plan.py --repo . --system "…" --scan-root <lake> --write
python3 scripts/dekc_orchestrate.py --repo . --scan-root <lake> --from-plan knowledge/.dekc/re-plan.json --area lake
python3 scripts/dekc_walk.py <lake> --repo . --bundle knowledge
python3 scripts/dekc_lineage.py --repo . --bundle knowledge materialize
python3 scripts/dekc_business.py --repo . --bundle knowledge promote-layer --layer gold
python3 scripts/dekc_grade.py --repo . --bundle knowledge
python3 scripts/dekc_index.py --repo . --bundle knowledge build
python3 scripts/dekc_pack.py tables/<slug>.md --repo . --bundle knowledge --hops 2
python3 scripts/dekc_validate.py --bundle sample-knowledge
python3 tests/test_dekc.py
```

## Specialist routing

| User language | Agent / skill |
|---------------|---------------|
| walk the lake / inventory warehouse | data-lake-walker / dekc-walk |
| plan the reverse-engineer / what scouts to spawn | dekc-plan / `dekc_plan.py` |
| reverse engineer Fabric/AWS/GCP | reverse-engineering-orchestrator |
| schema / columns / tables | schema-scout / dekc-capture-table |
| lineage / blast radius | lineage-tracer / dekc-lineage |
| streams / jobs / landing | stream-job-scout |
| Airflow / Glue / Fabric pipelines | airflow-scout / glue-job-scout / fabric-pipeline-scout |
| business meaning / glossary | semantic-mapper / dekc-business-object |
| dashboards / DAX | report-cataloger / dekc-semantic |
| grade / audit RE quality | re-adversary-judge / dekc-grade + skeptics |
| medallion health | layer-auditor / dekc-doctor |
| wireframe / architecture / ERD / job diagrams | dekc-diagram / dekc_diagram.py |
| lake / mart / catalog / stream / DQ / ingestion job | dekc-platform / dekc_platform.py |
| retrieve / what's this table / metric / impact Q&A | data-retriever / dekc-retrieve |
| search the second brain (raw hits, not parent Q&A) | dekc-search / dekc-index |
| multi-agent loop authoring | okf-agent-graph `/ager-*` + DEKC KnowledgeBind |

<!-- worklog:policy:start -->
## WikiTicket SDD (worklog)

This plugin tracks implementation with [WikiTicket SDD](https://github.com/SpillwaveSolutions/wiki_ticket_sdd).

- Install the `worklog` plugin from `SpillwaveSolutions/wiki_ticket_sdd` (Claude Code, Grok Build, Codex, Cursor).
- Config lives in `.work/config.yml`. Event log is `.work/todo.jsonl`.
- Every plan MUST end by running `worklog plan-capture`.
- Work discovered mid-flight: `worklog add --unplanned --discovered-during <item>` BEFORE doing the work.
- Never hand-edit `.work/*.jsonl` (use `worklog`) or `docs/roadmap.md` (generated).
- After changing work items, run `worklog roadmap-render` and commit the log and roadmap together.
- CLI: `worklog` on PATH, or `python3 <wiki_ticket_sdd>/bin/worklog`.
<!-- worklog:policy:end -->

