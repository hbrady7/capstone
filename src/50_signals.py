"""
50_signals.py — Phase 4: compute Signal A, Signal B, portability, and sizing.

Operates at the facility level, then pools across systems. Normalizes units before
any ratio and never ratios a drug/J-code against a time/occurrence code. Writes
build/signals.parquet (one row per candidate code).
"""
from __future__ import annotations
import numpy as np
import pandas as pd

import config
from utils import log, missing, normalize_code, write_parquet, read_parquet_if_exists, read_tabular


def _load_candidates() -> list[str] | None:
    if not config.CANDIDATES_CSV.exists():
        missing("data/candidates.csv (curated shortlist — REQUIRED)",
                "your vetted ~20-code list; see data/README.md")
        return None
    df = read_tabular(config.CANDIDATES_CSV)
    col = None
    for c in df.columns:
        if str(c).strip().lower() in ("cpt_code", "cpt", "hcpcs", "code", "cpt/hcpcs"):
            col = c
            break
    if col is None:
        log("candidates.csv has no recognizable code column", "WARN")
        return None
    codes = sorted({normalize_code(x) for x in df[col].dropna()} - {""})
    log(f"candidates: {len(codes)} codes")
    return codes


def _present(qty: float) -> bool:
    return qty >= config.PRESENCE_FLOOR


def main() -> pd.DataFrame | None:
    log("Phase 4 — signal computation")
    base = read_parquet_if_exists(config.BASE_PARQUET)
    ref = read_parquet_if_exists(config.REFERENCE_PARQUET)
    den = read_parquet_if_exists(config.DENOM_PARQUET)
    candidates = _load_candidates()
    if base is None or candidates is None:
        log("missing base.parquet or candidates — cannot compute signals. Skipping.", "WARN")
        return None
    if ref is None:
        log("reference_table.parquet missing — facts will be MISSING_REFERENCE", "WARN")
        ref = pd.DataFrame(columns=["code"])

    base = base.copy()
    base["cpt_code"] = base["cpt_code"].map(normalize_code)
    ref_idx = ref.set_index("code") if "code" in ref and len(ref) else pd.DataFrame()

    # facility×code net quantity
    fac_code = (base.groupby(["health_system", "source_facility", "service_line", "cpt_code"])
                .agg(qty=("charge_quantity", "sum"), amt=("charge_amount", "sum"))
                .reset_index())

    systems = sorted(base["health_system"].dropna().unique().tolist())

    def ref_get(code, field):
        if len(ref_idx) and code in ref_idx.index:
            v = ref_idx.loc[code, field] if field in ref_idx.columns else None
            return v
        return None

    results = []
    for code in candidates:
        rec = {"cpt_code": code}
        # service line of the candidate = modal service line where it appears
        appears = fac_code[fac_code["cpt_code"] == code]
        sl = (appears.groupby("service_line")["qty"].sum().idxmax()
              if len(appears) else "UNMAPPED")
        rec["service_line"] = sl

        # ground facts (from file only)
        is_addon = bool(ref_get(code, "is_addon")) if len(ref_idx) else False
        primary_codes = ref_get(code, "primary_codes") if len(ref_idx) else None
        primary_codes = list(primary_codes) if isinstance(primary_codes, (list, tuple, np.ndarray)) else []
        rec["is_addon"] = is_addon
        rec["primary_codes"] = primary_codes
        rec["status_indicator"] = ref_get(code, "status_indicator")
        rec["payment_rate"] = ref_get(code, "payment_rate")
        rec["mue_max_units"] = ref_get(code, "mue_max_units")
        rec["descriptor"] = ref_get(code, "descriptor")
        rec["is_drug_code"] = config.is_drug_code(code)

        # ── Signal A — adoption gap (per system) ──────────────────────────────
        per_system = []
        for sysn in systems:
            sub = base[(base["health_system"] == sysn)]
            code_qty = fac_code[(fac_code["health_system"] == sysn) &
                                (fac_code["cpt_code"] == code)]["qty"].sum()
            # service-mix: does this system bill ANY other code in the same dept family?
            dept_of_code = sub[sub["cpt_code"] == code]["dept_code"].unique().tolist()
            if dept_of_code:
                fam = sub[sub["dept_code"].isin(dept_of_code) & (sub["cpt_code"] != code)]
            else:
                fam = sub[sub["service_line"] == sl]
                fam = fam[fam["cpt_code"] != code]
            service_mix_present = fam["charge_quantity"].sum() >= config.PRESENCE_FLOOR

            # Signal B inputs: add-on:primary ratio (only if addon & not drug code)
            ratio = None
            primary_present = None
            if is_addon and primary_codes and not rec["is_drug_code"]:
                prim_qty = fac_code[(fac_code["health_system"] == sysn) &
                                    (fac_code["cpt_code"].isin(primary_codes))]["qty"].sum()
                primary_present = _present(prim_qty)
                if prim_qty > 0:
                    ratio = float(code_qty) / float(prim_qty)

            per_system.append({
                "system": sysn,
                "volume": float(code_qty),
                "present": bool(_present(code_qty)),
                "service_mix_present": bool(service_mix_present),
                "primary_present": (None if primary_present is None else bool(primary_present)),
                "addon_primary_ratio": (None if ratio is None else round(ratio, 4)),
            })

        total_vol = sum(s["volume"] for s in per_system)
        for s in per_system:
            s["pct_volume"] = round(100 * s["volume"] / total_vol, 2) if total_vol else 0.0

        # adoption-gap systems: service performed (mix present) but code absent
        adoption_gap_systems = [s["system"] for s in per_system
                                if s["service_mix_present"] and not s["present"]]

        # ── Signal B — family-imbalance benchmark (pooled p75) ────────────────
        ratios = [s["addon_primary_ratio"] for s in per_system
                  if s["addon_primary_ratio"] is not None and s["primary_present"]]
        benchmark = float(np.percentile(ratios, config.BENCHMARK_PERCENTILE)) if ratios else None
        imbalance_systems = []
        if benchmark is not None:
            thresh = benchmark * (1 - config.MATERIALITY)
            for s in per_system:
                if s["primary_present"] and s["addon_primary_ratio"] is not None \
                        and s["addon_primary_ratio"] < thresh:
                    imbalance_systems.append(s["system"])

        # ── opportunity type ──────────────────────────────────────────────────
        has_a = len(adoption_gap_systems) > 0
        has_b = len(imbalance_systems) > 0
        opp = ("both" if has_a and has_b else
               "adoption_gap" if has_a else
               "family_imbalance" if has_b else "none")

        # portability = union of systems showing either pattern
        pattern_systems = set(adoption_gap_systems) | set(imbalance_systems)
        portability = f"{len(pattern_systems)}/{config.N_SYSTEMS_EXPECTED}"

        # ── sizing (indicative) ───────────────────────────────────────────────
        sizing = _size(code, sl, per_system, benchmark, adoption_gap_systems,
                       imbalance_systems, rec["payment_rate"], den, base, primary_codes, fac_code)

        rec.update({
            "opportunity_type": opp,
            "per_system": per_system,
            "adoption_gap_systems": adoption_gap_systems,
            "imbalance_systems": imbalance_systems,
            "pooled_benchmark_ratio": benchmark,
            "portability_score": portability,
            "indicative_sizing": sizing,
        })
        results.append(rec)

    out = pd.DataFrame(results)
    # store list/dict columns as JSON-safe via parquet (object) — pandas handles it
    write_parquet(out, config.SIGNALS_PARQUET)
    log(f"signals computed for {len(out)} candidates")
    return out


