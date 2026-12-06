# Schulpilot: eine Textaufgabe von Anfang bis Ende

Interner Ablauf, keine Einladung und keine Freigabe. Für die Abnahme ausschließlich die getrennte Pilotumgebung mit fiktiven Konten und Testpostfach verwenden. Feldtest erst nach den technischen und organisatorischen Freigaben in [README.md](README.md).

## Aufbau für den Probelauf

1. **Betreiber:** Zwei fiktive Schulen A und B anlegen. Schule A bekommt je ein Konto für Schulverwaltung, Ausbilder und zwei Lernende. Schule B bekommt ein eigenes Lernendenkonto und einen eindeutig benannten eigenen Kurs. Ein weiteres Konto bleibt ohne Mitgliedschaft. Alle Konten sind persönlich, keine geteilte Anmeldung.
2. **Ausbilder A:** Den Kurs selbst über „Kurs anlegen“ erstellen. Im aktuellen Stand sehen Ausbilder nur die von ihnen selbst erstellten Kurse. Die Schulverwaltung prüft den Kurs, legt ihn aber nicht stellvertretend an. Es gibt keinen Kursübergabe- oder Co-Trainer-Ablauf in dieser Fassung.
3. **Ausbilder A:** Über „Aufgabe zuweisen“ zunächst nur der ersten lernenden Person zuweisen. Eine Zuweisung gilt jeweils für eine Person. Die zweite Person bleibt für den Sichtbarkeitstest zunächst ohne diese Aufgabe.

## Unterrichtsbeispiel

**Titel:** Fundstelle und Stand einer Lernkarte nachvollziehen  
**Auftrag:** Prüfe die fiktive Musterkarte. Nenne in zwei Sätzen, wo die angegebene Information nachzulesen wäre und wie du erkennst, welche Fassung gemeint ist. Benutze die vom Ausbilder bereitgestellte Musterquelle. Antwort als Text; keine Datei und keine persönlichen Angaben.  
**Rückmeldung für eine Überarbeitung:** „Du hast die Quelle genannt. Ergänze noch, wie jemand die passende Fassung wiederfinden kann.“

| Schritt | Bestanden, wenn |
| --- | --- |
| Erste Person meldet sich an und antwortet | Nur sie sieht die Zuweisung. Die zweite Person, Schule B und das Konto ohne Zuordnung sehen sie nicht. |
| Ausbilder bittet privat um Überarbeitung | Nur die zugewiesene Person sieht die Rückmeldung auf Lernendenseite. |
| Erste Person reicht erneut ein | Ausbilder sieht beide Antworten, bewertet die neue mit „Angenommen“; kein dritter Einreichungsschritt wird angeboten. |
| Schulverwaltung A exportiert | JSON enthält Kurs, Zuweisung, beide Abgaben und Rückmeldungen von A, keine Daten aus B, keine Auth-E-Mails und keine Anhänge für diese Übung. Andere Rollen haben keinen Schul-Exportbutton. |
| Betreiber beendet den fiktiven Probelauf | Nach dem dokumentierten Export Zugriff auf A gezielt entziehen; Schule B bleibt unverändert. Bereinigung nach der Abschluss-Checkliste, keine pauschale Löschung. |

Für das Protokoll genügen Prüfdatum, Version, Testschicht (Simulation / lokaler Supabase / echtes Endgerät) und bestanden/nicht bestanden. Keine Codes, Kennwörter, Kontolisten oder Antworttexte als Nachweis speichern. Der Test ist nicht bestanden, wenn Einladungs- und Rücksetzmails nur simuliert waren oder wenn ein Konto erwartungswidrig fremde Aufgaben sieht.

## Optionaler erster Feldtest nach Freigabe

Einer Schule als Ergänzung zu ihren vorhandenen Lernwerkzeugen anbieten: ein Ausbilder, ein Kurs, sechs bis acht Lernende, eine kurze Textaufgabe mit privater Rückmeldung. Für die erste Rückschau nur zusammengefasste Zahlen erfassen: erfolgreiche Erstanmeldungen, Abgaben, grober Aufwand für Zuweisen und Korrigieren sowie ob der Ausbilder den Ablauf erneut nutzen würde.

Dateien und Co-Teaching zunächst nicht einplanen. Der Schul-Selbstexport umfasst höchstens 20 Anhänge und 1.000 Zeilen je Tabelle; oberhalb der Limits gibt es keine Teildatei. Wenn die Schule Dateien benötigt, den betreuten Export und die sichere Übergabe vorher mit fiktiven Daten abnehmen. Falls mehrere Ausbilder denselben Kurs betreuen sollen, erst den Freigabe- und Vertretungsablauf festlegen und prüfen. Keine echten Schulen, Termine oder Zusagen gelten durch dieses Dokument als vereinbart.
