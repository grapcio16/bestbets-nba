/* DOM-light regression of admin aggregate presentation; no network or data. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const root={innerHTML:""};
const context={window:{},document:{getElementById:id=>id==="hz-admin-dashboard"?root:null}};
vm.runInNewContext(fs.readFileSync("bestbets_reference_frontend/admin_model_performance.js","utf8"),context);
const render=players=>{
  context.window.HoopzaroAdmin.render({season:"fixture",models:[],tracker_monitor:{players}},false);
  return root.innerHTML;
};
let html=render({saved:125,settled:41,pending:84,dnp_verified:30,unresolved:54,
                 not_started:12,unresolved_started:42});
assert.match(html,/DNP: 30 · Nierozliczone: 54/);
assert.match(html,/nierozliczone po rozpoczęciu <b>42<\/b> · przed rozpoczęciem <b>12<\/b>/);
assert.match(html,/Potwierdzone DNP nie są oceniane jako zero/);
assert.doesNotMatch(html,/Oczekuje: 84/);
html=render({saved:125,settled:41,pending:84,dnp_verified:null});
assert.match(html,/Oczekuje: 84/);
assert.match(html,/Status DNP jest niedostępny/);
html=render({saved:125,settled:41,pending:84});
assert.match(html,/Oczekuje: 84/);
assert.doesNotMatch(html,/Status DNP jest niedostępny/);
console.log("Admin DNP labels: passed (verified, unavailable, legacy)");
