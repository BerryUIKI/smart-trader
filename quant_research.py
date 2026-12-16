#!/usr/bin/env python3
"""SmartTrader quantitative research entry point.

Usage:
  python quant_research.py fetch
  python quant_research.py run
  python quant_research.py run --instruments EURUSD,XAUUSD --timeframe H1
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
_SRC_DIR = SCRIPT_DIR / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from smart_trader.research.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
