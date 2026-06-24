# ORO Opportunity Engine

A **research-and-analysis engine** that identifies new outpatient **ARR (annual
recurring revenue)** implementation opportunities for a healthcare
revenue-cycle-management (RCM) capstone, across four service lines —
**Emergency Department, Observation, Women's Health, and Oncology** — using
charge-level data from six health-system clients, with **every reimbursement
fact grounded in authoritative CMS reference files.**

> **The single most important rule:** *Facts come from files. Judgment comes from
> the engine.* Every status indicator, payment rate, descriptor, add-on
> relationship, and max-unit value is read from a loaded reference file and tagged
> with its source — or it is flagged `needs_verification` and labeled judgment.
> No reimbursement fact is ever stated from memory.

---

## What it hunts — two opportunity signals

- **Signal A — Adoption gap.** A code is billed materially in some systems and is
  near-zero/absent in others, *and the absent system clearly performs the service*
  (it bills other codes in the same department/family). The service-mix check
  separates a real gap from a clinical non-event.
- **Signal B — Family-imbalance gap (stronger).** A system bills the
  **primary/initial** code but is missing or under-billing the **add-on/partner**
  code relative to peers. The primary proves the service happens, so the missing
  add-on is leakage. Partner relationships come **only** from the NCCI Add-On Code
  file — never from memory.

Both signals are scored for every candidate, plus a **portability score** (how
many of the six systems show the pattern) and an **indicative sizing** figure.

---

## Pipeline

| Stage | Script | Output |
|---|---|---|
| 0 | `src/00_scaffold.py` | repo + env sanity check |
| 1 | `src/20_load_charges.py` | `build/base.parquet`, data-quality report |
| 1 | `src/10_load_reference.py` | `reference_table.parquet` (unified code lookup) |
| 2 | `src/30_service_lines.py` | `output/service_line_map.csv` (flagged for review) |
| 3 | `src/40_denominators.py` | `build/denominators.parquet` |
| 4 | `src/50_signals.py` | `build/signals.parquet` |
| 5 | `src/60_analyze.py` | grounded-facts + evidence packets → `output/analysis_records.json` |
| 6 | `src/70_qa.py` | provenance / guardrail QA report |
| 6 | `src/80_deliverables.py` | `output/opportunity_pipeline.xlsx`, `research_*.md`, `DECK_OUTLINE.md` |

Run the whole thing:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/run_all.py        # runs every stage in order, skipping blocked steps
```

Each script also runs standalone (`python src/50_signals.py`). Every stage that
depends on a missing input **logs exactly what is missing and where to obtain it,
then continues** with everything not blocked by it.

---

## Inputs you must provide (gitignored)

```
data/charges.csv       # full line-level charge extract (all codes, all systems)
data/candidates.csv    # ~20 curated candidate codes (the deep-analysis focus)
reference/addendum_b.* # OPPS Addendum B — SI, APC, payment rate, short descriptor
reference/ncci_aoc.*   # NCCI Add-On Code edits — add-on → primary map (Signal B)
reference/ncci_mue.*   # NCCI MUE (outpatient hospital) — max units/day
reference/hcpcs_descriptors.*  # HCPCS Level II descriptors (free from CMS)
```

See [`data/README.md`](data/README.md) and [`reference/README.md`](reference/README.md)
for exact sourcing instructions. The engine runs without any of them — affected
facts are emitted with `source: "MISSING_REFERENCE"` and `needs_verification: true`.

---

## Confidentiality

`data/`, `reference/`, `build/`, and `output/` are **gitignored**. Only code,
`METHODOLOGY.md`, `ASSUMPTIONS.md`, and `README.md` are committed — never raw
client charge data, never licensed CMS/AMA files, never aggregated outputs by
default. All reasoning operates on **code-level aggregates**, never raw lines, and
never leaves this environment.

## Status

This is the **first** ARR opportunity-identification effort for the team, so the
**methodology is as much the deliverable as the findings**. See
[`METHODOLOGY.md`](METHODOLOGY.md) (the repeatable process) and
[`ASSUMPTIONS.md`](ASSUMPTIONS.md) (every threshold and choice).
