"""
schema.py — the strict output-record schema (spec §7) and a validator.

The reasoning layer emits one of these JSON objects per code. The validator
enforces the no-fabrication contract: every reimbursement fact must be a
{"value":..., "source":...} object, and source must be a known file or
"MISSING_REFERENCE".
"""
from __future__ import annotations

VALID_SOURCES = {
    "addendum_b", "ncci_aoc", "ncci_mue", "hcpcs_descriptors",
    "cpt_licensed", "oig_workplan", "cert_report", "MISSING_REFERENCE",
}

# fields that MUST be a {value, source} grounded-fact object
GROUNDED_FACT_FIELDS = [
    "official_descriptor", "status_indicator", "separately_payable",
    "opps_payment_rate", "is_addon", "primary_codes", "mue_max_units",
]

RECORD_TEMPLATE = {
    "cpt_code": "",
    "code_type": "",                       # CPT | HCPCS
    "service_line": "",
    "official_descriptor": {"value": None, "source": "MISSING_REFERENCE"},
    "layman_explanation": "",              # judgment
    "status_indicator": {"value": None, "source": "MISSING_REFERENCE"},
    "status_meaning": "",                   # separately_payable | packaged | conditional
    "separately_payable": {"verdict": None, "condition": "", "source": "MISSING_REFERENCE"},
    "opps_payment_rate": {"value": None, "source": "MISSING_REFERENCE"},
    "is_addon": {"value": None, "source": "MISSING_REFERENCE"},
    "primary_codes": {"value": [], "source": "MISSING_REFERENCE"},
    "mue_max_units": {"value": None, "source": "MISSING_REFERENCE"},
    "opportunity_type": "none",             # adoption_gap | family_imbalance | both | none
    "evidence": {
        "per_system": [],
        "pooled_benchmark_ratio": None,
        "portability_score": "0/6",
    },
    "mechanism": "",
    "why_present_some_systems_not_others": "",
    "documentation_requirement": "",
    "cms_reimbursement_note": "",
    "recommendation": "",
    "indicative_sizing": {"value": 0, "basis": "gap × denominator × rate",
                          "label": "indicative, pending claim-level validation"},
    "confidence": "low",                    # high | medium | low
    "needs_verification": [],
    "provenance": "",
}


def validate_record(rec: dict) -> list[str]:
    """Return a list of problems; empty list == valid."""
    problems = []
    for key in RECORD_TEMPLATE:
        if key not in rec:
            problems.append(f"missing field: {key}")
    for f in GROUNDED_FACT_FIELDS:
        obj = rec.get(f)
        if not isinstance(obj, dict):
            problems.append(f"{f} must be a grounded-fact object {{value, source}}")
            continue
        src = obj.get("source")
        if src not in VALID_SOURCES:
            problems.append(f"{f}.source '{src}' is not a recognized source")
    if rec.get("opportunity_type") not in {"adoption_gap", "family_imbalance", "both", "none"}:
        problems.append("opportunity_type invalid")
    if rec.get("confidence") not in {"high", "medium", "low"}:
        problems.append("confidence invalid")
    sizing = rec.get("indicative_sizing", {})
    if "indicative" not in str(sizing.get("label", "")).lower():
        problems.append("indicative_sizing.label must mark the figure indicative")
    return problems
