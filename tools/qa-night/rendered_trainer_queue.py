#!/usr/bin/env python3
"""Offline Chromium smoke for the Test-Bereich Ausbilder-Übersicht filters."""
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
    {id:uuid(10), name:"Testkurs A",trainer_email:userA.email},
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
        panel = page.locator("#gcTrainerReview")
        course = page.locator("#gcTrainerReviewCourse")
        state = page.locator("#gcTrainerReviewState")
        queue = page.locator("#gcTrainerReviewList > li")
        total = page.locator("#gcTrainerReviewTotal")
        expect(panel).to_be_visible()
        expect(total).to_have_text("17")
        expect(course.locator("option")).to_have_count(4)
        expect(course).not_to_contain_text("Anderer Testkurs")
        expect(state).to_have_value("all")
        expect(queue).to_have_count(8)

        course.select_option(label="Testkurs A")
        expect(total).to_have_text("15")
        state.select_option("new")
        expect(total).to_have_text("12")
        expect(page.locator("#gcTrainerReviewRevised")).to_have_text("0")
        expect(queue).to_have_count(8)
        expect(page.locator("#gcTrainerReviewPageLabel")).to_contain_text("1")
        page.locator("#gcTrainerReviewNext").click()
        expect(queue).to_have_count(4)
        expect(page.locator("#gcTrainerReviewPageLabel")).to_contain_text("2")
        a_course = course.input_value()
        last = page.evaluate("window.qaQueueCalls.at(-1)")
        assert (last["page"],last["course"],last["state"]) == (2,a_course,"new"),last

        target = queue.first.get_by_role("button",name="Bewerten",exact=False)
        label = target.get_attribute("aria-label")
        target.click()
        expect(page.locator("#courseDetailTitle")).to_have_text("Testkurs A")
        expect(page.locator("#baModal")).to_be_visible()
        page.locator("#baCancel").click()
        expect(page.locator("#baModal")).to_have_count(0)
        page.locator("#backToCourses").click()
        expect(course).to_have_value(a_course)
        expect(state).to_have_value("new")
        expect(queue).to_have_count(4)
        expect(page.get_by_role("button",name=label,exact=True)).to_be_focused()
        last = page.evaluate("window.qaQueueCalls.at(-1)")
        assert (last["page"],last["course"],last["state"]) == (2,a_course,"new"),last
        print("PASS course/new filter, backend page arguments, and back/focus on the same page")

        state.select_option("resubmitted")
        expect(total).to_have_text("3")
        expect(page.locator("#gcTrainerReviewRevised")).to_have_text("3")
        expect(queue).to_have_count(3)
        course.select_option(label="Testkurs ohne Abgaben")
        expect(total).to_have_text("0")
        expect(queue).to_have_count(0)
        expect(page.locator("#gcTrainerReviewReset")).to_be_visible()
        page.locator("#gcTrainerReviewReset").click()
        expect(state).to_have_value("all")
        expect(course).to_have_value("")
        expect(total).to_have_text("17")
        print("PASS resubmissions, scoped empty state, and resetting both filters")

        page.evaluate("window.qaFailNextQueue()")
        state.select_option("new")
        expect(page.locator("#gcTrainerReviewRetry")).to_be_visible()
        page.locator("#gcTrainerReviewRetry").click()
        expect(total).to_have_text("13")
        expect(page.locator("#gcTrainerReviewRetry")).to_be_hidden()
        course.select_option(label="Testkurs A")
        expect(total).to_have_text("12")
        page.locator("#logoutBtn").click()
        expect(page.locator("#loginView")).to_be_visible()
        login("trainer-b@campus-smoke.invalid")
        expect(total).to_have_text("1")
        expect(course).to_have_value("")
        expect(state).to_have_value("all")
        expect(course.locator("option")).to_have_count(2)
        expect(course).not_to_contain_text("Testkurs A")
        expect(queue).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        print("PASS retry after mock failure, and clear filter/course scope on account switch")

        page.locator("#logoutBtn").click()
        login("learner@campus-smoke.invalid")
        expect(panel).to_be_hidden()
        assert not any(row["user"]=="00000000-0000-4000-8000-000000000003" for row in page.evaluate("window.qaQueueCalls"))
        print("PASS learner never requests trainer queue")
        browser.close()
    assert not errors, "Browser JS errors: "+repr(errors)
    assert not blocked, "Browser attempted a live/non-GET request (blocked): "+repr(blocked)
    print("READ-ONLY: routed in memory, no browser traffic to external services. Stage blob: "+sha)


if __name__ == "__main__":
    main()
