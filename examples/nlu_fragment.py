# Fragment projektu Jarvis – wersja pokazowa. Kod tylko do wglądu (patrz LICENSE).
"""Rozumienie zwykłych zdań po polsku bez LLM: reguły + słowa-klucze. Fragment: wydatki i tankowanie.

Pełna wersja rozpoznaje też przypomnienia, wydarzenia z datą i godziną, pytania („gdzie auto?”), listę zakupów,
fiszki itd. Wielkość liter i polskie znaki nie mają znaczenia; opisy zostają tak, jak je napisano.

  parse("wydałem 25 zł na kebaba") -> {"intent": "expense", "amount": 25.0, "desc": "kebaba"}
  parse("zatankowałem 40 l za 230 zł do pełna") -> {"intent": "fuel", "liters": 40.0, "amount": 230.0, ...}
"""
import re

import tankowanie

ACCENTS = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
PUNCT = ",!?;\"'„”«»()"


def norm(s):
    return s.lower().translate(ACCENTS)


def tokenize(text):
    """-> (oryginalne tokeny, znormalizowane). Myślnik między liczbami sklejamy: '15 - 17' -> '15-17'."""
    text = re.sub(r"(\d)\s*[-–]\s*(\d)", r"\1-\2", text.strip())
    orig = [t.strip(PUNCT) for t in text.split()]
    orig = [t for t in orig if t]
    normed = [norm(t).rstrip(".") for t in orig]
    return orig, normed


STOP_EDGE = {"na", "za", "w", "we", "o", "mi", "zl", "pln", "zlotych", "zloty", "ze", "zeby", "zebym", "aby",
             "abym", "do", "i", "-", "mam", "jest"}
AMOUNT_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)(?:zl|pln)?")
CURRENCY = {"zl", "pln", "zlotych", "zloty", "zlote", "zeta", "ziko"}


def _date(tok, _today=None):
    """Uproszczone: czy token wygląda jak data „12.12” / „12.12.2026” (wtedy to nie kwota)."""
    return re.fullmatch(r"\d{1,2}\.\d{1,2}(?:\.\d{2,4})?", tok) is not None


def leftover(orig, used, skip=()):
    words = [o for k, o in enumerate(orig) if k not in used and k not in skip]
    while words and norm(words[0]).strip(".:") in STOP_EDGE:
        words.pop(0)
    while words and norm(words[-1]).strip(".:") in STOP_EDGE:
        words.pop()
    return " ".join(words).strip(" .:-")


def _amount(tok):
    m = AMOUNT_RE.fullmatch(tok)
    if not m:
        return None
    v = round(float(m.group(1).replace(",", ".")), 2)
    return v if v > 0 else None


EXPENSE_TRIG = ("wydal", "zaplacil", "kupil", "wydatek", "zaplata", "zaplacone")


def parse_expense(orig, n, need_trigger=True):
    trig = {k for k, t in enumerate(n) if t.startswith(EXPENSE_TRIG)}
    if need_trigger and not trig:
        return None
    amounts = [k for k, t in enumerate(n) if _amount(t) is not None and not _date(t)
               or (_amount(t) is not None and "," in t)]
    if len(amounts) > 1 and need_trigger:  # „kupiłem 2 piwa za 9,98”: kwota = po „za” / przed „zł”
        marked = [k for k in amounts if (k and n[k - 1] == "za") or (k + 1 < len(n) and n[k + 1] in CURRENCY)
                  or n[k].endswith(("zl", "pln"))]
        amounts = marked if len(marked) == 1 else amounts
    if len(amounts) != 1:
        return None
    k = amounts[0]
    if not need_trigger and k not in (0, len(n) - 1) and not (k == len(n) - 2 and n[-1] in CURRENCY):
        return None
    skip = trig | {k} | {j for j, t in enumerate(n) if t in CURRENCY}
    desc = leftover(orig, skip)
    if not need_trigger and (not desc or not re.search(r"[^\W\d_]", desc)):
        return None
    return {"intent": "expense", "amount": _amount(n[k]), "desc": desc or "Wydatek"}


def parse_fuel(orig, n):
    return tankowanie.parse(orig, n)  # pełne/częściowe, licznik, cena/l


def parse(text):
    """-> dict z "intent" ("expense" | "fuel") albo None."""
    orig, n = tokenize(text or "")
    if not n:
        return None
    if any(t.startswith(("tank", "zatank")) for t in n):
        return parse_fuel(orig, n)
    return parse_expense(orig, n, need_trigger=True) or parse_expense(orig, n, need_trigger=False)
