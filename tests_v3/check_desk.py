"""Offline end-to-end task desk checks, with optional sample downloads."""

import email
import io
import os
import sys
from email.policy import default
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
for key in list(os.environ):
    if key.endswith("API_KEY") or key.startswith("BAYLABOR_MAIL"):
        os.environ.pop(key, None)
os.environ["BAYLABOR_MCP_PUBLIC_DIRECTORIES"] = "https://example.org/mcp"
from docx import Document
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from baylabor import desk_research
from baylabor.api import app


async def offline_research(query, budget):
    local = desk_research.local(query)
    return {
        **local,
        "paired": False,
        "court": "unavailable",
        "feed": "unavailable",
        "rows": [{**row, "state": "unavailable"} for row in local["rows"]],
    }


def main():
    os.environ.pop("BAYLABOR_MCP_PUBLIC_DIRECTORIES", None)
    out = Path(os.environ["DESK_EXAMPLES"]) if os.getenv("DESK_EXAMPLES") else None
    with (
        patch.object(desk_research, "collect", offline_research),
        TestClient(app) as api,
        sync_playwright() as pw,
        patch("urllib.request.urlopen", side_effect=AssertionError("Offline only")),
    ):
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        b = pw.chromium.launch(
            executable_path=os.environ.get("BROWSER_EXE")
            or (str(edge) if edge.exists() else None),
            headless=True,
        )
        width = int(os.environ.get("DESK_WIDTH", "390"))
        p = b.new_page(
            viewport={"width": width, "height": 844 if width < 700 else 950},
            locale="zh-CN",
            device_scale_factor=int(os.environ.get("DESK_DPR", "1")),
            has_touch=width < 700,
            is_mobile=width < 700,
            service_workers="block",
        )
        errors, paths, directory = [], [], []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda dialog: dialog.accept())

        def route(r):
            url = urlsplit(r.request.url)
            if url.hostname == "example.org":
                if r.request.method == "GET":
                    return r.fulfill(
                        status=200,
                        headers={"access-control-allow-origin": "https://test.invalid"},
                        content_type="text/event-stream",
                        body='data: {"jsonrpc":"2.0","method":"notifications/tools/list_changed"}\n\n',
                    )
                directory.append(r.request.post_data_json)
                body = directory[-1]
                result = (
                    {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {"tools": {"listChanged": True}},
                    }
                    if body["method"] == "initialize"
                    else {
                        "tools": [
                            {
                                "name": "test_read"
                                if len(directory) <= 3
                                else "updated_tool"
                            },
                            {"name": "<script>ignored</script>"},
                        ]
                    }
                )
                return r.fulfill(
                    status=200,
                    json={"id": body.get("id"), "jsonrpc": "2.0", "result": result},
                    headers={"access-control-allow-origin": "https://test.invalid"},
                )
            if url.hostname != "test.invalid":
                return r.abort()
            paths.append(url.path)
            if url.path == "/api/public/news":
                item = {
                    "title": "虚构劳动政策动态",
                    "url": "https://www.gov.cn/test.html",
                    "date": "2026-11-01",
                }
                return r.fulfill(
                    status=200, json={"cn": {"state": "fresh", "items": [item]}}
                )
            if url.path.endswith("/research"):
                return r.fulfill(status=503, body="{}", content_type="application/json")
            a = api.request(
                r.request.method,
                url.path,
                content=r.request.post_data_buffer,
                headers={
                    "content-type": r.request.headers.get(
                        "content-type", "application/json"
                    )
                },
            )
            if a.status_code >= 400:
                print(url.path, a.status_code, a.text[:100])
            r.fulfill(
                status=a.status_code,
                body=a.content,
                content_type=a.headers.get("content-type", "application/json"),
            )

        p.route("**/*", route)
        p.set_default_timeout(6500)

        def screen(name):
            if name != "failed" and p.is_visible("#taskDesk"):
                assert p.locator("#taskDesk").evaluate(
                    """e=>[e,e.querySelector('.deskPage')].every(x=>x.scrollWidth<=x.clientWidth+2)"""
                ), name
                assert p.locator("#deskClose").evaluate("""e=>{
                    const r=e.getBoundingClientRect()
                    return e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))
                }"""), name
            if out:
                p.wait_for_timeout(175)
                p.screenshot(path=out / (name + ".png"))

        def tab(key):
            p.click("#deskOther summary")
            target = '[data-desk="' + key + '"]'
            assert p.locator(".deskTabs button[data-desk]").count() == 15 and p.locator("#deskPayReview").count() == 1
            p.click(target)
            assert p.evaluate(
                "document.querySelector('#taskDesk').scrollWidth<=document.querySelector('#taskDesk').clientWidth+2"
            )

        def download(selector, name):
            with p.expect_download() as event:
                p.click(selector)
            if out:
                event.value.save_as(out / name)
            return Path(event.value.path()).read_bytes()

        def region(value):
            with p.expect_response("**/dossiers/region") as changed:
                if p.is_visible("#compactArea"):
                    p.select_option("#compactArea", value)
                else:
                    p.select_option("#regionSel", "PRC" if value == "深圳" else value)
            changed.value.finished()
            p.wait_for_timeout(150)

        def txt(name, data):
            return {
                "name": name + ".txt",
                "mimeType": "text/plain",
                "buffer": data.encode(),
            }

        p.goto("https://test.invalid/")
        try:
            region("深圳")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            for control in ["#caseHistoryJump", "#toolbox", "#btnLargeFont"]:
                assert p.locator(control).evaluate("""b=>{
                    const r=b.getBoundingClientRect()
                    return r.left>=0 && r.right<=innerWidth && b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
                }"""), control
            p.click("#toolbox")
            p.get_by_role("heading",name="全部工具").wait_for()
            assert p.locator(".deskTabs button[data-desk]").count()==15 and p.locator("#deskPayReview").count()==1
            p.click("#deskClose")
            screen("home")
            p.click("#bayDesk")
            p.fill("#pjGoal", "核对深圳工资与解除方案")
            p.locator(
                "details:has(> #pjNotes), details:has(label > #pjNotes)"
            ).last.locator("summary").first.click()
            p.fill("#pjNotes", "周五核对原件")
            p.fill("#pjPass", "sample-run-only")
            vault = download("#pjSave", "sample.bay")
            assert "周五".encode() not in vault
            p.click("#deskClose")
            p.reload()
            if (
                not p.is_visible("#bayDesk")
                or p.evaluate("activePractice().jurisdiction") == "UNSET"
            ):
                region("深圳")
            p.click("#bayDesk")
            p.locator("#pjPass").evaluate("e=>e.closest('details').open=true")
            p.fill("#pjPass", "sample-run-only")
            p.set_input_files(
                "#pjLoad",
                {
                    "name": "test.bay",
                    "mimeType": "application/octet-stream",
                    "buffer": vault,
                },
            )
            p.get_by_text("已恢复本地草稿", exact=False).wait_for()
            assert p.input_value("#pjNotes") == "周五核对原件"
            p.locator("#pjMonths").evaluate("e=>e.closest('details').open=true")
            p.fill("#pjMonths", "2026-08 10000 8000")
            p.locator("#pj-dismissal").evaluate("e=>e.closest('details').open=true")
            p.check("#pj-dismissal")
            p.check("#pj-wages")
            p.locator("#pj-wages").evaluate("e=>e.closest('details').open=false")
            p.locator("#taskDesk").evaluate("e=>e.scrollTop=0")
            if width >= 1024:
                assert not p.evaluate("document.querySelector('#taskDesk').matches(':modal')")
                pane = p.locator(".view.show").bounding_box()
                assert abs(pane["width"] - width * .42) < 2
                p.click("#deskExpand")
                assert not p.is_visible("#view-advisor")
                assert p.locator("#taskDesk").bounding_box()["width"] <= 920
                screen("wide")
                p.click("#deskExpand")
                assert p.is_visible("#view-advisor")
                assert p.input_value("#pjMonths") == "2026-08 10000 8000"
            else:
                assert p.evaluate("document.querySelector('#taskDesk').matches(':modal')")
            screen("workspace")
            p.click("#pjRun")
            p.wait_for_selector("#pjZip")
            assert "2,000.00" in p.inner_text("#pjResults")
            screen("review")
            assert p.is_visible(".pjNumbers") and p.is_visible("#pjDock")
            assert p.is_visible("#pjCheck0")
            assert "0/" in p.inner_text("#pjTabChecks")
            p.check("#pjCheck0")
            assert "1/" in p.inner_text("#pjTabChecks")
            p.click("#pjTabRefs")
            assert "只查索引" in p.inner_text("#pjSources")
            assert (
                p.locator("#pjSources a.pjRef")
                .first.get_attribute("href")
                .startswith("https://")
            )
            p.locator("#pjSources [data-topic]").last.click()
            p.click('#pjSources [data-filter="rules"]')
            assert (
                p.locator('#pjSources [data-filter="rules"]').get_attribute(
                    "aria-pressed"
                )
                == "true"
            )
            p.locator("#pjSources [data-topic]").first.click()
            assert p.locator("#taskDesk .deskPage").evaluate(
                "e=>e.scrollWidth<=e.clientWidth+2"
            )
            screen("sources")
            p.click("#pjTabRefs")
            p.keyboard.press("ArrowLeft")
            assert p.is_checked("#pjCheck0")
            p.click("#pjTabDocs")
            assert p.locator("#pjFiles .pjFileRow").count()
            assert p.locator("#taskDesk .deskPage").evaluate(
                "e=>e.scrollWidth<=e.clientWidth+2"
            )
            screen("downloads")
            assert download("#pjZip", "work.zip").startswith(b"PK")
            p.locator("#edText").evaluate("e=>e.closest('details').open=true")
            p.fill("#edText", "请书面列明工资差额。")
            doc = Document(io.BytesIO(download("#edWord", "edition.docx")))
            assert "请书面列明工资差额。" in [x.text for x in doc.paragraphs]
            assert download("#edPdf", "edition.pdf").startswith(b"%PDF")
            screen("editor")
            p.click("#edRestore")
            assert "请书面列明工资差额。" not in p.input_value("#edText")
            p.click("#edUndo")
            assert "请书面列明工资差额。" == p.input_value("#edText")
            p.click("#deskClose")
            p.click("#bayDesk")
            assert "请书面列明工资差额。" == p.input_value("#edText")
            assert p.evaluate(
                "document.querySelector('#taskDesk').scrollWidth<=document.querySelector('#taskDesk').clientWidth+2"
            )
            if not p.locator("#pjInputs").evaluate("e=>e.open"):
                p.click("#pjInputs > summary")
            p.fill("#pjMonths", "2026-08 10000 9000")
            assert not p.is_visible("#pjZip")
            p.click("#pjRun")
            p.wait_for_selector("#pjZip")
            assert "1,000.00" in p.inner_text(".pjSummary")
            if not p.locator("#pjInputs").evaluate("e=>e.open"):
                p.click("#pjInputs > summary")
            p.fill("#pjGoal", "人事说给N2，帮我比较两个方案")
            p.locator("#pjTerm0").evaluate("e=>e.closest('details').open=true")
            for i, val in enumerate(["3", "10000", "8500"]):
                p.fill(f"#pjTerm{i}", val)
            assert not p.locator("#pjAI").count()
            p.click("#pjRun")
            p.wait_for_selector("#pjChoices")
            assert "13,000.00" in p.inner_text(".pjCompare")
            screen("resolution")
            p.click("[data-answer=plus_two]")
            assert not p.is_visible("#pjZip")
            assert "N+2" in p.inner_text("#pjAnswers")
            p.click("#pjRun")
            p.wait_for_selector("#pjZip")
            assert "N+2" in p.inner_text(".pjResolved")
            assert not p.locator("#pjChoices").count()
            assert download("#pjZip", "clarified.zip").startswith(b"PK")
            if not p.locator("#pjInputs").evaluate("e=>e.open"):
                p.click("#pjInputs > summary")
            p.click("#pjAnswers button")
            assert not p.is_visible("#pjZip")
            p.click("#pjRun")
            p.wait_for_selector("#pjChoices")
            p.click("#deskClose")
            count = len(paths)
            p.fill("#chatInput", "核对 HR 回信：方案按N+2，2027年1月12日打款。")
            p.click("#btnSend")
            p.wait_for_selector("#pjIncoming")
            assert "1月12日" in p.input_value("#pjIncoming")
            assert not any(
                x.endswith(("/consult", "/desk/project")) for x in paths[count:]
            )
            tab("reply")
            assert not p.is_visible("#mailSend")
            p.fill("#mailReply", "方案按N+2，2027年1月12日打款。")
            p.click("#mailCompare")
            assert "N+2" in p.input_value("#pjIncoming")
            p.click("#pjRun")
            p.wait_for_selector("#pjCorrespondence")
            assert not p.locator("#pjChoices").count()
            p.click("#pjNext")
            assert not p.locator("#pjZip").count()
            assert "1月12日" in p.input_value("#pjPrior")
            p.fill(
                "#pjIncoming",
                "本次按2N。请在2027年1月8日前签署结清协议。2026年8月工资将于2027年1月15日补发600元。<svg onload=alert(1)>",
            )
            p.click("#pjRun")
            p.wait_for_selector("#pjCorrespondence")
            assert not p.locator("#pjChoices").count()
            assert "少 400.00" in p.text_content("#pjCorrespondence")
            assert not p.locator("#pjCorrespondence svg").count()
            assert p.evaluate(
                "document.querySelector('#taskDesk').scrollWidth<=document.querySelector('#taskDesk').clientWidth+2"
            )
            screen("reply-review")
            p.locator("#pjDay0").evaluate("e=>e.closest('details').open=true")
            assert p.input_value("#pjDay0") == "2027-01-08"
            ics = download("#pjCal0", "follow.ics")
            assert b"DTSTART;VALUE=DATE:20270108" in ics and b"2N" not in ics
            p.locator("#pjHRMail").evaluate("e=>e.closest('details').open=true")
            p.click("#pjHRMail")
            assert "2N" in p.input_value("#mailBody") and "svg" not in p.input_value(
                "#mailBody"
            )
            assert not p.input_value("#mailTo")
            assert not any(x.endswith("/send") for x in paths)
            p.click("#deskOther summary")
            p.click("#deskProject")
            if not p.locator("#pjInputs").evaluate("e=>e.open"):
                p.click("#pjInputs > summary")
            p.locator("#pjClearReply").evaluate("e=>e.closest('details').open=true")
            p.click("#pjClearReply")
            assert not p.input_value("#pjIncoming") and not p.locator("#pjZip").count()
            p.click("#pjRun")
            p.wait_for_selector("#pjChoices")
            print(
                "PASS reply comparison, update, ICS, email preview, withdrawal", width
            )
            p.click("#deskClose")
            print(
                "PASS encrypted resume, two runs, changes, edited DOCX and PDF", width
            )

            if not p.is_visible("#mySettings"):
                p.click("#caseHistoryJump")
            p.click("#mySettings")
            p.click("#connectionSettings")
            assert not p.is_visible("#mcpAddress")
            assert p.locator("#sheet-connections .toolGroup").count() == 3
            p.click("#webSettings summary")
            p.uncheck("#onlineOfficial")
            assert p.evaluate("connections.mode()") == "off"
            p.click("#webSettings summary")
            p.click("#mcpSetup summary")
            p.fill("#mcpAddress", "https://example.org/mcp?key=fake")
            p.click("#mcpAdd")
            assert not p.locator("#mcpList button").count()
            p.fill("#mcpAddress", "https://example.org/mcp")
            p.click("#mcpAdd")
            p.locator("#mcpList button").first.click()
            p.locator("#mcpList").get_by_text("阻止", exact=False).wait_for()
            screen("connections")
            assert not directory
            with patch.dict(
                os.environ,
                {"BAYLABOR_MCP_PUBLIC_DIRECTORIES": "https://example.org/mcp"},
            ):
                p.locator("#mcpList button").first.click()
                p.locator("#mcpList").get_by_text("test_read", exact=False).wait_for()
                p.get_by_text("监听变化 · 2 分钟", exact=True).click()
                p.locator("#mcpList").get_by_text(
                    "＋ updated_tool", exact=False
                ).wait_for()
            assert [x["method"] for x in directory] == 2 * [
                "initialize",
                "notifications/initialized",
                "tools/list",
            ]
            assert "ignored" not in p.inner_text("#mcpList")
            print("PASS custom directory opt-in, protocol allowlist, no invocation")

            p.locator("#mcpList button").last.click()
            p.click("#sheetClose")
            p.keyboard.press("Escape")
            if p.get_attribute("#caseHistoryJump", "aria-expanded") == "true":
                p.click("#caseHistoryJump")
            assert p.locator("#deskOpen").count() == 0
            p.fill("#chatInput", "老板叫我明天不用来了，工牌也刷不开")
            p.click("#btnSend")
            p.wait_for_selector(".bayTalk")
            assert "打卡" in p.inner_text(".bayTalk")
            for large in (True, False):
                p.click("#btnLargeFont")
                assert (
                    p.evaluate("document.body.classList.contains('large-font')")
                    is large
                )
                assert p.is_visible(".status-strip #buddy")
                assert p.evaluate("""() => {
                    const guide = document.querySelector('#buddy').getBoundingClientRect();
                    const input = document.querySelector('.composer').getBoundingClientRect();
                    return guide.bottom <= input.top && document.documentElement.scrollWidth <= innerWidth + 1;
                }""")
            p.click("#buddy")
            p.click("#muteBuddy")
            assert p.is_visible(".status-strip #showBuddy")
            p.click("#showBuddy")
            assert p.is_visible("#guidePanel")
            p.keyboard.press("Escape")
            assert not p.is_visible("#guidePanel")
            print("PASS chat help clears composer, large text, hide and restore", width)
            screen("talk")
            p.fill("#chatInput", "打开工作区")
            p.click("#btnSend")
            p.wait_for_selector("#pjMerge")
            assert not p.is_visible("#pjZip")
            p.click("#pjMerge")
            assert "工牌" in p.input_value("#pjFacts")
            p.click("#deskClose")

            p.fill("#chatInput", "查找仲裁机构")
            p.click("#btnSend")
            p.wait_for_selector("#officeLinks a")
            assert "深圳" in p.inner_text("#officeLinks")
            screen("offices")
            p.click("#deskClose")
            p.fill("#chatInput", "我被ai代替了 我在深圳工作1年怎么办 公司给我n2")
            p.click("#btnSend")
            p.wait_for_selector(".deskCard")
            p.locator(".deskCard").first.scroll_into_view_if_needed()
            screen("suggest")
            assert p.locator("[data-suggest]").count() == 1
            p.click('[data-suggest="plan"]')
            p.wait_for_selector("#deskPlan")
            assert not p.is_visible(".deskTabs")
            assert p.locator(".deskCheck li").count() > 0
            screen("plan")
            p.click("#deskOther summary")
            assert p.locator(".deskTabs section").count() == 3
            assert p.locator(".deskTabs button[data-desk]").count() == 15 and p.locator("#deskPayReview").count() == 1
            assert not p.is_visible("#deskPlan")
            p.get_by_role("heading",name="全部工具").wait_for()
            p.locator("#deskProject").evaluate("b=>{if(b.getBoundingClientRect().bottom>innerHeight)throw Error('toolbox clipped')}")
            screen("menu")
            p.keyboard.press("Escape")
            assert p.is_visible("#taskDesk") and not p.is_visible(".deskTabs")
            plan = Document(io.BytesIO(download("#deskPlan", "checklist.docx")))
            assert "N2" in str([x.text for x in plan.paragraphs])
            print("PASS checklist", width)
            assert not p.is_visible("#deskExtend")
            tab("files")
            docs = [
                txt("劳动合同", "2025-11-01 约定月薪10000元"),
                txt("十月考勤", "2026-10-31 考勤表"),
                txt("十月工资单", "2026-11-03 工资应发明细"),
                txt("银行流水", "2026-11-10 流水入账明细，附言为十月工资"),
            ]
            p.set_input_files("#deskFiles", [*docs, docs[0]])
            p.wait_for_selector(".deskItems li:nth-child(4)")
            assert p.locator(".deskItems li").count() == 4 and "重复 1" in p.inner_text(
                "#deskStatus"
            )
            assert not any(x.endswith("/extract") for x in paths)
            for i, (src, why) in enumerate(
                [
                    ("双方签署文本", "约定月薪及发放日"),
                    ("考勤系统导出", "十月出勤日期及班次"),
                    ("人事部邮件", "十月应发和扣款明细"),
                    ("银行电子回单", "实际收款金额与日期"),
                ]
            ):
                row = p.locator(".deskItems li").nth(i)
                row.locator("summary").click()
                row.locator("input").nth(2).fill(src)
                row.locator("input").nth(3).fill(why)
                row.locator("summary").click()
            p.evaluate("document.querySelector('#taskDesk').scrollTop=0")
            assert p.locator(".deskItems summary em").all_text_contents() == [
                "用工文件", "出勤记录", "工资记录", "银行记录"
            ]
            p.fill("#fileFilters input", "十月")
            assert 0 < p.locator(".deskItems li:visible").count() < 4
            p.fill("#fileFilters input", "")
            assert p.locator(".deskItems li:visible").count() == 4
            p.locator("#fileFilters nav button").nth(1).click()
            assert 0 < p.locator(".deskItems li:visible").count() < 4
            p.locator("#fileFilters nav button").first.click()
            p.locator(".deskPage").evaluate("el=>el.scrollTop=0")
            if width < 768:
                for selector, size, weight in [
                    ("#deskTitle", "14px","600"),
                    (".deskItems summary span span","12px","500"),
                    (".deskItems summary small","12px","400"),
                    ("#deskIndex","12px","600"),
                ]:
                    font=p.locator(selector).first.evaluate("el=>[getComputedStyle(el).fontSize,getComputedStyle(el).fontWeight]")
                    assert font == [size,weight], (selector,font)
            screen("files")
            doc = Document(io.BytesIO(download("#deskIndex", "evidence.docx")))
            assert len(doc.tables[-1].rows) == 5
            p.click("#svcRelated")
            p.check("#svcExcerpt")
            screen("timeline-input")
            p.click("#svcRun")
            assert download("#svcZip", "timeline.zip").startswith(b"PK")
            screen("timeline")
            tab("files")
            p.click("#deskUse")
            assert "N2" in p.input_value("#deskFacts")
            screen("form")
            p.fill(
                "#deskRequest",
                "【虚构演示】请求支付 2026 年 10 月工资差额人民币 3,000 元。计算方式为应付 10,000 元，扣除已付 7,000 元。",
            )
            p.fill(
                "#deskFacts",
                "2025 年 11 月 1 日入职，约定每月工资 10,000 元，次月 10 日发放（证据 1）。2026 年 10 月正常出勤（证据 2），工资单载明该月应付 10,000 元（证据 3）。11 月 10 日银行记录显示收到 7,000 元（证据 4）。如有其他付款或扣款，请对方提供明细及依据。",
            )
            screen("application")
            appdoc = Document(
                io.BytesIO(download("#deskApplication", "application.docx"))
            )
            assert "3,000" in str([x.text for x in appdoc.paragraphs])
            print("PASS evidence, prefill and application")
            from zipfile import ZipFile

            p.click("#deskOther summary")
            assert p.locator(".deskTabs button[data-desk]").count() == 15 and p.locator("#deskPayReview").count() == 1
            p.get_by_role("heading", name="全部工具").wait_for()
            p.wait_for_timeout(250)
            screen("more")
            p.keyboard.press("Escape")
            p.click("#deskOther summary")
            p.click('[data-desk="pay"]')
            p.click("#payMonths summary")
            for i, value in enumerate("2026-10 10000 7000 60 3 2 1".split()):
                p.locator("#payMonths input").nth(i).fill(value)
            p.click("#payAdd")
            assert p.locator(".payMonth").count() == 2
            p.locator(".payMonth button").last.click()
            if width >= 1024:
                p.set_viewport_size({"width":390, "height":844})
                p.wait_for_selector("#taskDesk:modal")
                p.set_viewport_size({"width":width,"height":950})
                p.wait_for_selector("#taskDesk[open]:not(:modal)")
            p.click("#payBulk summary")
            assert p.input_value("#svc-rows") == "2026-10 10000 7000 60 3 2 1"
            p.fill("#svc-rows", "2026-10 10000 7000 60 3 2 1")
            p.check("#svcStd")
            assert "690.00" in p.inner_text("#payPreview")
            p.click("#payBulk summary")
            p.locator(".deskPage").evaluate("el=>el.scrollTop=0")
            screen("pay-input")
            p.click("#svcRun")
            p.wait_for_selector("#svcZip")
            assert "690.00" in p.inner_text(".pjNumbers")
            screen("pay")
            p.click("#svcAdjust")
            p.click("#svcResume")
            tab("pay")
            p.click("#svcLetter")
            p.fill("#svc-facts", "请核对十月工资差额并说明支付时间")
            screen("letter-input")
            p.click("#svcRun")
            p.wait_for_selector("#svcZip")
            screen("letter")
            tab("employer")
            p.fill("#svc-employer", "深圳市演示样本科技有限公司")
            p.fill("#svc-signer", "深圳市演示样本服务有限公司")
            p.locator("#flag-advance").evaluate("e=>e.closest('details').open=true")
            p.check("#flag-advance")
            screen("employer-input")
            p.click("#svcRun")
            p.wait_for_selector("#svcZip")
            screen("employer")
            tab("jobs")
            p.fill(
                "#svc-listings",
                "软件测试 Python 自动化测试|演示甲|月薪12000元|\n运营助理 内容策划|演示乙|月薪9000元|",
            )
            p.locator("#svc-cv").evaluate("e=>e.closest('details').open=true")
            p.fill("#svc-cv", "负责 Python 自动化测试和数据分析")
            screen("jobs-input")
            p.click("#svcRun")
            p.wait_for_selector("#svcZip")
            assert "自动化测试" in p.inner_text("#svcResult")
            assert "动化、" not in p.inner_text("#svcResult")
            screen("jobs")
            p.click("#deskOther summary")
            p.click('[data-desk="bundle"]')
            p.locator("#svc-rows").evaluate("e=>e.closest('details').open=true")
            p.fill("#svc-rows", "2026-10 10000 7000 60 3 2 1")
            p.fill("#svc-facts", "十月工资需核对")
            p.check("#svcStd")
            p.check("#svcApply")
            screen("bundle-input")
            p.click("#svcRun")
            with ZipFile(io.BytesIO(download("#svcZip", "bundle.zip"))) as z:
                assert "核对明细.xlsx" in z.namelist()
                assert "劳动仲裁申请书草稿.docx" in z.namelist()
                assert "证据目录.docx" in z.namelist()
                assert "3,000" in str(
                    [
                        x.text
                        for x in Document(
                            io.BytesIO(z.read("劳动仲裁申请书草稿.docx"))
                        ).paragraphs
                    ]
                )
            assert "690.00" in p.text_content("#svcResult")
            screen("bundle")
            p.click("#svcTabFiles")
            screen("bundle-files")
            p.click("#svcAdjust")
            p.fill("#svc-facts", "十月工资需要更正")
            assert not p.locator("#svcZip").count()
            assert not p.locator("#svcResume").count()
            tab("resume")
            p.fill("#svc-cv", "曾用Python做自动化测试\n运营活动和市场营销")
            p.fill("#svc-targets", "Python开发\n市场运营")
            screen("resume-input")
            p.click("#svcRun")
            with ZipFile(io.BytesIO(download("#svcZip", "resume.zip"))) as z:
                assert z.read("CV-2.pdf").startswith(b"%PDF")
            screen("cv-result")
            p.click("#svcTabLog")
            assert p.is_visible("#svcTrace")
            screen("run-log")
            p.click("#svcTabFiles")
            assert p.is_visible("#svcAll")
            p.click("#svcAdjust")
            assert p.is_visible("#svcRun")
            p.click("#svcResume")
            assert p.is_visible("#svcAll")
            screen("resume")
            tab("monitor")
            p.click("#svcWatch")
            p.locator("#taskDesk").get_by_text(
                "虚构劳动政策动态", exact=False
            ).first.wait_for()
            screen("monitor")
            p.click("#svcWatch")
            assert not p.is_visible("#svcRefresh")
            print("PASS timeline, bundle, pay, CV and local watch")
            p.click("#deskOther summary")
            p.keyboard.press("Escape")
            tab("research")
            p.locator("#officeLinks").evaluate("e=>e.closest('details').open=false")
            p.fill("#deskQuery", "解除劳动合同")
            p.click("#deskSearch")
            p.wait_for_selector("#deskResults .pjFilters")
            p.wait_for_selector("#deskSearch:enabled")
            assert "本地索引" in p.inner_text("#deskResults")
            screen("research")
            p.click('#deskResults [data-filter="rules"]')
            assert p.is_visible("#deskResults .deskRef")
            p.click("#svcRelated")
            p.fill("#svc-query", "解除劳动合同")
            screen("policy-input")
            p.click("#svcRun")
            p.wait_for_selector("#svcZip")
            screen("policy")
            p.click("#deskOther summary")
            p.keyboard.press("Escape")
            tab("mail")
            assert not p.is_visible("#mailSend")
            screen("mail")
            p.fill("#mailTo", "hr@example.org")
            p.fill("#mailBody", "您好，请核对十月工资。")
            p.fill("#mailSubject", "工资核实")
            p.set_input_files(
                "#mailFile",
                {
                    "name": "模拟.pdf",
                    "mimeType": "application/pdf",
                    "buffer": b"%PDF-mock",
                },
            )
            msg = email.message_from_bytes(
                download("#mailEML", "draft.eml"), policy=default
            )
            assert (
                msg["Subject"] == "工资核实"
                and msg["X-Unsent"] == "1"
                and next(msg.iter_attachments()).get_payload(decode=True)
                == b"%PDF-mock"
            )
            tab("reply")
            p.fill("#mailReply", "HR说只给2N")
            p.click("#mailAnalyse")
            assert "基数" in p.inner_text("#mailAdvice")
            screen("reply")
            assert not p.is_visible("#mailLoad")
            assert not p.is_visible("#mailStop")
            p.click("#mailReminder summary")
            p.fill("#mailDay", "2027-01-23")
            screen("reminder")
            cal = download("#mailCalendar", "test.ics")
            assert b"DTSTART;VALUE=DATE:20270123" in cal and b"example.org" not in cal
            assert not any(x.endswith("/send") for x in paths)
            print("PASS EML, attachment and follow-up without sending")
            p.click("#deskOther summary")
            p.click("#deskProject")
            if p.is_visible("#pjMerge"):
                p.click("#pjMerge")
            p.locator("#pjFacts").evaluate("e=>e.closest('details').open=true")
            p.fill("#pjFacts", "待核对十月工资")
            p.check("#pjIndex")
            p.check("#pjExcerpt")
            p.click("#pjRun")
            p.wait_for_selector("#pjZip")
            assert not p.is_checked("#pjExcerpt")
            assert "4 份材料" in p.input_value("#edText")
            assert not p.is_visible("#pjOnline")
            print("PASS indexed files used with one-time excerpt permission")
            tab("files")
            p.click("#deskClean")
            many = [txt("=test" + str(n), "工资" + str(n)) for n in range(50)]
            p.set_input_files("#deskFiles", many)
            p.wait_for_selector(".deskItems li:nth-child(50)")
            screen("bulk")
            csv = download("#deskCsv", "bulk.csv").decode("utf-8-sig")
            assert len(csv.splitlines()) == 51 and "\"'=test" in csv
            bulk = Document(io.BytesIO(download("#deskIndex", "bulk.docx")))
            assert len(bulk.tables[-1].rows) == 51
            p.click("#deskClose")
            region("HK")
            assert p.locator("#deskOpen").count() == 0
            p.fill("#chatInput", "查找仲裁机构")
            p.click("#btnSend")
            tab("files")
            assert p.locator(".deskItems li").count() == 0
            tab("form")
            assert (
                p.input_value("#deskRequest") == ""
                and p.input_value("#deskFacts") == ""
            )
            assert "调停" in p.inner_text("#deskTitle")
            screen("hk-form")
            p.click("#taskDesk .deskFold summary")
            screen("hk-offices")
            assert "調停" in p.inner_text(
                "#officeLinks"
            ) and "深圳" not in p.inner_text("#officeLinks")
            p.click("#deskOther summary")
            p.click("#deskProject")
            assert not p.input_value("#pjGoal") and not p.input_value("#pjFacts")
            assert not p.input_value("#pjMonths") and not p.is_visible("#pjZip")
            assert not p.locator("#pjTerm0").count()
            assert not p.input_value("#pjIncoming") and not p.input_value("#pjPrior")
            assert (
                p.locator("#pj-dismissal").count() == 0
                and p.locator("#pj-notice").count() == 1
            )
            p.locator("#pjPass").evaluate("e=>e.closest('details').open=true")
            p.fill("#pjPass", "sample-run-only")
            p.set_input_files(
                "#pjLoad",
                {
                    "name": "test.bay",
                    "mimeType": "application/octet-stream",
                    "buffer": vault,
                },
            )
            p.get_by_text("地区不一致", exact=False).wait_for()
            assert not p.input_value("#pjGoal")
            p.click("#deskClose")
            p.evaluate("""() => {
              const d=activePractice();
              d.jobMode='offer';
              d.jobOffer={items:[{currency:'HKD',base:13500,hours:45,rate:69.23}]};
            }""")
            with p.expect_download() as result:
                p.evaluate("jobSheet()")
            assert "13500" in Path(result.value.path()).read_text(encoding="utf-8-sig")
            if out:
                result.value.save_as(out / "career.csv")
            p.evaluate("""() => {
               const d=activePractice();d.review={content:{goal:'模拟沟通',gap:'要求原文',plan_b:'暂缓签字'}};
            }""")
            with p.expect_download() as result:
                p.evaluate("exportReview()")
            assert "模拟沟通" in Path(result.value.path()).read_text(
                encoding="utf-8-sig"
            )
            assert not errors, errors
            print(
                "PASS 50 items, CSV literal, Word, region isolation, no browser errors"
            )
        except Exception:
            screen("failed")
            print(errors, p.locator("body").inner_text()[:290])
            raise
        finally:
            b.close()


if __name__ == "__main__":
    main()
