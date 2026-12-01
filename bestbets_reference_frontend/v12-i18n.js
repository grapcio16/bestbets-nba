/* Locale preferences and timestamp formatting for the V12 web candidate. */
(function (scope) {
  "use strict";

  const messages = {
    en: {
      language: "Language",
      timeZone: "Time zone",
      automatic: "Automatic",
      clock: "Time format",
      twelveHours: "12-hour",
      twentyFourHours: "24-hour",
    },
    pl: {
      language: "Język",
      timeZone: "Strefa czasowa",
      automatic: "Automatyczna",
      clock: "Format czasu",
      twelveHours: "12-godzinny",
      twentyFourHours: "24-godzinny",
    },
  };
  const locales = {en: "en-US", pl: "pl-PL"};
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
    return new Intl.DateTimeFormat(preferences.locale, {
      timeZone: preferences.timeZone,
      hourCycle: preferences.hourCycle,
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    }).format(date);
  }

  const api = {resolvePreferences, translate, formatTimestamp};
  if (typeof module === "object" && module.exports) module.exports = api;
  else scope.HoopzaroI18n = api;
})(globalThis);
