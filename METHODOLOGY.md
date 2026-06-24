# METHODOLOGY.md

The repeatable, auditable process for identifying outpatient ARR opportunities
from hand-entered charge data. This is the **first** ARR opportunity-identification
effort for the team, so the method is a primary deliverable: it is built to be
**re-run across sessions and extended to new service lines** by editing config and
pasting more data — not by rewriting logic.

> **Cardinal rule:** *Facts come from sources. Judgment comes from the model.*
> Reimbursement facts enter only via a loaded reference file or an `add-ref`
> transcription, each stored with provenance. The reasoning layer interprets
> grounded facts; it never supplies one. Missing fact → `UNKNOWN` + verification
> flag.

---

## Pipeline (all driven from the persistent store)

```
add ─────────▶ store (code × metric × grain × entity, observed-vs-unobserved)
add-ref ─────▶ store.references (fact + provenance)
                       │
   status ◀────────────┤   next ◀──────── (gap analysis: what unlocks the most)
                       │
   analyze ────▶ ground facts + Signal A/B + strength/CV/portability/evidence/sizing
                       │                          → output/analysis_records.json
   reason  ────▶ (optional LLM) judgment prose on top of grounded facts
                       │
   build   ────▶ QA audit → xlsx workpaper + 4 research workpapers + deck outline
```

Every command is safe to run repeatedly and degrades gracefully: anything blocked
by missing data is reported (and routed by `next`), and the rest still runs.

## Phase 1 — Ingestion
- **Matrix** (Excel pivot) and **labeled** parsers; forgiving cleaning (`$`, `,`,
  `%`, `—`/`n/a`/blank → observed zero). Metric/grain inferred (override with
  `--metric` / `--grain`). Entity labels normalized (`SystemA` ≡ `A`).
- **Observed vs unobserved** tracked explicitly: a blank cell is an observed zero;
  an entity absent from a paste is unobserved and never stored as zero.
- **Anomaly flags on entry:** negatives netted + flagged; drug/J-code vs
  time/occurrence mixing flagged (never ratioed together); percentage-mislabel
  sanity; implausible code format flagged (not dropped).
- **Idempotent merge:** newest value wins; new metric/entity adds; no duplicates.

## Phase 2 — Service line & service-mix
- Service line resolved: explicit entry > code hint > `UNSPECIFIED`.
- **Service-mix inference:** a system performs the family iff a sibling code (same
  service line) is billed above the presence floor there. Signal A only fires
  where the mix is present.

## Phase 3 — Denominators & signals
- Encounter denominators from anchor codes per service line (ED E/M; G0378 obs
  hours; initial chemo admin; Women's Health basket — **flagged weak**).
- **Signal A** (adoption gap), **Signal B** (family imbalance vs pooled p75),
  **signal strength 0–100** (volume-weighted shortfall / gap starkness),
  **coefficient of variation**, **portability X/N**, **evidence-sufficiency 0–100**
  (systems entered + grounded + primary/siblings + denominator), **indicative
  sizing band** (under-performers brought to median/p75/max × rate), **three
  lights**. Units normalized before any ratio.

## Phase 4 — Guided acquisition (`next`)
Ranks the highest-impact missing pastes: missing primary volumes (unlock Signal B,
weighted by add-on volume + payability) > Addendum B SI/rate > denominator anchors
> service-line tagging > unobserved-system fill-in. Each rec states the reason and
the exact analysis it unlocks.

## Phase 5 — Reasoning layer
Per code, a grounded-facts packet (each fact + source) + an evidence packet (signals)
→ one strict-JSON record (schema in `oro/schema.py`). Judgment fields stay
`JUDGMENT PENDING` unless `reason` (LLM) fills them. The reasoning step never
asserts a fact absent from the packet; conditional packaging (Q1/Q2/Q3) is
surfaced, never assumed payable. Records written incrementally.

## Phase 6 — QA & deliverables
- **QA audit:** every grounded fact carries a valid source; MISSING facts,
  needs_verification items, and conditional codes are listed (`output/qa_report.md`).
- **Deliverables:** `opportunity_pipeline.xlsx` (Pipeline ranked by signal ×
  evidence × materiality, By-Service-Line, Assumptions, Data-Entered audit,
  Reference-Provenance), `research_<ServiceLine>.md` ×4, `DECK_OUTLINE.md`
  (portfolio: safe bets / differentiated finds / moonshot, three-lights each). All
  dollars are labeled bands.

## Extending to a new service line
1. Add the line + its denominator anchors + code hints to `oro/config.py`.
2. Paste its codes (tag with `--service_line=<line>`).
3. Re-run `analyze` / `build`. No core logic changes.

## Auditability
Every fact → a `source`. Every threshold → `oro/config.py`, documented in
`ASSUMPTIONS.md`. Every paste → an entry in the store's `entry_log`. The store is
human-readable JSON, inspectable at any time.
