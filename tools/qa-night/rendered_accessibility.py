#!/usr/bin/env python3
"""Verify motion preference and keyboard focus against the staged HTML, fully offline."""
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
    anchor = '    if(name==="courses")return managed();'
    assert MOCK.count(anchor) == 1
    mock = MOCK.replace(anchor, anchor + """
    if(name==="flashcard_sets" && active())return [{id:uuid(71),user_id:active().id,title:"Beispielsatz"}];
""")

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
        for viewport in ({"width": 1200, "height": 900}, {"width": 390, "height": 844}):
            ctx = browser.new_context(viewport=viewport, locale="de-DE", service_workers="block")
            ctx.route("**/*", offline)
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.emulate_media(reduced_motion="no-preference")
            page.goto(FAKE_SITE, wait_until="domcontentloaded")

            def computed(selector, prop):
                return page.locator(selector).evaluate("(el,p)=>getComputedStyle(el)[p]", prop)

            assert computed("html", "scrollBehavior") == "smooth"
            assert computed("#sidebar", "transitionDuration") != "0s"
            assert computed("#shareProgress .gc-spinner", "animationName") == "gcspin"
            page.emulate_media(reduced_motion="reduce")
            assert computed("html", "scrollBehavior") == "auto"
            assert computed("#sidebar", "transitionDuration") == "0s"
            assert computed("#shareProgress .gc-spinner", "animationName") == "none"
            assert page.locator("#shareProgressText").text_content() == "Signale werden gesendet …"
            print("PASS motion preference changes CSS scroll and transitions at", viewport["width"])

            page.locator("#loginEmail").fill("trainer-a@campus-smoke.invalid")
            page.locator("#loginPassword").fill("only-a-mock-password")
            page.locator("#loginPassword").press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)
            if viewport["width"] < 1000:
                page.locator("#mainNav [data-open-menu]").click()
            page.locator('#sidebar [data-page="courses"]').click()
            field = page.locator("#gcCourseQuery")
            expect(field).to_be_visible()
            field.fill("prufung")
            field.press("Tab")
            clear = page.locator("#gcCourseSearchClear")
            expect(clear).to_be_focused()
            assert clear.evaluate("el=>el.matches(':focus-visible')")
            assert computed("#gcCourseSearchClear", "outlineStyle") == "solid"
            assert computed("#gcCourseSearchClear", "outlineWidth") == "2px"
            assert computed("#gcCourseSearchClear", "outlineColor") == "rgb(137, 201, 255)"
            clear.press("Shift+Tab")
            expect(field).to_be_focused()
            assert computed("#gcCourseQuery", "outlineColor") == "rgb(137, 201, 255)"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            print("PASS keyboard focus indicator and no horizontal overflow at", viewport["width"])
            page.evaluate("""() => {
              const scroll = Element.prototype.scrollIntoView;
              window.qaScrollChoice = null;
              Element.prototype.scrollIntoView = function(opts) {
                if(this.id === "fcEditorPanel")window.qaScrollChoice=opts.behavior;
                return scroll.call(this,opts);
              };
            }""")
            if viewport["width"] < 1000:
                page.locator("#mainNav [data-open-menu]").click()
            page.locator('#sidebar [data-page="flashcards"]').click()
            editor = page.locator("#fcEditorPanel")
            edit = page.locator("#fcMySets button.fc-edit")
            page.locator("#fcMySets summary").click()
            edit.click()
            expect(editor).to_be_visible()
            page.wait_for_function("window.qaScrollChoice === 'auto'")
            page.locator("#fcCancelEdit").click()
            page.emulate_media(reduced_motion="no-preference")
            page.evaluate("window.qaScrollChoice = null")
            edit.click()
            expect(editor).to_be_visible()
            page.wait_for_function("window.qaScrollChoice === 'smooth'")
            print("PASS explicit scroll respects motion preference in the flashcard editor at", viewport["width"])

            ctx.close()
        browser.close()
    assert not errors, errors
    assert not blocked, blocked
    print("READ-ONLY: routed in memory. Stage blob:", sha)


if __name__ == "__main__":
    main()
