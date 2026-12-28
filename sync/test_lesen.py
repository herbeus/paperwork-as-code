import unittest
from lesen import enthaelt_nummer, lesen, lohn
from sync import eintragen, folgemonat, lohn_eintragen, zuordnen

T = """Musterstrom GmbH Stromrechnung
Vertragsnummer: V-TEST-001
Rechnungsnummer: R-2026-77
Rechnungsdatum: 15.12.2026
Zeitraum: 01.01.2026 bis 30.11.2026
Verbrauch: 2.400 kWh
Rechnungsbetrag: 1.912,40 EUR
geleistete Abschläge: 880,00 EUR
Neuer Abschlag ab 01.01.2027: 95,00 EUR monatlich"""


class Lesen(unittest.TestCase):
    def test_alles(self):
        r = lesen(T)
        self.assertEqual((r["betrag"], r["kwh"], r["abschlaege"], r["datum"]), (191240, 2400, 88000, "2026-12-15"))
        self.assertEqual((r["von"], r["bis"], r["abschlag"]), ("2026-01-01", "2026-11-30", ("2027-01-01", 9500)))
        self.assertEqual(r["rechnungsnummer"], "R-2026-77")

    def test_widerspruch_ergibt_nichts(self):
        self.assertIsNone(lesen(T + "\nGesamtbetrag: 5,00 EUR")["betrag"])

    def test_netto_zaehlt_nicht(self):
        # Aufbau wie bei klarmobil, Zahlen erfunden.
        k = "Rechnungsnr.: F00000000001\nRechnungsbetrag netto 10,00 €\nUSt.-Betrag (19%) 1,90 €\n"
        self.assertEqual(lesen(k + "Rechnungsbetrag gesamt 11,90 €")["betrag"], 1190)
        self.assertIsNone(lesen(k)["betrag"])
        self.assertIsNone(lesen("Netto-Rechnungsbetrag 10,00 €")["betrag"])
        self.assertIsNone(lesen(k + "Rechnungsbetrag gesamt 11,90 €\nGesamtbetrag 12,00 €")["betrag"])

    def test_andere_anbieter(self):
        # Aufbau wie bei Vodafone, INWX und netcup, Zahlen erfunden.
        def kurz(t):
            r = lesen(t)
            return r["ist_rechnung"], r["betrag"], r["datum"], r["rechnungsnummer"]
        v = ("Rechnungsnummer Kundennummer Seite\nIhre Vodafone-Rechnung 100000000001 200000001 1 von 3\n100000000001\n"
             "Rechnungsnummer:\n\nVodafone Kundenservice hier\nIhr Rechnungsbetrag ist:\n\n\n20,00 €\nTarif M Seite 2 19,99 €\n"
             "Ihre Rechnung vom\n18.12.2026 0000\nIhren Rechnungsbetrag buchen wir am 30.12.2026\nZu zahlender Rechnungsbetrag\n")
        self.assertEqual(kurz(v + "20,00 €"), (True, 2000, "2026-12-18", "100000000001"))
        self.assertIsNone(kurz(v + "21,00 €")[1])
        self.assertEqual(kurz("Ihre Rechnung\nBelegnummer: 2000000001\nDatum: 30.09.2026\nGesamt-Brutto: 11,90 €\nGesamt ohne MwSt.: 10,00 €"),
                         (True, 1190, "2026-09-30", "2000000001"))
        self.assertEqual(kurz("Date 22.09.2026\nInvoice number nc-1000001\nSubtotal -10,00 EUR\nInvoice amount -11,90 EUR"),
                         (True, -1190, "2026-09-22", "NC-1000001"))

    def test_nummer(self):
        self.assertTrue(enthaelt_nummer("Kunde 123 456 789.", "123456789"))
        self.assertFalse(enthaelt_nummer("Kunde 9123456789", "123456789"))
        self.assertFalse(enthaelt_nummer("Haus 12", "12"))

    def test_sammelrechnung(self):
        a, b, c = ({"id": x} for x in "abc")
        n = {"a": [("11111111", "policy"), ("9000000001", "customer")], "b": [("22222222", "policy"), ("9000000001", "customer")],
             "c": [("9000000002", "customer")]}
        z = lambda t: [v["id"] for v in zuordnen(t, [a, b, c], n)]
        self.assertEqual(z("Kunde 9000000001 Vertrag 11111111 Vertrag 22222222"), ["a", "b"])
        self.assertEqual(z("Kunde 9000000001 Vertrag 22222222"), ["b"])
        self.assertEqual(z("Kunde 9000000001"), [])               # welcher der beiden, ist offen
        self.assertEqual(z("Vertrag 11111111 Vertrag 22222222"), [])  # keine gemeinsame Kundennummer im Text
        self.assertEqual(z("Kunde 9000000001 und 9000000002 Vertrag 11111111"), [])
        self.assertEqual((z("Kunde 9000000002"), z("nichts")), (["c"], []))

    def test_sammelrechnung_nur_beleg(self):
        rufe = []
        omni = lambda art, pfad, daten=None, erlaubt=(): rufe.append(pfad) or {"id": "d"}
        r = {**lesen(T)}
        dok = {"id": 1, "created": "2026-12-15"}
        self.assertEqual(eintragen(omni, "/h", [{"id": "a"}, {"id": "b"}], dok, r, "x"), ["Beleg"])
        self.assertEqual(rufe, ["/h/documents", "/h/contracts/a/documents", "/h/contracts/b/documents"])
        self.assertEqual(len(eintragen(omni, "/h", [{"id": "a"}], dok, r, "x")), 3)

    # Aufbau wie bei DATEV, Zahlen erfunden. Die erste Seite kann leer sein.
    LOHN = ("Abrechnung der Brutto/Netto-Bezüge für Dezember 2026 18.01.2027 Blatt: 1\nAuszahlungsbetrag\nKonto\n"
            "Abrechnung der Brutto/Netto-Bezüge für Dezember 2026 18.01.2027 Blatt: 1\nVerdienstbescheinigung 1.500,00\n"
            "Bank Musterbank Gesamtkosten Auszahlungsbetrag\nKonto DE00 0000 0000 0000 0000 00 1.00000 2.00000 1.300,00\n")

    def test_lohn(self):
        self.assertEqual(lohn(self.LOHN), {"monat": "2026-12-01", "auszahlung": 130000})
        self.assertIsNone(lohn(T))
        self.assertIsNone(lohn(self.LOHN + "9001 Bereits bezahlt 100,00-")["auszahlung"])
        self.assertIsNone(lohn(self.LOHN + self.LOHN.replace("1.300,00", "1.400,00"))["auszahlung"])
        self.assertIsNone(lohn(self.LOHN + self.LOHN.replace("Dezember", "November"))["monat"])

    def test_lohn_eintragen(self):
        def probe(monat, ende=None):
            rufe = []
            v = {"end_date": ende, "price_terms": [{"id": 2, "valid_from": "2026-12-01", "amount_cents": 999, "interval": "monthly"},
                                                   {"id": 1, "valid_from": "2026-11-01", "amount_cents": 1000, "interval": "monthly"}]}
            omni = lambda art, pfad, daten=None, erlaubt=(): v if art == "GET" else rufe.append((art, pfad, daten)) or {"id": "d"}
            was, grund = lohn_eintragen(omni, "/h", "a", {"id": 1, "title": "x", "created": "2027-01-18"}, {"monat": monat, "auszahlung": 2000})
            return was, grund, [(a, d["valid_from"], d["amount_cents"]) for a, p, d in rufe if "price-terms" in p]
        self.assertEqual(probe("2026-12-01")[2], [("PUT", "2027-01-01", 1500), ("POST", "2026-12-01", 2000)])
        self.assertEqual(probe("2026-12-01", "2026-12-31")[2], [("PUT", "2026-12-01", 2000)])
        for falsch in ("2026-11-01", "2027-01-01", None):
            was, grund, rufe = probe(falsch)
            self.assertEqual((was, rufe), (None, []))
            self.assertTrue(grund)
        self.assertEqual([folgemonat(x) for x in ("2026-11-01", "2026-12-01")], ["2026-12-01", "2027-01-01"])

class UsdQuittung(unittest.TestCase):
    TEXT = "Thanks for your purchase!\nTransaction ID ABC123\n$1,204.00 USD\nPlan - month\nTotal $1,204.00 USD*\n"

    def test_betrag_in_dollar(self):
        r = lesen(self.TEXT)
        self.assertEqual((r["ist_rechnung"], r["betrag"], r["waehrung"]), (True, 120400, "USD"))

    def test_ohne_zahlung_oder_eindeutigen_betrag(self):
        for t in (self.TEXT.replace("Transaction ID", "Offer"), self.TEXT + "Total $5.00 USD\n"):
            r = lesen(t)
            self.assertEqual((r["ist_rechnung"], r["betrag"], r["waehrung"]), (False, None, "EUR"))


if __name__ == "__main__":
    unittest.main()
