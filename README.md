# 🤖 Jarvis

**Self-hosted asystent studenta i małej firmy** — bot na Telegramie plus panel WWW, działający na domowym mini-PC.
Ogarnia plan zajęć, wiadomości z Teams, wydatki, paragony i faktury, auto, poranne i wieczorne podsumowania dnia.
Bez płatnych API i bez LLM: cała logika to Python, reguły i usługi self-hosted.

> To repozytorium to **wizytówka projektu**: opis, zanonimizowane diagramy i kilka wybranych modułów w wersji pokazowej.
> Właściwy kod (z konfiguracją i danymi) jest w prywatnym repozytorium. Kod tutaj jest **tylko do wglądu** — patrz [LICENSE](LICENSE).

Autor: **Kacper Abramowicz** (Fabryka Sztuk Wizualnych).

📐 **Diagramy (interaktywne):** [docs/index.html](docs/index.html) — po włączeniu GitHub Pages także jako strona.

---

## Dlaczego powstał

- **Studia + praca naraz.** Informacje są rozrzucone: plan w kalendarzu uczelni, ogłoszenia na Teams, wydatki w aplikacji budżetowej, paragony w kieszeni. Jarvis zbiera to w jednym czacie.
- **Mała firma.** Faktury kosztowe trzeba zebrać, przypisać do właściwej firmy i co miesiąc oddać zestawienie — Jarvis robi to sam z PDF-ów i zdjęć.
- **Self-hosted i za darmo.** Działa na domowym serwerze, dane nie wychodzą do zewnętrznych usług (poza Telegramem i kopią zapasową), zero kosztów API.

## Funkcje

**🎓 Studia**
- plan zajęć z kalendarza (iCal), `/plan`, `/jutro`, przypomnienia przed zajęciami,
- oznaczanie zajęć jako odwołane (jednym przyciskiem z powiadomienia), kolokwia i plan nauki, fiszki (system Leitnera), `/quiz`,
- wspólne okienka z drugą osobą (porównanie dwóch planów).

**📚 Teams → Telegram**
- wiadomości z kanałów i czatów Teams trafiają na Telegram w kilka sekund,
- filtr: tylko to, co ważne (odwołane, przeniesione, sala, kolokwium, termin…) i tylko gdy dotyczy moich zajęć w najbliższych dniach,
- wieczorne podsumowanie reszty.

**💰 Kasa, paragony, faktury**
- wydatek zwykłym zdaniem („kebab 25”, „wydałem 40 zł na książki”) → Actual Budget, z wyborem koperty,
- zdjęcie paragonu → OCR → kwota i sklep; paragon ze stacji → propozycja tankowania,
- faktura (PDF lub zdjęcie) → rejestr faktur, przypisanie do firmy po NIP nabywcy, dokument w Paperless-ngx,
- 1. dnia miesiąca zestawienie faktur w PDF; koperty budżetowe, rachunki cykliczne, lista zakupów.

**🚗 Auto**
- tankowania (pełne/częściowe), spalanie metodą „od pełnego do pełnego”, koszt na kilometr,
- trasy i kilometry z Traccara (GPS w telefonie), „gdzie stoi auto?”, przypomnienia serwisowe.

**☀️ Dzień**
- poranny i wieczorny brief: zajęcia, wydarzenia, pogoda (szron, deszcz), rachunki, kolokwia,
- wydarzenia do Google Calendar zwykłym zdaniem („jutro 7:30 lab”), przypomnienia,
- „wspomnienie dnia” z biblioteki zdjęć (Immich).

**👥 Drugi bot z izolacją**
- osobny bot dla koleżanki z innego kierunku: jej plan, pogoda, wiadomości z jej Teams,
- osobny kontener bez dostępu do moich danych, sekretów, Dockera i Google; wymiana tylko przez wydzielony katalog.

**🖥️ Serwer**
- `/status`: obciążenie, dyski, kontenery, ostatni backup lokalny i offsite,
- heartbeat do Uptime Kuma co 5 minut (tylko gdy bot i poczta naprawdę działają).

## Architektura w skrócie

