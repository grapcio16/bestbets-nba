# Hoopzaro na niezależnym hoście

## Lokalny staging

```sh
docker compose -p hoopzaro-staging up -d --build --wait
mkdir -p work
docker compose -p hoopzaro-staging cp proxy:/data/caddy/pki/authorities/local/root.crt work/staging-ca.crt
curl --cacert work/staging-ca.crt https://localhost:8443/_stcore/health
```

Caddy udostępnia aplikację na `https://localhost:8443` przy pomocy lokalnego CA i przekierowuje HTTP z portu 8180. Port Streamlit 8501 jest prywatny w sieci Compose. Ustawienia domyślne wiążą oba porty proxy z interfejsem loopback. Healthcheck łączy się ze Streamlit wewnątrz kontenera. Pełny smoke sprawdza przejście przez proxy, ładowanie komponentu, nawigację do Ustawień oraz osobne połączenia `wss://…/_stcore/stream`.

```sh
python -m pip install playwright==1.65.2
python -m playwright install chromium
python scripts/check_self_host.py --ca work/staging-ca.crt --screenshot work/settings.png
```

Dla zdalnego stagingu ustaw w kopii `.env.example` nazwę hosta oraz odpowiadający jej HTTPS URL. Na samodzielnym VPS ustaw porty 80 i 443 oraz jawny adres nasłuchu. Caddy zarządza TLS według nazwy hosta i utrwala certyfikaty w wolumenie `proxy-data`. Na Railway lub Render uruchom bezpośrednio Dockerfile za ich proxy. Przekaż `STREAMLIT_SERVER_PORT` zgodny z portem wskazanym przez platformę, `STREAMLIT_BROWSER_SERVER_ADDRESS` zgodny z publicznym hostem i ustaw `/_stcore/health` jako ścieżkę healthcheck.

## Konto, sesje i Tracker

- Użyj jednego procesu Streamlit. Stan interakcji jest pamięcią procesu przypisaną do WebSocket. Po wymianie procesu klient łączy się ponownie i może stracić stan ekranu. Zachowaj stabilny sekret cookie i ten sam OIDC issuer. Przy wielu replikach zaplanuj affinity dla WebSocket, żądań komponentów, załączników i OIDC.
- Dodaj do OIDC dokładny stagingowy URL `/oauth2callback`. Zapisz dane z szablonu `secrets.toml.example` poza repozytorium z odczytem dla UID/GID 10001. Ustaw `HOOPZARO_SECRETS_FILE` i uruchom `docker compose -f compose.yaml -f deploy/self-host/compose.auth.yaml up -d --build --wait`. Wykonaj logowanie, wylogowanie, zmianę konta i próbę wejścia do Premium jako FREE oraz ADMIN na kontach testowych.
- Do testów Trackera wprowadź `TRACKER_DATABASE_URL` do osobnej bazy PostgreSQL lub izolowanej gałęzi Neon i użyj jej dotychczasowych uprawnień aplikacyjnych. Zweryfikuj odczyt prognoz, prognoz zawodników i statusu Trackera. Dotychczasowy harmonogram GitHub Actions zachowuje własne połączenie. Wolumen `app-data` zachowuje lokalny fallback SQLite na potrzeby lokalnego uruchomienia.
- Jednorazowa kontrola łączności PostgreSQL jest niezależna od healthcheck procesu. Przed przeniesieniem ruchu potwierdź stan i świeżość zapisów na tym samym źródle, na którym działa obecny Tracker. Platforma uruchamia standardowy komponent Streamlit i tryb minimalnego toolbara, więc proxy nie wprowadza nakładek Community Cloud.

Ten sam workflow używa lokalnego dostawcy OIDC z jednorazowymi kluczami oraz izolowanego PostgreSQL. Przechodzi przez callback Streamlit, zmianę konta Free na Admin, odświeżenie i wylogowanie. Potwierdza odczyt testowej prognozy Trackera przez rolę bazodanową z prawem odczytu i dostęp do podsumowania wyłącznie dla administratora. Zapisuje zrzuty ustawień i `oidc-session.json`. Akceptacja zewnętrznego stagingu obejmuje również testy z jego docelowym dostawcą OIDC i bazą Neon.

## Wydanie i rollback

