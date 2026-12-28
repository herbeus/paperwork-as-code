# paperwork-as-code

**German bureaucracy, now with cron jobs and backups.** · [Deutsch](README.de.md)

Collects a family's invoices and paperwork, archives it, matches it to contracts and reminds you of deadlines. Everything runs in Docker on a Mac.

This is a private project without support. If you want to rebuild it, adapt the mail rules, portals and backup target to your own providers. Code comments, tags and log messages are in German, and the invoice parser expects mostly German invoices.

> **Note:** Contracts are managed in [Omnipacto](https://github.com/maaatze/omnipacto), which is not open source. It is free for up to ten contracts. Beyond that you need a one-time license. This project is not affiliated with Omnipacto.

## Architecture

```mermaid
flowchart TB
  mail["Mailbox<br/>invoices as PDF"]
  portals["Provider portals"]
  iphone["iPhone<br/>Swift Paperless"]

  subgraph mac["Mac, Docker Desktop, ports on 127.0.0.1 only"]
    bc["BillCollector :8767"]
    vault["Vaultwarden :8222<br/>with bw-serve"]
    inbox[/"daten/eingang"/]
    pl["Paperless-ngx :8010<br/>with Redis"]
    tika["Tika and Gotenberg<br/>no internet access"]
    sync{{"bin/sync<br/>launchd, hourly"}}
    omni["Omnipacto :8000<br/>with PostgreSQL"]
    backup{{"bin/backup<br/>launchd, 4:20 am"}}
  end

  ntfy["ntfy.sh"]
  s3[("Amazon S3<br/>restic, encrypted")]
  phones["Family phones"]

  mail -->|IMAP| pl
  portals -->|Browser| bc
  vault -->|Credentials| bc
  bc --> inbox --> pl
  iphone -->|Tailscale| pl
  pl <-->|Mail, Word, Excel| tika
  pl -->|Invoices| sync
  sync -->|Receipts, instalments| omni
  sync -->|Tags| pl
  omni -->|Deadlines| ntfy
  bc -->|Runs| ntfy
  ntfy --> phones
  phones -->|Tailscale| omni
  pl --> backup
  omni --> backup
  vault --> backup
  backup --> s3
```

| Service | Address | Purpose |
|---|---|---|
| [Paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) | http://localhost:8010 | archive, OCR, search |
| [Omnipacto](https://github.com/maaatze/omnipacto) | http://localhost:8000 | contracts, deadlines, prices |
| [BillCollector](https://github.com/s-t-e-f-a-n/BillCollector) | http://localhost:8767 | fetches invoices from portals |
| [Vaultwarden](https://github.com/dani-garcia/vaultwarden) | https://localhost:8222 | credentials for BillCollector only, self-signed certificate |

`tailscale serve` makes Paperless and Omnipacto available on the go, on the same ports. BillCollector and Vaultwarden are only reachable on the Mac.

| Folder | Content |
|---|---|
| `bin/` | setup, sync, backup, restore probe, schedule |
| `sync/` | matches invoices to contracts, rules in `regeln.json` (not in Git, template: `regeln.example.json`) |
| `portale/` | custom BillCollector recipes |
| `daten/eingang/` | drop folder, Paperless picks up new files |
| `.env`, `secrets/` | credentials and keys, not in Git |

## What runs on its own

| When | What |
|---|---|
| continuously | Paperless imports invoice PDFs from the mailbox, one mail rule per provider |
| hourly | `bin/sync` matches new invoices to contracts |
| daily at 4:20 am | `bin/backup` stores everything in S3 and keeps 14 daily, 8 weekly and 24 monthly snapshots |
| as scheduled in BillCollector | fetch invoices from the portals |
| before deadlines | Omnipacto sends a message through ntfy |

The Mac has to be awake for this. On power it does not go to sleep with `sudo pmset -c sleep 0`. After a reboot nothing runs until you have logged in and Docker Desktop has started.

## What the sync does

- **Clear match:** receipt, new instalment and annual statement are added to the contract, tag `Omnipacto`.
- **Invoice for several contracts:** the receipt is attached to every contract whose number appears in the text. Instalments and statements are not entered in that case. Store both customer and contract number with each contract.
- **Unclear:** tag `Prüfen` (review), nothing is entered. Remove the tag and the next run tries again.
- **No contract:** documents tagged `Ohne Vertrag` are skipped.
- **Payslip:** With `"lohn": {"vertrag": "<contract ID>", "arbeitgeber": "<name>"}` in `sync/regeln.json`, the sync attaches payslips in DATEV layout to the employment contract and enters that month's payout. The last amount in the contract is the placeholder for the next month, the average of the last twelve.
- **Fixed match:** `"zuordnung": {"<Paperless ID>": "<contract ID>"}` in `sync/regeln.json`.

Running it repeatedly does not create duplicates.

## Everyday use

- **Paper:** scan with Swift Paperless or send PDFs through the share sheet.
- **New contract:** create it in Omnipacto and enter the customer or contract number, which the sync uses for matching.
- **New sender:** add a mail rule in Paperless with sender **and** subject. Some providers send other PDFs from the same address.
- **New portal:** store the login in Vaultwarden as `<service> <user>` and record a recipe in BillCollector. Recipes cannot operate select boxes, use `wait_user` for those.
- **Protected PDF:** open it in Paperless and remove the password there.

## Access for the family

```bash
tailscale serve --bg --https=8010 http://127.0.0.1:8010
tailscale serve --bg --https=8000 http://127.0.0.1:8000
```

`PAPERLESS_URL` and `OMNI_PUBLIC_URL` in `.env` must then be set to the Tailscale address including the port.

To add another person:

1. **Tailscale:** share only the Mac, do not invite them to your tailnet. Shared users may only reach two ports. There must be no additional rule with `"src": ["*"]`:

   ```json
   {"src": ["autogroup:shared"], "dst": ["*"], "ip": ["tcp:8000", "tcp:8010"]}
   ```
2. **Paperless:** create a user without admin rights and add them to a group, for example `Familie`. A workflow triggered by "document added" gives the group read access to every new document. Members can only edit their own uploads.
3. **Omnipacto:** create the person and invite them. The link is valid for a week, members see all contracts.
4. **ntfy:** subscribe to the topic from `NTFY_TOPIC` in `.env`, this works without Tailscale. Keep the name secret: anyone who knows it can read along.

## Backup

```bash
bin/backup           # manually, otherwise every night
bin/restore-probe    # restores the backup into an empty copy and counts
```

The backup contains documents, contracts, Vaultwarden, recipes, rules, `compose.yaml` and `.env`. It is worthless without `secrets/restic-passwort`, so print that key and keep it somewhere else. `secrets/` itself is not backed up.

The restore probe checks documents and contracts, but not `vaultwarden.tar` and `omnipacto-files.tar`. The latter contains the keys of Omnipacto.

## Setup

```bash
git clone https://github.com/herbeus/paperwork-as-code.git ~/paperwork-as-code && cd ~/paperwork-as-code
```

Do not put the folder in `Documents` because of iCloud and macOS folder protection. You need Docker Desktop, restic and Python 3, plus Tailscale for access on the go. Only tested on Apple Silicon.

1. `bin/setup`, then `docker compose up -d --wait`.
2. **Paperless:** log in with the credentials from `.env`, create an API token and set it as `PAPERLESS_TOKEN`.
3. **Omnipacto:** create an account and connect Paperless at `http://paperless:8000`. Create a user with the role "editor" for the sync, log in as that user once and accept the terms, then set `OMNI_USER` and `OMNI_PASSWORD`.
4. **Portals:** `bin/build-billcollector`, then `docker compose --profile portale up -d vaultwarden`. Create an account in the vault, set `VAULT_USER` and `VAULT_PASSWORD`, set `VAULT_SIGNUPS=false`, then `docker compose --profile portale up -d --build --wait`.
5. **Backup:** set `RESTIC_REPOSITORY` and the S3 credentials, run `bin/backup --neu` once.
6. **Schedule:** `bin/zeitplan`, remove it again with `bin/zeitplan aus`.
7. **Mail:** set up the mailbox in Paperless via IMAP and add one mail rule per provider with sender and subject.
8. **Notifications:** set a long random topic name as `NTFY_TOPIC` and add it as ntfy target in Omnipacto and BillCollector.

## Updates

All images are pinned. Dependabot suggests new versions once a month. Merging only changes the repository: pull and run `docker compose --profile portale up -d --build --wait` to apply them. Run `bin/backup` before every update and check `bin/sync` manually afterwards. Tika stays on 3 and Gotenberg on 8 until Paperless supports newer versions.

## Limitations

- **Bank accounts:** payments are not reconciled.
- **Energy bills:** the patterns for instalment, consumption and period have not been tested with a real bill yet.
- **Portals:** there is only a recipe for klarmobil.
- **Deadlines:** Omnipacto only reminds you of contracts with a notice period.
- **Push notifications from Omnipacto** do not work because the address contains a port, hence ntfy.

## Tests

```bash
cd sync && python3 -m unittest
docker compose config -q
```

Both also run in GitHub Actions.

## License

[MIT](LICENSE) for the code in this repository. The services it uses have their own licenses, see the note on Omnipacto above.
