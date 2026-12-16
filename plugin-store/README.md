# ZenPLUGINS — sklep aplikacji ZenCRM

Niezależna aplikacja Flask z własną bazą SQLite, sesjami i kontem administratora. Nie uruchamia serwera CRM i nie potrzebuje jego bazy. Udostępnia publiczny katalog, szczegóły w modalu, manifesty JSON i API. Administrator dodaje aplikacje z formularza lub pliku manifestu, zapisuje szkice, publikuje wersje, wycofuje publikacje i ukrywa aplikacje. Opublikowany manifest jest niezmienny; zmiany wymagają nowej wersji.

## Coolify

1. Użyj gotowego obrazu **`kosiorekmateusz/zenplugins:stable`** z Docker Hub. Możesz też w Coolify utworzyć aplikację Docker Compose i wkleić zawartość `docker-compose.yml` — pobiera gotowy obraz, bez budowania i bez połączenia z repozytorium.
2. Dla serwisu `plugin-store` ustaw Domains na **`https://plugins.zencrm.pl`**. Kontener nasłuchuje na porcie `80`; Coolify obsługuje publiczny HTTPS na porcie `443`. Ustaw DNS domeny na serwer Coolify i włącz przekierowanie HTTP → HTTPS.
3. Ustaw `STORE_PUBLIC_URL=https://plugins.zencrm.pl`. Konto administratora utworzysz przez formularz w przeglądarce. `STORE_SECRET_KEY` jest opcjonalny: aplikacja samodzielnie tworzy losowy klucz w `/data/.secret-key`. Jeśli masz już ustawiony własny klucz, zachowaj go.
4. Zachowaj volume `plugin-store-data` zamontowany jako `/data`. Zawiera katalog, konta, sesje i audyt. Nie usuwaj go przy redeployu. Kontener pracuje jako UID/GID `10001`; katalog musi być zapisywalny dla tego użytkownika.
5. Deploy. Otwórz logi aplikacji w Coolify i kliknij jednorazowy link `ZenPLUGINS — utwórz konto administratora`. Wpisz e-mail, hasło (minimum 12 znaków) i potwierdzenie. Zaloguj się nowym kontem w `/admin`. Link wygasa po zapisie; restart nie otwiera instalacji ponownie. Healthcheck: `GET /health`.

