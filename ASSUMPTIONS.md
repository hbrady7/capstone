# ASSUMPTIONS.md

Every threshold, benchmark, denominator choice, and known limitation lives here.
All of these are **parameters**, centralized in `src/config.py` so a reviewer can
change one number and re-run. Defaults are listed with their rationale; change them
deliberately and note the change.

---

## 1. Presence floor (Signal A)
- **`PRESENCE_FLOOR = 10` charges** (per code, per system).
- A code counts as "present/adopted" in a system only if its **net** charge
  quantity over the analysis window is **≥ 10**. Below that, 1–2 stray lines do
  not constitute adoption and the code is treated as absent.
- Rationale: filters chargemaster noise and one-off mis-codes. Sensitivity should
  be checked at 5 and 25.

## 2. Service-mix gate (Signal A)
- Zero/near-zero volume on a candidate code is an opportunity **only if** the
  system bills **≥ 1 other code in the same department/family** above the presence
  floor. Family is defined by shared `dept_code` (primary) and the code's NCCI
  family / partner set where available.
- A system that bills **nothing** in the family is judged **not to offer the
  service** and is **dropped** from that code's opportunity set — not counted as a
  miss.

## 3. Family-imbalance benchmark (Signal B)
- **`BENCHMARK_PERCENTILE = 75`** — the pooled **75th percentile** of the
  add-on : primary ratio across all qualifying facilities is the "achievable"
  benchmark.
- A system is flagged as leaking when its **primary is present** (above floor) but
  its add-on : primary ratio is **below `BENCHMARK_PERCENTILE * (1 - MATERIALITY)`**.
- **`MATERIALITY = 0.25`** — the ratio must sit at least 25% below the benchmark
  to flag, so trivial gaps don't trigger.
- Rationale: 75th percentile = a realistically achievable peer level (not the max,
  which may be an over-coding outlier). Record any change here.

## 4. Unit normalization (both signals)
- Ratios are computed **only within a unit family**: administration-to-administration
  (e.g. `96366:96365`), time-to-time, occurrence-to-occurrence.
- **Drug / J-codes** (HCPCS `J*`, and any code billed in mg/unit increments) are
  **flagged** and **never** placed in a ratio against a time/occurrence code. They
  may be reported as volume but are excluded from add-on:primary ratios unless both
  sides are the same drug-unit family.
- Quantities are taken as **charge_quantity** (occurrences/units as billed). Where a
  code's MUE implies a per-day unit cap, MUE is used only as a sanity bound, not to
  rescale.

## 5. Denominators (Phase 3) — built from the data, not from visit counts
We have no visit counts, so encounter denominators are constructed from anchor
codes that appear on essentially every encounter:

| service line | denominator anchor | note |
|---|---|---|
| **ED** | sum of E/M `99281`–`99285` per facility ≈ ED visits | strong anchor |
| **Observation** | `G0378` units per facility ≈ observation hours | strong anchor |
| **Oncology** | initial admin codes (`96413`, `96365`, …) per facility ≈ treatment encounters | reasonable anchor |
| **Women's Health** | **defined basket** of anchor codes and/or revenue-code volume | **weaker, assumption-laden** — flagged |

- **Women's Health denominator is explicitly the weakest.** No single universal
  anchor exists; the basket is a proxy and all WH utilization rates inherit that
  uncertainty. Treat WH sizing as directional only.
- **Do not** use a denominator anchor that is itself capture-prone. Anchors above
  are high-frequency, structurally-billed codes for that reason.
- Utilization rate = `candidate_qty / denominator * 1000` at **facility** level.

## 6. Negatives (Phase 1)
- Negative `charge_quantity` / `charge_amount` lines are **credits / rebills /
  reversals**. They are **netted** against matching positive volume at the
  (facility × code × month) grain before any signal is computed.
- Count and net dollar/quantity effect are reported in the data-quality report.
  Negatives are never silently dropped and never allowed to inflate/deflate volume.

## 7. Outpatient filter (Phase 1)
- Primary analysis is **outpatient only** (the project is outpatient ARR).
  `patient_type` is mapped to OP/IP; only OP lines feed the signals.
- Any code with a **surprising IP/OP split** is surfaced as a mapping flag, not
  silently filtered.

## 8. Completion factor (post date ≠ service date)
- `post_month` is a **post** date, not a service date. The most recent **1–3
  months** are systematically incomplete.
- **`INCOMPLETE_TRAILING_MONTHS = 3`** — the trailing 3 months are flagged and
  **excluded from any annualization**. Sizing annualizes only the stable window.
- No naive ×12 on a partial month, ever.

## 9. Sizing (both signals)
- `opportunity = (benchmark_rate − facility_rate) × facility_denominator × payment_rate`
  where `payment_rate` comes from Addendum B (or is flagged MISSING_REFERENCE).
- Aggregated across under-performing facilities for a line-of-business figure.
- **Every dollar figure is labeled "indicative, pending claim-level validation."**
  These are charge-data estimates, not adjudicated-claim estimates.

## 10. Portability score
- `portability = (# of the 6 systems showing the pattern) / 6`.
- 6/6 = structural and strong; 1/6 = likely a quirk. **Six systems is a real
  cross-section but still six** — a 6/6 pattern is strong evidence, not proof.

## 11. Provenance / no fabrication
- Status indicator, payment rate, descriptor, add-on relationship, MUE → **only**
  from a loaded reference file, tagged with `source`. If absent →
  `source: "MISSING_REFERENCE"`, `needs_verification: true`, labeled judgment.
- Conditionally-packaged status indicators (**Q1/Q2/Q3**) are surfaced with their
  condition; separate payment is never assumed for them.

## 12. Known limitations
- Charge data ≠ claims data: charges may be billed but denied/bundled at
  adjudication. All findings are pre-claim signals.
- Service-line mapping depends on client-specific `dept_code` meanings and
  **requires human review** (`output/service_line_map.csv`).
- Women's Health denominator (see §5) is the weakest link.
- Add-on:primary logic depends on the NCCI AOC file being present and current.
