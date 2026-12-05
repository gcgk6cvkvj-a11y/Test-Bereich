#!/usr/bin/env python3
"""Exercise the staged UI in Chromium with local-only synthetic authentication.

Usage: python tools/qa-night/rendered_login.py --html /tmp/stage-index.html \
  --assets /tmp/stage-assets --browser /path/to/chrome-headless-shell
Place public assets gc-install-hint.js and gc-install-hint.css in --assets.
The harness reads no live database data and routes every browser request in memory.
"""
import argparse
import hashlib
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect, sync_playwright


FAKE_SITE = "https://gleiscampus-qa.invalid/Test-Bereich/"
FAKE_ORIGIN = "https://gleiscampus-qa.invalid"
MOCK_SDK = r"""
(() => {
  const identity = {
    id: '00000000-0000-4000-8000-000000000081',
    email: 'learn@campus-smoke.invalid'
  };
  window.qaSignInRequests = 0;
  const fakeRecovery = location.hash === "#type=recovery&access_token=qa-recovery-fixture";
  const marker = btoa(JSON.stringify({session_id:"synthetic-recovery-session"}));
  let session = fakeRecovery ? {user:identity, access_token:"offline-only."+marker+".not-signed",
    expires_at:Math.floor(Date.now()/1000)+3600} : null;
  let listener = null;
  window.qaPasswordUpdates = 0;
  window.qaSignOuts = 0;
  window.qaResetCalls = [];
  const empty = {data: [], error: null, count: 0};
  function result(payload) {
    return {
      then(resolve, reject) { return Promise.resolve(payload).then(resolve, reject); },
      abortSignal() { return this; }
    };
  }
  function table(name) {
    const records = name === "course_materials" ? materialRows : name === "course_submissions" ? submissionRows : null;
    const chain = result(records ? {data:records,error:null,count:records.length} : empty);
    for (const method of [
      'select','eq','neq','in','or','order','limit','range','not','is','gt',
      'ilike','filter','contains','insert','update','upsert','delete'
    ]) chain[method] = () => chain;
    chain.single = chain.maybeSingle = () => result({
      data: name === 'user_profiles' ? {id:identity.id,is_trainer:false,trainer_requested:false}
        : name === "courses" ? {id:courseId,name:"Beispielkurs",trainer_email:"trainer@campus-smoke.invalid"} : null,
      error: null
    });
    return chain;
  }
  const fixture = {
    id: '00000000-0000-4000-8000-000000000082',
    course_id: '00000000-0000-4000-8000-000000000083',
    title: 'Synthetische Nachtprüfung',
    course_name: 'Beispielkurs',
    due_date: null,
    state: 'open'
  };
  const courseId = fixture.course_id;
  const variant = new URLSearchParams(location.search).get("qa-next");
  const task = (state,id,title) => ({
    ...fixture, state, id:"00000000-0000-4000-8000-0000000000"+id, title
  });
  const revision = task("revision",84,"Synthetische Überarbeitung");
  const overdue = task("overdue",85,"Synthetisch überfällig");
  const open = variant ? task("open",86,"Synthetisch offen") : fixture;
  const feedbackTask = task("open",87,"Synthetische Rückmeldung");
  const feedbackId = "00000000-0000-4000-8000-000000000088";
  const revisionId = "00000000-0000-4000-8000-000000000089";
  const homeworkRows = variant === "revision" ? [revision,overdue,open]
    : variant === "overdue" ? [overdue,open]
    : variant === "empty" ? [] : [open];
  const feedbackAvailable = ["revision","overdue","feedback"].includes(variant);
  let feedbackRead = false;
  const loadHomework = () => ({
    open:homeworkRows.filter(x=>x.state==="open").length,
    overdue:homeworkRows.filter(x=>x.state==="overdue").length,
    revision:homeworkRows.filter(x=>x.state==="revision").length + (variant === "inconsistent" ? 1 : 0),
    items:homeworkRows
  });
  const loadFeedback = () => feedbackAvailable && !feedbackRead
    ? {total:1,items:[{...feedbackTask,material_id:feedbackTask.id,submission_id:feedbackId}]}
    : {total:0,items:[]};
  const materialRows = [...homeworkRows, ...(feedbackAvailable ? [feedbackTask] : [])].map(x=>({
    ...x, is_homework:true, homework_scope:"course",description:"Fiktive Aufgabe für die Prüfung"
  }));
  const submissionRows = feedbackAvailable ? [{
    id:feedbackId, material_id:feedbackTask.id, status:"angenommen",
    review_feedback:{feedback:"Synthetisches Feedback der Testperson",updated_at:"2026-01-01T10:00:00Z",gc_learner_revision:revisionId}
  }] : [];
  if(variant==="revision")submissionRows.push({
    id:"00000000-0000-4000-8000-000000000091",material_id:revision.id,status:"überarbeiten",
    review_feedback:{feedback:"Synthetischer Überarbeitungshinweis",updated_at:"2026-01-01T10:00:00Z"}
  });
  window.qaRpcNames = [];
  let releaseFeedback;
  const gate = new Promise(resolve=>{releaseFeedback=resolve;});
  window.qaReleaseFeedback = () => releaseFeedback({data:loadFeedback(),error:null});
  const rpcPayloads = {
    gc_pilot_route: 'legacy',
    ba_admin: false,
    gc_homework_review_queue: {total:0,resubmitted:0,items:[]}
  };
  window.supabase = {createClient: () => ({
    from: table,
    rpc(name) {
      window.qaRpcNames.push(name);
      const n = window.qaRpcNames.filter(x=>x===name).length;
      if(name==="gc_my_homework_overview")return result({data:loadHomework(),error:null});
      if(name==="gc_my_unread_homework_feedback"){
        if(variant==="error-retry" && n===1)return result({data:null,error:{message:"Synthetic retry needed"}});
        if(variant==="waiting")return result(gate);
        return result({data:loadFeedback(),error:null});
      }
      if(name==="gc_mark_homework_feedback_read"){
        feedbackRead = true;
        return result({data:true,error:null});
      }
      return result({data:rpcPayloads[name] ?? null,error:null});
    },
    auth:{
      getSession: async () => ({data:{session},error:null}),
      onAuthStateChange(fn) {
        listener = fn;
        if(fakeRecovery) queueMicrotask(()=>listener?.("PASSWORD_RECOVERY",session));
        return {data:{subscription:{unsubscribe(){listener=null;}}}};
      },
      async signInWithPassword({email,password}) {
        ++window.qaSignInRequests;
        if (email !== identity.email || password !== 'only-a-mock-password') {
          return {data:{session:null,user:null},error:{message:'Rejected synthetic credentials'}};
        }
        session = {user:identity, expires_at: Math.floor(Date.now()/1000)+3600};
        if (listener) listener('SIGNED_IN',session);
        return {data:{session,user:identity},error:null};
      },
      updateUser: async ({password}) => {
        if(!fakeRecovery || !session || password !== "a-fake-new-password") {
          return {error:{code:"validation_failed"}};
        }
        ++window.qaPasswordUpdates;
        return {data:{user:identity},error:null};
      },
      resetPasswordForEmail: async (email,options) => {
        window.qaResetCalls.push({email,redirectTo:options.redirectTo});
        return email.startsWith("unknown") ? {error:{code:"user_not_found"}} : {error:null};
      },
      signOut: async () => {
        ++window.qaSignOuts;
        session = null;
        if (listener) listener('SIGNED_OUT',null);
        return {error:null};
      }
    },
    storage:{from:()=>({})}
  })};
})();
"""


