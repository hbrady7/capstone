# ASSUMPTIONS.md

Every threshold, benchmark, denominator choice, and known limitation. All are
parameters centralized in `oro/config.py` — change one and re-run. Defaults below
with rationale.

---

## 1. Presence floor
- **`PRESENCE_FLOOR = 10`** charges. A code counts as "present" in a system only at
  ≥ 10; below that is noise, not adoption. Service-mix likewise requires a sibling
  ≥ 10.

## 2. Observed vs unobserved (data model)
- A blank / `—` / `n/a` cell in a paste is an **observed zero** — a real absence,
  the adoption signal. An entity simply **not in a paste** is **unobserved** and is
  never stored as zero. Signal A fires only on observed-zero (with service-mix);
  unobserved systems become a `next` recommendation, never a finding.

## 3. Service-mix gate (Signal A)
- Zero volume is an opportunity only where a **sibling code (same service line)** is
  billed above the presence floor in that system. No sibling activity → the system
  doesn't perform the family → dropped, not flagged.

## 4. Family-imbalance benchmark (Signal B)
- **`BENCHMARK_PERCENTILE = 75`** — pooled 75th percentile of the add-on:primary
  ratio across systems where the primary is present. A realistically achievable
  peer level (not the max, which may be an over-coding outlier).
- **`MATERIALITY = 0.25`** — flag only when a system's ratio is ≥ 25% below the
  benchmark, so trivial gaps don't trigger.

## 5. Unit normalization
- Ratios only within a unit family and only on **`charge_quantity`**. **Drug /
  J-codes** (and `Q####` supply codes) are flagged and never ratioed against
  time/occurrence codes.

## 6. Signal strength (0–100)
- **Signal B:** volume-weighted mean percent shortfall below benchmark,
  `(p75 − ratio)/p75`, weighted by primary volume. **Signal A:** fraction of
  service-performing systems where the code is an observed gap, scaled by peer
  volume. A code's strength is the max of its two components. Ranking by strength is
  defensible; "below p75" alone is not.

## 7. Coefficient of variation
- `std/mean` of the metric across observed systems. High CV with a high ceiling =
  structural leakage (some capture, some don't) — the productizable pattern.

## 8. Evidence sufficiency (0–100), separate from confidence
- 40 pts: systems entered (capped at 6). 25: reference grounded (SI present). 20:
  primary present (add-ons) or siblings present (non-add-ons). 15: denominator
  available. Reflects **how much we know**, distinct from how strong the pattern is
  — this structurally honors "six systems is still six."

## 9. Portability
- `(# systems showing the pattern) / (# systems entered)`. Always read alongside
  evidence sufficiency: "2/2" ≠ "6/6".

## 10. Denominators (built from data)
| line | anchor | note |
|---|---|---|
| ED | 99281–99285 | strong |
| Observation | G0378 | strong |
| Oncology | 96413/96365/96409/96416 | reasonable |
| **Women's Health** | basket (76801/76805/76811/76815/59400/59510/76817/59025) | **WEAK — directional only** |
- Utilization = `code_qty / denominator`. Never use a capture-prone anchor.

## 11. Indicative sizing band
- low / expected / high = bring under-performers to **median / p75 / max** peer
  utilization, each `(target − facility) × denominator × OPPS rate`. Blocked (and
  said so) if the rate or denominator is missing. **Always labeled "indicative,
  pending claim-level validation."** Charge data ≠ adjudicated claims.

## 12. Three-lights validation
- **data-pattern:** signal strength ≥ `DATA_PATTERN_LIGHT_MIN_STRENGTH = 40` and
  ≥ 2 systems show it. **payability:** grounded SI is separately payable or
  conditional. **external-corroboration:** an `external` (OIG/CERT) ref entered.

## 13. Conditional packaging
- SI in {Q1, Q2, Q3} → pays separately only under stated conditions; surfaced
  explicitly and flagged for verification, never assumed payable.

## 14. Negatives & completion factor
- Negative values are credits/rebills — netted and flagged, never silently
  absorbed. If monthly data is entered, the most recent
  `INCOMPLETE_TRAILING_MONTHS = 3` are systematically incomplete (post ≠ service
  date) and must not be annualized naively.

## 15. Entity normalization
- `SystemA`, `System A`, `sys_A`, and `A` collapse to `A`; longer real names
  (facilities) are preserved. Prevents the same system being double-counted.

## 16. Provenance / no fabrication
- Every reimbursement fact carries a `source` — a reference kind with optional
  `(manual, <date>)` provenance, or `MISSING`/`UNKNOWN`. The reasoning layer never
  supplies a fact.

## 17. Known limitations
- Charge data are pre-claim signals; may be denied/bundled at adjudication.
- Service-line tagging depends on client code meanings — review it.
- Women's Health denominator (§10) is the weakest link.
- Signal B depends on the NCCI add-on relationship being entered.
- N systems is a real cross-section but still N — phrase findings accordingly.
