"""
nextstep.py — the `next` command: rank the highest-impact things to paste next.

For every candidate code, the analyses it can support depend on what's entered.
`next` computes the gaps and ranks the missing pieces by how much analytical value
they unlock — so hand-entry becomes a prioritized worklist instead of guesswork.
"""
from __future__ import annotations

from . import config
from .store import Store
from .signals import analyze_all, denominator
from .serviceline import service_line_of, siblings, codes_by_service_line
from .util import bold, dim, green, yellow, cyan, normalize_code


def _code_volume(store: Store, code: str) -> float:
    return sum(v for v in (store.value(code, "charge_quantity", e)
                           for e in store.observed_entities(code, "charge_quantity"))
               if v) or 0.0


def compute_next(store: Store) -> list[dict]:
    if store.is_empty():
        return [{
            "impact": 100, "action": "Paste your first code matrix",
            "reason": "the store is empty",
            "unlock": "everything — codes × systems is the substrate for both signals",
            "hint": "add   (paste an Excel pivot: codes down, systems across)",
        }]

    recs: list[dict] = []
    analysis = analyze_all(store)
    universe = sorted(store.all_entities("system", "charge_quantity"))
    seen_denom_sl = set()

    for code in store.codes():
        a = analysis[code]
        refs = store.reference_for(code)
        sl = a["service_line"]
        vol = _code_volume(store, code)
        vol_factor = min(40.0, vol / 500.0)        # bigger codes → bigger unlock
        payable = a["three_lights"]["payability"]
        has_signal = a["opportunity_type"] != "none"

        # 1) add-on whose primary volumes are missing → unlocks Signal B (top value)
        if a["is_addon"] and a["primary_codes"]:
            for p in a["primary_codes"]:
                p = normalize_code(p)
                if not store.observed_entities(p, "charge_quantity"):
                    recs.append({
                        "impact": 100 + vol_factor + (15 if payable else 0),
                        "action": f"Paste per-system volumes for {p}",
                        "reason": f"{p} is the primary of {code} (NCCI); without it the "
                                  f"family-imbalance ratio can't be computed",
                        "unlock": f"Signal B (family imbalance) on {code}"
                                  + (" — a payable code" if payable else ""),
                        "hint": f"add   (matrix row for {p})",
                    })

        # 2) Addendum B missing → payability verdict + sizing
        if not refs.get("addendum_b", {}).get("status_indicator"):
            recs.append({
                "impact": (70 if has_signal else 45) + vol_factor,
                "action": f"Transcribe Addendum B status indicator + OPPS rate for {code}",
                "reason": "payability and sizing both depend on the grounded SI/rate"
                          + (" — this code already shows a signal pattern" if has_signal else ""),
                "unlock": f"payability verdict + indicative sizing for {code}",
                "hint": f"add-ref   (ref: addendum_b / code: {code} / status_indicator: / rate:)",
            })
        elif a["opps_rate"] is None:
            recs.append({
                "impact": 55 + vol_factor,
                "action": f"Add the OPPS rate for {code}",
                "reason": "SI is present but the payment rate is missing, so sizing is blocked",
                "unlock": f"indicative sizing band for {code}",
                "hint": f"add-ref   (ref: addendum_b / code: {code} / rate:)",
            })

        # 3) service-mix can't be established (no siblings / unspecified line)
        if sl == "UNSPECIFIED":
            recs.append({
                "impact": 50 + vol_factor,
                "action": f"Tag a service line for {code} (or paste a sibling code)",
                "reason": "without a service line there are no siblings, so the adoption-gap "
                          "service-mix gate can't fire",
                "unlock": f"Signal A (adoption gap) eligibility for {code}",
                "hint": f"add --service_line=<ED|Observation|Womens_Health|Oncology>  (re-add {code})",
            })

        # 4) unobserved systems (entered for some, not all) → confirm absence vs unknown
        observed = store.observed_entities(code, "charge_quantity")
        missing = [e for e in universe if e not in observed]
        if observed and missing and vol > 0:
            recs.append({
                "impact": 38 + min(10.0, len(missing) * 3),
                "action": f"Paste {code} for {', '.join(missing)}",
                "reason": f"{code} is entered for {len(observed)} systems but unobserved in "
                          f"{', '.join(missing)} — absence there is currently unknown, not zero",
                "unlock": f"portability + adoption-gap coverage for {code}",
                "hint": f"add   (matrix row for {code} including {', '.join(missing)})",
            })

    # 5) denominator anchors missing per service line (one rec per line)
    for sl, codes in codes_by_service_line(store).items():
        if sl not in config.DENOMINATOR_ANCHORS or sl in seen_denom_sl:
            continue
        if not any(denominator(store, sl, e) > 0 for e in universe):
            seen_denom_sl.add(sl)
            anchors = config.DENOMINATOR_ANCHORS[sl]
            weak = " (note: a weak basket — flagged in ASSUMPTIONS)" if sl == "Womens_Health" else ""
            recs.append({
                "impact": 60 + min(20.0, len(codes) * 4),
                "action": f"Paste {sl} denominator anchors ({', '.join(anchors[:4])}…)",
                "reason": f"no {sl} encounter denominator yet, so {len(codes)} {sl} code(s) "
                          f"can't be rate-normalized or sized" + weak,
                "unlock": f"utilization rates + indicative sizing for all {sl} codes",
                "hint": f"add --service_line={sl}   (matrix of the anchor codes)",
            })

    # dedupe identical actions, keep the highest impact
    best: dict[str, dict] = {}
    for r in recs:
        k = r["action"]
        if k not in best or r["impact"] > best[k]["impact"]:
            best[k] = r
    return sorted(best.values(), key=lambda r: r["impact"], reverse=True)


def show_next(store: Store, top: int = 3) -> None:
    recs = compute_next(store)
    print()
    print(bold("══ next — highest-impact pastes ═════════════════════════════════"))
    if not recs:
        print(green("  Nothing blocking — every held code is analysis-ready. Run 'analyze'."))
        print(bold("═════════════════════════════════════════════════════════════════"))
        print()
        return
    for i, r in enumerate(recs[:top], 1):
        print(f"\n  {bold(str(i) + '.')} {bold(r['action'])}  {dim('(impact ' + str(round(r['impact'])) + ')')}")
        print(f"     {dim('why:')}    {r['reason']}")
        print(f"     {green('unlocks:')} {r['unlock']}")
        print(f"     {cyan('how:')}    {r['hint']}")
    if len(recs) > top:
        print(dim(f"\n  …and {len(recs) - top} more (run 'analyze' once the top items are in)."))
    print(bold("\n═════════════════════════════════════════════════════════════════"))
    print()


def condensed_next(store: Store, top: int = 2) -> list[str]:
    return [r["action"] for r in compute_next(store)[:top]]
