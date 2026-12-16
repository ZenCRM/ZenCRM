# Integracje biznesowe

W sklepie CRM dostępne są Slack, n8n, Fakturownia, Brevo, WooCommerce,
Base / BaseLinker i Google Sheets. Każda integracja ma własny widok i ikonę
w głównym menu. Administrator może przenieść widoki do grupy aplikacji
i zmienić ikonę w ustawieniach instalacji po wyłączeniu aplikacji.

Integracje w wersji 2.1.0 są lokalnymi paczkami ZIP. Sklep jest repozytorium;
CRM pobiera kod i uruchamia backend oraz widoki pluginu w swoim procesie.
Nie jest potrzebny dodatkowy kontener. Kontrakt i instalacja:
[LOCAL-PLUGINS.md](LOCAL-PLUGINS.md). Źródła: `plugin-source/zenplugins/`.

Administrator akceptuje kod zaufanego autora, zatwierdza odbiorców i zakresy,
a użytkownik udziela własnej zgody. Klucze API podaje się w ustawieniach pluginu.
Są szyfrowane lokalnie w `instance/plugins/private.db` kluczem wyprowadzonym
ze stabilnego `SECRET_KEY` CRM. Zachowaj cały wolumen danych CRM. Stare połączenia
nie są przenoszone; skonfiguruj integracje ponownie. Kod Python nie jest sandboxem
— instaluj tylko paczki zaufanych autorów.

| Integracja | Dostępne funkcje | Ustawienia |
|---|---|---|
| Slack | Ręczne powiadomienie, zdarzenia klientów | Incoming webhook Slack |
| n8n | Ręczne uruchomienie, zdarzenia klientów | Produkcyjny webhook HTTPS, opcjonalnie nagłówek `Authorization: Bearer TOKEN` |
| Fakturownia | Wszystkie faktury konta (uprawnienie roli/zespołu) lub faktury klienta, numer/status/daty, stronicowanie, szczegóły i pozycje w modalu, PDF | Adres `https://konto.fakturownia.pl`, klucz API; klient dopasowany przez NIP lub e-mail |
| Brevo | Wybór listy i dodanie wskazanego kontaktu | Klucz API; e-mail klienta |
| WooCommerce | Historia zamówień, również gościa | Główny adres sklepu HTTPS, consumer key i secret z dostępem do odczytu; e-mail klienta |
| Base / BaseLinker | Zamówienia klienta, katalog produktów, stany | Klucz API; e-mail klienta przy zamówieniach |
| Google Sheets | Eksport raportu z 9 modułów lub wybranych klientów do nowego arkusza | Zgoda i osobiste połączenie Google Drive; włączenie Sheets API w tym samym projekcie Google |

Widok **Faktury** w Fakturowni jest dostępny w menu integracji oraz w karcie
klienta. Użytkownik z uprawnieniem po otwarciu integracji widzi domyślnie **Wszystkie faktury**
ze swojego połączonego konta, również dla kontrahentów spoza CRM. Może przełączyć
widok na **Wybrany klient**. W karcie klienta widok zawsze dotyczy tego klienta.
Wybór klienta automatycznie pobiera pierwszą stronę. Można wyszukać
dokładny numer dokumentu, wybrać status oraz zakres dat wystawienia (obie daty).
Bez dat pobierane są wszystkie okresy; lista jest sortowana od najnowszych,
po 25 dokumentów. Kliknięcie numeru lub **Szczegóły** otwiera modal z nabywcą,
sprzedawcą, pozycjami, kwotami i terminem płatności. Przycisk **PDF** pobiera
dokument po ponownej kontroli dostępu. Bez dodatkowego uprawnienia pracownik
widzi faktury przypisanych klientów. Widok pełnego konta można nadać przez
**Ustawienia → Uprawnienia → rola lub zespół → Fakturownia · wyświetlanie wszystkich faktur → Zezwól**
(`fakturownia.view_all_invoices`). Domyślnie jest wyłączony dla wszystkich ról
poza administratorem. Obowiązują standardowe reguły zespołów CRM; zakaz zespołu
ma pierwszeństwo. Uprawnienie obejmuje listę, szczegóły i PDF połączonego przez
użytkownika konta Fakturowni. Zgoda na plugin i własne połączenie nadal są wymagane.
Serwer sprawdza uprawnienia ponownie po odpowiedzi dostawcy, także dla szczegółów
i PDF. Nagłówki, tabela, przyciski, kafelki i kolory widoków integracji korzystają
z elementów i motywu CRM. Podsumowanie dotyczy bieżącej strony, nie całego konta.
Aktualizacja widoku nie zmienia manifestu ani istniejących zgód. Wymaga aktualizacji
kodu/obrazu **CRM**; samo odświeżenie kontenera sklepu ZenPLUGINS nie wystarczy.

Automatyczne zdarzenia Slack/n8n wymagają osobnego procesu:
`python -m app.plugins.worker` (w Docker Compose usługa plugin-worker z profilem plugins).
Dostarczenie ma ponawianie i identyfikator `delivery_id` w n8n: automatyzacje
powinny odrzucać powtórzony identyfikator. Test połączenia Slack/n8n wysyła
wiadomość testową lub uruchamia webhook. API dostawców może wymagać płatnego
planu lub uprawnień — błędy pokazuje widok integracji.

## Pliki i paczki w ZenPLUGINS

Panel administratora → aplikacja → **Pliki i paczki aplikacji**. Wybierz wersję,
rodzaj pliku i dodaj ZIP, instrukcję PDF/TXT/MD/JSON lub grafikę PNG/JPG/WEBP.
Limit: 5 MB/pliki, 20 plików/wersję, 50 MB/aplikację. Opublikowane pliki są
publiczne. Ukrycie aplikacji lub wycofanie wersji blokuje ich pobieranie.

ZIP musi zawierać w katalogu głównym manifest.json identyczny z manifestem
wybranej wersji. Archiwum nie może zawierać dowiązań, ścieżek nadrzędnych,
bezwzględnych ani szyfrowanych plików. Sklep kontroluje sumę SHA-256 i limity
archiwum. Nie rozpakowuje i nie uruchamia kodu. Także CRM importuje jedynie
manifest — kod adapterów wdraża się w oddzielnym runtime.

Źródła 12 aplikacji są dostępne w paczkach sklepu w wersji 2.0.0.
Odświeżenie paczek i walidatora:
`python tools/build_plugin_packages.py --base-url https://DOMENA-RUNTIME`.
Wdrożenie nowego kontraktu wymaga jednokrotnej aktualizacji hosta CRM i instalacji
manifestów zewnętrznych aplikacji. Dalsze zmiany adapterów i widoków wdraża się w oddzielnym
runtime. Import manifestu do CRM rejestruje aplikację; nie uruchamia kontenera.
