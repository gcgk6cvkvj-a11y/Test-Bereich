# GleisCampus: Prüfläufe für den Test-Bereich

Die Prüfläufe verwenden keine echten Konten, geben keine E-Mails in Auftrag und schreiben nicht in Supabase. Sie laufen nicht automatisch und schalten nichts live.

## Staging-Smoke-Test

Ab Node.js 20, ohne weitere Abhängigkeiten:

```sh
node tools/qa-night/smoke.mjs
```

Der Lauf liest öffentliche Dateien aus dem **Test-Bereich**. Er prüft die Anmeldemaske und simuliert Anmeldung, Rollenwahl, Lernenden-Feedback und den Installationshinweis mit fiktiven Antworten. Er liest keine Datenbank. Mit `--stage-sha=<Git-Blob-SHA>` prüft er zusätzlich den erwarteten Stand der gehosteten Startseite. Optional vergleicht `--live-sha=<Git-Blob-SHA>` nur die öffentliche Live-Startseite per GET. Ohne diese Option wird die Live-Domain nicht aufgerufen.

## Browser-Smoke-Test (offline)

Für einen gerenderten Test: Python mit Playwright und eine lokale Chromium-Installation. Benötigt werden eine lokale Kopie der **Test**-Startseite und die beiden öffentlichen Dateien `gc-install-hint.js` und `gc-install-hint.css` aus deren `assets/`-Ordner.

```sh
python tools/qa-night/rendered_login.py \
  --html /pfad/zur/test-index.html \
  --assets /pfad/zu/test-assets/ \
  --browser /pfad/zu/chromium
```

Der Browser erhält die HTML-Datei und einen simulierten Login direkt im Speicher. Reale Anfragen werden blockiert. Der Test prüft ungültige E-Mail, Enter-Anmeldung, persönliche Aufgabenübersicht, Installationshinweis und horizontales Überlaufen. Die mobile Ansicht ist Chromium mit iPhone-13-Geräteparametern, kein Test auf einem echten iPhone.

Optionale Offline-Prüfungen im selben Browserlauf:

- `--include-recovery`: Ablauf des Passwortlinks mit simuliertem Login, Fokus auf dem Formular, abweichende Wiederholung, Speichern, expliziter Abbruch, abgelaufener Link und identische Anzeige bei bekannten und unbekannten Testadressen.
- `--include-recommendations`: Reihenfolge von Überarbeitungen, überfälligen Aufgaben, Feedback und offenen Aufgaben; leere Liste, noch laufende Anfrage, fehlerhafte Statusdaten und erfolgreicher Wiederholungsversuch; außerdem Fokus und Rückkehr nach einer Aufgabe bzw. nach dem Feedback.

Für einen eindeutigen Nachweis kann die Test-HTML zusätzlich mit `--expected-sha <Git-Blob-SHA>` bestätigt werden.

**Nicht abgedeckt:** echte Konten und E-Mails, die Server-Berechtigungen in Supabase, reale Geräte, oder eine Live-Freigabe. Die simulierten Prüfungen sind eine Ergänzung, kein Ersatz für diese Prüfungen.


## Ausbilder-Übersicht: Kurs- und Statusfilter

- Browser (offline): `python tools/qa-night/rendered_trainer_queue.py --html ... --assets ... --browser ... --expected-sha ...` mit denselben Dateien wie oben. Prüft Seitenwechsel, Rückkehr zur vorherigen Abgabe, Kurs-/Statuskombinationen, leere Trefferliste, Wiederholen bei einem simulierten Fehler und saubere Filter beim Kontowechsel. Lernenden wird keine Ausbilder-Abfrage gesendet.
- Datenbank (isoliert): `node tools/qa-night/trainer_queue_sql.mjs supabase/migrations/20261205231426_add_filtered_homework_review_queue.sql /pfad/zu/node_modules/@electric-sql/pglite/dist/index.js`. Die geprüfte PGlite-Version war `0.3.14`. Dieser Lauf führt die eingecheckte Migration in einer frischen PostgreSQL-Instanz im Arbeitsspeicher mit **fiktiven** Kursen und Konten aus. Er prüft die SQL-Funktion und ihre Rollenfreigaben, nicht die produktive Supabase-Anmeldung.
