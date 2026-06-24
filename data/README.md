# `data/` — confidential client inputs (gitignored)

Drop the two required files here. **Nothing in this folder except this README is
committed.** This is client-confidential RCM data — keep it local.

## `charges.csv` (REQUIRED)
The complete line-level charge extract — **all codes, all systems**, not just the
candidate shortlist. The engine needs the full set to compute denominators,
partner-code ratios, and service-mix flags.

Canonical columns (the loader auto-detects close variants — see the mapping it
logs in `build/column_mapping.json`):

| canonical column | meaning |
|---|---|
| `health_system` | parent client system (≈6) |
| `source_facility` | individual facility within a system |
| `patient_type` | inpatient / outpatient flag |
| `dept_code` | department code |
| `dept_description` | department description |
| `charge_code` | chargemaster line code |
| `charge_code_description` | chargemaster line description |
| `cpt_code` | CPT or HCPCS code |
| `revenue_code` | UB revenue code |
| `post_month` | month of post date |
| `charge_quantity` | number of times the code was charged |
| `charge_amount` | dollar amount charged |

## `candidates.csv` (REQUIRED)
The ~20 curated candidate codes (real code, relevant Addendum B SI, charged
materially in ≥1 system, outside current scope). Minimum: a `cpt_code` column.
Include any pre-built features (per-system volume %, charge %, etc.) — the engine
uses and extends them.
