<div align="center">

<img src="frontend/images/readme-hero.svg" alt="ZenCRM — Mniej chaosu. Więcej relacji. Sprzedaż, komunikacja, projekty i obsługa klienta." width="100%">

<br>

**Twój zespół. Twoi klienci. Twoja instalacja.**<br>
**Your team. Your customers. Your own installation.**

CRM do prowadzenia relacji od pierwszego kontaktu aż po obsługę po sprzedaży.<br>
A self-hosted workspace for sales, communication, projects, and customer support.

[![Demo](https://img.shields.io/badge/Wypróbuj_demo-10b981?style=for-the-badge&logo=googlechrome&logoColor=white)](https://demo.zencrm.pl/)
[![Docker Hub](https://img.shields.io/badge/Docker_Hub-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://hub.docker.com/r/kosiorekmateusz/zencrm)
[![Release](https://img.shields.io/github/v/release/ZenCRM/ZenCRM?style=for-the-badge&label=Release&color=64748b)](https://github.com/ZenCRM/ZenCRM/releases/latest)

![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Backend-Flask-334155?style=flat-square&logo=flask&logoColor=white)
![Alpine.js](https://img.shields.io/badge/Frontend-Alpine.js-8BC0D0?style=flat-square&logo=alpinedotjs&logoColor=white)
![Languages](https://img.shields.io/badge/Języki-PL_%2F_EN-10b981?style=flat-square)

[Polski](#polski) · [English](#english) · [Galeria / Gallery](#galeria) · [Instalacja](#instalacja) · [Dokumentacja](#dokumentacja)

</div>

---

<a id="polski"></a>

## ✨ Relacje i praca zespołu w jednym miejscu

ZenCRM łączy klientów, sprzedaż, komunikację i realizację zleceń. Zamiast szukać informacji w kilku narzędziach, otwierasz kartę klienta i masz pod ręką kontakty, historię aktywności, korespondencję oraz powiązane rekordy.

| 🤝 Sprzedaż i relacje | 💬 Komunikacja | 🗂️ Realizacja i obsługa |
| --- | --- | --- |
| Klienci, kontakty, leady i oferty. Własne etapy, Kanban i dane firmy po NIP. | Skrzynki e-mail, połączenia i SMS-y. Historia rozmów w kontekście klienta. | Projekty, usługi, zadania, PDF-y, portal klienta i helpdesk. |

### 🆕 Nowe możliwości

| Funkcja | Co zyskujesz |
| --- | --- |
| **📨 Skrzynki osobiste i zespołowe** | Odbieraj pocztę przez IMAP i wysyłaj przez SMTP z poziomu CRM. Skrzynka osobista pozostaje dostępna właścicielowi; zespołowa służy członkom zespołu. |
| **🔄 Automatyczna synchronizacja poczty** | Serwer pobiera wiadomości w tle, domyślnie co 5 minut. W ustawieniach skrzynki wybierzesz 5, 10, 15, 30 lub 60 minut. Dostępna jest też synchronizacja ręczna i import całego INBOX w partiach. |
| **🔗 E-maile w karcie klienta** | Korespondencja jest dopasowywana po adresach klienta i jego kontaktów. Przejdź z karty klienta do wiadomości, zachowując uprawnienia do skrzynki. |
| **✉️ Wygodniejsze pisanie wiadomości** | Odpowiadanie, odpowiedź do wszystkich, przekazywanie treści, DW i UDW, podpowiedzi odbiorców oraz stopka tekstowa lub HTML. Wyszukiwanie i filtr odczytania ułatwiają pracę z pocztą. |
| **🎨 Studio szablonów dokumentów** | Trzy układy początkowe, edytor wizualny, bloki treści, pola CRM i pola własne, automatyczny podgląd A4 oraz tryb HTML / Jinja2 dla zaawansowanych szablonów. Szablony można wyszukiwać, filtrować i kopiować. |
| **🏢 Dane firmy i własne statusy** | Wyszukuj firmy po NIP w GUS lub MF, zapisuj identyfikatory i adres, dostosuj nazwy i kolory statusów klientów do swojego procesu. |

### Poczta, która zna Twoich klientów

1. W **Poczta e-mail → Podłącz skrzynkę** podaj dane konta i serwery IMAP / SMTP.
2. Wybierz skrzynkę osobistą albo zespołową. Aplikacja sprawdzi oba połączenia przed zapisaniem.
3. Ustaw częstotliwość synchronizacji i stopkę. Odbieraj wiadomości, odpowiadaj i przeglądaj korespondencję w karcie klienta.

> **Zakres integracji:** import obejmuje INBOX, a folder „Wysłane z CRM” zawiera wiadomości wysłane w aplikacji. Pozostałe foldery serwera nie są importowane. Załączniki przychodzące pobierasz na żądanie; przekazanie treści nie dołącza ich automatycznie. Wymagane jest logowanie hasłem lub hasłem aplikacji; OAuth nie jest obsługiwany.

IMAP korzysta z SSL, a SMTP z STARTTLS lub SSL. Status odczytania jest synchronizowany z serwerem. Wiadomości HTML są oczyszczane i wyświetlane w izolowanej ramce, a obrazy zewnętrzne włączasz na żądanie.

### 📱 Twój telefon jako bramka SMS

Połącz telefon Android z kompatybilną aplikacją **SMS Manager / GoFlow** za pomocą tokenu urządzenia. Połączenia i SMS-y trafiają do CRM i są dopasowywane do klientów, leadów i kontaktów po numerze telefonu. Z karty rekordu możesz wysłać SMS lub zlecić połączenie przez podłączony telefon.

### 📄 Od szablonu do gotowego PDF

**Typ dokumentu → formularz → szablon → podgląd → PDF → link do udostępnienia**

Zdefiniuj pola formularza, przygotuj szablon w studiu i wypełnij dokument danymi CRM. Wygenerowany PDF pobierzesz lub udostępnisz przez indywidualny link z tokenem. Ofertę lub dokument możesz powiązać z klientem, leadem albo usługą. Szablony i dane pozostają w Twojej instalacji.

<a id="galeria"></a>

## 🖼️ Zobacz ZenCRM

**Classic lub Modern. Tryb jasny lub ciemny.** Wygląd wybierzesz w **Ustawienia → Szablony wyglądu**. Modern oferuje ciemny sidebar, szerszy obszar pracy i fotograficzne nagłówki z motywem gór, lasu albo wybrzeża.

**Modern · Pulpit / Dashboard**

[![ZenCRM Modern — pulpit z podsumowaniem pracy](screens/modern-dashboard.png)](screens/modern-dashboard.png)

| Modern · Karta klienta / Client record | Classic · Karta klienta / Client record |
| :---: | :---: |
| [![Karta klienta Modern](screens/modern-client.png)](screens/modern-client.png) | [![Karta klienta Classic](screens/normaltheme-client.png)](screens/normaltheme-client.png) |

<details>
<summary><strong>Więcej widoków / More screenshots — Classic i Kanban</strong></summary>

**Classic · Pulpit / Dashboard**

[![Pulpit Classic](screens/normaltheme-dashboard.png)](screens/normaltheme-dashboard.png)

**Zadania · Kanban / Tasks · Kanban**

[![Tablica Kanban zadań](screens/normaltheme-canban.png)](screens/normaltheme-canban.png)

</details>

## 🧩 Moduły dopasowane do Twojej pracy

| Obszar | Możliwości |
| --- | --- |
| **Pulpit** | Podsumowania klientów, leadów, projektów, zadań i usług, wykresy lejka oraz skróty do codziennych działań. |
| **Klienci i kontakty** | Dane firm i osób, opiekunowie, główny kontakt, notatki, pliki, historia aktywności, korespondencja i wyszukiwanie firmy po NIP. |
| **Leady i sprzedaż** | Własne etapy, wartość i prawdopodobieństwo, lista i Kanban, źródła, webhook oraz konwersja leada na klienta. |
| **Projekty** | Statusy, etapy, członkowie zespołu, powiązany klient, zadania, terminy i załączniki. |
| **Zadania** | Lista i Kanban, własne etapy, priorytety, terminy, postęp i wielu wykonawców. |
| **Kalendarz** | Widok miesiąca, plan dnia, spotkania i terminy zespołu. |
| **Usługi** | Katalog usług, realizacje dla klientów, przypisani pracownicy, postęp i powiązane zadania. |
| **Oferty i dokumenty** | Formularze typów dokumentów, studio szablonów, podgląd, generowanie PDF i publiczne linki z tokenem. |
| **Poczta e-mail** | Skrzynki osobiste i zespołowe, IMAP / SMTP, synchronizacja w tle, wyszukiwanie, odpowiedzi i stopki. |
| **Telefonia i SMS** | Urządzenia użytkowników, synchronizacja historii, wątki SMS, statystyki i akcje zlecane na telefonie. |
| **Tickety i helpdesk** | Zgłoszenia, kategorie, reguły przydziału, rozmowy w tickecie i publiczna aplikacja pomocy z linkiem do śledzenia sprawy. |
| **Portal klienta** | Osobne logowanie, członkowie portalu, udostępniane dokumenty, oferty, usługi i zgłoszenia oraz własny wygląd przestrzeni. |
| **Przypomnienia** | Dodawanie z dowolnego widoku, link do rekordu, odkładanie, dźwięk i opcjonalne powiadomienia push. |
| **Powiadomienia e-mail** | SMTP systemowe, edytowalne tematy i treści szablonów, test połączenia oraz preferencje użytkownika. |
| **Administracja** | Role, zespoły, uprawnienia, własne i wymagane pola, ustawienia menu, branding, awatary, archiwum i przywracanie rekordów. |
| **Języki i wygląd** | Polski i angielski, edycja tłumaczeń i dodatkowe języki; Classic / Modern oraz tryb jasny / ciemny. |
| **Aktualizacje** | Sprawdzanie stabilnych wydań GitHub, porównanie wersji i opisy zmian w ustawieniach. Wdrożenie wykonuje administrator. |

<details>
<summary><strong>Uzupełnianie danych firmy — konfiguracja GUS / MF i statusów klientów</strong></summary>

### Wyszukiwanie firm w GUS lub MF i statusy klientów

W **Ustawienia → Ustawienia klientów** wybierasz wyszukiwarkę firm: wyłączona (domyślnie), **GUS** lub **Ministerstwo Finansów**. Po jej włączeniu w formularzu klienta wpisz NIP i kliknij **Wyszukaj firmę w GUS** (lub **Wyszukaj firmę w MF**). Nazwa firmy, identyfikatory i adres zostaną uzupełnione; przed zapisaniem możesz je poprawić. NIP, REGON i KRS są opcjonalne.

- **GUS (BIR):** wymaga klucza API, który wpisujesz w ustawieniach albo podajesz w zmiennej <code>GUS_API_KEY</code> po stronie serwera; przełącznik w CRM nadal musi być włączony. Puste pole klucza przy kolejnym zapisie zachowuje dotychczasowy klucz, a sam klucz nigdy nie trafia do przeglądarki. Klucz produkcyjny uzyskasz zgodnie z instrukcjami na [api.stat.gov.pl](https://api.stat.gov.pl/Home/RegonApi). <code>GUS_TEST_MODE=true</code> przełącza na środowisko testowe BIR, które zwraca dane testowe. GUS uzupełnia nazwę, REGON i adres; KRS wpisuje się ręcznie.
- **Ministerstwo Finansów:** bezpłatne [API wykazu podatników VAT](https://wl-api.mf.gov.pl/) nie wymaga klucza. Wyszukuje po NIP według stanu na bieżący dzień (strefa Europe/Warsaw) i uzupełnia nazwę, NIP, REGON, KRS i adres, jeśli są dostępne. MF zwraca adres jako tekst: standardowy format jest rozdzielany na pola, a przy nietypowym pełny adres zostaje zachowany. API obejmuje tylko podmioty z wykazu VAT i podlega limitom MF.

Migracja <code>20261003_client_address</code> dodaje pola adresu i identyfikatorów firmy bez usuwania zapisanych adresów. Dotychczasowe adresy są widoczne w formularzu; wpisanie adresu w nowych polach zastępuje jego tekstową wersję używaną w szczegółach i dokumentach.

W tej samej sekcji dodajesz, zmieniasz nazwy i kolory oraz usuwasz statusy klientów (od 1 do 20). Status przypisany do klienta, także zarchiwizowanego, można usunąć dopiero po przeniesieniu wszystkich takich klientów do innego statusu. Nowi klienci i leady po konwersji korzystają z dostępnych statusów.

</details>

<a id="instalacja"></a>

## 🚀 Uruchom własny CRM

W katalogu projektu uruchom:

```bash
docker compose up -d --build
```

Otwórz **http://localhost/** i utwórz administratora w formularzu pierwszego uruchomienia. Baza zostanie przygotowana automatycznie, dane trafią do trwałych wolumenów, a serwis `backup` otrzyma domyślny harmonogram nocnych kopii.

<details>
<summary><strong>Pełna instrukcja — Docker, HTTPS, backup, aktualizacje i uruchomienie lokalne</strong></summary>

### Szybki start: Docker Compose

Wymagane są Docker i Docker Compose. Polecenie poniżej buduje obraz z bieżącego kodu. Puste <code>SECRET_KEY</code> i <code>JWT_SECRET_KEY</code> powodują wygenerowanie oddzielnych, trwałych kluczy w wolumenie <code>zencrm_data</code>; można też ustawić własne, różne wartości w pliku <code>.env</code>.

~~~bash
docker compose up -d --build
~~~

Otwórz **http://localhost/**. Przy pierwszym uruchomieniu w przeglądarce pojawi się formularz utworzenia administratora. Skrypt startowy przygotowuje bazę automatycznie; nie tworzy konta z domyślnym hasłem. Wolumen <code>zencrm_data</code> przechowuje bazę, a <code>zencrm_uploads</code> przesłane pliki. Serwis <code>backup</code> co noc archiwizuje oba wolumeny (zob. niżej).

Aby wdrożyć nowszy obraz po wykonaniu kopii danych:

~~~bash
docker compose pull zencrm
docker compose up -d --no-build zencrm
~~~

Wolumeny pozostają zachowane. Do przewidywalnych wdrożeń możesz zamiast <code>latest</code> wskazać konkretny tag obrazu, na przykład <code>0.9.1.0</code>.

Obraz dla amd64 i arm64 będzie też dostępny w <code>ghcr.io/zencrm/zencrm</code>.

### HTTPS z Caddy i Let's Encrypt

Plik <code>docker-compose.caddy.yml</code> dodaje Caddy, który sam pobiera i odnawia certyfikat Let's Encrypt. Wymagana jest domena wskazująca na serwer oraz otwarte porty 80 i 443. Ustaw w <code>.env</code>:

~~~bash
ZENCRM_DOMAIN=crm.twojafirma.pl
~~~

i uruchom stos z obydwoma plikami:

~~~bash
docker compose -f docker-compose.yml -f docker-compose.caddy.yml up -d --build
~~~

Nakładka wymaga Docker Compose 2.24 lub nowszego. Zdejmuje publiczny port aplikacji (dostęp jest tylko przez Caddy), ustawia <code>PUBLIC_BASE_URL=https://ZENCRM_DOMAIN</code> i <code>TRUSTED_PROXY_HOPS=1</code>. Jeśli korzystasz z własnego reverse proxy, pomiń nakładkę i ustaw te dwie zmienne samodzielnie.

### Kopie zapasowe i odtwarzanie

Serwis <code>backup</code> według harmonogramu <code>BACKUP_SCHEDULE</code> (domyślnie codziennie o 2:00, strefa <code>TZ</code>) tworzy w katalogu <code>BACKUP_PATH</code> (domyślnie <code>./backups</code>) archiwum <code>zencrm-RRRRMMDD-GGMMSS.tar.gz</code> z całym katalogiem danych (baza, klucze aplikacji w <code>security.sqlite</code>, załączniki, pliki i branding portalu, wygenerowane PDF-y) oraz przesłanymi plikami. Bazy SQLite są kopiowane spójnie przez <code>VACUUM INTO</code> bez zatrzymywania aplikacji i sprawdzane <code>PRAGMA integrity_check</code>. Zachowywanych jest <code>BACKUP_RETENTION</code> najnowszych archiwów (domyślnie 14). Archiwa zawierają klucze, dlatego katalog i pliki są dostępne tylko dla właściciela; kopiuj je też poza serwer (np. <code>rclone</code> lub <code>restic</code>). Polecenia poniżej działają bez nakładki Caddy.

Kopia na żądanie:

~~~bash
docker compose exec backup backup.sh
~~~

Odtwarzanie (zatrzymaj aplikację, odtwórz archiwum, uruchom ponownie):

~~~bash
docker compose stop zencrm
docker compose run --rm backup restore /backups/zencrm-20261003-020000.tar.gz
docker compose start zencrm
~~~

Skrypt najpierw sprawdza archiwum (spójność baz, brak dowiązań symbolicznych) i przygotowuje pliki obok docelowych, a dopiero potem je podmienia; przy błędzie przywraca poprzedni stan. Uruchamiaj aplikację dopiero po komunikacie <code>Restored</code>. Archiwum bez <code>security.sqlite</code> zachowuje bieżące klucze. Poprzednie pliki trafiają do <code>instance/replaced-…/</code> (podkatalogi <code>instance</code> i <code>uploads</code>); aby cofnąć odtworzenie, zatrzymaj aplikację i przenieś ich zawartość z powrotem, a po sprawdzeniu danych usuń ten katalog. Archiwum ze starszej wersji aplikacji zostanie zmigrowane przy starcie; archiwum z nowszej wersji wymaga wdrożenia tej wersji.

### Uruchomienie lokalne

Wymagany jest **Python 3.11 lub nowszy**. Frontend jest serwowany przez Flask i nie wymaga osobnego procesu budowania. Linux może wymagać bibliotek systemowych do PDF, wymienionych w [Dockerfile](Dockerfile).

**Windows PowerShell**

~~~powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:PORT = "5000"
python run.py
~~~

**Linux / macOS**

~~~bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
PORT=5000 python run.py
~~~

Ustaw dwa losowe sekrety o długości co najmniej 32 znaków albo pozostaw je puste, aby aplikacja wygenerowała i zapisała je w katalogu instance. Otwórz **http://localhost:5000/** i utwórz administratora w formularzu pierwszego uruchomienia. Debugowanie lokalne wymaga jawnego <code>FLASK_DEBUG=1</code>.

### Konfiguracja, dane i bezpieczeństwo

| Zmienna | Znaczenie |
| --- | --- |
| <code>SECRET_KEY</code> | Sekret aplikacji Flask. |
| <code>JWT_SECRET_KEY</code> | Oddzielny sekret tokenów logowania. |
| <code>MAILBOX_ENCRYPTION_KEY</code> | Opcjonalny osobny klucz szyfrowania haseł skrzynek, co najmniej 32 znaki; domyślnie używany jest <code>SECRET_KEY</code>. Zachowaj go po podłączeniu kont. |
| <code>MAIL_POLLING_ENABLED</code> | Automatyczne pobieranie poczty po stronie serwera; domyślnie <code>true</code>. W Dockerze dodaj tę zmienną do sekcji <code>environment</code>, jeśli chcesz ją zmienić. |
| <code>DATABASE_URL</code> | Adres bazy SQLAlchemy; domyślnie SQLite. |
| <code>PUBLIC_BASE_URL</code> | Publiczny adres CRM używany w linkach powiadomień, np. <code>https://crm.example.com</code>. Adres zapisany w ustawieniach firmy ma pierwszeństwo. Ustaw go przed włączeniem maili z helpdesku. |
| <code>TRUSTED_PROXY_HOPS</code> | Liczba zaufanych pośredników reverse proxy; ustaw tylko gdy aplikacja nie jest dostępna z pominięciem proxy. Za reverse proxy jest wymagana, inaczej wszyscy klienci dzielą jeden limit prób logowania. |
| <code>PREPARE_DATABASE</code> | Domyślnie <code>true</code>: aplikacja migruje bazę przy starcie. Przy kilku procesach gunicorn uruchom najpierw <code>python seed.py</code>, a procesy startuj z <code>false</code> (tak robi obraz Docker). |
| <code>GUS_API_KEY</code> | Opcjonalny klucz API BIR GUS dla wyszukiwarki firm; klucz zapisany w ustawieniach ma pierwszeństwo. |
| <code>GUS_TEST_MODE</code> | <code>true</code> przełącza wyszukiwarkę GUS na środowisko testowe BIR; domyślnie <code>false</code>. |
| <code>PORT</code> | Port serwera; lokalnie w przykładach 5000, w kontenerze 8080 (Compose wystawia port 80). |
| <code>ZENCRM_VERSION</code> | Opcjonalny identyfikator wersji; obraz Docker ustawia go podczas budowania. |

Przed wdrożeniem nowej wersji wykonaj kopię bazy i katalogu przesłanych plików. Schemat bazy jest wersjonowany migracjami Alembic (<code>migrations/</code>) i aktualizowany przy starcie; instalacje sprzed migracji są jednorazowo uzupełniane i oznaczane wersją bazową. Przed każdą migracją baza SQLite jest kopiowana obok oryginału (<code>*.before-&lt;wersja&gt;.bak</code>), a aplikacja odmawia startu na bazie z nowszej wersji niż własna. Instalację dostępną przez Internet uruchamiaj przez HTTPS i chroń sekrety.

</details>

---

<a id="english"></a>

## 🌍 English

**Less chaos. Stronger relationships. Everything in one CRM.**

ZenCRM is a self-hosted workspace that connects customer records, sales, communication, delivery, and support. Follow a lead through an offer, client conversion, a project or service, and after-sales support. Use each module independently when that suits your team.

### What's new

| Feature | What it brings to your team |
| --- | --- |
| **Personal and team mailboxes** | Read mail over IMAP and send through SMTP inside the CRM. Personal mailboxes stay private to their owner; team mailboxes are shared with team members. |
| **Background email synchronization** | Server-side polling every 5 minutes by default, configurable to 5, 10, 15, 30, or 60 minutes. Manual sync and a batched full INBOX import are also available. |
| **Email on client records** | Incoming and outgoing messages are matched to client and contact email addresses, with mailbox access permissions respected. |
| **A complete mail composer** | Reply, reply all, forward message content, CC / BCC, recipient suggestions, text or HTML signatures, search, and read-status filters. |
| **Visual document studio** | Three starter layouts, formatting and content blocks, CRM and custom fields, automatic A4 preview, and HTML / Jinja2 mode. Search, filter, and duplicate templates. |
| **Company lookup and custom statuses** | Fill company details using a Polish tax ID through GUS or MF, and customize client status names and colors. |

> Mail import covers **INBOX**. **Sent from CRM** contains messages sent inside the app; other provider folders are not imported. Incoming attachments are downloaded on demand and are not automatically included when forwarding. Password or app-password authentication is required; OAuth is not supported.

### From first contact to customer support

| Area | Capabilities |
| --- | --- |
| **Sales** | Clients and contacts, account owners, notes, files, activity history, lead stages, value and probability, Kanban, conversion, lead sources, and a webhook. |
| **Delivery** | Projects, team members, tasks with multiple assignees, priorities and deadlines, a service catalog, delivery progress, meetings, and a calendar. |
| **Communication** | Personal and team email, synchronized read status, signatures, and client correspondence. A compatible Android app (SMS Manager / GoFlow) connects your phone for calls and SMS. |
| **Documents** | Custom document forms, visual templates, preview, PDF generation, and token-based share links. |
| **Support** | Tickets, categories, assignment rules, a public helpdesk with tracking links, and a separately authenticated customer portal. |
| **Customization** | Roles, teams, permissions, custom and required fields, module visibility, branding, avatars, archive and restore, editable translations, and additional languages. |
| **Daily workflow** | Dashboard, reminders, snoozing, app sounds, optional browser push, and SMTP notifications with editable templates and user preferences. |
| **Appearance** | Classic and Modern interface templates, light and dark mode, and photographic record headers in Modern. See the [gallery](#galeria). |

**Documents:** define a form, create a template, preview, generate a PDF, and download it or share a token-based link. Your templates and business data stay in your installation.

**Customer portal:** clients receive a separate login for the modules and records you share. **Public helpdesk:** clients submit a ticket and follow its conversation through a unique tracking link.

### Quick start

Run from the project directory:

```bash
docker compose up -d --build
```

Open **http://localhost/** and create your administrator through the first-run form. The application prepares the database automatically, uses persistent volumes, and includes a scheduled backup service.

<details>
<summary><strong>Full setup guide — Docker, HTTPS, backups, upgrades, local development, and security</strong></summary>

### Quick start: Docker Compose

Docker and Docker Compose are required. The command below builds an image from the current source. Empty <code>SECRET_KEY</code> and <code>JWT_SECRET_KEY</code> values generate separate persistent keys in the <code>zencrm_data</code> volume; you can also set distinct custom values in <code>.env</code>.

~~~bash
docker compose up -d --build
~~~

Open **http://localhost/**. On the first launch, the browser displays a form to create the administrator. The entrypoint prepares the database automatically; it does not create an account with a default password. The <code>zencrm_data</code> volume stores the database and <code>zencrm_uploads</code> stores uploaded files. The <code>backup</code> service archives both every night (see below).

To deploy a newer image after backing up your data:

~~~bash
docker compose pull zencrm
docker compose up -d --no-build zencrm
~~~

The volumes are retained. For predictable deployments, you can replace <code>latest</code> with a specific image tag such as <code>0.9.1.0</code>.

The amd64 and arm64 image will also be available at <code>ghcr.io/zencrm/zencrm</code>.

### HTTPS with Caddy and Let's Encrypt

<code>docker-compose.caddy.yml</code> adds Caddy, which obtains and renews a Let's Encrypt certificate automatically. You need a domain pointing at the server and open ports 80 and 443. Set in <code>.env</code>:

~~~bash
ZENCRM_DOMAIN=crm.example.com
~~~

and start the stack with both files:

~~~bash
docker compose -f docker-compose.yml -f docker-compose.caddy.yml up -d --build
~~~

The overlay needs Docker Compose 2.24 or later. It removes the application's public port (it is reachable only through Caddy) and sets <code>PUBLIC_BASE_URL=https://ZENCRM_DOMAIN</code> and <code>TRUSTED_PROXY_HOPS=1</code>. With your own reverse proxy, skip the overlay and set those two variables yourself.

### Backups and restore

On the <code>BACKUP_SCHEDULE</code> (daily at 02:00 by default, in the <code>TZ</code> time zone) the <code>backup</code> service writes <code>zencrm-YYYYMMDD-HHMMSS.tar.gz</code> to <code>BACKUP_PATH</code> (<code>./backups</code> by default), containing the whole data directory (database, application keys in <code>security.sqlite</code>, attachments, portal files and branding, generated PDFs) and uploaded files. SQLite databases are copied consistently with <code>VACUUM INTO</code> while the application keeps running, and checked with <code>PRAGMA integrity_check</code>. The newest <code>BACKUP_RETENTION</code> archives are kept (14 by default). Archives contain the keys, so the directory and files are accessible to their owner only; also copy them off the server (for example with <code>rclone</code> or <code>restic</code>). The commands below work without the Caddy overlay.

On-demand backup:

~~~bash
docker compose exec backup backup.sh
~~~

Restore (stop the application, restore the archive, start it again):

~~~bash
docker compose stop zencrm
docker compose run --rm backup restore /backups/zencrm-20261003-020000.tar.gz
docker compose start zencrm
~~~

The script verifies the archive first (database integrity, no symbolic links), stages the files next to their targets and only then swaps them in; on failure it puts the previous files back. Start the application only after it prints <code>Restored</code>. An archive without <code>security.sqlite</code> keeps the current keys. The previous files go to <code>instance/replaced-…/</code> (with <code>instance</code> and <code>uploads</code> subdirectories); to undo a restore, stop the application and move their contents back, and delete the directory once the data is verified. An archive from an older release is migrated on start; one from a newer release requires deploying that release.

### Run locally

You need **Python 3.11 or newer**. Flask serves the frontend without a separate build step. On Linux, PDF generation may require the system libraries listed in the [Dockerfile](Dockerfile).

**Windows PowerShell**

~~~powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
$env:PORT = "5000"
python run.py
~~~

**Linux / macOS**

~~~bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
PORT=5000 python run.py
~~~

Set two random secrets of at least 32 characters, or leave them blank so the application generates and stores them in the instance directory. Open **http://localhost:5000/** and create the administrator through the first-run form. Local debugging requires an explicit <code>FLASK_DEBUG=1</code>.

### Configuration, data, and security

| Variable | Purpose |
| --- | --- |
| <code>SECRET_KEY</code> | Flask application secret. |
| <code>JWT_SECRET_KEY</code> | Separate secret for login tokens. |
| <code>MAILBOX_ENCRYPTION_KEY</code> | Optional separate key for mailbox passwords, at least 32 characters. Defaults to <code>SECRET_KEY</code>; changing it after connecting accounts requires migrating their passwords. |
| <code>MAIL_POLLING_ENABLED</code> | Server-side email polling; <code>true</code> by default. In Docker, add it to the service <code>environment</code> to override it. |
| <code>DATABASE_URL</code> | SQLAlchemy database URL; SQLite by default. |
| <code>PUBLIC_BASE_URL</code> | Public CRM address used in notification links, for example <code>https://crm.example.com</code>. The address saved in company settings takes precedence. Set it before enabling helpdesk emails. |
| <code>TRUSTED_PROXY_HOPS</code> | Number of trusted reverse proxy hops; set only when the application cannot be reached around the proxy. Required behind a reverse proxy, otherwise all clients share one login rate limit. |
| <code>PREPARE_DATABASE</code> | <code>true</code> by default: the application migrates the database at startup. With several gunicorn workers, run <code>python seed.py</code> first and start the workers with <code>false</code> (the Docker image does this). |
| <code>GUS_API_KEY</code> | Optional GUS BIR API key for company lookup; a key saved in the settings takes precedence. |
| <code>GUS_TEST_MODE</code> | <code>true</code> switches GUS lookup to the BIR test environment; <code>false</code> by default. |
| <code>PORT</code> | Server port; 5000 in the local examples and 8080 in the container (Compose exposes port 80). |
| <code>ZENCRM_VERSION</code> | Optional version identifier; the Docker image sets it at build time. |

Back up the database and uploaded files before deploying a new release. The schema is versioned with Alembic migrations (<code>migrations/</code>) and upgraded at startup; installations from before migrations are completed once and stamped with the baseline revision. Before every migration a SQLite database is copied next to the original (<code>*.before-&lt;revision&gt;.bak</code>), and the application refuses to start on a database from a newer release. Use HTTPS for an Internet-facing installation and protect your secrets.

Notification SMTP passwords are encrypted with `SECRET_KEY`. Startup preparation (`python seed.py`, also run by the Docker entrypoint) converts existing plaintext settings without changing the password. Preserve the installation secret and its backup; rotating it requires re-encrypting credentials. Existing backups may still contain the old plaintext setting and need protected storage.

Mailbox synchronization shares a database lease between manual requests and periodic polling. A malformed or oversized message is recorded as skipped, while other messages continue importing; the original remains available in your mail provider. Each sync has a 60-second transport deadline and a 64 MiB response budget; completed messages survive later provider failures. Costly mailbox requests are limited per user and to two simultaneous HTTP requests per process. A full synchronization may require another request after the rate limit resets.

Document templates render in an isolated Python subprocess, with a 128 MiB memory cap, a two-second CPU cap, a three-second wall timeout and at most 2 MiB of HTML output. One renderer runs per application process. Windows uses a Job Object and Unix uses resource limits; inability to apply the limits fails closed. Preview requires template creation or editing permission. These limits may reject unusually large or complex templates.

</details>

<a id="dokumentacja"></a>

## 📚 Dokumentacja / Documentation

| Materiał / Resource | Zawartość / Contents |
| --- | --- |
| [Aplikacje / Plugins](PLUGINS.md) | Instalacja, zgody i API / Installation, permissions and API. |
| [Rozwój / Contributing](CONTRIBUTING.md) | Testy, CI i wydania / Testing, CI and releases. |
| [Docker Compose](docker-compose.yml) | Aplikacja, trwałe wolumeny i backup / Application, persistent volumes, and backups. |
| [HTTPS z Caddy](docker-compose.caddy.yml) | Konfiguracja reverse proxy i certyfikatów / Reverse proxy and certificate setup. |
| [Moduły API](app/api/) | Implementacja endpointów CRM / CRM endpoint implementation. |
| [Dockerfile](Dockerfile) | Środowisko uruchomieniowe i biblioteki PDF / Runtime and PDF system dependencies. |
| [Konfiguracja środowiska](.env.example) | Dostępne ustawienia / Environment settings. |
| [GitHub Releases](https://github.com/ZenCRM/ZenCRM/releases) | Wydania i opisy zmian / Releases and release notes. |

Błędy i pomysły zgłaszaj przez [GitHub Issues](https://github.com/ZenCRM/ZenCRM/issues). Zmiany w kodzie możesz zaproponować przez pull request.<br>
Report bugs and ideas through [GitHub Issues](https://github.com/ZenCRM/ZenCRM/issues), or propose code changes in a pull request.

---

<div align="center">

<img src="frontend/logo.png" alt="ZenCRM" width="140">

**Mniej chaosu. Więcej relacji.**<br>
Less chaos. Stronger relationships.

[Wypróbuj demo / Try the demo](https://demo.zencrm.pl/) · [Docker Hub](https://hub.docker.com/r/kosiorekmateusz/zencrm) · [Wróć na górę / Back to top](#)

</div>
