"""Isolated Local-Copy Headless Microsoft Edge E2E for BayLabor Guard v3.3 (English & HK Traditional Frontend).

Per v3.3 English and Hong Kong Traditional UI review (document 14):
- Snapshots `repo_v2/src` & `repo_v2/data` into an isolated local temp copy before starting uvicorn
  (zero interference with parallel backend edits, zero modification of backend code or existing tests).
- Verifies BOTH Desktop (1440x900) and Mobile (390x844) across `en`, `zh-HK`, and `zh-CN`:
  1. `ui_lang` transmitted on `/api/v3/worker/consult`, `/api/v3/worker/consult-with-file` (FormData),
     and `/api/v3/worker/report.docx` (both `personal_report` & `missing_checklist`) with localized filenames.
  2. Shenzhen 10000 -> 16000 -> 12000 pause -> confirm -> reopen -> confirm -> withdraw in English,
     including verbatim preservation of filenames & user text.
  3. Live cross-language switch (`en -> zh-HK -> zh-CN -> en`) preserving half-typed chat draft,
     pending attachment/conflict choice, dossier region (zh-HK NEVER switches PRC to HK!), and firing 0 API calls.
  4. HK Traditional (`zh-HK`) idiomatic terms, HK '468' hours check & severance-inquiry-only (no assumed redundancy).
  5. Monthly Paycheck health check (551.72 / 51.72) + half-filled form preservation across language switches.
  6. Coach, Offer Compare, Public Guides (localized sponsor slot), Privacy/Reminders (zero ads), and normal zh-CN flow.
  7. Mobile 390x844 in BOTH `en` and `zh-HK` with 0px horizontal overflow and 0 browser console errors.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = REPO_DIR.parent
SAMPLE_DIR = REPO_DIR / "data" / "sample_files"
OUT_DIR = PROJECT_ROOT / "review_v33_15"
SHOT_DIR = OUT_DIR / "screenshots"
REPORT_JSON = OUT_DIR / "v3_3_frontend_e2e_report.json"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
VENV_PY = REPO_DIR / ".venv" / "Scripts" / "python.exe"
PORT = 8733
BASE_URL = f"http://127.0.0.1:{PORT}"


def _wait_health(timeout_s: float = 20.0) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/health", timeout=2) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.35)
    raise RuntimeError("Isolated local copy server failed to start")


def _wait_inner_text(page, selector: str, needle: str, timeout_ms: int = 8000) -> None:
    page.wait_for_function(
        "([sel, txt]) => { const el = document.querySelector(sel); return Boolean(el && el.innerText.includes(txt)); }",
        arg=[selector, needle],
        timeout=timeout_ms,
    )


def _make_isolated_copy() -> Path:
    tmp_root = Path(tempfile.mkdtemp(prefix="baylabor_v33_fe_copy_"))
    shutil.copytree(REPO_DIR / "src", tmp_root / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(REPO_DIR / "data", tmp_root / "data")
    return tmp_root


def main() -> int:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    iso_dir = _make_isolated_copy()

    env = dict(os.environ)
    env["PYTHONPATH"] = str(iso_dir / "src")
    for k in ("SCNET_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ARB_LLM_API_KEY"):
        env.pop(k, None)

    server = subprocess.Popen(
        [str(VENV_PY), "-m", "uvicorn", "baylabor.api:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(iso_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    results: dict = {
        "isolated_copy_dir": str(iso_dir),
        "base_url": BASE_URL,
        "ui_lang_wire_audit": [],
        "checks": [],
        "screenshots": [],
        "console_errors": [],
    }

    try:
        health = _wait_health()
        results["health"] = health

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)

            # ==================== DESKTOP CONTEXT (1440 x 900) ====================
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = ctx.new_page()
            page.on("pageerror", lambda err: results["console_errors"].append(f"pageerror: {err}"))
            page.on("console", lambda m: results["console_errors"].append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            # Passive wire inspector: record `ui_lang` on /consult, /consult-with-file (FormData), /report.docx
            page.add_init_script("""
            window.__v33WireLog = [];
            const _origFetch = window.fetch.bind(window);
            window.fetch = function(input, init){
              const url = typeof input === "string" ? input : (input && input.url) || "";
              if(url.includes("/api/v3/worker/")){
                const entry = {method: (init && init.method) || "GET", path: url, ui_lang: null};
                const body = init && init.body;
                if(body instanceof FormData){
                  entry.ui_lang = body.get("ui_lang");
                  entry.has_file = body.has("file");
                } else if(typeof body === "string" && body.startsWith("{")){
                  try {
                    const obj = JSON.parse(body);
                    entry.ui_lang = obj.ui_lang || null;
                    if("export_kind" in obj) entry.export_kind = obj.export_kind;
                  } catch(_e){}
                }
                window.__v33WireLog.push(entry);
              }
              return _origFetch(input, init);
            };
            """)

            page.goto(BASE_URL, wait_until="networkidle")

            # --- CHECK 1: Full English Shenzhen 10000 -> 16000 -> 12000 + Pause/Confirm/Withdraw + Live Switch Preservation ---
            page.select_option("#langSel", "en")
            page.select_option("#regionSel", "PRC")
            sz_city_label = page.locator("#citySel option[value='深圳']").inner_text()
            page.select_option("#citySel", "深圳")

            en_story = "I've worked in Shenzhen for three years. My monthly salary is CNY 10000. My employer offered me CNY 30000 to leave. Should I accept?"
            page.fill("#chatInput", en_story)
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "30,000")

            cards_en_t1 = page.locator("#cardsMount").inner_text()
            chat_en_t1 = page.locator("#chatFeed").inner_text()
            t1_has_en_detail = (
                "Conditional comparison" in cards_en_t1
                and "Mutually Exclusive" in cards_en_t1
                and "Your statement (unverified)" in cards_en_t1
                and en_story in chat_en_t1
            )

            # Upload 16,000 payslip via /consult-with-file (FormData with ui_lang="en")
            page.set_input_files("#workerFileInput", str(SAMPLE_DIR / "工资单_2026_11.txt"))
            page.fill("#chatInput", "Please verify this payslip and recalculate.")
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "16000")
            formal_disabled_16k = page.locator("#btnExportFormal").is_disabled()

            # Download Missing Evidence Checklist in EN -> verify filename & ui_lang
            with page.expect_download() as dl_chk:
                page.click("#btnExportMissing")
            chk_filename = dl_chk.value.suggested_filename

            # Confirm 16,000 -> verify 48,000 -> Download Personal Report in EN
            page.locator("#cardsMount button", has_text="16000").first.click()
            page.locator("#cardsMount button", has_text="Confirm Selected & Resume").click()
            _wait_inner_text(page, "#cardsMount", "48,000")
            with page.expect_download() as dl_rep:
                page.click("#btnExportFormal")
            rep_filename = dl_rep.value.suggested_filename

            # Upload 3rd contradicting slip (更正工资单.txt = 12,000) -> MUST reopen with ALL 3 candidates in English
            page.set_input_files("#workerFileInput", str(SAMPLE_DIR / "更正工资单.txt"))
            page.fill("#chatInput", "Here is the revised payslip for November.")
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "12000")
            cards_3cand_en = page.locator("#cardsMount").inner_text()
            has_3cands_en = (
                "Your original statement" in cards_3cand_en
                and "工资单_2026_11.txt" in cards_3cand_en
                and "更正工资单.txt" in cards_3cand_en
                and "12000" in cards_3cand_en
            )
            page.screenshot(path=str(SHOT_DIR / "01_en_conflict_3cands_desktop.png"))
            results["screenshots"].append("01_en_conflict_3cands_desktop.png")

            # LIVE CROSS-LANGUAGE SWITCH PRESERVATION TEST (ZERO API calls, keeps choice, draft, pending file & PRC/SZ region!)
            page.locator("#cardsMount button", has_text="12000").first.click()
            draft_msg = "Unsent draft note — must survive language switches!"
            page.fill("#chatInput", draft_msg)
            page.set_input_files("#workerFileInput", str(SAMPLE_DIR / "2026-10_工资单.txt"))
            calls_before_switch = page.evaluate("window.__v33WireLog.length")

            page.select_option("#langSel", "zh-HK")
            page.wait_for_timeout(200)
            region_after_hk_lang = page.locator("#regionSel").input_value()
            city_after_hk_lang = page.locator("#citySel").input_value()
            cards_3cand_hk = page.locator("#cardsMount").inner_text()
            page.screenshot(path=str(SHOT_DIR / "02_zhhk_conflict_3cands_desktop.png"))
            results["screenshots"].append("02_zhhk_conflict_3cands_desktop.png")

            page.select_option("#langSel", "zh-CN")
            page.select_option("#langSel", "en")
            calls_after_switch = page.evaluate("window.__v33WireLog.length")
            draft_survived = page.locator("#chatInput").input_value() == draft_msg
            file_bar_survived = "2026-10_工资单.txt" in page.locator("#fileBarText").inner_text()
            choice_survived = "btn-teal" in (page.locator("#cardsMount button", has_text="12000").first.get_attribute("class") or "")
            page.click("#fileBar button")  # clear temporary attachment before confirming
            page.fill("#chatInput", "")

            # Confirm 12,000 -> verify 36,000 -> Withdraw -> verify paused & locked
            page.locator("#cardsMount button", has_text="Confirm Selected & Resume").click()
            _wait_inner_text(page, "#cardsMount", "36,000")
            wd_txt_en = page.locator("#cardsMount button", has_text="Withdraw").first.inner_text()
            page.locator("#cardsMount button", has_text="Withdraw").first.click()
            _wait_inner_text(page, "#cardsMount", "Paused")
            locked_after_wd = page.locator("#btnExportFormal").is_disabled()

            c1_ok = (
                sz_city_label == "Shenzhen"
                and t1_has_en_detail
                and formal_disabled_16k
                and chk_filename == "BayLabor_Missing_Evidence_Checklist_EN.docx"
                and rep_filename == "BayLabor_Personal_Labor_Rights_Report_EN.docx"
                and has_3cands_en
                and calls_before_switch == calls_after_switch
                and region_after_hk_lang == "PRC"
                and city_after_hk_lang == "深圳"
                and ("憑證" in cards_3cand_hk and "工资单_2026_11.txt" in cards_3cand_hk and "更正工资单.txt" in cards_3cand_hk and "更正糧單.txt" not in cards_3cand_hk and "未寫档案" not in page.locator("#stripModePill").inner_text())
                and draft_survived
                and file_bar_survived
                and choice_survived
                and ("Monthly Wage Base" in wd_txt_en)
                and locked_after_wd
            )
            results["checks"].append({
                "id": "V33-FE-01-EN-SZ-10K-16K-12K-SWITCH-PRESERVE-WITHDRAW",
                "passed": c1_ok,
                "detail": {
                    "city_label_en": sz_city_label,
                    "t1_has_en_detail": t1_has_en_detail,
                    "chk_filename": chk_filename,
                    "rep_filename": rep_filename,
                    "has_3cands_en": has_3cands_en,
                    "zero_api_calls_on_lang_switch": calls_before_switch == calls_after_switch,
                    "zh_hk_kept_prc_sz": (region_after_hk_lang, city_after_hk_lang),
                    "draft_survived": draft_survived,
                    "file_bar_survived": file_bar_survived,
                    "choice_survived": choice_survived,
                    "withdraw_btn_en": wd_txt_en,
                    "locked_after_wd": locked_after_wd,
                },
            })

            # --- CHECK 2: Hong Kong Traditional (zh-HK) Severance Inquiry Only + HK 468 Hours -> Switch to EN ---
            page.click("#btnNewDossier")
            page.select_option("#langSel", "zh-HK")
            page.select_option("#regionSel", "HK")
            hk_sp_q = "我在香港工作，2022-05-01入職，2026-08-01離職，月薪 HKD 22000。請問我有遣散費嗎？"
            page.fill("#chatInput", hk_sp_q)
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "Cap.57")
            hk_sp_cards_zhhk = page.locator("#cardsMount").inner_text()
            page.screenshot(path=str(SHOT_DIR / "03_zhhk_hk_sp_inquiry.png"))
            results["screenshots"].append("03_zhhk_hk_sp_inquiry.png")

            # Also verify zh-HK Word export filename & ui_lang="zh-HK" wire transmission
            with page.expect_download() as dl_hk_chk:
                page.click("#btnExportMissing")
            hk_chk_filename = dl_hk_chk.value.suggested_filename

            page.select_option("#langSel", "en")
            page.wait_for_timeout(150)
            hk_sp_cards_en = page.locator("#cardsMount").inner_text()
            page.screenshot(path=str(SHOT_DIR / "03b_en_hk_sp_inquiry.png"))
            results["screenshots"].append("03b_en_hk_sp_inquiry.png")

            # HK 468 Hours Compare
            page.click("#btnNewDossier")
            page.select_option("#langSel", "zh-HK")
            page.select_option("#regionSel", "HK")
            page.fill("#chatInput", "我在香港同一僱主新入職首四個完整週，已計應計缺勤，2026-03-01起算，工時14/18/20/18和18/18/20/14，是否滿足468？")
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "14/18/20/18")
            hk_468_zhhk = page.locator("#cardsMount").inner_text()
            page.select_option("#langSel", "en")
            page.wait_for_timeout(150)
            hk_468_en = page.locator("#cardsMount").inner_text()
            hk_468_chat_en = page.locator("#chatFeed").inner_text()
            page.screenshot(path=str(SHOT_DIR / "04_en_hk_468_table.png"))
            results["screenshots"].append("04_en_hk_468_table.png")

            c2_ok = (
                ("遣散費" in hk_sp_cards_zhhk and "僱員" in hk_sp_cards_zhhk and "僱主" in hk_sp_cards_zhhk and "強積金" in hk_sp_cards_zhhk)
                and hk_chk_filename == "BayLabor_尚待補交憑證與核實清單_繁體.docx"
                and ("Inquiry Does Not Assume Redundancy" in hk_sp_cards_en and "2717 1771" in hk_sp_cards_en)
                and ("連續性合約" in hk_468_zhhk and "14/18/20/18" in hk_468_zhhk)
                and ("Continuous (468)" in hk_468_en and "Not Continuous" in hk_468_en)
                and ("does this payslip belong to" not in hk_468_chat_en)
            )
            results["checks"].append({
                "id": "V33-FE-02-ZHHK-EN-HK-SP-INQUIRY-AND-468",
                "passed": c2_ok,
                "detail": {
                    "zhhk_natural_terms": all(t in hk_sp_cards_zhhk for t in ("遣散費", "僱員", "僱主", "強積金")),
                    "zhhk_checklist_filename": hk_chk_filename,
                    "en_sp_no_assumed_redundancy": "Inquiry Does Not Assume Redundancy" in hk_sp_cards_en,
                    "en_468_table_rendered": ("Continuous (468)" in hk_468_en and "Not Continuous" in hk_468_en),
                },
            })

            # --- CHECK 3: Monthly Paycheck Health Check + Form Preservation Across zh-CN -> en -> zh-HK ---
            page.click("#btnNewDossier")
            page.select_option("#langSel", "zh-CN")
            page.select_option("#regionSel", "PRC")
            page.select_option("#citySel", "深圳")
            page.click("#tab-paycheck")
            page.fill("#pkPeriod", "2026-11")
            page.fill("#pkContractBase", "8000")
            page.fill("#pkSlipBase", "7500")
            page.fill("#pkReimb", "400")
            page.select_option("#pkAttendanceStatus", "has_absence")
            page.fill("#pkAbsenceDays", "1.5")
            page.fill("#pkAbsNote", "Personal leave 1.5d approved")
            page.click("#btnPkSubmit")
            _wait_inner_text(page, "#paycheckResultMount", "551.72")

            page.select_option("#langSel", "en")
            page.wait_for_timeout(150)
            pk_res_en = page.locator("#paycheckResultMount").inner_text()
            pk_form_kept_en = (
                page.locator("#pkPeriod").input_value() == "2026-11"
                and page.locator("#pkContractBase").input_value() == "8000"
                and page.locator("#pkAbsNote").input_value() == "Personal leave 1.5d approved"
            )
            page.screenshot(path=str(SHOT_DIR / "05_en_paycheck_recheck.png"))
            results["screenshots"].append("05_en_paycheck_recheck.png")

            page.select_option("#langSel", "zh-HK")
            page.wait_for_timeout(150)
            pk_res_hk = page.locator("#paycheckResultMount").inner_text()
            pk_lbl_hk = page.locator("#lblPkSb").inner_text()

            c3_ok = (
                pk_form_kept_en
                and ("551.72" in pk_res_en and "51.72 above actual gap" in pk_res_en and "Excluded from Wage Base" in pk_res_en)
                and ("糧單" in pk_lbl_hk and "糧單列示基本工資" in pk_res_hk)
            )
            results["checks"].append({
                "id": "V33-FE-03-PAYCHECK-I18N-LIVE-RERENDER-AND-FORM-PRESERVE",
                "passed": c3_ok,
                "detail": {
                    "form_kept_after_lang_switch": pk_form_kept_en,
                    "en_paycheck_has_551_72_and_reimb": ("551.72" in pk_res_en and "Excluded from Wage Base" in pk_res_en),
                    "zhhk_uses_liangdan": ("糧單" in pk_lbl_hk and "糧單列示基本工資" in pk_res_hk),
                },
            })

            # --- CHECK 4: Coach, Offer Compare, Public Guides, Privacy/Reminders & Normal zh-CN Flow ---
            page.select_option("#langSel", "en")
            page.click("#tab-tools")
            page.fill("#coachInput", "HR wants me to sign a voluntary resignation form today.")
            page.click("#btnCoachSend")
            _wait_inner_text(page, "#coachFeed", "Suggested Calm Reply Draft")
            page.fill("#ofABase", "28000"); page.fill("#ofAMonths", "13"); page.fill("#ofAHrs", "42"); page.fill("#ofAHouse", "10000")
            page.fill("#ofBBase", "22000"); page.fill("#ofBMonths", "14"); page.fill("#ofBHrs", "48")
            page.click("#btnOfferRun")
            _wait_inner_text(page, "#offerOut", "1 item missing")
            offer_en_ok = "1 item missing — not treated as 0" in page.locator("#offerOut").inner_text()

            page.click("#tab-knowledge")
            knw_en_ok = "May 1, 2025 Abolition of Mandatory MPF" in page.locator("#view-knowledge").inner_text()
            page.select_option("#langSel", "zh-HK")
            knw_hk_ok = "取消僱主強制性" in page.locator("#view-knowledge").inner_text() or "強積金" in page.locator("#view-knowledge").inner_text()

            page.click("#tab-privacy")
            priv_hk_txt = page.locator("#view-privacy").inner_text()
            priv_no_ad = "贊助位" not in priv_hk_txt and "Sponsor" not in priv_hk_txt
            page.fill("#remDate", "2026-12-31")
            page.fill("#remTitle", "Check 12-month payroll statements")
            page.click("#btnAddRem")
            _wait_inner_text(page, "#reminderListMount", "Check 12-month payroll statements")
            page.select_option("#langSel", "en")
            rem_en_ok = "Remove" in page.locator("#reminderListMount").inner_text()

            # Normal zh-CN flow sanity check
            page.select_option("#langSel", "zh-CN")
            page.click("#tab-advisor")
            page.click("#btnNewDossier")
            page.select_option("#regionSel", "PRC")
            page.select_option("#citySel", "深圳")
            page.fill("#chatInput", "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？")
            page.click("#btnSend")
            _wait_inner_text(page, "#cardsMount", "30,000")
            zh_cn_ok = "主动权益排查与核查结果" in page.locator("#cardsMount").inner_text()

            c4_ok = offer_en_ok and knw_en_ok and knw_hk_ok and priv_no_ad and rem_en_ok and zh_cn_ok
            results["checks"].append({
                "id": "V33-FE-04-COACH-OFFER-KNOWLEDGE-PRIVACY-AND-ZHCN-NORMAL",
                "passed": c4_ok,
                "detail": {
                    "offer_en_ok": offer_en_ok,
                    "knw_en_ok": knw_en_ok,
                    "knw_hk_ok": knw_hk_ok,
                    "priv_no_ad": priv_no_ad,
                    "rem_en_ok": rem_en_ok,
                    "zh_cn_ok": zh_cn_ok,
                },
            })

            # Wire audit check for `ui_lang` across ALL 3 endpoints!
            api_call_log = page.evaluate("window.__v33WireLog")
            consult_langs = [x["ui_lang"] for x in api_call_log if x["path"] == "/api/v3/worker/consult"]
            upload_langs = [x["ui_lang"] for x in api_call_log if x["path"] == "/api/v3/worker/consult-with-file"]
            report_calls = [x for x in api_call_log if x["path"] == "/api/v3/worker/report.docx"]
            wire_ok = (
                "en" in consult_langs and "zh-HK" in consult_langs and "zh-CN" in consult_langs
                and "en" in upload_langs
                and any(x.get("export_kind") == "missing_checklist" and x.get("ui_lang") == "en" for x in report_calls)
                and any(x.get("export_kind") == "personal_report" and x.get("ui_lang") == "en" for x in report_calls)
                and any(x.get("export_kind") == "missing_checklist" and x.get("ui_lang") == "zh-HK" for x in report_calls)
            )
            results["ui_lang_wire_audit"] = api_call_log
            results["checks"].append({
                "id": "V33-FE-05-UI-LANG-WIRE-CONTRACT-ALL-3-ENDPOINTS",
                "passed": wire_ok,
                "detail": {
                    "consult_ui_langs": list(dict.fromkeys(consult_langs)),
                    "upload_ui_langs": list(dict.fromkeys(upload_langs)),
                    "report_docx_calls": report_calls,
                },
            })
            ctx.close()

            # ==================== MOBILE CONTEXT (390 x 844) ====================
            mctx = browser.new_context(viewport={"width": 390, "height": 844})
            mpage = mctx.new_page()
            mpage.on("pageerror", lambda err: results["console_errors"].append(f"mobile pageerror: {err}"))
            mpage.goto(BASE_URL, wait_until="networkidle")

            mpage.select_option("#langSel", "en")
            mpage.wait_for_timeout(150)
            box_en = mpage.locator("#chatInput").bounding_box()
            ov_en_home = mpage.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            mpage.screenshot(path=str(SHOT_DIR / "06_mobile_390_en_home.png"))
            results["screenshots"].append("06_mobile_390_en_home.png")

            # Use a fresh dossier so mobile doesn't collide with desktop's paused wrk_main_1 on the same server
            mpage.click("#btnNewDossier")
            mpage.select_option("#regionSel", "PRC")
            mpage.select_option("#citySel", "深圳")
            mpage.fill("#chatInput", "I worked in Shenzhen for three years. My monthly salary is CNY 10000. My employer offered CNY 30000 to leave.")
            mpage.click("#btnSend")
            _wait_inner_text(mpage, "#cardsMount", "30,000")
            mpage.locator("#panelCards").scroll_into_view_if_needed()
            ov_en_res = mpage.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            mpage.screenshot(path=str(SHOT_DIR / "07_mobile_390_en_result.png"))
            results["screenshots"].append("07_mobile_390_en_result.png")

            mpage.select_option("#langSel", "zh-HK")
            mpage.wait_for_timeout(150)
            ov_hk_res = mpage.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            mpage.screenshot(path=str(SHOT_DIR / "08_mobile_390_zhhk_result.png"))
            results["screenshots"].append("08_mobile_390_zhhk_result.png")

            c6_ok = (box_en is not None and box_en["y"] < 520) and ov_en_home <= 2 and ov_en_res <= 2 and ov_hk_res <= 2
            results["checks"].append({
                "id": "V33-FE-06-MOBILE-390PX-EN-AND-ZHHK-ZERO-OVERFLOW",
                "passed": c6_ok,
                "detail": {
                    "en_chat_input_y_px": round(box_en["y"], 1) if box_en else None,
                    "overflow_en_home_px": ov_en_home,
                    "overflow_en_result_px": ov_en_res,
                    "overflow_zhhk_result_px": ov_hk_res,
                },
            })
            mctx.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()
        shutil.rmtree(iso_dir, ignore_errors=True)

    all_passed = all(c["passed"] for c in results["checks"]) and len(results["console_errors"]) == 0
    results["all_passed"] = all_passed
    REPORT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {k: v for k, v in results.items() if k != "ui_lang_wire_audit"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
