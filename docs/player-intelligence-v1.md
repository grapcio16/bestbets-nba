# Player Intelligence Engine — research v0.1

## Baseline audit (27 Nov 2026)
Existing eligible_roster uses latest log grouped by name and an injury lookup
by normalized name; recent histories can include a former team. The new
research contract is stable player ID + explicit current team + verified
point-in-time roster. Existing public model is not modified. In the tracker
V7.4 has 856 settled rows with observed minutes out of 1028 and V7.6 has
781 of 933; none of the observed minute rows equals zero. The tracker
cannot currently establish availability/DNP accuracy from those rows.
Shared-sample minutes MAE previously measured 4.47 / 4.46. Do not compare
a new complete-rotation cohort against those selected rows without matching.

## First module
- Regulation-only team minutes conserve 240; each player is capped at 48.
- Fresh verified OUT gets zero. No entry, stale status, questionable,
  doubtful and probable require explicit scenario assumptions; no invented
  probability or implicit healthy flag.
- Uses up to 15 prior active regulation games for the current club, with
  recency weighting and per-minute rates. At least 3 games and weighted
  exposure of 20 minutes; no fabricated rookie or missing-player stats.
- Uses explicit observation timestamps, strict 15-minute lead and 4-hour
  conservative historical final delay. Rejects duplicate evidence.
- Outputs conditional minutes, PTS/REB/AST/FG3M/PRA, no joint player draws.
  Redistributes minutes proportionally, not by position or coached lineup.
  Five active players is a physical boundary, not a realistic rotation.
- Freshness limits (24h roster, 6h availability) are conservative design
  assumptions, not empirically tuned. Availability status must be verified
  for this fixture by the future adapter. Source rights must be reviewed.

## Next research gates
1. Verify provider IDs, roster completeness, schedule identity, timestamped
   official availability and regulation/OT metadata. No name-only joins.
   Record actual DNP separately from missing boxscore or unverified result.
2. Collect prospective immutable snapshots in an isolated research store
   (no production database migration without separate permission).
3. Evaluate minutes MAE, active/inactive coverage, conditional PTS/REB/AST/PRA
   and all-roster error; report missingness and scenario assumptions.
4. Model positional substitutions, minute distributions and lineup impacts
   from observed data; use chronologically held-out calibration.
5. Link to V8 team forecasts only after proving independent incremental value
   and avoiding double counting team form. No public UI or payment changes.

Current scope: offline calculation and tests only, no live integration.

## 27 November — evidence adapter
Initial rotation CI on 9e5ab48 passed 10/10 tests, run 46029884335.
Added an offline NBA CDN regulation-final adapter. It requires independently
verified fixture IDs, explicit UTC timestamps, final status, four periods,
matching teams, score and tipoff, unique NBA person IDs, complete played
statistics, and reconciled player points and team minutes (10-second
rounding tolerance). Explicit played=0 may provide a DNP record; missing
played/minute fields do not become zero. Namespaced NBA IDs cannot be
joined directly with ESPN IDs. Availability must now carry the exact
fixture ID. No network request, write, source licensing approval, or
live-schema validation is implied by this synthetic contract. A strict
adapter may reject genuine records if source schemas differ or timestamps
are rescheduled; document rejection coverage rather than silently relaxing
validation. Need a real sample and roster/availability capture contract.
Latest offline tests require CI verification.

## Pregame roster/report snapshot
Reviewed official NBA Injury Report 2026-11-23 01:15 AM, page 5:
https://official.nba.com/referee/injury/Injury-Report_2026-11-23_01_15AM.pdf
The report includes team sections not yet submitted and page continuations,
and displays names rather than stable player IDs. No missing row is treated
as a confirmed active player. Raw PDF ingestion is not implemented.

