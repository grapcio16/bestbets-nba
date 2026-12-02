# V12 WWW · przygotowanie #226

Okno publikacji wygasło 1 grudnia 2026 o 06:00 CET. Wyjściowa wersja `main` to `4efcb64586948d5f5ff4ed1dea9a355c8020c2f3`. Gałąź jest robocza i wymaga osobnej zgody właściciela oraz niezależnego GO QA na dokładnym, zintegrowanym SHA przed kolejnym wydaniem.

- Włączono #217 `c8c2894` do gałęzi integracyjnej. Pliki zmieniane przez #217 zachowały ten sam stan od wspólnej podstawy do użytego `main`. Workflow mobilny testuje teraz także roboczą gałąź wydania na Chromium i WebKit, w tym desktopowe porównanie pikseli na bieżącej bazie PR.
- #225 `41ff5d2` nakłada się z #217 w rendererze, pliku wejściowym frontendu i testach. Przy przeniesieniu zachować obie poprawki Utah, autoryzację, działające Ustawienia oraz dotychczasowe modele.
- #220 `5198a53` i #225 konkurują o serwerowy limit Free. Najpierw uzgodnić z Core jedno obowiązujące źródło, bez migracji ani podwójnego naliczania. Strefa wyświetlania meczów jest niezależna od strefy resetu.
- #223 `671da7f` zawiera poprawki odbioru mobilnego i czeka na końcowy odbiór właściciela. Integracja zachowuje obecny widok Zawodników.
- Z #245 `65974a2` włączono parser sklejonych nazw zespołów w oficjalnym PDF NBA i jego testy. Parser wymaga zgodnej pary i daty. Ta poprawka korzysta z istniejącego pobierania raportów. Adaptery MAP-01 i reszta #225 pozostają w odrębnych draftach.
- #219 pozostaje osobnym stagingiem. Stripe Live, migracje i nowy hosting są poza zakresem przygotowywanego wydania.

Moduł V12 i18n standaryzuje wybór PL/EN, IANA i 12/24 h. Pozostaje jeszcze podłączenie ustawień do sesji i konta, pełne tłumaczenia oraz testy wszystkich ekranów. Dotychczasowy interfejs nie ładuje modułu.

Przed zatwierdzeniem wydania zapisać aktualny poprzedni SHA `main`, sprawdzić możliwość weryfikacji live i uzgodnić procedurę revertu wyłącznie własnych commitów, z zachowaniem cudzych zmian. Obecny stan nie wymaga rollbacku.
