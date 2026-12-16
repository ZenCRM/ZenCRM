# Fakturownia jako osobny plugin — przykład wydzielenia

Aktualny kod integracji znajduje się w [plugin-source](../../plugin-source/README.md).
Do instalacji w CRM użyj [lokalnej paczki ZIP](../../plugin-store/plugin_store/packages/zencrm-fakturownia.zip)
zgodnie z [instrukcją](../../plugins/LOCAL-PLUGINS.md).

Ten katalog jest osobnym przykładem. Nie jest importowany ani rejestrowany przez
działający CRM. Nie zmienia obecnej integracji ani paczek sklepu.

Pierwotna Fakturownia została zbudowana jako zaufany adapter hosta: manifest wybiera
operację, a CRM dostarcza jej backend i widok. To ułatwiło użycie istniejących
uprawnień i prywatnych połączeń, ale ZIP nie dodaje niezależnego kodu wykonawczego.
Docelowy samodzielny plugin powinien mieć własny proces i własne wydania.

```text
fakturownia-plugin/
  manifest.json                 # wpis w sklepie, menu Faktury, ikona receipt
  fakturownia_plugin/
    contracts.py                # wąskie interfejsy CRM, sesji, sekretów i HTTPS
    provider.py                 # wyłącznie API Fakturowni
    service.py                  # filtrowanie faktur i kontrola dostępu
    app.py                      # własne HTTP API i serwowanie widoku
    static/index.html           # własny widok, filtry, modal, ustawienia
    static/app.js
    static/style.css
  tests/test_access.py          # izolacja użytkowników i cofnięcie uprawnień
```

## Jak wygląda uruchamianie

CRM → osadzony widok pluginu na osobnej domenie → backend pluginu → Fakturownia.
Backend pluginu → wąskie API CRM: sprawdzenie aktualnej zgody/uprawnień i odczyt
wybranego klienta. Plugin nie dostaje bazy CRM, jego modułów Pythona ani JWT CRM.
Sekrety Fakturowni są w jego własnym szyfrowanym magazynie, osobno dla instalacji
i użytkownika. Własny kontener można potem aktualizować niezależnie od CRM.

`create_app(authenticator, service, crm_origin)` jest punktem złożenia backendu.
Nie ma domyślnego administratora ani domyślnego adaptera akceptującego sesje.
Kod domeny i endpointy są wykonane; warstwa infrastruktury jest celowo wyrażona
interfejsami, a nie atrapą logowania podszywającą się pod produkcyjny OAuth.

## Co już potrafi host, a co trzeba dopisać

Manifest używa istniejącego typu `remote`, `app.page`, `client.detail.tab`, menu
`main` i ikony `receipt`. Podmień domenę `fakturownia-plugin.example.com` przed
instalacją. Przykład ma inne ID niż obecny plugin, więc go nie zastępuje.

Obecny OAuth hosta: zaufany interfejs CRM wywołuje
`POST /api/plugins/apps/<id>/authorize`; backend pluginu wymienia jednorazowy kod
z S256 PKCE i client_secret w `POST /api/plugin-api/v1/oauth/token`. Wąskie RPC
to `POST /api/plugin-api/v1/call`. Nie jest to standardowa strona `/oauth/authorize`.
Istniejący bridge iframe pozwala na RPC, ale **nie wystawia metody OAuth authorize**.
Dlatego dla zintegrowanego logowania trzeba jeszcze dodać ogólny przycisk/flow
łączenia zewnętrznej aplikacji w zaufanym UI hosta. client_secret zostaje na serwerze.

Aktualne `clients.get` zwraca m.in. e-mail, ale nie NIP. API nie udostępnia również
tożsamości/grantu ani uprawnienia `fakturownia.view_all_invoices` zewnętrznej usłudze.
`CrmAuthorization` pokazuje kontrakt docelowy, **nie istniejący endpoint**. Host
powinien wystawić minimalną operację identyfikacji i aktualnych capabilities
(z zatwierdzonym zakresem) oraz opcjonalnie NIP w wersjonowanym kontrakcie klientów.
Backend weryfikuje token pluginu po stronie CRM przed i po zapytaniu do Fakturowni;
sam kontekst iframe, user_id z przeglądarki lub flaga w localStorage nie wystarcza.

Do pełnego uruchomienia pozostają adaptery:

- `Authenticator`: sesja pluginu po OAuth, wygasanie, CSRF dla zapisów; powiązanie
  instalacja/użytkownik/grant tylko z potwierdzonej odpowiedzi serwera CRM.
- `CrmAuthorization`: żywa kontrola tokenu, zgody, capabilities i klienta; odrzuca
  cofniętą zgodę i nie zmienia właściciela sesji. Bez cache długoterminowego.
- `CredentialStore`: szyfrowane własne SQLite/PostgreSQL, klucz szyfrowania poza bazą,
  rewizje połączeń, transakcyjne zapisy i stabilny wolumen kontenera.
- `Transport`: publiczne HTTPS z przypięciem IP po walidacji DNS, weryfikacja TLS,
  brak przekierowań, deadline, limit JSON/PDF, usuwanie sekretów z błędów i logów.
- Odświeżanie/odwoływanie tokenów OAuth, limity żądań, CSP i polityka osadzania,
  obsługa sesji iframe w przeglądarkach blokujących cookies między domenami.

Klucz API wpisywany w ustawieniach trafia do backendu pluginu. Nigdy nie jest
zwracany przez GET, umieszczany w HTML ani przekazywany przez bridge CRM. Transport
Fakturowni dodaje go do żądania serwerowego; nie wolno logować pełnego URL.
Zmiana domeny konta wymaga ponownego podania klucza.

Widok jest prostym, niezależnym przykładem w stylu CRM. Obsługuje listę, filtry,
paginację, modal oraz ustawienia. Przycisk PDF, podsumowania i dokładne odwzorowanie
motywu można przenieść w kolejnym kroku. Bez adapterów przykład nie jest gotowym
kontenerem do wystawienia w internecie; działająca integracja zostaje w CRM.

Testy bez połączeń zewnętrznych:

```powershell
$env:PYTHONPATH = "$PWD/examples/fakturownia-plugin"
.\venv\Scripts\python.exe -m unittest discover -s examples/fakturownia-plugin/tests
```
