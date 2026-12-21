"""Real browser/ASGI with synthetic worker input, local MCP and no outbound lookup."""

import io
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
for key in list(os.environ):
    if key.startswith("BAYLABOR_") or key.endswith("API_KEY"):
        os.environ.pop(key)
from docx import Document
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from baylabor import live_lookup, service_mcp
from baylabor.api import app


def checks(api, browser, width, *, portal=False):
    errors = []
    consultations = []
    output = os.environ.get("ORDER_SHOTS")
    p = browser.new_page(
        viewport={"width": width, "height": 844 if width < 768 else 950},
        has_touch=width < 768,
        is_mobile=width < 768,
        device_scale_factor=3 if width == 390 else 1,
        locale="zh-CN",
        service_workers="block",
    )
    if portal:
        p.context.add_cookies(
            [{"name": "bl_signed", "value": "1", "url": "https://test.invalid/"}]
        )
    p.on("pageerror", lambda ex: errors.append(str(ex)))
    p.set_default_timeout(6500)

    def route(handler):
        req = handler.request
        url = urlsplit(req.url)
        if url.hostname != "test.invalid" or url.path == "/api/public/news":
            return handler.abort()
        if url.path.endswith("/consult"):
            consultations.append(url.path)
        headers = {
            k: v
            for k, v in req.headers.items()
            if k
            in (
                "content-type",
                "accept",
                "origin",
                "x-baylabor-pilot",
                "x-baylabor-space",
            )
        }
        res = api.request(
            req.method,
            url.path + ("?" + url.query if url.query else ""),
            content=req.post_data_buffer,
            headers=headers,
        )
        handler.fulfill(
            status=res.status_code,
            body=res.content,
            content_type=res.headers.get("content-type", "application/json"),
        )

    p.context.route("**/*", route)

    def shot(name):
        p.wait_for_timeout(230)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        if output:
            p.screenshot(path=Path(output) / f"{width}-{name}.png")

    def fresh():
        p.goto("https://test.invalid/", wait_until="networkidle")
        with p.expect_response("**/dossiers/region"):
            if p.is_visible("#compactArea"):
                p.select_option("#compactArea", "深圳")
            else:
                p.select_option("#regionSel", "PRC")
        p.wait_for_timeout(250)

    try:
        fresh()
        p.fill(
            "#chatInput",
            "我在深圳，10月工资同口径应付10000元，已经给了7000元，请算出差额，帮我写催付函并列出还缺的证据。",
        )
        p.click("#btnSend")
        p.get_by_text("还需要你确认 年份").wait_for()
        p.click("[data-bay=pausePay]")
        p.click("[data-bay=resumePay]")
        p.fill("#chatInput", "是2026年，口径一致。")
        p.click("#btnSend")
        p.get_by_text("已复算。确认月份", exact=False).wait_for()
        shot("chat")
        p.click("[data-suggest=project]")
        p.wait_for_selector("#pjAcceptPay")
        assert not p.input_value("#pjMonths")
        shot("review")
        p.click("#pjAcceptPay")
        assert p.input_value("#pjMonths") == "2026-10 10000 7000"
        p.click("#pjRun")
        p.wait_for_selector("#pjZip")
        shot("done")
        p.click("#pjTabDocs")
        p.locator("details").filter(has=p.locator("#pjLocal")).locator(
            "summary"
        ).click()
        if portal:
            p.click("#pjPortal")
            p.select_option("#pjQueue select", "demo")
            with p.expect_request("**/desk/pilot") as request:
                p.get_by_role("button", name="同意向所选机构分享以上分类").click()
            command = request.value.post_data_json
            assert (
                command["flags"] == []
                and command["org"] == "demo"
                and command["consent"]
            )
            expect(p.locator("#pjQueue")).to_contain_text("已提交分流")
            p.locator("#pjQueue").scroll_into_view_if_needed()
            shot("pilot")
            p.locator("#pjQueue").get_by_role("button", name="撤回").click()
            expect(p.locator("#pjQueue select")).to_be_visible()
            expect(p.locator("#pjQueue")).not_to_contain_text("已提交分流")
            assert not errors
            print("PASS", width, "synthetic login, referral and withdrawal")
            return
        expect(p.locator("#pjPortal")).to_have_count(0)
        p.check("#pjRisks")
        p.locator("#pjLocal").scroll_into_view_if_needed()
        shot("handoff")
        with p.expect_download() as handoff:
            p.click("#pjLocal")
        content = handoff.value.path().read_text("utf-8-sig")
        assert "交接单" in content and "内地" in content
        assert all(
            x not in content for x in ("10000", "7000", "2026", "催付函", "深圳")
        )
        p.click("#pjTabChecks")
        with p.expect_download() as dl:
            p.click("#pjZip")
        with ZipFile(dl.value.path()) as z:
            name = next(n for n in z.namelist() if "催付函" in n and n.endswith("docx"))
            doc = Document(io.BytesIO(z.read(name)))
            assert "3,000.00" in " ".join(x.text for x in doc.paragraphs)
            assert z.testzip() is None
        p.locator("details").filter(has=p.locator("#pjFollowDate")).locator(
            "summary"
        ).click()
        p.fill("#pjFollowDate", "2027-01-08")
        with p.expect_download() as cal:
            p.click("#pjFollowCalendar")
        raw = cal.value.path().read_text("utf8")
        assert "20270108" in raw and "7000" not in raw and "十月" not in raw
        p.click("#pjFollowReply")
        p.wait_for_selector("#pjIncoming")
        fresh()
        p.fill(
            "#chatInput", "2026年10月工资同口径应付10000元，已付7000元，请写催付函。"
        )
        p.click("#btnSend")
        p.locator(".bayPayPreview summary").last.wait_for()
        p.fill("#chatInput", "HR说周五会到账3000元")
        p.click("#btnSend")
        p.wait_for_selector("[data-bay=payKeep]")
        assert not p.locator("[data-bay=payExtra]").count()
        assert not p.locator("[data-bay=payText]").count()
        p.click("[data-bay=payKeep]")
        p.locator("[data-bay=payText]").wait_for(state="attached")
        p.fill("#chatInput", "今天又到账1000.25元")
        p.click("#btnSend")
        p.wait_for_selector("[data-bay=payExtra]")
        expect(p.locator("[data-bay=payExtra]")).to_contain_text("8000.25")
        shot("receipt")
        p.click("[data-bay=payExtra]")
        p.locator("[data-bay=payText]").wait_for(state="attached")
        p.locator(".bayPayPreview summary").last.click()
        p.locator("[data-bay=payText]").scroll_into_view_if_needed()
        shot("draft")
        with p.expect_download() as letter:
            p.click("[data-bay=payText]")
        raw = letter.value.path().read_text("utf-8-sig")
        assert all(x in raw for x in ("1,999.75", "8,000.25", "2026-10", "CNY"))
        assert "3,000.00" not in raw
        if width == 390:
            original = service_mcp.run

            async def unavailable(q, case):
                if q.kind == "letter":
                    raise TimeoutError()
                return await original(q, case)

            with patch.object(service_mcp, "run", unavailable):
                p.fill("#chatInput", "请再帮我写催付函")
                p.click("#btnSend")
                p.wait_for_selector("[data-bay=retryPay]")
                assert not p.locator("[data-bay=payText]").count()
                shot("outage")
            p.click("[data-bay=retryPay]")
            p.locator("[data-bay=payText]").wait_for(state="attached")
            expect(p.locator(".bayPayPreview").last).to_contain_text("1,999.75")
        fresh()
        p.click("#baySources")
        p.fill("#bay-contract", "劳动合同\n工作地点深圳\n月薪12000元\n试用期一个月")
        p.click("#bayVersions summary")
        p.set_input_files(
            "#bayPriorFile",
            {
                "name": "旧版.txt",
                "mimeType": "text/plain",
                "buffer": "劳动合同\n工作地点深圳\n月薪10000元\n试用期三个月".encode(),
            },
        )
        expect(p.locator("#bay-prior")).to_have_value(
            "劳动合同\n工作地点深圳\n月薪10000元\n试用期三个月"
        )
        p.click("#bayApply")
        p.wait_for_selector(".bayComparison .bayPair")
        assert "L3" in p.inner_text(".bayComparison")
        p.locator(".bayComparison").scroll_into_view_if_needed()
        shot("contracts")
        with p.expect_download() as dl:
            p.click("[data-bay=export]")
        txt = dl.value.path().read_text("utf8")
        assert all(x in txt for x in ("10000", "12000", "L3", "旧版", "新版"))
        fresh()
        p.click("#baySources")
        p.fill("#bay-listing", "岗位工程师\n工资10000元\n年终奖金两个月\n工作地点深圳")
        p.fill(
            "#bay-offer",
            "岗位工程师\n月薪10000元\n试用期底薪8000元\n年终奖只看绩效\n工作地点深圳",
        )
        p.click("#bayApply")
        pay = p.locator(".bayComparison details").filter(has_text="工资 · 招聘")
        pay.locator("summary").click()
        expect(pay).to_contain_text("试用期底薪8000元")
        expect(pay).to_contain_text("年终奖只看绩效")
        assert "L4" in pay.inner_text()
        pay.scroll_into_view_if_needed()
        shot("offer")
        with p.expect_download() as dl:
            p.click("[data-bay=export]")
        txt = dl.value.path().read_text("utf-8-sig")
        assert all(x in txt for x in ("8000", "绩效", "L4", "年终奖金两个月"))
        p.goto("https://test.invalid/community", wait_until="networkidle")
        p.click("#ask")
        p.fill("#subject", "测试工资")
        p.fill("#situation", "虚构的工资问题")
        p.click("#attach summary")
        p.fill("#material", "绝不转移附件")
        p.click("#attach summary")
        p.click("#privateAsk")
        preview = p.locator("label:has(+ #privateGo) textarea")
        assert preview.input_value() == "测试工资\n虚构的工资问题"
        preview.fill("本人确认带入的工资草稿")
        p.locator("#privateGo").scroll_into_view_if_needed()
        shot("forum")
        count = len(consultations)
        with p.context.expect_page(timeout=6000) as other:
            p.click("#privateGo")
        new = other.value
        expect(new.locator("#chatInput")).to_have_value(
            "本人确认带入的工资草稿", timeout=7000
        )
        assert "工资" not in new.url and "#bay-draft-" not in new.url
        assert len(consultations) == count and new.locator(".msg-u").count() == 0
        shot("forum-confirmed")
        new.close()
        fresh()
        p.click("#bayDesk")
        p.wait_for_selector("#pjPass", state="attached")
        p.fill("#pjGoal", "核对两个月的工资差额")
        p.locator("#pjEvent").evaluate("e=>e.closest('details').open=true")
        p.fill("#pjEvent", "2025-10-12")
        p.check("#pj-wages")
        p.locator("#pjMonths").evaluate("e=>e.closest('details').open=true")
        p.fill("#pjMonths", "2026-10 18000.25 15000\n2026-11 20000 22500.05")
        p.click("#pjRun")
        p.wait_for_selector("#pjZip")
        p.click(".pjTrail summary")
        expect(p.locator(".pjTrail")).to_contain_text("工资月 2")
        p.locator(".pjTrail").scroll_into_view_if_needed()
        shot("trail")
        p.click("#pjNext")
        expect(p.locator("#pjMonths")).to_be_focused()
        p.click("#pjTabRefs")
        expect(p.locator("#pjPanelRefs")).to_contain_text("事件早于")
        p.locator("#pjPanelRefs details summary").first.click()
        expect(p.locator("#pjPanelRefs")).to_contain_text("2025-10-12")
        expect(p.locator("#pjPanelRefs")).to_contain_text("CNY 2520 / 23.7 → CNY 2700 / 25.4")
        expect(p.locator('#pjPanelRefs a[href*="12954870"]')).to_be_visible()
        p.locator("#pjPanelRefs details").first.scroll_into_view_if_needed()
        shot("policy")
        p.click("#pjTabChecks")
        p.locator("details").filter(has=p.locator("#pjPass")).locator(
            "summary"
        ).first.click()
        p.fill("#pjNotes", "vault-unique-example")
        p.fill("#pjPass", "test-pass-10949")
        p.click("#vaultSave")
        expect(p.locator("#vaultList summary")).to_have_count(1)
        assert not p.is_visible("#vaultCloud")
        assert "vault-unique-example" not in p.evaluate("JSON.stringify(localStorage)")
        shot("vault")
        fresh()
        p.click("#caseHistoryJump")
        p.click("#myAlerts")
        p.locator("#reminderListMount button").first.click()
        expect(p.locator("#caseHistoryJump")).to_have_attribute(
            "aria-expanded", "false"
        )
        expect(p.locator("#mainSurface")).to_have_js_property("inert", False)
        expect(p.locator(".vaultLoad")).to_be_visible()
        p.fill("#pjPass", "wrong-pass-10949")
        p.click(".vaultLoad")
        expect(p.locator("#vaultState")).not_to_be_empty()
        assert not p.input_value("#pjNotes")
        p.fill("#pjPass", "test-pass-10949")
        p.click(".vaultLoad")
        expect(p.locator("#pjNotes")).to_have_value("vault-unique-example")
        p.locator("details").filter(has=p.locator("#pjPass")).locator(
            "summary"
        ).first.click()
        expect(p.locator(".pjRestore")).to_contain_text("工资月 2")
        expect(p.locator(".pjRestore")).to_contain_text("待查原文")
        expect(p.locator("#pjEvent")).to_have_value("2025-10-12")
        p.locator("#pjMonths").evaluate("e=>e.closest('details').open=true")
        if width == 390:
            p.fill("#pjMonths", "2026-10 18000.25 14999\n2026-11 20000 22500.05")
            with p.expect_request("**/desk/project") as req:
                p.click("#pjRun")
            assert "marks" not in req.value.post_data_json
            p.wait_for_selector("#pjChanges")
            expect(p.locator("#pjChanges")).to_contain_text("工资或报价")
            p.get_by_text("分项进度",exact=False).last.click()
            expect(p.locator("#pjPanelChecks")).to_contain_text("待查原文")
            shot("changes")
            p.click("#pjInputs > summary")
            p.locator("#pjMonths").evaluate("e=>e.closest('details').open=true")
        p.fill("#pjMonths", "2026-10 18000.25 15000")
        with p.expect_request("**/desk/project") as submitted:
            p.click("#pjRun")
        assert "reviewLog" not in submitted.value.post_data_json
        p.wait_for_selector("#pjZip")
        expect(p.locator(".pjScopeWarning")).to_be_visible()
        p.click(".pjTrail summary")
        expect(p.locator(".pjTrail")).to_contain_text("工资月 1")
        p.locator(".pjTrail").scroll_into_view_if_needed()
        shot("restored")
        p.click("#vaultList summary")
        p.once("dialog", lambda d: d.accept())
        p.click(".vaultDelete")
        expect(p.locator("#vaultList summary")).to_have_count(0)
        print(
            "PASS",
            width,
            "encrypted device copy, reload, wrong password, restore and delete",
        )
        assert not errors, errors
        print(
            "PASS",
            width,
            "forum consent, only editable draft, no attachment or automatic submission",
        )
        print(
            "PASS",
            width,
            "wage follow-up, confirmation, ZIP letter, two contracts, TXT",
        )
    except Exception:
        print("failure", width, errors, p.inner_text("body")[-475:])
        if output:
            p.screenshot(path=Path(output) / f"{width}-failed.png")
        raise
    finally:
        p.close()


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(live_lookup, "select", return_value=None),
        sync_playwright() as pw,
    ):
        os.environ["BAYLABOR_OPS_DB"] = tmp + "/test.sqlite3"
        b = pw.chromium.launch(channel="msedge", headless=True)
        for width in [390, 1440, 320]:
            with TestClient(app) as api:
                checks(api, b, width)
        b.close()
