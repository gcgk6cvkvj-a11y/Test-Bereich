#!/usr/bin/env python3
"""Exercise the stand-alone pilot on a phone viewport, using in-memory fake accounts."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright

JS = r"""
(() => {
 let session=null, onAuth=()=>{};
 const a='school-a', b='school-b', course='course-a', task='task-a';
 const trainer={id:'trainer-a'}, learner={id:'learner-a'}, peer={id:'learner-b'};
 const byLogin={'trainer@pilot.invalid':trainer,'learner@pilot.invalid':learner,'peer@pilot.invalid':peer};
 const schools=[{id:a,title:'Fiktive Schule A'},{id:b,title:'Fiktive Schule B'}];
 const memberships=[
  {school_id:a,user_id:trainer.id,role:'trainer',display_label:'Ausbilder A'},
  {school_id:a,user_id:learner.id,role:'learner',display_label:'Lernende A'},
  {school_id:b,user_id:peer.id,role:'learner',display_label:'Lernender B'}];
 const courses=[{id:course,school_id:a,title:'Fiktiver Kurs A'}];
 const assignments=[{id:task,course_id:course,school_id:a,title:'Fundstelle angeben',learner_id:learner.id,instructions:'Nenne eine Fundstelle.',created_at:'2026-01-02T00:00:00Z'}];
 const submissions=[],feedback=[];
 function rows(key){
  const me=memberships.find(m=>m.user_id===session?.user.id), table=key.replace('gc_pilot_','');
  if(!me)return [];
  if(table==='schools')return schools.filter(s=>s.id===me.school_id);
  if(table==='memberships')return memberships.filter(m=>m.school_id===me.school_id&&(me.role==='trainer'||m.user_id===me.user_id));
  return ({courses,assignments,submissions,feedback})[table]?.filter(x=>x.school_id===me.school_id)??[];
 }
 const result=data=>({data,error:null});
 function table(key){
  let selected=rows(key);
  const c={select:()=>c,eq(k,v){selected=selected.filter(x=>x[k]===v);return c;},order:()=>c,
   insert(row){if(key!=='gc_pilot_feedback'||session?.user.id!==trainer.id) return {error:true};feedback.push(row);return result(null);},
   then(pass){return Promise.resolve(result(selected)).then(pass);}};
  return c;
 }
 window.supabase={createClient:(url)=>{
  if(url!=='https://api.schul-pilot.invalid')throw Error('wrong fake API origin');
  return {from:table,auth:{
   onAuthStateChange(fn){onAuth=fn;},
   getSession:async()=>result({session}),
   async signInWithPassword({email,password}){
    if(!byLogin[email]||password!=='only-fake-pilot-pass')return {data:{},error:true};
    const user=byLogin[email];session={user};return result({user});
   },
   async signOut(){session=null;onAuth('SIGNED_OUT');return result(null);}
  },async rpc(name,p){
   if(name!=='gc_pilot_submit'||session?.user.id!==learner.id||p.p_school!==a||p.p_assignment!==task)return {error:true};
   submissions.push({id:'s'+submissions.length,assignment_id:task,course_id:course,
     learner_id:learner.id,school_id:a,response:p.p_response,created_at:'2026-01-02T00:00:00Z'});
   return result(submissions.at(-1).id);
  }};
 }};
})();
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True, type=Path)
    parser.add_argument("--browser", required=True)
    args = parser.parse_args()
    base = "https://schul-pilot.invalid"
    errors = []

    def offline(route):
        url = urlsplit(route.request.url)
        if f"{url.scheme}://{url.netloc}" != base:
            route.abort()
            return
        path = url.path if url.path != "/" else "/index.html"
        if path not in {"/index.html", "/app.js", "/pilot-config.js"}:
            route.fulfill(status=404, body="")
            return
        mime = "text/javascript" if path.endswith(".js") else "text/html"
        route.fulfill(status=200, content_type=mime, body=(args.site/path[1:]).read_text())

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, args=["--no-sandbox"])
        ctx = browser.new_context(**pw.devices["iPhone 13"], service_workers="block", locale="de-DE")
        ctx.add_init_script(JS)
        ctx.route("**/*", offline)
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base, wait_until="domcontentloaded")

        def login(role):
            page.get_by_label("E-Mail-Adresse").fill(role+"@pilot.invalid")
            pw_pass = page.get_by_label("Passwort", exact=True)
            pw_pass.fill("only-fake-pilot-pass")
            pw_pass.press("Enter")
            expect(page.get_by_role("heading",name="Meine Schule")).to_be_visible()

        def logout():
            page.get_by_role("button",name="Abmelden").click()
            expect(page.get_by_role("heading",name="Anmelden")).to_be_visible()

        login("learner")
        expect(page.get_by_role("heading",name="Fiktive Schule A")).to_be_visible()
        expect(page.get_by_role("option",name="Fiktive Schule B")).to_have_count(0)
        expect(page.get_by_role("button",name="Schuldaten exportieren")).to_have_count(0)
        page.get_by_text("Antwort einreichen",exact=True).click()
        page.get_by_label("Deine Antwort").fill("Meine fiktive erste Fundstelle.")
        page.get_by_role("button",name="Antwort abgeben").click()
        expect(page.get_by_text("Antwort abgegeben.",exact=True)).to_be_visible()
        logout()
        login("trainer")
        expect(page.get_by_text("Meine fiktive erste Fundstelle.",exact=True)).to_be_visible()
        page.get_by_text("Privates Feedback geben",exact=True).click()
        page.locator("select[name=decision]").select_option("revision")
        page.get_by_label("Rückmeldung",exact=True).fill("Bitte ergänze den Stand.")
        page.get_by_role("button",name="Feedback speichern").click()
        expect(page.get_by_text("Privates Feedback gespeichert.",exact=True)).to_be_visible()
        logout()
        login("peer")
        expect(page.get_by_role("heading",name="Fiktive Schule B")).to_be_visible()
        expect(page.get_by_text("Bitte ergänze den Stand.",exact=True)).to_have_count(0)
        expect(page.get_by_text("Fundstelle angeben",exact=True)).to_have_count(0)
        logout()
        login("learner")
        expect(page.get_by_role("heading",name="Überarbeitung erbeten")).to_be_visible()
        expect(page.get_by_text("Bitte ergänze den Stand.",exact=True)).to_be_visible()
        page.get_by_text("Überarbeitete Antwort einreichen",exact=True).click()
        page.get_by_label("Deine Antwort").fill("Fiktive Fundstelle plus Stand.")
        page.get_by_role("button",name="Antwort abgeben").click()
        expect(page.get_by_text("Fiktive Fundstelle plus Stand.",exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        assert not errors, errors
        print("PASS standalone iPhone emulation: sign-in, submission, private revision, school switch and resubmission. Mock backend only.")
        browser.close()


if __name__ == "__main__":
    main()