```
Telegram ──► bot.py (pętla, long polling)
               ├─ core/      config · auth (tylko właściciel) · router · rejestr callbacków · storage (JSON)
               ├─ handlers/  studia · teams · kasa · paragony · auto · kalendarz · fiszki · dzien · admin
               └─ jobs.py    tabela zadań cyklicznych (przypomnienia, brief, faktury, heartbeat…)

Panel WWW ──► app.py (Flask) ─► 4 blueprinty ─► web/ (Traccar, Immich, Actual, kalendarz, pogoda…)

Docker Compose na mini-PC: Actual · Paperless-ngx · Traccar · Immich · Uptime Kuma
Usługi dostępne tylko w sieci domowej / przez VPN, wybrane publicznie za reverse proxy.
```

Interaktywne diagramy: [architektura](docs/architektura.html) · [przepływy z Telegrama](docs/jarvis.html) · [Teams → Telegram](docs/teams.html) · [backup](docs/backup.html).

## Najciekawsze rozwiązania

- **NLU bez LLM.** Rozumienie polskich zdań regułami i słowami-kluczami: wydatki, tankowania, przypomnienia, wydarzenia z datą i godziną, pytania. Odporne na brak polskich znaków, odmianę i literówki w liczbach; niejednoznaczne → przycisk potwierdzenia. Fragment: [`examples/nlu_fragment.py`](examples/nlu_fragment.py).
- **Most Teams → Telegram bez łamania zasad uczelni.** Zamiast scrapowania czy nieoficjalnego API: Power Automate (dozwolony na koncie studenta) wysyła mail z tagiem w temacie, Jarvis trzyma jedno trwałe połączenie **IMAP IDLE** — nowy mail jest od razu, a serwer poczty widzi kilka logowań na dobę zamiast setek. Filtr nadawców i routing tagów do właściwego bota.
- **OCR paragonów ze stacji.** Tesseract + heurystyki: szukanie spójnej trójki litry × cena ≈ kwota (±1 zł), poprawki typowych błędów OCR (O→0, l→1), rozpoznanie paliwa i stacji, oddzielenie kawy i hot-doga od paliwa. Potem podpowiedź, czy to było tankowanie do pełna. Fragment: [`examples/paragon_paliwo.py`](examples/paragon_paliwo.py), [`examples/tankowanie.py`](examples/tankowanie.py).
- **Trasy przez północ i zmianę czasu.** Traccar ucina trasy na granicach okna zapytania; Jarvis pobiera okno z zapasem, przypisuje trasę do dnia startu, dociąga długie trasy i liczy doby 23/25-godzinne przy DST. Fragment: [`examples/trasy.py`](examples/trasy.py) + [test](examples/tests/test_trasy.py).
- **Izolacja drugiego bota.** Osobny kontener, inny użytkownik, system plików tylko do odczytu, własna sieć Dockera, osobny token; wymiana z Jarvisem tylko plikami w jednym katalogu. Test izolacji w zestawie testów.
- **Backup 3-2-1 z testem odtworzenia.** Co noc: spójne zrzuty baz (Postgres, SQLite, eksport Paperless, H2) → restic na dysk USB → restic na Google Drive (szyfrowane, klient OAuth z dostępem tylko do własnych plików). Retencja 7/4/6, cotygodniowe `check`, alert na Telegram, push do Uptime Kuma, skrypt testu odtworzenia z porównaniem sum kontrolnych. [Diagram](docs/backup.html).
- **Git + gitleaks.** Każdy commit przechodzi przez gitleaks (hook pre-commit), push po każdym commicie, deploy key osobny dla każdego repozytorium. Testy i przykłady tylko na fikcyjnych danych.

## Stack

Python 3.12 · Flask · Docker Compose · Telegram Bot API · Tesseract OCR · pdftotext · IMAP (IDLE) · Power Automate ·
Actual Budget (+ actual-http-api) · Paperless-ngx · Traccar · Immich · Google Calendar API · Open-Meteo ·
restic · rclone · Uptime Kuma · pytest · gitleaks · Archify (diagramy)

## W liczbach

| | |
|---|---|
| Moduły Pythona (aplikacja) | 54 |
| Linie kodu aplikacji | ~10 900 |
| Linie kodu testów | ~4 200 |
| Testy (`pytest --collect-only`) | 315 |
| Pliki testów | 15 |

Testy są w pełni zamockowane (Telegram, Traccar, Actual, Paperless, OCR) i uruchamiane w kontenerze bez sieci przed każdym wdrożeniem.

