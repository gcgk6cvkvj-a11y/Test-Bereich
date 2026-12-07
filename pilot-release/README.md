# Gleis Campus: vorbereiteter Schul-Pilot

**Status:** Das ist ein getrenntes Release-Paket, kein aktiver Pilot. Aktive Bestandsprojekte und produktive Website bleiben unverändert. Dieses Verzeichnis enthält keine Konten, Bestandsdaten, API-Schlüssel, Zugangsdaten oder Freigabe zur Einladung. Die ungebaute Website ist absichtlich gesperrt. Die öffentliche Ausbilder-Demo im Test-Bereich ist weiterhin ausschließlich für fiktive Beispiele bestimmt.

## Schnellstart: interner Probelauf ohne drittes Projekt

```sh
node tests/ui-operators.cjs
# Der zweite Test braucht eine lokal bereits installierte PGlite-Version.
node tests/run-local-sql.mjs /pfad/zu/pglite/dist/index.js
```

Der zweite Test lädt die echte Pilot-Migration und ausschließlich fiktive Rollen in einen neuen In-Memory-Datenspeicher. Er prüft zwei Schulen, rollenabhängigen Zugriff, Zuweisung und Abgabe, privates Feedback, Anhänge, Export sowie das isolierte Löschen von Testdaten. Beide Tests brauchen keine Zugangsdaten und öffnen keine Verbindung zu GleisCampus, Backup oder echten Postfächern. Sie ersetzen weder einen vollständigen Supabase-Auth-Test noch die Abnahme auf einem echten iPhone.

### E-Mails lokal abnehmen

