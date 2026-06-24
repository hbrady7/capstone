# ORO Opportunity Engine v2

An **interactive, paste-driven research engine** that identifies new outpatient
**ARR (annual recurring revenue)** implementation opportunities for a healthcare
RCM capstone, across four service lines — **Emergency Department, Observation,
Women's Health, and Oncology** — from charge-level data **you type or paste in
small pieces**, with **every reimbursement fact grounded in CMS sources.**

> **Cardinal rule:** *Facts come from sources. Judgment comes from the model.*
> Status indicators, payment rates, descriptors, add-on→primary relationships, and
> max units enter the engine in exactly two ways: a loaded reference file, or
> manual transcription via `add-ref`. Either way the fact is stored with explicit
> provenance (e.g. `addendum_b (manual, 2026-06-23)`). The reasoning layer may
> interpret a grounded fact but never supplies one. A missing fact is `UNKNOWN`,
> never a guess.

---

## The interactive model

There is no client CSV on disk. You paste data — usually a block copied straight
out of an Excel pivot — across many short sessions. The engine accumulates it into
a persistent local store, runs the same grounded analysis on whatever's entered so
far, and **tells you the single highest-value thing to paste next.**

```bash
python oro.py                 # interactive REPL
python oro.py status          # the dashboard
python oro.py next            # what to paste next, ranked by impact
pbpaste | python oro.py add   # pipe a copied Excel block straight in (macOS)
```

### Commands

| command | purpose |
|---|---|
| `add` | paste a block of charge data (matrix or labeled); auto-detect, parse, merge, flag anomalies |
| `add-ref` | paste reference facts transcribed from a real source (Addendum B / NCCI / MUE) |
| `status` | dashboard — codes held, systems per code, refs present, what blocks each analysis |
| `next` | the top 1–3 highest-impact pastes, each with its reason and the analysis it unlocks |
| `analyze` | ground facts + compute both signals + write strict-JSON records; print a ranked summary |
| `build` | QA audit + generate the xlsx workpaper, 4 research workpapers, and the deck outline |
| `reason` | *(needs `ANTHROPIC_API_KEY` in `.env`)* fill judgment prose on top of grounded facts |

### Paste formats

**Matrix** (Excel-native — codes down, entities across):

```
        SystemA   SystemB   SystemC   SystemD   SystemE   SystemF
96360   5,200     4,800     0         3,100     2,900     4,100
96361   2,600     2,400     0         24        18        2,050
```

**Labeled** (one-offs, corrections, and references):

```
code: 96361
metric: charge_quantity
A: 2600
B: 2400
```
```
ref: addendum_b
code: 96361
status_indicator: S
rate: 28.34
```

`—`, `n/a`, and blanks are **observed zeros** (a real absence — the adoption
signal). Entities simply *not in a paste* are **unobserved** and are never stored
as zero. `$`, commas, and `%` are stripped; negatives are netted and flagged;
`SystemA` and `A` are unified.

---

## The two signals

- **Signal A — adoption gap.** A code observed at volume in some systems and
  observed-zero in others, **only where the service-mix flag confirms the system
  performs the family** (a sibling code is billed there). Presence floor applied.
- **Signal B — family-imbalance gap.** For an add-on, the add-on:primary ratio per
  system vs the pooled 75th-percentile benchmark; flag systems where the **primary
  is present** but the ratio is materially below benchmark. Partner relationships
  come **only** from the NCCI add-on file.

Each code also gets a **quantified signal strength (0–100)**, **coefficient of
variation** (structural-leakage indicator), **portability** (X of N systems),
**evidence-sufficiency (0–100)** (how much we actually know — separate from
confidence), an **indicative sizing band** (low/expected/high), and a
**three-lights** status (data-pattern / payability / external-corroboration).

---

## Confidentiality

`store/`, `data/`, `reference/`, `build/`, and `output/` are **gitignored**. Only
code, `METHODOLOGY.md`, `ASSUMPTIONS.md`, and `README.md` are committed — never the
store, never raw aggregates, never licensed CMS/AMA files. The reasoning layer
operates on code-level aggregates only and never leaves this environment.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python oro.py            # start pasting
```

See [`METHODOLOGY.md`](METHODOLOGY.md) (the repeatable method) and
[`ASSUMPTIONS.md`](ASSUMPTIONS.md) (every threshold and limitation).
