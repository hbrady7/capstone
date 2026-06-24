"""
store.py — the persistent, human-readable JSON store (gitignored).

Single source of truth across sessions, keyed by (code, metric, grain, entity).
Merge logic: re-entering a value OVERWRITES (newest wins); a new metric/entity
ADDS; nothing duplicates. Tracks observed-vs-unobserved explicitly: an entity is
"observed" for a code/metric only if it was actually entered (a blank cell in a
matrix paste is an observed zero; an entity simply not in the paste is unobserved
and is never stored as a zero).
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field

from . import config
from .util import now_ts, normalize_code


@dataclass
class Store:
    data: dict = field(default_factory=dict)

    # ── load / save ──────────────────────────────────────────────────────────
    @classmethod
    def load(cls) -> "Store":
        if config.STORE_JSON.exists():
            return cls(json.loads(config.STORE_JSON.read_text()))
        s = cls({
            "version": 2, "created": now_ts(), "updated": now_ts(),
            "charges": {}, "references": {}, "service_lines": {}, "entry_log": [],
        })
        s.save()
        return s

    def save(self) -> None:
        self.data["updated"] = now_ts()
        config.STORE_JSON.write_text(json.dumps(self.data, indent=2, sort_keys=False))

    # ── mutation ─────────────────────────────────────────────────────────────
    def set_charge(self, code, metric, grain, entity, value, observed=True,
                   raw=None, blank=False) -> str:
        """Set one (code, metric, grain, entity) cell. Returns 'added' | 'updated'."""
        code = normalize_code(code)
        ch = self.data.setdefault("charges", {})
        c = ch.setdefault(code, {}).setdefault(metric, {}).setdefault(grain, {})
        action = "updated" if entity in c else "added"
        c[entity] = {"value": value, "observed": observed,
                     "raw": raw, "blank": blank, "ts": now_ts()}
        return action

    def set_reference(self, code, ref_kind, fields: dict, source: str) -> str:
        code = normalize_code(code)
        refs = self.data.setdefault("references", {}).setdefault(code, {})
        action = "updated" if ref_kind in refs else "added"
        refs[ref_kind] = {**fields, "source": source, "ts": now_ts()}
        return action

    def set_service_line(self, code, service_line, explicit=False) -> None:
        code = normalize_code(code)
        sl = self.data.setdefault("service_lines", {})
        # explicit entry always wins; don't overwrite an explicit tag with a guess
        existing = sl.get(code)
        if explicit or not existing or isinstance(existing, str):
            sl[code] = service_line

    def log_entry(self, command, summary) -> None:
        self.data.setdefault("entry_log", []).append(
            {"ts": now_ts(), "command": command, "summary": summary})

    # ── queries ──────────────────────────────────────────────────────────────
    def codes(self) -> list[str]:
        return sorted(self.data.get("charges", {}).keys())

    def metrics_for(self, code) -> list[str]:
        return sorted(self.data.get("charges", {}).get(normalize_code(code), {}).keys())

    def cells(self, code, metric, grain=None) -> dict:
        """Return {entity: cell} for a code/metric. If grain is None, pick the
        grain that has data (prefer 'system')."""
        code = normalize_code(code)
        m = self.data.get("charges", {}).get(code, {}).get(metric, {})
        if grain:
            return m.get(grain, {})
        for g in ("system", "facility"):
            if m.get(g):
                return m[g]
        return {}

    def grain_for(self, code, metric) -> str | None:
        code = normalize_code(code)
        m = self.data.get("charges", {}).get(code, {}).get(metric, {})
        for g in ("system", "facility"):
            if m.get(g):
                return g
        return None

    def value(self, code, metric, entity, grain=None):
        cell = self.cells(code, metric, grain).get(entity)
        return cell["value"] if cell else None

    def observed_entities(self, code, metric, grain=None) -> set[str]:
        return {e for e, c in self.cells(code, metric, grain).items() if c.get("observed")}

    def all_entities(self, grain="system", metric=None) -> set[str]:
        """Union of every entity entered for any code (the 'universe')."""
        out = set()
        for code, ms in self.data.get("charges", {}).items():
            for mname, gs in ms.items():
                if metric and mname != metric:
                    continue
                out |= set(gs.get(grain, {}).keys())
        return out

    def reference_for(self, code) -> dict:
        return self.data.get("references", {}).get(normalize_code(code), {})

    def service_line(self, code) -> str | None:
        return self.data.get("service_lines", {}).get(normalize_code(code))

    def is_empty(self) -> bool:
        return not self.data.get("charges")
