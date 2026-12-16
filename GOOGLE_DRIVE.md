# Google Drive — osobny plugin

Zainstaluj lokalny pakiet `zencrm-google-drive` zgodnie z [instrukcją instalacji](plugins/LOCAL-PLUGINS.md).
Ustaw `PUBLIC_BASE_URL` na publiczny adres CRM.

Administrator wpisuje client ID i client secret w ustawieniach otwartego pluginu
Google Drive. Adres przekierowania w Google Cloud to dokładnie
`https://DOMENA-CRM/plugins-local/zencrm-google-drive/google/callback`. Ustawienia pluginu pokazują ten adres.
Włącz Drive API, a dla eksportu arkuszy także Sheets API. Przy testowym ekranie
zgody dodaj swoje konto jako użytkownika testowego.

Użytkownik udziela osobnej zgody w CRM i łączy swoje konto Google. Plugin używa
zakresu `drive.file`: pokazuje pliki utworzone przez tę integrację, pozwala je
wyszukiwać i przesyłać pliki do 10 MB. Studio raportów zapisuje CSV, a Sheets
tworzy arkusze; obie aplikacje wymagają aktywnego połączenia Drive tego samego
użytkownika. Po powrocie z okna OAuth odśwież widok pluginu.

Plugin zapisuje zaszyfrowane klucze i tokeny domyślnie w `instance/plugins/private.db`.
Przy aktualizacji zachowaj katalog wtyczek i klucz `SECRET_KEY` aplikacji CRM.
Przy przejściu z osobnej usługi zaktualizuj adres powrotu i ponownie połącz konto.

Odłączenie usuwa lokalne połączenie i próbuje unieważnić token w Google. Pliki
pozostają na dysku. Cofnięcie zgody w CRM blokuje dostęp do połączenia; prywatna
zaszyfrowana kopia może pozostać w bazie wtyczek. Przycisk odłączenia służy do
usunięcia połączenia z bazy wtyczek i odwołania tokenu u dostawcy.

Testy używają zastąpionych odpowiedzi Google. Prawdziwego konta ani klienta OAuth
nie autoryzowano podczas wyodrębniania aplikacji.
