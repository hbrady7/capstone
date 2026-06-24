# `reference/` — CMS ground-truth (gitignored)

The payability spine. Every reimbursement **fact** the engine emits is grounded
here and tagged with its source. **Nothing in this folder except this README is
committed.**

## Two ways to ground a fact

1. **`add-ref` (primary).** Transcribe a real row by hand in the REPL:
   ```
   ref: addendum_b
   code: 96361
   status_indicator: S
   apc: 5694
   rate: 28.34
   ```
   ```
   ref: ncci_aoc
   addon: 96361
   primary: 96360
   type: 1
   ```
   Stored with provenance `addendum_b (manual, <date>)`.

2. **`import-refs` (files).** Drop simple CSVs here and run `python oro.py import-refs`:
   | file (prefix) | columns it reads | source |
   |---|---|---|
   | `addendum_b.csv` | `code, si, rate[, apc, descriptor]` | CMS Addendum B (latest quarter) |
   | `ncci_aoc.csv` | `addon, primary[, type]` | CMS NCCI Add-On Code Edits |
   | `ncci_mue.csv` | `code, max_units` | CMS NCCI MUE (outpatient hospital) |
   Stored with provenance `addendum_b (file, <date>)`.

## AMA / licensed CPT descriptors
Full CPT Level I long descriptors require an AMA-licensed file — it is `.gitignore`d
and **must never be committed**. Without it, rely on the Addendum B short
descriptor and note the limitation.

## If a fact is missing
The engine still runs; that fact is `UNKNOWN` / `MISSING` and `needs_verification`,
and `next` recommends transcribing it. The reasoning layer never fills it.
