"""Worker-First Personal Dossier Archive, Ephemeral Session Layer, Region Invalidation & Reminders (v3.1).

Design guarantees (BL-V3-01 + 07 A1-A6 + 08 Optimizations):
- Strict separation between:
    (1) Active Ephemeral Session Working State (`_EPHEMERAL_SESSIONS`) — remembers user-approved facts
        during the current consultation even when `save_consent=False`, so screen, coach & Word export
        NEVER drift or export stale archived numbers!
    (2) Persistent Archive Summary (`_DOSSIERS`) — written ONLY when `save_consent=True`. Turning off
        `save_consent` immediately clears archived monetary snapshots so stale archived reports can NEVER
        be downloaded instead of the latest session calculation.
- Keep active conflicts in working state during follow-up, even with the archive disabled.
- `narrative_facts` + `documents` (with masked extracted readings) retained so withdrawing a confirmation
  restores the pre-confirmation state and reopens unresolved cross-document conflicts cleanly.
- Region switching moves previous region facts to `pending_reconfirm_facts` (never reused silently under
  a new jurisdiction/currency) while keeping raw materials visible for re-confirmation.
"""
from __future__ import annotations

import copy
import re
import uuid
import time

from .operations import owner
from datetime import date, datetime, timezone
from threading import Lock
from typing import Any

from .policy_registry import check_policy_freshness

SUPPORTED_PRC_CITIES = ("北京", "上海", "广州", "深圳", "杭州")
CITY_ALIAS_MAP = {
    "北京": "北京", "beijing": "北京", "bj": "北京",
    "上海": "上海", "shanghai": "上海", "sh": "上海",
    "广州": "广州", "廣州": "广州", "guangzhou": "广州", "gz": "广州",
    "深圳": "深圳", "shenzhen": "深圳", "sz": "深圳",
    "杭州": "杭州", "hangzhou": "杭州", "hz": "杭州",
}

_LOCK = Lock()
_spaces = {}
_last_sweep = 0.0


def _stores():
    """Called under _LOCK. Active state and archive are private to this browser."""
    global _last_sweep
    now = time.monotonic()
    if now - _last_sweep > 300:
        for k in [k for k, (_, _, touched) in _spaces.items() if touched < now - 86400]:
            del _spaces[k]
        _last_sweep = now
    archived, active, _ = _spaces.get(owner.get(), ({}, {}, now))
    _spaces[owner.get()] = archived, active, now
    return archived, active


def normalize_prc_city(raw_city: str | None) -> str | None:
    if not raw_city:
        return None
    s = raw_city.strip()
    if not s:
        return None
    return CITY_ALIAS_MAP.get(s.lower(), CITY_ALIAS_MAP.get(s))


