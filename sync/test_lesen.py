import unittest
from lesen import enthaelt_nummer, lesen
from sync import eintragen, zuordnen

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

if __name__ == "__main__":
    unittest.main()
