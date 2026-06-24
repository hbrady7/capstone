"""
config.py — single source of truth for every threshold, path, and choice.

Every number here is documented in ASSUMPTIONS.md. Change a value here and re-run;
do not hard-code thresholds anywhere else.
"""
from __future__ import annotations
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REFERENCE = ROOT / "reference"
BUILD = ROOT / "build"
OUTPUT = ROOT / "output"

CHARGES_CSV = DATA / "charges.csv"
CANDIDATES_CSV = DATA / "candidates.csv"

BASE_PARQUET = BUILD / "base.parquet"
REFERENCE_PARQUET = ROOT / "reference_table.parquet"
DENOM_PARQUET = BUILD / "denominators.parquet"
SIGNALS_PARQUET = BUILD / "signals.parquet"
COLUMN_MAPPING_JSON = BUILD / "column_mapping.json"
ANALYSIS_RECORDS_JSON = OUTPUT / "analysis_records.json"
PACKETS_JSON = BUILD / "packets.json"

for _d in (BUILD, OUTPUT):
    _d.mkdir(parents=True, exist_ok=True)

# ── Reference file prefixes (matched by filename start, any extension) ────────
REFERENCE_PREFIXES = {
    "addendum_b": "addendum_b",
    "ncci_aoc": "ncci_aoc",
    "ncci_mue": "ncci_mue",
    "hcpcs_descriptors": "hcpcs_descriptors",
    "oig_workplan": "oig_workplan",      # optional, corroboration only
    "cert_report": "cert_report",        # optional, corroboration only
    "cpt_licensed": "cpt_long_licensed", # optional, AMA-licensed, never committed
}
REFERENCE_EXTS = (".csv", ".xlsx", ".xls", ".txt", ".tsv")

# ── Canonical charge schema + accepted column aliases (lowercased, stripped) ──
CANONICAL_COLUMNS = [
    "health_system", "source_facility", "patient_type", "dept_code",
    "dept_description", "charge_code", "charge_code_description", "cpt_code",
    "revenue_code", "post_month", "charge_quantity", "charge_amount",
]
COLUMN_ALIASES = {
    "health_system": ["health_system", "healthsystem", "system", "parent_system",
                      "client", "client_system", "idn", "health system"],
    "source_facility": ["source_facility", "facility", "facility_name", "site",
                        "location", "source facility", "hospital"],
    "patient_type": ["patient_type", "pat_type", "ip_op", "ipop", "bill_type",
                     "patient type", "encounter_type", "service_type"],
    "dept_code": ["dept_code", "department_code", "deptcode", "dept", "dept code",
                  "department", "rev_dept", "cost_center"],
    "dept_description": ["dept_description", "department_description", "dept_desc",
                         "department_desc", "dept description", "cost_center_desc"],
    "charge_code": ["charge_code", "chargecode", "cdm_code", "cdm", "item_code",
                    "charge code", "chargemaster_code"],
    "charge_code_description": ["charge_code_description", "charge_description",
                               "cdm_description", "item_description", "charge_desc",
                               "charge code description", "description"],
    "cpt_code": ["cpt_code", "cpt", "hcpcs", "hcpcs_code", "cpt_hcpcs",
                 "cpt/hcpcs", "cpt code", "procedure_code", "proc_code"],
    "revenue_code": ["revenue_code", "rev_code", "revcode", "ub_revenue_code",
                     "revenue code", "rev"],
    "post_month": ["post_month", "post_date", "postmonth", "month", "service_month",
                   "post month", "posting_month", "post_dt", "activity_month"],
    "charge_quantity": ["charge_quantity", "quantity", "qty", "units", "charge_qty",
                        "charge quantity", "service_units", "volume"],
    "charge_amount": ["charge_amount", "amount", "charges", "charge_amt", "dollars",
                      "charge amount", "gross_charges", "total_charges"],
}

# ── Service lines ─────────────────────────────────────────────────────────────
SERVICE_LINES = ["ED", "Observation", "Womens_Health", "Oncology"]

# Department-description keyword rules (primary mapping signal).
# Lowercased substring match against dept_description, then dept_code patterns.
SERVICE_LINE_DEPT_KEYWORDS = {
    "ED": ["emergency", "emerg", " ed ", "ed dept", "er ", "trauma"],
    "Observation": ["observation", "obs ", "obs unit", "clinical decision"],
    "Womens_Health": ["women", "obstetric", "ob/gyn", "obgyn", "gyn", "labor",
                      "delivery", "maternity", "perinatal", "birthing", "l&d"],
    "Oncology": ["oncology", "onc ", "infusion", "chemo", "cancer", "hematology",
                 "hem/onc", "radiation onc"],
}
# Revenue-code TIEBREAKER ONLY (never a primary opportunity signal).
SERVICE_LINE_REVCODE_TIEBREAK = {
    "450": "ED", "451": "ED", "452": "ED", "456": "ED", "459": "ED", "981": "ED",
    "760": "Observation", "762": "Observation",
    "510": "Womens_Health", "720": "Womens_Health", "721": "Womens_Health",
    "722": "Womens_Health", "724": "Womens_Health",
    "335": "Oncology", "331": "Oncology", "332": "Oncology", "333": "Oncology",
}

# ── Denominator anchors (ASSUMPTIONS §5) ─────────────────────────────────────
DENOMINATOR_ANCHORS = {
    "ED": ["99281", "99282", "99283", "99284", "99285"],
    "Observation": ["G0378"],
    "Oncology": ["96413", "96365", "96409", "96416"],
    # Women's Health: weaker basket — flagged in ASSUMPTIONS.
    "Womens_Health": ["76801", "76805", "76811", "76815", "59400", "59510",
                      "76817", "59025"],
}
WOMENS_HEALTH_DENOM_IS_WEAK = True

# ── Thresholds (ASSUMPTIONS §1–§10) ──────────────────────────────────────────
PRESENCE_FLOOR = 10            # §1  min net charges to count as "present"
BENCHMARK_PERCENTILE = 75      # §3  pooled add-on:primary benchmark
MATERIALITY = 0.25            # §3  fraction below benchmark required to flag
INCOMPLETE_TRAILING_MONTHS = 3 # §8  trailing months excluded from annualization
N_SYSTEMS_EXPECTED = 6         # §10 portability denominator
UTILIZATION_PER = 1000         # §5  utilization rate scaling

# ── Unit families (ASSUMPTIONS §4) ───────────────────────────────────────────
# J-codes / drug codes are flagged and excluded from time/occurrence ratios.
def is_drug_code(code: str) -> bool:
    c = str(code).strip().upper()
    return c.startswith("J") or c.startswith("Q") and c[1:].isdigit()

# ── Status-indicator semantics (the STRING→meaning map is itself a documented
#     interpretation of CMS Addendum B SI definitions; the SI VALUE for a code is
#     always read from the file, never inferred). ──────────────────────────────
CONDITIONAL_SI = {"Q1", "Q2", "Q3"}   # conditionally packaged
PACKAGED_SI = {"N", "Q4"}             # packaged / paid under another code
SEPARATELY_PAYABLE_SI = {"S", "T", "V", "J1", "J2", "P", "R", "U", "G"}
# Anything else → unknown meaning → flagged for verification.
