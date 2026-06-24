# METHODOLOGY.md

The repeatable, auditable process for identifying outpatient ARR opportunities.
This is the **first** ARR opportunity-identification effort for the team, so the
method is a primary deliverable: it is built to be **re-run on new quarters and
extended to new service lines** by editing config and the service-line map — not
by rewriting logic.

> **Cardinal rule:** *Facts come from files. Judgment comes from the engine.*
> Reimbursement facts (status indicator, payment rate, descriptor, add-on
> relationship, MUE) are read from loaded CMS reference files and tagged with their
> source, or flagged `needs_verification`. Nothing reimbursement-related is stated
> from memory.

---

## Pipeline overview

```
charges.csv ─┐
             ├─▶ [1] ingest+clean ─▶ base.parquet ─┐
candidates ──┘                                     │
                                                   ├─▶ [3] denominators ─┐
reference/*  ─▶ [1] load reference ─▶ reference_table.parquet            │
                                                   │                     │
                          [2] service-line map ◀───┘                     │
                                                   │                     │
                                                   ▼                     ▼
                                              [4] signals (A + B, portability, sizing)
                                                   │
                                                   ▼
                          [5] grounded-facts + evidence packets ─▶ reasoning ─▶ analysis_records.json
                                                   │
                                                   ▼
                          [6] QA (provenance/guardrails) + deliverables (xlsx, research md, deck)
```

Orchestrated by `src/run_all.py`. Every stage that depends on a missing input
**logs precisely what is missing and where to obtain it, then continues** with
everything not blocked by it. A missing reference file degrades facts to
`MISSING_REFERENCE` / `needs_verification` rather than halting the run.

---

## Phase 1 — Charge ingestion & cleaning  (`20_load_charges.py`)
1. **Column auto-mapping** to the canonical schema (variants detected; mapping
   logged to `build/column_mapping.json`). Never assume column names.
2. **Type-cast**; parse `post_month` to a real month start date.
3. **Negatives** (credits/rebills/reversals) isolated and **netted** at
   facility × code × month; counts and net effect reported. (ASSUMPTIONS §6)
4. **Outpatient filter** for the primary analysis; surprising IP/OP splits
   surfaced as mapping flags. (ASSUMPTIONS §7)
5. **Completion-factor** flag: trailing N months marked incomplete, excluded from
   annualization. (ASSUMPTIONS §8)
6. Outputs `build/base.parquet` + a one-page **data-quality report**
   (`output/data_quality.md`): rows, date span, systems, facilities, negatives,
   nulls, completion warning.

## Phase 1 (parallel) — Reference loading  (`10_load_reference.py`)
- Loads each present file in `reference/` (csv/xlsx/xls/txt by filename prefix),
  normalizes to a unified **`reference_table.parquet`** keyed by code with columns:
  `descriptor`, `status_indicator`, `apc`, `payment_rate`, `is_addon`,
  `primary_codes`, `aoc_type`, `mue_max_units`, plus a **`*_source`** column for
  every fact. Missing files → facts marked `MISSING_REFERENCE`.

## Phase 2 — Service-line mapping  (`30_service_lines.py`)
- Draft mapping from `dept_code` / `dept_description` (**primary**) and
  `revenue_code` (**tiebreaker only**, e.g. 762→Observation, 450→ED) to the four
  service lines. Written to `output/service_line_map.csv` and **flagged for human
  review** — only the client knows what department codes mean.
- Revenue code is never a primary opportunity signal — tiebreaker for ambiguous
  departments only.

## Phase 3 — Denominators  (`40_denominators.py`)
- Encounter denominators built from anchor codes per service line
  (ASSUMPTIONS §5). Utilization rate = `qty / denominator × 1000` at facility
  level. Women's Health denominator explicitly flagged as the weakest.

## Phase 4 — Signal computation  (`50_signals.py`)
Operate at **facility** level, then **pool across all six systems** for portable
patterns. Normalize units before any ratio (ASSUMPTIONS §4).

- **Signal A — adoption gap:** per-system presence (volume, qty, % shares),
  **service-mix flag** (bills neighbors but not this code = real gap; bills nothing
  = drop), **presence floor** applied.
- **Signal B — family-imbalance gap:** join **NCCI AOC** to get add-on→primary
  relationships (from file only). Per system, compute **add-on:primary ratio**;
  pool the distribution (min/median/**p75**/max). Flag systems where the primary is
  present but the ratio is materially below benchmark (ASSUMPTIONS §3).
- **Portability score:** how many of 6 systems show the pattern.
- **Sizing:** `(benchmark − facility) × denominator × payment_rate`, aggregated,
  labeled indicative.
- Output `build/signals.parquet`.

## Phase 5 — Reasoning layer  (`60_analyze.py`)
Builds, per candidate code, a **grounded-facts packet** (everything from the
reference files, each fact tagged with its source) + an **evidence packet** (the
computed signals, per-system pattern, ratios, portability, sizing). These packets
are the only thing the reasoning step sees — **code-level aggregates only, never
raw client lines, never leaving this environment.**

The reasoning step returns one **strict-JSON record per code** (schema in
`src/schema.py` / spec §7). It reasons about: plain-English meaning; service-line
confirmation; opportunity type (justified by evidence); leakage **mechanism**; why
present in some systems not others (gap vs service-mix); documentation requirement
(**judgment → `needs_verification`**); CMS reimbursement note (grounded SI + rate,
Q1/Q2/Q3 called out); recommendation; confidence + the exact claims to spot-check.

Records are written **incrementally** to `output/analysis_records.json` and the
pipeline commits after each batch so a mid-run failure never loses completed work.
The reasoning step **never asserts a fact not present in the grounded-facts
packet.** See `src/60_analyze.py` header for how the reasoning provider is wired
(LLM API if configured, else packets are emitted for review).

## Phase 6 — QA + deliverables  (`70_qa.py`, `80_deliverables.py`)
- **QA:** verifies every reimbursement fact in every record carries a `source`;
  lists `MISSING_REFERENCE` / `needs_verification` items; checks unit-family and
  conditional-packaging guardrails. Report → `output/qa_report.md`.
- **Deliverables:**
  1. `output/opportunity_pipeline.xlsx` — ranked pipeline + By-Service-Line +
     Assumptions + Data-Quality + Reference-Provenance tabs, conditional
     formatting, every dollar labeled indicative.
  2. `output/research_<ServiceLine>.md` ×4 — per-line research workpapers.
  3. `output/DECK_OUTLINE.md` — slide-by-slide final-deck outline as a portfolio
     (safe bets / engine-surfaced finds / one moonshot) with three-lights status.

---

## Extending to a new service line
1. Add the line + its anchor denominator codes to `src/config.py`
   (`SERVICE_LINES`, `DENOMINATOR_ANCHORS`).
2. Add its `dept_code` patterns to the service-line mapping rules in
   `30_service_lines.py` and re-review `output/service_line_map.csv`.
3. Add candidate codes to `data/candidates.csv`.
4. Re-run `python src/run_all.py`. No core logic changes required.

## Auditability
- Every fact → a `*_source` column / JSON `source` field.
- Every threshold → `src/config.py`, documented in `ASSUMPTIONS.md`.
- Every run → deterministic intermediates in `build/`, human reports in `output/`.
