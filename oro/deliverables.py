"""
deliverables.py — the `build` command: QA audit + the three capstone artifacts.

  1. output/opportunity_pipeline.xlsx   — ranked Data-Analysis Workpaper
  2. output/research_<ServiceLine>.md   — per-line research workpapers (×4)
  3. output/DECK_OUTLINE.md             — slide-by-slide portfolio outline

Built from output/analysis_records.json. Every dollar figure is a labeled band.
"""
from __future__ import annotations
import json

from . import config
from .store import Store
from .schema import validate_record, GROUNDED_FACT_FIELDS
from .util import log, green, yellow, bold, dim

SERVICE_LINE_FILE = {
    "ED": "research_ED.md", "Observation": "research_Observation.md",
    "Womens_Health": "research_WomensHealth.md", "Oncology": "research_Oncology.md",
}


def _load_records(store: Store) -> list[dict]:
    if not config.ANALYSIS_RECORDS_JSON.exists():
        from .analyze import cmd_analyze
        cmd_analyze(store)
    if config.ANALYSIS_RECORDS_JSON.exists():
        return json.loads(config.ANALYSIS_RECORDS_JSON.read_text())
    return []


def _port_int(s) -> int:
    try:
        return int(str(s).split("/")[0])
    except (ValueError, IndexError):
        return 0


def _rank_score(r: dict) -> float:
    ev = r["evidence"]
    mat = r["indicative_sizing"].get("expected") or 0
    return (ev["signal_strength"] / 100) * (ev["evidence_sufficiency"] / 100) * (1 + mat / 1e6)


# ── QA provenance audit ───────────────────────────────────────────────────────
def qa_audit(records: list[dict]) -> dict:
    schema_problems, missing_facts, needs_verify, conditional = [], [], [], []
    for r in records:
        code = r.get("code", "?")
        for p in validate_record(r):
            schema_problems.append(f"{code}: {p}")
        for f in GROUNDED_FACT_FIELDS:
            if r.get(f, {}).get("source") == "MISSING":
                missing_facts.append(f"{code} → {f}")
        if r.get("needs_verification"):
            needs_verify.append((code, r["needs_verification"]))
        if r.get("separately_payable", {}).get("verdict") == "conditional":
            conditional.append(f"{code}: {r['separately_payable'].get('condition','')}")
    lines = ["# QA Report — provenance & guardrails\n",
             f"Records audited: **{len(records)}**\n",
             f"\n## ⛔ Schema problems (must be zero): {len(schema_problems)}",
             *(schema_problems or ["_all records valid_"]),
             f"\n## ⚠ MISSING grounded facts (transcribe via add-ref): {len(missing_facts)}",
             *(missing_facts or ["_all reimbursement facts grounded_"]),
             f"\n## 📦 Conditionally-packaged (Q1/Q2/Q3 — verify condition): {len(conditional)}",
             *(conditional or ["_none_"]),
             f"\n## 🔎 needs_verification by code: {len(needs_verify)}",
             *[f"- `{c}`: {', '.join(v)}" for c, v in needs_verify]]
    (config.OUTPUT / "qa_report.md").write_text("\n".join(lines))
    return {"schema_problems": len(schema_problems), "missing_facts": len(missing_facts),
            "conditional": len(conditional)}


