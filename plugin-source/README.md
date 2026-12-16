# Źródła paczek pluginów ZenCRM

To jest katalog źródeł do budowania lokalnych paczek ZIP, a nie serwis do wdrożenia.
Nie uruchamiaj dodatkowego kontenera. `python tools/build_plugin_packages.py`
tworzy 12 paczek w `plugin-store/plugin_store/packages/`.

Kod `zenplugins/` jest pakowany jako `plugin/`; fabryka `create_plugin(host)` tworzy
osobną aplikację Flask ładowaną przez CRM. Kod nie importuje modułów CRM. Widoki,
CSS, JavaScript i backendy integracji należą do paczek. Stara fabryka `create_app`
pozostaje jako pomocniczy adapter do testów wcześniejszego kontraktu zdalnego;
fabryka lokalna nie używa PKCE ani tokenów do połączenia z CRM.

Kontrakt, instrukcja instalacji i własny przykład: [LOCAL-PLUGINS.md](../plugins/LOCAL-PLUGINS.md).
