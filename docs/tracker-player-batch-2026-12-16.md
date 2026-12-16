# Player settlement batching — isolated proposal

Replace one SQL UPDATE per played athlete with bounded parameter-bound arrays,
up to 256 unique event/athlete/team keys per update. All existing model rows
for an eligible key are settled together. First valid duplicate wins, matching
the previous append-only updates. No changes to forecast creation, model math,
eligibility, DNP sidecar, user interface or actual-stat validation. Missing
three-point observations remain SQL NULL; no inferred zeros. No existing
actuals are overwritten.

Acceptance gate: focused mock tests, actual disposable PostgreSQL fixture
(including repeat execution, multiple models, wrong team, late forecasts and
DNP), and main regression. No production timing claim before an approved
deployment and a subsequent real settlement cycle.
