/* Display the verified Props contract. Server code owns access and evidence. */
(function (global) {
  "use strict";

  const markets = {PTS: "PTS", REB: "REB", AST: "AST", FG3M: "3PM", FG3A: "3PA", PRA: "PRA", MIN: "MIN"};
  const copy = {
    pl: {
      loading: "Weryfikacja rywala…",
      missingFixture: "Rywal do potwierdzenia",
      missing: "Brak potwierdzonych danych",
      minutes: "Defensywa nie dotyczy minut",
      season: "Sezon",
      venue: {home: "Następny mecz u siebie", away: "Następny mecz na wyjeździe"},
      perGame: "/mecz",
      teamSample: "Dopuszczone przez drużynę na mecz · sezon zasadniczy, z dogrywkami",
      noHistory: "H2H · brak próbki",
      hit: "traf.", push: "zwrot",
      history: "H2H · bieżący sezon, wszystkie miejsca, wyłącznie historia",
      rank: "PTS dopuszczane w L10. #1 oznacza najmniej oddanych punktów. 30 drużyn, 10 meczów na drużynę.",
      bands: {difficult: "Trudna defensywa", neutral: "Neutralna defensywa", easier: "Łatwiejsza defensywa"},
    },
    en: {
      loading: "Checking opponent…",
      missingFixture: "Opponent unconfirmed",
      missing: "Verified data unavailable",
      minutes: "No defense metric for minutes",
      season: "Season",
      venue: {home: "Next game at home", away: "Next game away"},
      perGame: "/game",
      teamSample: "Allowed by the opposing team per game · regular season, including overtime",
      noHistory: "H2H · no sample",
      hit: "hit", push: "push",
      history: "H2H · current season, all venues, historical results only",
      rank: "Points allowed in L10. #1 allows the fewest points. 30 teams, 10 games per team.",
      bands: {difficult: "Difficult defense", neutral: "Neutral defense", easier: "Easier defense"},
    },
  };
  const isNumber = value => typeof value === "number" && Number.isFinite(value) && value >= 0;
  const schemaCount = value => Number.isInteger(value) && value >= 0;
  const fixtures = /^[A-Z]{3}$/;

  function historicalRow(h2h, line, side, number, text) {
    if (h2h?.status !== "observed" || !Array.isArray(h2h.games)) return {text: text.noHistory, muted: true};
    const rows = h2h.games.filter(row => isNumber(row?.value) && typeof row.start_utc === "string" &&
      Number.isFinite(Date.parse(row.start_utc)));
    if (!rows.length || rows.length !== h2h.n) return {text: text.noHistory, muted: true};
    const comparison = isNumber(line) && (side === "OVER" || side === "UNDER");
    const wins = comparison ? rows.filter(row => side === "OVER" ? row.value > line : row.value < line).length : null;
    const pushes = comparison ? rows.filter(row => row.value === line).length : null;
    return {
      text: `H2H · n=${rows.length}` + (comparison ? ` · ${wins}/${rows.length} ${text.hit} · ${pushes} ${text.push}` : ""),
      title: text.history + "\n" + rows.map(row => `${row.start_utc.slice(0, 10)} · ${number.format(row.value)}`).join("\n"),
    };
  }

  function view(player, {market, line, side, language, loading = false}) {
    const locale = /^en(?:-|$)/i.test(language) ? "en" : "pl";
    const text = copy[locale];
    const metric = markets[market];
    const number = new Intl.NumberFormat(locale, {maximumFractionDigits: 2});
    const fallback = {opponent: "", value: "—", grade: "—", unit: metric ? metric + text.perGame : "—", rows: []};
    const fixture = player?.next_fixture;
    if (loading || !fixture || !Number.isFinite(Date.parse(fixture.start_utc)) ||
        !fixtures.test(fixture.opponent) || fixture.opponent === "NBA") {
      fallback.rows.push({text: loading ? text.loading : text.missingFixture, muted: true});
      return fallback;
    }
    const context = player.matchup_context;
    const coherent = context?.version === 1 && context.opponent === fixture.opponent;
    const profile = coherent && context?.version === 1 ? context.markets?.[market] : null;
    const available = market !== "MIN" && profile?.status === "observed" && profile.unit === "opposing_team_per_game" &&
      isNumber(profile.season) && schemaCount(profile.n) && profile.n > 0;
    const venue = String(fixture.venue || "").toLowerCase();
    const result = {...fallback, opponent: fixture.opponent, venue: Object.hasOwn(text.venue, venue) ? text.venue[venue] : ""};
    if (market === "MIN") result.unit = "—";
    if (available) {
      const sample = (n, finals) => schemaCount(finals) && finals >= n ? `${n}/${finals}` : `n=${n}`;
      const duration = Array.isArray(profile.range_utc) && profile.range_utc.length === 2 ? profile.range_utc.join(" – ") : "";
      const title = [text.teamSample, duration, context.asof_utc].filter(Boolean).join(" · ");
      result.value = number.format(profile.season);
      result.rows.push({text: `${text.season} ${result.value} ${result.unit} · ${sample(profile.n, profile.known_team_finals)}`, title});
      const observedL10 = isNumber(profile.last10) && schemaCount(profile.last10_n) && profile.last10_n > 0;
      result.rows.push(observedL10
        ? {text: `L10 ${number.format(profile.last10)} ${result.unit} · ${sample(profile.last10_n, profile.last10_known_finals)}`, title}
        : {text: `L10 · ${text.missing.toLowerCase()}`, muted: true});
      const rank = profile.rank;
      if (market === "PTS" && rank?.rules_version === 1 && rank.teams === 30 && rank.games_per_team === 10 &&
          rank.direction === "fewest_allowed_first" && Number.isInteger(rank.position) && rank.position >= 1 &&
          rank.position <= 30 && Object.hasOwn(text.bands, rank.band)) {
        result.grade = `#${rank.position}`;
        result.gradeTitle = `${text.bands[rank.band]} · ${text.rank}`;
      }
    } else {
      result.rows.push({text: market === "MIN" ? text.minutes : text.missing, muted: true});
    }
    result.rows.push(historicalRow(coherent ? context?.h2h?.[market] : null, line, side, number, text));
    return result;
  }

  function simulationFixtureId(fixture) {
    const id = String(fixture?.simulation_game_id || "");
    return fixture?.provider === "ESPN" && id === String(fixture.game_id) && /^\d{6,15}$/.test(id) &&
      typeof fixture.start_utc === "string" && Number.isFinite(Date.parse(fixture.start_utc)) &&
      fixtures.test(String(fixture.opponent||"")) && ["home", "away"].includes(fixture.venue) ? id : "";
  }

  global.HoopzaroPropsMatchup = {view, simulationFixtureId};
})(globalThis);
