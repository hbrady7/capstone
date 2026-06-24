"""
80_deliverables.py — Phase 6 (deliverables): the three capstone artifacts.

  1. output/opportunity_pipeline.xlsx  — ranked Data-Analysis Workpaper
  2. output/research_<ServiceLine>.md  — per-line research workpapers (×4)
  3. output/DECK_OUTLINE.md            — slide-by-slide final-deck outline

Built entirely from output/analysis_records.json. Every dollar figure is labeled
indicative. If there are no records yet (no data), templated artifacts are written
so the structure is reviewable before data arrives.
"""
from __future__ import annotations
import json

import pandas as pd

import config
from utils import log

SERVICE_LINE_FILE = {
    "ED": "research_ED.md",
    "Observation": "research_Observation.md",
    "Womens_Health": "research_WomensHealth.md",
    "Oncology": "research_Oncology.md",
}


def _load_records() -> list[dict]:
    if config.ANALYSIS_RECORDS_JSON.exists():
        return json.loads(config.ANALYSIS_RECORDS_JSON.read_text())
    return []


def _portability_int(s) -> int:
    try:
        return int(str(s).split("/")[0])
    except (ValueError, IndexError):
        return 0


def _rows(records) -> pd.DataFrame:
    rows = []
    for r in records:
        rows.append({
            "code": r.get("cpt_code"),
            "code_type": r.get("code_type"),
            "service_line": r.get("service_line"),
            "descriptor": (r.get("official_descriptor") or {}).get("value"),
            "status_indicator": (r.get("status_indicator") or {}).get("value"),
            "status_meaning": r.get("status_meaning"),
            "separately_payable": (r.get("separately_payable") or {}).get("verdict"),
            "opps_rate": (r.get("opps_payment_rate") or {}).get("value"),
            "opportunity_type": r.get("opportunity_type"),
            "portability": (r.get("evidence") or {}).get("portability_score"),
            "portability_n": _portability_int((r.get("evidence") or {}).get("portability_score")),
            "indicative_sizing": (r.get("indicative_sizing") or {}).get("value"),
            "confidence": r.get("confidence"),
            "needs_verification": "; ".join(r.get("needs_verification") or []),
            "descriptor_source": (r.get("official_descriptor") or {}).get("source"),
            "si_source": (r.get("status_indicator") or {}).get("source"),
            "rate_source": (r.get("opps_payment_rate") or {}).get("source"),
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["portability_n", "indicative_sizing"],
                            ascending=[False, False], na_position="last")
    return df


def _write_xlsx(df: pd.DataFrame):
    path = config.OUTPUT / "opportunity_pipeline.xlsx"
    with pd.ExcelWriter(path, engine="xlsxwriter") as xw:
        wb = xw.book
        money = wb.add_format({"num_format": "$#,##0"})
        bold = wb.add_format({"bold": True})

        pipe = df.drop(columns=["portability_n"], errors="ignore")
        (pipe if not pipe.empty else pd.DataFrame(
            {"note": ["No analysis records yet — add data/ and reference/ files and re-run."]})
         ).to_excel(xw, sheet_name="Pipeline (ranked)", index=False)

        if not df.empty:
            ws = xw.sheets["Pipeline (ranked)"]
            ncol = len(pipe.columns)
            ws.set_column(0, ncol - 1, 18)
            # highlight strongest finds (portability >= 4)
            if "portability" in pipe.columns:
                pcol = list(pipe.columns).index("portability")
                strong = wb.add_format({"bg_color": "#C6EFCE"})
                ws.conditional_format(1, pcol, len(pipe), pcol,
                                      {"type": "text", "criteria": "containing",
                                       "value": "6/6", "format": strong})
            if "indicative_sizing" in pipe.columns:
                scol = list(pipe.columns).index("indicative_sizing")
                ws.set_column(scol, scol, 16, money)

        # By Service Line
        if not df.empty:
            for sl, g in df.groupby("service_line"):
                g.drop(columns=["portability_n"], errors="ignore").to_excel(
                    xw, sheet_name=f"SL-{str(sl)[:25]}", index=False)
        else:
            pd.DataFrame({"note": ["pending data"]}).to_excel(xw, sheet_name="By Service Line", index=False)

        # Assumptions tab (read from ASSUMPTIONS.md headers)
        assum = _assumptions_table()
        assum.to_excel(xw, sheet_name="Assumptions", index=False)

        # Data Quality tab
        dq = config.OUTPUT / "data_quality.md"
        dqdf = pd.DataFrame({"data_quality": (dq.read_text().splitlines() if dq.exists()
                                              else ["No data-quality report — run Phase 1 with charges.csv."])})
        dqdf.to_excel(xw, sheet_name="Data Quality", index=False)

        # Reference Provenance tab
        prov = df[["code", "descriptor_source", "si_source", "rate_source"]] if not df.empty \
            else pd.DataFrame({"note": ["pending data"]})
        prov.to_excel(xw, sheet_name="Reference Provenance", index=False)

        # footer note
        note = pd.DataFrame({"IMPORTANT": [
            "All dollar figures are INDICATIVE, pending claim-level validation.",
            "Reimbursement facts are file-sourced; MISSING_REFERENCE = needs a CMS file.",
            "Service-line map is a DRAFT requiring client review.",
        ]})
        note.to_excel(xw, sheet_name="READ ME", index=False)
    log(f"wrote {path.relative_to(config.ROOT)}")


def _assumptions_table() -> pd.DataFrame:
    return pd.DataFrame([
        {"parameter": "PRESENCE_FLOOR", "value": config.PRESENCE_FLOOR},
        {"parameter": "BENCHMARK_PERCENTILE", "value": config.BENCHMARK_PERCENTILE},
        {"parameter": "MATERIALITY", "value": config.MATERIALITY},
        {"parameter": "INCOMPLETE_TRAILING_MONTHS", "value": config.INCOMPLETE_TRAILING_MONTHS},
        {"parameter": "N_SYSTEMS_EXPECTED", "value": config.N_SYSTEMS_EXPECTED},
        {"parameter": "WomensHealth denominator", "value": "WEAK (basket proxy)"},
    ])


def _write_research_md(df: pd.DataFrame, records: list[dict]):
    by_code = {r.get("cpt_code"): r for r in records}
    for sl, fname in SERVICE_LINE_FILE.items():
        g = df[df["service_line"] == sl] if not df.empty else df
        lines = [f"# Research Workpaper — {sl.replace('_', ' ')}\n",
                 "_Every reimbursement fact below is file-sourced or flagged. "
                 "Dollar figures are indicative, pending claim-level validation._\n"]
        if df.empty or g.empty:
            lines.append("\n_No candidate codes mapped to this service line yet. "
                         "Add data/ and reference/ files and re-run the pipeline._\n")
        else:
            for _, row in g.iterrows():
                r = by_code.get(row["code"], {})
                lines += [
                    f"\n## {row['code']} — {row.get('descriptor') or '(descriptor: MISSING_REFERENCE)'}",
                    f"- **Opportunity type:** {row.get('opportunity_type')} | "
                    f"**Portability:** {row.get('portability')} | "
                    f"**Confidence:** {row.get('confidence')}",
                    f"- **Status indicator:** {row.get('status_indicator')} "
                    f"({row.get('status_meaning')}) — source: {row.get('si_source')}",
                    f"- **Separately payable:** {row.get('separately_payable')} | "
                    f"**OPPS rate:** {row.get('opps_rate')} (source: {row.get('rate_source')})",
                    f"- **Plain English:** {r.get('layman_explanation', 'n/a')}",
                    f"- **Mechanism (why revenue leaks):** {r.get('mechanism', 'n/a')}",
                    f"- **Gap vs service-mix:** {r.get('why_present_some_systems_not_others', 'n/a')}",
                    f"- **Documentation requirement:** {r.get('documentation_requirement', 'n/a')}",
                    f"- **CMS reimbursement note:** {r.get('cms_reimbursement_note', 'n/a')}",
                    f"- **Recommendation:** {r.get('recommendation', 'n/a')}",
                    f"- **Indicative sizing:** ${row.get('indicative_sizing') or 0:,.0f} "
                    "(indicative, pending claim-level validation)",
                    f"- **Open verification items:** {row.get('needs_verification') or 'none'}",
                ]
        (config.OUTPUT / fname).write_text("\n".join(lines))
    log(f"wrote {len(SERVICE_LINE_FILE)} research_*.md workpapers")


def _write_deck(df: pd.DataFrame):
    def lights(row):
        data = "✓" if _portability_int(row.get("portability")) >= 4 else "○"
        pay = "✓" if str(row.get("separately_payable")) == "yes" else (
            "◐" if str(row.get("separately_payable")) == "conditional" else "○")
        ext = "○"  # external corroboration filled when oig/cert present
        return f"data-pattern {data} / payability {pay} / external {ext}"

    lines = ["# Final Deck — Outline\n",
             "_Portfolio framing: a few corroborated safe bets, a few engine-surfaced "
             "differentiated finds, one adoption-gap moonshot. Three-lights status per item._\n",
             "\n## Slide 1 — Title & mandate",
             "- ORO outpatient ARR opportunity identification — first-of-its-kind methodology.",
             "\n## Slide 2 — Method in one diagram",
             "- Facts from CMS files → two signals (adoption gap, family imbalance) → "
             "portability across 6 systems → indicative sizing. (See METHODOLOGY.md.)",
             "\n## Slide 3 — Guardrails / why to trust it",
             "- Every fact file-sourced; service-mix gate; presence floor; units normalized; "
             "negatives netted; completion factor applied; all sizing indicative."]
    for sl in config.SERVICE_LINES:
        g = df[df["service_line"] == sl] if not df.empty else df
        lines.append(f"\n## Service line — {sl.replace('_', ' ')}")
        if df.empty or g.empty:
            lines.append("- _Pending data — candidates will populate here after a run._")
            continue
        for _, row in g.head(4).iterrows():
            lines.append(
                f"- **{row['code']}** ({row.get('opportunity_type')}, "
                f"{row.get('portability')}): {row.get('descriptor') or 'descriptor MISSING'} — "
                f"indicative ${row.get('indicative_sizing') or 0:,.0f}. "
                f"Lights: {lights(row)}")
    lines += ["\n## Closing — portfolio view & next step",
              "- Safe bets vs differentiated finds vs moonshot; next step = claim-level validation."]
    (config.OUTPUT / "DECK_OUTLINE.md").write_text("\n".join(lines))
    log("wrote output/DECK_OUTLINE.md")


def main() -> None:
    log("Phase 6 (deliverables)")
    records = _load_records()
    df = _rows(records)
    if df.empty:
        log("no analysis records — writing templated (structure-only) deliverables", "WARN")
    _write_xlsx(df)
    _write_research_md(df, records)
    _write_deck(df)
    log("Phase 6 complete.")


if __name__ == "__main__":
    main()
