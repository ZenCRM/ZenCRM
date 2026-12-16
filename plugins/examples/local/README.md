# Moi klienci

Przykładowa wtyczka lokalna wyświetla klientów dostępnych dla zalogowanej osoby.
Wyszukiwanie po nazwie działa na wszystkich dostępnych rekordach. Jedna strona
mieści 25 klientów. Puste wyszukiwanie przywraca pełną listę.

## Instalacja

1. W katalogu głównym ZenCRM uruchom w środowisku projektu
   `python tools/build_plugin_packages.py`. Skrypt buduje również paczki sklepu.
2. Włącz aplikacje w ustawieniach CRM. W Zarządzaniu aplikacjami wgraj
   `generated/my-client-summary.zip`. Kod Pythona działa z uprawnieniami CRM,
   dlatego przed zatwierdzeniem sprawdź źródła.
3. Zatwierdź zakresy `app.identity` i `clients.read`, wybierz użytkowników i włącz aplikację.
4. Jako wskazany użytkownik dodaj aplikację do swoich, zaakceptuj dostęp i otwórz widok.

## Kod

Widok `/view` korzysta z SDK do pobierania danych z `/api/clients`.
Backend wywołuje operację `clients.list` z parametrami `page`, `limit` i `search`.
Nie wymaga dodatkowego serwera ani klucza API.