The normalized snapshot requires two independently verified rosters,
verified fixture identity and per-row NBA person IDs, separate publication
and capture timestamps, and source evidence references. Latest whole team
report supersedes earlier releases, including omissions and non-submission.
Stale publication cannot be refreshed by re-downloading. Reject conflicting
same-publication reports, mismatched fixture/roster IDs and cross-team
membership. Retain an SHA-256 digest of normalized inputs/output diagnostics,
not medical details; this is an integrity identifier, not source authentication.
Snapshot output is compatible with rotation inputs. Tests are synthetic;
live source resolution, verified ID crosswalk, complete roster coverage and
commercial rights are still outstanding. No writes to the production tracker.

## Batch research implementation — empirical rotations and evaluation
- V02 uses up to 30 complete, previously observed regulation rotations with
  explicit played flags. Same-absence pool requires at least three observed
  games in which each unavailable player explicitly did not play. Missing
  players are not DNP. Shrink empirical rotations toward V01 with eight
  prior pseudo-games; this fixed weight is uncalibrated.
- Sample 100–5000 complete rotation vectors (default 5000) and whole
  per-player rate vectors. Each draw conserves 240 minutes, caps each
  player at 48, and counts three-pointers within PTS. Report empirical
  quantiles and means; rates across players are independently sampled,
  so team scoring/rebound/assist totals are not jointly constrained.
- Absence audit is an unadjusted descriptive played/DNP points comparison;
  it never modifies V8, and is not a causal injury or defensive/pace effect.
- Pipeline prepares one explicit pregame scenario for both teams, records
  snapshot digest and model identity. Disposable SQLite archive keeps first
  model/team/game forecasts, rejects late/backdated/corrupted records,
  protects UPDATE/DELETE and has no production DB connectivity.
- Paired evaluator uses common game/team/player and pregame scenario,
  reports MAE, signed bias, empirical interval coverage and missingness,
  counts actual explicit DNP separately, and excludes multiple scenarios
  instead of selecting one after the result.
- Minute-error diagnostics report MAE and signed bias for the same paired
  players by verified appearance and explicit DNP. Interval coverage includes
  its denominator for each market. Appearance groups describe outcomes after
  settlement and are unavailable as pregame features.
- Still required: real-source fixture/roster/report ingestion and identity
  crosswalk, licensed data verification, actual chronological calibration
  and all-roster coverage, matchup and position-aware rotation, joint team
  score coupling, adjusted impact estimates, prospective scheduling, and
  approved production integration. No claim of improved real NBA accuracy.
- Documented NBA CDN fields checked against nba_api live boxscore schema:
  https://github.com/swar/nba_api/blob/master/docs/nba_api/live/endpoints/boxscore.md
  Direct sample URL was inaccessible via web retrieval; live schema and
  provider availability remain unverified.

## Source and replay iteration — 27 Nov 2026
Read-only Neon baseline audit of 933 V7.6 player forecast rows across 82
game/team groups: 12 groups have settled minutes for every selected row;
none of 82 predicted minute sums is within 10 seconds of 240. Seven actual
sums match 240 within that tolerance; actual sums range 182–266 among
non-null groups, and OT/selection are not separated. All player IDs are
numeric but zero are NBA-namespaced, and none of the game IDs has the
NBA 002 regular-season format. No identity mapping is inferred.
On 781 matched V7.4/V7.6 player rows, minutes MAE by realized minutes:
0–9 (80): 8.70/8.47; 10–19 (174): 4.03/4.10;
20–29 (261): 3.73/3.79; 30+ (266): 4.22/4.14.
V7.6 signed minute error respectively +8.44, +2.16, -0.51, -3.19.
These are outcome-conditioned descriptive diagnostics, not pregame features
or a valid tuning target without a held-out cohort.

Added bounded read-only NBA CDN capture using fixed schedule and game
URLs, no redirects, finite timeout/size cap, observed timestamps and
content hashes. Collects up to 10 games per explicit diagnostic call;
CI checks at most 2. Schedule fixture and strict boxscore reconciliation
must agree. CI diagnostic success does not mean live data verified:
read the source_verified_in_this_run field and rejection reasons.
No commercial use permission, complete coverage, or actual source success
has been established. Current captures cannot reconstruct earlier
pregame availability or historical observation timestamps.

