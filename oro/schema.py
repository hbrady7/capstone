"""
schema.py — the strict v2 output record (spec §10) and a validator.

The validator enforces the no-fabrication contract: every reimbursement fact is a
{value, source} object whose source names a real origin (a reference kind, with
optional "(manual, <date>)" provenance) or is "MISSING" / "UNKNOWN".
"""
from __future__ import annotations

REF_KINDS = ("addendum_b", "ncci_aoc", "ncci_mue", "hcpcs_descriptors",
             "cpt_licensed", "external", "oig_workplan", "cert_report")
NON_SOURCES = ("MISSING", "UNKNOWN", "MISSING_REFERENCE")

GROUNDED_FACT_FIELDS = [
    "official_descriptor", "status_indicator", "separately_payable",
    "opps_rate", "is_addon", "primary_codes",
]


def valid_source(src) -> bool:
    if not isinstance(src, str):
        return False
    if src in NON_SOURCES:
        return True
    return any(src.startswith(k) for k in REF_KINDS)


RECORD_TEMPLATE = {
    "code": "",
    "code_type": "",
    "service_line": "",
    "official_descriptor": {"value": None, "source": "MISSING"},
    "status_indicator": {"value": "UNKNOWN", "source": "MISSING"},
    "separately_payable": {"verdict": "UNKNOWN", "condition": "", "source": "MISSING"},
    "opps_rate": {"value": None, "source": "MISSING"},
    "is_addon": {"value": False, "source": "MISSING"},
    "primary_codes": {"value": [], "source": "MISSING"},
    "opportunity_type": "none",
    "evidence": {
        "per_system": [],
        "pooled_benchmark_ratio": None,
        "coefficient_of_variation": 0.0,
        "signal_strength": 0,
        "portability": "0/0",
        "evidence_sufficiency": 0,
    },
    "mechanism": "JUDGMENT",
    "why_present_some_systems_not_others": "JUDGMENT",
    "documentation_requirement": "JUDGMENT (needs_verification)",
    "cms_reimbursement_note": "",
    "recommendation": "JUDGMENT",
    "indicative_sizing": {"low": 0, "expected": 0, "high": 0,
                          "basis": "to median / p75 / max × rate",
                          "label": "indicative, pending claim-level validation"},
    "three_lights": {"data_pattern": False, "payability": False,
                     "external_corroboration": False},
    "confidence": "low",
    "needs_verification": [],
    "provenance": "",
}


def validate_record(rec: dict) -> list[str]:
    problems = []
    for key in RECORD_TEMPLATE:
        if key not in rec:
            problems.append(f"missing field: {key}")
    for f in GROUNDED_FACT_FIELDS:
        obj = rec.get(f)
        if not isinstance(obj, dict):
            problems.append(f"{f} must be a {{value, source}} object")
        elif not valid_source(obj.get("source")):
            problems.append(f"{f}.source '{obj.get('source')}' is not a recognized origin")
    if rec.get("opportunity_type") not in {"adoption_gap", "family_imbalance", "both", "none"}:
        problems.append("opportunity_type invalid")
    if rec.get("confidence") not in {"high", "medium", "low"}:
        problems.append("confidence invalid")
    sizing = rec.get("indicative_sizing", {})
    if "indicative" not in str(sizing.get("label", "")).lower():
        problems.append("indicative_sizing.label must mark the figure indicative")
    return problems