## Jak powstawał

Jestem **product ownerem** tego projektu: wymyślam funkcje, ustalam zasady i priorytety, sprawdzam wynik na co dzień.
Kod pisze **Claude Code** działający bezpośrednio na serwerze — według moich zadań i zasad: kopia przed każdą zmianą,
testy przed każdym wdrożeniem, żadnych sekretów w repozytorium, raport po każdym etapie. Każda zmiana przechodzi
przez testy (w kontenerze, bez sieci), commit z gitleaks i dopiero potem restart usługi.

## Czego się nauczyłem

1. Ograniczenia to też wymagania projektowe. Uczelnia blokuje Microsoft Graph API (wymaga zgody administratora), więc „normalne” podpięcie Teamsa odpadło. Zamiast obchodzić zabezpieczenia, zbudowałem most z narzędzi, które mam legalnie: Power Automate → mail → IMAP IDLE → bot. Działa szybciej niż powiadomienia z samego Teamsa.

2. Backup, którego nie odtworzyłeś, nie istnieje. Długo miałem „backup”, który leżał na tym samym serwerze co dane. Dopiero przy dokładaniu kopii offsite wyszło, że lokalny backup kopiował żywe bazy danych, więc odtworzenie mogło się nie udać. Teraz są spójne zrzuty baz, kopia zaszyfrowana poza domem i test odtworzenia, który porównuje sumy kontrolne.

3. Testy dają odwagę do zmian. Przy ~300 testach mogłem pociąć plik bot.py z 3700 linii na moduły w jedno popołudnie, bez stresu, że coś po cichu przestanie działać. Bez testów bym tego nie ruszył.

4. Bezpieczeństwo to głównie nawyki, nie narzędzia. Najwięcej potencjalnych wycieków było w drobiazgach: token na screenshocie, hasło wpisane nie tam, gdzie trzeba, brak filtra nadawców w mailach. Pomogły proste zasady: sekrety tylko w plikach .env, gitleaks przed każdym commitem, osobny klucz dla każdego repo i zasada „najmniejszych uprawnień” (np. dostęp do Google Drive tylko do plików backupu).

5. Praca z AI to bardziej zarządzanie projektem niż pisanie kodu. Większość kodu napisał Claude Code działający na serwerze. Moja rola to była specyfikacja, pilnowanie zasad (backup przed zmianą, testy, żadnych sekretów w czacie), czytanie raportów i decyzje. Nauczyłem się, że im dokładniej opiszę problem i ograniczenia, tym lepszy wynik, a każdą zmianę i tak trzeba umieć ocenić samemu.

## Struktura repozytorium

```
docs/         zanonimizowane diagramy (GitHub Pages: main /docs)
examples/     wybrane moduły z czystą logiką (wersja pokazowa) + testy na fikcyjnych danych
screenshots/  zrzuty ekranu (lista w screenshots/README.md)
LICENSE       wszystkie prawa zastrzeżone — tylko do wglądu
```

Uruchomienie testów przykładów: `python -m pytest -q examples/tests` (Python 3.10+, pytest).

---

## In English

**Jarvis** is a self-hosted personal assistant for a university student who also runs a small business: a Telegram bot plus a
small web dashboard running on a home mini-PC, with no paid APIs and no LLMs.

It reads the class schedule, forwards important Microsoft Teams messages to Telegram (via Power Automate → e-mail → IMAP IDLE,
staying within the university's rules), logs expenses written in plain Polish into Actual Budget, OCRs receipts and invoices
(fuel-station receipts become fuel-log entries; invoices are matched to the right company and filed in Paperless-ngx, with a
monthly PDF report), tracks car trips from Traccar (correct across midnight and DST), and sends morning/evening briefs.
A second, isolated bot serves another student. Backups follow 3-2-1 with restic (local USB disk + encrypted Google Drive) and a
scripted restore test; monitoring via Uptime Kuma.

~10.9k lines of Python in 54 modules, 315 fully mocked tests run offline before every deploy. I act as the product owner;
the code is written by Claude Code on the server under my rules (backups before changes, tests before deploys, gitleaks on
every commit). This repository is a read-only showcase: anonymized diagrams in [docs/](docs/index.html) and a few pure-logic
modules in [examples/](examples/). All rights reserved — see [LICENSE](LICENSE).
