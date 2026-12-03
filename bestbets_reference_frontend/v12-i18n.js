/* Locale preferences and timestamp formatting for the V12 web candidate. */
(function (scope) {
  "use strict";

  const messages = {
    en: {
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

  function translate(key, preferences) {
    const catalog = messages[preferences.language];
    if (!catalog || !Object.hasOwn(catalog, key)) throw new RangeError("Unknown translation key: " + key);
    return catalog[key];
  }

  function applyTranslations(root, preferences) {
    for (const node of root.querySelectorAll("[data-i18n], [data-i18n-label]")) {
      const {i18n, i18nLabel} = node.dataset;
      if (i18n) node.textContent = translate(i18n, preferences);
      if (i18nLabel) node.setAttribute("aria-label", translate(i18nLabel, preferences));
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
