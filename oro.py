#!/usr/bin/env python3
"""
oro.py — single entry point for the ORO Opportunity Engine v2.

    python oro.py                 # interactive REPL
    python oro.py status          # one command
    python oro.py add             # paste a block (finish with '.' or Ctrl-D)
    pbpaste | python oro.py add   # pipe a copied Excel block straight in

See `python oro.py help`.
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:  # load ANTHROPIC_API_KEY from a gitignored .env, if present
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from oro.cli import main  # noqa: E402

if __name__ == "__main__":
    main(sys.argv[1:])
