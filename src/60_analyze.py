"""
60_analyze.py — Phase 5: the reasoning layer (batched).

For each candidate code it assembles:
  • a GROUNDED-FACTS packet — every reimbursement fact from the reference files,
    each tagged with its source (or MISSING_REFERENCE);
  • an EVIDENCE packet — the computed signals, per-system pattern, ratios,
    portability, indicative sizing.

These packets are the ONLY thing the reasoning step sees — code-level aggregates
only, never raw client lines, never leaving this environment.

How the reasoning is produced:
  • If ANTHROPIC_API_KEY is set AND the `anthropic` package is installed, codes are
    sent in batches of 5–10 and the model returns strict-JSON records. The system
    prompt forbids asserting any fact not in the grounded-facts packet.
  • Otherwise the engine writes the packets to build/packets.json and emits a
    GROUNDED SKELETON record per code: all file-grounded facts filled in and
    sourced, every judgment field left explicit with needs_verification set, so a
    human (or a later LLM pass) completes the reasoning. Nothing is fabricated.

Records are written incrementally to output/analysis_records.json.
"""
from __future__ import annotations
import json
import os
import math

try:  # optional: load ANTHROPIC_API_KEY from a gitignored .env at repo root
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import config
from schema import RECORD_TEMPLATE, validate_record
from utils import log, read_parquet_if_exists

BATCH_SIZE = 8


def _grounded_facts(row) -> dict:
    """Build the {value, source} facts dict for one code (file-grounded only)."""
    def fact(value, source_if_present):
        # coerce array-likes (numpy arrays from parquet) to plain lists first
        if value is not None and not isinstance(value, (str, bytes, list, tuple, dict)) \
                and hasattr(value, "__len__") and not isinstance(value, float):
            value = list(value)
        present = value is not None and not (isinstance(value, float) and math.isnan(value)) \
            and not (isinstance(value, (list, tuple)) and len(value) == 0)
        return {"value": (list(value) if isinstance(value, (list, tuple)) else value) if present else None,
                "source": source_if_present if present else "MISSING_REFERENCE"}

    si = row.get("status_indicator")
    si = None if (isinstance(si, float) and math.isnan(si)) else si
    status_meaning = "unknown"
    sep_verdict, sep_cond = None, ""
    if si:
        si_u = str(si).strip().upper()
        if si_u in config.CONDITIONAL_SI:
            status_meaning, sep_verdict = "conditional", "conditional"
            sep_cond = "Conditionally packaged (Q1/Q2/Q3): pays separately only under stated conditions — verify the condition."
        elif si_u in config.PACKAGED_SI:
            status_meaning, sep_verdict = "packaged", "no"
        elif si_u in config.SEPARATELY_PAYABLE_SI:
            status_meaning, sep_verdict = "separately_payable", "yes"
        else:
            status_meaning, sep_verdict = "unknown", None
    return {
        "official_descriptor": fact(row.get("descriptor"), "addendum_b"),
        "status_indicator": fact(si, "addendum_b"),
        "status_meaning": status_meaning,
        "separately_payable": {"verdict": sep_verdict, "condition": sep_cond,
                               "source": "addendum_b" if si else "MISSING_REFERENCE"},
        "opps_payment_rate": fact(row.get("payment_rate"), "addendum_b"),
        "is_addon": {"value": bool(row.get("is_addon")), "source": "ncci_aoc" if row.get("is_addon") else "MISSING_REFERENCE"},
        "primary_codes": fact(row.get("primary_codes"), "ncci_aoc"),
        "mue_max_units": fact(row.get("mue_max_units"), "ncci_mue"),
    }


def _as_list(v) -> list:
    """Coerce None / numpy array / tuple / list to a plain list (avoids the
    ambiguous-truth-value error when parquet returns numpy arrays)."""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    try:
        return list(v)  # numpy array, pandas array, etc.
    except TypeError:
        return [v]


def _evidence(row) -> dict:
    return {
        "per_system": _as_list(row.get("per_system")),
        "pooled_benchmark_ratio": row.get("pooled_benchmark_ratio"),
        "portability_score": row.get("portability_score", "0/6"),
        "opportunity_type": row.get("opportunity_type", "none"),
        "adoption_gap_systems": _as_list(row.get("adoption_gap_systems")),
        "imbalance_systems": _as_list(row.get("imbalance_systems")),
        "is_drug_code": bool(row.get("is_drug_code")),
        "indicative_sizing_value": row.get("indicative_sizing", 0.0),
    }


