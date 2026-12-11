# 🧱 Lego Finder

Automat, który co ok. 15 minut przegląda nowe ogłoszenia z mixami Lego (OLX, Allegro Lokalnie, Vinted, eBay),
szuka w nich **Twoich rzadkich elementów** i od razu wysyła powiadomienie na **Telegram**.

Wszystko działa za darmo: na serwerach GitHuba (GitHub Actions), bez Twojego komputera.

## Jak to działa

1. Pobiera najnowsze ogłoszenia z wyszukiwań ustawionych w `config.yml`.
2. Pomija ogłoszenia, które już widział (pamięta je w pliku `data/seen.sqlite`).
3. **Sprawdza tekst** tytułu i opisu – szuka nazw i słów z Twojej listy `rzadkie_elementy.csv`.
4. Jeśli ogłoszenie wygląda na mix (słowa typu „mix”, „kg”, „luzem”…), **analizuje zdjęcia**:
   - najpierw **Brickognize** (darmowe rozpoznawanie klocków; najlepsze, gdy na zdjęciu jest jedna figurka/element),
   - jeśli nic nie znajdzie – **Gemini** (AI Google, darmowy limit; radzi sobie z kupką klocków).
5. Przy trafieniu wysyła wiadomość na Telegram z linkiem do ogłoszenia.

> Przy pierwszym uruchomieniu automat tylko „zapamiętuje” obecne ogłoszenia (sprawdza je jedynie po tekście),
> żeby nie zużyć limitów na stare oferty. Zdjęcia analizuje od kolejnych przebiegów – dla nowych ogłoszeń.

---

## Konfiguracja krok po kroku (ok. 20 minut)

### Krok 0. Ustaw repozytorium jako publiczne

W repozytorium publicznym GitHub Actions są darmowe bez limitu minut. W prywatnym jest tylko 2000 min/mies.,
a skan co 15 min potrzebuje ok. 3000.

**Settings** (u góry repozytorium) → na samym dole **Danger Zone** → **Change visibility** → **Make public**.

⚠️ Publiczne repozytorium oznacza, że każdy może zobaczyć Twoją listę poszukiwanych elementów.
Klucze i hasła (Sekrety z Kroku 4) **pozostają ukryte**.

### Krok 1. Bot Telegram (obowiązkowe)

1. W Telegramie znajdź **@BotFather** i napisz `/newbot`.
2. Podaj nazwę (np. `Lego Finder`) i login bota kończący się na `bot` (np. `marek_lego_finder_bot`).
3. BotFather poda **token** w stylu `123456789:AAH...` – to jest `TELEGRAM_BOT_TOKEN`.
4. Otwórz swojego nowego bota i kliknij **Start** (napisz mu cokolwiek – inaczej bot nie może do Ciebie pisać).
5. Twój numer czatu: znajdź w Telegramie **@userinfobot**, kliknij Start – odpisze Ci liczbą `Id`.
   To jest `TELEGRAM_CHAT_ID`.

### Krok 2. Klucz Gemini (zalecane, darmowe)

1. Wejdź na <https://aistudio.google.com/apikey> i zaloguj się kontem Google.
2. Kliknij **Create API key** → skopiuj klucz. To jest `GEMINI_API_KEY`.
3. Nie podpinaj karty płatniczej – wtedy korzystasz tylko z darmowego limitu i nic nie zapłacisz.

### Krok 3. Klucze eBay (opcjonalne)

Bez nich eBay jest po prostu pomijany.

1. Załóż darmowe konto na <https://developer.ebay.com> (potwierdzenie może potrwać do 1 dnia roboczego).
2. **Application Keys** → utwórz klucze **Production**.
3. eBay poprosi o ustawienie powiadomień o usuwaniu kont (*Marketplace Account Deletion*).
   Wybierz zwolnienie (**opt out / exemption**) z uzasadnieniem, że aplikacja nie przechowuje danych użytkowników eBay.
4. Skopiuj **App ID (Client ID)** → `EBAY_CLIENT_ID` oraz **Cert ID (Client Secret)** → `EBAY_CLIENT_SECRET`.

### Krok 4. Dodaj Sekrety w GitHubie

W repozytorium: **Settings → Secrets and variables → Actions → New repository secret**.
Dodaj po kolei (nazwa dokładnie jak niżej, wartość z kroków powyżej):

| Nazwa | Skąd | Wymagane? |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Krok 1 | tak |
| `TELEGRAM_CHAT_ID` | Krok 1 | tak |
| `GEMINI_API_KEY` | Krok 2 | zalecane |
| `EBAY_CLIENT_ID` | Krok 3 | nie |
| `EBAY_CLIENT_SECRET` | Krok 3 | nie |

### Krok 5. Test

1. Zakładka **Actions** (jeśli GitHub pyta – kliknij zgodę na włączenie workflow).
2. Po lewej **Skan ogłoszeń Lego** → po prawej **Run workflow**.
3. Zaznacz **„Tylko wyślij wiadomość testową na Telegram”** → **Run workflow**.
4. Po ~30 s na Telegramie powinno przyjść: „✅ Lego Finder działa”.
5. Uruchom jeszcze raz **bez** zaznaczenia – to pierwszy prawdziwy skan. Dalej automat chodzi sam co ~15 minut.

