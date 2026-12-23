"""Offline interaction checks for the embedded panel, with an intercepted worker API."""
from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
import unittest
from zipfile import ZipFile

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

SRC = Path(__file__).resolve().parents[1] / "src" / "baylabor"

FIXTURE = """
window.activeDossierId = "fixture-a";
window.calls = [];
window.store = [];
window.saveReviewFile = () => store.push('save');
window.loadReviewFile = () => store.push('load');
window.importReviewEvidence = () => store.push('import');
window.workerFetch = async (path, options) => {
  const body=JSON.parse(options.body);
  const key = path.split('/').at(-1);
  calls.push({key,body});
  if (key==='revoke') return Response.json({status:'revoked'});
  if (key==='zip') {
    if(window.expired) return Response.json({detail:'changed'},{status:409});
    return new Response(Uint8Array.from(atob(window.zipBytes), x=>x.charCodeAt(0)),
                        {headers:{'Content-Type':'application/zip'}});
  }
  if (key==='settlement') return Response.json({status:'ready',result:['40000.00','14666.67','2000','53366.67']});
  if (key==='citation') return Response.json({status:'extracted',title:body.title,article:body.article,
                                            extract:'Sample excerpt',url:'javascript:alert(123)'});
  if (window.hold) await new Promise(resolve => { window.release=resolve; });
  const rows=body.wages.map(w=>{
    const extra=body.events.filter(e=>e.period===w.period && e.status==='confirmed').reduce((x,e)=>x+Number(e.amount),0);
    return {...w,confirmed:String(extra),adjusted_paid:String(Number(w.paid)+extra),gap:String(Number(w.due)-Number(w.paid)-extra)};
  });
  return Response.json({status:'ready',token:'opaque',currency:'CNY',outstanding:'5500.00',excess:'300.00',
    rows,pending_ids:['R3'],reversed_ids:['R2'],duplicate_count:0,files:['pay','letter'],
    preview:{fields:body.share_fields.includes('gap')?{gap:'5500.00'}:{},sent:false}});
};
"""


