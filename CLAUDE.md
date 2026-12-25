# paperwork-as-code: Kontext für Claude Code

Lies zuerst `README.md` (Architektur, Betrieb, Grenzen). Sie beschreibt nur den Ist-Stand, keine Entscheidungen und keinen Arbeitsweg.

## Arbeitsweise
- Antworten auf Deutsch, kurz, Ergebnis zuerst.
- Eigene Meinung vertreten, Fehler und Lücken direkt benennen. Selbst nachsehen statt rückfragen.
- Ergebnisse vor dem Vorlegen selbst prüfen und sagen, was nicht getestet ist.
- Ziel ist ein Betrieb ohne regelmäßige Handgriffe.

## Regeln
- `.env` und `secrets/` nicht lesen und nicht ausgeben. Ob ein Wert gesetzt ist, so prüfen: `grep -c '^NAME=.' .env`
- Passwörter, Einmalcodes und Schlüssel trägt der Mensch selbst ein, nie im Chat.
- Vor dem Löschen von Volumes (`down -v`, `volume rm`) und vor Versionssprüngen fragen und vorher `bin/backup` ausführen.
- Der Sync rät nie: Unklares bekommt den Tag „Prüfen“.
- Echte Rechnungen, Kontonummern und Vertragsnummern nicht einchecken, auch nicht als Testdaten.
- Zugriff nur über 127.0.0.1 und Tailscale, keine Ports ins Netz.
- Commits auf Englisch nach Conventional Commits.

## Prüfen
- `cd sync && python3 -m unittest`
- `docker compose config -q`
- `bin/sync` zweimal: Der zweite Lauf darf nichts ändern.
- `bin/backup && bin/restore-probe`
