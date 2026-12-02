-- Apply after 001_accounts_props_quota.sql in an isolated test database.
BEGIN;
CREATE TABLE IF NOT EXISTS hoopzaro_account_display_preferences (
    account_id TEXT PRIMARY KEY REFERENCES hoopzaro_accounts(account_id) ON DELETE CASCADE,
    language TEXT NOT NULL CHECK (language IN ('', 'en', 'pl')),
    time_zone TEXT NOT NULL CHECK (time_zone = '' OR
        (length(time_zone) <= 100 AND time_zone ~ '^[A-Za-z][A-Za-z0-9_+/-]*$')),
    hour_cycle TEXT NOT NULL CHECK (hour_cycle IN ('', 'h12', 'h23'))
);
COMMIT;
