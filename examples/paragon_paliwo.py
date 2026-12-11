# Fragment projektu Jarvis – wersja pokazowa. Kod tylko do wglądu (patrz LICENSE).
"""Paragony ze stacji paliw: rozpoznanie stacji i linii z paliwem z tekstu po OCR (Tesseract).

Wersja pokazowa: samodzielna (bez parsers.py i bez obsługi faktur/NIP). W pełnej wersji wynik trafia do
tankowanie.py (pełne/częściowe, spalanie) i jako wydatek do Actual Budget.

detect_fuel(text) -> None albo {"station", "fuel_type", "liters", "price_l", "fuel_amount", "consistent", "diff"}
"""
import re

PL_MAP = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
STATION_RE = [  # po normalizacji; nazwy spoza parsers.SHOPS
    (r"\borlen\b", "Orlen"), (r"\bbp\b", "BP"), (r"\bshell\b", "Shell"), (r"circle\s*k\b", "Circle K"),
    (r"\bmoya\b", "Moya"), (r"\bamic\b", "Amic"), (r"\blotos\b", "Lotos"), (r"\bmol\b", "MOL"),
    (r"\bavia\b", "Avia"), (r"\bhuzar\b", "Huzar"),
    (r"\bauchan\b", "Auchan"), (r"leclerc", "Leclerc"), (r"carrefour", "Carrefour"),
]
PURE_STATIONS = {"Orlen", "BP", "Shell", "Circle K", "Moya", "Amic", "Lotos", "MOL", "Avia", "Huzar"}
FUEL_RE = re.compile(r"\bpb\s*-?\s*9[58]\b|\bon\b|\blpg\b|autogaz|benzyn|diesel|verva|v-?\s*power|efecta|\bmiles\b"
                     r"|\bbenz\b|\bpb\b|olej napedowy")
LITER_RE = re.compile(r"\d\s*(?:l|ltr|litr\w*)\b")
SKIP_RE = re.compile(r"\b[s5]u[mn]a\b|\bptu\b|\bvat\b|opodatk|\bkarta\b|\bgotowka\b|\breszta\b|\brazem\b|do\s*zap"
                     r"|\bnip\b|rabat|\bsprzedaz\b|platnosc|\bnetto\b|\bbrutto\b|\bwartosc\b|nr\s*sys|\bkasa\b")


def norm(s):
    return s.translate(PL_MAP).lower()


def fix_amounts(line):
    """„12 ,50” / „12, 50” / „12 . 50” -> „12,50”."""
    return re.sub(r"(\d)\s*([.,])\s+(\d{2})(?!\d)|(\d)\s+([.,])\s*(\d{2})(?!\d)",
                  lambda m: (m.group(1) or m.group(4)) + (m.group(2) or m.group(5)) + (m.group(3) or m.group(6)),
                  line)
def fix_ocr(line):
    """Błędy OCR w liczbach: O/o -> 0, l/I/| -> 1 (między cyframi albo przed nimi), „12 ,50” -> „12,50”."""
    s = line
    for _ in range(2):
        s = re.sub(r"(?<=[\d.,])[Oo](?=[\d.,\s]|$)|(?<=\s)[Oo](?=[\d.,]\d)|^[Oo](?=[\d.,]\d)", "0", s)
        s = re.sub(r"(?<=[\d.,])[lI|](?=\d)|(?<![\w])[lI|](?=\d)", "1", s)
    s = fix_amounts(s)
    s = re.sub(r"(?<![\d.,])(\d{1,2}) (\d{3}[.,]\d{2})(?!\d)", r"\1\2", s)  # 1 104,00 -> 1104,00
    return s


NUM_RE = re.compile(r"(?<![\d.,])(\d{1,5}(?:[.,]\d{1,3})?)(?![\d])")


def numbers(line):
    return [float(x.replace(",", ".")) for x in NUM_RE.findall(fix_ocr(line))]


def station(text):
    n = norm(text)
    for pat, name in STATION_RE:
        if re.search(pat, n):
            return name
    return None


def fuel_type(s):
    n = norm(s)
    prem = next((nm for pat, nm in ((r"verva", "Verva"), (r"v-?\s*p[o0]wer", "V-Power"), (r"efecta", "Efecta"),
                                     (r"\bmiles\b", "Miles")) if re.search(pat, n)), None)
    if re.search(r"\blpg\b|autogaz", n):
        base = "LPG"
    elif re.search(r"\bon\b|diesel|olej napedowy", n):
        base = "ON"
    elif re.search(r"9\s*8", n):
        base = "PB98"
    else:
        base = "PB95"
    return f"{base} {prem}" if prem else base


def _triplet(nums, prefer_x=None):
    """(litry, cena/l, kwota) z liczb linii: najpierw spójna trójka L×P≈A (±1 zł)."""
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            L, Pr = nums[i], nums[j]
            if not (0.5 <= L <= 150 and 2.5 <= Pr <= 15):
                continue
            for k in range(j + 1, len(nums)):
                if abs(L * Pr - nums[k]) <= 1:
                    return L, Pr, nums[k], True
    return None


def _fuel_line(lines):
    """-> (indeks, litry, cena, kwota, spójne, rodzaj) albo None."""
    for i, line in enumerate(lines):
        n = norm(fix_ocr(line))
        prev = norm(lines[i - 1]) if i else ""
        has_kw = bool(FUEL_RE.search(n)) or (bool(FUEL_RE.search(prev)) and not SKIP_RE.search(prev))
        has_l = bool(LITER_RE.search(n))
        if not (has_kw or has_l) or SKIP_RE.search(n):
            continue
        nums = numbers(line)
        t = _triplet(nums)
        if t is None:
            m = re.search(r"(\d+(?:[.,]\d{1,3})?)\s*(?:l|ltr)?\s*[x*×]\s*(\d+[.,]\d{2,3})", fix_ocr(line), re.I)
            if not m:
                continue
            L, Pr = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
            tail = numbers(fix_ocr(line)[m.end():])
            A = tail[-1] if tail else round(L * Pr, 2)
            if not (0.5 <= L <= 150):
                continue
            t = (L, Pr, A, abs(L * Pr - A) <= 1)
        L, Pr, A, ok = t
        if ok:  # faktura: kwota brutto obok netto (×1,23)
            gross = next((x for x in nums if abs(x - A * 1.23) <= 1 and x > A), None)
            if gross:
                Pr, A = round(gross / L, 3), gross
        kind_src = line if FUEL_RE.search(n) else (lines[i - 1] if i else line)
        return i, L, round(Pr, 3), round(A, 2), ok, fuel_type(kind_src)
    return None


def detect_fuel(text):
    """Stacja + linia paliwa z tekstu paragonu. None, gdy to nie paragon ze stacji albo nie ma linii paliwa."""
    lines = [l for l in (text or "").splitlines() if l.strip()]
    fl = _fuel_line(lines)
    if not fl:
        return None
    _, liters, price, amount, ok, kind = fl
    return {"station": station(text) or "Stacja", "fuel_type": kind, "liters": liters, "price_l": price,
            "fuel_amount": amount, "consistent": ok, "diff": round(liters * price - amount, 2)}


def pl(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def headline(info):
    """„⛽ Orlen · PB95: 17,8 l × 5,84 = 104,00 zł”"""
    return (f"⛽ {info['station']} · {info['fuel_type']}: {pl(info['liters'], 1)} l × {pl(info['price_l'])}"
            f" = {pl(info['fuel_amount'])} zł")
