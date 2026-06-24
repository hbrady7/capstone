"""
70_qa.py — Phase 6 (QA): provenance + guardrail audit of analysis records.

Verifies the no-fabrication contract: every reimbursement fact carries a source;
lists MISSING_REFERENCE / needs_verification items; checks unit-family and
conditional-packaging guardrails. Writes output/qa_report.md.
"""
from __future__ import annotations
import json

import config
from schema import validate_record, GROUNDED_FACT_FIELDS
from utils import log


def main() -> None:
    log("Phase 6 (QA) — provenance & guardrail audit")
    if not config.ANALYSIS_RECORDS_JSON.exists():
        log("analysis_records.json missing — run Phase 5 first. Skipping.", "WARN")
        return
    records = json.loads(config.ANALYSIS_RECORDS_JSON.read_text())

    lines = ["# QA Report — provenance & guardrails\n",
             f"Records audited: **{len(records)}**\n"]
    schema_problems, missing_ref, needs_verify, conditional = [], [], [], []

    for rec in records:
        code = rec.get("cpt_code", "?")
        probs = validate_record(rec)
        if probs:
            schema_problems.append(f"- `{code}`: {probs}")
        for f in GROUNDED_FACT_FIELDS:
            obj = rec.get(f, {})
            if isinstance(obj, dict) and obj.get("source") == "MISSING_REFERENCE":
                missing_ref.append(f"- `{code}` → {f}")
        if rec.get("needs_verification"):
            needs_verify.append(f"- `{code}`: {', '.join(rec['needs_verification'])}")
        if rec.get("status_meaning") == "conditional":
            conditional.append(f"- `{code}`: {rec.get('separately_payable', {}).get('condition', '')}")

    def section(title, items, empty="none"):
        lines.append(f"\n## {title} ({len(items)})")
        lines.extend(items or [f"_{empty}_"])

    section("⛔ Schema problems (must be zero)", schema_problems, "all records valid")
    section("⚠ MISSING_REFERENCE facts (need a reference file)", missing_ref, "all facts grounded")
    section("🔎 needs_verification (reviewer spot-checks)", needs_verify, "none flagged")
    section("📦 Conditionally-packaged codes (Q1/Q2/Q3 — verify the condition)", conditional, "none")

    (config.OUTPUT / "qa_report.md").write_text("\n".join(lines))
    log(f"wrote output/qa_report.md — schema problems: {len(schema_problems)}, "
        f"missing-ref facts: {len(missing_ref)}, conditional codes: {len(conditional)}")


if __name__ == "__main__":
    main()
