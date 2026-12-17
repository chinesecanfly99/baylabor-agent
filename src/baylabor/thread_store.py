"""Thread-Scoped Case State Memory Store (Doubao / DeepSeek Multi-Thread Dossier Isolation).

Each conversation thread (`thread_id`) maintains its own isolated structured case parameters
(dates, wage, MPF, leave days, notice months, confirmed overrides, jurisdiction) so users can
naturally follow up inside a thread ("改成年假10天再算一次" / "改成2个月通知期" / "基于本案跑三方谈判沙盘")
WITHOUT re-typing the whole story, while guaranteeing ZERO cross-thread or cross-tenant bleed
and ZERO raw PII persisted!
"""
from __future__ import annotations

from threading import Lock
from .operations import owner
from typing import Any


_LOCK = Lock()
_THREAD_STATES: dict[tuple[str, str, str], dict[str, Any]] = {}


def get_thread_state(tenant_id: str, thread_id: str | None) -> dict[str, Any]:
    if not thread_id:
        return {}
    key = (owner.get(), tenant_id, thread_id)
    with _LOCK:
        return dict(_THREAD_STATES.get(key, {}))


def save_thread_state(tenant_id: str, thread_id: str | None, patch: dict[str, Any]) -> dict[str, Any]:
    if not thread_id:
        return {}
    key = (owner.get(), tenant_id, thread_id)
    with _LOCK:
        cur = _THREAD_STATES.setdefault(key, {})
        for k, v in patch.items():
            if v is not None:
                cur[k] = v
        return dict(cur)


def delete_thread_state(tenant_id: str, thread_id: str) -> bool:
    key = (owner.get(), tenant_id, thread_id)
    with _LOCK:
        return _THREAD_STATES.pop(key, None) is not None


def clear_all_thread_states() -> None:
    with _LOCK:
        _THREAD_STATES.clear()
