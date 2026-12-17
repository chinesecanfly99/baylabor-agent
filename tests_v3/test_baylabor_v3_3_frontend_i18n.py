"""Frontend v3.3 English & Hong Kong Traditional i18n contract & conversion unit tests.

Strictly tests ONLY frontend modules (`ui_html.py` and `ui_i18n.py`) without touching any backend module.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from baylabor.ui_html import CONSOLE_HTML
from baylabor.ui_i18n import UI_I18N_JS


def test_v33_html_injects_i18n_and_preserves_all_core_ids():
    assert "__UI_I18N_JS__" not in CONSOLE_HTML
    assert "HK_PHRASE_RULES" in CONSOLE_HTML
    assert "enBuildAssistantReply" in CONSOLE_HTML
    for dom_id in (
        "regionSel", "citySel", "langSel", "btnLargeFont",
        "tab-advisor", "tab-paycheck", "tab-tools", "tab-knowledge", "tab-privacy",
        "heroTitle", "stripDossier", "stripRegion", "stripModePill", "dossierList",
        "chatFeed", "chatInput", "btnSend", "workerFileInput", "cardsMount",
        "btnExportFormal", "btnExportMissing", "pkPeriod", "pkContractBase",
        "pkSlipBase", "paycheckResultMount", "coachFeed", "offerOut",
        "knwBodyMount", "chkSaveConsent", "btnClearAll", "reminderListMount",
    ):
        assert f'id="{dom_id}"' in CONSOLE_HTML, f"Missing preserved DOM id: {dom_id}"


def test_v33_passes_ui_lang_on_consult_upload_and_report_docx():
    # 1. /api/v3/worker/consult-with-file FormData includes ui_lang
    assert 'fd.append("ui_lang", currentLang);' in CONSOLE_HTML
    # 2. /api/v3/worker/consult JSON payload includes ui_lang
    assert "ui_lang: currentLang" in CONSOLE_HTML
    # 3. /api/v3/worker/report.docx JSON body includes ui_lang (for BOTH personal_report & missing_checklist)
    assert "const body = {dossier_id: activeDossierId, export_kind: kind, ui_lang: currentLang};" in CONSOLE_HTML
    # 4. Localized download filenames exist for en, zh-HK, zh-CN
    assert "BayLabor_Personal_Labor_Rights_Report_EN.docx" in CONSOLE_HTML
    assert "BayLabor_Missing_Evidence_Checklist_EN.docx" in CONSOLE_HTML
    assert "BayLabor_個人勞動權益核查報告_繁體.docx" in CONSOLE_HTML


def test_v33_hk_traditional_terminology_and_zero_polysemous_errors_via_node():
    """Execute actual JS `toHKTrad()` inside Node.js to verify idiomatic HK terms & zero Simp/Trad leaks."""
    node = shutil.which("node")
    assert node, "node is required to test JS i18n functions"
    script = (
        "let currentLang = 'zh-HK';\n"
        + UI_I18N_JS
        + """
        const samples = [
          "雇员与雇主签署雇佣合约，请核对工资单、代通知金、遣散费、强积金对冲与连续性合约，差额待核实。",
          "上传文件后出现跨文档冲突，已暂停导出个人劳动权益核查报告，请先复核再恢复。",
          "确认后即可查看最后工作日之后的剩余年假与银行发薪流水，严禁用于隐私定向广告。",
          "检测到新上传凭证 [payslip:更正工资单.txt] 与未写档案记录，请确认最终采信值并核对公司注册地。"
        ];
        const out = samples.map(toHKTrad);
        console.log(JSON.stringify(out));
        """
    )
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(script)
        tmp_path = Path(f.name)
    try:
        proc = subprocess.run([node, str(tmp_path)], capture_output=True, text=True, check=True, encoding="utf-8")
        joined = proc.stdout
        for required_hk in (
            "僱員", "僱主", "僱傭合約", "糧單", "代通知金", "遣散費",
            "強積金", "對沖", "連續性合約", "尚待核實", "上載", "衝突",
            "匯出", "覆核", "恢復", "最後工作日", "之後", "剩餘", "銀行出糧紀錄", "私隱",
            "更正工资单.txt", "未寫檔案", "採信值", "註冊地",
        ):
            assert required_hk in joined, f"Missing natural HK term: {required_hk} in {joined}"
        assert "更正糧單.txt" not in joined, f"Filename was erroneously translated in {joined}"
        # Zero leaked simplified characters outside the preserved filename
        cleaned = joined.replace("更正工资单.txt", "")
        for forbidden_simp in ("雇", "资", "费", "积", "续", "实", "传", "导", "复", "后", "余", "隐", "银", "发", "档", "采", "并", "吗", "础"):
            assert forbidden_simp not in cleaned, f"Leaked Simplified char {forbidden_simp!r} in {cleaned}"
    finally:
        tmp_path.unlink(missing_ok=True)


def test_v33_ui_script_passes_node_syntax_check():
    node = shutil.which("node")
    assert node, "node is required"
    m = re.search(r"<script>(.*)</script>", CONSOLE_HTML, re.S)
    assert m is not None
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
        f.write(m.group(1))
        tmp_path = Path(f.name)
    try:
        proc = subprocess.run([node, "--check", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
        assert proc.returncode == 0, proc.stderr
    finally:
        tmp_path.unlink(missing_ok=True)