def bind_original_page(html: str) -> str:
    # Serve a fake SDK instead of downloading/executing the real SDK. Inline app code is unchanged.
    pattern = r'<script\b[^>]*\bsrc="https://cdn\.jsdelivr\.net/npm/@supabase/supabase-js@[^"]+"[^>]*>\s*</script>'
    result, count = re.subn(pattern, '<script src="./qa-in-memory-sdk.js"></script>', html)
    assert count == 1, "Expected exactly one pinned Supabase library reference"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--browser", required=True, type=Path)
    parser.add_argument("--expected-sha")
    parser.add_argument("--include-recovery", action="store_true")
    parser.add_argument("--include-recommendations", action="store_true")
    args = parser.parse_args()
    original = args.html.read_bytes()
    blob_sha = hashlib.sha1(b"blob " + str(len(original)).encode() + b"\0" + original).hexdigest()
    if args.expected_sha:
        assert blob_sha == args.expected_sha, (blob_sha, args.expected_sha)
    index = bind_original_page(original.decode("utf-8"))
    assets = {
        "/Test-Bereich/assets/" + name: (kind, (args.assets / name).read_bytes())
        for name, kind in [
            ("gc-install-hint.js", "application/javascript"),
            ("gc-install-hint.css", "text/css")
        ]
    }
    blocked = []
    errors = []

    def offline(route):
        req = route.request
        url = urlsplit(req.url)
        path = unquote(url.path)
        if url.scheme + "://" + url.netloc != FAKE_ORIGIN or req.method != "GET":
            blocked.append((req.method, url.scheme, url.netloc))
            route.abort()
        elif path == "/Test-Bereich/":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=index)
        elif path == "/Test-Bereich/qa-in-memory-sdk.js":
            route.fulfill(status=200, content_type="application/javascript", body=MOCK_SDK)
        elif path in assets:
            content_type, body = assets[path]
            route.fulfill(status=200, content_type=content_type, body=body)
        else:
            route.fulfill(status=404, content_type="text/plain", body="Not used by this test fixture")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(args.browser.resolve()), headless=True,
            args=["--no-sandbox","--disable-dev-shm-usage","--disable-background-networking"]
        )
        for label, kwargs in [
            ("iPhone 13 emulation", pw.devices["iPhone 13"]),
            ("desktop", {"viewport":{"width":1280,"height":920}})
        ]:
            context = browser.new_context(**kwargs, locale="de-DE", service_workers="block")
            context.route("**/*", offline)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(FAKE_SITE, wait_until="domcontentloaded")
            expect(page.locator("#loginView")).to_be_visible()
            if label == "iPhone 13 emulation":
                expect(page.locator("#gcInstallHint")).to_be_visible()
                page.locator("#gcInstallDismiss").click()
                expect(page.locator("#gcInstallHint")).to_be_hidden()
            email = page.locator("#loginEmail")
            password = page.locator("#loginPassword")
            email.fill("not-an-email")
            password.fill("only-a-mock-password")
            password.press("Enter")
            assert not email.evaluate("node => node.validity.valid"), "Browser considered malformed email valid"
            assert page.evaluate("window.qaSignInRequests") == 0, "Invalid form reached mock Auth"
            email.fill("learn@campus-smoke.invalid")
            password.press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)
            expect(page.locator("#gcHomeworkList").get_by_text("Synthetische Nachtprüfung", exact=True)).to_be_visible(timeout=5000)
            assert page.evaluate("window.qaSignInRequests") == 1, "Enter did not submit exactly once"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Horizontal overflow after login"
            expect(page.locator("#gcSchoolAreaLink")).to_be_hidden()
            context.close()
            print("PASS " + label + ": invalid input blocked, valid Enter signed in, synthetic lesson opened, no overflow")
        if args.include_recovery:
            def recovery_page(path):
                c = browser.new_context(**pw.devices["iPhone 13"], locale="de-DE", service_workers="block")
                c.route("**/*", offline)
                p = c.new_page()
                p.on("pageerror", lambda error: errors.append(str(error)))
                p.goto(FAKE_SITE + path, wait_until="domcontentloaded")
                return c, p

            recovery_path = "?auth=recovery#type=recovery&access_token=qa-recovery-fixture"
            context, page = recovery_page(recovery_path)
            expect(page.locator("#newPasswordView")).to_be_visible(timeout=5000)
            expect(page.locator("#newPasswordInput")).to_be_focused()
            expect(page.locator("#gcInstallHint")).to_be_hidden()
            expect(page.locator("#appMain")).to_be_hidden()
            assert not urlsplit(page.url).query and not urlsplit(page.url).fragment, "Callback URL still carries state"
            page.locator("#newPasswordInput").fill("a-fake-new-password")
            page.locator("#newPasswordConfirm").fill("a-fake-mismatch-password")
            page.locator("#saveNewPasswordBtn").click()
            expect(page.locator("#recoveryMessage")).to_contain_text("stimmen nicht überein")
            assert page.evaluate("window.qaPasswordUpdates") == 0
            page.locator("#newPasswordConfirm").fill("a-fake-new-password")
            page.locator("#newPasswordConfirm").press("Enter")
            expect(page.locator("#loginView")).to_be_visible()
            assert page.evaluate("window.qaPasswordUpdates") == 1
            assert page.evaluate("window.qaSignOuts") == 1
            expect(page.locator("#appMain")).to_be_hidden()
            context.close()
            print("PASS recovery: focus, callback URL cleaned, mismatch refused, synthetic save and logout")

            context, page = recovery_page(recovery_path)
            expect(page.locator("#newPasswordView")).to_be_visible(timeout=5000)
            page.locator("#cancelRecoveryBtn").click()
            expect(page.locator("#loginView")).to_be_visible()
            assert page.evaluate("window.qaPasswordUpdates") == 0
            assert page.evaluate("window.qaSignOuts") == 1
            context.close()
            print("PASS recovery cancellation signs out without changing password")

            messages = []
            for email in ["unknown@campus-smoke.invalid", "learn@campus-smoke.invalid"]:
                context, page = recovery_page("?auth=recovery&error=access_denied&error_code=otp_expired")
                expect(page.locator("#forgotView")).to_be_visible(timeout=5000)
                expect(page.locator("#forgotMessage")).to_contain_text("ungültig oder abgelaufen")
                expect(page.locator("#appMain")).to_be_hidden()
                expect(page.locator("#gcInstallHint")).to_be_hidden()
                page.locator("#forgotEmail").fill(email)
                page.locator("#sendResetBtn").click()
                expect(page.locator("#forgotMessage")).to_contain_text("Wenn ein Konto zu dieser Adresse existiert")
                messages.append(page.locator("#forgotMessage").inner_text())
                reset_calls = page.evaluate("window.qaResetCalls")
                assert reset_calls == [{"email":email,"redirectTo":FAKE_SITE + "?auth=recovery"}]
                context.close()
            assert messages[0] == messages[1], "Different public message for unknown account"
            print("PASS expired recovery: safe recovery view and neutral mocked reset response")

        if args.include_recommendations:
            labels = {
                "revision":"Synthetische Überarbeitung",
                "overdue":"Synthetisch überfällig",
                "feedback":"Synthetische Rückmeldung",
                "open":"Synthetisch offen",
            }
            for variant in ["revision","overdue","feedback","open","empty","error-retry","inconsistent","waiting"]:
                context = browser.new_context(**pw.devices["iPhone 13"], locale="de-DE", service_workers="block")
                context.route("**/*", offline)
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(FAKE_SITE + "?qa-next=" + variant, wait_until="domcontentloaded")
                page.locator("#gcInstallDismiss").click()
                page.locator("#loginEmail").fill("learn@campus-smoke.invalid")
                page.locator("#loginPassword").fill("only-a-mock-password")
                page.locator("#loginPassword").press("Enter")
                expect(page.locator("#appMain")).to_be_visible(timeout=5000)
                candidate = page.locator("#gcNextCandidate")
                action = page.locator("#gcNextAction")
                retry = page.locator("#gcNextRetry")
                if variant in labels:
                    expect(candidate).to_contain_text(labels[variant], timeout=5000)
                    expect(action).to_be_visible()
                    expect(retry).to_be_hidden()
                    calls = page.evaluate("window.qaRpcNames")
                    assert calls.count("gc_my_homework_overview") == 1, calls
                    assert calls.count("gc_my_unread_homework_feedback") == 1, calls
                if variant == "empty":
                    expect(page.locator("#gcHomeworkNotice")).to_contain_text("keine offenen")
                    expect(action).to_be_hidden()
                    expect(retry).to_be_hidden()
                if variant in ("error-retry","inconsistent"):
                    expect(retry).to_be_visible(timeout=5000)
                    expect(action).to_be_hidden()
                    if variant == "error-retry":
                        retry.click()
                        expect(candidate).to_contain_text("Synthetisch offen", timeout=5000)
                        expect(action).to_be_visible()
                        expect(retry).to_be_hidden()
                if variant == "waiting":
                    expect(page.locator("#gcHomeworkList")).to_contain_text("Synthetisch offen")
                    expect(action).to_be_hidden()
                    page.evaluate("window.qaReleaseFeedback()")
                    expect(candidate).to_contain_text("Synthetisch offen", timeout=5000)
                    expect(action).to_be_visible()
                if variant in ("revision","feedback"):
                    action.click()
                    expect(page.locator("#courseDetailTitle")).to_have_text("Beispielkurs", timeout=5000)
                    if variant == "revision":
                        matching_task = page.locator("#courseHomeworkList [data-course-homework]").filter(has_text=labels[variant])
                        expect(matching_task).to_be_focused()
                        expect(matching_task).to_contain_text("Überarbeitung nötig")
                    else:
                        expect(page.locator("#courseHomeworkList .gc-homework-feedback")).to_be_focused()
                        assert page.evaluate("window.qaRpcNames").count("gc_mark_homework_feedback_read") == 1
                    page.locator("#backToCourses").click()
                    expect(page.locator("#learningHub")).to_be_visible()
                    expect(page.locator("#gcNextTitle")).to_be_focused()
                    if variant == "feedback":
                        expect(candidate).to_contain_text("Synthetisch offen")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), variant
                context.close()
                print("PASS next learning step: " + variant)

        browser.close()
    assert not errors, "Browser JS errors: " + repr(errors)
    assert not blocked, "Browser attempted a live/non-GET request (blocked): " + repr(blocked)
    print("READ-ONLY: routed in memory; no browser traffic to external services. Staged HTML blob: " + blob_sha)


if __name__ == "__main__":
    main()
