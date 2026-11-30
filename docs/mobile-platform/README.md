# Hoopzaro w App Store i Google Play

## Wspólny backend

`openapi.yaml` definiuje wersję roboczą usług dla webu, iOS i Androida. Klienci wywołują istniejące silniki Props i Simulation Lab przez backend. Dane i limit dzienny zapisuje on we wspólnym PostgreSQL. Funkcje, które liczą symulacje albo pobierają dane, nadal działają po stronie serwera. Redistribucję danych i pola odpowiedzi można dopuścić oddzielnie dla każdego kanału po sprawdzeniu licencji.

Zachowaj tożsamość użytkownika na podstawie potwierdzonego wystawcy i identyfikatora OIDC. Klient natywny używa przeglądarki systemowej, Authorization Code z PKCE i platformowego bezpiecznego magazynu tokenów. Backend weryfikuje issuer, audience, czas ważności i nonce oraz wydaje własny token API. Łączenie dwóch tożsamości wymaga potwierdzenia dostępu do obu kont. Na iOS zweryfikuj wymaganie równoważnej metody logowania według sekcji 4.8. [OAuth dla aplikacji natywnych](https://www.rfc-editor.org/rfc/rfc8252) · [Zasady Apple](https://developer.apple.com/app-store/review/guidelines/)

Zakup lub przywrócenie subskrypcji wiąże się z kontem dopiero po odczycie i weryfikacji StoreKit lub Google Play Developer API. Backend rozlicza odnowienia, anulowanie, zwroty i wygasanie po kanonicznej stronie dostawcy, z idempotencją i rozdzieleniem sandboxa od produkcji. Użytkownik może mieć istniejącą subskrypcję webową albo zakup ze sklepu. ADMIN otrzymuje dostęp decyzją serwera. [Apple StoreKit](https://developer.apple.com/storekit/) · [Google Play Billing](https://developer.android.com/google/play/billing)

Aplikacje użyją APNs i FCM po zgodzie osoby. Rejestracja tokenu instalacji przypisuje go do zalogowanego konta oraz kategorii. Po wylogowaniu usuń mapowanie, a po odmowie uprawnienia systemowego wstrzymaj wysyłkę. Zdarzenia mają wspólny klucz deduplikacji, uwzględniają strefę i preferencje odbiorcy. Treść na ekranie blokady ogranicz do informacji o meczu, wyniku lub statusie zawodnika. [APNs](https://developer.apple.com/notifications/) · [Firebase Cloud Messaging](https://firebase.google.com/docs/cloud-messaging)

## Warunki publikacji

| Obszar | Do zweryfikowania na stagingu i przed recenzją |
| --- | --- |
| Analityka sportowa | Przygotuj do oceny zrzuty oraz demonstrację Props, progów Over/Under, ewentualnych kursów, płatnych treści i wszystkich linków wychodzących. Sprawdź klasyfikację funkcji i krajów dystrybucji. Google wskazuje funkcje wspierające zakłady przy zasadach reklam hazardowych, a Apple ma osobne warunki dla aplikacji oferujących grę na pieniądze. Decyzję o udostępnieniu poszczególnych funkcji uzależnij od wyniku oceny sklepów. [Apple §5.3](https://developer.apple.com/app-store/review/guidelines/#gaming-gambling-and-lotteries) · [Zasady Google Play](https://support.google.com/googleplay/android-developer/answer/9877032?hl=en) |
| Płatności cyfrowe | Dla standardowej dystrybucji planuj StoreKit i Play Billing. Zweryfikuj wyjątki według kraju i programu przed udostępnieniem odnośnika do płatności zewnętrznej. Przetestuj zakup, przywrócenie, anulowanie oraz status po zwrocie. Kwotę i walutę pokazuj według odpowiedzi sklepu. [Apple §3.1](https://developer.apple.com/app-store/review/guidelines/#payments) · [Zasady płatności Google](https://support.google.com/googleplay/android-developer/answer/9858738) |
| Konto i prywatność | Przygotuj usunięcie konta w aplikacji i publiczny adres inicjowania usunięcia dla Google Play. Zweryfikuj kasowanie profilu, preferencji i urządzeń, zasady retencji danych rozliczeniowych oraz cofanie sesji. Uzupełnij App Privacy i Data Safety zgodnie z faktycznym przetwarzaniem danych. [Apple §5.1](https://developer.apple.com/app-store/review/guidelines/#privacy) · [Google Play User Data](https://support.google.com/googleplay/android-developer/answer/10144311) |
| Prawa do danych | Zapisz źródło i prawa dla terminarza, wyników, statystyk, kursów, portretów, logo i znaków NBA, oddzielnie dla sieci WWW, iOS i Androida. Warunki NBA.com ograniczają komercyjne wykorzystanie danych oraz określone użycie związane z hazardem. Przed dystrybucją potrzebna jest potwierdzona licencja lub dostawca z odpowiednimi prawami. [NBA.com Terms of Use](https://www.nba.com/termsofuse) · [Dokumentacja praw dla App Review](https://developer.apple.com/help/app-review/before-submitting-for-review/complete-review/) |
| Beta | Przeprowadź TestFlight i wewnętrzny test Play na kontach i danych testowych. Potem użyj zamkniętego testu Play, jeśli wymaga go typ konta. Dla nowych kont osobistych objętych zasadą Google wskazuje 12 aktywnych testerów przez 14 kolejnych dni. Sprawdź zakupy testowe, awarie sieci, dostępność, rotację, odzyskanie sesji i działanie powiadomień. [TestFlight](https://developer.apple.com/testflight/) · [Testy Google](https://support.google.com/googleplay/android-developer/answer/14151465) |

Punktem odniesienia dla interfejsu pozostają zaakceptowane widoki webowe i referencje PR #212 i #213. Uzgodnij widoki i tryb dystrybucji z Product & Design po sprawdzeniu funkcji wspólnego API.

## Lokalny odczyt konta

`mobile_account_api.py` udostępnia `GET /v1/me`. Używa tych samych reguł ról oraz informacji o warszawskim limicie co web. Odczyt nie zajmuje limitu. W konfiguracji testowej plik JSON wskazany przez `HOOPZARO_MOBILE_API_CONFIG` zawiera `issuer`, `audience`, publiczny zestaw `jwks` i opcjonalną sekcję `access` o tych samych polach reguł co ustawienia webu. Testy generują własne klucze i korzystają z syntetycznych kont.

```sh
python -m pip install -r requirements-mobile-api.txt
python -m uvicorn mobile_account_api:create_app --factory --host 127.0.0.1
```

Endpoint przyjmuje podpisany przez skonfigurowanego wystawcę token `at+jwt` RS256 z odbiorcą API, czasem wydania i wygaśnięcia, kanonicznym identyfikatorem konta w `sub` i zweryfikowanymi informacjami źródłowymi w `oidc`. `POST /v1/session/oidc-code` wydaje ten token po wymianie jednorazowego kodu i weryfikacji ID tokena dostawcy. Sesja trwa do pięciu minut i wygasa najpóźniej razem z tokenem dostawcy. Weryfikacja obejmuje podpis, wystawcę, klienta i nonce. Odpowiedź zawiera token wyłącznie dla API.

W testowym pliku wskazywanym przez `HOOPZARO_MOBILE_API_CONFIG` dodaj sekcję `oidc_exchange` z `issuer`, `token_endpoint`, publicznym zestawem `jwks` dostawcy i `signing_jwk` z prywatnym kluczem API odpowiadającym publicznemu kluczowi w głównym `jwks`. W `clients` ustaw aliasy klientów ze stałymi `client_id` i `redirect_uri`. Opcjonalny `client_secret` jest tylko po stronie serwera, jeśli dostawca wymaga uwierzytelnienia w treści żądania. Brak sekcji pozostawia wymianę wyłączoną. Plik z kluczem trzymaj w magazynie sekretów.

Klient otwiera stronę OIDC w systemowej przeglądarce z `scope=openid`, losowymi state i nonce oraz PKCE S256. Wymuś PKCE S256 w rejestracji klienta u dostawcy. Klient sprawdza state i używa zarejestrowanego redirect URI, po czym przesyła kod, verifier i nonce do API. Zweryfikuj w stagingu, że klient mobilny i web dostają wspólne `iss` i `sub` dla jednego konta. Odnawianie sesji, rotacja kluczy i integracja rzeczywistych aplikacji pozostają do wdrożenia.

`POST /v1/account/deletion-requests` rejestruje wniosek dla konta z sesji. Wymaga świeżego logowania OIDC z podpisanym `oidc.auth_time` z ostatnich pięciu minut i identyfikatora UUID w nagłówku `Idempotency-Key`. Ponowienie zwraca istniejący identyfikator wniosku. Na testowym PostgreSQL użyj migracji `20261130_account_deletion_requests.sql` i ustaw `HOOPZARO_ACCOUNT_DELETION_DATABASE_URL` dla roli `hz_account_deletion_api`. Po ponownym zalogowaniu klient może wywołać `GET /v1/account/deletion-requests`. Odpowiedź zawiera identyfikator, datę przyjęcia w UTC i stan `submitted`. Brak wniosku dla zalogowanego konta daje 404. Status potwierdza przyjęcie wniosku. Wykonanie usunięcia, obsługa rozliczeń i cofnięcie dostępu pozostają kolejnymi etapami.


`DELETE /v1/session` unieważnia bieżący mobilny token API we wszystkich workerach. Ponowiony DELETE z tym samym, nadal niewygasłym tokenem zwraca 204. Na stagingu zastosuj migrację `20261130_mobile_session_revocations.sql` i ustaw `HOOPZARO_MOBILE_REVOCATION_DATABASE_URL` dla roli `hz_mobile_session_api`. Po włączeniu chronione endpointy wymagają tokenu z `jti` UUID i okresem ważności do pięciu minut. Niedostępna baza zwraca 503 dla chronionej operacji. Klient uznaje wylogowanie serwerowe po 204. Wydzielona rola utrzymaniowa może usuwać wygasłe wpisy poleceniem `DELETE FROM public.hz_mobile_session_revocations WHERE expires_at < CURRENT_TIMESTAMP - interval '1 hour'`.


Po decyzji operatora można odłączyć konto od mobilnego API. Na izolowanej bazie zastosuj migrację `20261130_account_mobile_closure.sql` po migracji wniosków. Konfiguracja API `"mobile_deletion_closure": true` wymaga połączenia `HOOPZARO_ACCOUNT_DELETION_DATABASE_URL`. Na wszystkich instancjach API włącz tę samą konfigurację i ten sam magazyn.

Rola `hz_account_deletion_operator` ma prawo wywołać `SELECT public.hz_disable_mobile_account_for_deletion(<request_uuid>)` dla zweryfikowanego wniosku. Wynik jest czasem odłączenia, a pusty wynik oznacza brak takiego wniosku. Ponowienie zachowuje czas pierwszej operacji. Po zatwierdzeniu transakcji aktywne tokeny tego konta zwracają 403 przy chronionych operacjach, a nowe logowanie OIDC także zwraca 403 przed wydaniem tokenu. Wniosek pozostaje w rejestrze. Dalsza realizacja obejmuje web, usunięcie danych konta i rozliczenia subskrypcji.


## Rejestracja powiadomień w testach

`PUT /v1/devices/{installationId}` zapisuje token APNs lub FCM i wybrane kategorie dla konta z sesji. Klient generuje UUID instalacji i wysyła rejestrację po uzyskaniu zgody systemowej. Ponowienie aktualizuje to samo urządzenie. Pusta lista kategorii albo `DELETE /v1/devices/{installationId}` usuwa rejestrację. Przed wylogowaniem lub zmianą konta klient odłącza instalację, używając bieżącej sesji. Konflikt z inną rejestracją zwraca 409. API nie zwraca tokenów urządzeń.

Na izolowanym PostgreSQL zastosuj `20261130_mobile_push_devices.sql` i skonfiguruj `HOOPZARO_MOBILE_DEVICES_DATABASE_URL` dla roli `hz_mobile_devices_api`. Pamiętaj o wygenerowanych tokenach do testów. Użyj tej samej bazy dla rejestracji urządzeń i wniosków o usunięcie, z osobnym loginem dla każdej z ról. Przed włączeniem obu funkcji zastosuj w jednej transakcji `20261130_mobile_push_devices_closure.sql` po migracjach odłączenia konta i rejestracji urządzeń. Odłączenie zatwierdza blokadę mobilnego dostępu razem z usunięciem wszystkich rejestracji konta. Migracja usuwa też rejestracje wcześniej odłączonych kont. Po odłączeniu oczekujące rejestracje tego konta otrzymują 403. Do uruchomienia dostarczania pozostają integracja APNs/FCM i retencja wygasłych tokenów.
