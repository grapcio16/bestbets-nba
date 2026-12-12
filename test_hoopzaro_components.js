const test = require("node:test");
const assert = require("node:assert/strict");
const scoreboard = require("./bestbets_reference_frontend/hoopzaro_scoreboard.js");
const teamLogo = require("./bestbets_reference_frontend/hoopzaro_team_logo.js");

test("final scoreboard follows away/home order and applies only one winner", () => {
  const game = { state: "final", away: "BOS", home: "ATL", away_score: 97, home_score: 111 };
  assert.equal(scoreboard.winner(game), "home");
  assert.match(scoreboard.render(game), /runner-up" aria-label="BOS 97">97.*–.*winner" aria-label="ATL 111">111/);
  assert.doesNotMatch(scoreboard.render({ ...game, away_score: 111 }), /winner|runner-up/);
  assert.doesNotMatch(scoreboard.render({ ...game, home_score: null }), /winner|runner-up/);
});

test("live scoreboard reports available time and future games show only tip-off", () => {
  const game = { away: "BOS", home: "ATL", away_score: 80, home_score: 76 };
  const live = scoreboard.render({ ...game, state: "live" }, { liveDetail: "Q3 · 06:40" });
  assert.match(live, /BOS 80.*ATL 76.*LIVE.*Q3 · 06:40/);
  assert.doesNotMatch(live, /winner|runner-up/);
  const future = scoreboard.render({ ...game, state: "scheduled" }, { kickoff: "01:30" });
  assert.match(future, /01:30.*Początek/);
  assert.doesNotMatch(future, /BOS 80|ATL 76/);
  assert.doesNotMatch(scoreboard.render({ ...game, state: "final" }, { unavailable: "Przełożony" }), /hz-scoreboard-score/);
});

test("team logo only resolves allowed versioned files and falls back by code", () => {
  const image = "team_logos_licensed/1610612752.png?v=123456abcdef";
  teamLogo.configure({
    NYK: { id: 1610612752, image },
    BOS: { id: 1610612738, image: "https://example.invalid/BOS.png" },
  });
  assert.match(teamLogo.render(1610612752, "feature"), /data-team="NYK".*loading="lazy"/);
  assert.match(teamLogo.render("NY"), /1610612752\.png/);
  assert.doesNotMatch(teamLogo.render("BOS"), /<img/);
  teamLogo.markUnavailable(image);
  assert.match(teamLogo.render("NYK"), />NYK<\/span>/);
  assert.doesNotMatch(teamLogo.render("NYK"), /<img/);
  teamLogo.configure({});
  assert.doesNotMatch(teamLogo.render("NYK"), /<img/);
});
