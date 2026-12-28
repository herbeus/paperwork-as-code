"""Liest Rechnungsdaten aus OCR-Text. Lieber nichts als etwas Falsches."""
import re
from datetime import date

GELD = r"(-?\d{1,3}(?:\.\d{3})+,\d{2}|-?\d+,\d{2})"
DATUM = r"(\d{1,2}\.\d{1,2}\.\d{4})"


def cent(s):
    return int(s.replace(".", "").replace(",", ""))


def tag(s):
    t, m, j = map(int, s.split("."))
    try:
        return date(j, m, t).isoformat()
    except ValueError:
        return None


def _einer(muster, text, wandeln):
    """Wert nur, wenn alle Fundstellen übereinstimmen. Mehrere Muster zählen zusammen."""
    muster = [muster] if isinstance(muster, str) else muster
    werte = {wandeln(m) for x in muster for m in re.findall(x, text, re.I)} - {None}
    return werte.pop() if len(werte) == 1 else None


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def enthaelt_nummer(text, nummer):
    """Nummer mit beliebigen Trennzeichen, aber nicht als Teil einer längeren."""
    z = norm(nummer)
    if len(z) < 5:
        return False
    return re.search(r"(?<![A-Z0-9])" + r"[\s./-]*".join(z) + r"(?![A-Z0-9])", text.upper()) is not None


def usd_quittung(text):
    """Betrag in Cent einer bezahlten Quittung in US-Dollar, z. B. "Total $4.00 USD". Sonst None."""
    if not re.search(r"\bTransaction ID\b", text):
        return None
    return _einer(r"(?<![^\n])Total:? \$ ?(\d{1,3}(?:,\d{3})+\.\d{2}|\d+\.\d{2}) USD", re.sub(r"[ \t\u00a0]+", " ", text),
                  lambda s: int(re.sub(r"\D", "", s)))


MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def lohn(text):
    """Lohnabrechnung im DATEV-Aufbau: Monat und Auszahlung in Cent. None, wenn es keine ist."""
    t = re.sub(r"[ \t\u00a0]+", " ", text)
    monate = set(re.findall(r"Abrechnung der Brutto/Netto-Bezüge für (" + "|".join(MONATE) + r") (\d{4})", t))
    if not monate:
        return None
    m, j = monate.pop() if len(monate) == 1 else (None, None)
    # Nach einem Vorschuss ("Bereits bezahlt") ist die Auszahlung nur ein Teil des Monats.
    teil = re.search(r"Bereits bezahlt", t, re.I)
    return {"monat": m and f"{j}-{MONATE.index(m) + 1:02d}-01",
            "auszahlung": None if teil else _einer(r"Auszahlungsbetrag\s*\n\s*Konto [^\n]*? " + GELD + r"(?= *(?:\n|$))", t, cent)}


def lesen(text):
    t = re.sub(r"[ \t\u00a0]+", " ", text)
    w = r"[^\d\n-]{0,40}"
    zeitraum = re.findall(
        r"(?:Zeitraum|Abrechnungszeitraum|Lieferzeitraum)[^\d\n]{0,20}" + DATUM + r"\s*(?:bis|-|–)\s*" + DATUM, t, re.I)
    zeitraum = {(tag(a), tag(b)) for a, b in zeitraum}
    zeitraum = zeitraum.pop() if len(zeitraum) == 1 else (None, None)
    abschlag = re.findall(
        r"(?:neuer|künftiger|monatlicher) Abschlag[^\d\n]{0,25}(?:ab|zum)(?: dem)? " + DATUM + w + GELD, t, re.I)
    abschlag = {(tag(a), cent(b)) for a, b in abschlag}
    kwh = _einer(r"(?:Gesamtverbrauch|Verbrauch)[^\d\n]{0,25}(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)? ?kWh", t,
                 lambda s: int(s.replace(".", "")))
    usd = usd_quittung(t)
    d = {
        "ist_rechnung": usd is not None or re.search(r"rechnung|\binvoice\b", t, re.I) is not None,
        "rechnungsnummer": _einer([r"Rechnungs(?:nummer|-?Nr\.?)\s*:?\s*((?=[A-Z/-]*\d)[A-Z0-9][A-Z0-9/-]{3,})",
                                   r"(?:Belegnummer|Invoice number) ?:? ?((?=[A-Z/-]*\d)[A-Z0-9][A-Z0-9/-]{3,})",
                                   r"Vodafone-Rechnung (\d{8,})"], t, str.upper),
        "datum": _einer([r"(?:Rechnungsdatum|Datum der Rechnung)[^\d\n]{0,10}" + DATUM, r"Ihre Rechnung vom\s+" + DATUM,
                         r"(?<![^\n])(?:Datum:|Date) ?" + DATUM], t, tag),
        # Nettobeträge zählen nicht: "Rechnungsbetrag netto 22,67" neben "Rechnungsbetrag gesamt 26,98".
        "betrag": _einer([r"(?<!netto)(?<!netto[ -])(?:Rechnungsbetrag|Gesamtbetrag|Bruttobetrag|Gesamt-Brutto|Zu zahlender Betrag"
                          r"|Invoice amount)(?![^\d\n]{0,40}netto)" + w + GELD,
                          r"(?:Ihr Rechnungsbetrag ist:|Zu zahlender Rechnungsbetrag)\s*" + GELD], t, cent),
        "abschlaege": _einer(r"(?:geleistete|gezahlte|abzüglich) (?:Abschläge|Abschlagszahlungen)" + w + GELD, t,
                             lambda s: abs(cent(s))),
        "von": zeitraum[0], "bis": zeitraum[1], "kwh": kwh,
        "abschlag": abschlag.pop() if len(abschlag) == 1 else None,
        "waehrung": "EUR",
    }
    if d["betrag"] is None and usd is not None:
        d.update(betrag=usd, waehrung="USD")
    return d
