from pathlib import Path
import argparse,re,json
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser(description="Offline practice-retry smoke test; all network blocked.")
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
from:(table)=>asQuery(table==='signals'?Array.from({length:7},(_,i)=>({id:'sample'+(i+1),user_id:session?.user?.id,short:'DemoK'+(i+1),long:'Fiktives Beispiel '+(i+1),meaning:'Ausschließlich Testinhalt '+(i+1),category:'["Sonstige"]',image:''})):[]),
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
    page.on('dialog',lambda dialog:dialog.accept())
    page.evaluate("([a])=>{localStorage.setItem('gleiscampus.progress.v1:'+a,JSON.stringify({version:1,stats:{answered:8,points:6,exams:2,lastExam:{correct:2,total:10,date:'2026-12-01T22:00:00Z',wrongIds:['sample1','sample1','missing','sample2','sample3','sample4','sample5','sample6','sample7']}},wrongSignalIds:['sample1','missing','sample2','sample3','sample4','sample5','sample6','sample7']}));}",[A])
    def signin(who):
        page.locator('#loginEmail').fill(f'{who}@example.invalid')
        page.locator('#loginPassword').fill('safe-only-fixture')
        page.locator('#loginPassword').press('Enter')
        expect(page.locator('#learningHub')).to_be_visible(timeout=5000)
    def logout():
        if not page.locator('#logoutBtn').is_visible():
            page.locator('#menuBtn').click(force=True)
        page.locator('#logoutBtn').click(force=True)
        expect(page.locator('#loginPassword')).to_be_visible(timeout=5000)
    def open_exam():
        page.locator('#mainNav button[data-page="examHub"]').click()
        page.locator('button[data-open-page="exam"]').click()
        expect(page.locator('#exam')).to_be_visible()
    def read_progress(id):
        return page.evaluate("(u)=>JSON.parse(localStorage.getItem('gleiscampus.progress.v1:'+u)||'null')",id)
    def answer(short='Nicht passend', long='Nicht passend', meaning='Nicht passend'):
        page.locator('#examShort').fill(short)
        page.locator('#examLong').fill(long)
        page.locator('#examMeaning').fill(meaning)
        page.locator('#submitExam').click()
        expect(page.locator('#examFeedback')).to_be_visible()
        matched=re.findall(r'DemoK[1-7]', page.locator('#examFeedback').inner_text())
        page.locator('#examNext').click()
        return matched[0] if matched else None
    signin('a')
    open_exam()
    expect(page.locator('#startExamRetry')).to_be_visible()
    page.locator('#startExamRetry').click()
    expect(page.locator('#examCounter')).to_have_text('Wiederholung · Frage 1 von 5')
    expect(page.locator('#examTimer')).to_be_hidden()
    answer('DemoK1','Fiktives Beispiel 1','Ausschließlich Testinhalt 1')
    got=[answer() for _ in range(4)]
    expect(page.locator('#examResult')).to_contain_text('Wiederholung beendet')
    expect(page.locator('#examResult')).to_contain_text('zählt nicht als Prüfung')
    saved=read_progress(A)
    assert saved['stats']['exams']==2 and saved['stats']['lastExam']['date']=='2026-12-01T22:00:00Z'
    assert 'sample1' not in saved['wrongSignalIds'] and got==['DemoK2','DemoK3','DemoK4','DemoK5'],got
    page.locator('#startExam').click()
    expect(page.locator('#examCounter')).to_have_text('Frage 1 von 7')
    expect(page.locator('#examTimer')).to_be_visible()
    got=[answer() for _ in range(7)]
    expect(page.locator('#examResult')).to_contain_text('Prüfung beendet')
    saved=read_progress(A)
    assert saved['stats']['exams']==3 and len(saved['stats']['lastExam']['wrongIds'])==7 and len(set(got))==7,(saved,got)
    logout()
    signin('b')
    open_exam()
    expect(page.locator('#startExamRetry')).to_be_hidden()
    assert read_progress(B) is None
    logout()
    signin('a')
    open_exam()
    expect(page.locator('#startExamRetry')).to_be_visible()
    expect(page.locator('#examRetrySummary')).to_contain_text('5 Signale für diese Runde')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not errors,errors
    print(json.dumps({'actual_app_mobile_browser':True,'mock_backend':True,'checks':['retry maximum five','missing and duplicate IDs skipped','no time limit','retry updates practice but not exam count','normal exam saves its errors','reload/account boundaries','no horizontal overflow','no page errors'],'real_browser_requests':0,'other_requests_blocked_before_network':len(outside)}))
    browser.close()