def detect_entity_jurisdiction_conflict(text: str, *, reviewed_jurisdiction: str | None = None) -> dict[str, Any] | None:
    """Detect conflicts across signing entity (签约主体), work location (履职地), and paying entity (发薪主体) across turns."""
    s = text or ""
    has_hk_ent = bool(
        re.search(
            r"(?:香港.{0,12}(?:签约|簽約|合同|合約|公司|雇主|僱主|发薪|發薪|发放|發放|主体|主體|实体|實體|發工資|发工资|出粮|出糧|上班|工作|履职|履職)|"
            r"(?:签约|簽約|合同|合約|发薪|發薪|发放|發放|主体|主體|公司|雇主|僱主).{0,12}香港|"
            r"(?:HK|Hong\s+Kong)\s*(?:company|entity|employer|payroll|contract)|(?:work(?:ing|ed)?|based|employed|registered|employer is)\s+in\s+Hong\s+Kong|喺香港返工)",
            s,
            re.IGNORECASE,
        )
    )
    has_prc_ent = bool(
        re.search(
            r"(?:(?:深圳|广州|廣州|上海|北京|杭州|内地|內地|大陆|大陸).{0,12}(?:上班|工作|履职|履職|派驻|派駐|发薪|發薪|发放|發放|签约|簽約|合同|公司|社保|用工)|"
            r"(?:上班|工作|履职|履職|发薪|發薪|发放|發放|签约|簽約).{0,12}(?:深圳|广州|廣州|上海|北京|杭州|内地|內地|大陆|大陸)|"
            r"喺(?:深圳|廣州|上海|北京|杭州|內地)(?:返工|做嘢)|(?:work|worked|working|employed|based)\s+in\s+(?:Shenzhen|Guangzhou|Shanghai|Beijing|Hangzhou|Mainland))",
            s,
            re.IGNORECASE,
        )
    )
    has_offshore_pay = bool(
        re.search(
            r"(?:(?:开曼|開曼|新加坡|BVI|离岸|離岸|境外.{0,6}公司|海外.{0,6}公司|关联公司|關聯公司|Singapore|Cayman|offshore).{0,14}(?:代发|代發|发薪|發薪|发工资|發工資|发放|發放|支付|打款|出粮|出糧|公司|payroll|paid)|"
            r"(?:工资|工資|薪资|薪資|薪金|发薪|發薪|salary|wages|payroll).{0,16}(?:开曼|開曼|新加坡|BVI|离岸|離岸|境外.{0,6}公司|海外.{0,6}公司|关联公司|關聯公司|Singapore|Cayman|offshore))",
            s,
            re.IGNORECASE,
        )
    )
    has_dual_phrase = bool(
        re.search(
            r"(?:双重雇佣|雙重僱傭|两份合同|兩份合約|签约主体.{0,12}发薪主体|异地发薪|異地發薪|跨境派驻|跨境派駐|港签深用|深签港用)",
            s,
            re.IGNORECASE,
        )
    )
    # Compare only new statements with the latest explicit review. The review itself
    # is context for the comparison, never evidence that a second employer exists.
    new_divergence = (
        (reviewed_jurisdiction == "PRC" and (has_hk_ent or has_offshore_pay))
        or (reviewed_jurisdiction == "HK" and (has_prc_ent or has_offshore_pay))
    )
    if new_divergence or has_dual_phrase or (has_hk_ent and (has_prc_ent or has_offshore_pay)) or (has_prc_ent and has_offshore_pay):
        differences = []
        if new_divergence:
            previous_region = "内地" if reviewed_jurisdiction == "PRC" else "香港"
            differences.append(f"上次复核确认适用{previous_region}口径，本轮新增了其他地区的主体线索。")
        if has_hk_ent:
            differences.append("涉及香港公司签约/雇佣或发薪线索（香港《僱傭條例》Cap.57 体系）")
        if has_prc_ent:
            differences.append("涉及中国内地城市实际履职/社保或签约线索（内地《劳动合同法》体系）")
        if has_offshore_pay:
            differences.append("涉及境外/新加坡/关联实体代发薪酬线索（影响劳动关系主体认定与管辖权）")
        return {
            "conflict_detected": True,
            "code": "CROSS_ENTITY_JURISDICTION_CONFLICT",
            "title": "检测到签约主体、实际履职地或发薪主体存在跨境/跨主体冲突",
            "detail": (
                "您的情况同时涉及不同法域的签约主体、实际履职地或发薪主体，"
                "准据法与管辖权将直接决定适用香港《僱傭條例》还是内地《劳动合同法》，不可由系统自动单边选定。"
                "已暂停受影响的金额测算、谈判教练与正式金额报告，请先整理以下凭证交持牌劳动法律师或官方机构人工复核。"
            ),
            "specific_differences": differences,
            "required_evidence_for_human_review": [
                "全部书面劳动合同/雇佣合约、补充协议及派驻/外派函原件（向本人留存副本或公司 HR 索取，核对盖章签约主体与准据法条款）",
                "过去 12 个月银行发薪流水与工资单（本人银行导出 + 向 HR/财务索取工资条，核对实际发薪主体名称与币种）",
                "香港强积金（MPF）结单、税表 IR56B 及/或内地社保、公积金与个税 App 收入纳税明细（本人官方渠道导出，核对社保与税务履职地）",
                "实际办公履职地证明（工牌、考勤打卡、派驻邮件或出入境记录，由本人整理保存）",
            ],
            "followup_questions": [
                "您的书面劳动合同是由香港公司、内地公司还是两方同时签署？合同中是否约定了适用法律？",
                "您过去 12 个月主要在哪座城市办公？工资、强积金（MPF）或内地社保分别由哪家公司发放与缴纳？",
            ],
            "needs_human_legal_review": True,
        }
    return None


