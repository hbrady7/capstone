"""
analyze.py — the `analyze` and `reason` commands.

`analyze` grounds facts (from the store's reference entries, with provenance) +
attaches computed signals → one strict-JSON v2 record per code, written
incrementally to output/analysis_records.json. Judgment fields stay
"JUDGMENT PENDING" unless `reason` (LLM) fills them. The reasoning step never
supplies a reimbursement fact — only interprets grounded ones.
"""
from __future__ import annotations
import json
import os

from . import config
from .store import Store
from .signals import analyze_all
from .schema import RECORD_TEMPLATE, validate_record
from .util import (log, code_type, bold, dim, green, yellow, cyan)

BATCH_SIZE = 8


# ── grounded facts (from the store only) ──────────────────────────────────────
def _grounded(store: Store, code: str, a: dict) -> dict:
    refs = store.reference_for(code)
    ab = refs.get("addendum_b", {})
    aoc = refs.get("ncci_aoc", {})
    ab_src = ab.get("source", "MISSING")
    aoc_src = aoc.get("source", "MISSING")

    si = ab.get("status_indicator")
    meaning, verdict, condition = config.interpret_si(si)

    descr = {"value": ab.get("descriptor"),
             "source": ab_src if ab.get("descriptor") else "MISSING"}
    status_indicator = {"value": si or "UNKNOWN", "source": ab_src if si else "MISSING"}
    separately_payable = {"verdict": verdict, "condition": condition,
                          "source": ab_src if si else "MISSING"}
    opps_rate = {"value": ab.get("rate"),
                 "source": ab_src if ab.get("rate") is not None else "MISSING"}
    is_addon = {"value": bool(aoc.get("is_addon")),
                "source": aoc_src if aoc.get("is_addon") else "MISSING"}
    primary_codes = {"value": aoc.get("primary_codes", []) or [],
                     "source": aoc_src if aoc.get("primary_codes") else "MISSING"}
    return {
        "official_descriptor": descr, "status_indicator": status_indicator,
        "separately_payable": separately_payable, "opps_rate": opps_rate,
        "is_addon": is_addon, "primary_codes": primary_codes,
        "status_meaning": meaning,
    }


def _confidence(a: dict) -> str:
    es, ss = a["evidence_sufficiency"], a["signal_strength"]
    if es >= 75 and ss >= 60:
        return "high"
    if es >= 50 and ss >= 40:
        return "medium"
    return "low"


def _record(store: Store, code: str, a: dict) -> dict:
    g = _grounded(store, code, a)
    rec = json.loads(json.dumps(RECORD_TEMPLATE))
    rec.update({
        "code": code, "code_type": code_type(code), "service_line": a["service_line"],
        "official_descriptor": g["official_descriptor"],
        "status_indicator": g["status_indicator"],
        "separately_payable": g["separately_payable"],
        "opps_rate": g["opps_rate"], "is_addon": g["is_addon"],
        "primary_codes": g["primary_codes"],
        "opportunity_type": a["opportunity_type"],
        "evidence": {
            "per_system": a["per_system"],
            "pooled_benchmark_ratio": a["pooled_benchmark_ratio"],
            "coefficient_of_variation": a["coefficient_of_variation"],
            "signal_strength": a["signal_strength"],
            "portability": a["portability"],
            "evidence_sufficiency": a["evidence_sufficiency"],
        },
        "indicative_sizing": a["indicative_sizing"],
        "three_lights": a["three_lights"],
        "confidence": _confidence(a),
    })

    # CMS reimbursement note (grounded SI/rate + conditional flag)
    si = g["status_indicator"]["value"]
    note = (f"SI={si} ({g['status_meaning']}); rate={g['opps_rate']['value']} "
            f"[{g['opps_rate']['source']}].")
    if g["separately_payable"]["condition"]:
        note += " " + g["separately_payable"]["condition"]
    rec["cms_reimbursement_note"] = note

    # judgment fields — left explicit for `reason`/human
    pend = "JUDGMENT PENDING — fill via `reason` (LLM) or human review"
    rec["mechanism"] = pend
    rec["why_present_some_systems_not_others"] = pend
    rec["documentation_requirement"] = pend
    rec["recommendation"] = pend

    # needs_verification
    nv = ["mechanism", "documentation_requirement", "recommendation"]
    for f in ("official_descriptor", "status_indicator", "opps_rate", "primary_codes"):
        if rec[f]["source"] == "MISSING":
            nv.append(f"{f} — transcribe from source via add-ref")
    if g["status_meaning"] == "conditional":
        nv.append("conditional packaging (Q1/Q2/Q3) — confirm the separate-payment condition")
    if a["denominator_is_weak"]:
        nv.append("Women's Health denominator is a weak basket — treat sizing as directional")
    rec["needs_verification"] = nv

    grounded_fields = [f for f in ("official_descriptor", "status_indicator", "opps_rate",
                                   "is_addon", "primary_codes")
                       if rec[f]["source"] != "MISSING"]
    rec["provenance"] = ("grounded from " + "; ".join(
        f"{f}:{rec[f]['source']}" for f in grounded_fields)) if grounded_fields \
        else "no grounded reference facts yet — all reimbursement facts UNKNOWN"
    return rec


