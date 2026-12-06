"""GitHub-hosted disposable loopback test; no third-party mail or API calls."""
import json
import re
import runpy
import secrets
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

SITE = "https://schul-pilot.invalid"
RECIPIENT = "learner@school-a.invalid"
MAIL = "http://127.0.0.1:54324"
INVITE_SUBJECT = "Gleis Campus Pilot QA Einladung"
RECOVERY_SUBJECT = "Gleis Campus Pilot QA Passwort"


def need(ok, what):
    if not ok:
        raise RuntimeError(what)


def configure(path):
    # Only the fresh, pinned CLI's config, never a checked-in or linked project.
    src = path.read_text(encoding="utf-8")
    keys = {
        ("", "project_id"): '"gc_pilot_isolated_ci"',
        ("auth", "site_url"): json.dumps(SITE),
        ("auth", "enable_signup"): "false",
        # Keep email/password available; global auth.enable_signup gates public enrollment.
        ("auth.email", "enable_signup"): "true",
        ("auth.email", "enable_confirmations"): "true",
        ("auth.email", "max_frequency"): '"1s"',
        ("db.seed", "enabled"): "false",
    }
    remaining = set(keys)
    section = ""
    result = []
    for line in src.splitlines():
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        m = re.match(r"^(\w+)\s*=", line)
        if m and (section, m[1]) in remaining:
            key = (section, m[1])
            line = f"{m[1]} = {keys[key]}"
            remaining.remove(key)
        result.append(line)
    need(not remaining, "Expected configuration keys missing in pinned CLI")
    for kind, subject in [("invite", INVITE_SUBJECT), ("recovery", RECOVERY_SUBJECT)]:
        needle = f"[auth.email.template.{kind}]"
        need(needle not in result, "Unexpected active default email template")
        result.extend(["", needle, f"subject = {json.dumps(subject)}",
                       f'content_path = "./supabase/templates/{kind}.html"'])
    path.write_text("\n".join(result) + "\n", encoding="utf-8")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(ProxyHandler({}), NoRedirect())


def loopback_api(value):
    u = urlsplit(value)
    need(u.scheme == "http" and u.hostname in {"127.0.0.1", "localhost"}
         and u.port == 54321 and not (u.username or u.password or u.path or u.query or u.fragment),
         "Expected the disposable local API")
    return "http://127.0.0.1:54321"


def request(origin, path, method="GET", body=None, key=None, bearer=None):
    need(origin in {"http://127.0.0.1:54321", MAIL} and path.startswith("/"), "Invalid test endpoint")
    headers = {"Accept": "application/json"}
    if key:
        headers["apikey"] = key
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = Request(origin + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=10) as r:
            return r.status, r.read(128 * 1024 + 1)
    except HTTPError as exc:
        return exc.code, exc.read(128 * 1024 + 1)


def capture(kind, subject, checker):
    for _ in range(35):
        status, body = request(MAIL, "/api/v1/messages")
        need(status == 200, f"Mailpit listing returned HTTP {status}")
        rows = [m for m in (json.loads(body)["messages"] or []) if m.get("Subject") == subject]
        if rows:
            need(len(rows) == 1, "Expected one test message for each flow")
            mail_id = rows[0]["ID"]
            need(re.fullmatch(r"[a-zA-Z0-9_-]+", mail_id), "Unexpected Mailpit ID")
            status, raw = request(MAIL, f"/api/v1/message/{mail_id}/raw")
            need(status == 200, f"Mailpit raw message returned HTTP {status}")
            try:
                checker["check"](raw, kind, RECIPIENT, SITE)
            except Exception:
                raise RuntimeError(f"Captured {kind} message did not match the code-only template") from None
            msg = checker["BytesParser"](policy=checker["policy"].default).parsebytes(raw)
            html = msg.get_body(preferencelist=("html",)).get_content()
            parsed = checker["Body"]()
            parsed.feed(html)
            print(f"PASS captured and validated {kind} email", flush=True)
            return parsed.labels["strong"][-1]
        time.sleep(1)
    raise RuntimeError(f"No {kind} email reached Mailpit")


def exercise(status_json, checker_path):
    cfg = json.loads(status_json.read_text())
    api = loopback_api(cfg.get("API_URL") or cfg.get("Project URL") or "")
    public, service = cfg.get("ANON_KEY"), cfg.get("SERVICE_ROLE_KEY")
    need(public and service, "Local CLI did not expose fallback local JWT API keys")
    checker = runpy.run_path(str(checker_path))
    def auth(path, body=None, expect=200, method="POST", admin=False, session=None):
        key = service if admin else public
        status, content = request(api, "/auth/v1" + path, method, body, key, session or key)
        need(status == expect if isinstance(expect, int) else status in expect,
             f"{path.split('?')[0]} returned HTTP {status}")
        return json.loads(content) if content else {}
    p1 = "Qa1!" + secrets.token_urlsafe(24)
    p2 = "Qa2!" + secrets.token_urlsafe(24)
    deny = auth("/signup", {"email": "closed@school-a.invalid", "password": p1}, (400, 403, 422))
    need(deny.get("error_code") == "signup_disabled", "Signup did not fail for the expected reason")
    print("PASS public signup disabled", flush=True)
    auth("/invite", {"email": RECIPIENT}, (200, 201), admin=True)
    invite = capture("invite", INVITE_SUBJECT, checker)
    session = auth("/verify", {"type": "invite", "email": RECIPIENT, "token": invite})["access_token"]
    auth("/user", {"password": p1}, method="PUT", session=session)
    session = auth("/token?grant_type=password", {"email": RECIPIENT, "password": p1})["access_token"]
    status, data = request(api, "/rest/v1/gc_pilot_schools?select=id", key=public, bearer=session)
    need(status == 200 and json.loads(data) == [], "Unassigned test account must see no schools")
    print("PASS invitation code, first password and empty school access before membership", flush=True)
    time.sleep(2)
    auth("/recover", {"email": RECIPIENT})
    code = capture("recovery", RECOVERY_SUBJECT, checker)
    session = auth("/verify", {"type": "recovery", "email": RECIPIENT, "token": code})["access_token"]
    auth("/user", {"password": p2}, method="PUT", session=session)
    auth("/token?grant_type=password", {"email": RECIPIENT, "password": p1}, (400, 401))
    auth("/token?grant_type=password", {"email": RECIPIENT, "password": p2})
    print("PASS reset code, new password accepted, old password rejected", flush=True)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "configure":
            configure(Path(sys.argv[2]))
        elif sys.argv[1] == "exercise":
            exercise(Path(sys.argv[2]), Path(sys.argv[3]))
        else:
            raise RuntimeError("Unknown rehearsal action")
    except RuntimeError as err:
        sys.exit(f"FAIL {err}")
    except (OSError, ValueError, KeyError, TypeError, IndexError, URLError):
        # Do not log raw response bodies, keys, verification codes or secrets.
        sys.exit("FAIL local rehearsal response or configuration could not be read")
