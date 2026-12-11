# Fragment projektu Jarvis – wersja pokazowa. Dane fikcyjne.
"""NLU bez LLM (wydatki, tankowanie) i odczyt paragonu ze stacji po OCR."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import nlu_fragment as N  # noqa: E402
import paragon_paliwo as PP  # noqa: E402
import tankowanie as TK  # noqa: E402


@pytest.mark.parametrize("text,amount,desc", [
    ("wydałem 25 zł na kebaba", 25.0, "kebaba"),
    ("Kupiłem 2 piwa za 9,98", 9.98, "2 piwa"),
    ("pizza 32", 32.0, "pizza"),
])
def test_expense(text, amount, desc):
    assert N.parse(text) == {"intent": "expense", "amount": amount, "desc": desc}


def test_not_an_expense():
    assert N.parse("spotkanie 12.12") is None


def test_fuel_full_tank():
    r = N.parse("zatankowałem 40 l za 230 zł do pełna Orlen")
    assert (r["intent"], r["liters"], r["amount"], r["pelne"], r["station"]) == ("fuel", 40.0, 230.0, True, "Orlen")


def test_fuel_partial_amount_only():
    r = N.parse("tankowanie 100")
    assert r["amount"] == 100.0 and r["liters"] is None and r["pelne"] is False


RECEIPT = """STACJA PALIW PRZYKLADOWA
ORLEN
PARAGON FISKALNY
PB95 VERVA
17,80 l x 6,49 115,52
SUMA PLN 115,52"""


def test_receipt_fuel_line():
    info = PP.detect_fuel(RECEIPT)
    assert info["station"] == "Orlen" and info["fuel_type"] == "PB95 Verva"
    assert (info["liters"], info["price_l"], info["fuel_amount"], info["consistent"]) == (17.8, 6.49, 115.52, True)


def test_receipt_ocr_errors():
    """OCR myli O/0 i l/1 w liczbach – fix_ocr to prostuje."""
    info = PP.detect_fuel(RECEIPT.replace("17,80", "l7,8O"))
    assert info["liters"] == 17.8


def test_not_a_station():
    assert PP.detect_fuel("SKLEP SPOŻYWCZY\nchleb 4,50\nSUMA 4,50") is None


def test_full_tank_text():
    assert TK.is_full_text("Do pełna!") and not TK.is_full_text("za 50 zł")
