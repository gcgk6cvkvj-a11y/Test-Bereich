from pathlib import Path
import argparse,re,json
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser(description="Offline two-account practice history smoke test; all network blocked.")
p.add_argument("--html", required=True, type=Path, help="Local copy of current Test-Bereich index.html")
p.add_argument("--browser", help="Optional Chromium executable; defaults to Playwright Chromium")
args=p.parse_args()
source=args.html.read_text()
source,count=re.subn(r'<script src="https://cdn\.jsdelivr\.net/npm/@supabase/supabase-js@[^"]+"[^>]*></script>','<script src="/mock-supabase.js"></script>',source)
assert count==1
A='aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
B='bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
app_url='https://gleiscampus.test/Test-Bereich/'
mock=r"""
(()=>{const ids={ 'a@example.invalid':'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa','b@example.invalid':'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb' };
let cb=null; let session=JSON.parse(sessionStorage.getItem('mock-session')||'null');
function asQuery(data){return new Proxy({}, {get(t,k){if(k==='then')return f=>Promise.resolve(f({data,error:null,count:Array.isArray(data)?data.length:0})); if(k==='single'||k==='maybeSingle')return ()=>asQuery(Array.isArray(data)?data[0]??null:data);return ()=>asQuery(data);}});}
window.supabase={createClient:()=>({
auth:{getSession:async()=>({data:{session},error:null}),getUser:async()=>({data:{user:session?.user??null},error:null}),onAuthStateChange:f=>(cb=f,{data:{subscription:{unsubscribe(){}}}}),signInWithPassword:async ({email})=>{session={user:{id:ids[email],email},expires_at:4100000000};sessionStorage.setItem('mock-session',JSON.stringify(session));cb?.('SIGNED_IN',session);return {data:{session},error:null};},signOut:async()=>{session=null;sessionStorage.removeItem('mock-session');cb?.('SIGNED_OUT',null);return {error:null};}},
rpc:(name)=>asQuery(name==='gc_pilot_route'?'legacy':name==='ba_admin'?false:[]),
from:(table)=>asQuery(table==='signals'?[{id:'sample1',short:'DEMO',long:'Fiktives Beispiel',meaning:'Ausschließlich Testinhalt',category:'["Sonstige"]',image:''}]:[]),
storage:{from:()=>({})}
})};})();
"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=args.browser)
    context=browser.new_context(viewport={'width':390,'height':844},device_scale_factor=3,is_mobile=True,has_touch=True,service_workers='block')
    outside=[]
    errors=[]
    def router(r):
        if r.request.url==app_url:
            r.fulfill(status=200,content_type='text/html',body=source)
        elif r.request.url=='https://gleiscampus.test/mock-supabase.js':
            r.fulfill(status=200,content_type='application/javascript',body=mock)
        else:
            outside.append(r.request.url)
            r.abort()
    context.route('**/*',router)
    page=context.new_page()
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(app_url,wait_until='domcontentloaded')
    page.evaluate("([a])=>{localStorage.setItem('armando_signal_stats',JSON.stringify({answered:99}));localStorage.setItem('armando_wrong_signals','[93]');localStorage.setItem('gleiscampus.progress.v1:'+a,JSON.stringify({version:1,stats:{answered:8,points:6,exams:2,lastExam:null},wrongSignalIds:[1,5]}));}",[A])
    def signin(who):
        page.locator('#loginEmail').fill(f'{who}@example.invalid')
        page.locator('#loginPassword').fill('safe-only-fixture')
        page.locator('#loginPassword').press('Enter')
        expect(page.locator('#learningHub')).to_be_visible(timeout=5000)
    def logout():
        # Button is in the collapsible main menu.
        if not page.locator('#logoutBtn').is_visible():
            page.locator('#menuBtn').click(force=True)
        page.locator('#logoutBtn').click(force=True)
        expect(page.locator('#loginPassword')).to_be_visible(timeout=5000)
    def stats_answered():
        return page.locator('#statAnswered').text_content()
    signin('a')
    assert stats_answered()=='8' and page.locator('#wrongCount').text_content()=='2'
    page.reload(wait_until='domcontentloaded')
    expect(page.locator('#learningHub')).to_be_visible(timeout=5000)
    assert stats_answered()=='8' and page.locator('#wrongCount').text_content()=='2'
    logout()
    assert stats_answered()=='0' and page.locator('#wrongCount').text_content()=='0'
    signin('b')
    assert stats_answered()=='0' and page.locator('#wrongCount').text_content()=='0'
    page.locator('button[data-open-page="learn"]').click()
    expect(page.locator('#learnShort')).to_be_visible(timeout=5000)
    page.locator('#learnShort').fill('Testantwort')
    page.locator('#learnLong').fill('Testantwort')
    page.locator('#learnMeaning').fill('Testantwort')
    page.locator('#checkLearn').click()
    expect(page.locator('#learnFeedback')).to_be_visible(timeout=5000)
    assert stats_answered()=='1' and page.locator('#wrongCount').text_content()=='1'
    page.reload(wait_until='domcontentloaded')
    expect(page.locator('#learningHub')).to_be_visible(timeout=5000)
    assert stats_answered()=='1' and page.locator('#wrongCount').text_content()=='1'
    logout()
    signin('a')
    assert stats_answered()=='8' and page.locator('#wrongCount').text_content()=='2'
    assert page.evaluate("localStorage.getItem('armando_signal_stats')")==json.dumps({'answered':99},separators=(',',':'))
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors,errors
    print(json.dumps({'actual_app_mobile_browser':True,'mock_backend':True,'checks':['Enter','A scoped history','reload','logout clears','B no A history','B answer saves and reloads','A restored','legacy unchanged','no horizontal overflow','no page errors'],'real_requests':0,'other_requests_blocked_before_network':len(outside)}))
    browser.close()
