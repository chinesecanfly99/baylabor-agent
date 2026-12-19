"""Feed 64 ms packets to the actual web audio callback. Use a controlled offline decoder."""

import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

PCM = r"""
window.pending=[];window.sent=[];window.tracks=[];
Object.defineProperty(navigator,'mediaDevices',{value:{
 async getUserMedia(){
   const track={stop(){this.ended=true}};
   tracks.push(track);
   return {getAudioTracks:()=>[track],getTracks:()=>[track]};
 }
}});
class NodeStub{connect(){} disconnect(){}}
window.AudioContext=class {
 resume(){return Promise.resolve()}
 close(){return Promise.resolve()}
 createGain(){return {gain:{},...new NodeStub(),connect(){},disconnect(){}}}
 createMediaStreamSource(){return new NodeStub()}
 createScriptProcessor(){return window.audio=new NodeStub()}
};
window.feed=(count,sound=true)=>{
 const samples=new Float32Array(1024).fill(sound?.08:0);
 for(let i=0;i<count;i++)audio.onaudioprocess?.({inputBuffer:{sampleRate:16000,getChannelData:()=>samples}});
};
"""


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    for key in list(os.environ):
        if key.startswith(("SCNET_", "QIANWEN_", "DASHSCOPE_", "DEEPSEEK_", "OPENAI_", "ARB_LLM_")):
            del os.environ[key]
    from baylabor.api import app

    with tempfile.TemporaryDirectory() as tmp, TestClient(app) as api, sync_playwright() as pw:
        os.environ["BAYLABOR_OPS_DB"] = tmp + "/test.sqlite3"
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        b = pw.chromium.launch(
            executable_path=os.environ.get("BROWSER_EXE") or (str(edge) if edge.exists() else None)
        )
        errors = []
        p = b.new_page(
            viewport={"width": 375, "height": 844},
            is_mobile=True,
            has_touch=True,
            locale="zh-CN",
            service_workers="block",
        )
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("dialog", lambda d: (errors.append("unexpected confirm"), d.dismiss()))

        def route(r):
            url = urlsplit(r.request.url)
            if url.hostname != "test.invalid" or r.request.method != "GET" or url.path.endswith("/news"):
                return r.abort()
            res = api.get(url.path)
            r.fulfill(
                status=res.status_code,
                body=res.content,
                content_type=res.headers.get("content-type", "application/json"),
            )

        p.route("**/*", route)
        p.set_default_timeout(5000)
        p.add_init_script(PCM)
        p.goto("https://test.invalid/", wait_until="networkidle")
        p.select_option("#langSel", "zh-CN")
        p.evaluate("""()=>{
         transcribeCoachPCM=(raw,signal)=>new Promise(resolve=>pending.push({raw,signal,resolve}));
         sendCoachTurn=words=>sent.push(words);
        }""")

        def snap(name):
            if os.environ.get("BAY_TEST_SHOTS"):
                p.screenshot(path=str(Path(os.environ["BAY_TEST_SHOTS"]) / (name + ".png")))

        def icons(ids):
            for w in (320, 375, 399, 414, 430, 960):
                p.set_viewport_size({"width": w, "height": 844})
                for ident in ids:
                    button = p.locator("#" + ident)
                    assert button.is_visible() and button.get_attribute("aria-label"), (ident, w)
                    icon = button.locator("svg")
                    assert icon.is_visible() and icon.bounding_box()["width"] >= 19, (ident, w)
                    assert button.bounding_box()["height"] >= 43, (ident, w)
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), w
            p.set_viewport_size({"width": 430, "height": 900})

        def ready():
            p.wait_for_function("!!window.audio?.onaudioprocess")

        icons(["btnAttach", "voice", "moreOptions"])
        snap("voice-home")
        p.fill("#chatInput", "前文")
        p.tap("#voice")
        ready()
        p.evaluate("feed(22);feed(6,false)")
        assert p.evaluate("pending.length===1 && !!listening && audio.onaudioprocess!=null")
        assert p.evaluate("pending[0].raw.findIndex(x=>x!==0)===6400")
        assert p.evaluate("pending[0].raw.length-6400<25*1024")
        p.evaluate("pending.shift().resolve('我在深圳工作一年然后')")
        p.evaluate("feed(30,false)")
        assert p.input_value("#chatInput") == "前文" and p.is_visible("#draftPreview")
        snap("voice-caption")
        p.evaluate("feed(18);feed(8,false)")
        assert p.evaluate("pending.length===1")
        p.evaluate("pending.shift().resolve('公司提出解除')")
        p.evaluate("feed(45,false)")
        assert p.input_value("#chatInput") == "前文 我在深圳工作一年然后公司提出解除"
        assert p.evaluate("tracks.at(-1).ended&&!listening&&!sent.length")
        # A manual finish does not re-upload a phrase already being transcribed.
        p.tap("#voice")
        ready()
        p.evaluate("feed(15);feed(6,false)")
        p.tap("#voice")
        assert p.evaluate("pending.length===1 && tracks.at(-1).ended")
        p.evaluate("pending.shift().resolve('月薪一万元')")
        assert p.input_value("#chatInput").endswith("月薪一万元")
        p.tap("#voice")
        ready()
        p.evaluate("feed(15);feed(6,false)")
        p.tap("#discardVoice")
        assert p.evaluate("pending[0].signal.aborted")
        p.evaluate("pending.shift().resolve('过时内容')")
        assert "过时" not in p.input_value("#chatInput")
        print(
            "PCM draft: early upload, long unfinished pause, resumption, stop once, cancellation, no dialogs"
        )
        p.evaluate("switchTab('tools');selectStudio(false)")
        icons(["attachCoach", "holdCoach", "micCoach", "voiceAI"])
        snap("voice-practice")
        p.tap("#micCoach")
        ready()
        p.evaluate("feed(20);feed(19,false)")
        assert p.evaluate("!sent.length&&pending.length===1")
        p.evaluate("feed(9);pending.shift().resolve('我希望')")
        assert p.evaluate("!sent.length")
        p.evaluate("feed(10);feed(10,false)")
        p.evaluate("pending.shift().resolve('书面确认')")
        p.evaluate("feed(20,false)")
        assert p.evaluate("sent.length===1&&sent[0]==='我希望书面确认'"), p.evaluate("sent")
        p.evaluate("stopCall();beginVoice('hold',{id:'key'})")
        ready()
        p.evaluate("feed(20);feed(70,false)")
        assert p.evaluate("!pending.length&&sent.length===1")
        p.evaluate("byId('holdCoach').dispatchEvent(new KeyboardEvent('keyup',{key:'Enter'}))")
        assert p.evaluate("pending.length===1")
        p.evaluate("pending.shift().resolve('按住说话')")
        assert p.evaluate("sent.length===2")
        p.evaluate("stopCall()")
        assert not errors, errors
        print(
            "PCM coach: resume during ASR, exactly one message, hold waits for release. Icons visible 320–960px"
        )
        b.close()


if __name__ == "__main__":
    main()