def _new_dossier(dossier_id: str) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "dossier_id": dossier_id,
        "title": "个人劳动权益案卷",
        "jurisdiction": "UNSET",  # UNSET | HK | PRC
        "city": None,
        "business_date": date.today().isoformat(),
        "policy_version": "UNSET",
        "save_consent": False,
        "storage_lifecycle_note": "本地进程内存模式：开启留存时在本次本地服务运行期间保留案卷摘要，服务重启或点击一键清空后自动清除；关闭留存时仅在当前会话临时用于核对与同步导出，不写入档案列表摘要。",
        "created_at_utc": now_iso,
        "updated_at_utc": now_iso,
        "version": 1,
        "invalidated_history": [],
        "facts": {},                  # active facts: key -> {"value": ..., "source": ..., "source_quote": ...}
        "narrative_facts": {},        # original pre-confirmation user-stated facts (for withdrawal rollback!)
        "narrative_history": [],      # masked user narrative turns in current region (for cross-turn entity audit)
        "pending_reconfirm_facts": {},  # retained raw facts after region switch (NOT auto-used for math!)
        "confirmed_overrides": {},
        "confirmation_records": {},   # field_key -> {"value": ..., "confirmed_at_utc": ..., "confirmed_doc_hashes": [...]}
        "active_conflicts": [],       # persistent list of unresolved PendingConflict dicts!
        "region_review_hold": None,
        "human_review_hold": None,    # persistent cross-border/entity hold until explicit human release
        "documents": [],              # list of {doc_id, filename, doc_type, fingerprint, masked_preview, extracted_fields, raw_masked_text}
        "monthly_paychecks": {},      # YYYY-MM -> paycheck check record (strictly current region/currency)
        "archived_region_paychecks": {},  # prior region paychecks quarantined on region switch!
        "reminders": [],              # list of revocable personal reminders
        "coach_history": [],          # dynamic negotiation coach Q&A turns
        "pending_task": None,         # paused task waiting for HITL confirmation
        "last_contract_check": None,
        "last_departure_check": None,
        "last_proactive_snapshot": None,
        "last_response_status": "idle",
        "is_sample_demo": False,
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_or_create_dossier(dossier_id: str) -> dict[str, Any]:
    """Return the archived dossier view (when save_consent=False, archived monetary summary stays None)."""
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        if did not in _DOSSIERS:
            _DOSSIERS[did] = _new_dossier(did)
        return copy.deepcopy(_DOSSIERS[did])


def get_working_dossier(dossier_id: str) -> dict[str, Any]:
    """Return the active working session state (used by advisor, coach & DOCX export so screen == export!)."""
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        base = _DOSSIERS.setdefault(did, _new_dossier(did))
        sess = _EPHEMERAL_SESSIONS.get(did)
        if sess is None:
            return copy.deepcopy(base)
        # Merge live session state cleanly on top of dossier metadata (respecting latest save_consent & reminders)
        merged = copy.deepcopy(sess)
        merged["save_consent"] = base["save_consent"]
        merged["reminders"] = copy.deepcopy(base["reminders"])
        return merged


def get_dossier_if_exists(dossier_id: str) -> dict[str, Any] | None:
    did = (dossier_id or "").strip()
    if not did:
        return None
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        if did not in _DOSSIERS and did not in _EPHEMERAL_SESSIONS:
            return None
        base = _DOSSIERS.get(did)
        sess = _EPHEMERAL_SESSIONS.get(did)
        if sess is not None:
            merged = copy.deepcopy(sess)
            if base:
                merged["save_consent"] = base["save_consent"]
                merged["reminders"] = copy.deepcopy(base["reminders"])
            return merged
        return copy.deepcopy(base) if base else None


