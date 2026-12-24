#!/usr/bin/env python3
"""Compatibility wrapper for the Naked Bible community beta export tool."""

from __future__ import annotations

try:
    from .naked_bible_public_beta import *  # noqa: F401,F403
    from .naked_bible_public_beta import main
except ImportError:  # pragma: no cover - direct script execution
    from naked_bible_public_beta import *  # noqa: F401,F403
    from naked_bible_public_beta import main


if __name__ == "__main__":
    raise SystemExit(main())
