"""Run with Python and Playwright installed. Set BROWSER_EXE to override Edge or Chromium.
All browser requests are fulfilled by a local test client. Uses synthetic records only.
"""
from pathlib import Path
import os,sys,io
from urllib.parse import urlsplit
from unittest.mock import patch


def main():
    from docx import Document
    from fastapi.testclient import TestClient
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
    os.environ["PYTHON_DOTENV_DISABLED"]="1"
    for key in ("SCNET_API_KEY","DASHSCOPE_API_KEY","DEEPSEEK_API_KEY","OPENAI_API_KEY","ARB_LLM_API_KEY"):
        os.environ.pop(key,None)
    from baylabor.api import app

    from playwright.sync_api import sync_playwright
    passed={}
    with TestClient(app) as api,sync_playwright() as pw,patch("urllib.request.urlopen",side_effect=AssertionError("Offline only")):
        edge=Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        b=pw.chromium.launch(executable_path=os.environ.get("BROWSER_EXE") or (str(edge) if edge.exists() else None),headless=True)
        p=b.new_page(viewport={'width':1440,'height':970},locale='zh-CN',service_workers='block')
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        delayed=[]
        def route(r):
            url=urlsplit(r.request.url)
            if url.hostname!="test.invalid":return r.abort()
            a=api.request(r.request.method,url.path+('?'+url.query if url.query else ''),content=r.request.post_data_buffer,headers={'content-type':r.request.headers.get('content-type','application/json')})
            if url.path.endswith('/consult') and b'LATE-TEST' in (r.request.post_data_buffer or b''):
                delayed.append((r,a));return
            r.fulfill(status=a.status_code,body=a.content,content_type=a.headers.get('content-type','application/json'))
        p.route("**/*",route)
        p.set_default_timeout(4100)
        p.goto('https://test.invalid/')
        def wait(ms=210): p.wait_for_timeout(ms)
        def drawer():
            if p.get_attribute('#caseHistoryJump','aria-expanded')!='true':p.click('#caseHistoryJump')
        def language(code):
            p.select_option('#langSel',code)
        def click(q):
            if q.startswith('#demoBtn'):
                if not p.is_visible('#demoToggle'):p.click('#newQuick')
                if not p.is_visible(q):p.click('#demoToggle')
            if q in ('#caseRename','#caseKeep') or q.startswith('#tab-'):drawer()
            p.click(q);wait()
        def case():return p.evaluate('activeDossierId')
        def select(d):
            drawer()
            p.locator('.dos-item[onclick*="'+d+'"]').first.click();wait()
        def check(k,v):
            passed[k]=bool(v);print(k, bool(v),flush=True)
        check('toolbar_retained', all(p.is_visible('#'+k) for k in ('uiBrand','homeShield','regionSel','langSel','btnLargeFont','newQuick','caseHistoryJump')))
        check('feature_navigation_in_drawer',p.locator('#panelDossiers .ntab').count()==6 and not p.locator('.topbar .ntab').count())
        click('#demoBtnSz')
        a=case()
        check('sz', '30,000' in p.inner_text('#cardsMount'))
        click('#tab-tools')
        click('#offerSwitch');click('#jobType');click('#offerOptional')
        p.fill('#ofALbl','DEMO-WORK-ALPHA');p.fill('#ofABase','30501');p.fill('#ofBBase','19802')
        click('#btnOfferRun')
        check('offer_loaded','DEMO-WORK-ALPHA' in p.inner_text('#offerOut'))
        click('#coachSwitch')
        p.fill("#coachInput","DRAFT-COACH-A")
        click('#tab-paycheck'); p.evaluate('openPayRecords()'); p.fill('#pkContractBase','14141')
        click('#tab-privacy'); p.fill('#remTitle','ALPHA-MEMO')
        click('#tab-advisor')
        p.fill('#chatInput','TEST-ALPHA')
        p.set_input_files('#workerFileInput',{'name':'alpha-demo.txt','mimeType':'text/plain','buffer':b'Sample draft only.'})
        language('en')
        check('en_unchanged',p.input_value('#chatInput')=='TEST-ALPHA' and p.is_visible('#fileBar'))
        click('#demoBtnHk');h=case()
        check('hk',a!=h and p.input_value('#regionSel')=='HK' and '30,000' not in p.inner_text('#cardsMount'))
        check('no_other_input',not p.input_value('#chatInput') and not p.is_visible('#fileBar'))
        check('no_other_offer',p.input_value('#ofALbl')!='DEMO-WORK-ALPHA' and 'DEMO-WORK-ALPHA' not in p.locator('#offerOut').text_content())
        check('no_other_reminder',not p.input_value('#remTitle'))
        p.fill('#chatInput','TEST-HK-B')
        language('zh-HK')
        select(a)
        check('sz_back', '30,000' in p.inner_text('#cardsMount') and p.input_value('#regionSel')=='PRC')
        check('draft_return',p.input_value('#chatInput')=='TEST-ALPHA')
        check('file_return',p.is_visible('#fileBar') and 'alpha-demo.txt' in p.inner_text('#fileBar'))
        check('other_forms_back',p.input_value('#ofALbl')=='DEMO-WORK-ALPHA' and 'DEMO-WORK-ALPHA' in p.locator('#offerOut').text_content() and p.input_value('#coachInput')=='DRAFT-COACH-A' and p.input_value('#pkContractBase')=='14141' and p.input_value('#remTitle')=='ALPHA-MEMO')
        with p.expect_download() as dl:p.click('#btnExportFormal')
        doc=Document(io.BytesIO(dl.value.path().read_bytes()))
        txt='\n'.join(q.text for q in doc.paragraphs)+'\n'.join(c.text for tbl in doc.tables for row in tbl.rows for c in row.cells)
        check('docx_matches_case',a in txt and h not in txt and '30,000' in txt)
        select(h)
        check('second_draft',p.input_value('#chatInput')=='TEST-HK-B' and not p.is_visible('#fileBar'))
        select(a)
        if p.is_visible('#fileBar'):click('#fileBar button')
        p.fill('#chatInput','LATE-TEST 深圳工作三年，月薪一万元，给我三万。')
        click('#btnSend')
        select(h)
        rt,resp=delayed.pop()
        rt.fulfill(status=resp.status_code,body=resp.content,content_type='application/json')
        wait()
        check('late_result_isolated',case()==h and 'LATE-TEST' not in p.inner_text('#chatFeed') and '30,000' not in p.inner_text('#cardsMount'))
        check('temporary_by_default',p.evaluate('localStorage.length')==0)
        select(a)
        check('late_result_correct_case','LATE-TEST' in p.inner_text('#chatFeed'))
        p.once('dialog',lambda dialog:dialog.accept("案例 ALPHA"))
        click('#caseRename')
        p.fill('#caseFind','ALPHA')
        check('title_search',p.locator('.dos-item').count()==1 and '案例 ALPHA' in p.locator('.dos-title').first.inner_text())
        p.fill('#caseFind','')
        p.keyboard.press('Escape')
        p.fill('#chatInput','DRAFT-DO-NOT-STORE')
        p.evaluate("""() => {
            const items=new DataTransfer();
            items.items.add(new File(['sample text'],'demo-file-ONLY.txt',{type:'text/plain'}));
            document.querySelector('#panelChat').dispatchEvent(new DragEvent('drop',{dataTransfer:items,bubbles:true,cancelable:true}));
        }""")
        check('drop', 'demo-file-ONLY' in p.inner_text('#fileBarText'))
        p.once('dialog',lambda dialog:dialog.accept())
        click('#caseKeep')
        p.keyboard.press('Escape')
        data=p.evaluate('JSON.stringify(localStorage)')
        check('only_opted_text',('LATE-TEST' in data and 'demo-file-ONLY' not in data and 'DRAFT-DO-NOT-STORE' not in data and 'DEMO-WORK-ALPHA' not in data and '14/18/20/18' not in data))
        language('zh-CN')
        click('#caseView')
        check('chat_view',not p.is_visible('#demoChips') and p.is_visible('#panelCards'))
        p.set_viewport_size({'width':390,'height':844})
        for lang in ('en','zh-CN','zh-HK'):
            language(lang)
            wait()
            check('mobile_'+lang, p.evaluate("document.documentElement.scrollWidth<=innerWidth") and p.input_value('#chatInput')=='DRAFT-DO-NOT-STORE' and 'demo-file-ONLY' in p.inner_text('#fileBarText'))
        click('#caseHistoryJump')
        check('switch_jump',p.evaluate("document.activeElement.id==='caseFind'"))
        p.reload(wait_until='domcontentloaded')
        wait()
        check('no_autoload', p.input_value('#chatInput')=='' and not p.is_visible('#fileBar') and 'LATE-TEST' not in p.inner_text('#chatFeed'))
        click('#caseHistoryJump')
        check('retention_opt_in',p.locator('.dos-item').count()==2 and '案例 ALPHA' in p.inner_text('#dossierList'))
        p.locator('.dos-item',has_text='案例 ALPHA').first.click()
        wait()
        check('history_review_only','LATE-TEST' in p.inner_text('#chatFeed') and p.is_visible('#caseBanner') and not p.is_enabled('#btnExportFormal') and case()!=a)
        click('#caseKeep')
        check('erasure',p.evaluate('localStorage.length')==0)
        p.reload(wait_until='domcontentloaded');wait()
        check('erasure_reload',p.locator('.dos-item').count()==1)
        p.set_viewport_size({'width':1420,'height':945})
        click('#demoBtnSz')
        click('#caseView')
        p.set_viewport_size({'width':390,'height':844})
        p.evaluate('scrollTo(0,0)')
        wait()

        click('#newQuick')
        p.fill('#chatInput','我在深圳工作三年，月薪一万，公司给我三万让我离职。')
        click('#btnSend')
        draft=p.inner_text('.actionPlan blockquote')
        click('.actionPlan .rehearse')
        check('coach_handoff',p.input_value('#coachInput')==draft and p.is_visible('#studio'))
        check('voice_on_default',p.get_attribute('#readAloud','aria-pressed')=='true')
        click('#readAloud')
        check('voice_mute',p.get_attribute('#readAloud','aria-pressed')=='false')
        check('stage_ready',p.evaluate("!!document.querySelector('#avatar').getContext('webgl') || !!document.querySelector('#flatBay svg')"))
        click('#btnCoachSend')
        check('text_reply',len(p.inner_text('#coachFeed .hr-q'))>15)
        p.evaluate("switchTab('knowledge')")
        check('sample_only',p.is_visible('#bossSlot') and p.get_attribute('#bossSlot a','referrerpolicy')=='no-referrer')
        click('#tab-advisor')
        check('clean_case',not p.is_visible('#bossSlot'))
        with p.expect_download() as kit:
            p.once('dialog',lambda dialog:dialog.accept())
            p.click('#panelCards .kit')
        import zipfile
        check('zip',zipfile.is_zipfile(kit.value.path()))
        # Exercise real touch input on a separate, temporary mobile page.
        mobile=b.new_page(viewport={'width':390,'height':844},has_touch=True,is_mobile=True,service_workers='block')
        mobile.set_default_timeout(5500)
        mobile.on('pageerror',lambda e:errors.append(str(e)))
        mobile.route('**/*',route)
        mobile.goto('https://test.invalid/?private=not-for-sharing')
        touch=mobile.context.new_cdp_session(mobile)
        def swipe(start,end,y=111):
            for step in range(11):
                touch.send('Input.dispatchTouchEvent',dict(type='touchMove' if step else 'touchStart',
                    touchPoints=[dict(id=1,x=start+(end-start)*step/10,y=y)]))
            touch.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
            mobile.wait_for_timeout(400)
        def is_open():
            return mobile.get_attribute('#caseHistoryJump','aria-expanded')=='true'
        swipe(280,55)
        check('closed_left_swipe_ignored',not is_open())
        swipe(42,267)
        check('open_right_swipe',is_open() and mobile.is_visible('#caseFind'))
        swipe(248,55,y=260)
        check('close_left_swipe',not is_open())
        mobile.select_option('#compactArea','深圳')
        check('mobile_region',mobile.input_value('#regionSel')=='PRC' and mobile.input_value('#citySel')=='深圳')
        mobile.fill('#chatInput','private draft')
        mobile.click('#newQuick')
        mobile.click('#caseHistoryJump')
        mobile.click('.drawerNew')
        check('new_chat_both_actions',not mobile.input_value('#chatInput') and mobile.locator('.dos-item').count()==3)
        mobile.click('#caseHistoryJump')
        mobile.click('#tab-paycheck')
        mobile.click('#caseHistoryJump')
        mobile.click('#mobileCode')
        check('qr_public_tool_only',mobile.input_value('#qrURL')=='https://baylabor.netlify.app/#contract')
        mobile.click('#sheetClose')
        mobile.click('#mySettings')
        mobile.select_option('#settingLang','en')
        mobile.click('#gentleMotion')
        check('drawer_preferences',mobile.input_value('#langSel')=='en' and mobile.evaluate('lowMotion()'))
        mobile.close()
        check('no_browser_errors',not errors)
        print(str(errors)[:120])
        b.close()
        print('PASS',sum(passed.values()),'/',len(passed))
        failed=[name for name,ok in passed.items() if not ok]
        assert not failed, failed


if __name__ == "__main__":
    main()
