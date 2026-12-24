#!/usr/bin/env python3
"""Automated Policy Freshness & Statutory Drift Audit CLI (HK May 1 & PRC July 1)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baylabor.policy_registry import audit_policy_freshness


def main() -> int:
    p = argparse.ArgumentParser(description="Audit HK & PRC statutory threshold freshness")
    p.add_argument("--as-of", default=None, help="Reference ISO date YYYY-MM-DD (default: today)")
    p.add_argument("--warn-days", type=int, default=45)
    p.add_argument("--fail-on-expired", action="store_true")
    args = p.parse_args()
    ref = date.fromisoformat(args.as_of) if args.as_of else None
    report = audit_policy_freshness(today=ref, warn_within_days=args.warn_days)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.fail_on_expired and report["expired_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
