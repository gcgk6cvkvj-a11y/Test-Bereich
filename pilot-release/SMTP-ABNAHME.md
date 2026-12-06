# Schulpilot: Abnahme des externen Mailversands

Interne Checkliste. Erst ausführen, wenn die getrennte Pilotumgebung, Testpostfächer und der vorgesehene Absender zur Nutzung freigegeben sind. Ein lokaler Mailpit-Erfolg ersetzt diese Abnahme nicht. Keine Einladung an Schulen, keine Änderung an Live oder Backup.

## Vor dem ersten Versand

- Absenderdomain und separate Pilot-Absenderidentität prüfen. Einen eigenen SMTP-Schlüssel nur für den Pilotbetrieb verwenden und ausschließlich im freigegebenen Backend hinterlegen. Keine Zugangsdaten in Git, Browser oder Prüfprotokoll. Prüfen, ob geteilte Kontogrenzen, Sperrlisten oder Reputation andere Absender berühren.
- Vorlagen für Einladung und Rücksetzung einzeln hinterlegen. Öffentliche Registrierung bleibt aus; persönliche Anmeldung und Admin-Einladung müssen aktiv bleiben. Nur exakte Pilot-URLs für Auth konfigurieren.
- Klick- und Öffnungstracking für die Auth-Mails ausschließen. Mailvorschauen mit vollständigem Nachrichtentext dürfen für Auth-Codes nicht gespeichert werden. Bei einem geteilten Konto vor Änderungen prüfen, welcher Absender oder welches gesamte Konto betroffen wäre. Brevo dokumentiert: Vorschauänderungen wirken nur für neue Nachrichten, Änderungen der Aufbewahrung von Protokollen dagegen rückwirkend. Keine pauschale Änderung an einem gemeinsam genutzten Konto.
- Verantwortliche, Vertragsunterlagen, Datenverarbeitung und Aufbewahrung bestätigen. Für das Impressum bzw. die Anbieterkennzeichnung des Piloten die freigegebenen Angaben separat prüfen. Eine bei einem Dienst hinterlegte Adresse ist keine Freigabe zur Veröffentlichung oder Verwendung im Mailtext. Testannahme und erste Pilotgruppe so planen, dass Rate-Limits und Code-Gültigkeit zusammenpassen.

## Zwei kontrollierte Postfächer, zwei Nachrichtenarten

1. Nur individuell freigegebene Testpostfächer verwenden, nach Möglichkeit bei zwei verschiedenen Empfängerdiensten. Pro Testpostfach zuerst eine Einladung, danach eine Passwort-Rücksetzung auslösen. Keine fremden Empfänger.
2. Jeweils die empfangene Nachricht und die Original-Header prüfen. Die Einladung zeigt genau die vorgesehene Pilotadresse und genau einen lesbaren Code. Die Rücksetzung zeigt ebenfalls genau einen Code. Keine Einlösungs-URL, Umleitung, Trackingpixel, fremde Absenderinformationen oder unerwarteten Adressen im Nachrichtentext. Absender und ggf. Reply-To müssen wie vereinbart angezeigt werden.
3. Empfangene Authentifizierungsergebnisse für SPF, DKIM und DMARC gegen die geplante Absenderdomain prüfen. Vom Maildienst erzeugte Listen-Unsubscribe-Header getrennt vom Mailtext bewerten. Der Header allein ist kein Einlösungslink und kein Nachweis für Klicktracking. Prüfen, ob Empfängerunterdrückung oder ein sichtbarer Abmeldehinweis die Kontowiederherstellung beeinträchtigt. Keinen Abmelde-Link für echte Empfänger testen.
4. Beide Codes tatsächlich in der Pilot-App einlösen. Nach Einladung ohne Schulzuordnung dürfen keine Schulinhalte sichtbar sein. Neues Passwort setzen; nach Rücksetzung muss das alte fehlschlagen. Auf einem echten iPhone mindestens Nachrichtendarstellung und Code-Eingabe prüfen. Wenn eine Mail ausbleibt oder zu spät kommt, keine Serienversuche starten; Rate-Limit, Queue, Absenderstatus und Vorlagen prüfen.
5. Nur Datum, Testschicht, Nachrichtentyp, Ergebnis, grobe Zustellzeit und Befund protokollieren. Keine Adressen, Einmalcodes, vollständigen Nachrichten oder rohen Header in GitHub/Chat/Activity veröffentlichen. Die lokale `.eml`-Prüfung bleibt auf fiktive Adressen unter `.invalid` beschränkt.

**Nicht freigeben, solange:** eine Standardvorlage statt der Code-Mail ankommt; Codes in Vorschauen oder Links erscheinen; Auth-Mails unerwünschte persönliche Angaben enthalten; ein Testkonto hängenbleibt; oder die Zustellung und Authentifizierung nicht nachvollziehbar sind.

Quellen: [Supabase: SMTP](https://supabase.com/docs/guides/auth/auth-smtp) · [Brevo: Protokolle und Vorschauen](https://help.brevo.com/hc/en-us/articles/4415743225746) · [Brevo: Nachrichten-Header](https://help.brevo.com/hc/en-us/articles/19100260472850) · [Brevo: Empfängerunterdrückung](https://help.brevo.com/hc/en-us/articles/209458705).
