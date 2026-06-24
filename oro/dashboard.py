"""
dashboard.py — the `status` command: what's held, and what blocks each analysis.
"""
from __future__ import annotations

from . import config
from .store import Store
from .serviceline import service_line_of, codes_by_service_line, service_mix_coverage
from .util import bold, dim, green, yellow, red, cyan


def _ref_summary(refs: dict) -> str:
    ab = refs.get("addendum_b", {})
    aoc = refs.get("ncci_aoc", {})
    bits = []
    bits.append(green("SI✓") if ab.get("status_indicator") else dim("SI·"))
    bits.append(green("rate✓") if ab.get("rate") is not None else dim("rate·"))
    if aoc:
        bits.append(green(f"addon→{','.join(aoc.get('primary_codes', []) or ['?'])}"))
    return " ".join(bits)


def _blockers(store: Store, code: str) -> list[str]:
    """Condensed per-code blockers (the rich version lives in `next`)."""
    out = []
    refs = store.reference_for(code)
    sl = service_line_of(store, code)
    systems = store.observed_entities(code, "charge_quantity")
    if not systems:
        out.append("no charge_quantity entered")
    if not refs.get("addendum_b", {}).get("status_indicator"):
        out.append("no Addendum B SI/rate")
    # Signal B: add-on with primary volumes missing?
    aoc = refs.get("ncci_aoc", {})
    if aoc.get("is_addon"):
        for p in aoc.get("primary_codes", []) or []:
            if not store.observed_entities(p, "charge_quantity"):
                out.append(f"primary {p} volumes missing (Signal B)")
    # denominator present for its service line?
    if sl in config.DENOMINATOR_ANCHORS:
        anchors = config.DENOMINATOR_ANCHORS[sl]
        if not any(store.observed_entities(a, "charge_quantity") for a in anchors):
            out.append(f"no {sl} denominator anchor")
    return out


def show_status(store: Store) -> None:
    print()
    print(bold("══ ORO store status ═════════════════════════════════════════════"))
    codes = store.codes()
    universe = sorted(store.all_entities("system", "charge_quantity"))
    print(f"  store: {dim(str(config.STORE_JSON))}")
    print(f"  codes held: {bold(str(len(codes)))}    "
          f"systems seen: {bold(str(len(universe)))} {dim('(' + ', '.join(universe) + ')') if universe else ''}")
    if store.is_empty():
        print()
        print(yellow("  The store is empty. Start pasting:"))
        print(dim("    oro> add        (paste a matrix from Excel, finish with '.')"))
        print(dim("    oro> add-ref    (transcribe an Addendum B / NCCI row)"))
        print(dim("    oro> next       (ask what to paste first)"))
        print(bold("═════════════════════════════════════════════════════════════════"))
        print()
        return

    print()
    print(bold(f"  {'code':<8}{'SL':<14}{'systems':<9}{'metrics':<24}{'reference'}"))
    print(dim("  " + "─" * 75))
    for code in codes:
        sl_raw = service_line_of(store, code)
        sl = dim("—") if sl_raw == "UNSPECIFIED" else sl_raw
        nsys = len(store.observed_entities(code, "charge_quantity"))
        metrics = ",".join(m.replace("charge_", "").replace("_", "")[:6]
                           for m in store.metrics_for(code)) or dim("—")
        refs = _ref_summary(store.reference_for(code))
        print(f"  {cyan(code):<17}{str(sl):<14}{nsys:<9}{metrics:<24}{refs}")

    # service-mix coverage per service line (which systems perform the family)
    grouped = codes_by_service_line(store)
    sl_present = [sl for sl in config.SERVICE_LINES if sl in grouped]
    if sl_present:
        print()
        print(bold("  service-mix coverage (systems performing each line):"))
        for sl in sl_present:
            cov = service_mix_coverage(store, sl)
            yes = [e for e, v in cov.items() if v]
            print(f"    {sl:<14} {green(str(len(yes)))}/{len(cov)} "
                  f"{dim('(' + ', '.join(yes) + ')') if yes else dim('(none yet)')}")

    print()
    print(bold("  blockers (what each code still needs):"))
    any_block = False
    for code in codes:
        b = _blockers(store, code)
        if b:
            any_block = True
            print(f"    {cyan(code)}: {yellow('; '.join(b))}")
    if not any_block:
        print(green("    none — every held code is analysis-ready."))

    # condensed top recommendations (full ranking via `next`)
    try:
        from .nextstep import condensed_next
        top = condensed_next(store, top=2)
        if top:
            print()
            print(bold("  do next (top picks — run 'next' for the full ranking):"))
            for i, t in enumerate(top, 1):
                print(f"    {i}. {green(t)}")
    except Exception:
        pass
    print(dim("  → run 'next' for the ranked, highest-impact paste recommendations."))
    print(bold("═════════════════════════════════════════════════════════════════"))
    print()
