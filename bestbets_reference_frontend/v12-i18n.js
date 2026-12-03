/* Locale preferences and timestamp formatting for the V12 web candidate. */
(function (scope) {
  "use strict";

  const messages = {
    en: {
      scheduleMetricFG: "Field goal %",
      scheduleMetric3P: "Three-point %",
      scheduleMetricFT: "Free throw %",
      scheduleMetricRebounds: "Rebounds",
      scheduleMetricOffRebounds: "Offensive rebounds",
      scheduleMetricAssists: "Assists",
      scheduleMetricBlocks: "Blocks",
      scheduleMetricSteals: "Steals",
      scheduleMetricTurnovers: "Turnovers",
      scheduleMetricFouls: "Fouls",
      scheduleTitle: "Schedule",
      scheduleIntro: "All NBA games · Live scores · Statistics",
      scheduleSeason: "Current NBA season",
      scheduleChooseGames: "Choose NBA games",
      scheduleSearch: "Search teams or games…",
      scheduleSearchLabel: "Search NBA games",
      scheduleDayNavigation: "Browse game days",
      schedulePreviousDay: "Previous day",
      scheduleNextDay: "Next day",
      scheduleFilters: "Filter games",
      scheduleAll: "All",
      scheduleLiveFilter: "Live",
      scheduleUpcomingFilter: "Upcoming",
      scheduleFinalFilter: "Final",
      scheduleFavoritesFilter: "★ Favorites",
      scheduleUnknownCount: "— games",
      scheduleHeroLabel: "Game of the day",
      scheduleHeroLoading: "Loading game of the day…",
      scheduleInitialLoading: "Loading verified NBA games…",
      scheduleChooseDay: "Choose a day",
      scheduleBrowseDates: "Browse dates",
      scheduleGameDates: "NBA game dates",
      schedulePreviousMonth: "Previous month",
      scheduleNextMonth: "Next month",
      scheduleChooseDayOfMonth: "Choose a day of the month",
      scheduleCalendarHelp: "Select a date to see games",
      scheduleEast: "Eastern Conference",
      scheduleWest: "Western Conference",
      scheduleExpand: "View all ›",
      scheduleCollapse: "Show less ↑",
      scheduleStandingsLoading: "Loading verified standings…",
      scheduleDetailsLabel: "Selected NBA game details",
      scheduleBack: "Back to Schedule",
      scheduleDetails: "Game details",
      scheduleDetailsPair: "Game details for {away} – {home}",
      scheduleOpenGame: "Open Game Center: {away} – {home}",
      scheduleToday: "Today",
      scheduleYesterday: "Yesterday",
      scheduleTomorrow: "Tomorrow",
      scheduleSelectedToday: "Today is selected",
      scheduleSelectedDay: "{day} is selected. Click to return to today",
      scheduleTodaysGames: "Today's games",
      scheduleGoToday: "Return to today's games",
      scheduleShowDay: "Show games for {day}",
      schedulePickDate: "Select {day}",
      scheduleAddFavorite: "Add to favorites: {team}",
      scheduleRemoveFavorite: "Remove from favorites: {team}",
      scheduleLiveBadge: "LIVE",
      scheduleFinalBadge: "FINAL",
      scheduleUpcomingBadge: "UPCOMING",
      scheduleGameOfDay: "♛ GAME OF THE DAY",
      scheduleHeroEmpty: "No verified game of the day for the selected date",
      scheduleTipoff: "Scheduled tip-off: {time}",
      scheduleCardResult: "Game result · {date}",
      scheduleMissingStandings: "Verified 2026/27 standings are unavailable.",
      scheduleTeam: "Team",
      scheduleLosses: "L",
      scheduleRankingSource: "Ranked by win percentage · ESPN",
      scheduleStale: " · delayed data",
      scheduleLoading: "Loading the NBA schedule…",
      scheduleUnknownHero: "Choose a date to see the game of the day.",
      scheduleLoadingDay: "Loading NBA games for {day}…",
      scheduleLoadingSchedule: "Fetching the NBA schedule…",
      scheduleCountOne: "{count} game",
      scheduleCountFew: "{count} games",
      scheduleCountOther: "{count} games",
      scheduleError: "The ESPN schedule is unavailable. Try again later.",
      scheduleAddFavoriteHint: "Star a team to add it to favorites.",
      scheduleNoFavorites: "Your favorite teams do not play on this date.",
      scheduleNoMatches: "No games match the filters.",
      scheduleNoGames: "No confirmed NBA games for {day}.",
      scheduleGameRegion: "NBA games",
      scheduleGroupFavorites: "★ FAVORITES",
      scheduleGroupOthers: "OTHER GAMES",
      scheduleGroupAll: "GAMES",
      scheduleQuarterEmpty: "Verified quarter scores are unavailable.",
      scheduleQuarterLabel: "Verified cumulative scores at the end of each quarter",
      scheduleQuarterLegend: "Cyan: {away} · Purple: {home} · end of each quarter",
      scheduleWinnerLabel: "{team} — winner",
      scheduleNoH2H: "No verified previous meetings in the ESPN seasons retrieved.",
      scheduleCoverage: " Verified seasons: {seasons}.",
      scheduleRecentTeam: "{team} · recent games",
      scheduleNoPrevious: "No verified games.",
      scheduleNoPreviousESPN: "No verified previous games in the ESPN history retrieved.",
      scheduleLoadingHistory: "Loading verified ESPN game history…",
      scheduleHistoryUnavailable: "ESPN game history is temporarily unavailable.",
      scheduleRetryHistory: "Retry loading history",
      scheduleLoadingPregame: "Loading head-to-head and recent games from ESPN…",
      scheduleLoadingPostgame: "Loading previous meetings and recent games from ESPN…",
      scheduleCompare: "Compare NBA teams",
      scheduleTeamStats: "▥ TEAM STATISTICS",
      scheduleChartScale: "Percentages out of 100 · other values scaled by row",
      scheduleNoQuarterGraph: "The verified ESPN quarter chart is unavailable.",
      scheduleFinalScore: "Final score: {away} {a}, {home} {h}",
      scheduleFinalScoreFallback: "Quarter scores unavailable. Final score:",
      schedulePregameRibbon: "✦ UPCOMING NBA GAME ✦",
      scheduleGameRibbon: "✦ NBA GAME ✦",
      scheduleNotStarted: "The game has not started",
      scheduleAfterGame: "Team statistics, X-Factor and scoring progression will be available after the game.",
      scheduleTeamHistory: "Team history",
      scheduleGameHistory: "Game history",
      scheduleRecentGames: "Recent games",
      scheduleHistoryComparison: "Historical comparison",
      scheduleWinner: "WINNER",
      scheduleNoPlayByPlay: "Key moments require verified play-by-play data.",
      scheduleSwing: "Largest change in score margin at a quarter break: {points} pts ({period}).",
      scheduleTimeLabel: "Time {time}",
      scheduleQuarters: "Scoring by quarter",
      scheduleTotal: "TOTAL",
      scheduleDetailsUnavailable: "Detailed ESPN statistics are temporarily unavailable.",
      scheduleLoadingBoxScore: "Loading verified ESPN box score…",
      scheduleNoTeamStats: "No verified team statistics.",
      scheduleRetryBoxScore: "Retry loading statistics",
      scheduleESPNSource: "Source: ESPN · historical statistics only",
      scheduleXFactor: "GAME X-FACTOR",
      scheduleScoringLeader: "scoring leader",
      scheduleNoScoringLeader: "No verified scoring leader.",
      scheduleScoringProgress: "Scoring progression",
      schedulePointsComparison: "Points comparison",
      scheduleKeyMoment: "KEY MOMENT",
      scheduleRenderError: "Some game details could not be displayed. Return to Schedule and try again.",
      navHome: "Home",
      navProps: "Player Props",
      navSchedule: "Schedule",
      navScheduleLabel: "NBA schedule",
      navGames: "Games",
      navSimulations: "Simulations",
      navPlayers: "Players",
      navTeams: "Teams",
      navSettings: "Settings",
      navShortcuts: "Search shortcuts",
      navAdmin: "Model Performance",
      navMore: "More",
      navMoreLabel: "More tabs",
      navMoreTitle: "HOOPZARO · MORE",
      navMobile: "Mobile navigation",
      navPremium: "Open Premium",
      navFooterHome: "Home",
      shellAttribution: "HOOPZARO · Historical NBA / ESPN statistics do not guarantee future results.",
      premiumPreviewTitle: "HOOPZARO Premium — coming soon",
      premiumPreviewBody: "We’re preparing advanced models, deeper player analysis and NBA simulations.\n\nSubscriptions and payments haven’t launched. Everything shown in Home is free.",
      premiumPreviewClose: "Close",
      premiumPreviewConfirm: "Got it",
      paywallKicker: "HOOPZARO · UNLOCK FULL ANALYTICS",
      paywallTitle: "Upgrade to",
      paywallDescription: "Explore advanced player analysis and NBA simulations.",
      paywallClose: "Close Premium dialog",
      paywallPlan: "PREMIUM PLAN",
      paywallPricePeriod: "USD / month",
      paywallIntro: "Advanced basketball tools in one place.",
      paywallCheckout: "Continue to Premium checkout",
      paywallTestCheckout: "Test Premium checkout",
      paywallSettings: "Go to Settings",
      paywallUpcoming: "Payments are in preparation. Sign in from Settings to check access.",
      paywallTestNote: "Stripe test mode. No real purchase is made. The price and subscription terms are shown before confirmation.",
      paywallPaymentNote: "You’ll continue to Stripe to confirm the final price and terms before paying.",
      paywallPropsNote: "Analyze statistics, lines and historical hit rates.",
      paywallSimulations: "Game simulations",
      paywallSimulationsNote: "Score projections and game scenarios.",
      paywallFullAccess: "Full access",
      paywallFullAccessNote: "More HOOPZARO data and analytics tools.",
      paywallDisclaimer: "Subscription $9.99 USD per month · sports results are not guaranteed.",
      language: "Navigation and date language",
      timeZone: "Time zone",
      automatic: "Automatic",
      clock: "Time format",
      twelveHours: "12-hour",
      twentyFourHours: "24-hour",
      save: "Save display preferences",
      guestStorage: "Saved in this browser.",
      accountStorage: "Saved to your account.",
      sessionStorage: "Applies to the current account session.",
      storageUnavailable: "Could not load your saved account preferences.",
      saveFailed: "Could not save to your account. Try again.",
      temporaryStorage: "Applies until this page is closed.",
      pending: "Saving preferences…",
    },
    pl: {
      scheduleMetricFG: "Celne z gry %",
      scheduleMetric3P: "Za 3 punkty %",
      scheduleMetricFT: "Rzuty wolne %",
      scheduleMetricRebounds: "Zbiórki",
      scheduleMetricOffRebounds: "Zbiórki w ataku",
      scheduleMetricAssists: "Asysty",
      scheduleMetricBlocks: "Bloki",
      scheduleMetricSteals: "Przechwyty",
      scheduleMetricTurnovers: "Straty",
      scheduleMetricFouls: "Faule",
      scheduleTitle: "Terminarz",
      scheduleIntro: "Wszystkie mecze NBA · Wyniki na żywo · Statystyki",
      scheduleSeason: "Obecny sezon NBA",
      scheduleChooseGames: "Wybór meczów NBA",
      scheduleSearch: "Wyszukaj drużynę lub mecz…",
      scheduleSearchLabel: "Wyszukaj mecz NBA",
      scheduleDayNavigation: "Nawigacja po dniach",
      schedulePreviousDay: "Poprzedni dzień",
      scheduleNextDay: "Następny dzień",
      scheduleFilters: "Filtruj mecze",
      scheduleAll: "Wszystkie",
      scheduleLiveFilter: "Na żywo",
      scheduleUpcomingFilter: "Nadchodzące",
      scheduleFinalFilter: "Zakończone",
      scheduleFavoritesFilter: "★ Ulubione",
      scheduleUnknownCount: "— meczów",
      scheduleHeroLabel: "Mecz dnia",
      scheduleHeroLoading: "Wczytywanie meczu dnia…",
      scheduleInitialLoading: "Wczytywanie rzeczywistych spotkań NBA…",
      scheduleChooseDay: "Wybór dnia",
      scheduleBrowseDates: "Przeglądaj daty",
      scheduleGameDates: "Daty spotkań NBA",
      schedulePreviousMonth: "Poprzedni miesiąc",
      scheduleNextMonth: "Następny miesiąc",
      scheduleChooseDayOfMonth: "Wybierz dzień miesiąca",
      scheduleCalendarHelp: "Wybierz datę, aby pokazać mecze",
      scheduleEast: "Konferencja Wschodnia",
      scheduleWest: "Konferencja Zachodnia",
      scheduleExpand: "Zobacz całość ›",
      scheduleCollapse: "Pokaż mniej ↑",
      scheduleStandingsLoading: "Ładowanie potwierdzonych bilansów…",
      scheduleDetailsLabel: "Szczegóły wybranego meczu NBA",
      scheduleBack: "Wróć do Terminarza",
      scheduleDetails: "Szczegóły meczu",
      scheduleDetailsPair: "Szczegóły meczu {away} – {home}",
      scheduleOpenGame: "Otwórz Game Center: {away} – {home}",
      scheduleToday: "Dzisiaj",
      scheduleYesterday: "Wczoraj",
      scheduleTomorrow: "Jutro",
      scheduleSelectedToday: "Wybrano dzisiejszy dzień",
      scheduleSelectedDay: "Wybrano {day}. Kliknij, aby wrócić do dzisiaj",
      scheduleTodaysGames: "Dzisiejsze mecze",
      scheduleGoToday: "Powrót do dzisiejszych meczów",
      scheduleShowDay: "Pokaż mecze {day}",
      schedulePickDate: "Wybierz {day}",
      scheduleAddFavorite: "Dodaj z ulubionych: {team}",
      scheduleRemoveFavorite: "Usuń z ulubionych: {team}",
      scheduleLiveBadge: "NA ŻYWO",
      scheduleFinalBadge: "KONIEC",
      scheduleUpcomingBadge: "WKRÓTCE",
      scheduleGameOfDay: "♛ MECZ DNIA",
      scheduleHeroEmpty: "Brak zweryfikowanego meczu dnia dla wybranej daty",
      scheduleTipoff: "Planowany początek: {time}",
      scheduleCardResult: "Wynik meczu · {date}",
      scheduleMissingStandings: "Brak potwierdzonej tabeli sezonu 2026/27.",
      scheduleTeam: "Drużyna",
      scheduleLosses: "P",
      scheduleRankingSource: "Kolejność wg % zwycięstw · ESPN",
      scheduleStale: " · dane opóźnione",
      scheduleLoading: "Wczytywanie terminarza NBA…",
      scheduleUnknownHero: "Wybierz datę, aby zobaczyć mecz dnia.",
      scheduleLoadingDay: "Pobieranie meczów NBA z {day}…",
      scheduleLoadingSchedule: "Pobieranie terminarza NBA…",
      scheduleCountOne: "{count} mecz",
      scheduleCountFew: "{count} mecze",
      scheduleCountOther: "{count} meczów",
      scheduleError: "Nie udało się pobrać terminarza z ESPN.",
      scheduleAddFavoriteHint: "Oznacz gwiazdką ulubioną drużynę.",
      scheduleNoFavorites: "Ulubione drużyny nie grają w wybranym dniu.",
      scheduleNoMatches: "Brak meczów spełniających filtry.",
      scheduleNoGames: "Brak potwierdzonych spotkań NBA {day}.",
      scheduleGameRegion: "Mecze NBA",
      scheduleGroupFavorites: "★ ULUBIONE",
      scheduleGroupOthers: "POZOSTAŁE MECZE",
      scheduleGroupAll: "MECZE",
      scheduleQuarterEmpty: "Brak potwierdzonych wyników kwart do wykresu.",
      scheduleQuarterLabel: "Zweryfikowany przebieg punktów na koniec każdej kwarty",
      scheduleQuarterLegend: "Cyan: {away} · Fiolet: {home} · końce kwart",
      scheduleWinnerLabel: "{team} — zwycięzca",
      scheduleNoH2H: "Brak potwierdzonych wcześniejszych spotkań tych drużyn w pobranych sezonach ESPN.",
      scheduleCoverage: " Zweryfikowano {seasons}.",
      scheduleRecentTeam: "{team} · ostatnie mecze",
      scheduleNoPrevious: "Brak potwierdzonych spotkań.",
      scheduleNoPreviousESPN: "Brak potwierdzonych poprzednich meczów w pobranej historii ESPN.",
      scheduleLoadingHistory: "Pobieranie potwierdzonej historii ESPN…",
      scheduleHistoryUnavailable: "Historia ESPN jest chwilowo niedostępna.",
      scheduleRetryHistory: "Ponów pobieranie historii",
      scheduleLoadingPregame: "Pobieranie Head to Head i ostatnich meczów z ESPN…",
      scheduleLoadingPostgame: "Pobieranie historii bezpośrednich spotkań i ostatnich meczów z ESPN…",
      scheduleCompare: "Porównanie drużyn NBA",
      scheduleTeamStats: "▥ STATYSTYKI DRUŻYN",
      scheduleChartScale: "% do 100 · pozostałe: skala wiersza",
      scheduleNoQuarterGraph: "Brak potwierdzonego wykresu kwartowego ESPN.",
      scheduleFinalScore: "Wynik końcowy {away} {a}, {home} {h}",
      scheduleFinalScoreFallback: "Przebieg kwartowy niedostępny. Wynik końcowy:",
      schedulePregameRibbon: "✦ NADCHODZĄCY MECZ NBA ✦",
      scheduleGameRibbon: "✦ MECZ NBA ✦",
      scheduleNotStarted: "Mecz jeszcze się nie rozpoczął",
      scheduleAfterGame: "Statystyki drużyn, X-Factor i przebieg punktacji będą dostępne po meczu.",
      scheduleTeamHistory: "Historia drużyn",
      scheduleGameHistory: "Historia spotkań",
      scheduleRecentGames: "Ostatnie mecze",
      scheduleHistoryComparison: "Porównanie historyczne",
      scheduleWinner: "ZWYCIĘZCA",
      scheduleNoPlayByPlay: "Kluczowe momenty wymagają potwierdzonych danych play-by-play.",
      scheduleSwing: "Największa zmiana różnicy punktów między końcami kwart: {points} pkt ({period}).",
      scheduleTimeLabel: "Czas {time}",
      scheduleQuarters: "Przebieg meczu · kwarty",
      scheduleTotal: "SUMA",
      scheduleDetailsUnavailable: "Szczegółowe statystyki ESPN są chwilowo niedostępne.",
      scheduleLoadingBoxScore: "Pobieranie zweryfikowanego box score ESPN…",
      scheduleNoTeamStats: "Brak potwierdzonych statystyk drużyn.",
      scheduleRetryBoxScore: "Ponów pobieranie statystyk",
      scheduleESPNSource: "Źródło: ESPN · statystyki historyczne, bez symulacji i prognoz",
      scheduleXFactor: "X-FACTOR MECZU",
      scheduleScoringLeader: "lider punktowy",
      scheduleNoScoringLeader: "Brak potwierdzonego lidera punktowego.",
      scheduleScoringProgress: "Przebieg punktacji",
      schedulePointsComparison: "Porównanie punktów",
      scheduleKeyMoment: "KLUCZOWY MOMENT",
      scheduleRenderError: "Nie udało się wyświetlić wszystkich szczegółów. Wróć do Terminarza i spróbuj ponownie.",
      navHome: "Centrum",
      navProps: "Player Props",
      navSchedule: "Terminarz",
      navScheduleLabel: "Terminarz NBA",
      navGames: "Mecze",
      navSimulations: "Symulacje",
      navPlayers: "Zawodnicy",
      navTeams: "Drużyny",
      navSettings: "Ustawienia",
      navShortcuts: "Skrót wpisywania",
      navAdmin: "Model Performance",
      navMore: "Więcej",
      navMoreLabel: "Więcej zakładek",
      navMoreTitle: "HOOPZARO · WIĘCEJ",
      navMobile: "Nawigacja mobilna",
      navPremium: "Otwórz Premium",
      navFooterHome: "Centrum (Home)",
      shellAttribution: "HOOPZARO · Statystyki historyczne NBA / ESPN · nie są gwarancją przyszłego wyniku.",
      premiumPreviewTitle: "HOOPZARO Premium — wkrótce",
      premiumPreviewBody: "Przygotowujemy rozbudowane modele, głębsze analizy zawodników i symulacje NBA.\n\nSubskrypcje i płatności NIE są jeszcze uruchomione. Wszystkie widoczne informacje w Centrum są darmowe.",
      premiumPreviewClose: "Zamknij",
      premiumPreviewConfirm: "Rozumiem",
      paywallKicker: "HOOPZARO · ODBLOKUJ PEŁNE ANALIZY",
      paywallTitle: "Przejdź na",
      paywallDescription: "Odkryj zaawansowaną analizę zawodników i symulacje NBA.",
      paywallClose: "Zamknij okno Premium",
      paywallPlan: "PLAN PREMIUM",
      paywallPricePeriod: "USD / miesiąc",
      paywallIntro: "Zaawansowane narzędzia koszykarskie w jednym miejscu.",
      paywallCheckout: "Przejdź do zakupu Premium",
      paywallTestCheckout: "Przetestuj zakup Premium",
      paywallSettings: "Przejdź do Ustawień",
      paywallUpcoming: "Płatności są w przygotowaniu. Zaloguj się w Ustawieniach, aby sprawdzić dostęp.",
      paywallTestNote: "Tryb testowy Stripe — to nie jest prawdziwy zakup. Cena i warunki subskrypcji są prezentowane przed potwierdzeniem.",
      paywallPaymentNote: "Bezpieczne przekierowanie do Stripe. Finalną cenę i warunki potwierdzisz przed płatnością.",
      paywallPropsNote: "Analizy statystyk, linii i historycznej skuteczności.",
      paywallSimulations: "Symulacje meczów",
      paywallSimulationsNote: "Projekcje wyników oraz scenariusze meczowe.",
      paywallFullAccess: "Pełen dostęp",
      paywallFullAccessNote: "Więcej danych i narzędzi analitycznych HOOPZARO.",
      paywallDisclaimer: "Subskrypcja $9.99 USD miesięcznie · brak gwarancji wyników sportowych.",
      language: "Język nawigacji i dat",
      timeZone: "Strefa czasowa",
      automatic: "Automatycznie",
      clock: "Format czasu",
      twelveHours: "12-godzinny",
      twentyFourHours: "24-godzinny",
      save: "Zapisz preferencje wyświetlania",
      guestStorage: "Zapisano w tej przeglądarce.",
      accountStorage: "Zapisano na koncie.",
      sessionStorage: "Obowiązują w bieżącej sesji konta.",
      storageUnavailable: "Nie udało się odczytać zapisanych preferencji konta.",
      saveFailed: "Nie udało się zapisać na koncie. Spróbuj ponownie.",
      temporaryStorage: "Obowiązują do zamknięcia strony.",
      pending: "Zapisywanie ustawień…",
    },
  };
  const locales = {en: "en-US", pl: "pl-PL"};
  const guestKey = "hoopzaro.guest.display.v1";
  let displayPreferences = null;
  const dayKey = /^\d{4}-\d{2}-\d{2}$/;
  const zonedTimestamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;

  function supportedLanguage(value) {
    const language = typeof value === "string" ? value.trim().toLowerCase().split("-")[0] : "";
    return Object.hasOwn(locales, language) ? language : null;
  }

  function validTimeZone(value) {
    if (typeof value !== "string" || !/^[A-Z][A-Z0-9_+/-]*$/i.test(value) || value.length > 100) return null;
    try {
      return new Intl.DateTimeFormat("en", {timeZone: value}).resolvedOptions().timeZone;
    } catch {
      return null;
    }
  }

  function resolvePreferences(saved = {}, browserLanguages = [], browserZone) {
    const language = supportedLanguage(saved.language) ||
      browserLanguages.map(supportedLanguage).find(Boolean) || "en";
    const timeZone = saved.timeZoneMode === "manual" ? validTimeZone(saved.timeZone) :
      validTimeZone(browserZone ?? Intl.DateTimeFormat().resolvedOptions().timeZone);
    const hourCycle = saved.hourCycle === "h12" || saved.hourCycle === "h23" ?
      saved.hourCycle : language === "pl" ? "h23" : "h12";
    return {language, locale: locales[language], timeZone: timeZone || "UTC", hourCycle};
  }

  function translate(key, preferences, values = {}) {
    const catalog = messages[preferences.language];
    if (!catalog || !Object.hasOwn(catalog, key)) throw new RangeError("Unknown translation key: " + key);
    return catalog[key].replace(/\{(\w+)\}/g, (original, name) =>
      Object.hasOwn(values, name) ? String(values[name]) : original);
  }

  function applyTranslations(root, preferences) {
    for (const node of root.querySelectorAll("[data-i18n], [data-i18n-label], [data-i18n-placeholder], [data-i18n-text]")) {
      const {i18n, i18nLabel, i18nPlaceholder, i18nText} = node.dataset;
      if (i18n) node.textContent = translate(i18n, preferences);
      if (i18nText) {
        // Update the text next to an existing icon or badge without changing its layout.
        const text = Array.from(node.childNodes).find(child => child.nodeType === 3 && child.textContent.trim());
        if (text) text.textContent = text.textContent.replace(/\S(?:.*\S)?/s, () => translate(i18nText, preferences));
      }
      if (i18nLabel) node.setAttribute("aria-label", translate(i18nLabel, preferences));
      if (i18nPlaceholder) node.placeholder = translate(i18nPlaceholder, preferences);
      node.lang = preferences.language;
    }
  }

  function formatTimestamp(value, preferences) {
    // A schedule day key is not an instant and must never be moved across days.
    if (typeof value !== "string" || dayKey.test(value)) return value;
    const date = zonedTimestamp.test(value) ? new Date(value) : null;
    if (!date || !Number.isFinite(date.getTime())) return value;
    return format(date, preferences, {year: "numeric", month: "2-digit", day: "2-digit"});
  }

  function format(date, preferences, options) {
    return new Intl.DateTimeFormat(preferences.locale, {
      hour: "2-digit", minute: "2-digit", ...options,
      timeZone: preferences.timeZone, hourCycle: preferences.hourCycle,
    }).format(date);
  }

  function normalizeSettings(settings) {
    if (!settings || typeof settings !== "object" || Array.isArray(settings)) return null;
    return {
      language: supportedLanguage(settings.language) || "",
      timeZone: validTimeZone(settings.timeZone) || "",
      hourCycle: ["h12", "h23"].includes(settings.hourCycle) ? settings.hourCycle : "",
    };
  }

  function browserPreferences(settings) {
    const normalized = normalizeSettings(settings) || {};
    return resolvePreferences({
      ...normalized, timeZoneMode: normalized.timeZone ? "manual" : "auto",
    }, scope.navigator?.languages || []);
  }

  function useDisplaySettings(settings) {
    const preferences = browserPreferences(settings);
    displayPreferences = settings ? preferences : null;
    return preferences;
  }

  const dayFormatters = new Map();
  function dayInZone(date, zone) {
    if (!dayFormatters.has(zone)) {
      if (dayFormatters.size >= 8) dayFormatters.clear();
      dayFormatters.set(zone, new Intl.DateTimeFormat("en", {
        timeZone: zone, year: "numeric", month: "numeric", day: "numeric",
      }));
    }
    return dayFormatters.get(zone).format(date);
  }

  function displayTime(value, {calendarZone, ...options} = {}) {
    if (!displayPreferences || typeof value !== "string" || !zonedTimestamp.test(value)) return null;
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return null;
    if (calendarZone && calendarZone !== displayPreferences.timeZone &&
        dayInZone(date, calendarZone) !== dayInZone(date, displayPreferences.timeZone)) {
      options = {day: "numeric", month: "short", ...options};
    }
    return format(date, displayPreferences, options);
  }

  function readGuestSettings() {
    try {
      return normalizeSettings(JSON.parse(scope.localStorage.getItem(guestKey)));
    } catch {
      return null;
    }
  }

  function saveGuestSettings(settings) {
    try {
      scope.localStorage.setItem(guestKey, JSON.stringify(settings));
      return true;
    } catch {
      return false;
    }
  }

  const api = {resolvePreferences, translate, applyTranslations, formatTimestamp, browserPreferences,
    useDisplaySettings, displayTime, normalizeSettings, readGuestSettings, saveGuestSettings};
  if (typeof module === "object" && module.exports) module.exports = api;
  else scope.HoopzaroI18n = api;
})(globalThis);
