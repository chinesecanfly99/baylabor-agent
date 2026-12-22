"""Browser-through-ASGI checks. --live is opt-in, uses only a hidden prompt and synthetic inputs."""

import getpass
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
for key in (
    "DEEPSEEK_API_KEY",
    "OPENAI_API_KEY",
    "SCNET_API_KEY",
    "QIANWEN_API_KEY",
    "DASHSCOPE_API_KEY",
    "ARB_LLM_API_KEY",
    "BAYLABOR_AUTH_SECRET",
    "BAYLABOR_AUTH_URL",
):
    os.environ.pop(key, None)


def main(secret):
    from fastapi.testclient import TestClient
    from playwright.sync_api import expect, sync_playwright

    from baylabor import personal_ai
    from baylabor.api import app

    with tempfile.TemporaryDirectory() as tmp, TestClient(app) as api, sync_playwright() as pw:
        os.environ["BAYLABOR_OPS_DB"] = tmp + "/test.sqlite3"
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        browser = pw.chromium.launch(
            executable_path=os.getenv("BROWSER_EXE") or (str(edge) if edge.exists() else None), headless=True
        )
        errors, reports = [], []

        def route(r):
            url = urlsplit(r.request.url)
            if url.hostname != "test.invalid" or url.path.endswith("/news"):
                return r.abort()
            headers = {
                k: v
                for k, v in r.request.headers.items()
                if k in ("accept", "content-type", "x-baylabor-space", "x-baylabor-model")
            }
            res = api.request(r.request.method, url.path, content=r.request.post_data_buffer, headers=headers)
            if url.path.endswith("/consult") and res.is_success:
                assert "ndjson" in res.headers["content-type"]
                frames = [json.loads(line) for line in res.iter_lines()]
                assert frames[0]["type"] == "start" and frames[-1]["type"] == "result"
                reports.append(frames[-1]["data"]["agent_report"])
            r.fulfill(
                status=res.status_code,
                body=res.content,
                content_type=res.headers.get("content-type", "application/json"),
            )

        def page(width, lang):
            p = browser.new_page(
                viewport={"width": width, "height": 844},
                locale=lang,
                service_workers="block",
                is_mobile=width < 500,
                has_touch=width < 500,
            )
            p.set_default_timeout(5000 if not secret else 55000)
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.route("**/*", route)
            p.goto("https://test.invalid/", wait_until="networkidle")
            p.select_option("#langSel", lang)
            brand = "BayLabor" if lang == "en" else "工合通"
            expect(p.locator("#uiBrand")).to_have_text("BayLabor Agent" if lang == "en" else brand)
            for label in ("#compactBrand", "#drawerBrand"):
                expect(p.locator(label)).to_have_text(brand)
            expect(p).to_have_title({"zh-CN": "工合通 · 小湾", "zh-HK": "工合通 · 小灣", "en": "BayLabor Agent · Bay"}[lang])
            return p

        def send(p, msg=None):
            count = len(reports)
            if msg:
                p.fill("#chatInput", msg)
            p.click("#btnSend")
            p.wait_for_selector("#working", state="hidden")
            assert len(reports) == count + 1, errors
            assert p.locator(".bayRun").last.is_visible(), errors
            return reports[-1]

        def snap(p, name):
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), name
            if os.getenv("BAY_TEST_SHOTS"):
                p.screenshot(path=str(Path(os.environ["BAY_TEST_SHOTS"]) / (name + ".png")))

        try:
            p = page(1366, "zh-CN")
            snap(p, "home")
            p.click("#bayMode")
            assert p.input_value("#pkSecret") == "" and p.get_attribute("#pkSecret", "type") == "password"
            if secret:
                assert p.input_value("#pkModel") == "deepseek-flash"
                p.fill("#pkSecret", secret)
                p.check("#pkConsent")
                p.click("#pkConnect")
                p.wait_for_selector("#pkConnected:visible, #pkConnect:visible:has-text('验证并启用')")
                assert p.is_visible("#pkConnected"), p.inner_text("#pkStatus")
                assert not p.input_value("#pkSecret")
                assert secret not in p.evaluate("JSON.stringify(localStorage)")
                del secret
                p.click("#pkHome")
                p.click("#bayExample")
                a = send(p)
                print("Live browser:", a["mode"], a["events"], flush=True)
                assert a["mode"] == "live" and a["cash"]["gap"] == "30000"
                assert sum(e["by"] == "model" for e in a["events"]) >= 2
                snap(p, "live")
                p.click("#newQuick")
                p.click("#bayMode")
                p.check("#useAI")
                b = send(p, "我想找新工作，简历里有 Python、SQL 和数据分析项目，推荐投什么岗位？")
                print("Live career:", b["mode"], b["events"], flush=True)
                assert b["mode"] == "live" and b["kind"] == "resume" and b["career"]["signals"]["data"]
                assert b["career"]["engine"] == "live" and b["career"]["choices"]
                assert not b["state"]["docs"] and "cash" not in b and "practice" not in b
                assert not errors, errors
                p.evaluate("openSettingsPage('model')")
                p.click("#pkDisconnect")
                p.wait_for_selector("#pkConnected", state="hidden")
                p.wait_for_load_state("networkidle")
                assert not personal_ai._links
                assert not p.input_value("#pkSecret")
                print("Personal model disconnected. Field empty.")
                return
            p.evaluate("switchTab('advisor')")
            a = send(p, "深圳，HR说14薪，要不要签合同？")
            assert "contract" in a["missing"] and "cash" not in a
            a = send(p, "Offer 月薪 15000 元，14 薪，合同只写月薪 15000 元，12 薪。")
            assert a["cash"]["gap"] == "30000" and a["mode"] == "rules"
            assert "chat" in a["state"]["docs"] and "30,000" in p.locator(".bayMath").last.inner_text()
            p.locator(".bayTrace summary").last.click()
            assert p.locator(".bayTrace li").last.is_visible()
            p.locator(".bayTrace summary").last.click()
            p.locator("[data-task=edit]").click()
            p.fill("#bay-contract", "合同月薪 15000 元，13 薪。")
            p.click("#bayApply")
            p.wait_for_selector("#working", state="hidden")
            assert reports[-1]["cash"]["gap"] == "15000"
            assert "30,000 → 15,000" in p.inner_text(".bayRevision")
            assert p.locator(".bayMath").count() == 1
            assert p.evaluate("localStorage.length") == 0
            snap(p, "corrected")
            p.once("dialog", lambda d: d.accept())
            p.click("[data-task=save]")
            assert p.evaluate("localStorage.length") == 1
            p.click("#newQuick")
            assert not p.is_visible(".bayRun") and not p.is_visible("#bayContinue")
            p.reload(wait_until="networkidle")
            p.click("#caseHistoryJump")
            p.locator(".dos-item").filter(has_text="签约前核对").first.click()
            assert send(p, "请继续核对")["cash"]["gap"] == "15000"
            p.once("dialog", lambda d: d.accept())
            p.click("[data-task=clear]")
            assert p.evaluate("localStorage.length") == 0
            print("Passed: missing, resume, correction, opt-in persistence, chat isolation and deletion")
            docs = {
                "offer.txt": "深圳，月薪 15000 元，14 薪。",
                "HR.txt": "保证 14 薪，年底发。",
                "contract.txt": "工作地深圳。\n基本工资 15000 元，12 薪。",
            }
            p.set_input_files(
                "#workerFileInput",
                [{"name": k, "mimeType": "text/plain", "buffer": v.encode()} for k, v in docs.items()],
            )
            expect(p.locator("#bayApply")).to_be_enabled()
            assert "12 薪" in p.input_value("#bay-contract"), p.inner_text("#bayRead")
            p.click("#bayApply")
            p.wait_for_selector(".bayMath")
            assert reports[-1]["cash"]["gap"] == "30000"
            assert "L2" in p.inner_text(".bayRun")
            p.locator("[data-bay=practice]").last.click()
            assert "14 / 12" in p.input_value("#coachInput")
            print("Passed: three actual file uploads, line citation, draft to rehearsal")
            p.evaluate("switchTab('advisor')")
            p.click("#moreOptions")
            p.once("dialog", lambda d: d.accept())
            p.check("#bayMemory")
            saved = p.evaluate("JSON.stringify(localStorage)")
            assert "skills" in saved and "compare" in saved and "15000" not in saved and "深圳" not in saved
            p.click("#newQuick")
            p.click("#bayExample")
            a = send(p)
            assert "compare" in a["recalled"] and a["state"]["memory"]["turns"] == 1
            if not p.is_visible("#bayMemory"):
                p.click("#moreOptions")
            p.uncheck("#bayMemory")
            assert p.evaluate("localStorage.length") == 0
            print("Passed: opt-in cross-task recall and erasure")
            p.click("[data-bay=prepare]")
            p.wait_for_selector(".bayBrief")
            assert (
                reports[-1]["state"]["objective"] == "meeting" and len(reports[-1]["brief"]["scenarios"]) == 2
            )
            with p.expect_download() as download:
                p.click("[data-bay=export]")
            saved_note = download.value.path().read_text(encoding="utf-8-sig")
            assert "30,000" in saved_note and "模拟回应" in saved_note and "L1" in saved_note
            assert "14 / 12" in saved_note and "统一版本" in saved_note and "sk-" not in saved_note
            p.locator(".bayBrief").scroll_into_view_if_needed()
            snap(p, "meeting")
            p.locator("[data-bay=scenario]").last.click()
            assert p.input_value("#hrStyle") == "delay"
            assert "14 / 12" in p.input_value("#coachInput") and "14 薪" in p.text_content("#practiceBrief")
            p.evaluate("switchTab('advisor')")
            uncertain = send(p, "额外两薪要看绩效。")
            assert "pay_source" in uncertain["missing"] and "撤回" in p.inner_text(".bayRevision")
            p.click("[data-bay=assign][data-key=chat]")
            p.wait_for_selector(".bayBrief")
            paused = reports[-1]
            assert not paused.get("cash") and "conditions" in paused["missing"]
            assert "绩效" in p.inner_text(".bayRun") and not p.locator(".bayMath").count()
            assert p.evaluate("activePractice().drill===null")
            assert not p.input_value("#coachInput")
            print("Passed: meeting, download, drill handoff and invalidation")
            # Deliver part of a real frame, split in the middle of a Chinese character.
            p.evaluate(r"""async () => {
              const d=activePractice(),enc=new TextEncoder();
              let stream;
              const r=new Response(new ReadableStream({start(c){stream=c}}),{headers:{"content-type":"application/x-ndjson"}});
              d.busy=true;refreshExperience(d);
              window.halfRun={stream,promise:bayAgent.consume(r,d,d.agentEpoch)};
              stream.enqueue(enc.encode(JSON.stringify({type:'running',event:{tool:'compare',by:'model'}})+'\n'));
            }""")
            assert "对照多份材料" in p.inner_text("#working")
            snap(p, "progress")
            assert (
                p.evaluate(r"""async () => {
              const {stream,promise}=window.halfRun,d=activePractice();
              const data={dossier_id:d.dossier_id,agent_report:{draft:'测试'}};
              const raw=new TextEncoder().encode(JSON.stringify({type:'result',data})+'\n');
              for(const v of raw)stream.enqueue(Uint8Array.of(v));
              stream.close();const result=await promise;
              delete window.halfRun;delete d.progress;d.busy=false;refreshExperience(d);
              return result.agent_report.draft;
            }""")
                == "测试"
            )
            assert p.evaluate(r"""async ()=>{
              const d=activePractice();
              for(const line of ['{"type":"start"}','{"type":"error"}','{"type":"result","data":{"dossier_id":"wrong","agent_report":{}}}']){
               const r=new Response(line+'\n',{headers:{"content-type":"application/x-ndjson"}});
               try{await bayAgent.consume(r,d,d.agentEpoch);return false}catch{}
              }
              return true;
            }""")
            print("Passed: streamed progress, UTF-8 fragments, incomplete and foreign results")
            q = page(390, "zh-CN")
            send(q, "我被ai代替了 我在深圳工作1年怎么办 公司给我n2")
            send(q, "我月薪工资10000rmb 公司提出")
            send(q, "单方违法解除")
            message=q.locator(".msg-a").last
            assert "你认为" in message.inner_text() and "本案已记录" not in message.inner_text()
            message.locator("details.formula-det").first.locator("summary").first.click()
            answer = message.inner_text()
            assert all(
                x in answer for x in ("本案已记录", "深圳", "工龄 1 年", "公司先提出", "10,000", "待核实")
            ), answer
            assert "谁提出" not in answer and "发起方" not in answer
            assert answer.count("过去 12 个月的税前应发平均工资") == 1, answer
            snap(q, "remember-case")
            result = send(q, "一样")
            assert "应发均薪 CNY 10,000" in result["case_summary"]
            send(q, "之前我说了什么")
            assert "已记录" in q.locator(".msg-a").last.inner_text()
            assert not q.locator(".msg-a").last.locator(".actionPlan,.qchip").count()
            q.close()
            print("Passed: mobile departure memory, brief answers, recap without repeated questions")
            for width in (1366, 375):
                for lang in ("zh-CN", "zh-HK", "en"):
                    q = page(width, lang)
                    snap(q, f"home-{width}-{lang}")
                    q.click("#bayExample")
                    result = send(q)
                    assert result["cash"]["gap"] == "30000", result["events"]
                    assert "14 / 12" in q.inner_text(".bayDraft")
                    snap(q, f"report-{width}-{lang}")
                    q.locator(".bayTrace summary").click()
                    assert q.locator(".bayTrace li").count() >= 5
                    q.click(".bayJump")
                    expect(q.locator(".bayDraft")).to_be_in_viewport()
                    q.click("[data-bay=prepare]")
                    q.wait_for_selector(".bayBrief")
                    assert q.locator(".bayBrief article").count() == 2
                    q.locator(".bayBrief").scroll_into_view_if_needed()
                    snap(q, f"meeting-{width}-{lang}")
                    q.close()
            print("Passed: desktop/mobile in Simplified Chinese, Traditional Chinese and English")
            assert not errors, errors
        finally:
            if personal_ai._links and p.is_visible("#pkConnected"):
                p.click("#pkDisconnect")
                p.wait_for_load_state("networkidle")
            browser.close()


if __name__ == "__main__":
    main(getpass.getpass("Ephemeral input: ") if "--live" in sys.argv else None)
