"""
20_load_charges.py — Phase 1 (charges): ingest, clean, net negatives, filter OP.

Produces build/base.parquet (outpatient analytical base) and a one-page
data-quality report at output/data_quality.md. Detects column names; never
assumes them.
"""
from __future__ import annotations
import json
import pandas as pd
import numpy as np

import config
from utils import log, missing, normalize_code, read_tabular, lc_cols, write_parquet


def detect_columns(df: pd.DataFrame) -> dict:
    cols = lc_cols(df)
    mapping = {}
    for canon, aliases in config.COLUMN_ALIASES.items():
        found = None
        for a in aliases:
            if a in cols:
                found = cols[a]
                break
        if not found:  # fuzzy contains as a last resort
            for a in aliases:
                for lc, orig in cols.items():
                    if a.replace(" ", "") in lc.replace(" ", "") and orig not in mapping.values():
                        found = orig
                        break
                if found:
                    break
        mapping[canon] = found
    return mapping


def parse_post_month(s: pd.Series) -> pd.Series:
    dt = pd.to_datetime(s, errors="coerce")
    # try YYYYMM ints
    mask = dt.isna()
    if mask.any():
        alt = pd.to_datetime(s[mask].astype(str).str.replace(r"\D", "", regex=True),
                             format="%Y%m", errors="coerce")
        dt.loc[mask] = alt
    return dt.dt.to_period("M").dt.to_timestamp()


def main() -> pd.DataFrame | None:
    log("Phase 1 (charges) — ingest & clean")
    if not config.CHARGES_CSV.exists():
        missing("data/charges.csv (full line-level charge extract — REQUIRED)",
                "client charge-master extract; see data/README.md")
        log("Cannot build base.parquet without charges.csv. Skipping phase.", "WARN")
        return None

    raw = read_tabular(config.CHARGES_CSV)
    log(f"read {len(raw):,} raw rows, {raw.shape[1]} columns")
    mapping = detect_columns(raw)
    config.COLUMN_MAPPING_JSON.write_text(json.dumps(mapping, indent=2))
    log(f"column mapping → {config.COLUMN_MAPPING_JSON.relative_to(config.ROOT)}")
    for canon, orig in mapping.items():
        if orig is None:
            log(f"  unmapped canonical column: {canon}", "WARN")

    df = pd.DataFrame()
    for canon, orig in mapping.items():
        df[canon] = raw[orig] if orig is not None else np.nan

    # type-cast
    df["cpt_code"] = df["cpt_code"].map(normalize_code)
    df["revenue_code"] = df["revenue_code"].map(normalize_code)
    df["charge_quantity"] = pd.to_numeric(df["charge_quantity"], errors="coerce").fillna(0)
    df["charge_amount"] = pd.to_numeric(df["charge_amount"], errors="coerce").fillna(0.0)
    if df["post_month"].notna().any():
        df["post_month"] = parse_post_month(df["post_month"])

    n_raw = len(df)

    # ── negatives: credits / rebills / reversals ──────────────────────────────
    neg = df[(df["charge_quantity"] < 0) | (df["charge_amount"] < 0)]
    n_neg = len(neg)
    net_qty = df["charge_quantity"].sum()
    net_amt = df["charge_amount"].sum()
    log(f"negatives: {n_neg:,} lines; netting preserved (net qty={net_qty:,.0f}, net $={net_amt:,.0f})")

    # ── outpatient filter ─────────────────────────────────────────────────────
    pt = df["patient_type"].astype(str).str.lower()
    is_op = pt.str.contains("out") | pt.str.startswith("o") | pt.isin(["op", "o", "outpatient"])
    is_ip = pt.str.contains("in") | pt.eq("ip") | pt.eq("i") | pt.eq("inpatient")
    op = df[is_op | (~is_ip & df["patient_type"].isna())].copy()
    if df["patient_type"].notna().any():
        op = df[is_op].copy()
    log(f"outpatient filter: {len(op):,} of {n_raw:,} rows retained")

    # surprising IP/OP split per code
    split_flags = []
    if df["patient_type"].notna().any():
        tot = df.groupby("cpt_code")["charge_quantity"].sum()
        opq = op.groupby("cpt_code")["charge_quantity"].sum()
        share = (opq / tot.replace(0, np.nan)).dropna()
        weird = share[(share > 0.05) & (share < 0.95)]
        split_flags = sorted(weird.index.tolist())

    # ── completion factor ─────────────────────────────────────────────────────
    incomplete_months = []
    if op["post_month"].notna().any():
        months = sorted(op["post_month"].dropna().unique())
        incomplete_months = [str(pd.Timestamp(m).date()) for m in months[-config.INCOMPLETE_TRAILING_MONTHS:]]
        op["is_incomplete_month"] = op["post_month"].isin(months[-config.INCOMPLETE_TRAILING_MONTHS:])
    else:
        op["is_incomplete_month"] = False

    write_parquet(op, config.BASE_PARQUET)
    _write_dq_report(op, df, n_raw, n_neg, net_qty, net_amt, split_flags, incomplete_months)
    return op


def _write_dq_report(op, df, n_raw, n_neg, net_qty, net_amt, split_flags, incomplete_months):
    systems = sorted(op["health_system"].dropna().unique().tolist())
    facilities = sorted(op["source_facility"].dropna().unique().tolist())
    months = sorted(str(pd.Timestamp(m).date()) for m in op["post_month"].dropna().unique()) if op["post_month"].notna().any() else []
    nulls = {c: int(op[c].isna().sum()) for c in op.columns}
    lines = [
        "# Data-Quality Report (Phase 1)\n",
        f"- **Raw rows:** {n_raw:,}",
        f"- **Outpatient analytical rows:** {len(op):,}",
        f"- **Health systems:** {len(systems)} — {', '.join(systems) if systems else 'n/a'}",
        f"- **Facilities:** {len(facilities)}",
        f"- **Date span:** {months[0] if months else 'n/a'} → {months[-1] if months else 'n/a'} ({len(months)} months)",
        f"- **Negative lines (credits/rebills/reversals):** {n_neg:,} — netted, not dropped. Net qty={net_qty:,.0f}, net $={net_amt:,.0f}",
        "",
        "## ⚠ Completion-factor warning",
        "Post date ≠ service date. The most recent months are systematically "
        f"incomplete and are **excluded from annualization**: {', '.join(incomplete_months) or 'n/a'}.",
        "",
        "## ⚠ Surprising IP/OP split (mapping flags)",
        f"Codes with a mixed IP/OP split worth reviewing: {', '.join(split_flags[:50]) or 'none detected'}"
        + (" …" if len(split_flags) > 50 else ""),
        "",
        "## Null counts by column",
        *[f"- `{c}`: {n:,}" for c, n in nulls.items()],
    ]
    (config.OUTPUT / "data_quality.md").write_text("\n".join(lines))
    log("wrote output/data_quality.md")


if __name__ == "__main__":
    main()
