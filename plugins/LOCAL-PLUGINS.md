# Lokalne pluginy ZenCRM — package API 1

Sklep przechowuje katalog, manifesty i paczki ZIP. CRM pobiera paczkę i uruchamia ją
we własnym procesie. Każda instalacja CRM ma własny kod, dane i klucze integracji.
Sklep nie otrzymuje tokenów CRM ani kluczy Fakturowni czy Google. Dodatkowy kontener
`plugin-runtime` nie jest potrzebny.

## Instalacja i aktualizacja

1. Włącz aplikacje w Opcjach CRM i ustaw adres sklepu, np. `https://plugins.zencrm.pl`.
2. Pobierz katalog, otwórz szczegóły i zaakceptuj uruchomienie kodu zaufanego autora.
3. Pobierz paczkę do CRM. W Zarządzaniu aplikacjami wybierz zakresy i użytkowników,
   zatwierdź instalację i włącz aplikację.
4. Użytkownik udziela zgody i otwiera własny widok pluginu z menu. Klucze integracji
   podaje w jego ustawieniach.

Można również wgrać ZIP ręcznie w Zarządzaniu aplikacjami. Manifest nie uruchamia
kodu — trzeba dostarczyć paczkę. Przed aktualizacją wyłącz plugin. Aktualizacja
unieważnia zgody i subskrypcje; ponownie zatwierdź zakresy i włącz plugin.
W integracjach ze zdarzeniami (Slack, n8n) po ponownym udzieleniu zgody zapisz
ustawienia zdarzeń, aby odtworzyć subskrypcje. Zachowane klucze pozostają dostępne.
„Zapisane wersje” pozwalają przywrócić poprzednią paczkę. Dane pozostają zachowane;
cofnięcie kodu nie cofa zmian danych pluginu. Autor musi zachować ich kompatybilność.

Wersja 2.1.0 dotychczasowych aplikacji jest pierwszą lokalną paczką. Wersje 2.0.0
były aplikacjami z zewnętrznym backendem; numerów opublikowanych wersji nie nadpisujemy.
Nie ma migracji danych ze starego runtime lub z dawnych integracji zaszytych w CRM.
W lokalnych pluginach należy ponownie skonfigurować połączenia.

## Własna paczka

Minimalny działający przykład: `plugins/examples/local/`. ZIP ma w katalogu głównym:

```text
manifest.json
plugin/
  __init__.py        # create_plugin(host) -> Flask
  static/           # własne JS, CSS, SDK, grafiki
```

Manifest deklaruje `type: local`, `package_api: 1`, `entrypoint: plugin:create_plugin`,
zakresy, lokalne ścieżki widoków, menu i ikony. Fabryka tworzy osobną aplikację Flask,
której trasy nie są rejestrowane w CRM. Importy wewnątrz paczki muszą być względne,
np. `from .service import run`. Nie importuj modeli ani modułów `app`.
Zależności dostępne w CRM można używać; instalator nie wykonuje `pip`, skryptów
instalacyjnych ani poleceń z manifestu. Plugin wymagający dodatkowych bibliotek
wymaga wcześniejszego przygotowania obrazu CRM przez administratora.

Budowanie gotowych integracji: `python tools/build_plugin_packages.py`. Paczki są
w `plugin-store/plugin_store/packages/`. Przykład [Moi klienci](examples/local/README.md) powstaje w `generated/my-client-summary.zip`.

Własne zakresy nie wymagają zmiany rdzenia. Użyj `plugin.ID.nazwa`, np.
`plugin.my-client-summary.export`, i wpisz jego czytelny opis w manifeście:
`"scope_descriptions": {"plugin.my-client-summary.export": "Eksport klientów"}`.
Zakres musi być w `scopes`; backend sprawdza go przez `ctx.require(...)`.
Zakresy danych CRM, np. `clients.read`, zachowują znaczenie określone przez hosta.

## SDK serwera

- `host.current()` — bieżący, sprawdzony kontekst użytkownika.
- `ctx.call(operation, params)` — ogólne operacje `clients.list/get/update`,
  `tasks.list`, `reports.summary/aggregate/capabilities`, `storage.*`, `app.config.get`.
  Sprawdzenie dostępu odbywa się przy każdym wywołaniu.
- `ctx.require(scope)`, `ctx.check()`, `ctx.audit(action)`.
- `ctx.vault.get(owner, key)`, `put(owner, key, value, revision)`, `delete(owner, key)` —
  szyfrowany lokalny magazyn; właściciel danych użytkownika to `ctx.owner`.
- `ctx.subscription(event, enabled)` — tylko zdarzenia wymienione w manifeście.
  Obsługa: `app.extensions['zencrm.on_event'] = handler`. Handler otrzymuje zdarzenie;
  `ctx.client(entity_id)` ponownie sprawdza dostęp i aktywną dzierżawę dostarczenia.
- `host.base_path`, `host.base_url`, `host.app_id`, `host.manifest`.

Publiczne ścieżki GET muszą być wpisane w `public_routes`; są przeznaczone np. dla
OAuth. Nie mogą zwracać prywatnych danych bez własnej jednorazowej autoryzacji.
Google Drive używa jednorazowego stanu, PKCE i ciasteczka HttpOnly; adres powrotu
pokazany jest w ustawieniach pluginu.

## SDK przeglądarki

`ZenPlugin({hostOrigin}).ready()`, `.call(operation, params)`, `.http({path, method,
body, upload})`, `.navigate(view)`, `.resize(height)`. Ścieżka HTTP zaczyna się od
`/api/` i jest obsługiwana wyłącznie przez backend bieżącej paczki. Odpowiedź zawiera
`status`, `content_type` i `data` w base64 (JSON, PDF i pliki binarne).
Upload: `{name, data}` w base64, maksymalnie 10 MB. CRM nie przekazuje swoich ciastek,
JWT ani dowolnych nagłówków do pluginu. Widoki są w iframe bez `allow-same-origin`;
most sprawdza konkretne okno, kanał i aktualną sesję użytkownika.

## Granica bezpieczeństwa i trwałość

Lokalny Python działa z uprawnieniami procesu CRM. Uprawnienia SDK i iframe chronią
przepływ danych przez udokumentowany interfejs; **nie stanowią sandboxa dla kodu
Python**. Instaluj tylko paczki z zaufanego źródła, po przeglądzie kodu. Obce,
niezaufane pluginy wymagają osobnego procesu/kontenera i mocniejszej izolacji.
SHA-256 wykrywa uszkodzenie i zmianę paczki; nie jest podpisem potwierdzającym autora.

Kod i szyfrowana baza pluginów są domyślnie w `instance/plugins`. W Dockerze obejmuje
je istniejący wolumen `zencrm_data:/app/instance` i kopia danych CRM. Zachowaj stabilny
`SECRET_KEY` oraz cały wolumen. Odinstalowanie wyłącza dostęp, lecz nie usuwa danych
i zapisanych wersji. Opcjonalnie ustaw `PLUGINS_DIRECTORY` na inny trwały katalog.
Zdarzenia przetwarza kolejka wewnątrz CRM; osobny `plugin-worker` pozostaje opcją.
Jeśli używasz tylko osobnego workera, ustaw `PLUGINS_WORKER_ENABLED=false` w web CRM.

SDK ma wersję 1; zmiany łamiące kontrakt wymagają nowej wersji. Rozwój integracji
odbywa się w paczkach i nie wymaga dopisywania nazw providerów ani ich tras do hosta.
