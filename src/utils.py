"""
utils.py — shared helpers: logging, missing-input handling, reference file IO.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

import config


def log(msg: str, level: str = "INFO") -> None:
    print(f"[{level:5}] {msg}", file=sys.stderr if level in ("WARN", "ERROR") else sys.stdout)


def missing(what: str, where_to_get: str) -> None:
    """Log a missing input precisely, per the spec's missing-file protocol."""
    log(f"MISSING INPUT: {what}", "WARN")
    log(f"   → obtain from: {where_to_get}", "WARN")


def normalize_code(code) -> str:
    """Canonical code form: uppercase, stripped, no trailing .0 from float casts."""
    if code is None:
        return ""
    s = str(code).strip().upper()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def find_reference_file(prefix: str) -> Path | None:
    """Return the first file in reference/ whose name starts with prefix."""
    if not config.REFERENCE.exists():
        return None
    for ext in config.REFERENCE_EXTS:
        for p in sorted(config.REFERENCE.glob(f"{prefix}*{ext}")):
            return p
    # also tolerate exact-prefix with any extension
    for p in sorted(config.REFERENCE.glob(f"{prefix}*")):
        if p.suffix.lower() in config.REFERENCE_EXTS:
            return p
    return None


def read_tabular(path: Path) -> pd.DataFrame:
    """Read csv/tsv/xls/xlsx into a DataFrame with string-safe defaults."""
    suf = path.suffix.lower()
    if suf in (".xlsx", ".xls"):
        return pd.read_excel(path, dtype=str)
    sep = "\t" if suf in (".tsv", ".txt") else ","
    return pd.read_csv(path, sep=sep, dtype=str, engine="python", on_bad_lines="skip")


def lc_cols(df: pd.DataFrame) -> dict:
    """Map lowercased/stripped column name -> original column name."""
    return {str(c).strip().lower(): c for c in df.columns}


def write_parquet(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    log(f"wrote {path.relative_to(config.ROOT)}  ({len(df):,} rows)")


def read_parquet_if_exists(path: Path) -> pd.DataFrame | None:
    if path.exists():
        return pd.read_parquet(path)
    return None
