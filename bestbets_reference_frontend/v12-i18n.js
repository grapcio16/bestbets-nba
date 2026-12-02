/* Locale preferences and timestamp formatting for the V12 web candidate. */
(function (scope) {
  "use strict";

  const messages = {
    en: {
      language: "Date and time language",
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
      language: "Język dat i godzin",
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
    displayPreferences = settings ? browserPreferences(settings) : null;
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

  const api = {resolvePreferences, translate, formatTimestamp, browserPreferences,
    useDisplaySettings, displayTime, normalizeSettings, readGuestSettings, saveGuestSettings};
  if (typeof module === "object" && module.exports) module.exports = api;
  else scope.HoopzaroI18n = api;
})(globalThis);
