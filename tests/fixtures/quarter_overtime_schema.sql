CREATE TABLE IF NOT EXISTS bestbets_quarter_overtime_evidence (
    season text NOT NULL,
    game_id text NOT NULL,
    start_utc timestamptz NOT NULL,
    away text NOT NULL,
    home text NOT NULL,
    away_final smallint NOT NULL CHECK (away_final BETWEEN 55 AND 200),
    home_final smallint NOT NULL CHECK (home_final BETWEEN 55 AND 200),
    regulation_tie smallint NOT NULL CHECK (regulation_tie BETWEEN 0 AND 200),
    overtime_periods smallint NOT NULL CHECK (overtime_periods BETWEEN 1 AND 16),
    away_periods smallint[] NOT NULL,
    home_periods smallint[] NOT NULL,
    verified_at_utc timestamptz NOT NULL,
    source text NOT NULL CHECK (source='ESPN scoreboard + summary'),
    CHECK (away<>home AND away_final<>home_final),
    CHECK (regulation_tie<=LEAST(home_final,away_final)),
    CHECK (cardinality(away_periods)=4+overtime_periods AND cardinality(home_periods)=4+overtime_periods),
    CHECK (array_ndims(away_periods)=1 AND array_ndims(home_periods)=1
        AND array_lower(away_periods,1)=1 AND array_lower(home_periods,1)=1
        AND array_position(away_periods,NULL) IS NULL AND array_position(home_periods,NULL) IS NULL),
    CHECK (away_periods[1]+away_periods[2]+away_periods[3]+away_periods[4]=regulation_tie
        AND home_periods[1]+home_periods[2]+home_periods[3]+home_periods[4]=regulation_tie),
    CHECK (0<=ALL(away_periods) AND 75>=ALL(away_periods) AND 0<=ALL(home_periods) AND 75>=ALL(home_periods)),
    PRIMARY KEY (season,game_id)
);
