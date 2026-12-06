#!/usr/bin/env python3
"""Verify accessible mobile navigation and persistent desktop navigation, fully offline."""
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
    anchor = '  let listen = null;'
    assert MOCK.count(anchor) == 1
    mock = MOCK.replace(anchor, anchor + """
    window.qaOtherTabSignOut = () => {session=null;listen?.("SIGNED_OUT",null);};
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
        ctx = browser.new_context(viewport={"width":390,"height":844}, locale="de-DE",
            reduced_motion="reduce", service_workers="block")
        ctx.route("**/*", offline)
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(FAKE_SITE, wait_until="domcontentloaded")

        def login():
            page.locator("#loginEmail").fill("trainer-a@campus-smoke.invalid")
            page.locator("#loginPassword").fill("only-a-mock-password")
            page.locator("#loginPassword").press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)

        login()
        app = page.locator("#appMain")
        sidebar = page.locator("#sidebar")
        bottom = page.locator("#mainNav [data-open-menu]")
        top = page.locator("#menuBtn")
        close = page.locator("#closeSidebar")
        courses = sidebar.locator('[data-page="courses"]')
        backdrop = page.locator("#sidebarBackdrop")
        logout = page.locator("#logoutBtn")

        expect(sidebar).to_be_hidden()
        assert sidebar.evaluate("el=>el.inert")
        logout.focus()
        reached_application = False
        for _ in range(35):
            page.keyboard.press("Tab")
            assert not page.evaluate("!!document.activeElement?.closest('#sidebar')")
            reached_application |= page.evaluate("!!document.activeElement?.closest('#appMain')")
        assert reached_application
        print("PASS closed mobile menu is never a hidden tab stop")

        bottom.press("Enter")
        expect(page.get_by_role("dialog",name="Hauptnavigation")).to_be_visible()
        expect(bottom).to_have_attribute("aria-expanded","true")
        expect(top).to_have_attribute("aria-expanded","true")
        expect(close).to_be_focused()
        assert app.evaluate("el=>el.inert")
        expect(close).to_have_css("outline-width","2px")
        close.press("Shift+Tab")
        expect(sidebar.locator('[data-page="imprint"]')).to_be_focused()
        page.keyboard.press("Tab")
        expect(close).to_be_focused()
        page.keyboard.press("Escape")
        expect(bottom).to_be_focused()
        expect(bottom).to_have_attribute("aria-expanded","false")
        expect(sidebar).to_be_hidden()
        assert not app.evaluate("el=>el.inert")
        print("PASS mobile modal focus, containment, Escape and opener restoration")

        top.click()
        expect(close).to_be_focused()
        backdrop.click(position={"x":385,"y":500})
        expect(top).to_be_focused()
        expect(sidebar).to_be_hidden()
        bottom.click()
        courses.focus()
        courses.press("Enter")
        expect(page.get_by_role("heading",name="🎓 Kurse & Schulungen")).to_be_focused()
        expect(sidebar).to_be_hidden()
        assert not app.evaluate("el=>el.inert")
        print("PASS backdrop returns focus to header opener; choosing a course destination focuses its heading")

        bottom.click()
        expect(close).to_be_focused()
        page.set_viewport_size({"width":1200,"height":900})
        expect(sidebar).not_to_have_class("open")
        assert not sidebar.evaluate("el=>el.inert")
        assert not app.evaluate("el=>el.inert")
        assert sidebar.get_attribute("aria-modal") is None
        expect(courses).to_be_visible()
        courses.focus()
        courses.press("Tab")
        expect(sidebar.locator('[data-page="flashcards"]')).to_be_focused()
        page.set_viewport_size({"width":390,"height":844})
        expect(bottom).to_be_focused()
        assert sidebar.evaluate("el=>el.inert")
        bottom.click()
        expect(close).to_be_focused()
        page.evaluate("qaOtherTabSignOut()")
        expect(page.locator("#loginView")).to_be_visible()
        assert not app.evaluate("el=>el.inert")
        expect(sidebar).to_be_hidden()
        login()
        expect(bottom).to_have_attribute("aria-expanded","false")
        expect(bottom).to_be_visible()
        print("PASS desktop keyboard navigation, breakpoint changes, and sign-out cleanup")
        ctx.close()
        browser.close()
    assert not errors, errors
    assert not blocked, blocked
    print("READ-ONLY: routed in memory. Stage blob:", sha)


if __name__ == "__main__":
    main()
