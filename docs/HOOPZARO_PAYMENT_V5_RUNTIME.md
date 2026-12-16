# PAYMENT V5 — isolated test runtime, NO-GO live

Candidate only. Do not deploy, migrate, schedule, create Checkout or configure Stripe without owner approval. Separate from legacy sandbox and MASTER UPDATE. No real credentials belong in this document, repository, chat or logs.

## Roles and activation

Provision a fresh disposable PostgreSQL database `hoopzaro_billing_v2_test` with TLS certificate verification, separate from analytics/production/legacy sandbox. Create the original QA role `hz_billing_v2_test_app` for the preceding migrations/tests only. Create the three runtime LOGIN roles `hz_billing_v2_test_checkout`, `hz_billing_v2_test_worker`, `hz_billing_v2_test_intake` with no ownership, elevated flags or membership; grant CONNECT and public schema USAGE, never CREATE. Restrict connectivity to the test environment. Keep the owner and QA role out of runtime secrets. The broad legacy QA grants remain for disposable QA only; review/disable its login before exposing any test endpoint. Apply migrations as owner in order:

1. `billing_v2_test_attempt_v1.sql`
2. `billing_v2_test_entitlement_v1.sql`
3. `billing_v2_test_event_v1.sql`
4. `billing_v2_test_stripe_account_v1.sql`
5. `billing_v2_test_refresh_v1.sql`
6. `billing_v2_test_runtime_roles_v1.sql`

Do not run on an existing database. V5 checks effective permissions on the four candidate tables on every transaction. It rejects wrong current/session user, wrong database, elevated roles, memberships, CREATE privilege, destructive grants and unexpected column privileges. This is intentionally conservative and expensive; measure PG overhead. It is not a comprehensive audit of unrelated tables, security-definer functions, schema ownership, network policy or secret management. A dedicated database and separate secrets are still mandatory.

All environment names below have prefix `HOOPZARO_BILLING_V2_TEST_`. For each process only, set `RUNTIME_ENABLED=true`, `RUNTIME_ROLE=checkout|worker|intake` (one literal role), and `STRIPE_ACCOUNT=acct_...` (same verified test merchant across roles). Set the corresponding `CHECKOUT_DATABASE_URL`, `WORKER_DATABASE_URL` or `INTAKE_DATABASE_URL` to a TLS-verified connection URL with its own role, path `/hoopzaro_billing_v2_test` and only `?sslmode=verify-full`. Configure trust roots according to provider; do not lower TLS verification. The worker and checkout require `TESTERS` (comma-separated, 1–10 distinct dedicated 64-char lowercase account HMACs), `WEEKLY_PRICE_ID`, `WEEKLY_PRODUCT_ID`, `MONTHLY_PRICE_ID`, `MONTHLY_PRODUCT_ID`. Same values across those two processes. Preserve the existing pilot's key/data; do not reuse legacy price IDs. Neither process accepts browser-supplied identity.

- Checkout: `CHECKOUT_STRIPE_KEY` = restricted test key, read Account/Price and Checkout Sessions, write Checkout Sessions only; verify exact provider permissions. No command for creating Checkout is exposed in V5. Future isolated authenticated UI must derive the account HMAC from verified server identity and use `build_service`/`preflight` only after approval. No entitlement or event table privileges.
- Worker: `WORKER_STRIPE_KEY` = **different** restricted test key, read-only Account, Prices, Checkout Sessions, Subscriptions, Invoices, Payment Intents, Charges, Disputes, Events; verify exact Stripe permission labels and no write access. Code blocks POST. No ability to insert inbox events or create reservations. The prefix alone cannot prove provider-side restricted key permissions.
- Intake: `INTAKE_WEBHOOK_SECRET` from the exact test endpoint/account, API version `2024-06-20`. No Stripe API key; only event insert and selected columns for deduplication. No entitlement privileges. A webhook secret prefix alone cannot distinguish live vs test, so match the endpoint in dashboard; receiver independently rejects livemode=true. Do not share secrets across roles.

The runtime rejects other roles' named credentials in its own environment, but cannot prove isolation between different processes or matching tester allowlists across deployments. Use separate secret scopes and service identities. Rotate test keys separately.

## Launch contract (not executed)

Install vetted compatible `psycopg`, `stripe`, and a production-capable WSGI server into isolated test runtime; pin and verify versions before exposing HTTPS. Intake: use the zero-argument WSGI factory `billing_runtime_v5:intake_app()` (for example via Gunicorn factory syntax). Startup checks for the Stripe SDK before building the app. Bind only behind an HTTPS reverse proxy with body cap 256 KiB and timeouts, path `/stripe/v2-test`, POST only. Do not expose debug server. Confirm SDK signature test and signed event delivery first. No public checkout UI yet.

Worker: explicit `python -m billing_runtime_v5 worker-once`. No default command, no daemon, no scheduler in this patch. Proposed external supervisor: one invocation per 30–60 seconds, no overlapping runs, hard process timeout e.g. 90 seconds (soft tick budget 40 s, network and database calls can overrun). Monitor runtime, 300 s entitlement TTL and 120 s refresh schedule; this cadence is a pilot hypothesis, not a capacity guarantee. For example, on a dedicated Linux host a supervisor may use `timeout --kill-after=5s 90s python -m billing_runtime_v5 worker-once` after approval. Do not rely on GitHub Actions cron for this 120 s target. No external monitoring or scheduled task was created.

Exit 0 = completed tick without detected attention; 2 = attention needed (queue, errors, budget, lease loss); 1 = startup/runtime failure. Process termination/absence of a recent successful tick is also an alert, not success. Log only the fixed aggregate JSON fields; do not forward raw exceptions or environment. External supervisor must alert owner on repeated exit 1/2 or missing heartbeat, with deduplication; notification destination and service not configured. A healthy report is not proof every subscriber is entitled. Checkout price preflight validates both current prices and exact Stripe account; inactive/mismatched prices stop runtime (pilot restriction). No automatic dead-event redrive or retry after expired checkout.

## Acceptance gates

Run local regression; use a fresh disposable PostgreSQL DB with the six migrations and all QA/role tests. V5 opt-in `HOOPZARO_BILLING_V2_RUNTIME_DISPOSABLE_QA=true` plus `HOOPZARO_BILLING_V2_TEST_{CHECKOUT,WORKER,INTAKE}_DATABASE_URL` (all three for the separate QA process only). No Stripe calls in role tests. Verify the actual restricted keys, TLS, signed Stripe SDK events, Checkout for each plan, renew/cancel/refund/failure in Stripe Test, missed webhooks, role mismatch, supervisor kill/restart, monitoring and latency. Confirm hosted OIDC and per-account Premium gate before production planning. No live payment or production permission changes until separately approved.
