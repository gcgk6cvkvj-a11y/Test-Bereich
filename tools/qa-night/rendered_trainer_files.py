#!/usr/bin/env python3
"""Verify trainer-file role display and retry using only synthetic browser fixtures."""
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from rendered_course_search import MOCK
from rendered_login import FAKE_ORIGIN, FAKE_SITE, bind_original_page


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
        assert sha == args.expected_sha, (sha, args.expected_sha)
    bound = bind_original_page(html.decode("utf-8"))
    assets = {"/Test-Bereich/assets/" + n: (mime, (args.assets / n).read_bytes())
              for n, mime in [("gc-install-hint.js", "application/javascript"),
                              ("gc-install-hint.css", "text/css")]}
    blocked, errors = [], []
    mock = MOCK
    def inject(anchor, extra):
        nonlocal mock
        assert mock.count(anchor) == 1, anchor
        mock = mock.replace(anchor, extra)

    anchor='  const learner = {id:uuid(3),email:"learner@campus-smoke.invalid"};'
    inject(anchor, anchor+"""
  const co={id:uuid(4),email:"co-trainer@campus-smoke.invalid"};
  const admin={id:uuid(5),email:"admin@campus-smoke.invalid"};
  window.qaTrainerFileReads=[];
  window.qaRejectTrainerFile=false;
  window.qaHoldTrainerFile=false;
  window.qaTrainerFileRelease=null;
""")
    inject('active()?.id === userA.id || active()?.id === userB.id','active()?.id === userA.id || active()?.id === userB.id || active()?.id === co.id')
    inject('    if(name==="courses")return managed();',"""    if(name==="courses")return active()?[courses[0]]:[];
    if(name==="course_co_trainers")return [{course_id:courses[0].id,trainer_email:co.email}];
    if(name==="course_trainer_files")return [{course_id:courses[0].id,original_filename:"Fiktive Trainerdatei.txt",
      sender_email:userA.email,recipient_email:co.email,message:"Nur eine simulierte Datei",storage_path:"not-a-real-file"}];""")
    inject("""    chain.then=(resolve,reject)=>Promise.resolve({
      data:single ? selected[0]??null : selected,error:null,count:selected.length
    }).then(resolve,reject);""","""    chain.then=(resolve,reject)=>{
      let packet={data:single ? selected[0]??null : selected,error:null,count:selected.length};
      if(name==="course_trainer_files"){
        window.qaTrainerFileReads.push(active()?.email ?? null);
        if(window.qaRejectTrainerFile){
          window.qaRejectTrainerFile=false;
          packet={data:null,error:{message:"offline QA: fake confidential SQL details"}};
        }
        if(window.qaHoldTrainerFile){
          window.qaHoldTrainerFile=false;
          return new Promise(done=>{window.qaTrainerFileRelease=()=>done(packet);}).then(resolve,reject);
        }
      }
      return Promise.resolve(packet).then(resolve,reject);
    };""")
    inject('gc_pilot_route:"legacy",ba_admin:false','gc_pilot_route:"legacy",ba_admin:active()?.id===admin.id')
    inject('[userA,userB,learner].find','[userA,userB,learner,co,admin].find')

    def offline(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if url.scheme + "://" + url.netloc != FAKE_ORIGIN or req.method != "GET":
            blocked.append((req.method, url.netloc))
            route.abort()
        elif path == "/Test-Bereich/":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=bound)
        elif path == "/Test-Bereich/qa-in-memory-sdk.js":
            route.fulfill(status=200, content_type="application/javascript", body=mock)
        elif path in assets:
            mime, data = assets[path]
            route.fulfill(status=200, content_type=mime, body=data)
        else:
            route.fulfill(status=404, content_type="text/plain", body="Unused asset")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.browser.resolve()), headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-background-networking"])
        ctx = browser.new_context(**pw.devices["iPhone 13"], locale="de-DE",
            reduced_motion="reduce", service_workers="block")
        ctx.route("**/*", offline)
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(FAKE_SITE, wait_until="domcontentloaded")
        page.locator("#gcInstallDismiss").click()
        tests = [
            ("learner", False), ("trainer-b", False), ("trainer-a", True),
            ("co-trainer", True), ("admin", True),
        ]
        section = page.locator("#baTrainerFileSection")
        heading = page.locator("#baTrainerFilesTitle")
        filelist = page.locator("#baTrainerFiles")
        status = page.locator("#baTrainerFilesNotice")
        retry = page.locator("#baTrainerFilesRetry")

        def login(role):
            page.locator("#loginEmail").fill(role+"@campus-smoke.invalid")
            page.locator("#loginPassword").fill("only-a-mock-password")
            page.locator("#loginPassword").press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)
            page.locator("#mainNav [data-open-menu]").click()
            page.locator('#sidebar [data-page="courses"]').click()

        def course():
            page.locator("#myCoursesList .btn-open-course").click()
            expect(page.locator("#courseDetailTitle")).to_have_text("Prüfung Älter")
            expect(page.get_by_role("heading",name="Kursmitteilungen")).to_be_visible()

        def logout():
            page.locator("#logoutBtn").click()
            expect(page.locator("#loginView")).to_be_visible()
            expect(section).to_have_count(0)

        expected = []
        for role, allowed in tests:
            login(role)
            course()
            if allowed:
                expected.append(role+"@campus-smoke.invalid")
                expect(section).to_be_visible()
                expect(page.locator("#baSendTrainerFile")).to_be_visible()
                expect(filelist).to_contain_text("Fiktive Trainerdatei")
            else:
                expect(section).to_have_count(0)
            assert page.evaluate("qaTrainerFileReads") == expected
            logout()
        print("PASS learner and unrelated trainer have no trainer-file panel or reads; owner, co-trainer and admin do")

        login("trainer-a")
        page.evaluate("qaRejectTrainerFile=true")
        course()
        expect(status).to_have_text("Der Trainer-Dateiaustausch konnte nicht geladen werden.")
        expect(filelist).not_to_contain_text("confidential")
        expect(retry).to_be_visible()
        retry.press("Enter")
        expect(filelist).to_contain_text("Fiktive Trainerdatei")
        expect(retry).to_be_hidden()
        expect(heading).to_be_focused()
        page.locator("#backToCourses").click()
        page.evaluate("qaHoldTrainerFile=true")
        course()
        page.wait_for_function("typeof qaTrainerFileRelease === 'function'")
        expect(page.locator("#baPopups")).to_be_visible()
        logout()
        login("learner")
        course()
        page.evaluate("qaTrainerFileRelease()")
        expect(section).to_have_count(0)
        assert page.evaluate("qaTrainerFileReads.slice(-3)") == ["trainer-a@campus-smoke.invalid"]*3
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        print("PASS generic error and keyboard retry; old trainer file response does not repaint on account switch")
        ctx.close()
        browser.close()
    assert not errors, errors
    assert not blocked, blocked
    print("READ-ONLY: routed in memory. Stage blob:", sha)


if __name__ == "__main__":
    main()
