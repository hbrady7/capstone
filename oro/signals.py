"""
signals.py — denominators, Signal A / Signal B, quantified strength, CV,
portability, evidence sufficiency, and indicative sizing bands.

Reads everything from the store. Normalizes units before any ratio: add-on:primary
ratios are computed only on charge_quantity and only when neither side is a
drug/J-code. Every figure that leaves here is aggregate-level.
"""
from __future__ import annotations
import numpy as np

from . import config
from .store import Store
from .serviceline import service_line_of, service_mix_present, siblings
from .util import normalize_code


# ── denominators ──────────────────────────────────────────────────────────────
def denominator(store: Store, service_line: str, entity: str) -> float:
    anchors = config.DENOMINATOR_ANCHORS.get(service_line, [])
    total = 0.0
    for a in anchors:
        v = store.value(normalize_code(a), "charge_quantity", entity)
        if v and v > 0:
            total += v
    return total


def denom_is_weak(service_line: str) -> bool:
    return service_line == "Womens_Health" and config.WOMENS_HEALTH_DENOM_IS_WEAK


# ── per-code analysis ─────────────────────────────────────────────────────────
def analyze_code(store: Store, code: str) -> dict:
    code = normalize_code(code)
    sl = service_line_of(store, code)
    refs = store.reference_for(code)
    ab = refs.get("addendum_b", {})
    aoc = refs.get("ncci_aoc", {})
    si = ab.get("status_indicator")
    rate = ab.get("rate")
    is_addon = bool(aoc.get("is_addon"))
    primary_codes = aoc.get("primary_codes", []) or []
    is_drug = config.is_drug_code(code)
    ratio_ok = (not is_drug) and is_addon and primary_codes

    universe = sorted(store.all_entities("system", "charge_quantity"))
    metric = "charge_quantity"

    per_system, ratios_for_bench = [], []
    for ent in universe:
        val = store.value(code, metric, ent)
        observed = ent in store.observed_entities(code, metric)
        present = (val is not None) and (val >= config.PRESENCE_FLOOR)
        mix = service_mix_present(store, code, ent)

        ratio = None
        primary_present = None
        if ratio_ok:
            prim_qty = sum((store.value(p, metric, ent) or 0) for p in primary_codes)
            primary_present = prim_qty >= config.PRESENCE_FLOOR
            if prim_qty > 0:
                ratio = round((val or 0) / prim_qty, 4)
                if primary_present:
                    ratios_for_bench.append(ratio)
        per_system.append({
            "system": ent,
            "metric_value": (None if val is None else float(val)),
            "observed": observed,
            "present": present,
            "service_mix_present": mix,
            "primary_present": primary_present,
            "addon_primary_ratio": ratio,
        })

    # ── Signal B — family imbalance ───────────────────────────────────────────
    benchmark = float(np.percentile(ratios_for_bench, config.BENCHMARK_PERCENTILE)) \
        if ratios_for_bench else None
    imbalance_systems, strength_b = [], 0.0
    if benchmark and benchmark > 0:
        thresh = benchmark * (1 - config.MATERIALITY)
        weighted, wsum = 0.0, 0.0
        for s in per_system:
            if s["primary_present"] and s["addon_primary_ratio"] is not None \
                    and s["addon_primary_ratio"] < thresh:
                imbalance_systems.append(s["system"])
                shortfall = max(0.0, (benchmark - s["addon_primary_ratio"]) / benchmark)
                w = sum((store.value(p, metric, s["system"]) or 0) for p in primary_codes)
                weighted += shortfall * w
                wsum += w
        if wsum > 0:
            strength_b = round(100 * weighted / wsum, 1)

    # ── Signal A — adoption gap ───────────────────────────────────────────────
    perform = [s for s in per_system if s["service_mix_present"]]      # system does the family
    present_perform = [s for s in perform if s["present"]]
    gap_systems = [s["system"] for s in perform
                   if s["observed"] and not s["present"]]
    strength_a = 0.0
    if perform and present_perform:
        frac_gap = len(gap_systems) / len(perform)
        # volume-weight: a gap matters more when peers bill the code heavily
        peer_vol = np.mean([s["metric_value"] for s in present_perform]) or 0
        vol_factor = min(1.0, peer_vol / max(peer_vol, config.PRESENCE_FLOOR * 10))
        strength_a = round(100 * frac_gap * (0.5 + 0.5 * vol_factor), 1)

    # ── coefficient of variation (structural-leakage indicator) ───────────────
    vals = [s["metric_value"] for s in per_system if s["observed"] and s["metric_value"] is not None]
    cv = round(float(np.std(vals) / np.mean(vals)), 3) if vals and np.mean(vals) > 0 else 0.0

    # ── opportunity type / strength / portability ─────────────────────────────
    has_a, has_b = bool(gap_systems), bool(imbalance_systems)
    opp = ("both" if has_a and has_b else "adoption_gap" if has_a
           else "family_imbalance" if has_b else "none")
    signal_strength = round(max(strength_a, strength_b), 1)
    pattern_systems = set(gap_systems) | set(imbalance_systems)
    n_entered = len([s for s in per_system if s["observed"]])
    portability = f"{len(pattern_systems)}/{n_entered or len(universe)}"

    # ── evidence sufficiency (how much we actually know) ──────────────────────
    es = 0.0
    es += min(n_entered, 6) / 6 * 40
    es += 25 if si else 0
    if is_addon:
        es += 20 if any(s["primary_present"] for s in per_system) else 0
    else:
        es += 20 if siblings(store, code) else 0
    has_denom = any(denominator(store, sl, e) > 0 for e in universe)
    es += 15 if has_denom else 0
    evidence_sufficiency = int(round(min(es, 100)))

    # ── indicative sizing band ────────────────────────────────────────────────
    sizing = _sizing_band(store, code, sl, per_system, pattern_systems, rate, has_denom)

    # ── three lights ──────────────────────────────────────────────────────────
    _, sep_verdict, _ = config.interpret_si(si)
    three_lights = {
        "data_pattern": signal_strength >= config.DATA_PATTERN_LIGHT_MIN_STRENGTH
                        and len(pattern_systems) >= config.DATA_PATTERN_LIGHT_MIN_PORTABILITY,
        "payability": bool(si) and sep_verdict in ("yes", "conditional"),
        "external_corroboration": "external" in refs,
    }

    return {
        "code": code, "service_line": sl,
        "is_addon": is_addon, "primary_codes": primary_codes, "is_drug": is_drug,
        "status_indicator": si, "opps_rate": rate,
        "per_system": per_system,
        "pooled_benchmark_ratio": (round(benchmark, 4) if benchmark else None),
        "coefficient_of_variation": cv,
        "opportunity_type": opp,
        "adoption_gap_systems": gap_systems,
        "imbalance_systems": imbalance_systems,
        "signal_strength": signal_strength,
        "signal_strength_components": {"adoption": strength_a, "imbalance": strength_b},
        "portability": portability,
        "evidence_sufficiency": evidence_sufficiency,
        "indicative_sizing": sizing,
        "three_lights": three_lights,
        "denominator_is_weak": denom_is_weak(sl),
    }