@unittest.skipIf(sync_playwright is None, "optional browser test needs Playwright")
class PayPanelBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        options = dict(headless=True, args=["--disable-background-networking", "--disable-sync"])
        if not Path(cls.playwright.chromium.executable_path).exists():
            if not Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe").exists():
                raise unittest.SkipTest("No preinstalled Chromium or Edge")
            options.update(channel="msedge")
        cls.browser = cls.playwright.chromium.launch(**options)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(
            offline=True, service_workers="block", viewport={"width": 390, "height": 844})
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(4000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.addCleanup(self.assertEqual, self.errors, [])
        css = "".join((SRC / name).read_text(encoding="utf8") for name in ("palette.css", "review_panel.css"))
        self.page.set_content('<html lang="zh-CN"><style>body{font:14px sans-serif;margin:0}' + css + '</style></html>')
        self.page.add_script_tag(content=FIXTURE)
        self.page.add_script_tag(content=(SRC / "review_panel.js").read_text(encoding="utf8"))
        self.page.evaluate("() => {openPayReview()}")

    def act(self, name):
        return self.page.locator(f'[data-pr="{name}"]').first

    def field(self, name):
        return self.page.locator(f'[data-bind="{name}"]')

    def review(self):
        self.field("consent").check()
        self.act("submit").click()
        self.page.locator(".pr-month").first.wait_for()

    def test_sample_chart_navigation_and_revocation(self):
        self.assertTrue(self.act("submit").is_disabled())
        self.assertEqual(self.field("wages.0.due").input_value(), "")
        self.act("sample").click()
        self.field("share.gap").check()
        self.review()
        self.assertEqual(self.page.locator(".pr-month").count(), 4)
        self.assertEqual(self.page.locator(".pr-short").count(), 2)
        self.assertEqual(self.page.locator(".pr-over").count(), 1)
        self.assertEqual(self.page.evaluate("calls[0].body.share_fields"), ["gap"])
        self.act("filter").click()
        self.assertEqual(self.page.locator(".pr-month").count(), 3)
        self.act("jump:wages:1").click()
        self.assertEqual(self.page.evaluate("calls.at(-1).key"), "revoke")
        self.assertEqual(self.page.evaluate("document.activeElement.dataset.bind"), "wages.1.period")
        self.assertFalse(self.field("consent").is_checked())
        self.assertEqual(self.page.locator(".pr-month").count(), 0)

    def test_resolved_notices_are_hidden_and_reversals_link_to_the_right_event(self):
        self.page.evaluate("""() => {
          const wages=['2026-01','2026-02','2026-03'].map(
            (period,i)=>({period,due:'100',paid:i===0?'90':'100'}));
          const event=(id,i,status)=>({id,period:wages[i].period,amount:'10',status});
          openPayReview({draft:{region:'HK',wages,events:[
            event('R1',0,'pending'),event('R1',0,'confirmed'),event('R1',0,'pending'),
            event('R2',1,'pending'),event(' R2 ',1,'reversed'),event('R3',2,'pending')
          ]}});
        }""")
        self.review()
        self.act("filter").click()
        self.assertEqual(self.page.locator(".pr-month .pr-between > strong").all_inner_texts(),
                         ["2026-02", "2026-03"])
        self.page.locator(".pr-warning").filter(has_text="R2").click()
        self.assertEqual(self.page.evaluate("document.activeElement.dataset.bind"), "events.4.id")
        self.assertEqual(self.field("events.4.status").input_value(), "reversed")

    def test_zip_is_confirmed_and_bound_to_the_checked_request(self):
        buf = BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("sample.txt", "synthetic")
        self.page.evaluate("(b)=>{window.zipBytes=b}", base64.b64encode(buf.getvalue()).decode())
        self.act("sample").click()
        self.review()
        self.assertTrue(self.act("submit").is_disabled())
        self.field("zipOK").check()
        with self.page.expect_download() as output:
            self.act("submit").click()
        self.assertEqual(output.value.suggested_filename, "BayLabor-review-v1.zip")
        with ZipFile(output.value.path()) as downloaded:
            self.assertEqual(downloaded.read("sample.txt"), b"synthetic")
        requests = self.page.evaluate("calls")
        self.assertEqual(requests[1]["body"], {**requests[0]["body"], "token": "opaque"})
        self.assertEqual(requests[1]["key"], "zip")

    def test_scope_expiry_rejects_old_download(self):
        self.act("sample").click()
        self.review()
        self.page.evaluate("window.expired=true")
        self.field("zipOK").check()
        self.act("submit").click()
        self.field("consent").wait_for()
        self.assertFalse(self.field("consent").is_checked())
        self.assertIn("重新复核", self.page.locator("#prNote").inner_text())

    def test_invalid_month_or_conflicting_receipt_stays_local(self):
        self.act("sample").click()
        self.field("wages.1.period").fill("2026-01")
        self.field("consent").check()
        self.act("submit").click()
        self.assertEqual(self.field("wages.1.period").get_attribute("aria-invalid"), "true")
        self.field("wages.1.period").fill("2026-02")
        self.field("events.1.id").fill("R1")
        self.field("consent").check()
        self.act("submit").click()
        self.assertEqual(self.field("events.1.id").get_attribute("aria-invalid"), "true")
        self.assertEqual(self.page.evaluate("calls.length"), 0)

    def test_isolation_repeated_open_and_text_escaping(self):
        self.act("sample").click()
        for key in ("load", "save", "import"):
            self.act(key).click()
        self.assertEqual(self.page.evaluate("store"), ["load", "save", "import"])
        self.page.evaluate("""() => {
          const draft=getPayReviewDraft();
          draft.narrative='<img id="bad" src=x>';
          draft.local_consent=true;draft.token='stale';draft.share_fields=['gap'];
          openPayReview({draft});
        }""")
        self.assertEqual(self.page.locator("#bad").count(), 0)
        self.assertFalse(self.field("consent").is_checked())
        self.assertNotIn("token", self.page.evaluate("getPayReviewDraft()"))
        self.page.evaluate("activeDossierId='fixture-b'")
        self.assertEqual(self.page.evaluate("getPayReviewDraft().wages[0].due"), "")
        self.page.evaluate("() => {clearPayReview();openPayReview()}")
        self.assertEqual(self.field("wages.0.due").input_value(), "")

    def test_edited_draft_rejects_delayed_result(self):
        self.act("sample").click()
        self.page.evaluate("window.hold=true")
        self.field("consent").check()
        self.act("submit").click()
        self.field("wages.0.paid").fill("77")
        self.page.evaluate("window.release()")
        self.page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
        self.assertFalse(self.field("consent").is_checked())
        self.assertEqual(self.page.locator(".pr-month").count(), 0)

    def test_worksheet_and_citation(self):
        self.act("tab:calc").click()
        self.act("sample").click()
        self.act("submit").click()
        self.page.locator("#prExtra").get_by_text("53,366.67").wait_for()
        self.assertEqual(self.page.evaluate("calls[0].body.record.slice(2,4)"), [36, 12])
        self.act("tab:cite").click()
        self.act("sample").click()
        self.act("submit").click()
        self.page.locator("blockquote").wait_for()
        self.assertEqual(self.page.evaluate("calls.at(-1).body.article"), 24)
        self.assertEqual(self.page.locator("#prExtra a").count(), 0)

    def test_three_languages_at_small_and_large_widths(self):
        for lang in ("zh-CN", "zh-HK", "en"):
            self.page.evaluate("(lang)=>{openPayReview({draft:{},lang})}", lang)
            self.act("sample").click()
            for screen in ("editor", "results"):
                if screen == "results":
                    self.review()
                for width in (320, 390, 768, 1024, 1400):
                    self.page.set_viewport_size({"width": width, "height": 820})
                    overflow = self.page.locator("#payReviewPanel").evaluate("""el=>
                      [el,...el.querySelectorAll('.pr-body,.pr-card,.pr-footer,.pr-line,.pr-month,.pr-totals')]
                      .filter(x=>x.scrollWidth>x.clientWidth+2).map(x=>x.className)""")
                    self.assertEqual(overflow, [], (lang, screen, width))


if __name__ == "__main__":
    unittest.main()