---

## Twoja lista rzadkich elementów: `rzadkie_elementy.csv`

Edycja w przeglądarce: kliknij plik → ikonka ołówka ✏️ → zmień → **Commit changes**.
(Możesz też pobrać plik, edytować w Excelu i wgrać z powrotem przez **Add file → Upload files** – zapisz jako CSV UTF-8.)

Kolumny:

| Kolumna | Co wpisać | Przykład |
|---|---|---|
| `id` | numer z **BrickLink** (figurki np. `sw0002`, elementy np. `3626pb1111`). Numer alternatywny dopisz po `\|`. Dzięki niemu rozpoznawanie zdjęć wie, czego szukać. Można zostawić puste. | `3626pb1111\|3626cpb1111` |
| `nazwa` | Twoja nazwa – pojawi się w powiadomieniu i jest podpowiedzią dla Gemini | `Boba Fett z Cloud City` |
| `typ` | `minifig` albo `part` | `minifig` |
| `kolor` | kolor (podpowiedź dla Gemini) | `złoty` |
| `slowa_kluczowe` | słowa szukane w tytule/opisie, oddzielone znakiem `\|` | `boba fett\|cloud city` |
| `zdjecie` | zdjęcie wzorcowe dla Gemini: plik wgrany do folderu `wzorce/` albo adres obrazka z BrickLinka; kilka oddziel `\|` | `wzorce/kask.jpg` |
| `uwagi` | opis wyglądu – dobrze go wypełnić, bo też trafia do Gemini | |
| `aktywny` | `tak` / `nie` – pozwala chwilowo wyłączyć wiersz | `tak` |

Wskazówki:
- Numer BrickLink znajdziesz, wyszukując element na <https://www.bricklink.com> – stoi przy nazwie (np. *Item No: sw0002*).
- Gdy wkleisz w treść słowa zbyt ogólne (np. `figurka`), dostaniesz dużo fałszywych alarmów.
- Zdjęcie wzorcowe dodasz tak: wejdź do folderu `wzorce` → **Add file → Upload files** → wgraj zdjęcie, a jego ścieżkę (np. `wzorce/kask.jpg`) wpisz w kolumnie `zdjecie`.
- Każdy wiersz trafia do zapytania Gemini – przy bardzo długiej liście (setki pozycji) rozpoznawanie może być mniej dokładne.

## Ustawienia: `config.yml`

Tam zmienisz m.in.: frazy wyszukiwania dla każdego serwisu, włączenie/wyłączenie serwisu (`wlaczone: true/false`),
ile zdjęć z ogłoszenia sprawdzać i jak pewne musi być rozpoznanie, żeby wysłać alarm. Plik ma komentarze po polsku.

## Gdy coś nie działa

- **Actions** → kliknij ostatni przebieg → **skan** → **Skanowanie**: tu widać log (ile ogłoszeń, błędy).
- `Vinted: ...` z błędem 403 – Vinted blokuje serwery GitHuba; wyłącz go w `config.yml` (`wlaczone: false`).
- `Allegro Lokalnie: nie znaleziono ogłoszeń` – serwis zmienił stronę albo blokuje serwery GitHuba. Reszta działa dalej.
- `Gemini: wyczerpany darmowy limit (429)` – zmniejsz `gemini_dziennie` / `gemini_na_przebieg` w `config.yml`.
- GitHub uruchamia harmonogram „co 15 min” z opóźnieniem kilku minut, w godzinach szczytu czasem większym.

## Częstsze skany (zalecane): darmowy budzik cron-job.org

GitHub w praktyce uruchamia harmonogram „co 15 min” rzadko – nawet co 1–2 godziny. Żeby skan szedł naprawdę co 15 minut,
zewnętrzny darmowy serwis może „szturchać” GitHuba:

**A. Token GitHub (tylko do uruchamiania skanu)**
1. GitHub → Twój awatar → **Settings** → na dole **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Nazwa: `cron lego-finder`, Expiration: **90 dni**.
3. **Repository access** → *Only select repositories* → `lego-finder`.
4. **Permissions → Repository permissions → Actions** → *Read and write*. Nic więcej.
5. **Generate token** i skopiuj go (zaczyna się od `github_pat_`). Nikomu go nie pokazuj.

**B. cron-job.org**
1. Załóż darmowe konto na <https://cron-job.org> → **Create cronjob**.
2. URL: `https://api.github.com/repos/Greg2kg/lego-finder/actions/workflows/skan.yml/dispatches`
3. Harmonogram: **Every 15 minutes**.
4. Zakładka **Advanced**:
   - Request method: **POST**
   - Headers (dodaj trzy):
     - `Authorization` = `Bearer TWÓJ_TOKEN`
     - `Accept` = `application/vnd.github+json`
     - `X-GitHub-Api-Version` = `2022-11-28`
   - Request body: `{"ref":"main"}`
5. Zapisz i kliknij **Test run** – odpowiedź `204` oznacza sukces, a w zakładce Actions pojawi się nowy skan.

## Plan rozwoju
Allegro (oficjalne API), grupy na Facebooku.