def _skeleton_record(code, sl, facts, ev) -> dict:
    rec = json.loads(json.dumps(RECORD_TEMPLATE))
    rec["cpt_code"] = code
    rec["code_type"] = "HCPCS" if (code[:1].isalpha()) else "CPT"
    rec["service_line"] = sl
    for k in ("official_descriptor", "status_indicator", "status_meaning",
              "separately_payable", "opps_payment_rate", "is_addon",
              "primary_codes", "mue_max_units"):
        rec[k] = facts[k]
    rec["opportunity_type"] = ev["opportunity_type"]
    rec["evidence"] = {
        "per_system": ev["per_system"],
        "pooled_benchmark_ratio": ev["pooled_benchmark_ratio"],
        "portability_score": ev["portability_score"],
    }
    rec["indicative_sizing"] = {
        "value": ev["indicative_sizing_value"],
        "basis": "gap × denominator × rate",
        "label": "indicative, pending claim-level validation",
    }
    # judgment fields left for human/LLM completion — explicitly flagged
    judgment_note = "JUDGMENT PENDING — complete via reviewer or LLM pass"
    rec["layman_explanation"] = judgment_note
    rec["mechanism"] = judgment_note
    rec["why_present_some_systems_not_others"] = judgment_note
    rec["documentation_requirement"] = judgment_note
    rec["cms_reimbursement_note"] = (
        f"SI={facts['status_indicator']['value']} ({rec['status_meaning']}); "
        f"rate={facts['opps_payment_rate']['value']} [{facts['opps_payment_rate']['source']}]. "
        + (facts['separately_payable']['condition'] or "")
    )
    rec["recommendation"] = judgment_note
    rec["confidence"] = "low"
    nv = ["layman_explanation", "mechanism", "documentation_requirement", "recommendation"]
    for f in ("official_descriptor", "status_indicator", "opps_payment_rate",
              "primary_codes", "mue_max_units"):
        if rec[f]["source"] == "MISSING_REFERENCE":
            nv.append(f"{f} (no reference file)")
    rec["needs_verification"] = nv
    grounded = [k for k in ("official_descriptor", "status_indicator", "opps_payment_rate",
                            "is_addon", "primary_codes", "mue_max_units")
                if rec[k]["source"] != "MISSING_REFERENCE"]
    rec["provenance"] = ("grounded from: " + ", ".join(grounded)) if grounded else "no reference facts available"
    return rec


def _llm_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
        return True
    except ImportError:
        return False


def _analyze_batch_llm(packets: list[dict]) -> list[dict]:
    import anthropic
    client = anthropic.Anthropic()
    system = (
        "You are an RCM reimbursement analyst. You are given grounded-facts packets "
        "(facts read from CMS files, each tagged with a source) and evidence packets "
        "(computed signals). Return a JSON array of records, one per code, matching the "
        "provided schema exactly. HARD RULE: never assert a status indicator, payment "
        "rate, descriptor, or add-on relationship that is not present in the grounded-"
        "facts packet; if it is MISSING_REFERENCE, say so and set needs_verification. "
        "Operate only on the aggregates provided. Output strict JSON, no prose, no fences."
    )
    user = json.dumps({"schema": RECORD_TEMPLATE, "packets": packets})
    msg = client.messages.create(
        model="claude-opus-4-8", max_tokens=8000,
        system=system, messages=[{"role": "user", "content": user}],
    )
    text = msg.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1].lstrip("json").strip()
    return json.loads(text)


def main() -> None:
    log("Phase 5 — reasoning layer (batched)")
    sig = read_parquet_if_exists(config.SIGNALS_PARQUET)
    if sig is None or sig.empty:
        log("signals.parquet missing/empty — run Phase 4 first. Skipping.", "WARN")
        config.ANALYSIS_RECORDS_JSON.write_text("[]")
        config.PACKETS_JSON.write_text("[]")
        return

    packets = []
    for _, row in sig.iterrows():
        d = row.to_dict()
        packets.append({
            "cpt_code": d["cpt_code"],
            "service_line": d.get("service_line", "UNMAPPED"),
            "grounded_facts": _grounded_facts(d),
            "evidence": _evidence(d),
        })
    config.PACKETS_JSON.write_text(json.dumps(packets, indent=2, default=str))
    log(f"wrote {len(packets)} packets → {config.PACKETS_JSON.relative_to(config.ROOT)}")

    use_llm = _llm_available()
    log(f"reasoning provider: {'Anthropic LLM' if use_llm else 'grounded skeleton (no API key)'}")

    records = []
    for i in range(0, len(packets), BATCH_SIZE):
        batch = packets[i:i + BATCH_SIZE]
        if use_llm:
            try:
                batch_records = _analyze_batch_llm(batch)
            except Exception as e:  # noqa: BLE001
                log(f"LLM batch failed ({e}); falling back to skeletons for this batch", "WARN")
                batch_records = [_skeleton_record(p["cpt_code"], p["service_line"],
                                                  p["grounded_facts"], p["evidence"]) for p in batch]
        else:
            batch_records = [_skeleton_record(p["cpt_code"], p["service_line"],
                                              p["grounded_facts"], p["evidence"]) for p in batch]
        for rec in batch_records:
            problems = validate_record(rec)
            if problems:
                log(f"  record {rec.get('cpt_code')} schema issues: {problems}", "WARN")
        records.extend(batch_records)
        # incremental write after each batch (resumability)
        config.ANALYSIS_RECORDS_JSON.write_text(json.dumps(records, indent=2, default=str))
        log(f"  batch {i // BATCH_SIZE + 1}: {len(batch)} codes → analysis_records.json ({len(records)} total)")

    log(f"Phase 5 complete — {len(records)} records.")


if __name__ == "__main__":
    main()
