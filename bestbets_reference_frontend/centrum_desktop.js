/* Desktop Centrum: pure, testable selectors over verified source packets. */
(function(root,factory){
 const api=factory();
 if(typeof module==="object"&&module.exports)module.exports=api;
 else root.HoopzaroCentreDesktop=api;
})(typeof globalThis==="object"?globalThis:this,function(){
 "use strict";
 function dayValid(day){
  if(typeof day!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(day))return false;
  const stamp=Date.parse(day+"T12:00:00Z");
  return Number.isFinite(stamp)&&new Date(stamp).toISOString().slice(0,10)===day;
 }
 function displayDate(day,language){
  return language==="pl"&&dayValid(day)?day.split("-").reverse().join("."):day;
 }
 function offset(day,n){
  if(!dayValid(day))return "";
  const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);
 }
 function complete(data,day){
  if(!data||data.error||data.stale||!dayValid(day))return false;
  const extra=data.calendar_extras?.[day];
  return extra?extra.complete===true&&!extra.error&&!extra.stale:
   Array.isArray(data.calendar_loaded_days)&&data.calendar_loaded_days.includes(day);
 }
 function games(data,day){
  const extra=data?.calendar_extras?.[day];
  const rows=extra?extra.games:data?.calendar_games;
  return (Array.isArray(rows)?rows:[]).filter(g=>g&&g.day===day);
 }
 function unavailableStatus(game){
  const status=(String(game?.state||"")+" "+String(game?.status||"")).replaceAll("_"," ");
  if(/\b(postponed|ppd)\b/i.test(status))return "postponed";
  if(/\bcancell?ed\b/i.test(status))return "canceled";
  if(/\bsuspended\b/i.test(status))return "suspended";
  return "";
 }
 // The header and schedule describe one feed snapshot, even after tip-off.
 // Only the simulation selector below may qualify a future fixture.
 function countStatus(rows,state){
  return rows.filter(g=>g.state===state&&!unavailableStatus(g)).length;
 }
 function upcoming(g,now){
  return g?.state==="scheduled"&&/^\d{6,15}$/.test(String(g.id||""))&&
   /^[A-Z]{3}$/.test(g.away||"")&&/^[A-Z]{3}$/.test(g.home||"")&&
   g.away!==g.home&&g.away!=="NBA"&&g.home!=="NBA"&&
   !unavailableStatus(g)&&dayValid(g.day)&&Number.isFinite(Date.parse(g.start))&&Date.parse(g.start)>now;
 }
 function analysis(data,day,now=Date.now()){
  if(!complete(data,day))return {state:"unavailable",game:null,next:null};
  const rows=games(data,day);
  const candidates=rows.filter(g=>upcoming(g,now)).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start));
  if(candidates.length)return {state:"upcoming",game:candidates[0],next:null};
  const state=!rows.length?"empty":rows.every(g=>g.state==="final"&&!unavailableStatus(g))?"finished":
   rows.some(g=>g.state==="live")?"live":"unavailable";
  // Show only a verified known future fixture, never silently change selected date.
  const today=data.calendar_today;
  const start=dayValid(today)&&today>day?today:day;
  const dates=new Set([...(data.calendar_loaded_days||[]),...Object.keys(data.calendar_extras||{})]);
  const future=[...dates].filter(d=>dayValid(d)&&d>=start&&complete(data,d))
   .flatMap(d=>games(data,d)).filter(g=>upcoming(g,now))
   .sort((a,b)=>Date.parse(a.start)-Date.parse(b.start));
  // Do not call it the league's absolute nearest game if coverage is discontinuous.
  return {state,game:null,next:future[0]||null};
 }
 function recentForm(packet,team,now=Date.now()){
  const source=packet?.teams?.[team];
  if(packet?.season_year!==2027||!Array.isArray(source))return null;
  const seen=new Set(),rows=[];
  for(const g of source){
   const time=Date.parse(g?.start_utc||"");
   if(!g||!/^\d{1,20}$/.test(String(g.id||""))||seen.has(String(g.id))||
      !Number.isFinite(time)||time>=now||!Number.isInteger(g.points)||!Number.isInteger(g.allowed)||
      g.points<0||g.allowed<0||g.points===g.allowed||typeof g.won!=="boolean"||
      g.won!==(g.points>g.allowed))continue;
   seen.add(String(g.id));rows.push({...g,time});
  }
  rows.sort((a,b)=>a.time-b.time);
  const last=rows.slice(-5),n=last.length;
  if(!n)return null;
  const newest=rows[rows.length-1].won;
  let streak=0;
  for(let i=rows.length-1;i>=0&&rows[i].won===newest;i--)streak++;
  const reliable=packet.coverage==="current"&&packet.stale!==true;
  return {n,outcomes:last.map(g=>g.won?"W":"L"),
   points:last.reduce((sum,g)=>sum+g.points,0)/n,
   allowed:last.reduce((sum,g)=>sum+g.allowed,0)/n,
   streak:reliable?(newest?"W":"L")+(streak===rows.length?"≥":"")+streak:"—",
   partial:!reliable||n<5,stale:packet.stale===true};
 }
 // Group awards only within one performance. An absent box score must
 // never turn a missing category into zero or borrow another game's stats.
 function performances(rows,lines,markets){
  const grouped=new Map(),output=[];
  for(const market of markets){
   const player=rows.find(p=>p?.market===market&&/^[0-9a-f]{64}$/.test(p.detail_key||""));
   if(!player){output.push({market});continue;}
   const game=player.game_id||[player.date,player.team,player.opponent].join("/");
   const id=player.athlete_id&&game!=="//"?player.athlete_id+":"+game:player.detail_key;
   if(!grouped.has(id)){
    const item={market,player,awards:new Map(),stats:{},stale:false};
    grouped.set(id,item);output.push(item);
   }
   const item=grouped.get(id),line=lines?.[player.detail_key];
   item.awards.set(market,player);
   if(!line)continue;
   for(const key of markets){
    if(Number.isSafeInteger(line[key])&&line[key]>=0)item.stats[key]=line[key];
   }
   item.stale ||= line.stale===true;
  }
  return output;
 }
 // Recent leaders use a UTC day; the separate awards feed uses NBA/ET.
 // Match the source timestamp, not the display day, before reusing a box score.
 function verifiedWatchLine(result,home,teamKey=code=>code){
  if(!result?.athlete_id||!result.team||!dayValid(result.date)||home?.free_warning)return null;
  const leaders=Array.isArray(home?.free_leaders)?home.free_leaders:[];
  const hits=leaders.filter(p=>p&&String(p.athlete_id)===String(result.athlete_id)&&
    p.team&&teamKey(p.team)===teamKey(result.team)&&p.market===result.market&&p.value===result.value&&
    /^\d+$/.test(String(p.game_id))&&/^[a-f0-9]{64}$/.test(p.detail_key||"")&&
    Number.isFinite(Date.parse(p.event_date))&&new Date(p.event_date).toISOString().slice(0,10)===result.date);
  if(hits.length!==1)return null;
  const row=home.free_leader_lines?.[hits[0].detail_key];
  if(!row||row[result.market]!==result.value||![row.PTS,row.REB,row.AST].every(v=>Number.isSafeInteger(v)&&v>=0))return null;
  return {pts:row.PTS,reb:row.REB,ast:row.AST,date:result.date,...(hits[0].local_date?{local_date:hits[0].local_date}:{}),stale:row.stale===true};
 }
 return {dayValid,displayDate,offset,complete,games,countStatus,upcoming,unavailableStatus,analysis,recentForm,performances,verifiedWatchLine};
});
