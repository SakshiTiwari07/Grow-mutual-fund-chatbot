"""ASGI entrypoint for Vercel and other hosts (root ``main.py`` is auto-detected)."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from axismf_assistant.api import app  # noqa: E402

__all__ = ["app"]