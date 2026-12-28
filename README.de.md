# paperwork-as-code

**German bureaucracy, now with cron jobs and backups.** · [English](README.md)

Sammelt Rechnungen und Unterlagen der Familie ein, archiviert sie, ordnet sie Verträgen zu und erinnert an Fristen. Alles läuft in Docker auf einem Mac.

Ein privates Projekt ohne Support. Wer es nachbaut, passt Mail-Regeln, Portale und Backup-Ziel an die eigenen Anbieter an.

> **Hinweis:** Die Verträge verwaltet [Omnipacto](https://github.com/maaatze/omnipacto), das ist keine Open-Source-Software. Bis zu zehn Verträge sind kostenlos, darüber braucht es eine einmalige Lizenz. Dieses Projekt steht in keiner Verbindung zu Omnipacto.

## Architektur

```mermaid
flowchart TB
  gmail["E-Mail-Postfach<br/>Rechnungen als PDF"]
  portale["Anbieter-Portale"]
  iphone["iPhone<br/>Swift Paperless"]

  subgraph mac["Mac, Docker Desktop, Ports nur auf 127.0.0.1"]
    bc["BillCollector :8767"]
    tresor["Vaultwarden :8222<br/>mit bw-serve"]
    eingang[/"daten/eingang"/]
    pl["Paperless-ngx :8010<br/>mit Redis"]
    tika["Tika und Gotenberg<br/>ohne Internet"]
    sync{{"bin/sync<br/>launchd, stündlich"}}
    omni["Omnipacto :8000<br/>mit PostgreSQL"]
    backup{{"bin/backup<br/>launchd, 4:20 Uhr"}}
  end

  ntfy["ntfy.sh"]
  s3[("Amazon S3<br/>restic, verschlüsselt")]
  handy["Handys der Familie"]

  gmail -->|IMAP| pl
  portale -->|Browser| bc
  tresor -->|Zugänge| bc
  bc --> eingang --> pl
  iphone -->|Tailscale| pl
  pl <-->|Mails, Word, Excel| tika
  pl -->|Rechnungen| sync
  sync -->|Belege, Abschläge| omni
  sync -->|Tags| pl
  omni -->|Fristen| ntfy
  bc -->|Läufe| ntfy
  ntfy --> handy
  handy -->|Tailscale| omni
  pl --> backup
  omni --> backup
  tresor --> backup
  backup --> s3
```

| Dienst | Adresse | Zweck |
|---|---|---|
| [Paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) | http://localhost:8010 | Archiv, Texterkennung, Suche |
| [Omnipacto](https://github.com/maaatze/omnipacto) | http://localhost:8000 | Verträge, Fristen, Preise |
| [BillCollector](https://github.com/s-t-e-f-a-n/BillCollector) | http://localhost:8767 | holt Rechnungen aus Portalen |
| [Vaultwarden](https://github.com/dani-garcia/vaultwarden) | https://localhost:8222 | Zugänge nur für BillCollector, eigenes Zertifikat |

Paperless und Omnipacto sind über `tailscale serve` auch unterwegs erreichbar, auf denselben Ports. BillCollector und Vaultwarden gibt es nur am Mac.

| Ordner | Inhalt |
|---|---|
| `bin/` | Einrichtung, Sync, Backup, Restore-Probe, Zeitplan |
| `sync/` | Zuordnung von Rechnungen zu Verträgen, Regeln in `regeln.json` (nicht im Git, Vorlage `regeln.example.json`) |
| `portale/` | eigene BillCollector-Rezepte |
| `daten/eingang/` | Ablage für neue Dateien, Paperless holt sie ab |
| `.env`, `secrets/` | Zugangsdaten und Schlüssel, nicht im Git |

## Was von selbst läuft

| Wann | Was |
|---|---|
| laufend | Paperless übernimmt Rechnungs-PDFs aus dem Postfach, je Anbieter eine Mail-Regel |
| stündlich | `bin/sync` ordnet neue Rechnungen den Verträgen zu |
| täglich 4:20 Uhr | `bin/backup` sichert nach S3. Aufbewahrt werden 14 Tage, 8 Wochen und 24 Monate. |
| nach Zeitplan in BillCollector | Rechnungen aus den Portalen holen |
| vor Fristen | Omnipacto meldet sich über ntfy |

Der Mac muss dafür wach sein. Am Netzteil schläft er nicht ein (`sudo pmset -c sleep 0`). Nach einem Neustart läuft alles erst, wenn du angemeldet bist und Docker Desktop gestartet ist.

## Was der Sync tut

- **Eindeutige Rechnung:** Beleg, neuer Abschlag und Jahresabrechnung landen am Vertrag, Tag `Omnipacto`.
- **Sammelrechnung:** Der Beleg hängt an allen Verträgen, deren Vertragsnummer im Text steht. Abschlag und Abrechnung trägt der Sync dann nicht ein. Bei jedem Vertrag Kunden- und Vertragsnummer hinterlegen.
- **Unklare Rechnung:** Tag `Prüfen`, eingetragen wird nichts. Ohne den Tag versucht es der nächste Lauf erneut.
- **Ohne Vertrag:** Dokumente mit Tag `Ohne Vertrag` überspringt der Sync.
- **Lohnabrechnung:** Mit `"lohn": {"vertrag": "<Vertrags-ID>", "arbeitgeber": "<Name>"}` in `sync/regeln.json` hängt der Sync Abrechnungen im DATEV-Aufbau an den Arbeitsvertrag und trägt die Auszahlung des Monats ein. Der letzte Betrag im Vertrag ist der Platzhalter für den nächsten Monat, der Schnitt der letzten zwölf.
- **Feste Zuordnung:** `"zuordnung": {"<Paperless-ID>": "<Vertrags-ID>"}` in `sync/regeln.json`.

Mehrfache Läufe erzeugen keine Doppelungen.

## Alltag

- **Papier:** mit Swift Paperless scannen oder PDFs über den Teilen-Dialog schicken.
- **Neuer Vertrag:** in Omnipacto anlegen und die Kunden- oder Vertragsnummer eintragen, darüber ordnet der Sync zu.
- **Neuer Absender:** in Paperless eine Mail-Regel mit Absender **und** Betreff anlegen. Manche Anbieter schicken von derselben Adresse auch anderes als PDF.
- **Neues Portal:** Zugang in Vaultwarden als `<Dienst> <Benutzer>` speichern und in BillCollector ein Rezept aufzeichnen. Auswahllisten kann ein Rezept nicht bedienen, dafür `wait_user` nutzen.
- **Geschützte PDF:** in Paperless öffnen und „Passwort entfernen“ wählen.

## Zugriff für die Familie

```bash
tailscale serve --bg --https=8010 http://127.0.0.1:8010
tailscale serve --bg --https=8000 http://127.0.0.1:8000
```

`PAPERLESS_URL` und `OMNI_PUBLIC_URL` in `.env` müssen dafür auf der Tailscale-Adresse mit Port stehen.

Eine weitere Person aufnehmen:

1. **Tailscale:** nur den Mac teilen, nicht ins Tailnet einladen. Geteilte Nutzer dürfen nur auf zwei Ports, eine Regel mit `"src": ["*"]` darf es daneben nicht geben:

   ```json
   {"src": ["autogroup:shared"], "dst": ["*"], "ip": ["tcp:8000", "tcp:8010"]}
   ```
2. **Paperless:** Benutzer ohne Adminrechte anlegen und in die Gruppe `Familie` aufnehmen. Ein Workflow mit dem Auslöser „Dokument hinzugefügt“ gibt der Gruppe Leserecht auf jedes neue Dokument, ändern kann sie nur eigene Uploads.
3. **Omnipacto:** als Person anlegen und einladen. Der Link gilt eine Woche, Mitglieder sehen alle Verträge.
4. **ntfy:** das Thema aus `NTFY_TOPIC` in `.env` abonnieren, geht ohne Tailscale. Der Name ist geheim: Wer ihn kennt, liest mit.

## Backup

```bash
bin/backup           # von Hand, sonst nachts
bin/restore-probe    # spielt das Backup in eine leere Kopie zurück und zählt nach
```

Im Backup sind Dokumente, Verträge, Vaultwarden, Rezepte, Regeln, `compose.yaml` und `.env`. Ohne `secrets/restic-passwort` ist es wertlos, der Schlüssel gehört ausgedruckt an einen anderen Ort. `secrets/` selbst wird nicht gesichert.

Die Restore-Probe prüft Dokumente und Verträge, nicht aber `vaultwarden.tar` und `omnipacto-files.tar`. In letzterer liegen die Schlüssel von Omnipacto.

## Einrichten

```bash
git clone https://github.com/herbeus/paperwork-as-code.git ~/paperwork-as-code && cd ~/paperwork-as-code
```

Der Ordner gehört nach `~/paperwork-as-code`, nicht nach `Documents` (iCloud und Ordnerschutz von macOS). Gebraucht werden Docker Desktop, restic und Python 3, für den Zugriff von unterwegs auch Tailscale. Getestet nur auf Apple Silicon.

1. `bin/setup`, dann `docker compose up -d --wait`.
2. **Paperless:** mit den Zugangsdaten aus `.env` anmelden, API-Token erzeugen und als `PAPERLESS_TOKEN` eintragen.
3. **Omnipacto:** Konto anlegen und Paperless unter `http://paperless:8000` verbinden. Für den Sync einen Benutzer mit Rolle „editor“ anlegen, einmal damit anmelden und die Bedingungen annehmen, dann `OMNI_USER` und `OMNI_PASSWORD` eintragen.
4. **Portale:** `bin/build-billcollector`, dann `docker compose --profile portale up -d vaultwarden`. Im Tresor ein Konto anlegen, `VAULT_USER` und `VAULT_PASSWORD` eintragen, `VAULT_SIGNUPS=false` setzen, danach `docker compose --profile portale up -d --build --wait`.
5. **Backup:** `RESTIC_REPOSITORY` und die S3-Zugangsdaten eintragen, einmalig `bin/backup --neu`.
6. **Zeitplan:** `bin/zeitplan`, mit `bin/zeitplan aus` wieder entfernen.
7. **E-Mail:** in Paperless das Postfach per IMAP einrichten und je Anbieter eine Mail-Regel mit Absender und Betreff anlegen.
8. **Meldungen:** einen langen, zufälligen Themennamen als `NTFY_TOPIC` eintragen und in Omnipacto und BillCollector als ntfy-Ziel hinterlegen.

## Updates

Alle Images sind auf feste Versionen gepinnt. Dependabot schlägt einmal im Monat neue vor. Ein Merge ändert nur das Repo, eingespielt wird mit `git pull` und `docker compose --profile portale up -d --build --wait`. Vor jedem Update `bin/backup`, danach `bin/sync` von Hand prüfen. Tika bleibt auf 3 und Gotenberg auf 8, solange Paperless nichts Neueres unterstützt.

## Grenzen

- **Bankabgleich:** gibt es nicht.
- **Energierechnungen:** Abschlag, Verbrauch und Zeitraum liest der Sync nach Mustern, die noch an keiner echten Rechnung geprüft sind.
- **Portale:** Ein Rezept gibt es nur für klarmobil.
- **Fristen:** Omnipacto erinnert nur an Verträge mit eingetragener Frist.
- **Push aus Omnipacto** geht nicht, weil die Adresse einen Port enthält. Deshalb ntfy.

## Tests

```bash
cd sync && python3 -m unittest
docker compose config -q
```

Beides läuft auch in GitHub Actions.

## Lizenz

[MIT](LICENSE), gilt für den Code in diesem Repo. Die eingebundenen Dienste haben eigene Lizenzen, siehe den Hinweis zu Omnipacto oben.