# ── xlsx workpaper ────────────────────────────────────────────────────────────
def _build_xlsx(store: Store, records: list[dict]) -> None:
    import xlsxwriter
    path = config.OUTPUT / "opportunity_pipeline.xlsx"
    wb = xlsxwriter.Workbook(str(path))
    hdr = wb.add_format({"bold": True, "bg_color": "#1F3864", "font_color": "white", "border": 1})
    money = wb.add_format({"num_format": "$#,##0"})
    wrap = wb.add_format({"text_wrap": True, "valign": "top"})
    strong = wb.add_format({"bg_color": "#C6EFCE"})
    mid = wb.add_format({"bg_color": "#FFEB9C"})

    ranked = sorted(records, key=_rank_score, reverse=True)

    # Pipeline (ranked)
    ws = wb.add_worksheet("Pipeline (ranked)")
    cols = ["code", "type", "service_line", "descriptor", "SI", "SI source",
            "separately_payable", "OPPS rate", "opportunity", "signal_strength",
            "evidence_suff", "portability", "CV", "sizing_low", "sizing_expected",
            "sizing_high", "data_pattern", "payability", "external", "confidence",
            "needs_verification"]
    for c, name in enumerate(cols):
        ws.write(0, c, name, hdr)
    for row, r in enumerate(ranked, 1):
        ev, tl, sz = r["evidence"], r["three_lights"], r["indicative_sizing"]
        vals = [
            r["code"], r["code_type"], r["service_line"],
            r["official_descriptor"]["value"] or "(MISSING)",
            r["status_indicator"]["value"], r["status_indicator"]["source"],
            r["separately_payable"]["verdict"], r["opps_rate"]["value"],
            r["opportunity_type"], ev["signal_strength"], ev["evidence_sufficiency"],
            ev["portability"], ev["coefficient_of_variation"],
            sz.get("low"), sz.get("expected"), sz.get("high"),
            "Y" if tl["data_pattern"] else "", "Y" if tl["payability"] else "",
            "Y" if tl["external_corroboration"] else "", r["confidence"],
            "; ".join(r["needs_verification"]),
        ]
        for c, v in enumerate(vals):
            fmt = money if cols[c].startswith("sizing") else (wrap if cols[c] == "needs_verification" else None)
            ws.write(row, c, v, fmt) if fmt else ws.write(row, c, v)
    ws.set_column(0, 0, 8); ws.set_column(3, 3, 32); ws.set_column(20, 20, 50)
    n = len(ranked)
    if n:
        sc = cols.index("signal_strength")
        ws.conditional_format(1, sc, n, sc, {"type": "cell", "criteria": ">=", "value": 60, "format": strong})
        ws.conditional_format(1, sc, n, sc, {"type": "cell", "criteria": "between",
                                             "minimum": 40, "maximum": 59.9, "format": mid})
    ws.freeze_panes(1, 1)

    # By Service Line
    ws2 = wb.add_worksheet("By Service Line")
    r0 = 0
    for sl in config.SERVICE_LINES:
        grp = [r for r in ranked if r["service_line"] == sl]
        ws2.write(r0, 0, sl, hdr); r0 += 1
        if not grp:
            ws2.write(r0, 0, "(no codes mapped yet)", dim if False else None); r0 += 2; continue
        for c, h in enumerate(["code", "opportunity", "strength", "evidence", "portability", "sizing_exp"]):
            ws2.write(r0, c, h, hdr)
        r0 += 1
        for r in grp:
            ws2.write(r0, 0, r["code"]); ws2.write(r0, 1, r["opportunity_type"])
            ws2.write(r0, 2, r["evidence"]["signal_strength"])
            ws2.write(r0, 3, r["evidence"]["evidence_sufficiency"])
            ws2.write(r0, 4, r["evidence"]["portability"])
            ws2.write(r0, 5, r["indicative_sizing"].get("expected"), money)
            r0 += 1
        r0 += 1
    ws2.set_column(0, 0, 10)

    # Assumptions
    wsa = wb.add_worksheet("Assumptions")
    for c, h in enumerate(["parameter", "value"]):
        wsa.write(0, c, h, hdr)
    for i, (k, v) in enumerate([
        ("PRESENCE_FLOOR", config.PRESENCE_FLOOR),
        ("BENCHMARK_PERCENTILE", config.BENCHMARK_PERCENTILE),
        ("MATERIALITY", config.MATERIALITY),
        ("INCOMPLETE_TRAILING_MONTHS", config.INCOMPLETE_TRAILING_MONTHS),
        ("data-pattern light min strength", config.DATA_PATTERN_LIGHT_MIN_STRENGTH),
        ("Womens_Health denominator", "WEAK basket (directional only)"),
        ("sizing", "indicative band, pending claim-level validation"),
    ], 1):
        wsa.write(i, 0, k); wsa.write(i, 1, str(v))
    wsa.set_column(0, 1, 34)

    # Data Entered (store audit)
    wsd = wb.add_worksheet("Data Entered")
    for c, h in enumerate(["code", "metric", "grain", "entity", "value", "observed", "blank"]):
        wsd.write(0, c, h, hdr)
    rr = 1
    for code in store.codes():
        for metric in store.metrics_for(code):
            grain = store.grain_for(code, metric)
            for ent, cell in store.cells(code, metric, grain).items():
                wsd.write(rr, 0, code); wsd.write(rr, 1, metric); wsd.write(rr, 2, grain)
                wsd.write(rr, 3, ent); wsd.write(rr, 4, cell.get("value"))
                wsd.write(rr, 5, "Y" if cell.get("observed") else "")
                wsd.write(rr, 6, "Y" if cell.get("blank") else "")
                rr += 1
    wsd.set_column(0, 3, 12)

    # Reference Provenance
    wsp = wb.add_worksheet("Reference Provenance")
    for c, h in enumerate(["code", "fact", "value", "source"]):
        wsp.write(0, c, h, hdr)
    rp = 1
    for r in ranked:
        for f in GROUNDED_FACT_FIELDS:
            o = r.get(f, {})
            wsp.write(rp, 0, r["code"]); wsp.write(rp, 1, f)
            wsp.write(rp, 2, str(o.get("value"))); wsp.write(rp, 3, o.get("source"))
            rp += 1
    wsp.set_column(0, 3, 22)

    # READ ME
    wsr = wb.add_worksheet("READ ME")
    for i, line in enumerate([
        "All dollar figures are INDICATIVE bands, pending claim-level validation.",
        "Reimbursement facts are source-tagged; MISSING = transcribe via add-ref.",
        "Signal strength 0-100; evidence sufficiency 0-100 (how much we know).",
        "Three lights = data-pattern / payability / external-corroboration.",
        "Six systems is a real cross-section but still six — read portability with evidence.",
    ]):
        wsr.write(i, 0, line)
    wsr.set_column(0, 0, 90)

    wb.close()
    log(f"wrote {path.relative_to(config.ROOT)}", "OK")