1. Zapisz SHA zweryfikowanego kodu, identyfikator bieżącego obrazu, użyte pliki Compose, publiczny URL i wersję schematu. Zachowaj działający obraz opisany SHA lub digestem do rollbacku.
2. Wystartuj nowy obraz na stagingu. Zmierz zimny i ciepły start iframe, p95 dla HTTPS i liczbę aktywnych sesji. `check_self_host.py` rozpoczyna sesje równolegle i podaje czasy gotowości iframe oraz ustawień dla każdej sesji. Wszystkie połączenia WebSocket muszą pozostać otwarte do końca tej próby. Zmierz też pamięć przy równoległych analizach przed doborem rozmiaru instancji. Odczyt Trackera i test OIDC są częścią akceptacji.
3. Przy błędzie ustaw `HOOPZARO_IMAGE` na poprzedni, dostępny lokalnie obraz i wykonaj `docker compose up -d --no-build --pull never --wait`. Przywróć odpowiadającą wersję konfiguracji z kroku 1. Zachowaj wolumeny proxy, bazę i sekrety. Powtórz smoke, logowanie i odczyt Trackera. Użytkownicy mogą potrzebować ponownego połączenia WebSocket.
4. Jeśli późniejsze wydanie zmieni schemat danych, używaj migracji zgodnych z poprzednim obrazem i ćwiczenia na gałęzi testowej. Przywracanie bazy wymaga osobnej decyzji i zachowania zapisów powstałych po migracji.

Workflow `v12-self-host-qa` ćwiczy wymianę i przywrócenie obrazu na testowym Compose. Sprawdza identyfikator przywróconego obrazu, zachowanie pliku w wolumenie `app-data`, ten sam kontener proxy oraz HTTPS i nowe sesje WebSocket po rollbacku. Wyniki zapisuje w `rollback.json` i `rollback-timings.json`.

## Porównanie kosztów, 29 listopada 2026

Wymagania Hoopzaro obejmują proces działający stale, połączenia WebSocket, HTTPS i wyjście do Neon oraz źródeł sportowych. Aplikacja korzysta z pandas, NumPy, wykresów i OCR. Rozmiar obrazu Docker nie określa zapotrzebowania na RAM. Punktem startowym jest 2 GB RAM na zarządzanym serwisie albo 4 GB na VPS, gdzie system i proxy współdzielą zasoby.

Smoke Compose zapisuje w `timings.json` zużycie pamięci, CPU i liczbę procesów osobno dla aplikacji i Caddy. Pomiar odbywa się po załadowaniu Ustawień, przy trzech otwartych sesjach WebSocket.

`workload.json` obejmuje osobny pomiar w kontenerze aplikacji. Równolegle ruszają trzy analizy Props z syntetyczną historią i trzy odczyty wygenerowanego obrazu przez Tesseract. Raport zawiera czasy każdej operacji, łączny czas CPU kontenera i najwyższy odczyt pamięci z próbkowania co 25 ms. Wartości `memory_peak_before_bytes` i `memory_peak_after_bytes` pokazują też szczyt cgroup od uruchomienia kontenera. Scenariusz mierzy silniki bez ruchu do dostawców danych i osobno od przeglądarkowego pomiaru opóźnień.

Obraz ustawia `OMP_THREAD_LIMIT=1`, żeby jednoczesne procesy Tesseract nie konkurowały o dodatkowe wątki OpenMP. Zmianę wartości warto zweryfikować tym samym testem na docelowej liczbie vCPU.

| Dostawca | Koszt miesięczny | Dopasowanie |
| --- | --- | --- |
| Hetzner | CX23 2 współdzielone vCPU i 4 GB od 5,49 EUR netto w publicznym cenniku dla nowych zamówień w Niemczech, przy ograniczonej dostępności. Publiczny IPv4 i kopie mogą podnieść koszt. | Bezpośrednie uruchomienie Compose z Caddy. Aktualizacje VPS, monitoring i kopie wymagają obsługi. [Cennik](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/) · [Dostępność](https://www.hetzner.com/cloud/cost-optimized/) |
| Railway | Hobby od 5 USD. Zasoby 10 USD za GB RAM, 20 USD za vCPU i 0,05 USD za GB transferu wychodzącego. Średnie 0,75 GB RAM i 0,10 vCPU przy 10 GB transferu to około 10 USD, z wykorzystaniem kredytu planu. | Zarządzane TLS i WebSocket. Mierz średnie zużycie na włączonej usłudze. [Cennik](https://docs.railway.com/pricing) · [Sieć](https://docs.railway.com/networking/public-networking/specs-and-limits) |
| Render | Starter 7 USD za 512 MB, wariant `1c-2g` 25 USD miesięcznie za 1 CPU i 2 GB RAM. | Zarządzane TLS i WebSocket. Stały koszt opcji z 2 GB upraszcza rozliczenia. [Cennik](https://render.com/pricing) · [Rozmiary i ceny](https://render.com/articles/set-up-self-hosted-github-actions-runners-on-render) · [WebSocket](https://render.com/docs/websocket) |

Stawki nie obejmują opłat Neon i podatków rozliczanych dla konkretnego konta. Jako punkt wyjścia do weryfikacji Compose pasuje Hetzner 4 GB, a do płatnego stagingu bez utrzymania VPS pasuje Railway z limitem zużycia. Wybór instancji produkcyjnej zależy od pamięci, obciążenia analiz i lokalizacji obecnej bazy.
