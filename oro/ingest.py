"""
ingest.py — the `add` and `add-ref` commands: parse → flag → merge into the store.
"""
from __future__ import annotations

from . import config
from .parse import parse_block, parse_labeled
from .store import Store
from .util import (log, today, normalize_code, bold, green, yellow, dim, cyan)


# ── add: charge data ──────────────────────────────────────────────────────────
def cmd_add(store: Store, text: str, flags: dict | None = None) -> None:
    flags = flags or {}
    if not text.strip():
        log("nothing pasted — aborting add.", "WARN")
        return
    p = parse_block(text, metric_hint=flags.get("metric"), grain_hint=flags.get("grain"))
    if flags.get("service_line") or flags.get("sl"):
        p.service_line = flags.get("service_line") or flags.get("sl")
    if not p.cells:
        log("could not extract any code rows from that block.", "WARN")
        for a in p.anomalies:
            log("  " + a, "WARN")
        return

    print()
    print(bold(f"add → metric={cyan(p.metric)}  grain={cyan(p.grain)}"
               + (f"  service_line={cyan(p.service_line)}" if p.service_line else "")))
    if not flags.get("metric"):
        print(dim(f"  (metric inferred — re-run with --metric=<{'/'.join(config.METRICS)}> to override)"))

    # cross-code anomaly: unit-family mixing
    drug = [c for c in p.cells if config.is_drug_code(c)]
    nondrug = [c for c in p.cells if not config.is_drug_code(c)]
    if drug and nondrug:
        p.anomalies.append(f"paste mixes drug/J-codes ({', '.join(drug)}) with "
                           f"time/occurrence codes ({', '.join(nondrug)}); they will "
                           f"never be ratioed together (unit-family guard).")

    added = updated = obs_zeros = neg = 0
    pct_sanity = []
    for code, row in p.cells.items():
        # percentage sanity check
        if p.metric == "charge_quantity":
            vals = [c["value"] for c in row.values() if not c["blank"]]
            if vals and all(0 <= v <= 100 for v in vals) and 95 <= sum(vals) <= 105:
                pct_sanity.append(code)
        for ent, cell in row.items():
            v = cell["value"]
            if v is not None and v < 0:
                neg += 1
                p.anomalies.append(f"{code}/{ent}: negative value {v} (credit/rebill) — "
                                   f"stored as net, flagged.")
            if cell["blank"]:
                obs_zeros += 1
            action = store.set_charge(code, p.metric, p.grain, ent, v,
                                      observed=True, raw=cell["raw"], blank=cell["blank"])
            added += action == "added"
            updated += action == "updated"
        # service-line tagging
        sl = _resolve_service_line(p.service_line, code)
        if sl:
            store.set_service_line(code, sl, explicit=bool(p.service_line))

    for code in pct_sanity:
        p.anomalies.append(f"{code}: values look like percentages but metric is "
                           f"charge_quantity — re-add with --metric=pct_volume if so.")

    store.log_entry("add", f"{p.metric}/{p.grain}: {len(p.cells)} codes, "
                           f"+{added} new / {updated} updated cells")
    store.save()

    # report
    print(f"  codes: {bold(str(len(p.cells)))} ({', '.join(cyan(c) for c in list(p.cells)[:12])}"
          + (" …" if len(p.cells) > 12 else "") + ")")
    print(f"  cells: {green(f'+{added} new')}, {updated} updated, "
          f"{obs_zeros} observed-zeros, {neg} negatives")
    if p.anomalies:
        print(yellow(f"  flags ({len(p.anomalies)}):"))
        for a in p.anomalies:
            print(yellow(f"    • {a}"))
    print(dim("  → run 'status' to see the dashboard, or 'next' for what to paste next."))
    print()


def _resolve_service_line(explicit: str | None, code: str) -> str | None:
    if explicit:
        e = explicit.strip().lower()
        for sl, kws in config.SERVICE_LINE_KEYWORDS.items():
            if e == sl.lower() or any(k == e or k in e for k in kws):
                return sl
        return explicit  # keep raw if unrecognized
    return config.SERVICE_LINE_CODE_HINTS.get(normalize_code(code))


