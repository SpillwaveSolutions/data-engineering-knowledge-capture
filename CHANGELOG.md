# Changelog

## Unreleased

## 0.8.0 — 2026-12-21

Walk lineage and table-first search (planning-board #392). These changes
merged after v0.7.0 (`178c24f`) in PRs #63 (`0cf1be5`) and #68
(`708066f`).

### What changes for you

- The walk resolves schema-qualified SQL refs such as `silver.vehicle_trips`
  to the exact table page. It no longer makes phantom stub pages for them.
- Each output table gets `derived_from` edges from its own SQL, so the
  lineage walk can follow a table upstream.
- Search ranks a table page just above its `/queries/` or `/sql/` sibling
  in the default `terms` ranker. A pack that starts from the top hit now
  starts at the table and walks its lineage. `--rank bm25` does not change.
- The cost is pack size. On the sealed set, the pack token mean goes from
  387.9 to 520.8 (+34%) and the p50 from 408 to 472.

### Methodology

- These are lab retrieval scores: the recall of golden source pages in the
  top-k hits plus the pack. They are not LLM-judged answer quality. All work
  was $0 except the Tech Council reviews.
- The lab ran a DEV loop with one lever at a time on a frozen DEV set of 61
  Harborline rows. Each lever passed a screen against the baseline before
  it moved on. The walk fix (levers A and B) became the new baseline `d0`,
  and `dD` (table first) was the winning search lever.
- Sealed sets were written, checked, and run by separate agents. The
  builder never saw a sealed row or a run file, only aggregates. A separate
  scorer applied a pass rule that was frozen before the run.
- The Tech Council (Grok, Codex, and Claude Opus seats) reviewed the design
  and every result set.
- Port to v0.7.0, DEV recheck: `d0` 0.848 and `dD` 0.905 overall,
  downstream 0.609 and 0.929. Council pass 86.
- Sealed v3 was retired. 15 of 20 queries returned no hit on either arm, so
  v3 did not measure `dD`. Council pass 89.
- Sealed v4 design: a reach rule (each 2-to-4-word query must reach a
  source page in the `d0` top 5), checked on `d0` only. The lift therefore
  covers only rows that `d0` can already reach. Council pass 93 on round 6.
  One answer-text edit after the checker's 3-round cap is disclosed. Answer
  text does not enter the score.
- Sealed v4 result, one run: total 0.846 to 0.900, downstream 0.683 to 0.900
  (5 of 20 rows), 3 rows up and 0 down. Every rule of the frozen pass rule
  passed. Token mean 520.8 (cap 581.85), p50 472 (cap 670). Council pass 93.

### Known issues

- Since v0.7.0, Porter2 stemming drops DEV row hb19 (source, "customer
  accounts") from 1.0 to 0.5, because a business-object page ranks first.
  This release does not fix it.

## 0.7.0 — 2026-12-16

Search and stemming (planning-board #406, #392). These changes merged
after v0.6.0 (`b2635e9`) in PRs #61 and #64.

### What changes for you

- Search finds the right page more often. Plural and tense forms now
  match ("tables" finds "table", "scheduled" finds "schedule").
- Words match whole. A search for "log" no longer hits "catalog", and a
  ticket key like `IF-123` matches only that ticket.
- The default ranking stays the whole-word terms ranker. BM25 is
  available with `--rank bm25` if you want it.
- Status and trust keys no longer reorder results. Only title,
  description, tags and body are scored.
- A missing or wrong implicit bundle root now errors instead of quietly
  searching another folder. An explicit `--bundle` folder is searched as
  given.

### Methodology

- Every merged search change was scored as its own lever in the
  retrieval lab before merge. Stage 1 is a $0 deterministic recall and
  rank check of the plugin's own `dekc_search` on frozen question sets,
  main vs PR, each arm run twice (`PYTHONHASHSEED=0`), with ordered
  verdicts INVALID > HARM > PASS > NEUTRAL > HOLD. For DEKC the lab used
  61 frozen harborline questions plus 10 sample questions, with
  `--engine scan`. No LLM judge was run, so model spend was $0.
- The first DEKC#61 (BM25 as default) scored HARM: MRR 0.7033 to 0.6598
  with 34 worse ranks, mostly from BM25 body term frequency on Query and
  SQL pages that repeat table names. Fix `5327beb` kept the whole-word
  terms ranker as the default with BM25 opt-in. Lever L5 then scored
  NEUTRAL: MRR 0.7033 to 0.7385, with no group loss.
- DEKC#64 (Porter2 in the terms ranker), lever L9, scored NEUTRAL. Known
  limit: question hb62 moved from rank 1 to rank 4.
- The scoring plan and every result set went through Tech Council review
  (Grok, Codex and Claude Opus seats) over many rounds. The final round
  (9d) passed at 75/100 with 0 blockers. The Council's last round on DEKC
  found two issues, both fixed before merge: the prefilter dropped
  sky/city forms (fixed in `41e5b25`, 0 misses on the Snowball
  vocabulary), and an explicit `--bundle` without `index.md` was refused
  (fixed in `e913e5f`).
- `okf_stem.py` matches snowballstemmer 2.2.0 on all 42,646 words of
  snowball-data's english/voc.txt. The same file (sha256 `8ec784f0`) ships
  in SAC, PKC, RKC and DEKC.

### Changed

- **`--rank terms` is the default** (`5327beb`, #406 lab score L5). The
  lab score found BM25 worse than the whole-word terms ranker on the
  lab's DEKC sets (MRR 0.703 to 0.660, 34 worse ranks), mostly because
  Query and SQL pages repeat table and column names. The default is an
  AND match on whole words: title ×10, description ×5, tags ×4, body up
  to 8, English stop words dropped. `--rank bm25` is opt-in. It is
  OR-semantics BM25 over every concept, with statistics from the whole
  bundle (`scripts/dekc_rank.py`). On that ranker, title tokens count 3×
  and description tokens 2×, and an identifier the bundle holds whole
  replaces its split parts (`0d7b763`).
- **Whole words.** Neither ranker treats "log" as a hit inside "catalog".
  "if", "ie" and "tif" still match nothing in pages that say "notify" and
  "diff".
- **Metadata is not content.** Only title, description, tags and body are
  scored, so status and trust keys cannot reorder results.
- **Porter2 stemming** (`scripts/okf_stem.py`). The old suffix chopper
  stripped "es" before "s" and never restored a final "e", so
  "table"/"tables", "pipeline"/"pipelines", "database"/"databases",
  "source"/"sources" and "schedule"/"scheduled" were different tokens
  (13 of 15 common pairs split). Porter2 (Snowball English), stdlib only,
  runs on the index and the query. Identifiers (`fct_orders`,
  `gold.orders`, `dbt-core`) stay whole next to their stemmed parts.
  BM25 uses it (`2d9b04c`). The default terms ranker uses it too: a plain
  query word matches every word with the same stem, and identifiers and
  references match as written (`a14cd3e`).
- **Ticket references stay whole** (`9bcbaf5`). `IF-123` is one token. It
  is not split into the stop word "if" and `123`, so `PR-123` and "if 123
  rows" are not evidence for `IF-123`, and `IF-123` does not match
  `IF-1234`.
- **Stem-safe index and ripgrep prefilter** (`41e5b25`). The prefilter
  used to search for the prefix a word shares with its own stem, so
  "skies" looked for "skies" and "cities" for "citi", and a page that only
  said "sky" or "city" was dropped before the ranker. Porter2 forms of one
  stem differ only in the stem's last letter, so the prefilter now uses
  the stem minus that letter, cut to the part the word shares. Under 3
  letters the term is left out of the prefilter. No miss on the 42,633-word
  Snowball vocabulary (the old rule missed 1,547 pairs).
- **Bundles.** A missing or wrong implicit root errors instead of falling
  back to another folder such as `sample-knowledge/`, and that root must
  contain `index.md` (`7cad055`). An explicit `--bundle` folder is
  searched as given, even when it has no root `index.md` (`e913e5f`).

## 0.6.0 — 2026-12-08

OKF v0.3 (planning-board #391). Built and tested against second-brain-core
v0.4.0 (`0c45aec`), the release that ships OKF v0.3. See [docs/OKF_V03.md](docs/OKF_V03.md).

### Changed

- Writers store OKF v0.3 shapes: `generated: {by, at}`, `verified` events,
  `status` draft, stable or deprecated (#365, #366). One conversion in
  `write_concept` covers every writer. A capture with SQL, columns or a source
  URI records a `dekc-evidence/1` check, never a `human:` one. Saving the same
  meaning keeps `generated.at`.
- Walk and grade outcomes move to `x-dekc-run`. Record words move to
  `x-sbc-record`.
- Frontmatter goes through the shared YAML-safe writer (`okf_v03.py`, #363).
  The reader now ends a nested map at its own indent.
- Each typed edge has `target` and `to`, and a `## Related` body link (#369).
  Search, the index (schema 2) and packs read the body without that mirror.
- Catalog `index.md` and `log.md` have no frontmatter. `log.md` puts the
  newest date first (#364). A new bundle declares `okf_version: "0.3"`.
- Concept schemas type the v0.3 shapes.
- `sample-knowledge` is migrated: OKF's validator reports 0 errors and
  0 warnings (was 33 and 246).

### Added

- `dekc_migrate.py` and `/dekc-migrate`: the DEKC pass, second-brain-core's
  one-pass migration, and the `okf_version` declaration after strict
  validation. Uses the second-brain-core Haiku and Codex checkers and files
  tickets on this repository.
- SessionStart offer (`dekc-hook-migrate-offer.sh`, Claude and Codex). Silent
  unless the bundle needs the migration.
- OKF's own validator in CI against `okf-baseline.json` (#367).
- `tests/test_okf_v03.py`, and `tests/fixtures/okf-v02-sample` (the untouched
  0.5.3 sample).

### Fixed

- `log.md` is written in second-brain-core's form: newest entry first, no
  blank line between entries. Core v0.4.0 holds a migrated log in any other
  form, so `declare` refused every migrated bundle. Text that opens a day
  stays above the entries. An append tidies older days too. A log with a code
  fence is held, not sorted. CI checks that the copied `okf_*.py` helpers match
  the pinned Core.
- `test_workflow_errors` no longer writes catalogs into `sample-knowledge`.


### Independent review verdict

Overall verdict: the December effort went well on engineering honesty, with real mechanical retrieval wins but uneven coverage. SAC 0.6.0 is the clearest win — side-by-side module recall jumped from about 6% to 100%. RKC's block-subject fix reproduced; big judged scores stay lab-only. PKC nested edges and BM25 check out; the private-brain follow-up bump is unverified. DEKC is a migration cut, grade flat at 0.915. Headline LLM-judged percentages are credible but not re-runnable from public artifacts.

Independent side-by-side review dated 2026-12-11 (deterministic proxies + in-repo
harnesses; LLM-judge scores not re-run). Full write-up also kept at
[docs/capture-plugin-release-review.md](docs/capture-plugin-release-review.md).

### Independent review analysis

#### Capture plugin release review

Review of recent SpillwaveSolutions OKF ContentPack releases for **system-architecture-capture (SAC)**, **project-knowledge-capture (PKC)**, **research-knowledge-capture (RKC)**, and **data-engineering-knowledge-capture (DEKC)**, plus **okf-plugin** where shared methodology / eval harness ties in.

Primary evidence: tagged releases, `CHANGELOG.md`, GitHub release bodies, in-repo eval docs/tests, and **side-by-side empirical runs** on a cloud VM (2026-12-11). No Anthropic API key was available, so LLM-judge answer-accuracy numbers from the "second-brain retrieval lab" could **not** be re-scored; deterministic proxies and in-repo harnesses were run instead.

##### Shared release wave (OKF v0.3)

| Plugin | Latest tag | Tag SHA (short) | Published (America/Chicago) | Theme |
|--------|------------|-----------------|-----------------------------|--------|
| okf-plugin | v0.9.0 | `8aeb498` | 2026-12-08 11:11 CT | Trust tiers, body edge mirrors, derived rank opt-in |
| PKC | v0.12.0 | `e470fbf` | 2026-12-08 11:11 CT | Trust shapes in writers / doctor / digest |
| SAC | v0.7.0 | `eafa147` | 2026-12-08 11:11 CT | Trust shapes + YAML-safe quoting |
| RKC | v0.4.0 | `0f74426` | 2026-12-08 11:12 CT | Trust + lifecycle + edge mirror |
| DEKC | v0.6.0 | `b2635e9` | 2026-12-11 08:25 CT | OKF v0.3 on second-brain-core v0.4.0 (`0c45aec`) |

Shared methodology claimed for the OKF v0.3 cut (copied across SAC/PKC/RKC/okf-plugin changelogs; DEKC has a parallel but distinct check story):

- One-pass `okf_migrate.py` with **>270** Core tests on legacy fixtures
- Retrieval checked before/after each apply; rollback if recall breaks
- **13** Tech Council rounds (Grok, Codex, Claude Opus); final **79/100**, no reproduced blockers
- Live repair of a **2,535**-file private brain: **2,293** rewritten, **242** held; second run **0** changes; "retrieval did not change"
- `OKF_RANK=derived` measured on "#315 KPIs": recall and tokens **identical** to default → ships **off**

**Assessment of that shared claim:** process discipline looks real (fail-closed migration, CI validator baselines, Tech Council). The private-brain and #315 KPI numbers are **not independently reproducible** from public checkouts. Identical copy-paste of the methodology block across plugins is a documentation risk (looks like one experiment, not four).

---

##### 1. system-architecture-capture (SAC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.7.0** | 2026-12-08 | `eafa147` | OKF v0.3 trust shapes, YAML-safe quoting, OKF validator in CI |
| **v0.6.0** | 2026-12-05 | `bd40c6a` | **Code retrieval core** from retrieval lab (#344): module code bodies, BM25+identifier search, section reads, reader loop; nested `rel:` maps |
| v0.5.7 | 2026-09-19 | `8f24df0` | rg-path / fail-closed rg (baseline for retrieval claims) |

Doc: `docs/retrieval-lab.md` in the SAC repo.

###### Claimed evals & numbers

**Harness (lab):** frozen facts on book-gen + **skilz-cli @ `a6df487`** (26 tuning / 12 held out); Haiku answers; blind Sonnet judge (1 / 0.5 / 0); held-out never used for tuning; winners confirmed with 3 repeats; judge–human agreement claimed **97%**.

**Claimed before/after on plugin output (skilz-cli):**

| | Tuning | Held out | Recall@5 | Tokens |
|---|--------|----------|----------|--------|
| 0.5.7 (1 run) | **0.308** | **0.250** | **0.00** / **0.00** | ~5k |
| 0.6.0 (3 runs) | **0.840** | **0.944** | **0.73** / **0.67** | ~7k |

Not shipped: lazy reader (held-out **0.958 → 0.833**), book-gen extras, doc2query, extra hop.

###### Empirical verification (this review)

**Compared:** SAC **v0.5.7** (`8f24df0`) vs **v0.6.0** (`bd40c6a`).

**Corpus:** public `SpillwaveSolutions/skilz-cli` at `a6df487420298642d44ca15d50e301fea3387bed` (matches changelog).

**Procedure:** `sac_scan.py --domains code` + `sac_capture.py --scan-json` into separate knowledge trees; then deterministic **module-page recall@5** over 65 queries (25 non-test `src/` module-name queries + 40 symbol queries, seed `20261205`). Gold = owning `modules/<slug>.md`. **3 repeats** each version.

| Version | module recall@5 (3 runs) | mean | pstdev | stub/WriteEvent as top-1 |
|---------|--------------------------|------|--------|---------------------------|
| 0.5.7 | 0.062, 0.062, 0.062 | **0.062** | **0.000** | **0.938** |
| 0.6.0 | 1.000, 1.000, 1.000 | **1.000** | **0.000** | **0.000** |

Also: `tests/test_source_recall.py` on v0.7.0 — **OK** ×3 (test absent on 0.5.7).

**Could not re-run:** judged answer accuracy **0.25 → 0.944** (no frozen 38-question set in-repo; no Anthropic API for Haiku/Sonnet judge).

**Assessment:** Directional claim is **strongly supported**. 0.5.7 retrieval is dominated by Function/Method stubs and WriteEvents (matches lab narrative that recall@5 was ~0). 0.6.0 credits module pages and is deterministic. Our proxy is *easier* than the lab's held-out set (we get 1.00 module recall vs their 0.67 source-file recall@5), so it does **not** independently certify **0.944** judged accuracy — but the magnitude of the retrieval fix is real, not noise (pstdev 0).

**Concerns:** Baseline judged score used **1 run** vs 3 for 0.6.0; lab questions not public; Python-only code bodies.

---

##### 2. project-knowledge-capture (PKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.12.0** | 2026-12-08 | `e470fbf` | OKF v0.3 trust shapes |
| **v0.11.0** | 2026-12-06 | `a8b9323` | Opt-in BM25 + schema keyword field; follow-up reads |
| **v0.10.2** | 2026-12-05 | `734fc8c` | Nested `rel:` map edges restored (lab-found) |
| v0.10.1 | 2026-10-21 | `80712a7` | Schema completeness (pre–nested-rel / BM25) |

###### Claimed evals & numbers

Private client brain (**3,607** notes; not in repo). **36** frozen Qs (22 tune / 14 holdout). Haiku + blind Sonnet.

**v0.11.0 BM25 + keyword field (3 runs):**

| | Tuning | Held out | Tokens |
|---|--------|----------|--------|
| Before | 0.852 | 0.917 | 8.8k |
| After | **0.917** | **0.905** | **7.3k (−17%)** |

Plugin-only recall@5: tuning **0.64 → 0.73**; held out **0.86 → 0.86**.

Follow-up reads (1 run each): held out **0.893 → 0.964**; all-36 **0.917 → 0.944**.

**v0.10.2 nested `rel:`:** **597** dropped edges on that brain; judged scores **unchanged** with fix alone; graph hop rejected (1.9× tokens, recall@5 **0.69 → 0.53**).

###### Empirical verification

**Nested `rel:` edge coverage** (synthetic map with 4 expected targets; 3 runs):

| Version | SHA | Coverage of 4 edges | pstdev |
|---------|-----|---------------------|--------|
| 0.10.1 | `80712a7` | **0.25** (links: only) | 0 |
| 0.10.2 | `734fc8c` | **1.00** | 0 |
| 0.12.0 | `e470fbf` | **1.00** | 0 |

**BM25 keyword proxy** (4-note synthetic brain where answers hang on people/date/id fields; `use_rg=False`, `use_index=False`; 5 queries; 3 runs):

| Setup | recall@5 mean | pstdev |
|-------|---------------|--------|
| 0.10.2 default (terms) | **0.00** | 0 |
| 0.11.0 / 0.12.0 `--rank terms` | **0.00** | 0 |
| 0.11.0 / 0.12.0 `--rank bm25` | **1.00** | 0 |

**Source recall unit test:** absent on 0.10.1; **OK** ×3 on 0.10.2, 0.11.0, 0.12.0.

**Could not re-run:** private 3,607-note judged scores; follow-up end-to-end Haiku/Sonnet loop.

**Assessment:** Nested-rel fix is **confirmed** and was a real graph hole. BM25+keyword field shows a **large, deterministic** gain on a keyword-shaped fixture aligned with the changelog's ablation story (weight 0.25). Held-out judged gain for BM25 alone was within noise (**0.917 → 0.905**); the meaningful judged bump they emphasize is **follow-ups** (**0.893 → 0.964** held out) — that part remains **unverified** here. Private corpus → external audit limited.

---

##### 3. research-knowledge-capture (RKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.4.0** | 2026-12-08 | `0f74426` | OKF v0.3 |
| **v0.3.2** | 2026-12-06 | `0aa35a3` | Follow-up reads (`--exclude`) |
| **v0.3.1** | 2026-12-05 | `6ce59ec` | Block subject + facet tiebreak; strict verdict rule |
| **v0.3.0** | 2026-12-05 | `1a89c3a` | `rkc_sections.py` dump-section retrieval |
| v0.2.11 | 2026-11-05 | `163164b` | Pre-sections baseline |

###### Claimed evals & numbers

Real multi-vendor research corpus (six deep-research reports + ledger). Frozen/sealed questions; Haiku + blind Sonnet; key-term proxy used in loop.

**Lab / plugin claims (judged):**

| Cut | Metric | Before → After |
|-----|--------|----------------|
| 0.3.0 lab | Sealed holdout (22) | **0.705 → 0.932** |
| 0.3.0 lab | Holdout disagreements (10) | **0.55 → 0.95** |
| 0.3.1 | Former holdout disagreements (now tuning) | **0.75 → 1.00** (with verdict rule) |
| 0.3.1 | Sealed all 21 | **0.833 → 0.952** (with verdict rule) |
| 0.3.2 | Sealed all 21 | **0.952 → 0.929** (authors: gain **not proven**; shipped for parity) |

###### Empirical verification

**`tests/test_sections.py`:** v0.3.0 **10/10 OK** ×3; v0.3.1 **11/11 OK** ×3; v0.3.2 / v0.4.0 **12/12 OK** ×3. v0.2.11: **`rkc_sections.py` absent**.

**Exact block-subject regression** (same question + `per_report=1`, `cap=120` as `test_section_keeps_its_block_subject_and_facet_breaks_ties`; 3 runs):

| Version | `ab12cd3` in NOTES top section | pstdev |
|---------|--------------------------------|--------|
| 0.3.0 | **False, False, False** | 0 |
| 0.3.1 (defaults) | **True, True, True** | 0 |
| 0.3.1 `anchor_ctx=False, facet=False` | **False** ×3 | 0 |
| 0.4.0 | **True** ×3 | 0 |

**Could not re-run:** sealed 21/22 judged scores on the private six-report corpus; 0.3.2 follow-up Haiku loop.

**Assessment:** The **0.3.0→0.3.1** ranking fix that the changelog highlights is **reproduced exactly** and is deterministic. Broader judged jumps (0.705→0.932, etc.) remain **lab-reported only**. Authors correctly **did not claim** a 0.3.2 score win (sealed **0.952→0.929**); that honesty is a positive validity signal. Small sealed N (21) ⇒ one question ≈ ~0.05 score — noise floor matters (they document answer-to-answer variance on identical context).

---

##### 4. data-engineering-knowledge-capture (DEKC)

###### What changed recently

| Version | Date | SHA | Highlights |
|---------|------|-----|------------|
| **v0.6.0** | 2026-12-11 (tag; changelog header 2026-12-08) | `b2635e9` | OKF v0.3 + fail-closed migrate (#60/#62); sample validator **33 err / 246 warn → 0 / 0** |
| v0.5.3 | 2026-09-12 | `81002fd` | Plan → signal-gated orch/ELT fan-out |
| v0.5.2 | 2026-09-12 | `46c9f64` | Query-time `data-retriever` |
| v0.5.0 | 2026-08-30 | `4926577` | Retrieval ladder (SQLite/FTS5 + rg) |

###### Evals that exist

**Not** the retrieval-lab judged Q&A loop. Instead:

- Rubrics under `evaluation/` in the DEKC repo (RE aggregate threshold **0.75**; lineage **0.80**; business **0.72**; stream/job **0.70**)
- Automated partial scores: `scripts/dekc_grade.py`
- Adversarial LLM skeptics (process, not published numerical before/after in recent changelogs)
- Release notes for 0.6.0: retrieval **identity** check on sample (search/lineage/pack same ranking); Tech Council rounds; fail-closed migrate fixes

**No claimed judged-answer before/after** for DEKC in the Dec retrieval-lab wave.

###### Empirical verification

**`dekc_grade.py --bundle sample-knowledge --json`**, 3 runs each:

| Version | SHA | score | pass | pstdev | criteria (stable) |
|---------|-----|-------|------|--------|-------------------|
| 0.5.3 | `81002fd` | **0.915** | True | 0 | structural 0.9, lineage 1.0, stream/job 1.0, business 0.92, evidence 0.645, adversarial 1.0 |
| 0.6.0 | `b2635e9` | **0.915** | True | 0 | **identical** |

**`tests/test_retrieval_ladder.py`:** OK ×3 on both 0.5.3 and 0.6.0.

**Assessment:** Recent DEKC release is a **schema/migration correctness** cut, not a retrieval quality leap. Automated grade **unchanged** — consistent with "retrieval did not change" messaging. Rubric/adversarial RE grading is a **different** eval family (capture fidelity), sound as a gate, but **no public before/after RE scores** were claimed or found for this window. Evidence criterion stuck at **0.645** on the sample (below some human-rubric bars) — grade still passes via other weights.

---

##### 5. okf-plugin (shared substrate)

| Version | Date | SHA | Role in this story |
|---------|------|-----|--------------------|
| **v0.9.0** | 2026-12-08 | `8aeb498` | OKF v0.3 envelope; derived rank opt-in (off) |
| v0.8.5 | 2026-12-05 | `7ad38f0` | Nested map keys no longer clobber `type` |
| v0.8.4 | 2026-12-05 | `14aeee0` | Nested `rel:` parse (same lab finding as PKC 0.10.2; recall@5 hop experiment **0.69 → 0.53**) |

Shared harness: **second-brain retrieval lab** (planning-board #344 / #315), not a package inside these four repos. Frozen questions and private brains are **outside** public plugin trees. okf-plugin contributes parser/validate/pack ranking; domain retrieval gains land in SAC/PKC/RKC.

---

##### Empirical method notes (controls)

| Control | What we did |
|---------|-------------|
| Same machine | Cloud VM, 2026-12-11 |
| Version pinning | `git worktree` detached at release tags (SHAs above) |
| Same corpus | skilz-cli @ `a6df487` for SAC; shared fiction fixtures for RKC/PKC synthetics; each DEKC tag's own `sample-knowledge` |
| Repeats | 3 runs wherever scores reported; pstdev recorded |
| Stochastic LLM judge | **Not available** (`ANTHROPIC` unset) — stated as blocker, not estimated |
| Lab frozen Q sets | **Not in public repos** (org code search for sealed/holdout artefacts returned 0) |

---

##### Overall verdict

**The December effort went well on engineering honesty and on the retrieval cuts that shipped with measurable harnesses — with uneven coverage across the four plugins.**

1. **SAC 0.6.0** is the clearest win: lab claims are ambitious (**0.25 → 0.944** held-out judged), and our independent skilz-cli capture/search proxy shows a **deterministic collapse of stub pollution** (module recall@5 **0.062 → 1.000**, pstdev 0). Judged accuracy itself is still **lab-only**.
2. **RKC 0.3.x** methodology is the most carefully documented (sealed sets, disclosed retuning, 0.3.2 **non-claim**). We **reproduced** the headline 0.3.1 block-subject fix exactly; large judged deltas remain unreplicated without the private corpus + API.
3. **PKC 0.10.2 / 0.11.0** fixes are real (nested edges **0.25 → 1.0** coverage; BM25 keyword proxy **0 → 1** on a schema-keyword fixture). The private-brain judged follow-up bump is plausible but **unverified** here; BM25 alone was already near ceiling on holdout in their own table.
4. **DEKC 0.6.0** succeeded as an **OKF v0.3 / migrate fail-closed** release (validator 33/246 → 0/0). It is **not** part of the retrieval-lab accuracy race; our grade scores are **flat at 0.915**.
5. **Shared validity risks:** private corpora and unpublished question files; LLM-as-judge without public transcripts; tiny sealed N for RKC; copy-pasted OKF v0.3 methodology block; SAC baseline judged run count = 1. None of that invents the gains we *could* measure — those gains are large and zero-variance on deterministic proxies.

**Bottom line:** Recent capture-plugin releases couple a coordinated OKF v0.3 migration with a serious retrieval-lab pass on SAC/PKC/RKC. Independent side-by-side runs **confirm** the mechanical retrieval improvements (SAC module recall, RKC block-subject ranking, PKC nested edges + BM25 keywords) and show **no DEKC grade regression**. The headline LLM-judged percentages are **credibly reported** but **not re-executable** from public artifacts without the private brains and model API.

## 0.5.3 — 2026-09-12

Breadth-first reverse-engineering plan, matching SAC 0.5.6’s plan → task list →
signal-gated specialist fan-out, without replacing DEKC’s adversarial judges.

### Added

- **`dekc_plan.py`**: cheap map of scan roots + optional export paths. Writes
  `.dekc/re-plan.md` / `.json` / progress (ranked areas, checklists, suggested
  sub-agents). `mark` / `show` for done/blocked. Signal-gated: no Airflow
  markers → no `airflow-scout`.
- **`dekc_orchestrate.py --plan-only`** and **`--from-plan --area`**. Same flags
  on `dekc_walk.py`. Unattended orchestrate plans first, then captures only
  domains the plan detected.
- Skill **`dekc-plan`** / command `/dekc-plan`. Orchestrators teach plan →
  ranked task list → producer specialists → existing skeptics →
  `re-adversary-judge`. Query-time `data-retriever` stays separate.
- Signal-gated specialists: `airflow-scout`, `glue-job-scout`,
  `fabric-pipeline-scout`, thin `adf-scout` / `stepfunctions-scout` /
  `composer-scout` / `cron-loader-scout`, `dbt-elt-scout`, `duckdb-scout`,
  `notebook-scout`, `dq-scout`.
- Cheap walk capture for DuckDB, `.ipynb` SQL cells, Delta `_delta_log`,
  orchestration job stubs, and DQ markers (GE / Soda / dbt tests — no runtime).

### Notes

- DEKC owns data orchestration + ELT/ETL. SAC owns CI/CD. Actions that only
  trigger Glue/dbt are a cross-link note, not a Pipeline noun.
- No live Glue/S3/Fabric control-plane calls. Exports/mirrors only.

## 0.5.2 — 2026-09-12

Query-time retrieval sub-agent, matching the PKC/SAC parity pattern: search +
score + pack + deepen stay off the parent; the parent gets a summary card only.

### Added

- **`data-retriever`** agent — retrieval-only. No capture, walk, reverse
  engineer, or knowledge writes. Returns a retrieval card (seed, fit, engine,
  pack stats, lead nodes, lineage note, gaps, next).
- **`/dekc-retrieve`** skill + slash command. Parent must spawn `data-retriever`
  and must not run `dekc_search.py` / `dekc_pack.py` in-process for Q&A.
  Orthogonal fan-out: PKC `knowledge-retriever`, SAC `architecture-retriever`.
- `dekc_pack.py --summary` — compact card-friendly output, bodies off (root
  included), fail-closed token budget. Retriever prefers `--tiny --summary`.

### Notes

- Reverse-engineering agents (`data-lake-walker`, `lineage-tracer`, …) are
  unchanged. Query-time is a separate section on the RE orchestrator.

## 0.5.1 — 2026-08-31

Correctness patch for catalog rendering and the rg-backed reverse index. Both
defects were found by porting the system-architecture-capture v0.5.4 fixes to
the shared DEKC code.

### Fixed

- `refresh_catalog_index()` no longer crashes on a YAML scalar title.
  `title: 421` parses as an int, and `_escape_link_label()` assumed a string,
  so one legacy title aborted the refresh after capture had already written
  concepts. A falsy-but-real title (`0`, `false`) also no longer falls back to
  the file stem.
  ([#51](https://github.com/SpillwaveSolutions/data-engineering-knowledge-capture/issues/51))
- The rg-backed lineage pack no longer drops matches when the bundle is
  addressed through a symlink. `rg_list_files()` resolves its hits, so
  `path.relative_to(bundle)` raised and the handler silently discarded a real
  lineage neighbor while the pack still reported `reverse_index: rg`.
  ([#52](https://github.com/SpillwaveSolutions/data-engineering-knowledge-capture/issues/52))

## 0.5.0 — 2026-08-30

Retrieval ladder: Git + Markdown stays source of truth. Accelerators are disposable.
Replaces the JSON `knowledge/.index/` inverted index (which was committed by accident).

### Added

- **ripgrep accelerator** for search and pack. `dekc_search.py` uses `rg -l` as a
  candidate prefilter when `rg` is on PATH (or `DEKC_RG_PATH` / `PKC_RG_PATH` /
  `OKF_RG_PATH`). Ranking stays in Python, so scores match a full scan.
  `--no-rg` forces the linear walk. Missing rg is not an error. Never installed
  from a hook.
- **rg-backed reverse index** in `dekc_pack.py`. Inbound discovery is
  `rg -lF` of the concept path; the current file is always parsed for outbound
  typed-flow + SQL lineage (the file almost never contains its own path).
- `dekc_doctor.py` reports a **toolchain** section (rg found/missing, FTS5, index).
- **SQLite/FTS5 incremental index.** `scripts/dekc_index.py` writes
  `knowledge/.dekc/index.sqlite` (gitignored). Search and pack self-heal via
  mtime+size on every call. LIKE on a stored haystack is the default candidate
  prefilter so Python scores stay identical to a scan. `--engine fts` is the
  FTS5 MATCH opt-in. `--no-index` / `DEKC_NO_INDEX=1` fall through to rg then
  scan. `/dekc-index` skill for status/refresh/drop. `build` remains an alias
  for `refresh --force` (CI / existing skills).
- SQL lineage edges store `origin` (the file that authored them) so incremental
  delete does not leak table-to-table edges after the source file vanishes.
- Retrieval ladder locked in [`docs/designs/retrieval-ladder.md`](docs/designs/retrieval-ladder.md).

### Changed

- Host manifests (`.opencode/plugin/dekc.json`, `public/data/catalog.json`)
  lockstep with root `plugin.json` **0.5.0**. They were still labeled 0.4.2.

### Notes

- Pack identity: lineage is undirected for every visited node; extra non-lineage
  `links[]` still attach to the focus only. Graphs match a scan unless
  `--engine fts`.
- `dekc_pack.py --mermaid` still calls `build_graph` (full scan). Accepted leftover.
- Do not ignore the whole `.dekc/` directory — `.dekc/config.example.yml` is
  committed. Gitignore only `**/.dekc/index.sqlite*`.

## 0.4.3 — 2026-08-30


- `dekc_doctor.py` reports toolchain (ripgrep / SQLite FTS5). Search already
  goes through `knowledge/.index`; rg is optional, not a second index.

## 0.4.2 — 2026-08-25

Fabric reverse-engineering walk fixes ([#44](https://github.com/SpillwaveSolutions/data-engineering-knowledge-capture/issues/44)).

### Fixed

- **#26** YAML `description: >` / `|` is a block scalar, not a nested map. `_patch` no longer eats `timestamp` / `rel` / `status`.
- **#27** `dekc_grade.py` coerces non-string descriptions instead of TypeError.
- **#28** Schema `contains` merges; last table no longer wins.
- **#29** `slugify` keeps a `pipe` token; `--slug` / `--fabric-id`; colliding titles suffix `-2`.
- **#30** Generated captures default `verified: false` unless `--verified` or SQL/columns.
- **#31** `--source` without SQL/evidence is `related_to`, not `sourced_from`.
- **#32** LineagePath accepts absolute paths; BI hops use `queries`; no automatic `transforms_to`.
- **#33** IngestionJob layer `writes_to` only with `--lands-as`; `--refreshes` for semantic refresh.
- **#34** DataLake mermaid lists only the layers passed.
- **#35** `workflow` subcommand errors and points at `ingestion` / `transformation`.
- **#36** Vacuous SemanticModel body sentence removed.
- **#37** WriteEvents opt-in (`DEKC_WRITE_EVENTS=1` / `--write-event`); gitignore fragment.
- **#40** `build_graph` reads PKC `rel:` maps as well as `links[]`.
- **#42** `vw*` / `x_vw*` / `CREATE VIEW` capture as View.
- **#43** One `log.md` line per CLI invocation.

### Added

- **#38** `dekc_walk.py --fabric-items` / `--pbi-bindings` / `--inventory` (filesystem walk remains).
- **#39** `dekc_grade.py` / `dekc_doctor.py` default to the 29 DEKC nouns; `--prefix` / `--tag` / `--since` / `--all`.
- **#41** `--fabric-id` / `--workspace` / `--dataset-id` / `--fabric-type` on capture CLIs.

## 0.4.1 — 2026-08-24

- Noun-ownership migration guide:
  [`docs/user_guide/noun-ownership-migration.md`](docs/user_guide/noun-ownership-migration.md)
  (data `Workflow` → `IngestionJob`; mixed Diagram/AgentNode stay with SAC/AGER).

## 0.4.0 — 2026-08-24

### Changed

- **Noun ownership.** DEKC keeps the data plane. Removed leaked types:
  `AgentNode`, `Workflow` (AGER), `ContextPack` / `BaseConcept` (okf-plugin),
  `Diagram` / `Wireframe` (SAC).
- Registry 0.3.0 lists the 29 DEKC nouns. README has the full table.
- Dual-owned names documented: `Dashboard`, `DataLake`, `GlossaryTerm` (also SAC).

## 0.3.5

- WikiTicket SDD (worklog) is the tracking system for this plugin.


## 0.3.4

- Three-host hooks: Codex + Cursor-native when Claude hooks exist.


## 0.3.3 — 2026-08-17

- **Cursor host.** `.cursor-plugin/plugin.json` (Cursor Plugins) plus `.cursor/rules/second-brain.mdc`. Docs: `docs/CURSOR.md`. `docs/GROK_BOT.md` now covers Grok Bot spawning Cursor cloud agents.

Notable changes to **data-engineering-knowledge-capture**. Newest first.

## 0.3.2 — 2026-08-16

### Added

- ContextPack token budget matches second-brain-core 0.3.3 / PKC 0.7.2: default 1/4 of `SECOND_BRAIN_WINDOW_TOKENS` (128000 → 32000). Override with `--max-tokens` or `SECOND_BRAIN_PACK_MAX_TOKENS`.
- Pack is **fail-closed** when the rendered subgraph exceeds the budget. `--write` is skipped.
- Bodies off unless that node is the pack root. Neighbors keep title, type, path, and frontmatter `description` only.
- Node clip (`--max-nodes` / `--tiny`) is not a token budget.
- Implements part of [okf-plugin#55](https://github.com/SpillwaveSolutions/okf-plugin/issues/55).

## 0.3.1 — 2026-08-16

### Added

- Required identity on every knowledge write: `--author` or `SECOND_BRAIN_IDENTITY`.
- `write_knowledge()` stamps `author` and emits a `WriteEvent`. `write_concept` stays pure.
- Wired through capture, walk, platform, diagram, business, brain `--write`, pack `--write`, grade `--write`, and link.
- Fail-closed tests. Scan / pack / grade / brain print-only paths do not require identity.

## 0.3.0 — 2026-08-15

### Added

- **Multi-host bindings + write isolation.** Root Agent Plugins 1.0 `plugin.json`, Grok Bot / Deep Agents / isolation / onboarding docs, host wrappers, vendored `scripts/brain_session.py`, and `dekc-session` skill/command.
- Concurrent writers read `main` and write `brain/<actor>/<session-id>`. Close via PR against the checkout's existing remote.
- Isolation tests use fictional **lumenfield-detector** / **northstar-console** actors only.

## 0.2.1 — 2026-08-13

### Changed

- **Aligned BaseConcept with the shared okf-plugin envelope.** Required frontmatter
  is now `type` + `title` only (`description` and `timestamp` stay recommended).
  `dekc_validate.py` and every type schema were updated so a mixed second brain
  with PKC/SAC nodes that omit those fields still validates.
- **`truth_state` union.** Accepts PKC/SAC values (`snapshot`, `superseded`,
  `archived`) in addition to DEKC's `current | historical | proposed`.

## 0.2.0 — 2026-08-10


Six fixes, all found by running this plugin alongside `project-knowledge-capture`
and `system-architecture-capture` against a single shared bundle.

### Fixed

- **Frontmatter round-trip doubled backslash escaping.** The dumper escaped
  backslashes and quotes; the reader stripped only the surrounding quotes. Every
  write-modify-write cycle re-escaped already-escaped text, doubling the
  backslash count each pass. Worse here than in the sibling plugins, because both
  `write_concept` and `refresh_catalog_index` do a read-modify-write and the
  latter is driven by the curate hook — so ordinary editing compounded it. It was
  also self-concealing: reading back with the same parser returned a value that
  looked correct. (#3)

- **A bracketed concept title dropped the catalog edge.** `Fact [Sales]` rendered
  as `[Fact [Sales]](/tables/a.md)`, which the graph reader's link regex cannot
  match. That produces a *missing* edge rather than a broken one, and `validate`
  reports only broken edges — so the concept lost its catalog backlink silently.
  Note this half needs the matching reader change to take effect: backslash
  escaping does not rescue a reader whose label class is `[^\]]+`. (#2)

- **The `· <layer>` annotation broke shared bundles.** It fired for any concept
  with a `layer` key in any of the 32 catalogs, including the 8 that
  `system-architecture-capture` also declares — whose renderer emits a bare
  `- [label](path)`. So a shared catalog flipped on every alternation between
  plugins. Now scoped to catalogs only this plugin owns; all three plugins render
  a shared catalog byte-identically. (#4)

- **`refresh_catalog_index` accepted any catalog name.** It now refuses catalogs
  this plugin does not declare, so an outside caller cannot drive this renderer
  over a sibling's catalog. On its own this does *not* stabilise a shared
  bundle — for a catalog two plugins both declare it passes in both — which is
  why the annotation scoping above is the load-bearing change. (#4)

- **`resolve_knowledge_root` fell through to `sample-knowledge/` in silence.**
  When the configured root is not an initialized bundle, resolution probes other
  candidates. That is reasonable; not saying so was not. There are 16 call sites
  and only `dekc_doctor` announced the bundle it used — and this repo ships a
  `sample-knowledge/`, so a capture run inside a clone wrote there. (#5)

- **The curate hook refreshed all 32 catalogs on every edit.** Each refresh is a
  whole-file read-modify-write, so rapid edits raced by construction. Now scoped
  to the catalog containing the edited file. (#6)

- **`dekc_link --help` advertised eight relations, none of which produced a
  lineage edge.** The intersection of `DEFAULT_RELATIONS[:8]` with the set
  `build_graph` honours was empty, and `--rel` is unvalidated. Four relations the
  plugin itself emits and documents as flow — `lands_as`, `lands_into`,
  `visualizes`, `consumes_stream` — were also ignored, so packs built from them
  were incomplete. The honoured set is now named constants, those four are
  honoured, and the help names what actually works. `implements`/`documents`
  still produce no edge: `graph.json` is lineage adjacency by design. (#7)

### Added

- A `.gitignore` fragment at `templates/gitignore-fragment` and a README note,
  since nothing previously told users the derived `.index/` should not be
  committed. Uses `**/.index/`, which holds at any depth and for every bundle
  rather than one hardcoded name. (#8)

- `dekc_index` now explains a zero-edge lineage graph instead of writing a bare
  `0` that is indistinguishable from a failed build.

## 0.1.0

Initial release.
