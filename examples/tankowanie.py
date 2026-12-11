# Fragment projektu Jarvis – wersja pokazowa. Kod tylko do wglądu (patrz LICENSE).
"""Tankowania: parsowanie zdań, migracja wpisów, spalanie metodą pełny→pełny, teksty odpowiedzi.

Wpis w tankowania.json:
  {"ts", "liters" (float albo None = pominięte), "amount", "station", "km" (Traccar od poprzedniego wpisu),
   "pelne": bool, "licznik": int|None, "szac": bool (litry wyliczone z ceny/l), "cena_l": float|None}
Spalanie liczymy tylko dla pełnego tankowania: suma litrów od poprzedniego pełnego (bez niego, z bieżącym)
÷ km między pełnymi (licznik, a gdy go brak — suma km z Traccara). Częściowe nie zamykają okresu.
Koszty (Actual, koszt/km) liczą wszystkie wpisy.
"""
import re

ACCENTS = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
CURRENCY = {"zl", "pln", "zlotych", "zloty", "zlote", "zeta", "ziko"}
FULL_RE = re.compile(r"\bdo pelna\b|\bfull\b|\bpelny bak\b|\bpelen bak\b|\bdo korka\b")
FULL_WORDS = {"do", "pelna", "full", "pelny", "pelen", "bak", "korka"}
ODO_WORDS = ("licznik", "przebieg", "stan")
STOP = {"na", "za", "w", "o", "i", "po", "-", "l", "litrow", "litry", "litr", "km", "zl/l", "/l"}


def norm(s):
    return s.lower().translate(ACCENTS)


def num(tok):
    try:
        return float(tok.replace(",", "."))
    except ValueError:
        return None


def is_full_text(text):
    return bool(FULL_RE.search(norm(text)))


def parse(orig, n):
    """orig/n = tokeny z nlu.tokenize. -> dict intencji "fuel" albo None.
    Kwota obowiązkowa; litry mogą być None (wtedy bot liczy je z ceny/l albo pyta)."""
    if not any(t.startswith(("tank", "zatank")) for t in n):
        return None
    pelne = is_full_text(" ".join(n))
    liters = amount = price = odo = None
    loose, used = [], set()
    for k, t in enumerate(n):
        if t.startswith(("tank", "zatank")):
            used.add(k)
            continue
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)(l|litr\w*|zl|pln|km|zl/l|/l)?", t)
        if not m:
            continue
        v = float(m.group(1).replace(",", "."))
        unit = m.group(2) or (n[k + 1] if k + 1 < len(n) else "")
        prev = n[k - 1] if k else ""
        used.add(k)
        if prev in ODO_WORDS or (prev == ":" and k > 1 and n[k - 2] in ODO_WORDS) or unit == "km" or v >= 5000:
            odo = int(v)
        elif prev == "po" or unit in ("zl/l", "/l"):
            price = v
        elif unit == "l" or unit.startswith("litr"):
            liters = v
        elif unit in ("zl", "pln") or unit in CURRENCY or prev == "za":
            amount = v
        else:
            loose.append(v)
    for v in loose:
        if liters is None and amount is None and len(loose) == 1:
            amount = v  # „tankowanie 100” = kwota
        elif liters is None:
            liters = v
        elif amount is None:
            amount = v
    if not amount:
        return None
    if liters is not None and liters <= 0:
        return None
    skip = used | {k for k, t in enumerate(n)
                   if t in STOP or t in CURRENCY or t in FULL_WORDS or t in ODO_WORDS or t == "stan"}
    words = [o for k, o in enumerate(orig) if k not in skip]
    return {"intent": "fuel", "liters": liters, "amount": amount, "station": " ".join(words).strip(" .:-"),
            "pelne": pelne, "licznik": odo, "cena_l": price}


def migrate(log):
    """Stare wpisy (sprzed rozróżnienia) były do pełna. Zwraca True, gdy coś zmieniono."""
    changed = False
    for e in log:
        if "pelne" not in e:
            e["pelne"] = True
            changed = True
        for k, d in (("licznik", None), ("szac", False), ("cena_l", None)):
            if k not in e:
                e[k] = d
                changed = True
    return changed


def last_price(log):
    for e in reversed(log):
        if e.get("liters") and e.get("amount"):
            return e["amount"] / e["liters"]
    return None


def estimate_liters(amount, price_l):
    return round(amount / price_l, 2) if price_l else None


def consumption(log, i):
    """Spalanie dla wpisu i (pełny→pełny). -> dict {l100, liters, km, est} albo None."""
    if i < 0:
        i += len(log)
    if not log[i].get("pelne"):
        return None
    j = next((k for k in range(i - 1, -1, -1) if log[k].get("pelne")), None)
    if j is None:
        return None
    seg = log[j + 1:i + 1]
    if any(e.get("liters") is None for e in seg):
        return None
    liters = sum(e["liters"] for e in seg)
    if log[j].get("licznik") and log[i].get("licznik"):
        km = log[i]["licznik"] - log[j]["licznik"]
    elif all(e.get("km") is not None for e in seg):
        km = sum(e["km"] for e in seg)
    else:
        return None
    if km <= 20:
        return None
    return {"l100": liters / km * 100, "liters": liters, "km": km, "est": any(e.get("szac") for e in seg)}


