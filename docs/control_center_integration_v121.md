# Control Center V12.1 integration

- Keep account quota migration 001 and display preferences migration 002 unchanged. Admin audit SQL is numbered 004 to avoid the Core/Platform 002 collision; it targets the dedicated audit database only, after explicit review. No database changes are run by this integration.
- Keep the existing consent-aware `usage_analytics_pilot.py` and consent receipts as the sole usage collection path. Do not copy the older Core `usage_analytics.py` or its combined 003 schema over the deployed pilot. Control Center reads bounded aggregate data only; unavailable tables must remain visibly unavailable, not zero.
- Test the dedicated route and public query route with non-admin denial, and the unchanged public default. Audit storage is opt-in. No production config, secrets, worker flags, Stripe live access or deployment changes.
- QA must verify actual pilot schema compatibility and data scope before any production activation. This commit does not establish commercial release readiness.
