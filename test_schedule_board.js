/* DOM-free regression checks for the public schedule, runnable with Node. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");

const elements={};
for(const id of ["hzs-board","hzs-date-strip","hzs-source-note","hzv-hero","hzs-match-count","hzv-east","hzv-west"]){
  elements[id]={innerHTML:"",textContent:"",addEventListener(){}};
}
const arrows=[-1,1].map(direction=>({dataset:{hzsDirection:String(direction)},disabled:false,addEventListener(){}}));
const context={window:{HoopzaroTeamLogo:require("./bestbets_reference_frontend/hoopzaro_team_logo.js"),
  HoopzaroScoreboard:require("./bestbets_reference_frontend/hoopzaro_scoreboard.js"),
  HoopzaroCentreDesktop:require("./bestbets_reference_frontend/centrum_desktop.js")},document:{
  getElementById(id){return elements[id]||null},
  querySelector(){return null},
  querySelectorAll(selector){return selector==="#schedule-pane [data-hzs-direction]"?arrows:[]}
},Date,Intl,Number,String,Array,Map,Math};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"bestbets_reference_frontend/schedule.js"),"utf8"),context);
const schedule=context.window.HoopzaroSchedule;
assert.equal(typeof schedule.render,"function");

const day="2026-11-14";
const games=Array.from({length:17},(_,i)=>({
  id:"espn-"+i,day,away:"NYK",home:"IND",state:i%3===0?"live":i%3===1?"final":"scheduled",
  away_score:i%3===2?null:100+i,home_score:i%3===2?null:103+i,
  start:"2026-11-14T02:00:00Z",status:"Q4 02:13"
}));
const data={calendar_today:day,calendar_loaded_days:[day],calendar_games:games,
  form_options:[
    {team:"NYK",wins:9,losses:3,ppg:116.8,record_verified:true},
    {team:"IND",wins:6,losses:7,ppg:112.3,record_verified:true}
  ]};
schedule.render(data);
let html=elements["hzs-board"].innerHTML;
assert.equal((html.match(/class="hzs-game hzs-/g)||[]).length,17,"All 17 games must render");
// V4 keeps season records in its standings and uses buttons for Game Center.
assert.match(elements["hzv-east"].innerHTML,/>NYK</);
assert.match(elements["hzv-east"].innerHTML,/<span>9<\/span><span>3<\/span>/);
assert.match(elements["hzv-east"].innerHTML,/>IND</);
assert.match(elements["hzv-east"].innerHTML,/<span>6<\/span><span>7<\/span>/);
assert.equal(elements["hzs-match-count"].textContent,"17 meczów");
assert.match(elements["hzv-hero"].innerHTML,/MECZ DNIA/);
assert.match(html,/MECZE · 17/);
assert.match(html,/class="hz-team-logo" data-team="NYK"/);
assert.match(elements["hzv-hero"].innerHTML,/class="hz-team-logo" data-team="IND"/);
assert.match(html,/>LIVE</);
assert.match(html,/>Koniec</);
assert.match(html,/>Początek</);
assert.equal((html.match(/class="hzs-rows"/g)||[]).length,1,"One full-width list for every status");
assert.doesNotMatch(html,/hzs-columns/,"No blank second column");
assert.equal((html.match(/hzs-live"/g)||[]).length,6);
assert.equal((html.match(/hzs-final"/g)||[]).length,6);
assert.equal((html.match(/hzs-scheduled"/g)||[]).length,5);
assert.doesNotMatch(html,/typ dnia|kurs|projekcja/i);
assert.match(elements["hzs-date-strip"].innerHTML,/aria-pressed="true"/);

const unavailable={...data,form_options:[{team:"NYK",wins:2,losses:2,ppg:null,record_verified:false}]};
schedule.render(unavailable);
html=elements["hzs-board"].innerHTML;
assert.doesNotMatch(html,/116,8 PPG/);
assert.match(elements["hzv-east"].innerHTML,/Brak potwierdzonej tabeli/);

schedule.render({...data,calendar_games:games.filter(game=>game.state==="scheduled")});
html=elements["hzs-board"].innerHTML;
assert.equal((html.match(/class="hzs-game hzs-/g)||[]).length,5);
assert.equal((html.match(/class="hzs-rows"/g)||[]).length,1);
assert.doesNotMatch(html,/hzs-columns|hzs-live|hzs-final/);

const offDay={calendar_today:day,calendar_loaded_days:[day],calendar_games:[],form_options:[]};
schedule.render(offDay);
assert.match(elements["hzs-board"].innerHTML,/Brak potwierdzonych spotkań NBA/);

console.log("HOOPZARO schedule UI checks passed");

// L5 on a Warsaw calendar day. Neither team plays on the selected date.
context.Date=class extends Date {static now(){return Date.parse("2026-12-01T04:00:00Z")}};
const finalGame={id:"401100123",away:"NYK",home:"IND",state:"final",
  away_score:110,home_score:98,start:"2026-11-12T03:00:00Z"};
const sample={...data,calendar_games:[finalGame,
  {...finalGame,id:"401100125",state:"live"},
  {...finalGame,id:"401100126",home_score:110},
  {...finalGame,id:"401100127",start:"2026-11-14T23:10:00Z"}]};
const l5=()=>Array.from(elements["hzv-east"].innerHTML.matchAll(/class="hzv-stand-form">([^]*?)<\/span>/g),
  m=>[...m[1].matchAll(/>(W|L)<\/b>/g)].map(b=>b[1]).join("")).slice(1);
schedule.render(sample);
assert.deepEqual(l5(),["W","L"]);
const row={id:finalGame.id,start_utc:finalGame.start,points:110,allowed:98,won:true};
const recent={season_year:2027,teams:{NYK:[row,{...row,id:"401100456",start_utc:"2026-11-16T00:00:00Z"}]}};
schedule.render(sample,null,recent);
assert.deepEqual(l5(),["W","L"],"No duplicates or future results");
const earlier=Array.from({length:6},(_,i)=>({...row,id:String(1000+i),
  start_utc:"2026-11-0"+(1+i)+"T21:00:00Z",points:i%2?100:90,won:!!(i%2)}));
schedule.render(sample,null,recent,{day,packet:{season_year:2027,teams:{NYK:earlier}}});
assert.deepEqual(l5(),["LWLWW","L"],"Five most recent confirmed results in ascending order");
