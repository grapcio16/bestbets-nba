/* Team images are resolved from the server-side, opt-in team registry. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.HoopzaroTeamLogo = api;
})(globalThis, function () {
  "use strict";

  const byKey = new Map();
  const aliases = { GS: "GSW", NY: "NYK", SA: "SAS", NO: "NOP", PHO: "PHX", WSH: "WAS", BRK: "BKN", UTAH: "UTA" };
  const unavailable = new Set();
  const sizes = new Set(["micro", "compact", "ticker", "row", "feature", "form", "slot"]);
  let fingerprint = "";
  let version = 0;

  function configure(entries) {
    const next = JSON.stringify(entries || {});
    if (fingerprint === next) return;
    fingerprint = next;
    version += 1;
    byKey.clear();
    for (const [code, team] of Object.entries(entries || {})) {
      const id = String(team?.id ?? "");
      if (!/^[A-Z]{3}$/.test(code) || !/^16106127\d{2}$/.test(id)) continue;
      const local = new RegExp("^team_logos_licensed/" + id + "\\.png\\?v=[0-9a-f]{12}$");
      const image = typeof team.image === "string" && local.test(team.image) ? team.image : "";
      const record = { code, image };
      byKey.set(code, record);
      byKey.set(id, record);
    }
  }

  function markUnavailable(image) {
    if (image) unavailable.add(image);
  }

  function teamKey(team) {
    const key = String(team ?? "").trim().toUpperCase();
    return Object.hasOwn(aliases, key) ? aliases[key] : key;
  }

  function render(team, size = "compact", { desktopOnly = false } = {}) {
    const abbreviation = teamKey(team);
    const record = byKey.get(abbreviation);
    const code = record?.code || (/^[A-Z]{3}$/.test(abbreviation) ? abbreviation : "NBA");
    const image = record?.image && !unavailable.has(record.image)
      ? '<img src="' + record.image + '" alt="" loading="lazy" decoding="async">'
      : "";
    return '<span class="hz-team-logo' + (desktopOnly ? " bc-desktop-only" : "") +
      '" data-team="' + code + '" data-logo-size="' + (sizes.has(size) ? size : "compact") + '" aria-hidden="true">' +
      '<span class="hz-team-logo-mark">' + code + "</span>" + image + "</span>";
  }

  return { configure, markUnavailable, render, teamKey, version: () => version };
});