def list_dossiers() -> list[dict[str, Any]]:
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        items = []
        for d in _DOSSIERS.values():
            items.append({
                "dossier_id": d["dossier_id"],
                "title": d["title"],
                "jurisdiction": d["jurisdiction"],
                "city": d["city"],
                "policy_version": d["policy_version"],
                "business_date": d["business_date"],
                "version": d["version"],
                "save_consent": d["save_consent"],
                "paycheck_months": sorted(d["monthly_paychecks"].keys()),
                "reminder_count": len(d["reminders"]),
                "active_conflict_count": len(d.get("active_conflicts") or []),
                "last_response_status": d["last_response_status"],
                "is_sample_demo": d["is_sample_demo"],
                "updated_at_utc": d["updated_at_utc"],
            })
        items.sort(key=lambda x: x["updated_at_utc"], reverse=True)
        return items


def set_dossier_save_consent(dossier_id: str, save_consent: bool) -> dict[str, Any]:
    """Toggle archive persistence cleanly without drifting screen vs Word export.

    When turned OFF:
    - Preserves current active working state inside `_EPHEMERAL_SESSIONS[did]` so the user does NOT lose
      multi-turn session context mid-conversation.
    - Immediately clears archived monetary summary (`last_departure_check=None`) inside `_DOSSIERS[did]`
      so an older archived amount can NEVER be exported if the user updates a fact while consent is off!
    """
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.setdefault(did, _new_dossier(did))
        sess = _EPHEMERAL_SESSIONS.get(did)
        if sess is None:
            _EPHEMERAL_SESSIONS[did] = copy.deepcopy(d)
            sess = _EPHEMERAL_SESSIONS[did]

        d["save_consent"] = bool(save_consent)
        sess["save_consent"] = bool(save_consent)
        if not save_consent:
            # Keep routing metadata and explicit reminders. A previously saved
            # payroll, narrative or document must not survive in the archive.
            blank = _new_dossier(did)
            for key in ("jurisdiction", "city", "business_date", "policy_version",
                        "reminders", "created_at_utc", "is_sample_demo"):
                blank[key] = d[key]
            blank["version"] = max(d["version"], sess["version"]) + 1
            d.clear()
            d.update(blank)
            sess["version"] = max(sess["version"], d["version"])
        else:
            # Sync live working state back into archive when user re-enables saving
            for k in (
                "title", "jurisdiction", "city", "business_date", "policy_version",
                "facts", "narrative_facts", "narrative_history", "pending_reconfirm_facts",
                "confirmed_overrides", "confirmation_records", "active_conflicts", "human_review_hold", "region_review_hold",
                "documents", "monthly_paychecks", "archived_region_paychecks", "coach_history",
                "pending_task", "last_contract_check", "last_departure_check",
                "last_proactive_snapshot", "last_response_status", "is_sample_demo", "version",
            ):
                d[k] = copy.deepcopy(sess[k])
        d["updated_at_utc"] = _now_iso()
        sess["updated_at_utc"] = d["updated_at_utc"]
        return copy.deepcopy(d)


