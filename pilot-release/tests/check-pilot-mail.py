#!/usr/bin/env python3
"""Check a downloaded synthetic Mailpit message offline, without printing its code."""
import argparse
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import urlsplit


TITLES = {
    "invite": "Einladung zum Gleis Campus Schulpilot",
    "recovery": "Gleis Campus: Passwort zurücksetzen",
}


class Rejected(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


class Body(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.labels = {"h1": [], "strong": []}
        self.active = None

    def handle_starttag(self, tag, attrs):
        require(tag in {"html", "head", "meta", "body", "title", "p", "h1", "strong"},
                "Unerwartetes HTML-Element (z. B. Standardlink oder Tracking).")
        require(all(k in {"lang", "charset", "style"} for k, _ in attrs),
                "Unerwartetes HTML-Attribut.")
        require(not any(re.search(r"url\s*\(|@import", v or "", re.I) for _, v in attrs),
                "Unerwartete externe Ressource.")
        if tag in self.labels:
            self.active = tag
            self.labels[tag].append("")

    def handle_endtag(self, tag):
        if tag == self.active:
            self.active = None

    def handle_data(self, data):
        self.text.append(data)
        if self.active:
            self.labels[self.active][-1] += data


def check(raw, kind, recipient, site):
    require(len(raw) <= 128 * 1024, "Datei zu groß für eine lokale Test-E-Mail.")
    require(re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.invalid", recipient),
            "Nur fiktiver Empfänger unter .invalid erlaubt.")
    u = urlsplit(site)
    require(u.scheme == "https" and re.fullmatch(r"[a-z0-9.-]+\.invalid", u.netloc)
            and site == "https://" + u.netloc, "Exakte synthetische HTTPS-Site unter .invalid angeben.")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    require(not msg.defects, "Ungültige E-Mail-Struktur.")
    to = getaddresses(msg.get_all("To", []))
    require([address.lower() for _, address in to] == [recipient.lower()]
            and not msg.get_all("Cc") and not msg.get_all("Bcc"),
            "Empfänger passt nicht zur einzelnen Testadresse.")
    parts = [part for part in msg.walk() if not part.is_multipart()]
    require(all(part.get_content_type() in {"text/html", "text/plain"}
                and not part.defects and part.get_content_disposition() != "attachment" for part in parts),
            "Unerwartetes MIME-Format oder Anhang.")
    html_parts = [part for part in parts if part.get_content_type() == "text/html"]
    require(len(html_parts) == 1, "Genau ein HTML-Teil erwartet.")
    body = Body()
    body.feed(html_parts[0].get_content())
    body.close()
    require(body.labels["h1"] == [TITLES[kind]], "Falsche Vorlage oder Standard-E-Mail erhalten.")
    expected_site = [site] if kind == "invite" else []
    labels = body.labels["strong"]
    require(len(labels) == len(expected_site)+1 and labels[:-1] == expected_site
            and re.fullmatch(r"[0-9]{6,8}", labels[-1]), "Pilotadresse oder Einmalcode fehlt bzw. ist ungültig.")
    text = " ".join(body.text)
    require(text.count(labels[-1]) == 1 and "{{" not in text, "Doppelter Code oder ungerenderter Platzhalter.")
    for value in [text] + [part.get_content() for part in parts if part.get_content_type() == "text/plain"]:
        require(all(url in expected_site for url in re.findall(r"https?://[^\s<>\x22]+", value, re.I)),
                "Unerwartete URL oder Link zur Einlösung.")


def self_test():
    root = Path(__file__).resolve().parents[1] / "templates"
    site = "https://schul-pilot.invalid"
    recipient = "learner@school-a.invalid"
    for kind in TITLES:
        body = (root / f"{kind}.html").read_text(encoding="utf-8")
        body = body.replace("{{ .SiteURL }}", site).replace("{{ .Token }}", "314159")
        def mail(html, to=recipient, plain="Nur für den Test."):
            msg = EmailMessage()
            msg["To"] = to
            msg.set_content(plain)
            msg.add_alternative(html, subtype="html")
            return msg.as_bytes()
        check(mail(body), kind, recipient, site)
        bad = [
            mail(body.replace("314159", "ungefüllt")),
            mail(body.replace("314159", "314159 314159")),
            mail(body.replace("314159", '<a href="https://mail.invalid/verify">314159</a>')),
            mail(body, to="different@school-a.invalid"),
            mail(body, plain="https://mail.invalid/verify"),
            mail(body.replace(TITLES[kind], "Default email template")),
            mail(body.replace("</body>", '<img src="https://track.invalid/pixel"></body>')),
        ]
        if kind == "invite":
            bad.append(mail(body.replace(site, "https://wrong-pilot.invalid")))
        for raw in bad:
            try:
                check(raw, kind, recipient, site)
            except Rejected:
                continue
            raise AssertionError("Ungültige Test-E-Mail wurde akzeptiert.")
    print("OK: beide fiktiven Vorlagen akzeptiert; falsche Vorlage, Codes, Ziele und Links abgelehnt.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--kind", choices=TITLES)
    parser.add_argument("--recipient")
    parser.add_argument("--site")
    parser.add_argument("message", type=Path, nargs="?")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not all([args.kind, args.recipient, args.site, args.message]):
        parser.error("Provide --kind, --recipient, --site and one local .eml file.")
    try:
        with args.message.open("rb") as stream:
            check(stream.read(128 * 1024 + 1), args.kind, args.recipient, args.site)
    except Rejected as exc:
        parser.exit(1, f"ABGELEHNT: {exc}\n")
    except (OSError, ValueError, LookupError, TypeError):
        parser.exit(1, "ABGELEHNT: Test-E-Mail konnte nicht sicher gelesen werden.\n")
    print("OK: Inhalt der lokalen Test-E-Mail geprüft; Einlösung separat in der App prüfen.")


if __name__ == "__main__":
    main()
