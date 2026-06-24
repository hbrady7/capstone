# `store/` — the persistent paste-driven store (gitignored)

`oro_store.json` is the single source of truth across sessions. It accumulates
everything you paste via `add` (charge metrics) and `add-ref` (reference facts),
keyed by `(code, metric, grain, entity)`. It is **human-readable** — open it and
inspect it any time.

**Nothing in this folder except this README is committed.** The store may contain
confidential client charge aggregates; keep it local.

Key properties:
- **Idempotent merge:** re-entering a value overwrites (newest wins); new metrics
  or entities add; nothing duplicates.
- **Observed vs unobserved:** a blank/`—`/`n/a` cell in a matrix paste is an
  *observed zero* (a real absence — the adoption signal). An entity simply not in
  a paste is *unobserved* and is never stored as a zero. The two are tracked
  separately and never conflated.
- **Provenance on every reference fact:** e.g. `addendum_b (manual, 2026-06-23)`.

Delete `oro_store.json` to start over.
