"""
parse.py — forgiving parsers for pasted blocks.

Two shapes:
  • matrix  — codes down the first column, entities across the header row (an
              Excel pivot copy). Tab- or whitespace-delimited.
  • labeled — `key: value` lines, for one-offs, corrections, and reference facts.

The parser returns structure + anomalies; it never silently drops a token.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

from . import config
from .util import normalize_code, plausible_code, clean_number, normalize_entity

# meta keys recognized in a labeled paste (everything else is treated as an entity)
META_KEYS = {
    "code", "metric", "grain", "service_line", "sl", "dept", "department",
    # reference keys
    "ref", "addon", "add_on", "primary", "primary_codes", "type", "aoc_type",
    "status_indicator", "si", "apc", "rate", "payment_rate", "descriptor",
    "max_units", "mue", "external", "source",
}


@dataclass
class Parsed:
    format: str                       # "matrix" | "labeled"
    metric: str = "charge_quantity"
    grain: str = "system"
    service_line: str | None = None
    cells: dict = field(default_factory=dict)   # {code: {entity: {value,blank,raw}}}
    meta: dict = field(default_factory=dict)     # labeled meta keys (for add-ref)
    anomalies: list = field(default_factory=list)


# ── format detection ─────────────────────────────────────────────────────────
def detect_format(text: str) -> str:
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return "matrix"
    labeled_lines = sum(1 for l in lines if re.match(r"^\s*[A-Za-z_][\w ]*:\s*", l))
    # labeled if most lines are key:value AND a known meta key appears
    has_meta = any(re.match(r"^\s*(" + "|".join(META_KEYS) + r")\s*:", l, re.I) for l in lines)
    if has_meta and labeled_lines >= max(2, len(lines) // 2):
        return "labeled"
    return "matrix"


def _tokenize(line: str) -> list[str]:
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    return re.split(r"\s{1,}", line.strip())


# ── metric / grain inference ─────────────────────────────────────────────────
def infer_metric(raw_tokens: list[str], hint: str | None) -> str:
    if hint in config.METRICS:
        return hint
    blob = " ".join(raw_tokens)
    if "%" in blob:
        return "pct_volume"
    if "$" in blob:
        return "charge_amount"
    return "charge_quantity"


def infer_grain(entities: list[str], hint: str | None) -> str:
    if hint in config.GRAINS:
        return hint
    joined = " ".join(entities).lower()
    if "facility" in joined or "hosp" in joined or "site" in joined:
        return "facility"
    # system-like: short tokens, or "system X"
    if all(len(e) <= 10 for e in entities):
        return "system"
    return "facility"


# ── matrix parser ─────────────────────────────────────────────────────────────
def parse_matrix(text: str, metric_hint=None, grain_hint=None) -> Parsed:
    rows = [_tokenize(l) for l in text.splitlines() if l.strip()]
    p = Parsed(format="matrix")
    if len(rows) < 2:
        p.anomalies.append("matrix needs a header row and at least one data row")
        return p
    header, data = rows[0], rows[1:]
    n_values = max((len(r) - 1) for r in data) if data else 0
    if n_values <= 0:
        p.anomalies.append("no value columns detected")
        return p
    # align header to value columns (handle blank/label corner cell)
    if len(header) == n_values:
        entities = header
    elif len(header) == n_values + 1:
        entities = header[1:]                # drop corner/label cell
    else:
        entities = header[-n_values:]
        p.anomalies.append(f"header width {len(header)} ≠ value width {n_values}; "
                           f"aligned to the last {n_values} columns")
    entities = [normalize_entity(e) for e in entities]

    all_raw = []
    for r in data:
        code = normalize_code(r[0])
        if not code:
            continue
        if not plausible_code(code):
            p.anomalies.append(f"'{r[0]}' is not a plausible CPT/HCPCS code (kept, flagged)")
        vals = r[1:1 + n_values]
        vals += [""] * (n_values - len(vals))   # pad short rows → observed blanks
        cell_row = {}
        for ent, raw in zip(entities, vals):
            value, is_blank, is_bad = clean_number(raw)
            all_raw.append(raw)
            if is_bad:
                p.anomalies.append(f"{code}/{ent}: cannot parse '{raw}' (skipped this cell)")
                continue
            cell_row[ent] = {"value": value, "blank": is_blank, "raw": raw}
        p.cells[code] = cell_row

    p.metric = infer_metric(all_raw, metric_hint)
    p.grain = infer_grain(entities, grain_hint)
    return p


# ── labeled parser ─────────────────────────────────────────────────────────────
def parse_labeled(text: str, metric_hint=None, grain_hint=None) -> Parsed:
    meta, entities = {}, {}
    for line in text.splitlines():
        if not line.strip() or ":" not in line:
            continue
        # strip inline comments
        line = re.sub(r"\s+#.*$", "", line)
        key, val = line.split(":", 1)
        key, val = key.strip(), val.strip()
        if key.lower() in META_KEYS:
            meta[key.lower()] = val
        else:
            entities[normalize_entity(key)] = val

    p = Parsed(format="labeled", meta=meta)
    p.metric = metric_hint or meta.get("metric") or "charge_quantity"
    p.grain = grain_hint or meta.get("grain") or "system"
    p.service_line = meta.get("service_line") or meta.get("sl")

    code = normalize_code(meta.get("code", ""))
    if code and entities:
        if not plausible_code(code):
            p.anomalies.append(f"'{code}' is not a plausible CPT/HCPCS code (kept, flagged)")
        row = {}
        for ent, raw in entities.items():
            value, is_blank, is_bad = clean_number(raw)
            if is_bad:
                p.anomalies.append(f"{code}/{ent}: cannot parse '{raw}' (skipped)")
                continue
            row[ent] = {"value": value, "blank": is_blank, "raw": raw}
        p.cells[code] = row
    return p


def parse_block(text: str, metric_hint=None, grain_hint=None) -> Parsed:
    if detect_format(text) == "labeled":
        return parse_labeled(text, metric_hint, grain_hint)
    return parse_matrix(text, metric_hint, grain_hint)
