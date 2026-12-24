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


def audit_policy_freshness(
    today: date | None = None,
    *,
    warn_within_days: int = 45,
) -> dict[str, Any]:
    """Audit HK & PRC statutory threshold freshness and upcoming annual update milestones.

    Checks:
      1. Every registered HK & PRC city policy expiry window (`expired` / `expiring_soon` / `ok`).
      2. Annual HK May 1 statutory review window (Cap.608 SMW & MPF offsetting abolition subsidy).
      3. Annual PRC July 1 municipal social-average-wage 3x severance cap publication window.
    """
    ref = today or date.today()
    items: list[dict[str, Any]] = []
    expired_count = 0
    warning_count = 0

    for pol in list_all_policies(today=ref):
        exp = date.fromisoformat(pol["expires_at"])
        days_left = (exp - ref).days
        if days_left < 0:
            state = "expired"
            expired_count += 1
        elif days_left <= warn_within_days:
            state = "expiring_soon"
            warning_count += 1
        else:
            state = "ok"
        items.append({**pol, "days_remaining": days_left, "freshness_state": state})

    # Annual statutory calendar milestones relative to `ref`
    milestones: list[dict[str, Any]] = []
    for jur, label, month, day, action in (
        (
            "HK",
            "香港法定最低工资 (Cap.608) 及取消强积金对冲资助年度核查日",
            5,
            1,
            "核对 labour.gov.hk 最新法定最低工资时薪、备存工时纪录月薪上限及政府资助计划档期。",
        ),
        (
            "PRC",
            "中国内地主要城市上年度社平工资（3 倍经济补偿封顶基数）年度公布窗口",
            7,
            1,
            "核对北上广深杭人社局/统计局公布的上年度全口径/在岗职工月平均工资并更新 data/city/*.json。",
        ),
    ):
        cand = date(ref.year, month, day)
        if cand < ref:
            cand = date(ref.year + 1, month, day)
        days_to = (cand - ref).days
        due_soon = days_to <= warn_within_days
        if due_soon:
            warning_count += 1
        milestones.append({
            "jurisdiction": jur,
            "milestone": label,
            "next_date": cand.isoformat(),
            "days_until": days_to,
            "due_soon": due_soon,
            "recommended_action": action,
        })

    return {
        "as_of": ref.isoformat(),
        "warn_within_days": warn_within_days,
        "expired_count": expired_count,
        "warning_count": warning_count,
        "has_drift_alerts": bool(expired_count or warning_count),
        "policies": items,
        "annual_milestones": milestones,
    }
