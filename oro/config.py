"""
config.py — single source of truth for every threshold, path, and choice.

Every number here is documented in ASSUMPTIONS.md. Change a value here and re-run;
do not hard-code thresholds anywhere else.
"""
from __future__ import annotations
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
STORE_DIR = ROOT / "store"
REFERENCE = ROOT / "reference"          # optional loaded CMS files (gitignored)
BUILD = ROOT / "build"
OUTPUT = ROOT / "output"
ENV_FILE = ROOT / ".env"

STORE_JSON = STORE_DIR / "oro_store.json"
ANALYSIS_RECORDS_JSON = OUTPUT / "analysis_records.json"
PACKETS_JSON = BUILD / "packets.json"

for _d in (STORE_DIR, BUILD, OUTPUT):
    _d.mkdir(parents=True, exist_ok=True)

# ── Metrics & grains the store understands ───────────────────────────────────
METRICS = ["charge_quantity", "charge_amount", "pct_volume", "pct_amount"]
GRAINS = ["system", "facility"]
RATIO_SAFE_METRICS = {"charge_quantity"}   # only counts/units may form add-on:primary ratios

# ── Service lines ─────────────────────────────────────────────────────────────
SERVICE_LINES = ["ED", "Observation", "Womens_Health", "Oncology"]

# Soft code→service-line hints (explicit entry always wins; ambiguous codes omitted).
SERVICE_LINE_CODE_HINTS = {
    # ED E/M
    "99281": "ED", "99282": "ED", "99283": "ED", "99284": "ED", "99285": "ED",
    "99291": "ED",
    # Observation
    "G0378": "Observation", "G0379": "Observation",
    # Oncology administration family
    "96413": "Oncology", "96415": "Oncology", "96417": "Oncology",
    "96409": "Oncology", "96411": "Oncology", "96416": "Oncology",
    # Women's Health (OB ultrasound / delivery family)
    "76801": "Womens_Health", "76805": "Womens_Health", "76811": "Womens_Health",
    "76815": "Womens_Health", "76817": "Womens_Health", "59025": "Womens_Health",
    "59400": "Womens_Health", "59510": "Womens_Health", "59514": "Womens_Health",
    "76830": "Womens_Health", "58300": "Womens_Health",
}
# Keyword rules for explicit dept/service_line strings (labeled paste).
SERVICE_LINE_KEYWORDS = {
    "ED": ["emergency", "emerg", "ed", "er", "trauma"],
    "Observation": ["observation", "obs", "clinical decision"],
    "Womens_Health": ["women", "obstetric", "ob/gyn", "obgyn", "gyn", "labor",
                      "delivery", "maternity", "perinatal", "l&d"],
    "Oncology": ["oncology", "onc", "infusion", "chemo", "cancer", "hematology"],
}

# ── Denominator anchors (ASSUMPTIONS §5) ─────────────────────────────────────
DENOMINATOR_ANCHORS = {
    "ED": ["99281", "99282", "99283", "99284", "99285"],
    "Observation": ["G0378"],
    "Oncology": ["96413", "96365", "96409", "96416"],
    "Womens_Health": ["76801", "76805", "76811", "76815", "59400", "59510",
                      "76817", "59025"],   # weaker basket — flagged
}
WOMENS_HEALTH_DENOM_IS_WEAK = True

# ── Thresholds (ASSUMPTIONS) ─────────────────────────────────────────────────
PRESENCE_FLOOR = 10            # min charges to count a code as "present" in a system
BENCHMARK_PERCENTILE = 75      # pooled add-on:primary benchmark
MATERIALITY = 0.25            # fraction below benchmark required to flag (Signal B)
INCOMPLETE_TRAILING_MONTHS = 3 # months excluded from annualization if monthly data
DATA_PATTERN_LIGHT_MIN_STRENGTH = 40   # signal_strength to light the data-pattern lamp
DATA_PATTERN_LIGHT_MIN_PORTABILITY = 2 # systems showing pattern to light it

# ── Status-indicator semantics (the VALUE for a code is always read from a
#     source; this map only INTERPRETS a grounded value). ───────────────────────
CONDITIONAL_SI = {"Q1", "Q2", "Q3"}
PACKAGED_SI = {"N", "Q4"}
SEPARATELY_PAYABLE_SI = {"S", "T", "V", "J1", "J2", "P", "R", "U", "G"}


def is_drug_code(code: str) -> bool:
    """J-codes (and Q#### supply/drug codes) bill in mg/unit increments — never
    placed in a ratio against a time/occurrence code."""
    c = str(code).strip().upper()
    if c.startswith("J") and c[1:].isdigit():
        return True
    if c.startswith("Q") and c[1:].isdigit() and c not in CONDITIONAL_SI:
        return True
    return False


def interpret_si(si: str | None) -> tuple[str, str, str]:
    """Return (status_meaning, separately_payable_verdict, condition) for a SI VALUE."""
    if not si:
        return "unknown", "UNKNOWN", ""
    u = str(si).strip().upper()
    if u in CONDITIONAL_SI:
        return ("conditional", "conditional",
                "Conditionally packaged (Q1/Q2/Q3): pays separately only under stated "
                "conditions — verify the condition before sizing.")
    if u in PACKAGED_SI:
        return "packaged", "no", ""
    if u in SEPARATELY_PAYABLE_SI:
        return "separately_payable", "yes", ""
    return "unknown", "UNKNOWN", ""
