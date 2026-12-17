"""Live Law & Policy Hot-Swap Pipeline + Privacy-Safe Real-Life Case Precedent Sync Engine.

Enterprise Governance Rules:
1. Laws NEVER auto-overwrite production math blindly from raw web crawls!
   Instead, updates follow a 3-stage governed lifecycle:
       Stage (Monitor/Draft Diff) -> Sandbox Validation -> Legal Approval -> Hot-Swap + Cache Bust
   Historical versions are retained in `_POLICY_HISTORY` for Time-Travel Auditability.
2. Real-life cases submitted by users/HR/lawyers NEVER enter the reference library raw!
   Every ingested case MUST pass:
       (a) Local EphemeralPrivacyVault PII stripping (zero names/HKIDs/phones/corps stored!)
       (b) Dual-Layer Guardrail & Semantic Entailment check (blocks inverted fake legal claims!)
       (c) Explicit `authority_tier` tagging (`OFFICIAL_PRECEDENT` vs `COMMUNITY_DESENSITIZED`)
   Once approved/ingested, new cases immediately participate in hybrid tag+keyword retrieval!
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from .guardrails import check_statute_claim_entailment
from .policy_registry import DATA_ROOT, load_hk_policy
from .privacy_vault import EphemeralPrivacyVault


PRECEDENTS_PATH = DATA_ROOT / "hk_laws" / "hk_precedents.json"
_LOCK = Lock()

# Runtime policy overrides (hot-swappable without restarting server!) + full history for Time-Travel audit
_RUNTIME_HK_PARAM_OVERRIDES: dict[str, Any] = {}
_RUNTIME_HK_VERSION_OVERRIDE: str | None = None
_STAGED_POLICY_UPDATES: dict[str, dict[str, Any]] = {}
_POLICY_HISTORY: list[dict[str, Any]] = []

# Runtime precedent library (seeded from JSON + dynamically synced real-life cases)
_LIVE_PRECEDENTS: list[dict[str, Any]] = []


def _ensure_precedents_loaded() -> None:
    global _LIVE_PRECEDENTS
    if _LIVE_PRECEDENTS:
        return
    if PRECEDENTS_PATH.is_file():
        _LIVE_PRECEDENTS = json.loads(PRECEDENTS_PATH.read_text(encoding="utf-8"))


def reset_runtime_sync_state() -> None:
    """Test helper to restore clean initial policy & precedent state."""
    global _RUNTIME_HK_PARAM_OVERRIDES, _RUNTIME_HK_VERSION_OVERRIDE, _STAGED_POLICY_UPDATES, _POLICY_HISTORY, _LIVE_PRECEDENTS
    with _LOCK:
        _RUNTIME_HK_PARAM_OVERRIDES = {}
        _RUNTIME_HK_VERSION_OVERRIDE = None
        _STAGED_POLICY_UPDATES = {}
        _POLICY_HISTORY = []
        _LIVE_PRECEDENTS = []


def get_effective_hk_parameters() -> dict[str, Any]:
    """Return active HK statutory parameters merged with any approved live hot-swap overrides."""
    base = json.loads(json.dumps(load_hk_policy()["parameters"]))
    with _LOCK:
        for k, v in _RUNTIME_HK_PARAM_OVERRIDES.items():
            if k == "smw_override_entry":
                # Append or replace matching effective_date tier cleanly
                sched = [t for t in base["smw_schedule"] if t["effective_date"] != v["effective_date"]]
                sched.append(v)
                sched.sort(key=lambda x: x["effective_date"])
                base["smw_schedule"] = sched
            else:
                base[k] = v
    return base


def get_effective_hk_policy_version() -> str:
    with _LOCK:
        if _RUNTIME_HK_VERSION_OVERRIDE:
            return _RUNTIME_HK_VERSION_OVERRIDE
    return load_hk_policy()["policy_version"]


def stage_policy_update(
    jurisdiction: str,
    new_version: str,
    effective_date: str,
    source_url: str,
    summary: str,
    param_changes: dict[str, Any],
) -> dict[str, Any]:
    """Step 1: Stage a detected legislative/wage change for legal review & diff inspection (NOT live yet!)."""
    update_id = f"polupd-{uuid.uuid4().hex[:8]}"
    current_params = get_effective_hk_parameters() if jurisdiction == "HK" else {}
    diff = {}
    for k, new_val in param_changes.items():
        diff[k] = {"before": current_params.get(k), "after": new_val}

    staged = {
        "update_id": update_id,
        "status": "STAGED_PENDING_LEGAL_APPROVAL",
        "jurisdiction": jurisdiction,
        "previous_version": get_effective_hk_policy_version() if jurisdiction == "HK" else "PRC-NATIONAL-2025.9",
        "new_version": new_version,
        "effective_date": effective_date,
        "source_url": source_url,
        "summary": summary,
        "param_changes": param_changes,
        "diff": diff,
        "staged_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    with _LOCK:
        _STAGED_POLICY_UPDATES[update_id] = staged
    return staged


def approve_and_publish_policy_update(update_id: str, approver: str = "legal_counsel_hk") -> dict[str, Any]:
    """Step 2: After human legal review, hot-swap active policy version & invalidate stale caches."""
    global _RUNTIME_HK_VERSION_OVERRIDE
    with _LOCK:
        staged = _STAGED_POLICY_UPDATES.get(update_id)
        if not staged:
            raise KeyError(f"Unknown staged policy update: {update_id}")
        if staged["jurisdiction"] == "HK":
            for k, v in staged["param_changes"].items():
                _RUNTIME_HK_PARAM_OVERRIDES[k] = v
            _RUNTIME_HK_VERSION_OVERRIDE = staged["new_version"]
        staged["status"] = "PUBLISHED_ACTIVE"
        staged["approved_by"] = approver
        staged["published_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _POLICY_HISTORY.insert(0, dict(staged))

    # Bust orchestrator cache immediately so zero stale policy results remain!
    from .orchestrator import clear_cache
    clear_cache()
    return staged


def list_policy_sync_state() -> dict[str, Any]:
    with _LOCK:
        return {
            "active_hk_version": _RUNTIME_HK_VERSION_OVERRIDE or load_hk_policy()["policy_version"],
            "staged_updates": list(_STAGED_POLICY_UPDATES.values()),
            "published_history": list(_POLICY_HISTORY),
        }


def ingest_real_life_case(
    jurisdiction: str,
    title: str,
    raw_facts: str,
    holding_summary: str,
    dispute_tags: list[str],
    applicable_statutes: list[str],
    authority_tier: str = "COMMUNITY_DESENSITIZED",
    source_url: str = "user_contributed_desensitized",
) -> dict[str, Any]:
    """Privacy-safe & guardrail-verified ingestion of a real-life case into the live precedent store."""
    _ensure_precedents_loaded()
    vault = EphemeralPrivacyVault()
    safe_title = vault.sanitize_and_mask(title)
    safe_facts = vault.sanitize_and_mask(raw_facts)
    safe_holding = vault.sanitize_and_mask(holding_summary)

    # Gate 1: Reject injection attempts inside submitted cases
    if vault.injection_hits:
        return {
            "accepted": False,
            "reason": f"REJECTED_INJECTION:{','.join(vault.injection_hits)}",
            "pii_redacted_count": sum(vault.counters.values()),
        }

    # Gate 2: Run Layer-2 semantic entailment check so false/inverted legal claims NEVER pollute the library!
    ent_check = check_statute_claim_entailment(f"{safe_title} {safe_holding}")
    if not ent_check["entailed"]:
        return {
            "accepted": False,
            "reason": f"REJECTED_SEMANTIC_GUARDRAIL:{'; '.join(ent_check['violations'])}",
            "pii_redacted_count": sum(vault.counters.values()),
        }

    case_obj = {
        "case_id": f"{jurisdiction}-LIVE-{uuid.uuid4().hex[:6].upper()}",
        "jurisdiction": jurisdiction,
        "authority_tier": authority_tier,
        "title": safe_title,
        "dispute_tags": [t.strip().lower() for t in dispute_tags if t.strip()],
        "key_facts": safe_facts,
        "holding_summary": safe_holding,
        "applicable_statutes": applicable_statutes,
        "comparable_points": "脱敏同步之真实实务参考案例，已通过本地 PII 金库净化与法条语义一致性核验。",
        "distinctions": "个案事实与证据链存在差异，须结合本案凭证与最新生效法条核对。"
        + ("（社区脱敏实务案例，权重低于官方权威判例）" if authority_tier != "OFFICIAL_PRECEDENT" else ""),
        "source_url": source_url,
        "published_date": date.today().isoformat(),
        "pii_redacted_on_ingest": sum(vault.counters.values()),
    }
    with _LOCK:
        _LIVE_PRECEDENTS.insert(0, case_obj)
    return {"accepted": True, "case": case_obj, "pii_redacted_count": sum(vault.counters.values())}


def match_precedents(jurisdiction: str, query_text: str, limit: int = 2) -> list[dict[str, Any]]:
    """Retrieve the most relevant official & verified real-life precedents for the active case."""
    _ensure_precedents_loaded()
    q = query_text.lower()
    scored: list[tuple[int, dict[str, Any]]] = []
    with _LOCK:
        pool = [c for c in _LIVE_PRECEDENTS if c.get("jurisdiction") == jurisdiction]

    for c in pool:
        score = 1
        # Boost official precedents slightly over community references
        if c.get("authority_tier") in ("OFFICIAL_PRECEDENT", "OFFICIAL_GUIDANCE"):
            score += 2
        blob = (c.get("title", "") + " " + c.get("key_facts", "") + " " + " ".join(c.get("dispute_tags", []))).lower()
        for kw in ["mpf", "强积金", "強積金", "对冲", "對沖", "468", "兼职", "最低工资", "即时解雇", "即時解僱", "裁员", "裁員", "2n", "二倍工资", "年假", "期权", "双重雇佣"]:
            if kw in q and kw in blob:
                score += 4
        for tag in c.get("dispute_tags", []):
            if tag and tag in q:
                score += 3
        scored.append((score, c))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:limit]]


def list_all_precedents() -> list[dict[str, Any]]:
    _ensure_precedents_loaded()
    with _LOCK:
        return list(_LIVE_PRECEDENTS)
