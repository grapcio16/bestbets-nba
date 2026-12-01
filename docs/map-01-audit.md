# MAP-01A · porównanie prognoz na wspólnych danych

Narzędzie działa na lokalnym eksporcie archiwum. Polecenie `python -m v8_shadow.map01_audit export.json` odczytuje wyłącznie plik. Wymagane są `v7_rows`, `v8_rows` i `asof` z jawną strefą. Opcjonalne `models` wybiera wersje przed oceną. Format wierszy odpowiada istniejącemu scorecardowi. Opcjonalne `boxscores` zawiera wyłącznie zweryfikowane wyniki z oryginalnym `collected_utc`. Eksport powinien obejmować całą zadeklarowaną próbę i osobno oznaczać presezon, sezon regularny, play-off, przesunięcia i dogrywki, gdy istnieją wiarygodne metadane.

## Wynik i zasady chronologii

- `common_fixture` obejmuje wszystkie zadeklarowane modele, zgodny identyfikator, UTC tipoff, drużyny i rozliczony finał. Raportuje brakujące wersje, rozkład czasu od archiwizacji do tipoff, trafność, Brier, log loss, MAE, RMSE i signed bias dla wyniku, totalu i różnicy.
- `same_cutoff_and_snapshot` wymaga jawnego `evidence_cutoff` oraz takiego samego `snapshot_sha256` zabezpieczonego w momencie zapisu. Raport V8 przesyła zegar jako `report.forecast_time_utc`. Sam zegar archiwizacji V7 potwierdza, kiedy pojawił się rekord. Pokrycie czasu i skrótu jest raportowane oddzielnie. Audyt źródła i integralności manifestu wciąż są potrzebne.
- `offline_benchmarks` porównuje średnią punktów drużyny oraz Elo z ustalonym z góry K=20 i przewagą gospodarza 65. Średnia potrzebuje co najmniej pięciu obserwowanych meczów obu drużyn. Baseline prawdopodobieństwa dla średniej używa odsetka wygranych gospodarza z wygładzeniem Laplace’a. Elo punktuje wyłącznie zwycięzcę i prawdopodobieństwo. Wszystkie wersje w porównaniu benchmarkowym mają te same mecze. Trening widzi wcześniejsze rozliczalne wyniki dostępne na wspólny cutoff i wyklucza identyfikator badanego meczu, także w przypadku przesunięcia.
- Do metryk tempa, składu, minut, stawek graczy i kwart potrzebny jest osobny, zweryfikowany eksport. Do osobnych wyników sezonu, OT i przełożonych meczów potrzebne są metadane terminarza i wyników. Lokalny audyt nie uzupełnia braków szacunkami.

## Odczyt poprzedniego scorecardu

