"""
40_denominators.py — Phase 3: build encounter denominators from anchor codes.

For each facility and service line, sum the anchor-code volume (ASSUMPTIONS §5) to
approximate encounter counts, then compute a per-candidate utilization rate
(qty / denominator * 1000). Women's Health denominator is flagged as weak.
"""
from __future__ import annotations
import pandas as pd

import config
from utils import log, write_parquet, read_parquet_if_exists, normalize_code


def main() -> pd.DataFrame | None:
    log("Phase 3 — denominators")
    base = read_parquet_if_exists(config.BASE_PARQUET)
    if base is None:
        log("base.parquet missing — run Phases 1–2 first. Skipping.", "WARN")
        return None

    # net positive analytic volume only (negatives already retained in base for netting)
    b = base.copy()
    b["cpt_code"] = b["cpt_code"].map(normalize_code)

    rows = []
    for sl, anchors in config.DENOMINATOR_ANCHORS.items():
        anchors = {normalize_code(a) for a in anchors}
        sub = b[b["cpt_code"].isin(anchors)]
        denom = (sub.groupby(["health_system", "source_facility"])["charge_quantity"]
                 .sum().reset_index().rename(columns={"charge_quantity": "denominator"}))
        denom["service_line"] = sl
        denom["denominator_is_weak"] = (sl == "Womens_Health") and config.WOMENS_HEALTH_DENOM_IS_WEAK
        rows.append(denom)

    if not rows:
        log("no anchors matched — empty denominators", "WARN")
        return None
    den = pd.concat(rows, ignore_index=True)
    den = den[den["denominator"] > 0]
    write_parquet(den, config.DENOM_PARQUET)
    log(f"denominators: {len(den)} facility×service-line rows; "
        f"WH flagged weak={config.WOMENS_HEALTH_DENOM_IS_WEAK}")
    return den


if __name__ == "__main__":
    main()