# ── add-ref: reference facts (manual transcription) ───────────────────────────
def cmd_add_ref(store: Store, text: str) -> None:
    if not text.strip():
        log("nothing pasted — aborting add-ref.", "WARN")
        return
    p = parse_labeled(text)
    kind = (p.meta.get("ref") or "").strip().lower()
    if not kind:
        log("add-ref needs a 'ref:' line (addendum_b | ncci_aoc | ncci_mue | external).", "WARN")
        return
    src = f"{kind} (manual, {today()})"

    if kind == "addendum_b":
        code = normalize_code(p.meta.get("code", ""))
        if not code:
            log("addendum_b ref needs 'code:'.", "WARN"); return
        si = (p.meta.get("status_indicator") or p.meta.get("si") or "").strip().upper() or None
        rate = p.meta.get("rate") or p.meta.get("payment_rate")
        try:
            rate = float(str(rate).replace("$", "").replace(",", "")) if rate is not None else None
        except ValueError:
            rate = None
        fields = {"status_indicator": si, "apc": p.meta.get("apc"),
                  "rate": rate, "descriptor": p.meta.get("descriptor")}
        action = store.set_reference(code, "addendum_b", fields, src)
        _report_ref(code, "addendum_b", action,
                    f"SI={si} rate={rate} apc={p.meta.get('apc')}")

    elif kind in ("ncci_aoc", "aoc"):
        addon = normalize_code(p.meta.get("addon") or p.meta.get("add_on") or p.meta.get("code", ""))
        primary = p.meta.get("primary") or p.meta.get("primary_codes") or ""
        primaries = [normalize_code(x) for x in str(primary).replace(";", ",").split(",") if x.strip()]
        if not addon or not primaries:
            log("ncci_aoc ref needs 'addon:' and 'primary:'.", "WARN"); return
        fields = {"is_addon": True, "primary_codes": primaries,
                  "aoc_type": p.meta.get("type") or p.meta.get("aoc_type")}
        action = store.set_reference(addon, "ncci_aoc", fields, src)
        _report_ref(addon, "ncci_aoc", action, f"add-on of {', '.join(primaries)}")

    elif kind in ("ncci_mue", "mue"):
        code = normalize_code(p.meta.get("code", ""))
        mue = p.meta.get("max_units") or p.meta.get("mue")
        try:
            mue = int(float(mue)) if mue is not None else None
        except ValueError:
            mue = None
        if not code or mue is None:
            log("ncci_mue ref needs 'code:' and 'max_units:'.", "WARN"); return
        action = store.set_reference(code, "ncci_mue", {"max_units": mue}, src)
        _report_ref(code, "ncci_mue", action, f"max_units={mue}")

    elif kind in ("external", "oig", "cert"):
        code = normalize_code(p.meta.get("code", ""))
        note = p.meta.get("external") or p.meta.get("source") or p.meta.get("descriptor") or "mentioned"
        if not code:
            log("external ref needs 'code:'.", "WARN"); return
        action = store.set_reference(code, "external", {"note": note}, src)
        _report_ref(code, "external", action, note)
    else:
        log(f"unknown ref kind '{kind}'.", "WARN"); return

    store.log_entry("add-ref", f"{kind} for {p.meta.get('code') or p.meta.get('addon')}")
    store.save()
    if p.anomalies:
        for a in p.anomalies:
            log("  " + a, "WARN")


def _report_ref(code, kind, action, detail):
    print(f"  {green('✓')} {kind} for {cyan(code)} {dim('(' + action + ')')}: {detail}  "
          f"{dim('[manual, ' + today() + ']')}")


# ── import-refs: load simple CSVs dropped in reference/ (optional file path) ───
def cmd_import_refs(store: Store) -> None:
    """Merge simple reference CSVs from reference/ into the store, if present.
    Recognized (by filename prefix): addendum_b.csv (code,si,rate[,apc,descriptor]),
    ncci_aoc.csv (addon,primary[,type]), ncci_mue.csv (code,max_units). add-ref
    remains the primary grounding path; this just prefers files when they exist."""
    import csv as _csv
    if not config.REFERENCE.exists():
        log("no reference/ directory — nothing to import (use add-ref to transcribe).", "WARN")
        return
    found = 0

    def _cols(row):
        return {k.strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}

    for f in sorted(config.REFERENCE.glob("*")):
        name = f.name.lower()
        if f.suffix.lower() not in (".csv", ".tsv", ".txt"):
            continue
        src = f"{'addendum_b' if name.startswith('addendum_b') else 'ncci_aoc' if name.startswith('ncci_aoc') else 'ncci_mue' if name.startswith('ncci_mue') else 'external'} (file, {today()})"
        try:
            rows = list(_csv.DictReader(open(f, newline="")))
        except OSError:
            continue
        if name.startswith("addendum_b"):
            for r in rows:
                c = _cols(r)
                code = normalize_code(c.get("code") or c.get("hcpcs") or c.get("cpt", ""))
                if not code:
                    continue
                rate = c.get("rate") or c.get("payment_rate")
                try:
                    rate = float(str(rate).replace("$", "").replace(",", "")) if rate else None
                except ValueError:
                    rate = None
                store.set_reference(code, "addendum_b", {
                    "status_indicator": (c.get("si") or c.get("status_indicator") or "").upper() or None,
                    "apc": c.get("apc"), "rate": rate, "descriptor": c.get("descriptor")}, src)
                found += 1
        elif name.startswith("ncci_aoc"):
            for r in rows:
                c = _cols(r)
                addon = normalize_code(c.get("addon") or c.get("add_on_code") or c.get("code", ""))
                prim = [normalize_code(x) for x in str(c.get("primary") or c.get("primary_code", "")).replace(";", ",").split(",") if x.strip()]
                if addon and prim:
                    store.set_reference(addon, "ncci_aoc", {"is_addon": True,
                                        "primary_codes": prim, "aoc_type": c.get("type")}, src)
                    found += 1
        elif name.startswith("ncci_mue"):
            for r in rows:
                c = _cols(r)
                code = normalize_code(c.get("code") or c.get("hcpcs", ""))
                mue = c.get("max_units") or c.get("mue")
                try:
                    mue = int(float(mue)) if mue else None
                except ValueError:
                    mue = None
                if code and mue is not None:
                    store.set_reference(code, "ncci_mue", {"max_units": mue}, src)
                    found += 1
    if found:
        store.log_entry("import-refs", f"{found} reference rows from reference/")
        store.save()
        log(f"imported {found} reference facts from reference/ (source tagged '(file, …)')", "OK")
    else:
        log("no recognizable reference CSVs found in reference/.", "WARN")
