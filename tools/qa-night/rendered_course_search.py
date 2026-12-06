#!/usr/bin/env python3
"""Offline Chromium smoke for the Test-Bereich course search and course creation."""
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from rendered_login import FAKE_ORIGIN, FAKE_SITE, bind_original_page


MOCK = r"""
(() => {
  const uuid = n => "00000000-0000-4000-8000-" + String(n).padStart(12,"0");
  const userA = {id:uuid(1),email:"trainer-a@campus-smoke.invalid"};
  const userB = {id:uuid(2),email:"trainer-b@campus-smoke.invalid"};
  const learner = {id:uuid(3),email:"learner@campus-smoke.invalid"};
  const courses = [
    {id:uuid(10), name:"Prüfung Älter",trainer_email:userA.email},
    {id:uuid(11), name:"Testkurs B",trainer_email:userA.email},
    {id:uuid(12), name:"Testkurs ohne Abgaben",trainer_email:userA.email},
    {id:uuid(13), name:"Anderer Testkurs",trainer_email:userB.email},
  ];
  const rows = [
    ...Array.from({length:15},(_,i)=>({course:courses[0],n:i+1,revised:i>=12})),
    ...Array.from({length:2},(_,i)=>({course:courses[1],n:i+16,revised:i===1})),
    {course:courses[3],n:18,revised:false},
  ].map(({course,n,revised})=>{
    const stamp = new Date(Date.UTC(2026,0,1,0,n)).toISOString();
    return {
      course_id:course.id, course_name:course.name, id:uuid(300+n), material_id:uuid(500+n),
      title:"Testabgabe "+String(n).padStart(2,"0"), user_email:"submission-"+n+"@campus-smoke.invalid",
      created_at:stamp, resubmitted_at:revised ? stamp : null, status:"eingereicht",
      submission_text:"Fiktive Einreichung"
    };
  });
  const materialRows = rows.map(x=>({id:x.material_id,course_id:x.course_id,title:x.title,is_homework:true,homework_scope:"course"}));
  let session = null;
  let listen = null;
  let failNext = false;
  window.qaFailNextQueue = () => { failNext=true; };
  window.qaQueueCalls = [];
  window.qaCourseInserts = [];
  let finishInsert;
  window.qaFinishCourseInsert = success => {
    if(!finishInsert)throw new Error("No simulated request is pending");
    const complete=finishInsert;finishInsert=null;complete(success);
  };
  const active = () => session?.user ?? null;
  const isTrainer = () => active()?.id === userA.id || active()?.id === userB.id;
  const managed = () => courses.filter(c => c.trainer_email === active()?.email);
  function rowsFor(name){
    if(name==="courses")return managed();
    if(name==="course_materials")return materialRows.filter(item=>managed().some(c=>c.id===item.course_id));
    if(name==="course_submissions")return rows.filter(item=>managed().some(c=>c.id===item.course_id));
    if(name==="user_profiles")return active()?[{id:active().id,email:active().email,is_trainer:isTrainer(),trainer_requested:false}]:[];
    return [];
  }
  function table(name){
    const chain = {};
    let selected = rowsFor(name);
    let single = false;
    for(const method of ["select","neq","in","or","order","limit","range","not","is","gt","ilike","filter","contains","insert","update","upsert","delete"]){
      chain[method]=()=>chain;
    }
    if(name==="courses")chain.insert=(rows)=>{
      const entry={...rows[0]};
      window.qaCourseInserts.push(entry);
      return new Promise(resolve=>{
        finishInsert=success=>{
          if(success)courses.unshift({...entry,id:uuid(20+window.qaCourseInserts.length)});
          resolve({data:null,error:success?null:{message:"Synthetic offline error"}});
        };
      });
    };
    chain.eq=(key,value)=>{selected=selected.filter(item=>item[key]===value);return chain;};
    chain.single=chain.maybeSingle=()=>{single=true;return chain;};
    chain.then=(resolve,reject)=>Promise.resolve({
      data:single ? selected[0]??null : selected,error:null,count:selected.length
    }).then(resolve,reject);
    return chain;
  }
  const done = data => ({data,error:null});
  const result = packet => ({
    then(response,reject){return Promise.resolve(packet).then(response,reject);},
    abortSignal(){return this;}
  });
  window.supabase={createClient:()=>({
    from:table, storage:{from:()=>({})},
    rpc(name,args={}){
      if(name==="gc_homework_review_queue_filtered"){
        const page=args.p_page, course=args.p_course_id||null, state=args.p_state;
        window.qaQueueCalls.push({user:active()?.id,page,course,state});
        if(failNext){failNext=false;return result({data:null,error:{message:"Synthetic offline error"}});}
        const visible = managed().map(({id,name})=>({id,name}));
        const scoped = rows.filter(x=>visible.some(c=>c.id===x.course_id));
        const matched = scoped.filter(x=>(!course||x.course_id===course) &&
          (state==="all"||(state==="new"&&!x.resubmitted_at)||(state==="resubmitted"&&!!x.resubmitted_at)));
        return result(done({
          courses:visible,total:matched.length,unfiltered_total:scoped.length,
          resubmitted:matched.filter(row=>row.resubmitted_at).length,
          items:matched.slice((page-1)*8,page*8)
        }));
      }
      const payloads={
        gc_pilot_route:"legacy",ba_admin:false,ba_course_trainer:managed().some(c=>c.id===args.cid),
        gc_my_unread_homework_feedback:{total:0,items:[]},
        gc_my_homework_overview:{open:0,overdue:0,revision:0,items:[]},
      };
      return result(done(payloads[name]??null));
    },
    auth:{
      getSession:async()=>({data:{session},error:null}),
      onAuthStateChange(fn){listen=fn;return {data:{subscription:{unsubscribe(){listen=null;}}}};},
      async signInWithPassword({email,password}){
        const user=[userA,userB,learner].find(x=>x.email===email);
        if(!user||password!=="only-a-mock-password")return {data:{},error:{message:"not a synthetic account"}};
        session={user,expires_at:Math.floor(Date.now()/1000)+3600};
        listen?.("SIGNED_IN",session);
        return {data:{session,user},error:null};
      },
      async signOut(){session=null;listen?.("SIGNED_OUT",null);return {error:null};}
    }
  })};
})();
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--browser", required=True, type=Path)
    parser.add_argument("--expected-sha")
    parser.add_argument("--include-creation",action="store_true",help="Include simulated trainer course creation")
    args = parser.parse_args()
    html = args.html.read_bytes()
    sha = hashlib.sha1(b"blob " + str(len(html)).encode() + b"\0" + html).hexdigest()
    if args.expected_sha:
        assert sha == args.expected_sha, (sha,args.expected_sha)
    bound = bind_original_page(html.decode("utf-8"))
    assets = {
        "/Test-Bereich/assets/" + name:(mime,(args.assets / name).read_bytes())
        for name,mime in [
            ("gc-install-hint.js","application/javascript"),("gc-install-hint.css","text/css")
        ]
    }
    blocked = []
    errors = []

    def offline(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if url.scheme + "://" + url.netloc != FAKE_ORIGIN or req.method != "GET":
            blocked.append((req.method,url.netloc))
            route.abort()
        elif path == "/Test-Bereich/":
            route.fulfill(status=200,content_type="text/html; charset=utf-8",body=bound)
        elif path == "/Test-Bereich/qa-in-memory-sdk.js":
            route.fulfill(status=200,content_type="application/javascript",body=MOCK)
        elif path in assets:
            mime,bytes_ = assets[path]
            route.fulfill(status=200,content_type=mime,body=bytes_)
        else:
            route.fulfill(status=404,content_type="text/plain",body="Unused asset")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(args.browser.resolve()),headless=True,
            args=["--no-sandbox","--disable-dev-shm-usage","--disable-background-networking"]
        )
        context = browser.new_context(**pw.devices["iPhone 13"],locale="de-DE",service_workers="block")
        context.route("**/*",offline)
        page = context.new_page()
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(FAKE_SITE,wait_until="domcontentloaded")
        page.locator("#gcInstallDismiss").click()

        def login(email):
            page.locator("#loginEmail").fill(email)
            page.locator("#loginPassword").fill("only-a-mock-password")
            page.locator("#loginPassword").press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)
            page.locator("#mainNav [data-open-menu]").click()
            page.locator('#sidebar [data-page="courses"]').click()
            expect(page.locator("#courses")).to_be_visible()

        login("trainer-a@campus-smoke.invalid")
        results=page.locator("#myCoursesList .signal-card")
        query=page.locator("#gcCourseQuery")
        status=page.locator("#gcCourseListStatus")
        expect(results).to_have_count(3)
        expect(query).to_be_visible()
        query.fill("alter prufung")
        expect(results).to_have_count(1)
        expect(results.first).to_contain_text("Prüfung Älter")
        expect(status).to_have_text("1 von 3 Kursen")
        query.fill("kein passender Kurs")
        expect(results).to_have_count(0)
        expect(status).to_contain_text("Kein Kurs passt")
        page.locator("#gcCourseSearchClear").click()
        expect(query).to_be_focused()
        expect(query).to_have_value("")
        expect(results).to_have_count(3)
        query.fill("prufung")
        results.first.get_by_role("button",name="Kurs öffnen").click()
        expect(page.locator("#courseDetailTitle")).to_have_text("Prüfung Älter")
        page.locator("#backToCourses").click()
        expect(query).to_have_value("prufung")
        expect(results.first.get_by_role("button",name="Kurs öffnen")).to_be_focused()
        page.locator("#logoutBtn").click()
        login("trainer-b@campus-smoke.invalid")
        expect(query).to_have_value("")
        expect(query).to_be_hidden()
        expect(results).to_have_count(1)
        expect(results.first).to_contain_text("Anderer Testkurs")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        print("PASS learner-facing course search: multiple terms and umlauts, counts, empty/reset, detail-return focus, account switch")
        if args.include_creation:
            page.locator("#logoutBtn").click()
            login("trainer-a@campus-smoke.invalid")
            expect(results).to_have_count(3)
            query.fill("prufung")
            expect(results).to_have_count(1)
            opener=page.locator("#createCourseBtn")
            field=page.locator("#courseNameInput")
            submit=page.locator("#submitCreateCourse")
            cancel=page.locator("#cancelCreateCourse")
            form=page.locator("#createCourseForm")
            feedback=page.locator("#gcCreateCourseStatus")
            confirm=page.locator("#gcCourseCreatedStatus")
            opener.click()
            expect(field).to_be_focused()
            field.fill("   ")
            field.press("Enter")
            expect(feedback).to_contain_text("Kursnamen")
            assert page.evaluate("qaCourseInserts.length") == 0
            field.fill("  Neuer Prüfungskurs  ")
            field.press("Enter")
            expect(submit).to_be_disabled()
            expect(cancel).to_be_disabled()
            expect(feedback).to_contain_text("wird angelegt")
            form.evaluate("element=>element.requestSubmit()")
            assert page.evaluate("qaCourseInserts") == [{"name":"Neuer Prüfungskurs","trainer_email":"trainer-a@campus-smoke.invalid"}]
            page.evaluate("qaFinishCourseInsert(false)")
            expect(feedback).to_contain_text("konnte nicht angelegt")
            expect(field).to_have_value("  Neuer Prüfungskurs  ")
            expect(field).to_be_focused()
            expect(query).to_have_value("prufung")
            expect(submit).to_be_enabled()
            field.fill("Neuer Kurs Z")
            field.press("Enter")
            expect(submit).to_be_disabled()
            page.evaluate("qaFinishCourseInsert(true)")
            expect(form).to_be_hidden()
            expect(query).to_have_value("")
            expect(confirm).to_have_text("Kurs „Neuer Kurs Z“ wurde angelegt.")
            expect(results).to_have_count(4)
            expect(results.first).to_contain_text("Neuer Kurs Z")
            expect(page.locator("#gcCourseListTitle")).to_be_focused()
            print("PASS course creation: Enter, blank validation, pending duplicate suppression, failure keeps input and filter, success shown in list")
            opener.click()
            field.fill("Abgebrochener Entwurf")
            cancel.click()
            expect(opener).to_be_focused()
            opener.click()
            expect(field).to_have_value("")
            field.fill("Alter Kontovorgang")
            field.press("Enter")
            expect(submit).to_be_disabled()
            page.locator("#logoutBtn").click()
            login("trainer-b@campus-smoke.invalid")
            expect(results).to_have_count(1)
            opener.click()
            field.fill("Neuer Kontoentwurf")
            page.evaluate("qaFinishCourseInsert(true)")
            expect(form).to_be_visible()
            expect(field).to_have_value("Neuer Kontoentwurf")
            expect(field).to_be_focused()
            expect(submit).to_be_enabled()
            expect(confirm).to_be_hidden()
            expect(results).to_have_count(1)
            expect(results.first).to_contain_text("Anderer Testkurs")
            page.locator("#logoutBtn").click()
            login("learner@campus-smoke.invalid")
            expect(opener).to_be_hidden()
            expect(form).to_be_hidden()
            assert page.evaluate("qaCourseInserts.length") == 3
            print("PASS course creation: cancel focus, late completion does not affect another account; learner has no creation UI")
        browser.close()
    assert not errors, "Browser JS errors: "+repr(errors)
    assert not blocked, "Browser attempted a live/non-GET request (blocked): "+repr(blocked)
    print("READ-ONLY: routed in memory, no browser traffic to external services. Stage blob: "+sha)


if __name__ == "__main__":
    main()
