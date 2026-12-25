import { test } from "node:test";
import assert from "node:assert/strict";
import { createHmac, randomBytes } from "node:crypto";
import { receive } from "./index.mjs";

const env = { STRIPE_ACCOUNT: "acct_test", STRIPE_WEBHOOK_SECRET: "whsec_" + randomBytes(24).toString("hex") };
function request(changes = {}, age = 0, suffix = "") {
  const body = JSON.stringify({object:"event", id:"evt_test", type:"invoice.paid",
    api_version:"2024-06-20", livemode:false, ...changes});
  const t = Math.floor(Date.now()/1000) - age;
  const digest = createHmac("sha256", env.STRIPE_WEBHOOK_SECRET).update(t+"."+body).digest("hex");
  return new Request("https://test.invalid/stripe/sandbox", {method:"POST",
    body:body+suffix, headers:{"Stripe-Signature":"t="+t+",v1="+digest}});
}

test("only records the event ID and type", async () => {
  const rows = [];
  assert.equal((await receive(request(), env, (...args)=>rows.push(args))).status, 204);
  assert.deepEqual(rows,[["evt_test","invoice.paid"]]);
});
for (const [name,args] of [["altered bytes",[{},0," "]],["expired",[{},305]],
  ["live",[{livemode:true}]],["wrong account",[{account:"acct_other"}]],
  ["wrong version",[{api_version:"unknown"}]]]) {
  test("reject "+name,async ()=>{
    let writes = 0;
    assert.equal((await receive(request(...args),env,()=>writes++)).status,400);
    assert.equal(writes,0);
  });
}
test("missing secret and storage errors are retryable",async ()=>{
  assert.equal((await receive(request(),{},()=>{})).status,503);
  assert.equal((await receive(request(),env,()=>{throw Error("storage");})).status,503);
});
