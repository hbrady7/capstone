"""
cli.py — command dispatch + REPL for `python oro.py`.

Commands: add, add-ref, status, next, analyze, build, reason, help, quit.
Every command operates on the persistent store and is safe to run repeatedly.
"""
from __future__ import annotations
import sys

from .util import bold, dim, cyan, yellow, log
from .store import Store

HELP = f"""{bold('ORO Opportunity Engine v2')} — interactive commands

  {cyan('add')}        paste a block of charge data (matrix or labeled); merges into the store
  {cyan('add-ref')}    paste reference facts transcribed from a real source (Addendum B / NCCI / MUE)
  {cyan('import-refs')} merge simple reference CSVs dropped in reference/ (optional alternative to add-ref)
  {cyan('status')}     dashboard: codes held, systems per code, refs present, what blocks each analysis
  {cyan('next')}       the top 1-3 highest-impact things to paste next, with the unlock each provides
  {cyan('analyze')}    ground facts + compute signals + write JSON records; print a ranked summary
  {cyan('build')}      generate the xlsx workpaper, 4 research workpapers, and the deck outline
  {cyan('reason')}     (needs ANTHROPIC_API_KEY in .env) fill judgment prose on top of grounded facts
  {cyan('help')}       show this
  {cyan('quit')}       leave the REPL

Pasting a block (in the REPL): type {bold('add')} then paste; finish with a line
containing only {bold('.')} (or press Ctrl-D). Or pipe it:  {dim('pbpaste | python oro.py add')}
"""


def _read_block(args_text: str) -> str:
    """Get a pasted block: from piped stdin, from inline text, or interactively."""
    if args_text.strip():
        return args_text
    if not sys.stdin.isatty():          # piped:  pbpaste | python oro.py add
        return sys.stdin.read()
    print(dim("Paste your block; end with a line containing only '.' (or Ctrl-D):"))
    lines = []
    try:
        while True:
            line = input()
            if line.strip() == ".":
                break
            lines.append(line)
    except EOFError:
        pass
    return "\n".join(lines)


def dispatch(command: str, rest: str = "", flags: dict | None = None) -> None:
    flags = flags or {}
    store = Store.load()
    cmd = command.strip().lower()

    try:
        _dispatch(cmd, command, rest, flags, store)
    except ModuleNotFoundError as e:
        log(f"command '{cmd}' is not available yet in this build ({e.name})", "WARN")


def _dispatch(cmd, command, rest, flags, store) -> None:
    if cmd in ("help", "-h", "--help", "?"):
        print(HELP)
    elif cmd == "status":
        from .dashboard import show_status
        show_status(store)
    elif cmd == "next":
        from .nextstep import show_next
        show_next(store)
    elif cmd == "add":
        from .ingest import cmd_add
        cmd_add(store, _read_block(rest), flags)
    elif cmd in ("add-ref", "addref"):
        from .ingest import cmd_add_ref
        cmd_add_ref(store, _read_block(rest))
    elif cmd in ("import-refs", "import-ref"):
        from .ingest import cmd_import_refs
        cmd_import_refs(store)
    elif cmd == "analyze":
        from .analyze import cmd_analyze
        cmd_analyze(store)
    elif cmd == "build":
        from .deliverables import cmd_build
        cmd_build(store)
    elif cmd == "reason":
        from .analyze import cmd_reason
        cmd_reason(store)
    else:
        log(f"unknown command: {command!r} (try 'help')", "WARN")


def _parse_flags(argv: list[str]) -> tuple[list[str], dict]:
    pos, flags = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            if "=" in key:
                k, v = key.split("=", 1)
                flags[k] = v
            elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                flags[key] = argv[i + 1]
                i += 1
            else:
                flags[key] = True
        else:
            pos.append(a)
        i += 1
    return pos, flags


def repl() -> None:
    print(HELP)
    while True:
        try:
            raw = input(bold("oro> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        if raw.lower() in ("quit", "exit", "q"):
            break
        parts = raw.split(maxsplit=1)
        cmd = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        rest_tokens = rest.split()
        # pull flags out of the remainder
        _, flags = _parse_flags(rest_tokens)
        inline = " ".join(t for t in rest_tokens if not t.startswith("--")
                          and not _is_flag_value(t, rest_tokens))
        dispatch(cmd, inline if cmd.lower() in ("add", "add-ref", "addref") else rest, flags)


def _is_flag_value(tok, tokens):
    try:
        i = tokens.index(tok)
        return i > 0 and tokens[i - 1].startswith("--") and "=" not in tokens[i - 1]
    except ValueError:
        return False


def main(argv: list[str]) -> None:
    if not argv:
        repl()
        return
    command = argv[0]
    rest_pos, flags = _parse_flags(argv[1:])
    dispatch(command, " ".join(rest_pos), flags)
