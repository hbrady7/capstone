"""
util.py — shared helpers: logging, dates, code/number cleaning.
"""
from __future__ import annotations
import re
import sys
from datetime import datetime

# ANSI (kept minimal; degrade gracefully if not a tty)
_TTY = sys.stdout.isatty()


def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _TTY else s


def bold(s): return _c("1", s)
def green(s): return _c("32", s)
def yellow(s): return _c("33", s)
def red(s): return _c("31", s)
def dim(s): return _c("2", s)
def cyan(s): return _c("36", s)


def log(msg: str, level: str = "INFO") -> None:
    tag = {"INFO": "", "OK": green("✓ "), "WARN": yellow("⚠ "), "ERROR": red("✕ ")}.get(level, "")
    stream = sys.stderr if level in ("WARN", "ERROR") else sys.stdout
    print(f"{tag}{msg}", file=stream)


def today() -> str:
    return datetime.now().date().isoformat()


def now_ts() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ── code / number cleaning ───────────────────────────────────────────────────
_CPT_RE = re.compile(r"^[0-9]{4,5}$")            # CPT (Level I)
_HCPCS_RE = re.compile(r"^[A-Z][0-9]{4}$")        # HCPCS (Level II)


def normalize_code(code) -> str:
    if code is None:
        return ""
    s = str(code).strip().upper()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def plausible_code(code: str) -> bool:
    c = normalize_code(code)
    return bool(_CPT_RE.match(c) or _HCPCS_RE.match(c))


def code_type(code: str) -> str:
    c = normalize_code(code)
    return "HCPCS" if _HCPCS_RE.match(c) else "CPT"


_ENTITY_PREFIX_RE = re.compile(r"^(?:system|sys|site)[\s_\-]*([A-Za-z0-9]{1,3})$", re.I)


def normalize_entity(name: str) -> str:
    """Unify entity labels so 'SystemA', 'System A', 'sys_A', and 'A' collapse to
    'A'. Longer/real names (facilities like 'North Campus') are left intact apart
    from whitespace trimming."""
    n = str(name).strip()
    m = _ENTITY_PREFIX_RE.match(n)
    if m:
        return m.group(1).upper()
    if len(n) <= 3:                # bare short codes → uppercase ('a' → 'A')
        return n.upper()
    return n


_BLANK_TOKENS = {"", "—", "-", "–", "n/a", "na", "null", "none", "."}


def clean_number(token: str) -> tuple[float | None, bool, bool]:
    """Parse a pasted cell.

    Returns (value, is_blank, is_bad):
      • blank/dash/n-a  → (0.0, True, False)   — an OBSERVED zero
      • a real number   → (float, False, False)
      • unparseable     → (None, False, True)  — flagged, not dropped
    """
    if token is None:
        return 0.0, True, False
    t = str(token).strip()
    if t.lower() in _BLANK_TOKENS:
        return 0.0, True, False
    cleaned = t.replace("$", "").replace(",", "").replace("%", "").replace(" ", "").strip()
    cleaned = cleaned.replace("(", "-").replace(")", "")  # accounting negatives
    try:
        return float(cleaned), False, False
    except ValueError:
        return None, False, True
