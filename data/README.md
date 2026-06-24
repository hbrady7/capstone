# `data/` — legacy (gitignored, unused in v2)

v2 has **no CSV file front door.** Charge data is entered interactively via
`python oro.py add` (paste an Excel matrix or a labeled block) and accumulates in
[`../store/`](../store/). This folder is retained, gitignored, only for
back-compatibility; nothing here is read by the engine.

See the top-level [`README.md`](../README.md) for the paste-driven model.
