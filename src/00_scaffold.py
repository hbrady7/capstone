"""
00_scaffold.py — Phase 0 sanity check.

Verifies the folder structure and environment, and reports which inputs are
present vs missing (without ever fabricating them).
"""
from __future__ import annotations
import importlib

import config
from utils import log, find_reference_file


def main() -> None:
    log("Phase 0 — scaffold / environment check")
    for d in (config.DATA, config.REFERENCE, config.BUILD, config.OUTPUT):
        d.mkdir(parents=True, exist_ok=True)
        log(f"  dir ok: {d.relative_to(config.ROOT)}")

    for mod in ("pandas", "numpy", "pyarrow", "openpyxl", "xlsxwriter"):
        try:
            m = importlib.import_module(mod)
            log(f"  pkg ok: {mod} {getattr(m, '__version__', '')}")
        except ImportError:
            log(f"  pkg MISSING: {mod} (pip install -r requirements.txt)", "WARN")

    log("Inputs:")
    for f in (config.CHARGES_CSV, config.CANDIDATES_CSV):
        log(f"  {'PRESENT' if f.exists() else 'MISSING'}: data/{f.name}",
            "INFO" if f.exists() else "WARN")
    for prefix in ("addendum_b", "ncci_aoc", "ncci_mue", "hcpcs_descriptors"):
        p = find_reference_file(prefix)
        log(f"  {'PRESENT' if p else 'MISSING'}: reference/{prefix}.*",
            "INFO" if p else "WARN")
    log("Phase 0 complete.")


if __name__ == "__main__":
    main()
