"""Offline Playwright checks for dictation, coach sessions and screenshot drafts."""
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient

# No real microphone, cloud recognition, voice synthesis or model service.
DEVICE = """
for(const prop of ['mediaDevices','getUserMedia','webkitGetUserMedia','mozGetUserMedia']){
 Object.defineProperty(navigator,prop,{value:undefined});
}
window.starts=0;
window.SpeechRecognition=class {
 start(){window.mic=this;starts++;this.onstart()}
 abort(){this.aborted=true}
 stop(){this.stopped=true}
 emit(word,final=true){
   const r=[{transcript:word}];r.isFinal=final;this.onresult({results:[r]});
 }
};
window.SpeechSynthesisUtterance=class {};
Object.defineProperty(window,'speechSynthesis',{value:{
 getVoices:()=>[],cancel(){},addEventListener(){},
 speak(u){u.onstart();setTimeout(()=>u.onend(),5)}
}});
"""


def exercise(p, api):
    errors, posts = [], []
    p.on("pageerror", lambda e: errors.append(str(e)))
    dialogs=[]
    p.on("dialog",lambda dialog:(dialogs.append(dialog.type),dialog.accept()))
    p.add_init_script(DEVICE)

    def route(r):
        req = r.request
        url = urlsplit(req.url)
        if url.hostname != "test.invalid":
            return r.abort()
        if req.method == "POST":
            posts.append((url.path, req.post_data_buffer))
            if url.path.endswith("/signing/extract"):
                return r.fulfill(json={"text": "Original amount 500", "kind": "ocr"})
            if url.path.endswith("/consult-with-file"):
                return r.fulfill(status=503, json={})  # Check recovery on failed submit.
            return r.abort()
        response = api.get(url.path)
        r.fulfill(status=response.status_code, body=response.content,
                  content_type=response.headers.get("content-type", "application/json"))

    p.route("**/*", route)
    p.set_default_timeout(5000)
    p.goto("https://test.invalid/")
    p.wait_for_selector("#voice")
    for language, expected in (("zh-CN", "zh-CN"), ("zh-HK", "zh-HK"), ("en", "en-US")):
        p.evaluate("lang=>applyUiLang(lang)", language)
        p.fill("#chatInput", "draft")
        p.tap("#voice")
        assert p.evaluate("window.mic?.lang") == expected, (errors, p.evaluate("[!!listening,usesPCM(),!!Recognition]"))
        p.evaluate("mic.emit('overtime')")
        assert p.input_value("#chatInput")=="draft" and p.is_visible("#draftPreview")
        p.evaluate("""() => {
          const first=[{transcript:'overtime'}],next=[{transcript:'today'}];
          first.isFinal=next.isFinal=true;
          mic.onresult({results:[first,next]});
          mic.onend();
        }""")
        expected_words = "draft overtime today" if language=="en" else "draft overtimetoday"
        assert p.input_value("#chatInput")==expected_words
        assert p.is_hidden("#draftVoice") and p.evaluate("mic.aborted")
        p.tap("#voice")
        p.tap("#discardVoice")
        p.evaluate("mic.emit('cancelled')")
        assert p.input_value("#chatInput")==expected_words and not dialogs
    p.tap("#voice")
    p.tap("#newQuick")
    p.evaluate("mic.emit('late')")
    assert p.input_value("#chatInput") == "" and not posts
    print("Dictation: three languages, continuation, no dialog, cancellation and no auto-send")

    p.set_input_files("#workerFileInput", {"name": "private.png", "mimeType": "image/png",
                                           "buffer": b"SYNTHETIC_IMAGE"})
    assert p.text_content("#btnSend") == "Read"
    p.tap("#btnSend")
    p.wait_for_selector("#imageDraft")
    assert len(posts) == 1 and b"private.png" not in posts[0][1]
    p.fill("#imageDraft", "Corrected amount 800")
    first = p.evaluate("activeDossierId")
    p.tap("#newQuick")
    assert p.input_value("#imageDraft") == ""
    p.evaluate("id=>openChat(id)", first)
    assert p.input_value("#imageDraft") == "Corrected amount 800"
    p.tap("#btnSend")
    p.wait_for_selector("#imageDraft")
    assert len(posts) == 2 and b"Corrected amount 800" in posts[1][1]
    assert not any(value in posts[1][1] for value in (b"Original amount", b"SYNTHETIC_IMAGE", b"private.png"))
    assert p.input_value("#imageDraft") == "Corrected amount 800"
    p.tap("#removePending")
    assert not p.input_value("#imageDraft")
    print("Screenshot: review, edit, isolate, submit corrected text only and restore on failure")

    p.evaluate("switchTab('tools');selectStudio(false)")
    p.fill("#coachInput", "unsent draft")
    p.tap("#voiceAI")
    p.wait_for_selector("#pkReturn")
    assert p.locator("#pkReturn").bounding_box()["y"] >= p.locator(".topbar").bounding_box()["height"]
    p.fill("#pkSecret", "example-not-a-key")
    p.tap("#pkReturn")
    assert p.is_visible("#practice") and not p.input_value("#pkSecret")
    assert p.input_value("#coachInput") == "unsent draft"
    print("Model settings: return to same practice draft, blank secret field")

    p.tap("#micCoach")
    p.evaluate("mic.emit('partial',false)")
    assert p.is_visible("#liveWords")
    p.tap("#captionToggle")
    p.evaluate("mic.emit('another partial',false)")
    assert p.is_hidden("#callCaption") and p.is_hidden("#liveWords")
    p.tap("#captionToggle")
    assert p.is_visible("#liveWords")
    p.tap("#endPractice")
    assert p.evaluate("!phone && mic.aborted")
    p.evaluate("""() => {
      beginVoice('hold',{id:'key'});
      mic.emit('held',false);
      byId('holdCoach').dispatchEvent(new KeyboardEvent('keyup',{key:'Enter'}));
    }""")
    assert p.evaluate("phone.phase==='decoding'&&!phone.pointer")
    p.evaluate("speakReply({speech:'old reply'},true)")
    p.wait_for_timeout(380)
    assert p.evaluate("phone.phase==='decoding'&&mic.stopped&&!mic.aborted&&!playingLine")
    p.evaluate("stopVoice()")
    print("Call: private captions, hang-up, replay cannot restart a released hold")

    p.evaluate("""() => {
      const normal=setTimeout;
      window.setTimeout=(fn,t,...args)=>normal(fn,(t===22000||t===35000)?100:t,...args);
      window.requests=[];
      workerFetch=(url,opts)=>new Promise(()=>requests.push(opts.signal));
      void sendCoachTurn('keep my last line');
    }""")
    p.wait_for_selector("#restoreLine")
    assert p.input_value("#coachInput") == "unsent draft"
    p.tap("#restoreLine")
    assert p.input_value("#coachInput") == "unsent draft\nkeep my last line"
    assert p.is_enabled("#btnCoachSend") and p.evaluate("requests.length===1&&requests[0].aborted")
    p.evaluate("""async () => {
      activePractice().coachTurns.push({user:'a',speech:'b'});
      await finishPractice();
    }""")
    assert p.evaluate("!activePractice().reviewBusy&&requests.length===2&&requests[1].aborted")
    assert len(posts) == 2 and not errors, errors
    print("Timeout: release turn and recap, no retries, both drafts recoverable")


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    for key in ("SCNET_API_KEY", "QIANWEN_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY",
                "OPENAI_API_KEY", "ARB_LLM_API_KEY"):
        os.environ.pop(key, None)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BAYLABOR_OPS_DB"] = str(Path(tmp) / "voice.sqlite")
        from baylabor.api import app
        with TestClient(app) as api, sync_playwright() as pw:
            edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
            exe = os.environ.get("BROWSER_EXE") or (str(edge) if edge.exists() else None)
            browser = pw.chromium.launch(executable_path=exe, headless=True)
            page = browser.new_page(viewport={"width": 375, "height": 812}, locale="zh-CN",
                                    service_workers="block", is_mobile=True, has_touch=True,
                                    reduced_motion="reduce")
            exercise(page, api)
            browser.close()


if __name__ == "__main__":
    main()
