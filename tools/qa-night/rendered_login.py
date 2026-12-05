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
  let session = null;
  let listener = null;
  const empty = {data: [], error: null, count: 0};
  function result(payload) {
    return {
      then(resolve, reject) { return Promise.resolve(payload).then(resolve, reject); },
      abortSignal() { return this; }
    };
  }
  function table(name) {
    const chain = result(empty);
    for (const method of [
      'select','eq','neq','in','or','order','limit','range','not','is','gt',
      'ilike','filter','contains','insert','update','upsert','delete'
    ]) chain[method] = () => chain;
    chain.single = chain.maybeSingle = () => result({
      data: name === 'user_profiles' ? {id:identity.id,is_trainer:false,trainer_requested:false} : null,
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
  let saved;
  const rpcPayloads = {
    gc_pilot_route: 'legacy',
    ba_admin: false,
    gc_my_unread_homework_feedback: {total:0,items:[]},
    gc_my_homework_overview: {open:1,overdue:0,revision:0,items:[fixture]},
    gc_homework_review_queue: {total:0,resubmitted:0,items:[]}
  };
  window.supabase = {createClient: () => ({
    from: table,
    rpc(name){return result({data:rpcPayloads[name] ?? null,error:null});},
    auth:{
      getSession: async () => ({data:{session},error:null}),
      onAuthStateChange(fn) {
        listener = fn;
        return {data:{subscription:{unsubscribe(){listener=null;}}}};
      },
      async signInWithPassword({email,password}) {
        ++window.qaSignInRequests;
        if (email !== identity.email || password !== 'only-a-mock-password') {
          return {data:{session:null,user:null},error:{message:'Rejected synthetic credentials'}};
        }
        session = {user:identity, expires_at: Math.floor(Date.now()/1000)+3600};
        saved = session;
        if (listener) listener('SIGNED_IN',session);
        return {data:{session,user:identity},error:null};
      },
      signOut: async () => {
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
            expect(page.get_by_text("Synthetische Nachtprüfung", exact=True)).to_be_visible(timeout=5000)
            assert page.evaluate("window.qaSignInRequests") == 1, "Enter did not submit exactly once"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "Horizontal overflow after login"
            expect(page.locator("#gcSchoolAreaLink")).to_be_hidden()
            context.close()
            print("PASS " + label + ": invalid input blocked, valid Enter signed in, synthetic lesson opened, no overflow")
        browser.close()
    assert not errors, "Browser JS errors: " + repr(errors)
    assert not blocked, "Browser attempted a live/non-GET request (blocked): " + repr(blocked)
    print("READ-ONLY: routed in memory; no browser traffic to external services. Staged HTML blob: " + blob_sha)


if __name__ == "__main__":
    main()