# ── research workpapers ───────────────────────────────────────────────────────
def _build_research(records: list[dict]) -> None:
    by_sl: dict[str, list[dict]] = {}
    for r in records:
        by_sl.setdefault(r["service_line"], []).append(r)
    for sl, fname in SERVICE_LINE_FILE.items():
        grp = sorted(by_sl.get(sl, []), key=_rank_score, reverse=True)
        lines = [f"# Research Workpaper — {sl.replace('_', ' ')}\n",
                 "_Every reimbursement fact is source-tagged or flagged. Dollar figures "
                 "are indicative bands, pending claim-level validation._\n"]
        if not grp:
            lines.append("\n_No codes mapped to this service line yet._\n")
        for r in grp:
            ev, sz = r["evidence"], r["indicative_sizing"]
            lines += [
                f"\n## {r['code']} — {r['official_descriptor']['value'] or '(descriptor: MISSING — transcribe)'}",
                f"- **Opportunity:** {r['opportunity_type']} | **Signal strength:** "
                f"{ev['signal_strength']}/100 | **Evidence sufficiency:** {ev['evidence_sufficiency']}/100 "
                f"| **Portability:** {ev['portability']} | **CV:** {ev['coefficient_of_variation']}",
                f"- **Status indicator:** {r['status_indicator']['value']} "
                f"(source: {r['status_indicator']['source']}) | **Separately payable:** "
                f"{r['separately_payable']['verdict']} | **OPPS rate:** {r['opps_rate']['value']} "
                f"(source: {r['opps_rate']['source']})",
                f"- **Plain-English meaning:** {r['mechanism'] if False else _judg(r,'mechanism')}",
                f"- **Mechanism (why revenue leaks):** {_judg(r,'mechanism')}",
                f"- **Gap vs service-mix:** {_judg(r,'why_present_some_systems_not_others')}",
                f"- **Documentation requirement:** {_judg(r,'documentation_requirement')}",
                f"- **CMS reimbursement note:** {r['cms_reimbursement_note']}",
                f"- **Recommendation:** {_judg(r,'recommendation')}",
                f"- **Indicative sizing band:** low ${_n(sz.get('low'))} / expected "
                f"${_n(sz.get('expected'))} / high ${_n(sz.get('high'))} "
                f"({sz['label']})" + (f" — blocked on: {', '.join(sz['blocked_on'])}" if sz.get('blocked_on') else ""),
                f"- **Three lights:** data-pattern {_lt(r,'data_pattern')} / payability "
                f"{_lt(r,'payability')} / external {_lt(r,'external_corroboration')}",
                f"- **Confidence:** {r['confidence']} | **Open verification items:** "
                f"{', '.join(r['needs_verification'])}",
            ]
        (config.OUTPUT / fname).write_text("\n".join(lines))
    log(f"wrote {len(SERVICE_LINE_FILE)} research_*.md workpapers", "OK")


