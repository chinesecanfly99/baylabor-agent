"""Repeatable Headless Microsoft Edge E2E + Real Word Export + Cropped Screenshot Verification for BayLabor Guard v3.2.

Uses ONLY local synthetic data, runs offline (zero paid LLM keys), preserves production rate limiting,
and saves verified screenshots, downloaded sample .docx files, and a structured JSON report.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image
from playwright.sync_api import sync_playwright

REPO_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = REPO_DIR.parent
SAMPLE_DIR = REPO_DIR / "data" / "sample_files"
SCREENSHOT_DIR = PROJECT_ROOT / "submission" / "v3_2" / "screenshots"
DOCX_OUT_DIR = PROJECT_ROOT / "submission" / "v3_2" / "sample_outputs"
REPORT_JSON = REPO_DIR / "eval_v2" / "reports" / "v3_2_browser_e2e_report.json"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
VENV_PY = REPO_DIR / ".venv" / "Scripts" / "python.exe"
PORT = 8732
BASE_URL = f"http://127.0.0.1:{PORT}"


def _read_docx_text(path: Path) -> str:
    with ZipFile(path) as zf:
        return "".join(ElementTree.fromstring(zf.read("word/document.xml")).itertext())


def _wait_health(timeout_s: float = 20.0) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/health", timeout=2) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(0.35)
    raise RuntimeError("Local BayLabor v3.2 server failed to become healthy in time")


def _crop_highlight(src_png: Path, dst_png: Path, box_ratio: tuple[float, float, float, float]) -> None:
    """Create a readable zoomed crop for presentation slides (avoiding unreadable shrunk full-screen captures)."""
    img = Image.open(src_png)
    w, h = img.size
    left = int(w * box_ratio[0])
    top = int(h * box_ratio[1])
    right = int(w * box_ratio[2])
    bottom = int(h * box_ratio[3])
    cropped = img.crop((left, top, right, bottom))
    cropped.save(dst_png)


def main() -> int:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    DOCX_OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_DIR / "src")
    for k in ("SCNET_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ARB_LLM_API_KEY"):
        env.pop(k, None)

    server = subprocess.Popen(
        [str(VENV_PY), "-m", "uvicorn", "baylabor.api:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(REPO_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    results: dict = {"base_url": BASE_URL, "checks": [], "docx_checks": [], "screenshots": [], "console_errors": []}
    try:
        health = _wait_health()
        results["health"] = health
        assert health.get("version") == "3.3.0" and "v3.3" in health.get("service", ""), health

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)

            # ==================== DESKTOP CONTEXT (1440 x 900) ====================
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = ctx.new_page()
            page.on("pageerror", lambda err: results["console_errors"].append(f"pageerror: {err}"))
            page.on("console", lambda m: results["console_errors"].append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            # 1. Home, Temporary Mode Default & Bilingual / Traditional Parity
            page.goto(BASE_URL, wait_until="networkidle")
            mode_txt = page.locator("#stripModePill").inner_text()
            save_checked = page.locator("#chkSaveConsent").is_checked()
            page.screenshot(path=str(SCREENSHOT_DIR / "01_desktop_home_v32.png"))
            results["screenshots"].append("01_desktop_home_v32.png")

            # Switch zh-HK & en without changing region
            page.select_option("#langSel", "zh-HK")
            hk_brand = page.locator("#uiBrand").inner_text()
            page.select_option("#langSel", "en")
            en_hero = page.locator("#heroTitle").inner_text()
            page.screenshot(path=str(SCREENSHOT_DIR / "01b_desktop_home_en_v32.png"))
            results["screenshots"].append("01b_desktop_home_en_v32.png")
            page.select_option("#langSel", "zh-CN")

            c1_ok = ("临时模式" in mode_txt) and (not save_checked) and ("灣勞智核" in hk_brand) and ("Your company has HR" in en_hero)
            results["checks"].append({
                "id": "E2E-01-HOME-TEMP-MODE-I18N",
                "passed": c1_ok,
                "detail": {"mode_pill": mode_txt, "save_checked_default": save_checked, "zh_hk_brand": hk_brand, "en_hero": en_hero},
            })

            # 2. Main Shenzhen Journey + 16k Conflict + Checklist DOCX + 16k Report DOCX + 12k 3rd-Doc Reopen + 12k Report DOCX + Withdraw
            page.select_option("#regionSel", "PRC")
            page.select_option("#citySel", "深圳")
            page.fill("#chatInput", "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？")
            page.click("#btnSend")
            page.wait_for_selector("text=30,000", timeout=8000)
            quick_btns = page.locator(".quick-choice-row .qchip").count()
            formula_toggles = page.locator("details.formula-det").count()
            page.screenshot(path=str(SCREENSHOT_DIR / "02_sz_turn1_discovery_v32.png"))
            results["screenshots"].append("02_sz_turn1_discovery_v32.png")

            # Upload 16,000 payslip (triggers conflict pause!)
            page.set_input_files("#workerFileInput", str(SAMPLE_DIR / "工资单_2026_11.txt"))
            page.fill("#chatInput", "请用这份工资单继续核算离职补偿。")
            page.click("#btnSend")
            page.wait_for_selector("text=16000", timeout=8000)
            formal_disabled_16k = page.locator("#btnExportFormal").is_disabled()
            page.screenshot(path=str(SCREENSHOT_DIR / "03_conflict_pause_16k_v32.png"))
            results["screenshots"].append("03_conflict_pause_16k_v32.png")

            # Download Missing Evidence Checklist DOCX while paused
            with page.expect_download() as dl_chk:
                page.click("#btnExportMissing")
            chk_path = DOCX_OUT_DIR / "01_BayLabor_v3.2_待补证清单_16k冲突暂停.docx"
            dl_chk.value.save_as(str(chk_path))
            chk_txt = _read_docx_text(chk_path).replace(",", "")
            results["docx_checks"].append({
                "file": chk_path.name,
                "passed": ("16000" in chk_txt and "10000" in chk_txt and "月薪" in chk_txt and "老板审批" not in chk_txt),
                "chars": len(chk_txt),
            })

            # Pick 16000 & confirm -> recompute 48,000 -> Download Report v1
            page.locator("#cardsMount button", has_text="16000").first.click()
            page.locator("#cardsMount button", has_text="确认全部所选并恢复原任务").click()
            page.wait_for_selector("text=48,000", timeout=8000)
            formal_enabled_48k = not page.locator("#btnExportFormal").is_disabled()
            with page.expect_download() as dl_48k:
                page.click("#btnExportFormal")
            rep48_path = DOCX_OUT_DIR / "02_BayLabor_v3.2_个人权益核查报告_48k确认版.docx"
            dl_48k.value.save_as(str(rep48_path))
            rep48_txt = _read_docx_text(rep48_path)
            results["docx_checks"].append({
                "file": rep48_path.name,
                "passed": ("48,000" in rep48_txt and "v3.2" in rep48_txt and "老板审批" not in rep48_txt and "雇主总成本" not in rep48_txt),
                "chars": len(rep48_txt),
            })

            # Upload 3rd contradicting slip (更正工资单.txt = 12,000) -> MUST reopen conflict with ALL 3 candidates!
            page.set_input_files("#workerFileInput", str(SAMPLE_DIR / "更正工资单.txt"))
            page.fill("#chatInput", "这是更正后的工资单，请重新核算离职补偿。")
            page.click("#btnSend")
            page.wait_for_selector("text=12000", timeout=8000)
            formal_disabled_12k = page.locator("#btnExportFormal").is_disabled()
            cards_txt_3cand = page.locator("#cardsMount").inner_text()
            has_all_3 = all(v in cards_txt_3cand.replace(",", "") for v in ("10000", "16000", "12000"))
            page.screenshot(path=str(SCREENSHOT_DIR / "04_third_doc_reopen_12k_v32.png"))
            results["screenshots"].append("04_third_doc_reopen_12k_v32.png")
            _crop_highlight(
                SCREENSHOT_DIR / "04_third_doc_reopen_12k_v32.png",
                SCREENSHOT_DIR / "04_crop_conflict_3cands.png",
                (0.55, 0.16, 0.99, 0.88),
            )
            results["screenshots"].append("04_crop_conflict_3cands.png")

            # Confirm 12,000 -> recover to 36,000 -> human-readable withdraw label -> Download Report v2
            page.locator("#cardsMount button", has_text="12000").first.click()
            page.locator("#cardsMount button", has_text="确认全部所选并恢复原任务").click()
            page.wait_for_selector("text=36,000", timeout=8000)
            wd_btn_txt = page.locator("#cardsMount button", has_text="撤回").first.inner_text()
            with page.expect_download() as dl_36k:
                page.click("#btnExportFormal")
            rep36_path = DOCX_OUT_DIR / "03_BayLabor_v3.2_个人权益核查报告_36k更正版.docx"
            dl_36k.value.save_as(str(rep36_path))
            rep36_txt = _read_docx_text(rep36_path)
            results["docx_checks"].append({
                "file": rep36_path.name,
                "passed": ("36,000" in rep36_txt and "48,000" not in rep36_txt and "v3.2" in rep36_txt),
                "chars": len(rep36_txt),
            })

            # Withdraw confirmation -> re-locks export cleanly
            page.locator("#cardsMount button", has_text="撤回").first.click()
            page.wait_for_selector("text=已撤回对", timeout=8000)
            formal_disabled_after_wd = page.locator("#btnExportFormal").is_disabled()

            c2_ok = (
                quick_btns >= 4
                and formula_toggles >= 1
                and formal_disabled_16k
                and formal_enabled_48k
                and formal_disabled_12k
                and has_all_3
                and ("月薪基数" in wd_btn_txt and "monthly_wage" not in wd_btn_txt)
                and formal_disabled_after_wd
            )
            results["checks"].append({
                "id": "E2E-02-SZ-CONFLICT-3RD-DOC-RECOVER-WITHDRAW",
                "passed": c2_ok,
                "detail": {
                    "quick_choice_btns": quick_btns,
                    "formula_toggles": formula_toggles,
                    "formal_disabled_16k": formal_disabled_16k,
                    "formal_enabled_48k": formal_enabled_48k,
                    "formal_disabled_12k": formal_disabled_12k,
                    "has_all_3_candidates": has_all_3,
                    "withdraw_btn_label": wd_btn_txt,
                    "formal_disabled_after_wd": formal_disabled_after_wd,
                },
            })

            # 3. Monthly Paycheck: Invalid 2026-13 preserves form, unsaved form 8000 + upload 7500 merges in 1 step, 1.5d -> 551.72 positive wording!
            page.click("#btnNewDossier")
            page.select_option("#regionSel", "PRC")
            page.select_option("#citySel", "深圳")
            page.click("#tab-paycheck")
            page.fill("#pkPeriod", "2026-13")
            page.fill("#pkContractBase", "8000")
            page.click("#btnPkSubmit")
            page.wait_for_timeout(300)
            preserved_cb = page.locator("#pkContractBase").input_value()

            # Valid period 2026-11 + unsaved contract_basic=8000 + immediate upload 2026-11_工资单.txt (7500)!
            page.fill("#pkPeriod", "2026-11")
            page.set_input_files("#pkFileInput", str(SAMPLE_DIR / "2026-11_工资单.txt"))
            page.wait_for_selector("text=500.00", timeout=8000)

            # Add 1.5 days absence -> verify 551.72 & positive phrasing (NO -51.72!)
            page.select_option("#pkAttendanceStatus", "has_absence")
            page.fill("#pkAbsenceDays", "1.5")
            page.click("#btnPkSubmit")
            page.wait_for_selector("text=551.72", timeout=8000)
            pk_txt = page.locator("#paycheckResultMount").inner_text()
            page.screenshot(path=str(SCREENSHOT_DIR / "05_paycheck_551_72_v32.png"))
            results["screenshots"].append("05_paycheck_551_72_v32.png")
            _crop_highlight(
                SCREENSHOT_DIR / "05_paycheck_551_72_v32.png",
                SCREENSHOT_DIR / "05_crop_paycheck_card.png",
                (0.49, 0.08, 0.99, 0.88),
            )
            results["screenshots"].append("05_crop_paycheck_card.png")

            c3_ok = (preserved_cb == "8000") and ("551.72" in pk_txt) and ("51.72" in pk_txt) and ("-51.72" not in pk_txt)
            results["checks"].append({
                "id": "E2E-03-PAYCHECK-INVALID-MONTH-UNSAVED-UPLOAD-551_72",
                "passed": c3_ok,
                "detail": {"preserved_cb_after_2026_13": preserved_cb, "has_551_72": "551.72" in pk_txt, "no_neg_51_72": "-51.72" not in pk_txt},
            })

            # 4. HK 468 Replacement (B12) + Knowledge vs Privacy Zero-Ad Isolation + Clear-All
            page.click("#tab-advisor")
            page.click("#btnNewDossier")
            page.select_option("#regionSel", "HK")
            page.fill("#chatInput", "我在香港同一雇主新入职首四个完整周，已计应计缺勤，2026-03-01起算，工时14/18/20/18和18/18/20/14，是否满足468？")
            page.click("#btnSend")
            page.wait_for_selector("text=14/18/20/18", timeout=8000)
            page.fill("#chatInput", "刚才有误，正确记录只有一组，首四个完整周逐周是 18/18/18/18，请重新核查。")
            page.click("#btnSend")
            page.wait_for_selector("text=18/18/18/18", timeout=8000)
            hk_cards_txt = page.locator("#cardsMount").inner_text()
            page.screenshot(path=str(SCREENSHOT_DIR / "06_hk_468_corrected_v32.png"))
            results["screenshots"].append("06_hk_468_corrected_v32.png")

            page.click("#tab-knowledge")
            knw_has_mock = page.locator("#standaloneSponsorMockup").is_visible()
            page.click("#tab-privacy")
            priv_txt = page.locator("#view-privacy").inner_text()
            priv_no_sponsor = ("赞助位" not in priv_txt)
            page.click("#btnClearAll")
            page.wait_for_timeout(400)
            dos_count_after_clear = page.locator(".dos-item").count()

            c4_ok = (
                ("72" in hk_cards_txt and "14/18/20/18" not in hk_cards_txt)
                and knw_has_mock
                and priv_no_sponsor
                and dos_count_after_clear == 1
            )
            results["checks"].append({
                "id": "E2E-04-HK468-REPLACE-AD-BOUNDARY-CLEARALL",
                "passed": c4_ok,
                "detail": {
                    "hk_has_72_not_old_14": ("72" in hk_cards_txt and "14/18/20/18" not in hk_cards_txt),
                    "knowledge_has_static_mockup": knw_has_mock,
                    "privacy_zero_sponsor": priv_no_sponsor,
                    "dossiers_after_clear": dos_count_after_clear,
                },
            })
            ctx.close()

            # ==================== MOBILE CONTEXT (390 x 844) ====================
            mctx = browser.new_context(viewport={"width": 390, "height": 844})
            mpage = mctx.new_page()
            mpage.on("pageerror", lambda err: results["console_errors"].append(f"mobile pageerror: {err}"))
            mpage.goto(BASE_URL, wait_until="networkidle")
            box = mpage.locator("#chatInput").bounding_box()
            overflow_home = mpage.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            mpage.screenshot(path=str(SCREENSHOT_DIR / "07_mobile_first_screen_v32.png"))
            results["screenshots"].append("07_mobile_first_screen_v32.png")

            mpage.select_option("#regionSel", "PRC")
            mpage.select_option("#citySel", "深圳")
            mpage.fill("#chatInput", "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？")
            mpage.click("#btnSend")
            mpage.wait_for_selector("text=30,000", timeout=8000)
            mpage.locator("#panelCards").scroll_into_view_if_needed()
            overflow_res = mpage.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            mpage.screenshot(path=str(SCREENSHOT_DIR / "08_mobile_result_v32.png"))
            results["screenshots"].append("08_mobile_result_v32.png")

            c5_ok = (box is not None and box["y"] < 500) and (overflow_home <= 2) and (overflow_res <= 2)
            results["checks"].append({
                "id": "E2E-05-MOBILE-390x844-FIRST-SCREEN-ERGONOMICS",
                "passed": c5_ok,
                "detail": {"chat_input_y_px": round(box["y"], 1) if box else None, "overflow_home_px": overflow_home, "overflow_res_px": overflow_res},
            })
            mctx.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()

    all_passed = (
        all(c["passed"] for c in results["checks"])
        and all(d["passed"] for d in results["docx_checks"])
        and len(results["console_errors"]) == 0
    )
    results["all_passed"] = all_passed
    REPORT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
