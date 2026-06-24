"""
serviceline.py — service-line resolution and service-mix inference.

Service line is resolved as: explicit entry (from `add`/`add-ref`) > code hint
(config.SERVICE_LINE_CODE_HINTS) > UNSPECIFIED. Service-mix for Signal A is
inferred from siblings: a system "performs the family" if any sibling code (same
service line) is billed above the presence floor in that system. The code's
absence is only an adoption opportunity where the mix is present.
"""
from __future__ import annotations

from . import config
from .store import Store
from .util import normalize_code


def service_line_of(store: Store, code: str) -> str:
    code = normalize_code(code)
    explicit = store.service_line(code)
    if explicit:
        return explicit
    return config.SERVICE_LINE_CODE_HINTS.get(code, "UNSPECIFIED")


def codes_by_service_line(store: Store) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for code in store.codes():
        out.setdefault(service_line_of(store, code), []).append(code)
    return out


def siblings(store: Store, code: str) -> list[str]:
    """Other entered codes sharing this code's (specified) service line."""
    code = normalize_code(code)
    sl = service_line_of(store, code)
    if sl == "UNSPECIFIED":
        return []
    return [c for c in store.codes()
            if c != code and service_line_of(store, c) == sl]


def service_mix_present(store: Store, code: str, entity: str,
                        metric: str = "charge_quantity") -> bool | None:
    """Does this system perform the family? True if a sibling is billed above the
    presence floor in `entity`. Returns None if no siblings are known (cannot
    establish mix — `next` will recommend entering one)."""
    sibs = siblings(store, code)
    if not sibs:
        return None
    for s in sibs:
        v = store.value(s, metric, entity)
        if v is not None and v >= config.PRESENCE_FLOOR:
            return True
    return False


def service_mix_coverage(store: Store, service_line: str,
                         metric: str = "charge_quantity") -> dict[str, bool]:
    """Per system: is the service line performed there (any member above floor)?"""
    members = codes_by_service_line(store).get(service_line, [])
    universe = sorted(store.all_entities("system", metric))
    cov = {}
    for ent in universe:
        cov[ent] = any((store.value(m, metric, ent) or 0) >= config.PRESENCE_FLOOR
                       for m in members)
    return cov
