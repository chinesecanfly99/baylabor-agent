"""Operate an isolated pilot ledger on a trusted host, outside public HTTP routes."""

import argparse
import json
import sys
from pathlib import Path


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from baylabor import institution as store

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("init")
    sub.add_parser("metrics")
    grant = sub.add_parser("permission")
    grant.add_argument("org")
    grant.add_argument("member")
    grant.add_argument("role", choices=[*store.ROLES, "revoke"])
    backup = sub.add_parser("backup")
    backup.add_argument("destination", type=Path)
    restore = sub.add_parser("restore")
    restore.add_argument("backup", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.op == "init":
        store.initialize()
    if args.op == "permission":
        store.permission(args.org, args.member, args.role)
    if args.op == "metrics":
        summary = store.metrics()
        print(json.dumps(summary))
        return 2 if summary["alerts"] else 0
    if args.op in ("backup", "restore"):
        store.snapshot(
            store.location() if args.op == "backup" else args.backup, args.destination
        )
        print("Verified a separate copy, no database was switched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
