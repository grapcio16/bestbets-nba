# Próby kont i subskrypcji Hoopzaro

Logowanie korzysta z istniejącego OIDC. Pierwsze logowanie poprawnie zweryfikowanego użytkownika daje rolę FREE. Administratorzy dostają Premium na podstawie zweryfikowanej tożsamości i ustawień serwera. Ustawienia konta w obecnej wersji obejmują profil i preferencje sesji. Weryfikacja rejestracji i całego procesu usunięcia konta wymaga stagingowego dostawcy tożsamości oraz procedury usunięcia danych w Hoopzaro.

## Limit Player Props dla FREE

1. Utwórz dedykowaną rolę PostgreSQL `hz_props_quota_app` na izolowanej bazie. Zastosuj `migrations/20261129_free_props_daily.sql` uprawnioną rolą migracyjną.
2. W stagingu ustaw `HOOPZARO_PROPS_QUOTA_ENABLED=true`, `HOOPZARO_PROPS_QUOTA_DATABASE_URL` dla roli aplikacyjnej oraz odrębny losowy `HOOPZARO_PROPS_QUOTA_HMAC_KEY` o co najmniej 32 bajtach. Przechowuj hasło i klucz poza repozytorium. Nie zmieniaj klucza między restartami.
3. Z testowego konta FREE uruchom analizę. Otwórz to samo konto w drugiej sesji i ponów analizę. Zaloguj się na inne konto FREE i sprawdź jego niezależny limit. Zaloguj się jako ADMIN i powtórz analizę na kilku zapytaniach.
4. Zmierz zachowanie przy awarii źródła i awarii PostgreSQL. Niewykonane obliczenie zwalnia rezerwację. Porzucona rezerwacja wygasa po trzech minutach. Aplikacja pokazuje wynik po trwałym zatwierdzeniu rezerwacji. Granicą dnia jest północ w Europe/Warsaw.

Tabela przechowuje skrót HMAC konta oraz jedną pozycję limitu, nadpisywaną przy kolejnym dniu użycia. Walidacja po stronie serwera nie wymaga zgody na opcjonalną analitykę. Ustal okres retencji nieaktywnych wpisów i uwzględnij je w procedurze usunięcia konta przed aktywacją publiczną.

## Weryfikacja sandboxa Stripe

Użyj oddzielnego konta testowego, testowego loginu OIDC i produktu z miesięczną ceną 999 centów USD. Istniejący adapter weryfikuje ten parametr i mapowanie do konta przez Checkout. Odbiornik `/stripe/sandbox` sprawdza podpis surowego żądania oraz konto, wersję API i tryb eventu. Odbiornik zapisuje identyfikator zdarzenia, a istniejący proces weryfikacji subskrypcji samodzielnie odczytuje aktualny stan Stripe.

Testy lokalne obejmują uprawnienia, cenę, podpisy HTTP, odrzucone zdarzenia live, fazy subskrypcji, ponowne wykupienie i deduplikację w PostgreSQL. Pełny test na koncie Stripe wymaga danych z izolowanego sandboxa. Wykonaj w nim zakup kartą testową, ponowną weryfikację, anulowanie, wygaśnięcie i ponowny zakup. Zmiana dostępu w aplikacji publicznej wymaga oddzielnego wydania.
