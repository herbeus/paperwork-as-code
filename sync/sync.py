#!/usr/bin/env python3
"""Paperless -> Omnipacto. Nur Standardbibliothek.

Regel: Eindeutiges wird eingetragen, alles andere bekommt in Paperless den Tag
"Prüfen". Mehrfache Läufe ändern nichts.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lesen import enthaelt_nummer, lesen, lohn, norm

WURZEL = Path(__file__).resolve().parent.parent
FERTIG, PRUEFEN, OHNE = "Omnipacto", "Prüfen", "Ohne Vertrag"
FELDER = {"Rechnungsnummer": "string", "Rechnungsbetrag": "monetary"}


class Api:
    def __init__(self, basis, kopf):
        self.basis, self.kopf = basis.rstrip("/"), kopf

    def __call__(self, art, pfad, daten=None, erlaubt=()):
        q = urllib.request.Request(self.basis + pfad, json.dumps(daten).encode() if daten is not None else None,
                                   {**self.kopf, "content-type": "application/json"}, method=art)
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                t = r.read()
                return json.loads(t) if t else None
        except urllib.error.HTTPError as e:
            if e.code in erlaubt:
                return None
            t = e.read()[:200].decode(errors="replace")
            if "terms_not_accepted" in t:
                t = "Einmal als Sync-Benutzer in Omnipacto anmelden und die Bedingungen annehmen (auch nach Updates möglich)"
            raise RuntimeError(f"{art} {pfad}: {e.code} {t}") from None


def umgebung():
    e = dict(os.environ)
    p = WURZEL / ".env"
    if p.exists():
        for z in p.read_text().splitlines():
            if "=" in z and not z.startswith("#"):
                k, v = z.split("=", 1)
                e.setdefault(k, v)
    return e


class Paperless(Api):
    def alle(self, pfad):
        while pfad:
            s = self("GET", pfad)
            yield from s["results"]
            n = s.get("next")
            pfad = n and "/api/" + n.split("/api/", 1)[1]

    def anlegen(self, art, name, **mehr):
        for x in self.alle(f"/api/{art}/?page_size=100"):
            if x["name"] == name:
                return x["id"]
        return self("POST", f"/api/{art}/", {"name": name, **mehr})["id"]


def zuordnen(text, vertraege, nummern):
    """Verträge, zu denen die Rechnung sicher gehört. nummern: Vertrags-ID -> [(Nummer, Art)].

    Teilen sich alle Treffer eine Kundennummer, ist es eine Sammelrechnung: Dann zählen
    die Verträge, deren eigene Nummer im Text steht. Alles andere bleibt unklar ([])."""
    da = {v["id"]: [(n, art) for n, art in nummern[v["id"]] if enthaelt_nummer(text, n)] for v in vertraege}
    treffer = [v for v in vertraege if da[v["id"]]]
    if len(treffer) < 2:
        return treffer
    kunde = set.intersection(*({norm(n) for n, art in da[v["id"]] if art == "customer"} for v in treffer))
    return [v for v in treffer if any(art != "customer" for _, art in da[v["id"]])] if kunde else []


def eintragen(omni, H, vertraege, dok, r, heute_titel):
    """Schreibt Beleg, Abschlag und Abrechnung. Rückgabe: erledigte Schritte."""
    ref = omni("POST", f"{H}/documents", {"source": "paperless", "external_id": str(dok["id"]),
                                         "title": heute_titel, "document_date": r["datum"] or dok["created"][:10]})
    for v in vertraege:
        omni("POST", f"{H}/contracts/{v['id']}/documents", {"document_ref_id": ref["id"], "role": "invoice"}, erlaubt=(409,))
    schritte = ["Beleg"]
    if len(vertraege) > 1:  # Beträge einer Sammelrechnung lassen sich nicht aufteilen
        return schritte
    V = f"{H}/contracts/{vertraege[0]['id']}"
    if r["abschlag"] and r["abschlag"][0]:
        ab, betrag = r["abschlag"]
        omni("POST", f"{V}/price-terms", {"valid_from": ab, "amount_cents": betrag, "interval": "monthly",
                                         "document_ref_id": ref["id"]})
        schritte.append(f"Abschlag {betrag/100:.2f} ab {ab}")
    if r["von"] and r["bis"] and r["betrag"] and r["kwh"]:
        omni("POST", f"{V}/verbrauchsabrechnungen",
             {"zeitraum_von": r["von"], "zeitraum_bis": r["bis"], "rechnungsdatum": r["datum"],
              "betrag_cents": r["betrag"], "abschlaege_cents": r["abschlaege"], "verbrauch_kwh": r["kwh"],
              "document_ref_id": ref["id"]}, erlaubt=(409,))
        schritte.append("Abrechnung")
    return schritte


def folgemonat(tag):
    j, m = int(tag[:4]), int(tag[5:7])
    return f"{j + m // 12}-{m % 12 + 1:02d}-01"


def lohn_eintragen(omni, H, vertrag, dok, a):
    """Hängt die Lohnabrechnung an und trägt die Auszahlung für ihren Monat ein.

    Der letzte Betrag im Vertrag ist der Platzhalter für den nächsten Monat, der Schnitt der
    letzten zwölf. Passt der Monat nicht dazu, bleibt es unklar. Rückgabe: (erledigt, Grund)."""
    V = f"{H}/contracts/{vertrag}"
    v = omni("GET", V)
    betraege = sorted(v["price_terms"], key=lambda p: p["valid_from"])
    if not a["monat"] or not a["auszahlung"]:
        return None, "Monat oder Auszahlung nicht eindeutig"
    if not betraege or betraege[-1]["valid_from"] != a["monat"]:
        return None, "Monat passt nicht zum nächsten offenen Monat"
    platz, letzte = betraege[-1], [p["amount_cents"] for p in betraege[:-1]][-11:] + [a["auszahlung"]]
    ref = omni("POST", f"{H}/documents", {"source": "paperless", "external_id": str(dok["id"]),
                                         "title": dok["title"], "document_date": dok["created"][:10]})
    omni("POST", f"{V}/documents", {"document_ref_id": ref["id"], "role": "other", "role_label": "Lohnabrechnung"}, erlaubt=(409,))
    neu = {k: platz.get(k) for k in ("valid_until", "currency", "interval", "note", "notice_date")}
    weiter = folgemonat(a["monat"])
    if v.get("end_date") and weiter > v["end_date"]:
        omni("PUT", f"{V}/price-terms/{platz['id']}", {**neu, "valid_from": a["monat"], "amount_cents": a["auszahlung"]})
        return "Lohnabrechnung, letzter Monat", None
    omni("PUT", f"{V}/price-terms/{platz['id']}", {**neu, "valid_from": weiter, "amount_cents": round(sum(letzte) / len(letzte))})
    omni("POST", f"{V}/price-terms", {"valid_from": a["monat"], "amount_cents": a["auszahlung"], "interval": "monthly",
                                     "document_ref_id": ref["id"]})
    return f"Lohnabrechnung {a['monat'][:7]}", None


def lauf(e):
    regeln = json.loads((WURZEL / "sync/regeln.json").read_text())
    pl = Paperless(e["PAPERLESS_API"] if "PAPERLESS_API" in e else "http://localhost:8010",
                   {"authorization": "Token " + e["PAPERLESS_TOKEN"], "accept": "application/json; version=9"})
    omni = Api(e["OMNI_URL"] + "/api/v1", {})
    s = omni("POST", "/auth/login", {"email": e["OMNI_USER"], "password": e["OMNI_PASSWORD"]})
    omni.kopf = {"authorization": "Bearer " + s["access_token"]}
    haushalte = [t["id"] for t in omni("GET", "/tenants")]
    if len(haushalte) != 1:
        raise RuntimeError("Der Sync-Benutzer muss genau einem Haushalt angehören")
    H = "/tenants/" + haushalte[0]
    vertraege = omni("GET", f"{H}/contracts")
    nummern = {v["id"]: [(n["number"], n.get("kind")) for n in omni("GET", f"{H}/contracts/{v['id']}").get("numbers", [])]
               for v in vertraege}

    tags = {n: pl.anlegen("tags", n) for n in (FERTIG, PRUEFEN, OHNE)}
    felder = {n: pl.anlegen("custom_fields", n, data_type=t) for n, t in FELDER.items()}
    zahl = {"zugeordnet": 0, "prüfen": 0}

    def setzen(dok, neu_tag=None, weg_tag=None, werte=None):
        t = [x for x in dok["tags"] if x != weg_tag]
        if neu_tag and neu_tag not in t:
            t.append(neu_tag)
        f = {x["field"]: x["value"] for x in dok["custom_fields"]}
        f.update({felder[k]: v for k, v in (werte or {}).items() if v is not None})
        neu = pl("PATCH", f"/api/documents/{dok['id']}/",
                 {"tags": t, "custom_fields": [{"field": k, "value": v} for k, v in f.items()]})
        dok.update(tags=neu["tags"], custom_fields=neu["custom_fields"])

    # Neu: alles ohne Status. "Prüfen" bleibt liegen, bis der Tag von Hand entfernt wird.
    # "Ohne Vertrag" sind Einzelkäufe und Altes, die nur archiviert werden.
    offen = list(pl.alle("/api/documents/?" + urllib.parse.urlencode(
        {"tags__id__none": ",".join(str(t) for t in tags.values()), "page_size": 100})))
    for dok in offen:
        text = dok.get("content") or ""
        a, regel = lohn(text), regeln.get("lohn")
        if a and regel and norm(regel["arbeitgeber"]) in norm(text):
            was, grund = lohn_eintragen(omni, H, regel["vertrag"], dok, a)
            setzen(dok, tags[FERTIG if was else PRUEFEN])
            zahl["zugeordnet" if was else "prüfen"] += 1
            print(f"{'OK     ' if was else 'PRÜFEN '} #{dok['id']} {dok['title']}: {was or grund}")
            continue
        r = lesen(text)
        fest = regeln["zuordnung"].get(str(dok["id"]))
        treffer = [v for v in vertraege if v["id"] == fest] if fest else \
                  zuordnen(text, vertraege, nummern)
        if not r["ist_rechnung"]:
            continue
        if not treffer or r["betrag"] is None:
            grund = "kein eindeutiger Vertrag" if not treffer else "Betrag nicht eindeutig"
            setzen(dok, tags[PRUEFEN])
            zahl["prüfen"] += 1
            print(f"PRÜFEN  #{dok['id']} {dok['title']}: {grund}")
            continue
        was = eintragen(omni, H, treffer, dok, r, dok["title"])
        setzen(dok, tags[FERTIG], werte={"Rechnungsnummer": r["rechnungsnummer"],
                                       "Rechnungsbetrag": f"{r['waehrung']}{r['betrag']/100:.2f}"})
        zahl["zugeordnet"] += 1
        print(f"OK      #{dok['id']} {dok['title']} -> {' + '.join(v['title'] for v in treffer)}: {', '.join(was)}")

    return zahl


def melden(url, ok):
    if url:
        try:
            urllib.request.urlopen(url + ("" if ok else "/fail"), timeout=10)
        except OSError:
            pass


if __name__ == "__main__":
    e = umgebung()
    try:
        z = lauf(e)
        print(", ".join(f"{k}: {v}" for k, v in z.items()))
        melden(e.get("HC_SYNC"), True)
    except Exception as x:
        print(f"FEHLER  {x}", file=sys.stderr)
        melden(e.get("HC_SYNC"), False)
        if sys.platform == "darwin":
            import subprocess
            subprocess.run(["osascript", "-e", 'display notification "Sync fehlgeschlagen, siehe logs" with title "paperwork-as-code"'])
        sys.exit(1)
