"""Versioned Policy & Law Governance Registry for Hong Kong (Cap. 57/608) and PRC 5 Cities.

Provides:
- Deterministic HK statute lookup & verification (`verify_hk_statute`)
- Version stamping & automated expiry governance (`check_policy_freshness`)
- Unified policy metadata across HK + PRC for cache invalidation and audit trails
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any


DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
HK_LAW_PATH = DATA_ROOT / "hk_laws" / "cap57_cap608.json"
PRC_CITY_DIR = DATA_ROOT / "city"


@lru_cache(maxsize=1)
def load_hk_policy() -> dict[str, Any]:
    with HK_LAW_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def verify_hk_statute(code: str) -> bool:
    data = load_hk_policy()
    return code in data.get("statutes", {})


def get_hk_statute(code: str) -> dict[str, Any] | None:
    return load_hk_policy().get("statutes", {}).get(code)


def get_hk_params() -> dict[str, Any]:
    return load_hk_policy().get("parameters", {})


def check_policy_freshness(jurisdiction: str, city_key: str | None = None, today: date | None = None) -> dict[str, Any]:
    """Return active policy version (including approved hot-swaps) and whether review is overdue."""
    ref_day = today or date.today()
    if jurisdiction == "HK":
        pol = load_hk_policy()
        from .knowledge_sync import get_effective_hk_policy_version
        active_ver = get_effective_hk_policy_version()
        exp = date.fromisoformat(pol["expires_at"])
        return {
            "jurisdiction": "HK",
            "policy_version": active_ver,
            "verified_at": pol["verified_at"],
            "expires_at": pol["expires_at"],
            "expired": ref_day > exp,
            "source_url": pol["source_url"],
        }

    # Mainland PRC city policy freshness
    city_ver = "PRC-NATIONAL-2025.9"
    verified_at = "2026-11-04"
    expires_at = "2027-11-04"
    source_url = "https://flk.npc.gov.cn/"
    if city_key:
        city_file = PRC_CITY_DIR / f"{city_key.lower()}.json"
        if city_file.is_file():
            cdata = json.loads(city_file.read_text(encoding="utf-8"))
            verified_at = cdata.get("verified_at") or verified_at
            ver_dt = date.fromisoformat(verified_at)
            expires_at = date(ver_dt.year + 1, ver_dt.month, min(ver_dt.day, 28)).isoformat()
            city_ver = f"PRC-{city_key.upper()}-{verified_at}"
    exp = date.fromisoformat(expires_at)
    return {
        "jurisdiction": "PRC",
        "policy_version": city_ver,
        "verified_at": verified_at,
        "expires_at": expires_at,
        "expired": ref_day > exp,
        "source_url": source_url,
    }


def list_all_policies(today: date | None = None) -> list[dict[str, Any]]:
    policies = [check_policy_freshness("HK", today=today)]
    if PRC_CITY_DIR.is_dir():
        for fp in sorted(PRC_CITY_DIR.glob("*.json")):
            policies.append(check_policy_freshness("PRC", city_key=fp.stem, today=today))
    return policies
