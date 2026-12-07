"""Two synthetic interruption cases against disposable local Auth and Mailpit."""
import json
from pathlib import Path
import re
import runpy
import secrets
import sys
import time
from uuid import UUID, uuid4

TEST_EXPIRY = 25


def exercise(root, status):
    kit = runpy.run_path(str(root / "tests" / "ci-local-auth" / "rehearse.py"))
    checker = runpy.run_path(str(root / "tests" / "check-pilot-mail.py"))
    need = kit["need"]
    cfg = json.loads(status.read_text())
    api = kit["loopback_api"](cfg["API_URL"])
    public, service = cfg["ANON_KEY"], cfg["SERVICE_ROLE_KEY"]
    ask = kit["request"]
    def auth(path, body, expected=(200,), admin=False, session=None, method="POST"):
        key = service if admin else public
        http, raw = ask(api, "/auth/v1" + path, method, body, key, session or key)
        need(http in expected, f"{path.split('?')[0]} returned HTTP {http}")
        return json.loads(raw) if raw else {}
    used = set()
    def otp(kind, recipient):
        subject = kit["INVITE_SUBJECT"] if kind == "invite" else kit["RECOVERY_SUBJECT"]
        for _ in range(12):
            http, body = ask(kit["MAIL"], "/api/v1/messages")
            need(http == 200, "Mailpit message listing failed")
            items = json.loads(body)["messages"] or []
            for item in items:
                if item.get("Subject") != subject or item.get("ID") in used:
                    continue
                mid = item["ID"]
                need(re.fullmatch(r"[a-zA-Z0-9_-]+", mid), "Unexpected Mailpit ID")
                http, raw = ask(kit["MAIL"], f"/api/v1/message/{mid}/raw")
                need(http == 200, "Mailpit raw message unavailable")
                msg = checker["BytesParser"](policy=checker["policy"].default).parsebytes(raw)
                if [x[1] for x in checker["getaddresses"](msg.get_all("To", []))] != [recipient]:
                    continue
                checker["check"](raw, kind, recipient, kit["SITE"])
                body = checker["Body"]()
                body.feed(msg.get_body(preferencelist=("html",)).get_content())
                used.add(mid)
                return body.labels["strong"][-1]
            time.sleep(0.5)
        raise RuntimeError("Expected new synthetic test email not found")
    def admin_invite(email):
        obj = auth("/invite", {"email": email}, (200, 201), admin=True)
        return str(UUID(obj["id"]))
    def verify(kind, email, token, want=(200,)):
        return auth("/verify", {"type": kind, "email": email, "token": token}, want)
    def seed_membership(uid):
        school_id = str(uuid4())
        for table, body in [
            ("schools", {"id": school_id, "title": "Fiktive Pilot-Schule"}),
            ("memberships", {"school_id": school_id, "user_id": uid, "role": "learner",
                             "display_label": "Fiktive Person"}),
        ]:
            http, _ = ask(api, "/rest/v1/gc_pilot_" + table, "POST", body, service, service)
            need(http == 201, f"Disposable fixture {table} returned HTTP {http}")
        return school_id
    def schools(session):
        http, raw = ask(api, "/rest/v1/gc_pilot_schools?select=id", key=public, bearer=session)
        need(http == 200, f"School lookup returned HTTP {http}")
        return {row["id"] for row in json.loads(raw)}

    email = "expired-invite@school-a.invalid"
    uid = admin_invite(email)
    school = seed_membership(uid)
    initial = otp("invite", email)
    time.sleep(TEST_EXPIRY + 2)
    expired = verify("invite", email, initial, (400, 403, 422))
    need(expired.get("error_code") == "otp_expired", "Expected first invite to expire before reissue")
    need(admin_invite(email) == uid, "Admin reissue replaced the original auth identity")
    replacement = otp("invite", email)
    need(replacement != initial, "Expected a new short-lived code")
    verify("invite", email, initial, (400, 403, 422))
    first = verify("invite", email, replacement)
    need(first["user"]["id"] == uid and schools(first["access_token"]) == {school},
         "Reissued invite lost its original school membership")
    print("PASS expired invite rejected; reissue preserved same user and school, and only new code worked", flush=True)

    email = "interrupted-invite@school-a.invalid"
    uid = admin_invite(email)
    checked = verify("invite", email, otp("invite", email))
    need(checked["user"]["id"] == uid and schools(checked["access_token"]) == set(),
         "Unexpected access for verified user without school")
    del checked  # simulated new device: requests below do not reuse the original session
    duplicate = auth("/invite", {"email": email}, (400, 409, 422), admin=True)
    need(duplicate.get("error_code") in {"email_exists", "user_already_exists"},
         "Re-invite did not fail as expected for a verified email")
    time.sleep(2)
    auth("/recover", {"email": email})
    fresh = verify("recovery", email, otp("recovery", email))
    password = "Qa1!" + secrets.token_urlsafe(27)
    auth("/user", {"password": password}, session=fresh["access_token"], method="PUT")
    logged_in = auth("/token?grant_type=password", {"email": email, "password": password})
    need(logged_in["user"]["id"] == uid and schools(logged_in["access_token"]) == set(),
         "Recovery did not retain the verified identity or no-school gate")
    print("PASS uncompleted setup recovered in a fresh session with same user and no school access", flush=True)


if __name__ == "__main__":
    try:
        exercise(Path(sys.argv[1]), Path(sys.argv[2]))
    except RuntimeError as err:
        sys.exit("FAIL " + str(err))
    except Exception:
        sys.exit("FAIL retry fixture or protected test response did not match")
