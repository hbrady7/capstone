"""
10_load_reference.py — Phase 1 (reference): build the unified code lookup.

Loads every present file in reference/ and normalizes to reference_table.parquet,
keyed by code, with a *_source column for EVERY fact. Missing files leave their
facts as MISSING_REFERENCE. No reimbursement fact is ever inferred here — this
module only reads and maps columns.
"""
from __future__ import annotations
import pandas as pd

import config
from utils import log, missing, normalize_code, find_reference_file, read_tabular, lc_cols, write_parquet


def _col(df: pd.DataFrame, *candidates) -> str | None:
    cols = lc_cols(df)
    for cand in candidates:
        if cand in cols:
            return cols[cand]
    # fuzzy contains
    for cand in candidates:
        for lc, orig in cols.items():
            if cand in lc:
                return orig
    return None


def load_addendum_b() -> pd.DataFrame:
    p = find_reference_file(config.REFERENCE_PREFIXES["addendum_b"])
    if not p:
        missing("OPPS Addendum B (status indicator, APC, payment rate, descriptor)",
                "CMS 'Addendum A and Addendum B Updates', most recent quarter")
        return pd.DataFrame(columns=["code", "descriptor", "status_indicator", "apc", "payment_rate"])
    df = read_tabular(p)
    code = _col(df, "hcpcs", "hcpcs_code", "cpt", "code")
    si = _col(df, "si", "status_indicator", "status indicator", "ind")
    apc = _col(df, "apc")
    rate = _col(df, "payment_rate", "payment rate", "national_payment_rate", "rate", "payment")
    desc = _col(df, "short_descriptor", "short descriptor", "descriptor", "description")
    out = pd.DataFrame({
        "code": df[code].map(normalize_code) if code else "",
        "descriptor": df[desc] if desc else None,
        "status_indicator": df[si].str.strip() if si else None,
        "apc": df[apc] if apc else None,
        "payment_rate": pd.to_numeric(df[rate], errors="coerce") if rate else None,
    })
    out = out[out["code"] != ""].drop_duplicates("code")
    log(f"addendum_b: {len(out):,} codes from {p.name}")
    return out


def load_ncci_aoc() -> pd.DataFrame:
    p = find_reference_file(config.REFERENCE_PREFIXES["ncci_aoc"])
    if not p:
        missing("NCCI Add-On Code edits (add-on → primary map — Signal B spine)",
                "CMS NCCI Add-On Code Edits")
        return pd.DataFrame(columns=["code", "is_addon", "primary_codes", "aoc_type"])
    df = read_tabular(p)
    addon = _col(df, "add_on_code", "addon_code", "add-on code", "addon", "aoc", "code")
    primary = _col(df, "primary_code", "primary", "primary code")
    aoc_type = _col(df, "aoc_type", "type", "edit_type", "aoc type")
    if not addon:
        log("ncci_aoc: could not identify add-on code column", "WARN")
        return pd.DataFrame(columns=["code", "is_addon", "primary_codes", "aoc_type"])
    tmp = pd.DataFrame({
        "code": df[addon].map(normalize_code),
        "primary": df[primary].map(normalize_code) if primary else "",
        "aoc_type": df[aoc_type] if aoc_type else None,
    })
    tmp = tmp[tmp["code"] != ""]
    grouped = (tmp.groupby("code")
               .agg(primary_codes=("primary", lambda s: sorted({x for x in s if x})),
                    aoc_type=("aoc_type", "first"))
               .reset_index())
    grouped["is_addon"] = True
    log(f"ncci_aoc: {len(grouped):,} add-on codes from {p.name}")
    return grouped[["code", "is_addon", "primary_codes", "aoc_type"]]


def load_ncci_mue() -> pd.DataFrame:
    p = find_reference_file(config.REFERENCE_PREFIXES["ncci_mue"])
    if not p:
        missing("NCCI MUE outpatient-hospital file (max units/day)", "CMS NCCI MUE")
        return pd.DataFrame(columns=["code", "mue_max_units"])
    df = read_tabular(p)
    code = _col(df, "hcpcs", "cpt", "code", "hcpcs/cpt")
    mue = _col(df, "mue", "mue_value", "max_units", "mue value", "units")
    out = pd.DataFrame({
        "code": df[code].map(normalize_code) if code else "",
        "mue_max_units": pd.to_numeric(df[mue], errors="coerce") if mue else None,
    })
    out = out[out["code"] != ""].drop_duplicates("code")
    log(f"ncci_mue: {len(out):,} codes from {p.name}")
    return out