def average(log):
    """Średnie spalanie ze wszystkich zamkniętych okresów pełny→pełny."""
    tl = tk = 0.0
    est = False
    for i in range(len(log)):
        c = consumption(log, i)
        if c:
            tl, tk, est = tl + c["liters"], tk + c["km"], est or c["est"]
    return {"l100": tl / tk * 100, "km": tk, "est": est} if tk > 20 else None


def pl(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def money(x):
    return f"{x:.2f}".replace(".", ",") + " zł"


def liters_txt(e):
    if e.get("liters") is None:
        return "? l"
    return ("~" if e.get("szac") else "") + pl(e["liters"]) + " l"


def summary(log, i=-1):
    """Pierwsza linia odpowiedzi bota."""
    e = log[i]
    if e.get("pelne"):
        s = f"⛽ Do pełna: {liters_txt(e)} · {money(e['amount'])}"
        c = consumption(log, i)
        if c:
            s += f" · spalanie od ostatniego pełnego: {'~' if c['est'] else ''}{pl(c['l100'])} l/100 km"
        return s
    return f"⛽ Zapisano: {money(e['amount'])} ({liters_txt(e)}, częściowe)"


def toggle_button(e):
    return "🔁 To było częściowe" if e.get("pelne") else "🔁 To było do pełna"


# ---------- podpowiedź pełne/częściowe, duble, dołączanie paragonu ----------

DEFAULT_L100 = 7.0


def since_last_full(log):
    """-> (indeks ostatniego pełnego albo None, litry częściowych po nim)."""
    j = next((k for k in range(len(log) - 1, -1, -1) if log[k].get("pelne")), None)
    part = sum((e.get("liters") or 0) for e in log[j + 1:]) if j is not None else 0.0
    return j, part


def hint(log, liters, km, tank_l=45.0, min_l=33.0):
    """Podpowiedź dla nowego tankowania. km = od ostatniego pełnego (licznik albo Traccar), None = nie wiadomo.
    -> {"pelne": bool, "reason": str, "warn": str|None, "ubytek": float|None}"""
    warn = (f"⚠️ {pl(liters)} l to więcej niż bak auta ({pl(tank_l, 0)} l) – sprawdź odczyt / czy to na pewno to auto"
            if liters and liters > tank_l + 1 else None)
    if not liters:
        return {"pelne": False, "reason": "nie znam litrów", "warn": None, "ubytek": None}
    j, part = since_last_full(log)
    avg = average(log)
    l100 = avg["l100"] if avg else DEFAULT_L100
    ub = None
    if j is not None and km is not None:
        ub = max(km * l100 / 100 - part, 0.0)
        reason = (f"od pełnego {km:.0f} km, ubyło ~{pl(ub, 0)} l"
                  + (f" (po {pl(part)} l dolanych)" if part else "") + f", zatankowałeś {pl(liters)} l")
    else:
        reason = ("brak poprzedniego pełnego" if j is None else "nie znam km od pełnego") + f", zatankowałeś {pl(liters)} l"
    full = (ub is not None and ub > 0 and 0.85 * ub <= liters <= 1.15 * ub) or liters >= min_l
    if liters >= min_l and not (ub and 0.85 * ub <= liters <= 1.15 * ub):
        reason += f" (≥ {pl(min_l, 0)} l)"
    return {"pelne": full, "reason": reason, "warn": warn, "ubytek": ub}


def find_duplicate(log, now, amount=None, liters=None, hours=48):
    """Indeks tankowania z ostatnich `hours` h z tą samą kwotą (±0,05) albo litrami (±0,1), od najnowszego."""
    import datetime as _dt
    for k in range(len(log) - 1, -1, -1):
        e = log[k]
        try:
            t = _dt.datetime.fromisoformat(e["ts"])
        except (KeyError, ValueError):
            continue
        if now - t > _dt.timedelta(hours=hours):
            break
        if amount is not None and abs((e.get("amount") or 0) - amount) <= 0.05:
            return k
        if liters is not None and e.get("liters") is not None and not e.get("szac") \
                and abs(e["liters"] - liters) <= 0.1:
            return k
    return None


def attach_receipt(log, i, rec):
    """Uzupełnia wpis i danymi z paragonu (litry z paragonu zastępują szacunkowe). Zwraca listę zmian."""
    e, changes = log[i], []
    if rec.get("liters") and (e.get("liters") is None or e.get("szac")):
        old = e.get("liters")
        e["liters"], e["szac"] = rec["liters"], False
        changes.append(f"litry {'~' + pl(old) if old else '?'} → {pl(rec['liters'])}")
    for key, src, label in (("cena_l", "price_l", "cena/l"), ("rodzaj", "fuel_type", "paliwo"),
                            ("station", "station", "stacja")):
        if rec.get(src) and not e.get(key):
            e[key] = rec[src]
            changes.append(label)
    for key in ("paragon", "paperless", "paperless_task"):
        if rec.get(key):
            e[key] = rec[key]
    return changes