def cmd_analyze(store: Store) -> None:
    if store.is_empty():
        log("store is empty — paste data first (try 'next').", "WARN")
        config.ANALYSIS_RECORDS_JSON.write_text("[]")
        return
    log("analyze — grounding facts + computing signals")
    analysis = analyze_all(store)
    records, packets = [], []
    for code, a in analysis.items():
        rec = _record(store, code, a)
        problems = validate_record(rec)
        if problems:
            log(f"  {code} schema issues: {problems}", "WARN")
        records.append(rec)
        packets.append({"code": code, "service_line": a["service_line"],
                        "grounded_facts": _grounded(store, code, a),
                        "evidence": rec["evidence"],
                        "opportunity_type": a["opportunity_type"],
                        "indicative_sizing": a["indicative_sizing"]})
    config.PACKETS_JSON.write_text(json.dumps(packets, indent=2, default=str))
    config.ANALYSIS_RECORDS_JSON.write_text(json.dumps(records, indent=2, default=str))
    _print_ranked(records)


def _rank_score(rec: dict) -> float:
    ev = rec["evidence"]
    materiality = rec["indicative_sizing"].get("expected") or 0
    return (ev["signal_strength"] / 100) * (ev["evidence_sufficiency"] / 100) \
        * (1 + (materiality or 0) / 1e6)


def _print_ranked(records: list[dict]) -> None:
    ranked = sorted(records, key=_rank_score, reverse=True)
    print()
    print(bold("══ analysis — ranked by signal × evidence × materiality ════════"))
    print(bold(f"  {'code':<8}{'opp':<16}{'str':>5}{'ev':>5}{'port':>7}  "
               f"{'sizing(exp)':>13}  lights  pay"))
    print(dim("  " + "─" * 72))
    for r in ranked:
        ev = r["evidence"]
        exp = r["indicative_sizing"].get("expected")
        exp_s = f"${exp:,.0f}" if isinstance(exp, (int, float)) else dim("—")
        lights = "".join("●" if r["three_lights"][k] else "○"
                         for k in ("data_pattern", "payability", "external_corroboration"))
        pay = r["separately_payable"]["verdict"]
        opp = r["opportunity_type"]
        opp_c = green(opp) if opp != "none" else dim(opp)
        print(f"  {cyan(r['code']):<17}{opp_c:<25}{ev['signal_strength']:>5}"
              f"{ev['evidence_sufficiency']:>5}{ev['portability']:>7}  {exp_s:>13}  "
              f"  {lights}   {pay}")
    print(dim("\n  lights = data-pattern / payability / external-corroboration"))
    print(dim(f"  {len(records)} records → {config.ANALYSIS_RECORDS_JSON}"))
    print(dim("  judgment prose is pending — run 'reason' (needs ANTHROPIC_API_KEY) or 'build'."))
    print(bold("═════════════════════════════════════════════════════════════════"))
    print()


# ── reason: optional LLM judgment layer ───────────────────────────────────────
def _llm_ready() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
        return True
    except ImportError:
        return False


def cmd_reason(store: Store) -> None:
    if not config.ANALYSIS_RECORDS_JSON.exists():
        log("no records yet — run 'analyze' first.", "WARN")
        return
    records = json.loads(config.ANALYSIS_RECORDS_JSON.read_text())
    if not _llm_ready():
        log("reason needs ANTHROPIC_API_KEY in .env and the anthropic package.", "WARN")
        log("judgment fields remain 'JUDGMENT PENDING'. Run 'build' to ship grounded findings.", "WARN")
        return
    import anthropic
    client = anthropic.Anthropic()
    system = (
        "You are an RCM reimbursement analyst. You are given records that already "
        "contain grounded facts (each tagged with a source) and computed signals. "
        "Fill ONLY these judgment fields for each record: mechanism, "
        "why_present_some_systems_not_others, documentation_requirement, "
        "recommendation, and (optionally) tighten confidence. HARD RULE: never assert "
        "a status indicator, rate, descriptor, or add-on relationship not already in "
        "the record; if a fact's source is MISSING, treat it as unknown. Operate only "
        "on the aggregates provided. Return a JSON array of {code, mechanism, "
        "why_present_some_systems_not_others, documentation_requirement, recommendation, "
        "confidence}. Strict JSON, no prose, no fences."
    )
    out = []
    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i:i + BATCH_SIZE]
        try:
            msg = client.messages.create(
                model="claude-opus-4-8", max_tokens=4000, system=system,
                messages=[{"role": "user", "content": json.dumps(batch, default=str)}])
            text = msg.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```", 2)[1].lstrip("json").strip()
            fills = {f["code"]: f for f in json.loads(text)}
        except Exception as e:  # noqa: BLE001
            log(f"  batch {i//BATCH_SIZE+1} LLM failed ({e}); leaving pending", "WARN")
            fills = {}
        for rec in batch:
            f = fills.get(rec["code"])
            if f:
                for k in ("mechanism", "why_present_some_systems_not_others",
                          "documentation_requirement", "recommendation"):
                    if f.get(k):
                        rec[k] = f[k]
                if f.get("confidence") in ("high", "medium", "low"):
                    rec["confidence"] = f["confidence"]
            out.append(rec)
        config.ANALYSIS_RECORDS_JSON.write_text(json.dumps(out, indent=2, default=str))
        log(f"  reasoned batch {i//BATCH_SIZE+1} ({len(batch)} codes)", "OK")
    log(f"reason complete — {len(out)} records updated.", "OK")
