/* Parse every classic script actually loaded by the shipped frontend.
 * No browser, application execution, network access or synthetic data required. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const root=path.join(__dirname,"bestbets_reference_frontend");
const html=fs.readFileSync(path.join(root,"index.html"),"utf8");
const sources=new Set();
let inline=0;
for(const match of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)){
  const src=match[1].match(/\bsrc\s*=\s*["']([^"']+)["']/i);
  if(src){
    assert.match(src[1],/^[A-Za-z0-9_.-]+\.js$/,"Unexpected script location");
    new vm.Script(fs.readFileSync(path.join(root,src[1]),"utf8"),{filename:src[1]});
    sources.add(src[1]);
  }else if(match[2].trim()){
    new vm.Script(match[2],{filename:"index.html:inline-"+(++inline)});
  }
}
for(const required of ["centrum_desktop.js","schedule.js","simulations.js","players.js","teams.js"]){
  assert.ok(sources.has(required),"Missing entry script: "+required);
}
assert.ok(inline>0,"Expected inline app shell");
console.log("PASS: "+sources.size+" linked scripts and "+inline+" inline scripts parsed");