Alternatywnie wybierz gotowy obraz **`kosiorekmateusz/zenplugins:stable`** z Docker Hub albo Dockerfile, Base Directory `/plugin-store`, Dockerfile Location `/Dockerfile`. Ports Exposes: `80`, persistent storage `/data` i te same zmienne. Dokumentacja: [Docker Compose w Coolify](https://coolify.io/docs/applications/builds/docker-compose), [domeny i porty](https://coolify.io/docs/core/networking/domains), [trwała pamięć](https://coolify.io/docs/applications/configuration/persistent-storage).

Sekrety ustawiaj jako **runtime secrets**, bez wstrzykiwania do Docker build args. Plik `.env` nie trafia do obrazu ani Git. Nie są potrzebne `STORE_ADMIN_EMAIL` ani `STORE_ADMIN_PASSWORD_HASH`; stare wartości nie nadpisują konta.

## Dodawanie pluginu

W panelu wybierz **Dodaj aplikację**, wpisz wydawcę, kategorię, opcjonalną stronę HTTPS oraz wczytaj/wklej manifest ZenCRM v1. Zapis tworzy szkic niewidoczny publicznie. Na stronie aplikacji sprawdź zakres dostępu i wybierz **Opublikuj**. Nowe wersje dodaj przez **Nowa wersja**. Wycofanie aktualnej wersji usuwa ją z katalogu bez automatycznego powrotu do starszej wersji. **Ukryj aplikację** blokuje publiczny dostęp do wszystkich jej manifestów.

Katalog 12 aplikacji jest dodawany tylko przy pierwszym utworzeniu rekordów.
Od wersji 2.1.0 aplikacje są lokalnymi pluginami ZIP. Sklep przechowuje manifesty i paczki,
natomiast każda instalacja CRM pobiera i uruchamia własny kod oraz przechowuje
własne klucze. Nie ma wspólnego backendu pluginów ani dodatkowego kontenera runtime.

## Połączenie z CRM i API

Administrator CRM wpisuje adres sklepu w Opcjach → Aplikacje i pluginy. Następnie
pobiera katalog, sprawdza autora i uprawnienia oraz akceptuje kod paczki.
CRM pobiera ZIP przez HTTPS, sprawdza SHA-256 i manifest, zapisuje wyłączony plugin.
Administrator zatwierdza zakresy, użytkowników i włącza plugin. Użytkownicy udzielają
zgód. Przed aktualizacją istniejącego ID trzeba wyłączyć aplikację.

- `GET /api/v1/catalog?page=1&limit=20` — katalog i paginacja.
- `GET /api/v1/plugins/<id>` — manifest, wydawca, wersja i metadane paczki.
- `GET /api/v1/plugins/<id>/versions/<version>/manifest` — manifest danej publikacji.
- `GET /assets/<id>` — ZIP lub załącznik opublikowanej wersji.

SHA-256 wykrywa zmianę zawartości; nie jest podpisem autora. CRM wymaga świadomej
zgody administratora na kod Python, który działa z uprawnieniami procesu CRM.

## Utrzymanie

Przy aktualizacji ze starszej wersji kreator pozwala jednorazowo ustawić nowe dane administratora przez link w logach, zachowując ID konta, aplikacje, wersje i historię. Zapis kończy wcześniejsze sesje. W kolejnych aktualizacjach konto pozostaje bez zmian. Kod w `/data/.setup-token` jest losowy, a baza przechowuje jego hash; po ukończeniu kreatora kod jest unieważniony. Fragment linku nie trafia do żądań HTTP ani access logów. Dostęp do logów i wolumenu powinien mieć wyłącznie właściciel serwera. Hasło później zmienisz w panelu; odzyskanie dostępu: `python -m plugin_store.cli reset-password --email ADRES`. Brak domyślnego hasła i publicznej rejestracji administratorów.

Zachowuj cały wolumen `/data`, również `.secret-key`, jeśli klucz nie jest ustawiony jako zmienna środowiskowa. Nie usuwaj wolumenu podczas aktualizacji. Kopia bazy spójna z WAL: `python -m plugin_store.cli backup /data/backups/store-YYYY-MM-DD.sqlite3`. Przenieś kopię poza serwer. Nie kopiuj wyłącznie `store.db` podczas pracy aplikacji. Przy odtwarzaniu zatrzymaj kontener i odtwórz snapshot jako `/data/store.db`, z właściwym właścicielem. Używaj jednego wolumenu na pojedynczym serwerze, bez replik kontenera i współdzielenia SQLite przez sieciowy filesystem.

Sesje są serwerowe, wygasają po czterech godzinach i można je unieważnić. Formularze mają CSRF, logowanie ma współdzielony limit w bazie, cookies HttpOnly/Secure/SameSite, CSP i kontrolę hosta. Obraz Docker ma domyślnie `STORE_TRUSTED_PROXY_HOPS=1`: zakłada jeden zaufany proxy Coolify i brak bezpośredniego dostępu z Internetu do portu kontenera; przy lokalnym uruchomieniu bez proxy użyj `0`. Gunicorn w obrazie rozpoznaje `X-Forwarded-Proto: https` od proxy na prywatnej sieci Docker także wtedy, gdy ustawienie Flask `STORE_TRUSTED_PROXY_HOPS` zostało nadpisane na `0`. HTTPS i certyfikat obsługuje Coolify; port kontenera pozostaje wewnętrzny. Gotowy Compose nie tworzy publicznego mapowania portów. Konfiguracja serwera: `gunicorn.conf.py`; opis nagłówków proxy: https://gunicorn.org/reference/settings/. Monitoruj logi i nie wystawiaj bazy przez HTTP.

## Lokalnie i testy

Zainstaluj `requirements.txt`, ustaw `STORE_DATABASE_PATH` na lokalny plik w zapisywalnym katalogu, `STORE_PUBLIC_URL=http://127.0.0.1:8090`, `STORE_TRUSTED_PROXY_HOPS=0`. Uruchom `flask --app wsgi run --port 8090`. Testy: `python -m unittest discover -s tests -v` z katalogu `plugin-store`.

`plugin_store/manifest.py` jest zgodną kopią kontraktu CRM; test porównuje ją z `app/plugins/manifest.py`. Przy zmianie kontraktu zaktualizuj oba pliki. Sklep można wdrożyć niezależnie, bez importowania pakietu CRM.

## Pliki, grafiki i paczki ZIP

Panel administratora → aplikacja → **Pliki i paczki aplikacji**. Wybierz wersję
oraz rodzaj: ZIP z kodem, instrukcja PDF/TXT/MD/JSON, ikona lub zrzut ekranu
PNG/JPG/WEBP. Plik może mieć 5 MB; wersja 20 plików; aplikacja 50 MB.
Pliki opublikowanej wersji są publiczne. Szkice i ukryte/wycofane wersje mają
zablokowane pobieranie. Ikona pojawia się na karcie sklepu.

ZIP musi mieć manifest.json w katalogu głównym, zgodny z wybraną wersją.
Sprawdzamy ścieżki, dowiązania, szyfrowanie, sumę SHA-256 oraz limit 200
wpisów i 25 MB po rozpakowaniu. Sklep nie rozpakowuje ani nie wykonuje kodu.
Manifest paczki sprawdzamy ponownie przy publikacji wersji.

Nowa instalacja dodaje 12 paczek w wersji 2.1.4. Są to Slack, n8n, Fakturownia, Brevo,
WooCommerce, Base, Sheets, Drive, Studio raportów, Podsumowanie pracy, Katalog
klientów i Lista zadań. [Kontrakt i własny plugin](../plugins/LOCAL-PLUGINS.md).

W istniejącym sklepie po wdrożeniu nowego obrazu kliknij w panelu administratora
**Opublikuj aktualne lokalne paczki**. To jawna, atomowa publikacja nowych wersji.
Nie zmienia kont, metadanych wydawcy, widoczności ani starszych publikacji.
Ponowne kliknięcie nie tworzy duplikatów. Restart sklepu sam nie nadpisuje wydań.

API katalogu zwraca dodatkowo assets (nazwa, rodzaj, rozmiar, SHA-256 i URL)
oraz icon_url. Pobranie: GET /assets/<id>. Pliki i paczki znajdują się w bazie
w wolumenie /data i są uwzględniane w standardowej kopii bazy.

Odświeżenie preinstalowanych manifestów, walidatora i paczek z repozytorium
CRM: `python tools/build_plugin_packages.py`.