def update_dossier_region(
    dossier_id: str,
    jurisdiction: str,
    city: str | None = None,
    business_date: str | None = None,
) -> dict[str, Any]:
    """Update dossier jurisdiction/city/business_date; changing region invalidates stale calculations
    and quarantines prior region facts into `pending_reconfirm_facts` (never silently reused!)."""
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    norm_city = normalize_prc_city(city) if jurisdiction == "PRC" else None
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.setdefault(did, _new_dossier(did))
        sess = _EPHEMERAL_SESSIONS.setdefault(did, copy.deepcopy(d))

        old_j = sess["jurisdiction"]
        old_c = sess["city"]
        changed_region = (old_j not in ("UNSET", jurisdiction)) or (
            jurisdiction == "PRC" and old_c and norm_city and old_c != norm_city
        )

        # A location-only change must bump the version, but there is no
        # prior case to reverify. Check both stores before mutating either.
        # Unknown fields or any non-idle state keep the normal review hold.
        metadata = {
            "jurisdiction", "city", "business_date", "policy_version",
            "save_consent", "created_at_utc", "updated_at_utc", "version",
        }
        blank = _new_dossier(did)
        empty_case = changed_region and all(
            row.keys() == blank.keys()
            and all(row[key] == blank[key] for key in blank.keys() - metadata)
            for row in (sess, d)
        )

        def _apply(target: dict[str, Any]) -> None:
            if business_date:
                try:
                    target["business_date"] = date.fromisoformat(business_date).isoformat()
                except ValueError:
                    pass
            target["jurisdiction"] = jurisdiction if jurisdiction in ("UNSET", "HK", "PRC") else "UNSET"
            target["city"] = norm_city
            if target["jurisdiction"] in ("HK", "PRC"):
                ref_dt = date.fromisoformat(target["business_date"])
                pol = check_policy_freshness(target["jurisdiction"], city_key=target["city"], today=ref_dt)
                target["policy_version"] = pol["policy_version"]
            else:
                target["policy_version"] = "UNSET"

            if changed_region:
                target["version"] += 1
            if changed_region and not empty_case:
                target["invalidated_history"].append({
                    "at_utc": _now_iso(),
                    "reason": f"地区/城市由 {old_j}/{old_c or '-'} 变更为 {target['jurisdiction']}/{target['city'] or '-'}，旧测算、旧确认项已失效，原事实已移至待复核区，未经确认不得沿用至新地区金额。",
                })
                # Quarantine old facts & paychecks so old region/currency NEVER auto-compute or mix in cross-month diffs!
                if target.get("facts"):
                    target["pending_reconfirm_facts"] = copy.deepcopy(target["facts"])
                if target.get("monthly_paychecks"):
                    bucket_key = f"{old_j}_{old_c or 'ALL'}"
                    arch_mp = target.setdefault("archived_region_paychecks", {})
                    arch_mp[bucket_key] = copy.deepcopy(target["monthly_paychecks"])
                target["monthly_paychecks"] = {}
                target["facts"] = {}
                target["narrative_facts"] = {}
                target["narrative_history"] = []
                target["confirmed_overrides"] = {}
                target["confirmation_records"] = {}
                target["active_conflicts"] = []
                target["human_review_hold"] = None
                target["region_review_hold"] = None
                target["pending_task"] = None
                target["pending_wage"] = None
                target["last_departure_check"] = None
                target["last_contract_check"] = None
                target["last_proactive_snapshot"] = None
                target["last_response_status"] = "invalidated_region_changed"
            target["updated_at_utc"] = _now_iso()

        _apply(sess)
        _apply(d)
        out = copy.deepcopy(sess)
        out["region_changed_invalidated"] = changed_region
        return out


def save_dossier_state(
    dossier_id: str,
    updater: dict[str, Any],
    *,
    bump_version: bool = False,
    persist_to_archive: bool | None = None,
) -> dict[str, Any]:
    """Update active working session ALWAYS; persist to `_DOSSIERS` archive ONLY when consent allows."""
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.setdefault(did, _new_dossier(did))
        sess = _EPHEMERAL_SESSIONS.setdefault(did, copy.deepcopy(d))

        if bump_version:
            next_ver = max(sess["version"], d["version"]) + 1
            sess["version"] = next_ver
        for k, v in updater.items():
            sess[k] = copy.deepcopy(v)
        sess["updated_at_utc"] = _now_iso()

        should_persist = d["save_consent"] if persist_to_archive is None else (bool(persist_to_archive) and d["save_consent"])
        if should_persist:
            if bump_version:
                d["version"] = sess["version"]
            for k, v in updater.items():
                d[k] = copy.deepcopy(v)
            d["updated_at_utc"] = sess["updated_at_utc"]
        else:
            # Never leave a stale archived monetary snapshot behind when session changed with consent OFF!
            if "last_departure_check" in updater or "facts" in updater or "active_conflicts" in updater:
                d["last_departure_check"] = None
                d["last_contract_check"] = None
                d["active_conflicts"] = []
                d["last_response_status"] = sess.get("last_response_status", d["last_response_status"])
                d["version"] = sess["version"]
                d["updated_at_utc"] = sess["updated_at_utc"]

        return copy.deepcopy(sess)


