# OKF v0.3 in DEKC

DEKC writes and reads OKF v0.3 bundles. This page lists what changed for a
DEKC bundle, and how to migrate an old bundle. Planning board: #391.

## What a DEKC concept looks like now

| Field | OKF v0.2 (DEKC 0.5.3) | OKF v0.3 |
| --- | --- | --- |
| Who and when | `author`, `timestamp`, `generated: true` | `generated: {by, at}` |
| Checks | `verified: true` | `verified: [{by, at}]`. A capture that read SQL, columns or a source URI records `by: dekc-evidence/1`. A walk or grade receipt, a pack, and a diagram that DEKC generated record it too, for the work that DEKC checked itself. |
| Lifecycle | `status: active`, `completed`, `failed` | `status: stable`. Run outcomes stay under `x-dekc-run`. Other record words stay under `x-sbc-record`. |
| Edges | `links: [{target, rel}]` | `links: [{target, to, rel}]`, and one `## Related` body link per in-bundle edge |
| Catalog `index.md` and `log.md` | frontmatter | no frontmatter. `log.md` puts the newest date first. |
| Root `index.md` | `okf_version: "0.2"` | `okf_version: "0.3"`, set only after strict validation |

DEKC fields stay as they are: `layer`, `fqn`, `truth_state`, `wiki_key`,
`sql_fingerprint`, `hop_count`, `nodes`, and the Fabric and Power BI keys.
New keys use the `x-dekc-` prefix (#371).

## Rules the writer keeps

- DEKC never writes a `human:` check. Only a person records one.
- Saving the same meaning again keeps `generated.at`. A recorded check then
  stays current. A changed meaning moves `generated.at` past every earlier
  check. The earlier checks stay in the file as history.
- A status word that DEKC does not know stops the write. DEKC does not guess.
- Search, the SQLite index, packs, grade and brain read the body without the
  `## Related` mirror. The mirror repeats `links`, so scores and pack tokens do
  not change. A search hit now shows `status: stable` where it showed `active`.
- In a bundle that is not migrated yet, a capture writes the concept pages it
  touches in v0.3 shapes, one page at a time. A legacy `verified: true` on such
  a page is carried forward as a check by `okf-migrate/0.3`, as the shared
  migration does. Catalog pages and `log.md` keep their legacy shape until you
  run `/dekc-migrate`.
- A status word that DEKC cannot map stops a write. When a capture only adds
  an edge to such a page, DEKC holds the page, leaves it as it is, and goes on.

## Migrate an old bundle

Use `/dekc-migrate` in Claude Code or Codex. A session-start note offers it
when the bundle needs it. The skill asks before it changes a file.

The script steps are:

1. `dekc_migrate.py prepare --apply` moves DEKC catalog pages, `log.md`, and
   walk and grade records. It keeps the old page frontmatter in one trailing
   `x-sbc-legacy` comment. It holds a page that would lose a body line.
2. `dekc_migrate.py sbc -- apply` runs second-brain-core's `okf_migrate.py`.
   It rewrites all files or none, and it checks that the Core readers return
   the same results.
3. `dekc_migrate.py declare --apply` runs OKF's own validator with no
   baseline. It sets `okf_version: "0.3"` only when the bundle has no error
   and no warning.

`dekc_migrate.py` finds second-brain-core from `--sbc`, `$SBC_ROOT`, or the
plugin cache next to DEKC. Install second-brain-core if it is missing.

Turn the offer off with `DEKC_MIGRATE_OFFER=0`, or snooze it with a date in
`<bundle>/.okf-migrate-snooze`.

## Results on the sample bundle

`sample-knowledge` before (DEKC 0.5.3): 33 errors and 246 warnings from
OKF's validator. After: 0 errors and 0 warnings, `okf_version: "0.3"`.

- 34 pages from the DEKC pass, 84 files from the shared migration, 0 held.
- A second run changes nothing.
- `dekc_search` on every engine, `dekc_lineage` upstream and downstream, and
  `dekc_pack` return the same results before and after.
- `tests/fixtures/okf-v02-sample` keeps the untouched 0.5.3 bundle. The
  retrieval benchmark (#392) uses it as the legacy baseline.

## Known limits

- A rewalk of the same lake still updates some tables and the walk record
  on every run, as in 0.5.3: the walk rewrites a table without the lineage
  edges that a later step adds. Each update now moves `generated.at`, so a
  check on those tables goes stale. Follow-up ticket.
- The shared migration holds an `index.md` that has `tags`. The DEKC pass
  covers DEKC's own catalogs. A catalog that DEKC does not declare stays
  held. Reported to second-brain-core.
- The shared `okf_edges.py` does not know about code fences. A link inside a
  fence counts as a body link, and a fenced line that matches a mirror line
  exactly is hidden from readers. Files on disk do not change. The fix belongs
  in second-brain-core, because DEKC copies that file byte for byte.
- `prepare --apply` writes each DEKC page whole, one at a time. It has no
  journal. A rerun picks up the rest, because a converted page no longer
  starts with `---`.
