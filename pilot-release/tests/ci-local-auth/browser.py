"""Exact pilot UI + real loopback Auth/REST and Mailpit on a disposable runner."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

SITE = "https://schul-pilot.invalid"
API = "https://api.schul-pilot.invalid"
SDK = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.102.0/dist/umd/supabase.min.js"
ALLOWED = {
    "/auth/v1/verify": {"POST"},
    "/auth/v1/user": {"GET", "PUT"},
    "/auth/v1/token": {"POST"},
    "/auth/v1/logout": {"POST"},
    "/auth/v1/recover": {"POST"},
    "/rest/v1/gc_pilot_schools": {"GET"},
    "/rest/v1/gc_pilot_memberships": {"GET"},
}
SAFE_FAILURES = {
    "/auth/v1/token": {400, 401},
}


def browser_check(root, work):
    kit = runpy.run_path(str(Path(__file__).with_name("rehearse.py")))
    checker = runpy.run_path(str(root / "tests" / "check-pilot-mail.py"))
    need = kit["need"]
    cfg = json.loads((work / "status.json").read_text())
    loopback = kit["loopback_api"](cfg["API_URL"])
    pub, admin = cfg.get("PUBLISHABLE_KEY"), cfg.get("SERVICE_ROLE_KEY")
    need(pub and pub.startswith("sb_publishable_") and admin, "Local test keys unavailable")

    sdk_bytes = (work / "supabase-pinned.js").read_bytes()
    source = (root / "site" / "index.html").read_text()
    expected = re.search(r'<script src="' + re.escape(SDK) + r'" integrity="sha384-([^"]+)"', source)
    need(expected and base64.b64encode(hashlib.sha384(sdk_bytes).digest()).decode() == expected[1],
         "Pinned SDK does not match the app integrity hash")
    print("PASS exact SDK SHA-384", flush=True)

    legal = work / "legal"
    legal.mkdir()
    for name in ("impressum.html", "datenschutz.html"):
        (legal / name).write_text("<p>Nur lokaler fiktiver Test</p>", encoding="utf-8")
    bundle = work / "site"
    env = dict(os.environ, GC_PILOT_ORIGIN=SITE, GC_PILOT_SUPABASE_URL=API,
               GC_PILOT_PUBLISHABLE_KEY=pub, GC_PILOT_BACKEND_MODE="self-hosted",
               GC_PILOT_IMPRINT_PATH="/impressum.html", GC_PILOT_PRIVACY_PATH="/datenschutz.html",
               GC_PILOT_LEGAL_DIR=str(legal))
    subprocess.run(["node", str(root / "configure.mjs"), str(bundle)], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    mail = kit["RECIPIENT"]
    outcome, _ = kit["request"](loopback, "/auth/v1/invite", "POST", {"email": mail}, admin, admin)
    need(outcome in {200, 201}, "Local admin invitation failed")
    invite_code = kit["capture"]("invite", kit["INVITE_SUBJECT"], checker)
    old_password = "Qa1!" + secrets.token_urlsafe(24)
    new_password = "Qa2!" + secrets.token_urlsafe(24)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        upstream = pw.request.new_context()
        attempted, route_failure, pages_error, actual_paths = [], [], [], set()
        # Separately verify actual gateway preflight, even if the routing layer fulfills it early.
        preflight = upstream.fetch(loopback + "/auth/v1/token?grant_type=password", method="OPTIONS",
                                  headers={"origin": SITE, "access-control-request-method": "POST",
                                           "access-control-request-headers": "apikey, authorization, content-type, x-client-info"},
                                  max_redirects=0, timeout=10000)
        allow_origin = preflight.headers.get("access-control-allow-origin")
        need(preflight.ok and allow_origin in ("*", SITE), "Actual gateway CORS preflight failed")
        print("PASS actual gateway preflight", flush=True)

        def serve(route):
            try:
                req = route.request
                parts = urlsplit(req.url)
                origin = parts.scheme + "://" + parts.netloc
                path = parts.path
                if req.url == SDK and req.method == "GET":
                    return route.fulfill(status=200, content_type="application/javascript",
                                         headers={"access-control-allow-origin": "*"}, body=sdk_bytes)
                if origin == SITE and req.method == "GET" and not parts.query and not parts.fragment:
                    filename = {"/": "index.html", "/app.js": "app.js",
                                "/pilot-config.js": "pilot-config.js",
                                "/impressum.html": "impressum.html",
                                "/datenschutz.html": "datenschutz.html"}.get(path)
                    if filename:
                        return route.fulfill(status=200, path=bundle / filename,
                                             content_type="application/javascript" if filename.endswith(".js") else "text/html")
                    if path == "/favicon.ico":
                        return route.fulfill(status=404, body="")
                if origin != API or path not in ALLOWED:
                    attempted.append(1)
                    return route.abort()
                if req.method not in ALLOWED[path] and req.method != "OPTIONS":
                    attempted.append(1)
                    return route.abort()
                if parts.fragment or any(x in path for x in ("..", "%")):
                    attempted.append(1)
                    return route.abort()
                keep = {"origin", "apikey", "authorization", "content-type", "x-client-info",
                        "accept", "x-supabase-api-version", "prefer", "accept-profile",
                        "content-profile", "access-control-request-method", "access-control-request-headers"}
                headers = {k: v for k, v in req.all_headers().items() if k in keep}
                upstream_response = upstream.fetch(loopback + path + ("?" + parts.query if parts.query else ""),
                                                   method=req.method, headers=headers,
                                                   data=req.post_data_buffer, max_redirects=0, timeout=12000)
                if 300 <= upstream_response.status < 400:
                    route_failure.append(path+" redirected")
                    return route.abort()
                if upstream_response.status >= 400 and upstream_response.status not in SAFE_FAILURES.get(path, set()):
                    route_failure.append(path+" HTTP "+str(upstream_response.status))
                if req.method != "OPTIONS":
                    actual_paths.add(path)
                return route.fulfill(response=upstream_response)
            except Exception:
                route_failure.append("test transport exception")
                route.abort()

        def page_for_new_context():
            ctx = browser.new_context(**pw.devices["iPhone 13"], service_workers="block", locale="de-DE")
            ctx.route("**/*", serve)
            pg = ctx.new_page()
            pg.set_default_timeout(12000)
            pg.on("pageerror", lambda _: pages_error.append(1))
            pg.goto(SITE, wait_until="domcontentloaded")
            expect(pg.get_by_role("heading", name="Anmelden")).to_be_visible()
            return pg

        page = page_for_new_context()
        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        def no_school():
            expect(page.get_by_role("heading", name="Keiner Schule zugeordnet")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")

        def confirm_code(code):
            page.get_by_label("E-Mail-Adresse").fill(mail)
            page.get_by_label("Code", exact=True).fill(code)
            click("Code bestätigen")
            expect(page.get_by_role("heading", name="Passwort festlegen")).to_be_visible()
            page.reload(wait_until="domcontentloaded")
            expect(page.get_by_role("heading", name="Passwort festlegen")).to_be_visible()

        def set_password(value):
            page.get_by_label("Neues Passwort", exact=True).fill(value)
            page.get_by_label("Passwort wiederholen", exact=True).fill(value)
            click("Passwort speichern")
            no_school()

        def login(passwd):
            page.get_by_label("E-Mail-Adresse").fill(mail)
            page.get_by_label("Passwort", exact=True).fill(passwd)
            page.get_by_label("Passwort", exact=True).press("Enter")

        step = "browser invitation and matching-session reload"
        try:
            click("Einladungscode eingeben")
            confirm_code(invite_code)
            set_password(old_password)
            click("Abmelden")
            login(old_password)
            no_school()
            click("Abmelden")
            print("PASS browser invite, reload, password, login and no school before membership", flush=True)
            step = "browser recovery and matching-session reload"
            time.sleep(2)
            click("Passwort vergessen?")
            page.get_by_label("E-Mail-Adresse").fill(mail)
            click("Code anfordern")
            expect(page.get_by_role("heading", name="Bestätigungscode eingeben")).to_be_visible()
            recovery = kit["capture"]("recovery", kit["RECOVERY_SUBJECT"], checker)
            confirm_code(recovery)
            set_password(new_password)
            click("Abmelden")
            step = "fresh browser old and new credentials"
            page = page_for_new_context()
            login(old_password)
            expect(page.get_by_text("Anmeldung fehlgeschlagen.", exact=False)).to_be_visible()
            login(new_password)
            no_school()
            print("PASS browser recovery, reload and fresh login with new password only", flush=True)
        except Exception:
            # Browser assertions can include form content. Never log the exception or screenshots.
            details = ", ".join(sorted(set(route_failure)))
            raise RuntimeError(step + (": " + details if details else " failed")) from None
        need(not attempted and not route_failure and not pages_error, "Unexpected browser/API activity")
        need({"/auth/v1/verify", "/auth/v1/recover", "/auth/v1/token",
              "/rest/v1/gc_pilot_schools"}.issubset(actual_paths), "Real API routes were not reached")
        browser.close()


if __name__ == "__main__":
    try:
        browser_check(Path(sys.argv[1]), Path(sys.argv[2]))
    except RuntimeError as err:
        sys.exit("FAIL " + str(err))
    except Exception:
        sys.exit("FAIL browser rehearsal setup or protected test data could not be read")
