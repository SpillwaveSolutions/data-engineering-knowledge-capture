---
name: dekc-migrate
description: Migrate a legacy OKF v0.2 DEKC bundle to OKF v0.3 in one checked pass (DEKC pages and run records, then second-brain-core's shared migration, then the okf_version declaration), run a low-cost background checker, and offer a ticket for this plugin. Use when the session-start note offers it, or the user says migrate, upgrade the bundle, or OKF v0.3 on a DEKC bundle.
---

# dekc-migrate

One pass, no hand rechecks. Nothing changes until the user says yes. DEKC
does not fork the migration: the engine, the checker and the ticket tool are
second-brain-core's. DEKC adds one pass before and one declaration after.
Details: [docs/OKF_V03.md](../../docs/OKF_V03.md).

Every question to the user is multiple choice with the recommended option
first and marked. Never ask an open question.

`D="${CLAUDE_PLUGIN_ROOT}/scripts/dekc_migrate.py"`, `BUNDLE` is the bundle
the session note named (default `knowledge`), and
`REPO=SpillwaveSolutions/data-engineering-knowledge-capture`.

## 0. Find second-brain-core

`python3 "$D" sbc --bundle BUNDLE -- detect --quick`. If it prints
`second-brain-core with okf_migrate.py not found`, stop and offer:

- **Install second-brain-core (recommended)**, from the same marketplace.
- **Point at a checkout**: set `SBC_ROOT=<path>` and run again.

`SBC` below is the folder above the `scripts/` folder that `dekc_migrate.py`
found (`$SBC_ROOT`, or `second-brain-core/<version>` next to this plugin).

## 1. Check for an interrupted run

If `BUNDLE/.okf-migrate-journal` exists, an earlier migration stopped before
it finished. Tell the user, and ask before you run
`python3 "$D" sbc --bundle BUNDLE -- recover`. Report what it restored.

## 2. Plan

The plan reads the bundle and writes nothing. Print it to standard output:

```bash
python3 "$D" prepare --bundle BUNDLE
python3 "$D" sbc --bundle BUNDLE -- plan --summary
```

The shared plan holds DEKC catalog pages and `log.md` (they carry `tags`) and
reports `completed` as unmapped: step 4 fixes those first, so do not count
them as holds. Count the DEKC holds from the `holds` list of `prepare`.

## 3. Ask

Show changed, held and the top hold reasons in three lines, then ask:

- **Migrate now (recommended)**: apply this plan; held files stay as they are.
- **Snooze 7 days**: write the date 7 days from today (`YYYY-MM-DD`) to
  `BUNDLE/.okf-migrate-snooze`.
- **Not now**: ask again next session.

## 4. Apply

Apply only after the user picks **Migrate now**. Keep the reports out of git:
add `.okf-migrate-reports/` to `.gitignore` if it is not there, because the
reports list local paths.

```bash
mkdir -p .okf-migrate-reports
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
python3 "$D" prepare --bundle BUNDLE --apply > ".okf-migrate-reports/$STAMP-dekc-apply.json"
python3 "$D" sbc --bundle BUNDLE -- apply > ".okf-migrate-reports/$STAMP-apply.json"
python3 "$D" declare --bundle BUNDLE --apply
```

- `prepare` exit 1 means some DEKC pages are held, unchanged. List them.
- `apply` exit 0 or 1 (1 = some files held) is success. Exit 3 means an
  error or a retrieval difference and every file was rolled back: say so
  plainly and stop.
- `declare` sets `okf_version: "0.3"` only when OKF's own validator reports
  no error and no warning. Exit 1 is not a failure: report the validator
  line and the held files that block it.

## 5. Check in the background

Start the checker on the shared apply report and keep working while it runs:

- **Claude Code**: spawn the `okf-migration-checker` agent (second-brain-core,
  Haiku) in the background with
  `Mode: check. REPORT=<path> BUNDLE=<path> SBC=<SBC>`.
- **Codex**: run `"<SBC>/scripts/okf-migrate-check-codex.sh" check <report> BUNDLE --background`
  and read `<report>.check.md` when it exists.

The checker's fix hints name `/sbc-migrate`. On a DEKC bundle, rerun
`/dekc-migrate` instead.

## 6. Offer the ticket

Relay the checker's reply. If it recommends a ticket, show
`python3 "<SBC>/scripts/okf_migrate_tickets.py" draft --report <report> --repo REPO`
output's title and ask:

- **File the ticket (recommended)**:
  `python3 "<SBC>/scripts/okf_migrate_tickets.py" file --report <report> --repo REPO --yes`.
- **Skip**.

Tickets go to this plugin's repository with the `okf-migration` label and
hold counts and category names only: no paths, titles, names or note
content. Never paste anything from a full report into a ticket.