Added chronological replay of independently pre-captured cases, one
scenario per game, with historical evidence filtered before either model
runs. Replay clocks are simulated, not true issued forecasts; never
pool replay metrics with prospective metrics or insert replay envelopes
into the live archive. Cases are not inferred from postgame lineups.
Source and replay tests use synthetic fixtures. Latest CI pending.

## Identity and calibration hardening
Snapshot QA on eb5517f passed 28/28 (run 46030848567). Added normalized
whole-report identity resolution restricted to exact Unicode-normalized
names and evidenced aliases in a verified captured team roster; no fuzzy
join, no unresolved or duplicate rows, no partially extracted section.
The report source must attest completeness and capture time; actual PDF
extraction and roster capture still need validation.

Forecast envelopes now explicitly distinguish prospective and captured
replay; the archive refuses replay and paired evaluation rejects mixed
modes. The new availability audit estimates observed appearance frequency
only with at least 50 verified prospective observations across at least
20 games for each explicit status. Thresholds are provisional and not
calibrated; Wilson intervals are descriptive and ignore clustering.
No estimated status probability is applied to any live or V8 forecast.

The offline calibration evaluator takes a training split fixed before
scoring. A result enters training only if its final observation was already
available at the split. It compares a per-status rate to the pooled training
rate on identical held-out cases, reports both Brier scores and status
coverage, and leaves unsupported categories unscored. Keep this historical
evaluation independent of live availability decisions.

Candidate historical source: SportsDataverse hoopR injury-report dataset
https://hoopr.sportsdataverse.org/reference/load_nba_stats_injury_report.html
Documented coverage since 2018-19 includes publication time (US Eastern,
naive), NBA game/team/player IDs, match method, and submission markers.
It does not prove actual capture time; retrospective name matches may use
season boxscores or roster information unavailable at prediction time.
Audit exact source files and license/underlying rights before use; no
download, prospective certification, or production use performed.
Reference roster schema:
https://github.com/swar/nba_api/blob/master/docs/nba_api/stats/endpoints/commonteamroster.md
Official reporting policy: https://www.nba.com/players/injury-report .
Latest tests pending; actual source verification and prospective cohorts
remain release blockers.

## Składy i scenariusze #230

- `build_rotation_plan` przyjmuje snapshot z `build_snapshot` oraz historię
  z poprzednich zweryfikowanych meczów. `lineups` to opcjonalne dowody
  `confirmed` lub `projected` z tą samą tożsamością meczu, dwoma zegarami,
  `evidence_ref` i pięcioma zweryfikowanymi `nba_person_ids`. Brak piątki
  oznacza `unknown`. Konflikt potwierdzonej piątki z dostępnością blokuje wynik.
  Wykluczenie zawodnika z przewidywanej piątki sygnalizuje wolne miejsce.
- Brak świeżego, złożonego raportu dowolnej drużyny blokuje wynik.
  Raport z pominiętym zawodnikiem zostawia go w stanie nieustalonym.
  Dalsza rotacja wymaga jawnego założenia i zweryfikowanej historii.
  `compare_gtd` porównuje `plays` i `sits` przy tych samych danych wejściowych
  i zwraca zmiany minut pozostałych graczy. Scenariusze mają osobne skróty
  i nie dostają wag prawdopodobieństwa.
- `player_intelligence_lineup_shadow_v01` używa wcześniejszego estymatora
  stawek per minuta. `player_intelligence_lineup_empirical_shadow_v01`
  rozszerza scenariusz wynikami empirycznymi przy jawnym `n` i dostatecznej
  historii pełnych rotacji. Każdy draw ma 240 minut dla drużyny, a gracz OUT
  ma zero minut i statystyk oraz pozostaje poza aktywnym payloadem. Osobny
  plan minut jednej możliwej dogrywki ma 25 minut drużyny i maksymalnie 5 na
  gracza. Proporcje z regulacji są założeniem, którego jeszcze nie oceniono na
  historii OT. Budżet minut nie opisuje zmian piątki podczas meczu.
