/* Shared presentation for scoreboards whose data has already been resolved. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.HoopzaroScoreboard = api;
})(globalThis, function () {
  "use strict";

  const escape = value => String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
  const score = value => Number.isSafeInteger(value) && value >= 0 ? value : null;

  function winner(game, unavailable = "") {
    const away = score(game.away_score);
    const home = score(game.home_score);
    if (game.state !== "final" || unavailable || away === null || home === null || away === home) return null;
    return away > home ? "away" : "home";
  }

  function render(game, { kickoff = "", unavailable = "", liveDetail = "", language = "pl" } = {}) {
    const labels = language === "en"
      ? { final: "Final", scheduled: "Tip-off", live: "LIVE" }
      : { final: "Koniec", scheduled: "Początek", live: "LIVE" };
    const state = unavailable ? "unavailable" : game.state;
    let value = "";
    let status = unavailable;

    if (state === "final" || state === "live") {
      const winning = winner(game, unavailable);
      const teamScore = (side, club) => {
        const points = score(game[side + "_score"]);
        const tone = winning ? (side === winning ? " winner" : " runner-up") : "";
        return '<span class="hz-scoreboard-score' + tone + '" aria-label="' +
          escape(club + " " + (points ?? "—")) + '">' + (points ?? "—") + "</span>";
      };
      value = '<span class="hz-scoreboard-scores">' + teamScore("away", game.away) +
        '<span class="hz-scoreboard-divider" aria-hidden="true">–</span>' +
        teamScore("home", game.home) + "</span>";
      status = labels[state];
    } else if (state === "scheduled") {
      value = '<span class="hz-scoreboard-tipoff">' + escape(kickoff || "—") + "</span>";
      status = labels.scheduled;
    }

    return '<span class="hz-scoreboard' + (state === "live" ? " is-live" : "") + '">' + value +
      '<span class="hz-scoreboard-status"><span>' + escape(status) + "</span>" +
      (state === "live" && liveDetail ? '<span class="hz-scoreboard-live-detail">' + escape(liveDetail) + "</span>" : "") +
      "</span></span>";
  }

  return { render, winner };
});
