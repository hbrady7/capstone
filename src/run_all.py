"""
run_all.py — orchestrate every phase in order.

Each stage is best-effort: a missing input logs precisely what is missing and the
pipeline continues with everything not blocked by it. Run:

    python src/run_all.py
"""
from __future__ import annotations
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from utils import log  # noqa: E402

STAGES = [
    ("00_scaffold", "Phase 0 — scaffold"),
    ("10_load_reference", "Phase 1 — reference"),
    ("20_load_charges", "Phase 1 — charges"),
    ("30_service_lines", "Phase 2 — service lines"),
    ("40_denominators", "Phase 3 — denominators"),
    ("50_signals", "Phase 4 — signals"),
    ("60_analyze", "Phase 5 — reasoning"),
    ("70_qa", "Phase 6 — QA"),
    ("80_deliverables", "Phase 6 — deliverables"),
]


def main() -> None:
    log("=" * 64)
    log("ORO Opportunity Engine — full pipeline")
    log("=" * 64)
    for mod_name, title in STAGES:
        log(f"\n>>> {title}")
        try:
            mod = importlib.import_module(mod_name)
            mod.main()
        except Exception as e:  # noqa: BLE001  — keep the pipeline going
            log(f"stage {mod_name} raised: {e!r} — continuing", "ERROR")
    log("\nPipeline finished. See output/ for deliverables and reports.")


if __name__ == "__main__":
    main()