def load_hcpcs_descriptors() -> pd.DataFrame:
    p = find_reference_file(config.REFERENCE_PREFIXES["hcpcs_descriptors"])
    if not p:
        missing("HCPCS Level II descriptors", "CMS HCPCS quarterly / annual file")
        return pd.DataFrame(columns=["code", "hcpcs_descriptor"])
    df = read_tabular(p)
    code = _col(df, "hcpcs", "code", "hcpcs_code")
    desc = _col(df, "long_description", "long descriptor", "description", "descriptor")
    out = pd.DataFrame({
        "code": df[code].map(normalize_code) if code else "",
        "hcpcs_descriptor": df[desc] if desc else None,
    })
    out = out[out["code"] != ""].drop_duplicates("code")
    log(f"hcpcs_descriptors: {len(out):,} codes from {p.name}")
    return out


def main() -> pd.DataFrame:
    log("Phase 1 (reference) — building unified code lookup")
    ab = load_addendum_b()
    aoc = load_ncci_aoc()
    mue = load_ncci_mue()
    hc = load_hcpcs_descriptors()

    all_codes = set()
    for d in (ab, aoc, mue, hc):
        all_codes |= set(d["code"]) if "code" in d else set()
    ref = pd.DataFrame({"code": pd.Series(sorted(c for c in all_codes if c), dtype="object")})

    if ref.empty:
        # nothing loaded — write an empty, correctly-typed table and stop here
        for col in ("descriptor", "status_indicator", "apc", "payment_rate", "is_addon",
                    "primary_codes", "aoc_type", "mue_max_units", "hcpcs_descriptor"):
            ref[col] = pd.Series(dtype="object")
        for col in ("descriptor", "status_indicator", "payment_rate", "is_addon",
                    "primary_codes", "mue_max_units"):
            ref[f"{col}_source"] = "MISSING_REFERENCE"
        write_parquet(ref, config.REFERENCE_PARQUET)
        log("reference_table: 0 codes; sources present: NONE", "WARN")
        return ref

    ref = (ref.merge(ab, on="code", how="left")
              .merge(aoc, on="code", how="left")
              .merge(mue, on="code", how="left")
              .merge(hc, on="code", how="left"))

    # source tags — per fact, the cardinal no-fabrication contract
    ref["descriptor_source"] = ref["descriptor"].notna().map({True: "addendum_b", False: "MISSING_REFERENCE"})
    # prefer hcpcs long descriptor when addendum short is absent
    ref.loc[ref["descriptor"].isna() & ref["hcpcs_descriptor"].notna(), "descriptor"] = \
        ref.loc[ref["descriptor"].isna() & ref["hcpcs_descriptor"].notna(), "hcpcs_descriptor"]
    ref.loc[ref["descriptor_source"].eq("MISSING_REFERENCE") & ref["hcpcs_descriptor"].notna(), "descriptor_source"] = "hcpcs_descriptors"

    ref["status_indicator_source"] = ref["status_indicator"].notna().map({True: "addendum_b", False: "MISSING_REFERENCE"})
    ref["payment_rate_source"] = ref["payment_rate"].notna().map({True: "addendum_b", False: "MISSING_REFERENCE"})
    ref["is_addon"] = ref["is_addon"].fillna(False)
    ref["is_addon_source"] = ref["is_addon"].map(lambda v: "ncci_aoc" if not aoc.empty else "MISSING_REFERENCE")
    ref["primary_codes_source"] = ref["primary_codes"].map(lambda v: "ncci_aoc" if isinstance(v, (list, tuple)) and len(v) else "MISSING_REFERENCE")
    ref["mue_max_units_source"] = ref["mue_max_units"].notna().map({True: "ncci_mue", False: "MISSING_REFERENCE"})

    write_parquet(ref, config.REFERENCE_PARQUET)
    present = [n for n, d in (("addendum_b", ab), ("ncci_aoc", aoc),
                              ("ncci_mue", mue), ("hcpcs_descriptors", hc)) if not d.empty]
    log(f"reference_table: {len(ref):,} codes; sources present: {present or 'NONE'}")
    return ref


if __name__ == "__main__":
    main()
