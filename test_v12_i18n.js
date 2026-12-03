const assert = require("node:assert/strict");
const {test} = require("node:test");
const {resolvePreferences, translate, formatTimestamp} = require("./bestbets_reference_frontend/v12-i18n.js");

test("explicit supported language wins over browser preferences", () => {
  const prefs = resolvePreferences({language: "en-GB"}, ["pl-PL"], "Europe/Warsaw");
  assert.equal(prefs.language, "en");
  assert.equal(translate("language", prefs), "Navigation and date language");
  assert.equal(resolvePreferences({}, ["es-MX", "pl-PL"], "UTC").language, "pl");
  assert.equal(resolvePreferences({}, ["es", "de"], "UTC").language, "en");
  assert.throws(() => translate("toString", prefs), RangeError);
});

test("manual zone and 12/24-hour choices override automatic settings", () => {
  const prefs = resolvePreferences({language: "pl", timeZoneMode: "manual",
    timeZone: "America/New_York", hourCycle: "h12"}, ["en"], "Asia/Tokyo");
  assert.equal(prefs.timeZone, "America/New_York");
  assert.equal(prefs.hourCycle, "h12");
  assert.equal(resolvePreferences({timeZoneMode: "manual", timeZone: "+02:00"}, [], "Asia/Tokyo").timeZone, "UTC");
  assert.equal(resolvePreferences({}, ["pl"], "Bad/Zone").timeZone, "UTC");
});

test("display converts DST and calendar days without changing source day keys", () => {
  const instant = "2026-11-30T23:30:00Z";
  const expected = {
    "Europe/Warsaw": "01.12.2026, 00:30", "America/New_York": "30.11.2026, 18:30",
    "America/Los_Angeles": "30.11.2026, 15:30", "Asia/Tokyo": "01.12.2026, 08:30",
    "Australia/Sydney": "01.12.2026, 10:30", "UTC": "30.11.2026, 23:30",
  };
  for (const [zone, output] of Object.entries(expected)) {
    const prefs = resolvePreferences({language: "pl"}, [], zone);
    assert.equal(formatTimestamp(instant, prefs), output);
    assert.equal(formatTimestamp("2026-11-30", prefs), "2026-11-30");
    assert.equal(formatTimestamp("2026-11-30T23:30:00", prefs), "2026-11-30T23:30:00");
  }
  const warsaw = resolvePreferences({language: "pl"}, [], "Europe/Warsaw");
  assert.match(formatTimestamp("2026-03-29T00:59:00Z", warsaw), /01:59$/);
  assert.match(formatTimestamp("2026-03-29T01:00:00Z", warsaw), /03:00$/);
});

test("applied preferences mark date rollover and ignore grouping keys", () => {
  const {useDisplaySettings, displayTime} = require("./bestbets_reference_frontend/v12-i18n.js");
  const timestamp = "2026-11-30T23:30:00Z";
  useDisplaySettings(null);
  assert.equal(displayTime(timestamp), null);
  useDisplaySettings({language:"en", timeZone:"America/Los_Angeles", hourCycle:"h12"});
  assert.match(displayTime(timestamp, {calendarZone:"Europe/Warsaw"}), /Nov 30.*03:30\s*PM/);
  assert.match(displayTime(timestamp), /^03:30\s*PM$/);
  assert.equal(displayTime("2026-12-01"), null);
  assert.equal(displayTime("2026-12-01T11:00:00"), null);
  useDisplaySettings(null);
});


test("every annotated template and Centrum key has both translations", () => {
  const {readFileSync} = require("node:fs");
  const html = readFileSync(__dirname + "/bestbets_reference_frontend/index.html", "utf8");
  const keys = [...html.matchAll(/data-i18n(?:-label|-placeholder|-text|-title)?="([^"]+)"/g)]
    .flatMap(match => match[1].split(/\s+/));
  for (const module of ["centrum", "player_picker"]) {
    const source = readFileSync(__dirname + "/bestbets_reference_frontend/" + module + ".js", "utf8");
    keys.push(...[...source.matchAll(/"(centre[A-Z]\w*)"/g)].map(match => match[1]));
  }
  assert.ok(keys.includes("navMore") && keys.includes("paywallClose") && keys.includes("scheduleSearch"));
  for (const key of new Set(keys)) {
    for (const language of ["pl", "en"]) assert.ok(translate(key, {language}).trim());
  }
});

test("translations interpolate labels without interpreting substituted values", () => {
  const values = {team: "NYK {team}"};
  assert.equal(translate("scheduleAddFavorite", {language: "en"}, values), "Add to favorites: NYK {team}");
  assert.equal(translate("scheduleAddFavorite", {language: "pl"}, values), "Dodaj z ulubionych: NYK {team}");
});