def withdraw_dossier_confirmations(dossier_id: str, field_keys: list[str]) -> dict[str, Any]:
    """Withdraw prior confirmations cleanly:
    - Removes confirmed overrides
    - Restores `facts[k]` back to pre-confirmation `narrative_facts[k]` (or removes `facts[k]` if none)
    - Invalidates dependent monetary calculations (`last_departure_check = None`) on BOTH session & archive
    """
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.setdefault(did, _new_dossier(did))
        sess = _EPHEMERAL_SESSIONS.setdefault(did, copy.deepcopy(d))

        def _rollback(target: dict[str, Any]) -> list[str]:
            removed = []
            for k in field_keys:
                had_ov = k in target.get("confirmed_overrides", {})
                had_cf_fact = isinstance(target.get("facts", {}).get(k), dict) and target["facts"][k].get("source") == "confirmed_by_user"
                if had_ov or had_cf_fact:
                    target.get("confirmed_overrides", {}).pop(k, None)
                    record = target.get("confirmation_records", {}).pop(k, None)
                    if k == "resolved_entity_jurisdiction" and record and record.get("reviewed_hold"):
                        target["human_review_hold"] = copy.deepcopy(record["reviewed_hold"])
                    narr_orig = target.get("narrative_facts", {}).get(k)
                    if narr_orig is not None:
                        target["facts"][k] = copy.deepcopy(narr_orig)
                    else:
                        target.get("facts", {}).pop(k, None)
                    removed.append(k)
            if removed:
                target["version"] += 1
                target["pending_wage"] = None
                target["last_departure_check"] = None
                target["last_response_status"] = "confirmation_withdrawn"
                target["invalidated_history"].append({
                    "at_utc": _now_iso(),
                    "reason": f"用户撤回已确认字段（{', '.join(removed)}），旧金额结果已失效，已恢复撤回前原始口径待重新核实。",
                })
            target["updated_at_utc"] = _now_iso()
            return removed

        _rollback(sess)
        _rollback(d)
        return copy.deepcopy(sess)


def add_dossier_reminder(
    dossier_id: str,
    *,
    category: str,
    title: str,
    due_date: str,
    notes: str = "",
) -> dict[str, Any]:
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    rem = {
        "reminder_id": f"rem-{uuid.uuid4().hex[:8]}",
        "category": category,
        "title": title,
        "due_date": due_date,
        "notes": notes,
        "delivery_channel": "本地档案页提醒（可随时撤回或删除；不触发外部短信/邮件发送）",
        "created_at_utc": _now_iso(),
    }
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.setdefault(did, _new_dossier(did))
        d["reminders"].append(rem)
        d["updated_at_utc"] = _now_iso()
        if did in _EPHEMERAL_SESSIONS:
            _EPHEMERAL_SESSIONS[did]["reminders"] = copy.deepcopy(d["reminders"])
    return rem


def delete_dossier_reminder(dossier_id: str, reminder_id: str) -> bool:
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        d = _DOSSIERS.get(did)
        if not d:
            return False
        before = len(d["reminders"])
        d["reminders"] = [r for r in d["reminders"] if r["reminder_id"] != reminder_id]
        d["updated_at_utc"] = _now_iso()
        if did in _EPHEMERAL_SESSIONS:
            _EPHEMERAL_SESSIONS[did]["reminders"] = copy.deepcopy(d["reminders"])
        return len(d["reminders"]) < before


def delete_paycheck_month(dossier_id: str, wage_period: str) -> bool:
    did = (dossier_id or "wrk_default").strip() or "wrk_default"
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        removed = False
        for store in (_DOSSIERS, _EPHEMERAL_SESSIONS):
            d = store.get(did)
            if d and d["monthly_paychecks"].pop(wage_period, None) is not None:
                d["updated_at_utc"] = _now_iso()
                removed = True
        return removed


def delete_dossier(dossier_id: str) -> bool:
    did = (dossier_id or "").strip()
    try:
        from . import grounded_advisor
        grounded_advisor.evict_session(did)
    except Exception:
        pass
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        r1 = _DOSSIERS.pop(did, None) is not None
        r2 = _EPHEMERAL_SESSIONS.pop(did, None) is not None
        return r1 or r2


def clear_all_dossiers() -> int:
    try:
        from . import grounded_advisor
        grounded_advisor.clear_sessions()
    except Exception:
        pass
    with _LOCK:
        _DOSSIERS, _EPHEMERAL_SESSIONS = _stores()
        n = max(len(_DOSSIERS), len(_EPHEMERAL_SESSIONS))
        _DOSSIERS.clear()
        _EPHEMERAL_SESSIONS.clear()
        return n