def _judg(r, k):
    v = r.get(k, "")
    return v if "PENDING" not in str(v) else "_(judgment pending — run `reason` or fill manually)_"


def _lt(r, k):
    return "✓" if r["three_lights"][k] else "○"


def _n(v):
    return f"{v:,.0f}" if isinstance(v, (int, float)) else "—"


# ── deck outline ──────────────────────────────────────────────────────────────
def _build_deck(records: list[dict]) -> None:
    ranked = sorted(records, key=_rank_score, reverse=True)
    findings = [r for r in ranked if r["opportunity_type"] != "none"]
    safe = [r for r in findings if r["three_lights"]["external_corroboration"]
            and r["three_lights"]["payability"]]
    diff = [r for r in findings if r["three_lights"]["data_pattern"]
            and r["three_lights"]["payability"] and r not in safe]
    moon = [r for r in findings if r["opportunity_type"] in ("adoption_gap", "both")
            and r not in safe and r not in diff]

    def line(r):
        sz = r["indicative_sizing"]
        lights = f"{_lt(r,'data_pattern')}{_lt(r,'payability')}{_lt(r,'external_corroboration')}"
        return (f"- **{r['code']}** ({r['service_line']}, {r['opportunity_type']}, "
                f"strength {r['evidence']['signal_strength']}, {r['evidence']['portability']}): "
                f"{r['official_descriptor']['value'] or 'descriptor MISSING'} — indicative "
                f"${_n(sz.get('expected'))} [lights {lights}]")

    out = ["# Final Deck — Outline (portfolio framing)\n",
           "_Three-lights per item: data-pattern / payability / external-corroboration._\n",
           "\n## 1 — Title & mandate",
           "- ORO outpatient ARR opportunity identification — first-of-its-kind, repeatable method.",
           "\n## 2 — Method in one diagram",
           "- Paste data → grounded facts (CMS) → two signals (adoption gap, family imbalance) → "
           "quantified strength + portability + evidence sufficiency → indicative sizing band.",
           "\n## 3 — Why to trust it (guardrails)",
           "- Every fact source-tagged; service-mix gate; presence floor; units normalized; "
           "negatives netted; observed≠unobserved; sizing is a band, pending claim validation.",
           "\n## 4 — Safe bets (externally corroborated)",
           *( [line(r) for r in safe] or ["- _none yet — add OIG/CERT corroboration via add-ref_"]),
           "\n## 5 — Engine-surfaced differentiated finds",
           *( [line(r) for r in diff] or ["- _none yet — strongest data-pattern + payable finds land here_"]),
           "\n## 6 — Adoption-gap moonshot",
           *( [line(moon[0])] if moon else ["- _none yet_"]),
           "\n## 7 — By service line",
           ]
    for sl in config.SERVICE_LINES:
        grp = [r for r in findings if r["service_line"] == sl][:4]
        out.append(f"\n### {sl.replace('_',' ')}")
        out += ([line(r) for r in grp] or ["- _pending data_"])
    out += ["\n## 8 — Closing & next step",
            "- Portfolio view; next step = claim-level validation of the top bands."]
    (config.OUTPUT / "DECK_OUTLINE.md").write_text("\n".join(out))
    log("wrote output/DECK_OUTLINE.md", "OK")


def cmd_build(store: Store) -> None:
    if store.is_empty():
        log("store is empty — nothing to build. Paste data first (try 'next').", "WARN")
        return
    log("build — QA audit + deliverables")
    records = _load_records(store)
    qa = qa_audit(records)
    if qa["schema_problems"]:
        log(f"QA: {qa['schema_problems']} schema problems — see output/qa_report.md", "WARN")
    else:
        log(f"QA: all {len(records)} records valid; {qa['missing_facts']} MISSING facts, "
            f"{qa['conditional']} conditional codes", "OK")
    _build_xlsx(store, records)
    _build_research(records)
    _build_deck(records)
    print()
    log(f"deliverables in {config.OUTPUT}/ : opportunity_pipeline.xlsx, "
        f"research_*.md ×4, DECK_OUTLINE.md, qa_report.md", "OK")