[Actions 46683309422](https://github.com/grapcio16/bestbets-nba/actions/runs/46683309422) z 1 grudnia opublikował 9 zweryfikowanych finałów V8.01 i 40 V8.02. V8.03 nie występuje w zestawie. Porównania z V8.02 mają następujące liczebności i odsetki trafień.

| Druga wersja | Wspólne mecze | Trafność V8.02 | Trafność drugiej wersji | MAE totalu V8.02 | MAE totalu drugiej wersji |
|---|---:|---:|---:|---:|---:|
| V7.2 | 40 | 55,00% | 57,50% | 15,64 | 14,99 |
| V7.4 | 40 | 55,00% | 52,50% | 15,64 | 14,61 |
| V7.5 | 39 | 56,41% | 51,28% | 15,68 | 14,14 |
| V7.6 | 39 | 56,41% | 53,85% | 15,68 | 14,06 |

Raport zawiera agregaty per para. Wiersze są potrzebne do ponownego wyliczenia przecięcia wszystkich pięciu wersji i sprawdzenia identycznych cutoffów. Odtworzenie liczb podanych w #230 jest częściowe. Powyższe pary dokumentują różne wielkości próby i diagnostykę błędów totalu. Porównania nie nadają się do wyboru wersji dla produkcji.

## Audyt ścieżek i propozycja kontraktu #230

| Ścieżka | Stan na #225 `41ff5d2` i / lub gałęziach badawczych | Następny adapter |
|---|---|---|
| V7.2 i V7.4 · przyszłe wyniki, total, spread, Flow i Tracker | `_game_simulation` i `build_automatic_forecasts` opierają wynik na historii drużyn. Injury Guard odfiltrowuje projekcje graczy osobno | Jeden snapshot do wejścia drużynowego i graczy. Dopasowanie wpływu dostępności osobno dla każdej wersji |
| V7.5 · drużyna, Player Simulations, Scenario Builder | Dostępny jest kontekst przy świeżym raporcie i pokryciu minut. Wiersze graczy mają statusy i są filtrowane. Scenariusz zespołowy nadal korzysta z istniejącej symulacji wyników | Aktualność snapshotu przy każdym żądaniu, bilans 240 minut, jawne scenariusze GTD, ograniczenia ręcznej edycji |
| V7.6 Shadow | Dziedziczy kontekst V7.5 i koryguje założenie własnego parkietu. Ma osobny klucz | Wspólny cutoff i snapshot z V7.5, zachować osobne identyfikatory i porównać wersje bez zmiany flag |
| V8.02 i V8.03 Shadow | Odrębne modele drużynowe. V8.03 ma wspólny model tempa i efektywności oraz odcięcia obserwacji. Oba pobierają historię drużyn bez składu graczy | Dotychczasowy V8.03 jako podstawa dla shrinkage i matchup. Dostępność jako dodatkowy, testowany blok modelu |
| Kwarty i Match Intelligence | Quarter Shadow opiera się na wynikach bazowych V7 oraz modelu podziału na cztery kwarty. Przyszłe karty/wnioski muszą dziedziczyć stan modelu, z którego pochodzą | Gdy istnieją wspólne trajektorie, rozdzielić regulację i OT oraz potwierdzić sumę w każdej. Osobno przetestować pokrycie wszystkich widoków Team Comparison oraz Match Intelligence |
| Player Intelligence #207 | `build_snapshot` utrwala roster, zegary, raport i skrót. Silniki rotacji w badaniach obsługują OUT i budżet 240 minut | Wykorzystać istniejący snapshot, dopisać pochodzenie potwierdzonych/przewidywanych starterów, pokrycie zespołów i przypadki GTD. Historyczne Player Props pozostają oddzielną ścieżką |

Do uzgodnienia z Platform i QA. Wspólny, niezmienny manifest wejściowy obejmuje kanoniczne identyfikatory gry i dostawcy, drużyny i UTC tipoff, cutoff UTC, publikację i obserwację źródła, kwalifikację stable ID, pokrycie, stan świeżości, status starterów i jawne założenia. Numer formatu i skrót obejmują dane wejściowe. Wersja silnika, transformacje cech, rozkłady i wynik są zapisywane osobno. Stan OUT/nieaktywny wymaga potwierdzenia i w nowym modelu oznacza zerowy udział w każdym przebiegu i wyłączenie z projekcji aktywnych. GTD tworzy jawne scenariusze bez arbitralnej wagi. Brak i wygaśnięcie wymagają wyraźnego stanu niezweryfikowanego. Autoryzacja serwerowa kontroluje dostęp do projekcji.

## Prospektywny shadow

1. Ustalić niezmienny manifest kohorty przed oceną. Dla dostępnych 24 h, 6 h, 60 min i 15 min wiązać wyłącznie prognozy z tym samym snapshotem i cutoffem. Gdy archiwizacja przy 15 min narusza dotychczasową regułę minimalnego wyprzedzenia, zarejestrować brak tej prognozy. Przesunięty tipoff wymaga osobnego zapisu tożsamości i kwalifikacji porównania.
2. W izolacji zapisywać nowy klucz wersji, cutoff i skrót. Rozliczać na zweryfikowanych finałach z osobnym czasem obserwacji i jawnie odróżnionym DNP. Zachować archiwa bazowe i liczbę przypadków, których źródło lub model nie obsłużył.
3. Walidacja krocząca rozdziela tuning, kalibrację i test. Granicę wykorzystują tylko etykiety już poznane, a wyniki pozyskane po granicy pozostają poza treningiem. Raportować błędy gospodarza/gościa, różnicy, totalu, tempa, minut, kwart i właściwą kalibrację, gdy są dostępne. Porównać ablation bloków cech oraz stałe benchmarki. Przed pierwszym review oczekiwać co najmniej 100 wspólnych rozliczonych meczów i raportować niepewność z grupowaniem po meczu lub dniu.
4. Włączyć wyłącznie osobne, domyślnie wyłączone wersje po zatwierdzeniu planu i dokładnego SHA. Aktywacja Tracker/DB, koszt, uprawnienia writer/read oraz rollback wymagają osobnej zgody. Pierwsze odbiory dotyczą regresji modelu i danych oraz pokrycia każdej ścieżki aplikacji.
