const test=require("node:test");
const assert=require("node:assert/strict");
const d=require("./bestbets_reference_frontend/centrum_desktop.js");
test("watch card reuses only a complete matching box score across UTC and NBA day boundaries",()=>{
 const player={athlete_id:"101",team:"BOS",date:"2026-12-16",market:"PTS",value:38};
 const key="d".repeat(64),leader={...player,game_id:"401000001",detail_key:key,date:"2026-12-15",event_date:"2026-12-16T01:00:00Z"};
 const home={free_leaders:[leader],free_leader_lines:{[key]:{PTS:38,REB:12,AST:0}}};
 assert.deepEqual(d.verifiedWatchLine(player,home),{pts:38,reb:12,ast:0,date:player.date,stale:false});
 const {teamKey}=require("./bestbets_reference_frontend/hoopzaro_team_logo.js");
 const spurs={...home,free_leaders:[{...leader,team:"SAS"}]};
 assert.equal(d.verifiedWatchLine({...player,team:"SA"},spurs,teamKey).reb,12);
 assert.equal(d.verifiedWatchLine({...player,team:"SAC"},spurs,teamKey),null);
 for(const change of [{athlete_id:"102"},{team:"PHI"},{value:39},{date:"2026-12-15"}])
  assert.equal(d.verifiedWatchLine({...player,...change},home),null);
 assert.equal(d.verifiedWatchLine(player,{...home,free_leaders:[leader,leader]}),null);
 delete home.free_leader_lines[key].AST;
 assert.equal(d.verifiedWatchLine(player,home),null);
});
test("one performance retains all leader awards and only that game's verified line",()=>{
 const pts={athlete_id:"101",game_id:"401000001",detail_key:"a".repeat(64),market:"PTS",value:38};
 const reb={...pts,market:"REB",detail_key:"b".repeat(64),value:17};
 const ast={...pts,market:"AST",detail_key:"c".repeat(64),game_id:"401000002",value:13};
 const rows=d.performances([pts,reb,ast],{[reb.detail_key]:{PTS:38,REB:17,AST:0}},["PTS","REB","AST"]);
 assert.equal(rows.length,2);
 assert.deepEqual([...rows[0].awards.keys()],["PTS","REB"]);
 assert.deepEqual(rows[0].stats,{PTS:38,REB:17,AST:0});
 assert.equal(rows[1].stats.PTS,undefined);
 assert.equal(rows[1].awards.get("AST").value,13);
});
const now=Date.parse("2026-12-09T14:00:00Z");
const final={id:"401000001",day:"2026-12-09",start:"2026-12-09T01:00:00Z",away:"BOS",home:"ATL",state:"final"};
const future={id:"401000002",day:"2026-12-11",start:"2026-12-11T00:00:00Z",away:"DET",home:"PHI",state:"scheduled"};
const data={calendar_today:"2026-12-09",calendar_loaded_days:["2026-12-09","2026-12-10","2026-12-11"],calendar_games:[final,future]};
test("strict Gregorian calendar and range navigation",()=>{
 assert.equal(d.dayValid("2026-02-30"),false);
 assert.equal(d.dayValid("2028-02-29"),true);
 assert.equal(d.offset("2026-12-31",1),"2027-01-01");
});
test("finished and empty days do not silently substitute a match",()=>{
 const a=d.analysis(data,"2026-12-09",now);
 assert.equal(a.state,"finished");assert.equal(a.game,null);assert.equal(a.next.id,future.id);
 const b=d.analysis(data,"2026-12-10",now);
 assert.equal(b.state,"empty");assert.equal(b.game,null);assert.equal(b.next.id,future.id);
 assert.equal(d.analysis(data,"2026-12-11",now).game.id,future.id);
});
test("live, overdue, invalid or unverified fixtures cannot enable pregame",()=>{
 for(const g of [{...final,state:"live"},{...final,state:"scheduled"},{...final,state:"postponed"},{...final,id:"fake",state:"scheduled"}]){
  assert.equal(d.analysis({...data,calendar_games:[g,future]},"2026-12-09",now).game,null);
 }
 assert.equal(d.analysis({...data,stale:true},"2026-12-11",now).state,"unavailable");
 assert.equal(d.analysis({...data,calendar_extras:{"2026-12-11":{games:[future],complete:false}}},"2026-12-11",now).game,null);
 for(const status of ["STATUS_POSTPONED","Postponed","PPD","Canceled","Cancelled","Suspended"]){
  const withdrawn={...future,status};
  assert.notEqual(d.unavailableStatus(withdrawn),"");
  assert.equal(d.upcoming(withdrawn,now),false);
  assert.equal(d.analysis({...data,calendar_games:[final,withdrawn]},"2026-12-09",now).next,null);
 }
});
test("real L5 calculations sort by time, reject future and invalid scores, retain sample labels",()=>{
 const rows=[0,1,2,3,4,5].map(i=>({id:String(401000010+i),start_utc:"2026-12-0"+(i+1)+"T01:00:00Z",points:100+i,allowed:i===2?120:90,won:i!==2}));
 const packet={season_year:2027,coverage:"current",stale:false,teams:{BOS:[...rows].reverse().concat(rows[0],{...rows[0],id:"401000099",start_utc:"2026-12-10T00:00:00Z"})}};
 const r=d.recentForm(packet,"BOS",now);
 assert.deepEqual(r.outcomes,["W","L","W","W","W"]);assert.equal(r.n,5);assert.equal(r.points,103);assert.equal(r.allowed,96);assert.equal(r.streak,"W3");
 const partial=d.recentForm({...packet,coverage:"partial"},"BOS",now);assert.equal(partial.partial,true);assert.equal(partial.streak,"—");
 assert.equal(d.recentForm(packet,"ATL",now),null);
});

test("schedule counts use the selected snapshot, simulation requires future tipoff",()=>{
 const day="2026-12-26",fixture={day,state:"scheduled",away:"POR",home:"WAS",id:"401910187",start:"2026-12-26T18:00:00Z"};
 const data={calendar_loaded_days:[day],calendar_games:[fixture,{...fixture,state:"final"},
  {...fixture,status:"postponed"},{...fixture,state:"live"},{...fixture,day:"2026-12-27"}]};
 const rows=d.games(data,day);
 assert.equal(d.countStatus(rows,"scheduled"),1);
 assert.equal(d.countStatus(rows,"final"),1);
 assert.equal(d.countStatus(rows,"live"),1);
 assert.equal(d.upcoming(fixture,Date.parse("2026-12-27T01:00:00Z")),false);
});

test("Warsaw day, earliest available tipoff, manual date and rollover",()=>{
 const day="2026-12-26",tomorrow="2026-12-27";
 const early={...future,id:"401910187",day,start:"2026-12-26T19:00:00+01:00"};
 const late={...early,id:"401910188",start:"2026-12-26T20:30:00Z"};
 const midnight={...early,id:"401910189",day:tomorrow,start:"2026-12-26T23:00:00Z"};
 const packet={calendar_today:day,calendar_loaded_days:[day,tomorrow],
  calendar_games:[midnight,late,early]};
 const before=Date.parse("2026-12-26T17:15:00+01:00");
 assert.equal(d.analysis(packet,day,before).game.id,early.id);
 assert.equal(d.analysis(packet,tomorrow,before).game.id,midnight.id);
 assert.equal(d.analysis(packet,day,Date.parse(early.start)).game.id,late.id);
 assert.equal(d.analysis(packet,day,Date.parse(late.start)).next.id,midnight.id);
 assert.equal(d.displayDate(day,"pl"),"26.12.2026");
 assert.equal(d.displayDate(day,"en"),day);
});
