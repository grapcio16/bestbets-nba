// Isolated Neon Functions inbox. No payment API access or entitlement grants.
import { createHmac, timingSafeEqual } from "node:crypto";
import { neon } from "./neon.mjs";

const accepted = new Set([
  "checkout.session.completed", "checkout.session.async_payment_succeeded",
  "checkout.session.async_payment_failed", "invoice.paid", "invoice.payment_failed",
  "customer.subscription.created", "customer.subscription.updated",
  "customer.subscription.deleted", "charge.refunded", "charge.dispute.created",
  "charge.dispute.closed"
]);
const limit = 262144;
const reply = status => new Response(null, {status, headers:{"Cache-Control":"no-store"}});

async function persist(id, type) {
  const url = process.env.DATABASE_URL;
  if (new URL(url).pathname !== "/hoopzaro_billing_sandbox") throw Error("database");
  const sql = neon(url);
  await sql`INSERT INTO public.hz_sandbox_webhook_events(event_id,event_type)
    VALUES (${id},${type}) ON CONFLICT(event_id) DO NOTHING`;
}

export async function receive(request, env, record = persist) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/stripe/sandbox")
    return reply(404);
  const secret = env.STRIPE_WEBHOOK_SECRET;
  if (!/^whsec_[A-Za-z0-9_]{16,}$/.test(secret || "") || !/^acct_[a-zA-Z0-9]+$/.test(env.STRIPE_ACCOUNT || ""))
    return reply(503);
  const sig = request.headers.get("stripe-signature");
  if (!sig || sig.length > 4096 || !request.body || Number(request.headers.get("content-length")) > limit)
    return reply(400);
  const parts = sig.split(",").map(x=>x.trim());
  const stamps = parts.filter(x=>x.startsWith("t="));
  if (stamps.length !== 1 || !/^t=\d{1,12}$/.test(stamps[0])) return reply(400);
  const ts = stamps[0].slice(2);
  if (Math.abs(Math.floor(Date.now()/1000)-Number(ts)) > 300) return reply(400);
  let event;
  try {
    let length=0;
    const chunks=[];
    for await (const chunk of request.body) {
      length+=chunk.byteLength;
      if (length>limit) return reply(400);
      chunks.push(chunk);
    }
    const bytes=Buffer.concat(chunks);
    const mac=createHmac("sha256",secret).update(ts+".").update(bytes).digest();
    if (!parts.some(x=>/^v1=[a-f0-9]{64}$/.test(x) &&
          timingSafeEqual(mac,Buffer.from(x.slice(3),"hex")))) return reply(400);
    event=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
  } catch { return reply(400); }
  if (event?.object !== "event" || event.livemode !== false || event.api_version !== "2024-06-20" ||
      (event.account != null && event.account !== env.STRIPE_ACCOUNT) ||
      typeof event.type !== "string" || typeof event.id !== "string" ||
      !/^evt_[a-zA-Z0-9_]{1,200}$/.test(event.id)) return reply(400);
  if (!accepted.has(event.type)) return reply(204);
  try { await record(event.id,event.type); } catch { return reply(503); }
  return reply(204);
}

export default { fetch(request) { return receive(request, process.env); } };
