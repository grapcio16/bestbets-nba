# Account registry / Free Props — integration gate

This branch integrates the opt-in persistence layer into the public app behind server-only feature flags. Both flags default to off; no production database migration has been executed.

- Use a dedicated server-only account database URL and a stable randomly generated HMAC key of at least 32 bytes. Never commit either. Loss or rotation of the key changes account IDs; plan migration before rotation.
- Record only a verified OIDC issuer/subject pseudonym, first and last observed timestamp, and last observed role. The role snapshot never grants entitlement. No email, raw OIDC claim, IP or password is persisted.
- Registry counts will describe observed signed-in accounts since activation, not all accounts registered at the identity provider. Define retention, deletion process, disclosure and lawful basis before enabling collection. Pseudonyms remain personal data.
- A unique (account_id, quota_day) constraint atomically admits one request per account. The provisional reset is midnight UTC, not local browser time. Guests must log in. Multiple separate identities remain a potential abuse vector.
- Validate query before reserving; keep reservation token entirely server-side; publish a result only after reservation succeeds. On a confirmed failure before disclosure, refund that exact reservation. A process crash or ambiguous DB commit may leave a quota consumed until the next day; do not automatically refund an uncertain result.
- Bind any Free result cache to the verified account and quota date; clear it on identity change and date rollover. Do not use the Premium entitlement flag to expose any other paid output.
- Preserve current OIDC roles, Premium checkout and admin bypass. Never use a browser-supplied role, date or identity as authority. The draft preserves the existing allowlists. Review the separate subject allowlist changes from #225 with Core before adopting them.
- Stripe summaries are read-only and do not grant or revoke Premium. A real fulfillment service must verify signed events, bind the Stripe customer/subscription to the verified account, handle renewal, payment failure, cancellation, recovery and replay/out-of-order events, and reconcile against Stripe. Keep live payments disabled until end-to-end sandbox tests pass.
- Before launch: disposable PostgreSQL concurrency tests, real server integration tests, browser tests, privacy review, controlled migration/rollback plan, and explicit feature enablement. No production writes until these gates are cleared.


## Web draft #226

This draft imports the registry and schema from Core #225 at `41ff5d22db2bddc9c065b199e07cb49d8d720313`. The only quota store used in the candidate is `hoopzaro_props_daily`. The #220 Warsaw quota and its mobile endpoints remain in their separate draft. Account identity follows the current verified OIDC session.

At UTC rollover, the application clears the previous day's result on the next request. If analysis started before midnight and finishes after it, the server refunds that request's exact reservation before returning a retry message. An unavailable store leaves the analysis unavailable until it recovers. Display language, IANA timezone and hour format affect only presentation.

Opening Props from a verified Centrum row pre-populates an editable example. The browser submits only after an explicit request. A stale session epoch cannot reserve a Free day. The former in-browser Centrum referral counter is no longer read or updated.

The flags default to off. Do not apply the schema to production as part of candidate testing. A migration from an already active quota backend requires a coordinated cutover that preserves consumed days across web and mobile. This draft has no production migration, mobile quota integration or enabled billing.