- Do porównania w MAP-01 zachowaj `asof` i `evidence_sha256` jako cutoff i
  skrót wspólnego manifestu wejścia. `snapshot_sha256` identyfikuje sam roster
  i raporty. `scenario_sha256` dodatkowo wiąże założenia i wersję obliczeń.
  Wszystkie skróty sprawdzają zgodność danych, a wiarygodność źródła musi
  potwierdzać dowód przechwycenia. Obecne archiwum SQLite przechowuje pierwszy
  wariant wcześniejszego modelu i drużyny dla meczu.
- Zastępstwa według roli, usage, korekty tempa i rozkładu wyniku oraz
  adaptery modeli V7, V8 i kwart to następne etapy. Ten pakiet daje interfejs
  badawczy dla Player Intelligence oraz testy syntetyczne z pełną rotacją.
  Ocena skuteczności wymaga faktycznych snapshotów archiwizowanych przed
  tipoff i wspólnej rozliczonej próby.

### Lokalny zapis kilku cutoffów

`lineup_forecast_envelope` przyjmuje kompletny plan obu drużyn i jawny moment
issuance. `ResearchArchive.append_lineup_batch` zapisuje wyłącznie prospektywne
rekordy w odrębnej tabeli lokalnego SQLite. Wariant identyfikuje model, NBA ID,
UTC tipoff, UTC cutoff i jawne założenia dla graczy. Zmiana dowodu przy tym
samym kluczu powoduje wycofanie całej transakcji. Ponowienie identycznej koperty
pomija istniejący wpis. Zmieniony tipoff zachowuje oba rekordy do późniejszej
kontroli kwalifikacji kohorty. Dla starszych wyników działa dotychczasowy klucz.

Zapis sprawdza skróty planu i koperty oraz zegar przed zapisem i przed commit.
Używa dotychczasowego okna co najmniej 15 minut przed tipoff i 2 minut od
issuance. `lineup_records()` nadaje się do odczytu zweryfikowanych kopert, a
rozliczenie pozostaje odrębnym etapem. W manifeście próby przechowuj też
zadeklarowane przypadki, dla których nie udało się uzyskać kompletnej prognozy.
Żaden rekord replay nie wchodzi do archiwum prospektywnego. Testy zapisują
wyłącznie do pamięci lub tymczasowego pliku. Do uruchomienia na danych NBA
potrzebna jest zweryfikowana przedmeczowa para rosterów i jawne pokrycie źródeł.

### Prospektywna próba i rozliczenie

`declare_lineup_case` zapisuje deklarację przed cutoffem dla dokładnego NBA ID,
terminu UTC i jawnych założeń GTD. `evaluate_lineup_cohort` czyta te deklaracje,
koperty `lineup_records()` i osobno zweryfikowane wyniki regulacji. Wynik
zachowuje brakujące i oczekujące przypadki, raportuje prognozy spoza manifestu
i odrzuca zmienione koperty, replay oraz rozbieżne dane wejściowe. Rozpoznaje
wyłącznie finał tej samej pary, terminu oraz stabilnego identyfikatora z czasem
obserwacji dostępnym do daty raportu. Brakujący wiersz boxscore pozostaje brakiem.

`evidence_sha256` nadal opisuje wejście konkretnej wersji. Nowy
`comparison_sha256` potwierdza, że oba warianty otrzymały te same składy,
lineup i historię, w tym kompletne wcześniejsze rotacje. Starsze koperty
bez tego pola pozostają dostępne do odczytu. Bez odpowiedniego skrótu para
ma stan `evidence_mismatch`, a wpisy nie są uzupełniane po meczu.

Wyniki są oddzielne dla każdego cutoffu i wariantu GTD. Wspólne minuty,
błędy i przedziały liczy istniejący evaluator. Raport zlicza mecz tylko raz
dla pokrycia, a pełna para potrzebuje obu drużyn, wyników porównywanych graczy
i pokrycia rzeczywiście grających. Te metryki nie rozliczają dogrywek ani nie
wyłaniają zwycięzcy spośród alternatywnych założeń. Pochodzenie deklaracji
i źródeł nadal wymaga osobnej weryfikacji przed oceną rzeczywistych meczów.
