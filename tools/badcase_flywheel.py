#!/usr/bin/env python3
"""Inspect BayLabor's Zero-PII Online Bandit Health & Badcase Flywheel Report."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baylabor.bandit_router import flywheel_report


def main() -> int:
    p = argparse.ArgumentParser(description="BayLabor Zero-PII Bandit & Badcase Flywheel Inspector")
    p.add_argument("--days", type=int, default=30)
    args = p.parse_args()
    print(json.dumps(flywheel_report(days=args.days), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
