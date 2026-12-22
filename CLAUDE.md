# CLAUDE.md

Guidance for Claude Code (and Grok Build) when working in this repository.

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

## What this is

**DEKC** is a *plugin*, not only an app. It ships skills, slash commands, agents, hooks, and Python scripts that capture data-platform knowledge into an OKF graph. A TanStack explorer demo visualizes `sample-knowledge/`.

Depends on **PKC** + **OKF**. Dual/quad host: Claude, Grok, Codex, OpenCode — see PORTS.md.

## Commands

```bash
python3 tests/test_dekc.py
python3 tests/test_dekc_plan.py
python3 tests/test_retrieval_ladder.py
python3 scripts/dekc_validate.py --bundle sample-knowledge
python3 scripts/dekc_doctor.py --bundle sample-knowledge
npm run test
npm run dev          # explorer on :8080
npm run typecheck
npm run build
```

Add new `scripts/dekc_*.py` is covered the moment it lands: `npm run py:compile` and CI both `py_compile scripts/dekc_*.py`.

## Layout

- `skills/`, `commands/`, `agents/`, `hooks/`, `scripts/`
- `.claude-plugin/`, `.grok-plugin/`, `.codex-plugin/`, `.opencode/`
- `sample-knowledge/` — retail medallion demo
- `src/` — explorer UI (optional surface for demos)

## Conventions

- OKF frontmatter required: `type`, `title`, `description`, `timestamp`
- Absolute in-bundle links; typed `links[].rel` for lineage/business edges
- Never invent edges; prefer scripts over freehand Markdown when possible
- Reverse engineering: plan (`dekc_plan.py`) → signal-gated specialists → adversarial skeptics/rubrics (`dekc_grade.py`, re-adversary-judge); no success without pass
- Retrieval: Git + Markdown is truth. `knowledge/.dekc/index.sqlite` is a disposable SQLite/FTS5 accelerator (gitignored, mtime+size self-heal). Ripgrep is optional (`DEKC_RG_PATH`). Search and pack must keep working when rg or FTS5 is absent. Never install packages from a hook. See `docs/designs/retrieval-ladder.md`. Do not resurrect JSON `.index/`.

## Docs

- User guide: `docs/user_guide/user-guide.md`
- Design (AGER loops + Fabric/AWS/GCP + streams/jobs): `docs/designs/current_design_doc.md`
- AGER: https://github.com/SpillwaveSolutions/okf-agent-graph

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

