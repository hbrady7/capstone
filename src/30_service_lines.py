"""
30_service_lines.py — Phase 2: draft service-line mapping (flagged for review).

Maps each (dept_code, dept_description) to one of the four service lines using
dept_description keywords as the PRIMARY signal and revenue_code only as a
TIEBREAKER for ambiguous departments. Writes output/service_line_map.csv and
tags every charge line. The map is explicitly flagged for human review.
"""
from __future__ import annotations
import pandas as pd

import config
from utils import log, write_parquet, read_parquet_if_exists


def classify_by_keywords(desc: str) -> str | None:
    d = f" {str(desc).lower()} "
    hits = [sl for sl, kws in config.SERVICE_LINE_DEPT_KEYWORDS.items()
            if any(k in d for k in kws)]
    if len(hits) == 1:
        return hits[0]
    return None  # 0 hits or ambiguous → needs tiebreaker


def tiebreak_by_revcode(rev_codes: pd.Series) -> str | None:
    counts = {}
    for rc in rev_codes.dropna():
        sl = config.SERVICE_LINE_REVCODE_TIEBREAK.get(str(rc).strip())
        if sl:
            counts[sl] = counts.get(sl, 0) + 1
    if counts:
        return max(counts, key=counts.get)
    return None


def main() -> pd.DataFrame | None:
    log("Phase 2 — service-line mapping (DRAFT, flagged for review)")
    base = read_parquet_if_exists(config.BASE_PARQUET)
    if base is None:
        log("base.parquet missing — run Phase 1 first. Skipping.", "WARN")
        return None

    depts = (base.groupby(["dept_code", "dept_description"], dropna=False)
             .agg(lines=("cpt_code", "size"),
                  qty=("charge_quantity", "sum"))
             .reset_index())

    rows = []
    for _, r in depts.iterrows():
        sl = classify_by_keywords(r["dept_description"])
        method = "dept_keyword"
        if sl is None:
            sub = base[(base["dept_code"] == r["dept_code"]) &
                       (base["dept_description"] == r["dept_description"])]
            sl = tiebreak_by_revcode(sub["revenue_code"])
            method = "revcode_tiebreak" if sl else "unmapped"
        rows.append({**r.to_dict(), "service_line": sl or "UNMAPPED",
                     "map_method": method, "REVIEW_NEEDED": sl is None or method != "dept_keyword"})
    mp = pd.DataFrame(rows)

    out_csv = config.OUTPUT / "service_line_map.csv"
    mp.sort_values(["service_line", "qty"], ascending=[True, False]).to_csv(out_csv, index=False)
    n_review = int(mp["REVIEW_NEEDED"].sum())
    log(f"wrote {out_csv.relative_to(config.ROOT)} — {len(mp)} departments, "
        f"{n_review} flagged REVIEW_NEEDED")
    log("  ⚠ REVIEW the draft map before trusting findings — only the client knows dept codes.", "WARN")

    key = mp.set_index(["dept_code", "dept_description"])["service_line"].to_dict()
    base["service_line"] = base.apply(
        lambda x: key.get((x["dept_code"], x["dept_description"]), "UNMAPPED"), axis=1)
    write_parquet(base, config.BASE_PARQUET)  # re-write with service_line tag
    return mp


if __name__ == "__main__":
    main()
