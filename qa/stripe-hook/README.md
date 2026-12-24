# PR 273 test receiver

In a temporary directory, copy index.mjs and test.mjs. Run
`npm install --ignore-scripts --no-save @neondatabase/serverless@1.2.2`
and copy node_modules/@neondatabase/serverless/index.mjs alongside them as neon.mjs.
Run `node --test test.mjs` with Node 24. Deploy only index.mjs and neon.mjs
to the existing Frankfurt test function stripe273. Use the test database
hoopzaro_billing_sandbox, STRIPE_ACCOUNT and the endpoint-specific secret
STRIPE_WEBHOOK_SECRET. Never supply a Stripe API key to this receiver.
Use snapshot events with API 2024-06-20 on /stripe/sandbox.
The event ledger requires a unique event_id. It does not grant access.