def _size(code, sl, per_system, benchmark, adoption_gap_systems, imbalance_systems,
          payment_rate, den, base, primary_codes, fac_code) -> float:
    """Indicative sizing = sum over under-performing facilities of
    (benchmark_rate - facility_rate) * facility_denominator * payment_rate."""
    if payment_rate is None or den is None:
        return 0.0
    rate = float(payment_rate)
    total = 0.0
    dsub = den[den["service_line"] == sl]
    if dsub.empty:
        return 0.0
    # adoption gap: bring absent facilities up to pooled median utilization
    util = []
    for _, d in dsub.iterrows():
        cq = fac_code[(fac_code["health_system"] == d["health_system"]) &
                      (fac_code["source_facility"] == d["source_facility"]) &
                      (fac_code["cpt_code"] == code)]["qty"].sum()
        if d["denominator"] > 0 and cq > 0:
            util.append(cq / d["denominator"])
    bench_util = float(np.percentile(util, config.BENCHMARK_PERCENTILE)) if util else 0.0
    for _, d in dsub.iterrows():
        sysn = d["health_system"]
        if sysn in adoption_gap_systems or sysn in imbalance_systems:
            cq = fac_code[(fac_code["health_system"] == sysn) &
                          (fac_code["source_facility"] == d["source_facility"]) &
                          (fac_code["cpt_code"] == code)]["qty"].sum()
            fac_util = cq / d["denominator"] if d["denominator"] > 0 else 0.0
            gap = max(0.0, bench_util - fac_util)
            total += gap * d["denominator"] * rate
    return round(float(total), 2)


if __name__ == "__main__":
    main()