Beim lokalen CLI-Aufbau globale Registrierung über `auth.enable_signup = false` sperren und den E-Mail-Anbieter eingeschaltet lassen. Mit CLI 2.108.0 deaktiviert `auth.email.enable_signup = false` auch die Passwort-Anmeldung. Der [isolierte CI-Probelauf](https://github.com/gcgk6cvkvj-a11y/Test-Bereich/actions/runs/47673267927) bestätigt die gewünschte Kombination: öffentliche Registrierung gesperrt, Admin-Einladung und Passwort-Anmeldung funktionieren. Der CI-Test nutzt die lokale Auth-API und Mailpit, nicht den Browser oder einen öffentlichen Mailserver. Ein [separater Browser-Probelauf](https://github.com/gcgk6cvkvj-a11y/Test-Bereich/actions/runs/47677831603) prüft zusätzlich die gebaute Oberfläche mit Original-SDK, lokaler Auth-API und Mailpit in Chromium mit iPhone-Ansicht: Einladung, Neuladen vor dem Passwort, Anmeldung ohne Schulzugriff und Zurücksetzen. Die HTTPS-Adressen werden dafür lokal simuliert; öffentlicher Server, echte Mailzustellung und Safari auf einem echten iPhone bleiben separat abzunehmen.

- Neues lokales Supabase-Projekt mit eigenen Ports und eigenem leeren Datenspeicher. Kein projektspezifisches Linking, kein externer SMTP-Relay, keine Bestandsdaten. Die Site URL muss exakt dem getrennten Browser-Origin entsprechen; für die lokale Abnahme eine reservierte `.invalid`-Adresse verwenden und den Verkehr ausschließlich an die lokale Testumgebung leiten. Es dürfen keine Testdienste im Netzwerk veröffentlicht werden.
- Die beiden Vorlagen unter `templates/` in das neue Testprojekt kopieren. In der von der CLI erzeugten `supabase/config.toml` oder `supabase/config.jsonc` beide Einstellungen `auth.email.template.invite` und `auth.email.template.recovery` separat setzen. Jeweils Betreff und `content_path` relativ zum Projektverzeichnis setzen (zum Beispiel `./supabase/templates/invite.html` bzw. `./supabase/templates/recovery.html` bei dieser Ablage). Nach der Konfigurationsänderung die Testinstanz neu starten. [CLI-E-Mail-Vorlagen](https://supabase.com/docs/guides/auth/auth-email-templates#local-development).
- Mit rein fiktiven Konten die tatsächlich in Mailpit empfangenen Nachrichten prüfen: passend zum Anlass, exakt eine klar erkennbare Einmalcode-Zeile, bei der Einladung die exakte Test-Site-URL als Text, keine Code- oder Tokenparameter in Links und keine Linkverfolgung. Beide Codes jeweils in der App eingeben, nicht aus einem Bestätigungslink übernehmen. Neues Passwort setzen, abmelden und erneut anmelden; nach Reset altes Passwort ablehnen, neues akzeptieren. Ohne Mitgliedschaft bleiben Schulbereiche leer. Code und Zugangsdaten nicht protokollieren.
- Optional den Mailpit-Download der fiktiven Nachricht als `.eml` lokal prüfen, ohne Code oder Adresse auszugeben: `python tests/check-pilot-mail.py --kind invite --recipient learner@school-a.invalid --site https://schul-pilot.invalid test-einladung.eml`. Für die zweite Nachricht `--kind recovery` und die passende EML-Datei verwenden. Kein Netzwerkzugriff; eine Nachricht außerhalb der synthetischen Testadresse wird abgelehnt. Selbsttest: `python tests/check-pilot-mail.py --self-test`. Die Prüfung ersetzt weder Posteingang noch Code-Einlösung.
- Beim späteren Self-Hosting mit Docker müssen beide Vorlagen aus dem Auth-Container via HTTP erreichbar sein: `GOTRUE_MAILER_TEMPLATES_INVITE` und `GOTRUE_MAILER_TEMPLATES_RECOVERY` auf die dafür eingerichteten, internen URLs setzen. Ein erfolgreiches Auth-API-Ergebnis allein ist kein Nachweis: Bei einem Fehler kann Auth die mitgelieferte Standardvorlage nutzen. Nach dem Aufbau mit kontrollierten Testpostfächern noch einmal die tatsächlichen E-Mails prüfen. [Self-hosted Mail-Vorlagen](https://supabase.com/docs/guides/self-hosting/custom-email-templates).

## Wahl der getrennten Umgebung

- **Managed (Standard):** ein frisches, ausschließlich für den Pilot genutztes Supabase-Projekt. Die zwei aktuellen Free-Projekte werden nicht angefasst; ein zusätzliches verwaltetes Projekt wäre eine getrennte Entscheidung.
- **Self-hosted:** eine neue, eigenständige Supabase-Instanz auf einem dafür geeigneten, autorisierten Server, sofern vorhandene Infrastruktur, Verantwortliche, Wartung und Wiederherstellung geklärt sind. Eine getrennte Pilot-Domain und eine eigene HTTPS-API-Domain verwenden. Setze beim Build `GC_PILOT_BACKEND_MODE=self-hosted`; die Instanz muss einen eigenen aktuellen öffentlichen `sb_publishable_`-Schlüssel bereitstellen. API-Adresse und Browser-Origin sind fest gebunden. Die App akzeptiert weder bekannte Bestandsprojekte noch einen Fallback darauf. Diese Option ändert keinen Tarif und beschafft keinen Server. Selbsthosting trägt eigene Verantwortung für Updates, TLS, Daten-Region, Mail, Backups, Überwachung und Vorfälle. [Supabase-Selbsthosting](https://supabase.com/docs/guides/self-hosting) · [Self-hosted API-Schlüssel](https://supabase.com/docs/guides/self-hosting/self-hosted-auth-keys).

Für einen Versuch ohne geeigneten Server zuerst lokal mit fiktiven Konten und Mailpit abnehmen, ohne echtes Material oder Lernende. Für den eigentlichen Feldtest: eine Schule, ein Kurs, befristet kostenlos, kein automatisches Abo; Schule und echte Teilnahme erst nach technischer und organisatorischer Freigabe. Gemeinsamen Login zur bestehenden Seite nicht als Voraussetzung behandeln.

## 1. Vor dem Aufbau

- Eine **neue, leere** Supabase-Umgebung ausschließlich für den Pilot mit eigener Auth, Datenbank und API-Schlüsseln. Keine Kopie von Gleis Campus oder Backup. Nicht eines der beiden aktiven Projekte anhalten, umwidmen oder in einen anderen Tarif verschieben.
- Im aktuellen Gratis-Setup sind beide verwalteten Projektplätze belegt. Dieses Paket startet keine Instanz, verursacht keine zusätzlichen Kosten und versendet keine Einladungen.
- Eigenes Hosting/HTTPS-Ursprung für den Pilot, nicht die vorhandene App-Origin und nicht GitHub Pages für echten Pilotbetrieb. Code kann auf GitHub bleiben. Reale Pilotdaten gehören weder in Git noch in GitHub Pages oder den Test-Bereich.
- Vertragspartner, für den Einsatz gültige [Auftragsverarbeitung](https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX%3A32016R0679#art_28), Anbieter, Region/Transfers, konkrete Löschfristen, Aufbewahrung von Backups, Sicherheitsmaßnahmen, geprüfte Anbieterkennzeichnung und Datenschutzerklärung klären. Vor Freigabe keine echten Lernendendaten übernehmen.
- Operator prüft mit getrennter Admin-Anmeldung den neuen Projekt-Ref, leeren Datenbestand und die Domain. MFA für den Betreiberzugang; Projekt-Admin-Schlüssel ausschließlich im Dashboard oder einem autorisierten, vertrauenswürdigen Server, niemals im Browser, Git oder in E-Mail.

## 2. Aufbau im leeren Projekt

1. Ausschließlich `supabase/migrations/20261205222852_add_isolated_school_pilot.sql` ins **neue** Projekt übernehmen. Die Datei enthält das bereits geprüfte Pilot-Schema, keine alte Gleis-Campus-Migration. Sie ist für den ersten Einbau, nicht für wiederholtes Ausführen. Legacy-Tabellen, Storage-Buckets, Auth-Konten und SMTP-Schlüssel werden nicht kopiert. In Supabase prüfen, dass nur das für das Modul notwendige `public`-Schema für die Data API freigegeben ist; `gc_pilot_private` bleibt nicht exponiert. RLS und Grants beibehalten.
2. Unter Authentication: **öffentliche Anmeldung neuer Benutzer (Sign-up) AUS**, anonyme Anmeldung AUS, manuelle Verknüpfungen und nicht genutzte Provider AUS; E-Mail-Bestätigung und sicheres Passwort (mindestens 12 Zeichen und Schutz vor kompromittierten Passwörtern, falls verfügbar) konfigurieren. Die App hat kein Registrierungsformular. Das Abschalten öffentlicher Anmeldung serverseitig kontrollieren und nicht nur anhand der Oberfläche vermuten. Testen, dass Admin-Einladungen trotzdem akzeptiert werden.
3. Eigene Pilot-Origin als Site URL setzen, nur notwendige exakte Redirect-Ziele erlauben; keine Wildcards und keine Backup/Live-URLs. Geeigneten SMTP-Anbieter mit abgeschlossenem Datenschutz prüfen; die beiden mitgelieferten **Code**-Vorlagen für Einladung und Passwort-Rücksetzung hinterlegen. Absender, Zustellung, Ablauf/Ratelimits und Nichtweitergabe des Codes prüfen. Der Benutzer gibt den Code in der App ein; die Vorlage enthält keine Zugangsdaten und keinen automatischen Tracker. Keine Versuche an externe E-Mails vor Freigabe.
4. Supabase Security Advisors prüfen. Im frischen internen Projekt `supabase/tests/school_pilot_scope.sql` ausführen: ausschließlich mit fiktiven Rollen und transaktionalem Rollback. Zusätzlich reale Supabase-Auth (Admin-Einladung an kontrolliertes Testpostfach, Bestätigung, Kennwort, Enter-Login, Reset und Abmelden) mit synthetischen Konten, Datentrennung und Export durch die tatsächliche Webseite nachprüfen. Die lokale SQL-Simulation ersetzt diesen Test nicht.
5. Nur die genehmigten Rechtstexte vom zukünftigen Host einbinden. Der Build benötigt zwei bereits fertige HTML-Dateien, verwendet den neuen öffentlichen Schlüssel und bindet API-Origin und Website-Origin fest:

   ```sh
   # nur auf dem autorisierten Build-Arbeitsplatz; alle Werte sind Platzhalter
   export GC_PILOT_ORIGIN='https://pilot.beispiel-domain.de'
   export GC_PILOT_SUPABASE_URL='<NEUER-SUPABASE-HTTPS-ORIGIN>'
   export GC_PILOT_PUBLISHABLE_KEY='<NEUER-SB_PUBLISHABLE-SCHLUESSEL>'
   export GC_PILOT_IMPRINT_PATH='/impressum.html'
   export GC_PILOT_PRIVACY_PATH='/datenschutz.html'
   export GC_PILOT_LEGAL_DIR='/pfad/zu/genehmigten-rechtstexten'
   node configure.mjs ./neuer-pilot-build
   ```

   Nur das neu erzeugte Verzeichnis deployen. Für den gewählten Hoster prüfen, dass `_headers` unterstützt wird, oder die darin genannten Header separat übernehmen. Sicherheitsheader, HTTPS, CSP, keine Browser-Anfragen an Bestandsprojekte, Rechtstext-Links, Handyansicht und Backups testen. Das SDK ist auf eine Version und Prüfsumme festgelegt; alternativ geprüfte lokale Kopie liefern und CSP/Quellen/Lizenz anpassen. Drittanbieteraufrufe und Verarbeitung dokumentieren. Eine Passwort-Eingabe ohne dieses Freigabeverfahren ist nicht der Schutz gegen Dritte.

## 3. Schule und Konten einrichten (erst nach Freigabe)

- Vereinbarung mit Trainingsträger und Ansprechperson: ein Kurs, befristet kostenlos, kein automatisches Abo. Start, Ende sowie Export-/Löschverfahren schriftlich festhalten; kein Schulwechsel und kein Umstieg auf eine bezahlte Lizenz ohne gesonderte Entscheidung.
- Betreiber legt die Schule im neuen Projekt (zum Beispiel über die Table UI für `gc_pilot_schools`) genau einmal an, nutzt die erzeugte Schul-ID und verwendet einen kurzen Schulnamen. Check: richtige Projekt- und Schul-ID vor jeder Zuordnung. In der App gibt es bewusst keinen privilegierten Einladungs-Button.
- Pro Person eine Einladung mit **eigener** E-Mail-Adresse über Authentication → Users → Add user → Send invitation im neuen Projekt. Mobil/Browser: „Einladungscode eingeben“, E-Mail-Adresse und Code, eigenes Passwort festlegen. Ansprechperson darf den Code nicht sammeln/weiterleiten.
- Nur Betreiber ordnet unter `gc_pilot_memberships` die exakte Auth-User-ID der exakten Schul-ID zu und setzt nötige Rolle plus sparsame Anzeigenbezeichnung: `school_admin`, `trainer` oder `learner`. Nicht aus dem E-Mail-Domainnamen, Benutzermetadaten oder der allgemeinen Gleis-Campus-Rolle ableiten. Ohne Zuordnung zeigt die App keinen Schulinhalt. Vor Versand des Schulstarts gegentesten: Schulverwaltung sieht eigene Schule/Export; Ausbilder sieht eigene Kurse; Teilnehmer sieht persönliche Aufgaben, Abgaben und Feedback.
- Uploads sind anfänglich optional, ein PDF/TXT bis 1 MiB pro Abgabe; weder sensible zusätzliche Angaben noch fremde Unterlagen hochladen. Dokumentierte Dateityp-/Sicherheitsmaßnahmen vor echtem Einsatz verifizieren. Es handelt sich nicht um Prüfungsaufsicht oder einen Nachweis einer Anerkennung.

### Wenn die Anmeldung unterbrochen wurde

- **Code abgelaufen, noch nicht bestätigt:** Die zuständige Ansprechperson prüft das bestehende Testkonto und stößt über den freigegebenen Admin-Weg eine neue Einladung für dieselbe Adresse an. Keine Identität löschen oder duplizieren. Im [lokalen Probelauf](https://github.com/gcgk6cvkvj-a11y/Test-Bereich/actions/runs/47762878072) blieb dabei die gleiche Auth-ID samt Schulzuordnung erhalten; der alte Code funktionierte nicht mehr. Die eingesetzte Bedienoberfläche im späteren Host separat prüfen.
- **Code schon bestätigt, aber kein Passwort gesetzt:** In einem abgemeldeten Browser mit derselben Adresse „Passwort vergessen?“ nutzen. Supabase lehnte im lokalen Test eine neue Einladung für die bereits bestätigte Adresse ab. Rücksetzung setzte das erste Passwort für dieselbe Identität; ohne Schulzuordnung blieb der Zugriff gesperrt.
- Einladungen möglichst kurz vor dem betreuten Start auslösen. Tatsächliche Code-Gültigkeit, Versandgrenzen, Absender und beide Fälle vor Ort bzw. auf dem freigegebenen Host mit fiktiven Konten prüfen. Die künstlich kurze Frist im Test ist keine Einstellung für den späteren Pilot.

## 4. Abschluss und Offboarding

- Schule erhält über Schul-Admin den JSON-Export ihrer eigenen Pilotdaten inklusive Dateinamen und Dateibytes (hex); enthält keine Auth-Passwörter oder Konto-E-Mails. Ab mehr als 20 Anhängen oder mehr als 1.000 Zeilen je Tabelle betreuter schulbezogener Export statt Teilresultat. Sichere Übergabe und Empfang eigenständig kontrollieren.
- Bei Austritt Zugriff durch Entfernen der **exakten Mitgliedschaft** im Pilotprojekt entziehen; vor Schulexit Schule und Empfänger noch einmal prüfen und zuerst den vereinbarten Export abschließen. Freigabe und Zeitpunkt dokumentieren. Danach löscht der Betreiber ausschließlich die freigegebene Schul-ID im Pilotprojekt; abhängige Kurs-, Aufgaben-, Abgabe-, Feedback- und Anhangsdaten werden kaskadierend entfernt. Verbleibende Schulen und Counts ohne Personenlisten prüfen. Kein unbeschränkter Löschbefehl.
- Entferne eine Auth-Identität separat erst nach Freigabe, wenn keine anderen Mitgliedschaften oder aufbewahrungspflichtigen Referenzen bestehen; Sessions separat widerrufen und Restlaufzeit von Tokens bedenken. Keine pauschale Löschung, keine automatische Fristverwaltung. Backups gemäß vereinbarter tatsächlicher Aufbewahrung behandeln. Verantwortlichkeiten und Abschluss dokumentieren.
- Kein echter Versand oder Start, solange alle Freigabepunkte nicht tatsächlich bestätigt sind.

Offizielle Referenzen: [Supabase-Einladungen](https://supabase.com/docs/guides/auth/users#inviting-users), [Authentifizierungseinstellungen](https://supabase.com/docs/guides/auth/general-configuration), [E-Mail-Vorlagen](https://supabase.com/docs/guides/auth/auth-email-templates), [Abrechnung/Projektgrenzen](https://supabase.com/docs/guides/platform/billing-on-supabase#free-plan), [GitHub-Pages-Grenzen](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits#usage-limits).
