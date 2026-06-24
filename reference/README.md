# `reference/` — CMS ground-truth files (gitignored)

The payability spine. Every reimbursement **fact** the engine emits is read from a
file here and tagged with its source. **Nothing in this folder except this README
is committed** — CMS files are bulky and the CPT long-descriptor file is
AMA-licensed.

The loader accepts `.csv`, `.xlsx`, `.xls`, or `.txt` for each; it matches by
filename prefix (e.g. any file starting `addendum_b`).

| file (prefix) | what it provides | where to get it |
|---|---|---|
| `addendum_b.*` | per-code **status indicator (SI)**, **APC**, **payment rate**, short descriptor | CMS → "Addendum A and Addendum B Updates," **most recent quarter** |
| `ncci_aoc.*` | each **add-on code → allowed primary code(s)** + AOC type (Signal B partner map) | CMS → NCCI Add-On Code Edits |
| `ncci_mue.*` | **max units per code per day** (outpatient-hospital file) | CMS → NCCI MUE (Outpatient Hospital Services) |
| `hcpcs_descriptors.*` | **HCPCS Level II** long descriptors (free) | CMS → HCPCS Quarterly Update / Annual Alpha-Numeric file |
| `oig_workplan.*` *(optional)* | corroboration only — known audit targets | OIG Work Plan |
| `cert_report.*` *(optional)* | corroboration only — improper-payment targets | CMS CERT report |

## AMA / licensed CPT descriptors
For full **CPT Level I** long descriptors you must place an **AMA-licensed** file
here (e.g. `cpt_long_licensed.csv`). It is `.gitignore`d and **must never be
committed or reproduced**. Without it, the engine relies on the Addendum B short
descriptor and notes the limitation.

## If a file is missing
The engine still runs. Facts that needed the missing file are emitted with
`source: "MISSING_REFERENCE"` and `needs_verification: true`, and the QA report
lists exactly what was unavailable.