def _sizing_band(store, code, sl, per_system, pattern_systems, rate, has_denom) -> dict:
    label = "indicative, pending claim-level validation"
    if rate is None or not has_denom:
        miss = []
        if rate is None:
            miss.append("OPPS rate (transcribe Addendum B)")
        if not has_denom:
            miss.append(f"{sl} denominator anchor")
        return {"low": None, "expected": None, "high": None,
                "basis": "to median / p75 / max × rate", "label": label,
                "blocked_on": miss}

    # utilization among systems that perform & bill the code
    utils = []
    for s in per_system:
        d = denominator(store, sl, s["system"])
        if s["present"] and d > 0 and s["metric_value"]:
            utils.append(s["metric_value"] / d)
    if not utils:
        return {"low": 0, "expected": 0, "high": 0,
                "basis": "to median / p75 / max × rate", "label": label}
    targets = {"low": float(np.median(utils)),
               "expected": float(np.percentile(utils, config.BENCHMARK_PERCENTILE)),
               "high": float(np.max(utils))}
    band = {}
    for k, tgt in targets.items():
        total = 0.0
        for s in per_system:
            if s["system"] in pattern_systems:
                d = denominator(store, sl, s["system"])
                cur = (s["metric_value"] or 0) / d if d > 0 else 0
                total += max(0.0, tgt - cur) * d * rate
        band[k] = round(total, 2)
    band.update({"basis": "to median / p75 / max × rate", "label": label})
    return band


def analyze_all(store: Store) -> dict:
    return {code: analyze_code(store, code) for code in store.codes()}
