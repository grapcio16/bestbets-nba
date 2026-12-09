/* HOOPZARO Terminarz v4: verified NBA, approved scoreboard and separate FREE Game Center. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const esc=value=>String(value==null?"":value).replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const WARSAW="Europe/Warsaw",FAV_KEY="hoopzaro.schedule.favoriteTeams.v1";
const OPEN_GAME_KEY="hoopzaro.schedule.openGame.v1";
const VALID=new Set("ATL BOS BKN CHA CHI CLE DAL DEN DET GSW HOU IND LAC LAL MEM MIA MIL MIN NOP NYK OKC ORL PHI PHX POR SAC SAS TOR UTA WAS".split(" "));
const EAST=new Set("ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS".split(" "));
const WEST=new Set([...VALID].filter(t=>!EAST.has(t)));
let preferences={language:"pl",locale:"pl-PL"};
const t=(key,values)=>window.HoopzaroI18n.translate(key,preferences,values);
const copy=(key,values)=>esc(t(key,values));
const WEEKDAYS={pl:["Nd","Pn","Wt","Śr","Cz","Pt","Sb"],en:["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]};
const MONTHS=["stycznia","lutego","marca","kwietnia","maja","czerwca","lipca","sierpnia","września","października","listopada","grudnia"];
const MONTH_CAP=["Styczeń","Luty","Marzec","Kwiecień","Maj","Czerwiec","Lipiec","Sierpień","Wrzesień","Październik","Listopad","Grudzień"];
let callback=null,selectedDay="",selectedGameId="",selectedFilter="all",requestedDay="";
let requestedDetailsId="",lastData=null,lastDetails=null,monthView="",searchText="",historyTab="h2h";
let renderedGameId="",listReturn=null,teamRecentResults=null,chartMode="score";
const expandedTables=new Set();
const readFavorites=()=>{try{const obj=JSON.parse(localStorage.getItem(FAV_KEY)||"[]");return Array.isArray(obj)?obj.filter(x=>VALID.has(x)):[];}catch(_){return [];}};
const favorites=new Set(readFavorites());
const safeDay=value=>/^\d{4}-\d{2}-\d{2}$/.test(String(value||""))&&!Number.isNaN(Date.parse(value+"T12:00:00Z"));
const noon=day=>new Date(day+"T12:00:00Z");
function shiftDay(day,offset){const d=noon(day);d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
function localDay(value){const d=new Date(value);if(!Number.isFinite(d.getTime()))return "";
 const parts=new Intl.DateTimeFormat("en-GB",{timeZone:WARSAW,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(d);
 const part=k=>parts.find(p=>p.type===k)?.value||"";return part("year")+"-"+part("month")+"-"+part("day");
}
function today(){return localDay(new Date().toISOString())}
function withinRange(day){return safeDay(day)&&Math.abs((noon(day)-noon(today()))/86400000)<=366}
/* Streamlit can remount a custom component after a server rerun (for example
   while loading ESPN box scores). Preserve only public fixture/list state,
   never private account or player data, and guard unavailable sessionStorage. */
function readOpenGame(){
 try{
  const item=JSON.parse(sessionStorage.getItem(OPEN_GAME_KEY)||"null");
  return item&&/^\d{6,15}$/.test(String(item.id||""))&&withinRange(item.day)?item:null;
 }catch(_){return null;}
}
function saveOpenGame(game){
 try{if(game)sessionStorage.setItem(OPEN_GAME_KEY,JSON.stringify(game));
     else sessionStorage.removeItem(OPEN_GAME_KEY);}catch(_){}
}
const previousGame=readOpenGame();
if(previousGame){
 selectedGameId=String(previousGame.id);selectedDay=previousGame.day;
 if(["all","live","scheduled","final","favorites"].includes(previousGame.filter))selectedFilter=previousGame.filter;
 if(typeof previousGame.query==="string")searchText=previousGame.query.slice(0,100);
 if(previousGame.listReturn&&typeof previousGame.listReturn==="object")listReturn=previousGame.listReturn;
}

function formatEnglishDay(day,options){
 return new Intl.DateTimeFormat(preferences.locale,{timeZone:"UTC",...options}).format(noon(day));
}
function shortDate(day){
 const d=noon(day);
 return preferences.language==="pl"?d.getUTCDate()+" "+MONTHS[d.getUTCMonth()]:
  formatEnglishDay(day,{day:"numeric",month:"long"});
}
function fullDate(day){
 return preferences.language==="pl"?shortDate(day)+" "+noon(day).getUTCFullYear():
  formatEnglishDay(day,{year:"numeric",month:"long",day:"numeric"});
}
function fullHistoryDate(start){
 const day=localDay(start);
 return safeDay(day)?fullDate(day):"—";
}
function calendarDate(day){
 return noon(day).getUTCFullYear()===noon(today()).getUTCFullYear()?shortDate(day):fullDate(day);
}
function localTime(value,calendarZone=WARSAW){const d=new Date(value);return Number.isFinite(d.getTime())?
 (window.HoopzaroI18n?.displayTime(value,{calendarZone})??new Intl.DateTimeFormat("pl-PL",{timeZone:WARSAW,hour:"2-digit",minute:"2-digit",hour12:false}).format(d)):"—"}
function displayDate(day){return day===today()?t("scheduleToday")+", "+shortDate(day):calendarDate(day)}
/* The middle selector shows the selected Warsaw-local day.
   It still acts as a quick return-to-today control on other dates. */
function selectedDateLabel(day){
 const reference=today();
 if(day===reference)return t("scheduleToday");
 if(day===shiftDay(reference,-1))return t("scheduleYesterday");
 if(day===shiftDay(reference,1))return t("scheduleTomorrow");
 return calendarDate(day);
}
function persistFavorites(){try{localStorage.setItem(FAV_KEY,JSON.stringify([...favorites].sort()))}catch(_){}}
function favGame(game){return favorites.has(game.away)||favorites.has(game.home)}
function star(code,id,side){if(!VALID.has(code))return "";
 const is=favorites.has(code),title=t(is?"scheduleRemoveFavorite":"scheduleAddFavorite",{team:code});
 return '<button type="button" class="hzs-favorite-star hzs-favorite-'+side+(is?' is-favorite':'')+
  '" data-hzs-star="'+esc(code)+'" data-hzs-star-game="'+esc(id)+'" aria-label="'+esc(title)+
  '" aria-pressed="'+String(is)+'" title="'+esc(title)+'">'+(is?'★':'☆')+'</button>';
}
function selectedGames(data,day=selectedDay){
 const extra=data?.calendar_extras?.[day];
 if(extra&&typeof extra==="object")return {games:Array.isArray(extra.games)?extra.games:[],known:true,error:String(extra.error||"")};
 const all=Array.isArray(data?.calendar_games)?data.calendar_games:Array.isArray(data?.games)?data.games:[];
 const games=all.filter(g=>(g.day||localDay(g.start))===day);
 return {games,known:(data?.calendar_loaded_days||[]).includes(day)||games.length>0,error:String(data?.error||"")};
}
function allKnownGames(data){
 const list=[...(data?.calendar_games||[])];
 for(const entry of Object.values(data?.calendar_extras||{}))if(entry&&Array.isArray(entry.games))list.push(...entry.games);
 const unique=new Map();for(const g of list)if(g?.id)unique.set(String(g.id),g);
 return [...unique.values()];
}
function seasonMatches(day){return day>="2026-10-01"&&day<="2027-09-30"}
function seasonRow(data,code){return (data?.form_options||[]).find(row=>row.team===code)||null}
function verified(data,code){if(!seasonMatches(selectedDay))return null;
 const row=seasonRow(data,code);return row?.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)&&row.wins+row.losses>0?row:null;
}
function gameOfDay(games,data){let winner=null,high=-Infinity;
 for(const g of games){const a=verified(data,g.away),h=verified(data,g.home);if(!a||!h)continue;
 const aw=a.wins/(a.wins+a.losses),hw=h.wins/(h.wins+h.losses);
 const quality=(aw+hw)/2,parity=1-Math.abs(aw-hw);
 const p=(Number(a.ppg)+Number(h.ppg))/2;
 const pace=Number.isFinite(p)?Math.max(0,Math.min(1,(p-90)/40)):0;
 const rating=.45*quality+.45*parity+.1*pace;
 if(rating>high){high=rating;winner=g;}
 }
 return winner;
}
function logo(code,value){const url=window.hzResolveTeamLogo?.(value)||"";
 const safe=typeof url==="string"&&/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(url);
 return '<span class="hzs-team-mark">'+(safe?'<img src="'+url+'" alt="" loading="lazy">':'<b>'+esc(code)+'</b>')+'</span>';
}
function teamLogo(data,code,game,side){
 const value=game?.[side+"_logo"]||seasonRow(data,code)?.logo||
  (typeof data?.team_logos?.[code]==="string"&&data.team_logos[code]?"team-logo:"+code:"");
 return logo(code,value);
}
function codeLabel(data,code){const name=seasonRow(data,code)?.name||code;return String(name||code)}
function scheduleState(g){
 const status=String(g?.status||"").trim().toLowerCase().replace(/_/g," ");
 if(g?.state==="postponed"||["status postponed","postponed","game postponed"].includes(status))return "postponed";
 if(g?.state==="canceled"||g?.state==="cancelled"||["status canceled","status cancelled","canceled","cancelled","game canceled","game cancelled"].includes(status))return "canceled";
 return ["live","final","scheduled"].includes(g?.state)?g.state:"unknown";
}
function score(g){const state=scheduleState(g);
 if(state==="scheduled")return localTime(g.start,null);
 return ["live","final"].includes(state)&&Number.isInteger(g.away_score)&&g.away_score>=0&&Number.isInteger(g.home_score)&&g.home_score>=0?g.away_score+" – "+g.home_score:"—";
}
function badge(g){
 const state=scheduleState(g);
 if(state==="live"){
  const status=String(g.status||"").trim();
  const clock=/^(?:Q[1-4]|OT\d*)\s+(?:[0-5]?\d):[0-5]\d$|^(?:[0-5]?\d):[0-5]\d\s*[-–·]\s*(?:[1-4](?:st|nd|rd|th)|OT\d*)$/i;
  return t("scheduleLiveBadge")+(clock.test(status)?" · "+status:/^halftime$/i.test(status)?" · "+t("scheduleHalftime"):"");
 }
 return t({final:"scheduleFinalBadge",scheduled:"scheduleUpcomingBadge",postponed:"schedulePostponed",canceled:"scheduleCanceled",unknown:"scheduleUnknownStatus"}[state]);
}
function isFinal(g){return scheduleState(g)==="final"&&Number.isInteger(g.away_score)&&g.away_score>=0&&Number.isInteger(g.home_score)&&g.home_score>=0}
function winner(g,side){return isFinal(g)&&g.away_score!==g.home_score&&g[side+"_score"]>g[(side==="home"?"away":"home")+"_score"]}
function scheduleTeamRecord(data,code){
 const row=verified(data,code);
 return '<small class="hzv-schedule-record">'+(row?row.wins+"–"+row.losses+" W–L":"—")+
  (row&&typeof row.ppg==="number"&&Number.isFinite(row.ppg)&&row.ppg>0?" · "+esc(new Intl.NumberFormat(preferences.locale,{minimumFractionDigits:1,maximumFractionDigits:1}).format(row.ppg))+" PPG":"")+'</small>';
}
function scheduleTeamCopy(data,game,side,hero=false){
 const code=game[side];
 const name=codeLabel(data,code);
 const content='<strong'+(winner(game,side)?' style="color:#70ffd5"':'')+'>'+esc(code)+'</strong>'+
  '<small class="hzv-schedule-name">'+esc(name)+'</small>'+scheduleTeamRecord(data,code);
 return '<span class="'+(hero?"hzv-featured-team":"hzs-mini-team")+'">'+teamLogo(data,code,game,side)+
  (hero?content:'<span class="hzv-schedule-team-copy">'+content+'</span>')+'</span>';
}
function heroMarkup(game,data){
 if(!game)return '<div class="hzv-skeleton">'+copy("scheduleHeroEmpty")+'</div>';
 const away=String(game.away||""),home=String(game.home||""),day=safeDay(game.day)?game.day:localDay(game.start);
 const upcoming=day!==selectedDay;
 return '<button type="button" id="hzv-featured-button" class="hzv-featured-button" data-hzs-game="'+esc(game.id)+'" data-hzs-hero-day="'+esc(day)+'" aria-label="'+copy("scheduleDetailsPair",{away,home})+'">'+
 scheduleTeamCopy(data,game,"away",true)+
 '<span class="hzv-featured-center"><span class="hzv-featured-label">'+(upcoming?copy("scheduleNextKnown"):copy("scheduleGameOfDay"))+'</span>'+
 '<strong class="hzv-featured-score">'+esc(score(game))+'</strong><span class="hzv-featured-status">'+(upcoming?esc(fullDate(day))+" · ":"")+esc(badge(game))+'</span></span>'+
 scheduleTeamCopy(data,game,"home",true)+
 '</button><div class="hzv-hero-foot" aria-hidden="true"><span></span><span></span><span></span><span></span></div>';
}
function card(game,data){
 const a=String(game.away||"NBA"),h=String(game.home||"NBA"),id=String(game.id||""),state=scheduleState(game);
 return '<div class="hzs-game-shell'+(favGame(game)?' hzs-favorite-game':'')+'" data-hzs-shell-id="'+esc(id)+'">'+
 '<button type="button" class="hzs-game hzs-'+state+'" data-hzs-game="'+esc(id)+
 '" aria-label="'+copy("scheduleOpenGame",{away:codeLabel(data,a),home:codeLabel(data,h)})+'">'+
 '<span class="hzs-mini-top"><span>🏀 NBA</span><span class="hzs-status">'+esc(badge(game))+'</span></span>'+
 '<span class="hzs-mini-middle">'+scheduleTeamCopy(data,game,"away")+
 '<strong class="hzs-mini-score">'+esc(score(game))+'</strong>'+
 scheduleTeamCopy(data,game,"home")+'<span class="hzv-game-chevron" aria-hidden="true">›</span></span>'+
 '<span class="hzs-mini-bottom">'+(state==="scheduled"?copy("scheduleTipoff",{time:localTime(game.start)}):
 ["live","final"].includes(state)?copy("scheduleCardResult",{date:shortDate(game.day||selectedDay)}):esc(fullDate(game.day||selectedDay)))+'</span></button>'+
 star(a,id,"away")+star(h,id,"home")+'</div>';
}
function dateNavigation(){
 const date=$("hzv-day-title");if(date)date.textContent=displayDate(selectedDay);
 const month=$("hzv-visible-month");if(month){
  const d=noon(selectedDay);
  month.textContent=preferences.language==="pl"?MONTH_CAP[d.getUTCMonth()]+" "+d.getUTCFullYear():formatEnglishDay(selectedDay,{month:"long",year:"numeric"});
 }
 const strip=$("hzs-date-strip");if(strip){
  const names=WEEKDAYS[preferences.language];
  strip.innerHTML=Array.from({length:7},(_,i)=>{
   const day=shiftDay(selectedDay,i-(noon(selectedDay).getUTCDay()+6)%7),d=noon(day);
   const selected=day===selectedDay;
   return '<button type="button" class="hzs-date'+(selected?' selected':'')+'" data-hzs-day="'+day+
     '" aria-label="'+copy("scheduleShowDay",{day})+'" aria-pressed="'+String(selected)+'"'+(!withinRange(day)?' disabled':'')+
     '><strong>'+names[d.getUTCDay()]+'</strong><span>'+d.getUTCDate()+'</span></button>';
  }).join("");
 }
 document.querySelectorAll("#schedule-pane [data-hzs-direction]").forEach(b=>b.disabled=!withinRange(shiftDay(selectedDay,Number(b.dataset.hzsDirection))));
 const dayButton=$("hzs-today");
 if(dayButton){
  const isToday=selectedDay===today();
  const label=selectedDateLabel(selectedDay);
  dayButton.textContent=label;
  dayButton.disabled=isToday;
  dayButton.setAttribute("aria-label",isToday?t("scheduleSelectedToday"):t("scheduleSelectedDay",{day:label}));
  dayButton.title=isToday?t("scheduleTodaysGames"):t("scheduleGoToday");
 }
}
function renderCalendar(){
 const host=$("hzv-calendar-grid");if(!host)return;
 const base=noon(monthView||selectedDay),year=base.getUTCFullYear(),month=base.getUTCMonth();
 $("hzv-month-title").textContent=preferences.language==="pl"?MONTH_CAP[month]+" "+year:
  formatEnglishDay(monthView||selectedDay,{month:"long",year:"numeric"});
 const names=WEEKDAYS[preferences.language];
 document.querySelectorAll(".hzv-month-weekdays span").forEach((node,index)=>{
  node.textContent=names[(index+1)%7];
 });
 const first=new Date(Date.UTC(year,month,1,12)),days=new Date(Date.UTC(year,month+1,0,12)).getUTCDate();
 const leading=(first.getUTCDay()+6)%7;
 host.innerHTML=Array.from({length:leading},()=>'<span aria-hidden="true"></span>').join("")+
 Array.from({length:days},(_,i)=>{
  const day=year+"-"+String(month+1).padStart(2,"0")+"-"+String(i+1).padStart(2,"0");
  return '<button type="button" data-hzv-calendar-day="'+day+'"'+(!withinRange(day)?' disabled':'')+
   ' aria-pressed="'+String(day===selectedDay)+'" aria-label="'+copy("schedulePickDate",{day})+'">'+(i+1)+'</button>';
 }).join("");
 document.querySelectorAll("[data-hzv-month]").forEach(button=>{
  const next=new Date(Date.UTC(year,month+Number(button.dataset.hzvMonth),1,12));
  const nextDay=next.toISOString().slice(0,10);
  button.disabled=!withinRange(nextDay)&&Math.abs((noon(nextDay)-noon(today()))/86400000)>397;
 });
}
function toggleCalendar(open){
 const el=$("hzv-calendar-popup");if(!el)return;
 if(open){monthView=selectedDay.slice(0,7)+"-01";renderCalendar();}
 el.hidden=!open;$("hzv-calendar-toggle").setAttribute("aria-expanded",String(open));
}
function syncFilters(){document.querySelectorAll("#schedule-pane [data-hzs-filter]").forEach(b=>{
 const active=b.dataset.hzsFilter===selectedFilter;b.classList.toggle("selected",active);b.setAttribute("aria-pressed",String(active));
});}
function standingsForm(team){
 const history=teamRecentResults?.season_year===2027?teamRecentResults.teams?.[team]:null;
 const recent=(Array.isArray(history)?history:[]).filter(game=>typeof game?.won==="boolean").slice(-5);
 const results=recent.map(g=>g.won?"W":t("scheduleLosses"));
 if(!results.length)return '<span class="hzv-stand-form" title="'+copy("scheduleFormMissing")+'">—</span>';
 return '<span class="hzv-stand-form" title="'+copy("scheduleFormSample",{count:results.length})+'" aria-label="'+copy("scheduleFormSample",{count:results.length})+': '+esc(results.join(" "))+'">'+
  recent.map((game,i)=>'<span class="hzv-form-result '+(game.won?"is-win":"is-loss")+'">'+esc(results[i])+'</span>').join("")+'</span>';
}
function standings(data,conference){
 const host=$(conference==="east"?"hzv-east":"hzv-west");if(!host)return;
 const pool=conference==="east"?EAST:WEST,all=(data?.form_options||[]).filter(row=>pool.has(row.team)&&row.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)&&row.wins+row.losses>0);
 if(!all.length){host.innerHTML='<p>'+copy("scheduleMissingStandings")+'</p>';return;}
 all.sort((a,b)=>b.wins/(b.wins+b.losses)-a.wins/(a.wins+a.losses)||b.wins-a.wins||a.team.localeCompare(b.team));
 const shown=expandedTables.has(conference)?all:all.slice(0,5);
 const head='<div class="hzv-stand-row hzv-stand-head"><span>#</span><span>'+copy("scheduleTeam")+'</span><span>W</span><span>'+copy("scheduleLosses")+'</span><span>%</span><span title="'+copy("scheduleFormLabel")+'">L5</span></div>';
 host.innerHTML=head+shown.map((row,i)=>{
  const pct=(row.wins/(row.wins+row.losses)).toFixed(3).replace(/^0/,"");
  const name=String(row.name||row.team).replace(/^(?:Los Angeles|New York|Golden State|Oklahoma City|Portland|San Antonio|New Orleans|Minnesota|Philadelphia|Sacramento)\s+/,"");
  return '<div class="hzv-stand-row'+(favorites.has(row.team)?' is-favorite':'')+'"><span>'+(i+1)+'</span><span class="hzv-stand-team">'+logo(row.team,row.logo)+
   '<b title="'+esc(row.name||row.team)+'">'+esc(name)+'</b></span><span>'+row.wins+'</span><span>'+row.losses+'</span><span>'+pct+'</span>'+standingsForm(row.team)+'</div>';
 }).join("")+'<p class="hzv-standing-foot">'+copy("scheduleRankingSource")+(data?.form_stale?copy("scheduleStale"):'')+
 (teamRecentResults?.stale?copy("scheduleFormStale"):"")+(teamRecentResults?.coverage==="partial"?copy("scheduleFormPartial"):teamRecentResults?.coverage==="unavailable"?copy("scheduleFormUnavailable"):"")+'</p>';
 document.querySelector('[data-hzv-table="'+conference+'"]')?.setAttribute("aria-expanded",String(expandedTables.has(conference)));
 const control=document.querySelector('[data-hzv-table="'+conference+'"]');
 if(control)control.textContent=expandedTables.has(conference)?t("scheduleCollapse"):t("scheduleExpand");
}
function renderBoard(data){
 const host=$("hzs-board");if(!host)return;
 const keepScroll=host.scrollTop;
 const counter=$("hzs-match-count");
 if(!data){host.innerHTML='<div class="hzs-empty">'+copy("scheduleLoading")+'</div>';return;}
 const selected=selectedGames(data);
 if(!selected.known){
  if(counter)counter.textContent=t("scheduleUnknownCount");
  $("hzv-hero").innerHTML='<p class="hzv-skeleton">'+copy("scheduleUnknownHero")+'</p>';
  host.innerHTML='<div class="hzs-empty">'+(requestedDay===selectedDay?copy("scheduleLoadingDay",{day:selectedDay}):t("scheduleLoadingSchedule"))+'</div>';
  if(requestedDay!==selectedDay)requestDay(selectedDay);
  return;
 }
 if(requestedDay===selectedDay)requestedDay="";
 const unique=new Map();for(const game of selected.games)if(game){const key=game.id||[game.start,game.away,game.home].join("|");unique.set(String(key),game);}
 const games=[...unique.values()].sort((a,b)=>String(a.start||"").localeCompare(String(b.start||"")));
 if(counter)counter.textContent=t("scheduleCount"+(games.length===1?"One":games.length<5&&games.length>1?"Few":"Other"),{count:games.length});
 const eligible=games.filter(g=>["scheduled","live","final"].includes(scheduleState(g)));
 const hero=gameOfDay(eligible,data)||(!games.length&&!selected.error?allKnownGames(data).filter(g=>scheduleState(g)==="scheduled"&&VALID.has(g.away)&&VALID.has(g.home)&&g.away!==g.home&&safeDay(g.day)&&g.day>selectedDay&&Date.parse(g.start)>Date.now()).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start))[0]:null);
 $("hzv-hero").innerHTML=heroMarkup(hero,data);
 const alert=selected.error?'<div class="hzs-alert">'+(preferences.language==="pl"?esc(selected.error.slice(0,150)):copy("scheduleError"))+'</div>':"";
 let filtered=selectedFilter==="all"?games:selectedFilter==="favorites"?games.filter(favGame):games.filter(g=>scheduleState(g)===selectedFilter);
 const query=searchText.trim().toLocaleLowerCase("pl");
 if(query)filtered=filtered.filter(g=>[g.away,g.home,codeLabel(data,g.away),codeLabel(data,g.home)].some(v=>String(v).toLocaleLowerCase("pl").includes(query)));
 if(!filtered.length){
  const empty=selectedFilter==="favorites"?(favorites.size===0?t("scheduleAddFavoriteHint"):t("scheduleNoFavorites")):t("scheduleNoMatches");
  host.innerHTML=alert+'<div class="hzs-empty">'+(games.length?empty:copy("scheduleNoGames",{day:selectedDay}))+'</div>';return;
 }
 const favs=filtered.filter(favGame),others=filtered.filter(g=>!favGame(g));
 const group=(label,items)=>items.length?'<div class="hzs-section-title"><span class="hzs-section-dot"></span>'+esc(label)+' · '+items.length+'</div><div class="hzs-rows">'+items.map(g=>card(g,data)).join("")+'</div>':"";
 const showGroups=favs.length>0&&selectedFilter!=="favorites";
 host.innerHTML=alert+'<section class="hzs-section" aria-label="'+copy("scheduleGameRegion")+'">'+
  (showGroups?group(t("scheduleGroupFavorites"),favs):"")+group(showGroups?t("scheduleGroupOthers"):t("scheduleGroupAll"),showGroups?others:filtered)+'</section>';
 host.scrollTop=keepScroll;
}
function requestDay(day){if(!callback?.selectDay||!withinRange(day)||requestedDay===day)return;requestedDay=day;callback.selectDay(day);}
function selectDay(day){
 if(!withinRange(day))return;
 toggleCalendar(false);
 if(day===selectedDay)return;
 selectedDay=day;selectedFilter="all";selectedGameId="";renderedGameId="";requestedDetailsId="";requestedDay="";searchText="";
 listReturn=null;saveOpenGame(null);
 if($("hzv-search"))$("hzv-search").value="";
 $("hzv-game-page").hidden=true;$("schedule-pane").classList.remove("hzv-show-game");
 render(lastData,lastDetails);
}
function gameFromSelected(data){
 const games=selectedGames(data).games;
 return games.find(g=>String(g.id||"")===selectedGameId)||null;
}
function initials(name){return String(name||"").split(/\s+/).map(part=>part[0]||"").slice(0,2).join("").toUpperCase()}
// Game Center accents belong to the selected clubs, never to a historical
// home/away position. Other clubs use gold consistently in the recent list.
function gameCenterTone(code,game){
 return code===game.away?"hzv-tone-cyan":code===game.home?"hzv-tone-violet":"hzv-tone-gold";
}
function gameCenterWinner(game){
 if(!isFinal(game)||game.away_score<0||game.home_score<0||game.away_score===game.home_score)return "";
 return game.away_score>game.home_score?"away":"home";
}
function gameCenterScore(game,selected,separator){
 if(!["live","final"].includes(scheduleState(game))||!Number.isInteger(game.away_score)||game.away_score<0||!Number.isInteger(game.home_score)||game.home_score<0)return esc(score(game));
 const won=gameCenterWinner(game);
 return ["away","home"].map(side=>'<span data-hzv-score-team="'+esc(game[side])+'" class="hzv-score-value '+
  gameCenterTone(game[side],selected)+(won?(won===side?' is-winner':' is-loser'):'')+'">'+game[side+"_score"]+'</span>')
  .join('<span class="hzv-score-separator">'+separator+'</span>');
}
function quarterGraph(quarters,away,home){
 if(!quarters.length)return '<p class="hzv-history-empty">'+copy("scheduleQuarterEmpty")+'</p>';
 let a=0,h=0;const av=[],hv=[];for(const q of quarters){a+=q.away;h+=q.home;av.push(a);hv.push(h)}
 const high=Math.max(20,Math.ceil(Math.max(...av,...hv,1)/20)*20),left=30,right=260,top=10,bottom=103;
 const x=i=>left+(right-left)*(i+1)/quarters.length,y=v=>bottom-(bottom-top)*v/high;
 const path=arr=>"M"+arr.map((v,i)=>x(i).toFixed(1)+","+y(v).toFixed(1)).join(" L");
 const grid=[0,.25,.5,.75,1].map(p=>'<line x1="30" x2="260" y1="'+y(high*p).toFixed(1)+'" y2="'+y(high*p).toFixed(1)+'" stroke="#345c7f" stroke-width=".8"/>'+
  '<text x="23" y="'+(y(high*p)+3).toFixed(1)+'" fill="#afcbe3" font-size="9" text-anchor="end">'+(high*p)+'</text>').join("")+
  quarters.map((q,i)=>'<line x1="'+x(i)+'" x2="'+x(i)+'" y1="10" y2="103" stroke="#294967" stroke-width=".6"/>').join("");
 // Separate nearby endpoint labels without moving any measured graph point.
 let ay=Math.max(top+10,Math.min(bottom-10,y(a))),hy=Math.max(top+10,Math.min(bottom-10,y(h)));
 if(Math.abs(ay-hy)<26){
  const mid=Math.max(top+23,Math.min(bottom-23,(ay+hy)/2));
  if(a>h){ay=mid-13;hy=mid+13;}else{hy=mid-13;ay=mid+13;}
 }
 const endpoint=(code,value,labelY,color,side)=>
  '<circle class="hzv-quarter-dot" cx="260" cy="'+y(value).toFixed(1)+'" r="3.7" fill="'+color+'"/>'+
  '<path d="M264,'+y(value).toFixed(1)+' L275,'+labelY.toFixed(1)+'" fill="none" stroke="'+color+'" stroke-width="1"/>'+
  '<g class="hzv-quarter-endpoint hzv-quarter-endpoint-'+side+'" data-hzv-team="'+esc(code)+'" data-hzv-points="'+value+'">'+
  '<rect x="275" y="'+(labelY-10).toFixed(1)+'" width="78" height="20" rx="6" fill="#091b34" stroke="'+color+'"/>'+
  '<text x="314" y="'+(labelY+3.5).toFixed(1)+'" fill="'+color+'" font-size="11" font-weight="bold" text-anchor="middle">'+esc(code)+' '+value+'</text></g>';
 return '<svg viewBox="0 0 360 130" role="img" aria-label="'+copy("scheduleQuarterLabel")+'">'+grid+
 '<path class="hzv-quarter-line hzv-quarter-line-away" d="'+path(av)+'" fill="none" stroke="#02e5ef" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'+
 '<path class="hzv-quarter-line hzv-quarter-line-home" d="'+path(hv)+'" fill="none" stroke="#cb57ef" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'+
 quarters.map((q,i)=>'<text class="hzv-period-label" x="'+x(i)+'" y="121" fill="#c0d7ed" font-size="10" text-anchor="middle">'+esc(q.period)+'</text>').join("")+
 endpoint(away,a,ay,"#20e9f4","away")+endpoint(home,h,hy,"#df83ff","home")+
 '</svg><small class="hzv-quarter-legend">'+copy("scheduleQuarterLegend",{away,home})+'</small>';
}
function quarterLeadGraph(quarters,away,home){
 let a=0,h=0;
 const values=quarters.map(q=>{a+=q.away;h+=q.home;return h-a;});
 const limit=Math.max(10,Math.ceil(Math.max(...values.map(Math.abs))/10)*10);
 const left=34,right=326,top=14,bottom=110,zero=(top+bottom)/2;
 const x=i=>left+(right-left)*(i+1)/values.length;
 const y=v=>zero-(bottom-top)*v/(2*limit);
 const color=v=>v>0?"#df83ff":v<0?"#20e9f4":"#b9d1e4";
 const signed=v=>v>0?"+"+v:String(v);
 const path="M"+left+","+zero+values.map((v,i)=>" L"+x(i).toFixed(1)+","+y(v).toFixed(1)).join("");
 const labels=values.map((v,i)=>'<g class="hzv-lead-point" data-hzv-period="'+esc(quarters[i].period)+'" data-hzv-lead="'+v+'">'+
  '<circle cx="'+x(i)+'" cy="'+y(v)+'" r="3.5" fill="'+color(v)+'"/>'+
  '<text x="'+x(i)+'" y="'+(y(v)+(v>0?13:-6))+'" font-size="10" text-anchor="middle" fill="'+color(v)+'">'+signed(v)+'</text>'+
  '<text class="hzv-period-label" x="'+x(i)+'" y="126" text-anchor="middle" font-size="9" fill="#c0d7ed">'+esc(quarters[i].period)+'</text></g>').join("");
 return '<svg class="hzv-lead-svg" viewBox="0 0 360 134" role="img" aria-label="'+copy("scheduleLeadLabel",{home,away})+'">'+
  '<defs><linearGradient id="hzv-lead-colors" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="'+top+'" y2="'+bottom+'">'+
  '<stop offset="0%" stop-color="#df83ff"/><stop offset="50%" stop-color="#df83ff"/><stop offset="50%" stop-color="#20e9f4"/><stop offset="100%" stop-color="#20e9f4"/></linearGradient></defs>'+
  [limit,0,-limit].map(v=>'<line x1="'+left+'" x2="'+right+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="'+(v===0?"#9fb5cf":"#345c7f")+'" stroke-dasharray="'+(v===0?"4 3":"2 4")+'"/>'+
  '<text x="27" y="'+(y(v)+3)+'" font-size="9" fill="#c0d7ed" text-anchor="end">'+signed(v)+'</text>').join("")+
  '<path d="'+path+'" stroke="'+(values.every(v=>v===0)?"#b9d1e4":"url(#hzv-lead-colors)")+'" stroke-width="2.5" fill="none"/>'+labels+
  '</svg><small class="hzv-quarter-legend">'+copy("scheduleLeadLegend",{home,away})+'</small>';
}
function verifiedHistoryRows(rows,game,team=null,limit=5){
 if(!Array.isArray(rows)||!Number.isFinite(Date.parse(game.start)))return [];
 const seen=new Map(),conflicts=new Set();
 for(const g of rows){
  if(!g||!/^[0-9]{6,15}$/.test(String(g.id||""))||String(g.id)===String(game.id)||
     !VALID.has(g.away)||!VALID.has(g.home)||g.away===g.home||!gameCenterWinner(g)||
     !Number.isFinite(Date.parse(g.start))||Date.parse(g.start)>=Date.parse(game.start))continue;
  if(team?g.away!==team&&g.home!==team:!([g.away,g.home].includes(game.away)&&[g.away,g.home].includes(game.home)))continue;
  const id=String(g.id),key=[Date.parse(g.start),g.away,g.home,g.away_score,g.home_score].join("|");
  if(seen.has(id)&&seen.get(id).key!==key)conflicts.add(id);
  else seen.set(id,{key,g});
 }
 return [...seen.entries()].filter(([id])=>!conflicts.has(id)).map(([,v])=>v.g)
  .sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)).slice(0,limit);
}
function lastGamesForTeams(data,game){
 const known=allKnownGames(data),t=String(game.start||"");
 return known.filter(g=>g.state==="final"&&Number.isInteger(g.away_score)&&Number.isInteger(g.home_score)&&String(g.id)!==String(game.id)&&
   String(g.start||"")<t&&(g.away===game.away||g.home===game.away||g.away===game.home||g.home===game.home))
   .sort((a,b)=>String(b.start).localeCompare(String(a.start))).slice(0,5);
}
function recentMeetings(data,game){return lastGamesForTeams(data,game).filter(g=>
 (g.away===game.away&&g.home===game.home)||(g.away===game.home&&g.home===game.away));}
/* The short Centrum fixture window is not a season-long H2H.
   Use separately verified ESPN team schedules once a game is selected. */
function historyMarkup(data,game){
 const active=lastDetails?.id===String(game.id)&&lastDetails?.day===selectedDay
   &&lastDetails?.data?.away===game.away&&lastDetails?.data?.home===game.home;
 const history=active?lastDetails.data.history:null;
 const official=history&&Array.isArray(history.h2h)&&history.recent;
 const renderRows=(games,team=null)=>'<div class="hzv-history-list">'+games.map(g=>{
  const won=gameCenterWinner(g);
  const participant=side=>'<span data-hzv-team="'+esc(g[side])+'" class="hzv-history-participant '+
   gameCenterTone(g[side],game)+(won?(won===side?' is-winner':' is-loser'):'')+'"'+
   (won===side?' aria-label="'+copy("scheduleWinnerLabel",{team:g[side]})+'"':'')+'>'+teamLogo(data,g[side],g,side)+'<b>'+esc(g[side])+'</b></span>';
  return '<div class="hzv-history-row" data-hzv-winner="'+esc(won?g[won]:"")+'">'+
   '<time class="hzv-history-date" datetime="'+esc(localDay(g.start))+'">'+
    '<svg class="hzv-calendar-icon" viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M5 1v4m6-4v4M2 7h12M5 10h1m3 0h1m-5 2h1"/></svg>'+
    '<span>'+esc(fullHistoryDate(g.start))+'</span></time>'+
   '<span class="hzv-history-matchup">'+participant("away")+'<span class="hzv-history-versus">–</span>'+participant("home")+'</span>'+
   '<strong class="hzv-history-score">'+gameCenterScore(g,game," : ")+'</strong>'+
   (team?'<span class="hzv-history-outcome" data-hzv-outcome="'+(g[won]===team?"W":"L")+'" aria-label="'+copy(g[won]===team?"scheduleHistoryWin":"scheduleHistoryLoss",{team})+'">'+
   (g[won]===team?(preferences.language==="pl"?"Z":"W"):t("scheduleLosses"))+'</span>':"")+'</div>';
 }).join("")+'</div>';
 if(official){
  const coverage=Array.isArray(history.coverage)?history.coverage:[];
  if(historyTab==="h2h"){
   const games=verifiedHistoryRows(history.h2h,game,null,6);
   if(games.length){
    const summary=[game.away,game.home].map(team=>games.reduce((acc,g)=>{
     const side=g.away===team?"away":"home";
     acc.wins+=Number(gameCenterWinner(g)===side);acc.points+=g[side+"_score"];return acc;
    },{wins:0,points:0}));
    const average=v=>new Intl.NumberFormat(preferences.locale,{maximumFractionDigits:1}).format(v/games.length);
    return '<div class="hzv-h2h-sample"><strong>'+esc(game.away)+' '+summary[0].wins+'–'+summary[1].wins+' '+esc(game.home)+'</strong>'+
     '<small>'+copy("scheduleH2HSample",{count:games.length})+'</small>'+
     '<small>'+copy("scheduleH2HMeans",{away:game.away,a:average(summary[0].points),home:game.home,h:average(summary[1].points)})+'</small></div>'+renderRows(games);
   }
   return '<div class="hzv-history-empty">'+(history.error?(preferences.language==="pl"?esc(history.error):copy("scheduleHistoryUnavailable")):
    t("scheduleNoH2H"))+
    (coverage.length?'<small class="hzv-history-coverage">'+copy("scheduleCoverage",{seasons:[...new Set(coverage.map(x=>x.season-1+"/"+String(x.season).slice(-2)))].join(", ")})+'</small>':'')+'</div>';
  }
  const recent=history.recent||{};
  const teams=[game.away,game.home];
  const panels=teams.map(team=>{
   const games=verifiedHistoryRows(recent[team],game,team,5);
   return '<div class="hzv-history-team"><h3>'+teamLogo(data,team,null,"home")+copy("scheduleRecentTeam",{team})+' <small>'+games.length+'/5'+(Array.isArray(history.recent_stale)&&history.recent_stale.includes(team)?copy("scheduleStale"):"")+'</small></h3>'+
    (games.length?renderRows(games,team):'<p class="hzv-history-empty">'+copy("scheduleNoPrevious")+'</p>')+'</div>';
  });
  if(panels.some(panel=>panel.includes("hzv-history-row")))return panels.join("");
  return '<p class="hzv-history-empty">'+(history.error&&preferences.language==="pl"?esc(history.error):
   copy(history.error?"scheduleHistoryUnavailable":"scheduleNoPreviousESPN"))+'</p>';
 }
 // Before the on-demand history arrives, never present a short cached
 // scoreboard selection as though it were complete historical coverage.
 if(active)return '<p class="hzv-history-empty">'+copy("scheduleLoadingHistory")+'</p>';
 if(lastDetails?.id===String(game.id)&&lastDetails?.day===selectedDay&&lastDetails?.error){
  return '<p class="hzv-history-empty">'+copy("scheduleHistoryUnavailable")+
   (game.state==="scheduled"?' <button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">'+copy("scheduleRetryHistory")+'</button>':"")+'</p>';
 }
 return '<p class="hzv-history-empty">'+(game.state==="scheduled"?
  t("scheduleLoadingPregame"):
  t("scheduleLoadingPostgame"))+'</p>';
}
const metricLabels=Object.freeze({
 "Celne z gry %":"scheduleMetricFG",
 "Za 3 punkty %":"scheduleMetric3P",
 "Rzuty wolne %":"scheduleMetricFT",
 "Zbiórki":"scheduleMetricRebounds",
 "Zbiórki w ataku":"scheduleMetricOffRebounds",
 "Asysty":"scheduleMetricAssists",
 "Bloki":"scheduleMetricBlocks",
 "Przechwyty":"scheduleMetricSteals",
 "Straty":"scheduleMetricTurnovers",
 "Faule":"scheduleMetricFouls"
});
/* Verified ESPN data only. For turnovers and fouls fewer is favorable. */
function teamComparisonMarkup(metrics,data,away,home,game){
 const team=(code,side)=>'<div class="hzv-compare-team hzv-compare-'+side+'">'+
  teamLogo(data,code,game,side)+'<span><strong>'+esc(code)+'</strong><small>'+esc(codeLabel(data,code))+'</small></span></div>';
 const rows=metrics.map(item=>{
  const label=String(item?.label??"").trim(),rawA=String(item?.away??"").trim(),rawH=String(item?.home??"").trim();
  if(!label||!rawA||!rawH)return "";
  const valid=/^\d+(?:[.,]\d+)?%?$/.test(rawA)&&/^\d+(?:[.,]\d+)?%?$/.test(rawH);
  const a=valid?Number(rawA.replace("%","").replace(",",".")):NaN;
  const h=valid?Number(rawH.replace("%","").replace(",",".")):NaN;
  const good=Number.isFinite(a)&&Number.isFinite(h)&&a>=0&&h>=0;
  const percent=label.includes("%")||rawA.endsWith("%")||rawH.endsWith("%");
  const lowerBetter=/^(straty|faule)$/i.test(label);
  const advantage=good&&a!==h?(lowerBetter?(a<h?"away":"home"):(a>h?"away":"home")):"tie";
  const max=percent?100:Math.max(a||0,h||0,1);
  const width=v=>good?Math.round(10*Math.min(100,Math.max(0,100*v/max)))/10:0;
  return '<div class="hzv-compare-row" data-hzv-metric="'+esc(label)+'" data-hzv-advantage="'+advantage+'">'+
   '<div class="hzv-compare-values"><strong'+(advantage==="away"?' class="is-leading"':'')+'>'+esc(rawA)+'</strong>'+
   '<span>'+(Object.hasOwn(metricLabels,label)?copy(metricLabels[label]):esc(label))+'</span><strong'+(advantage==="home"?' class="is-leading"':'')+'>'+esc(rawH)+'</strong></div>'+
   '<div class="hzv-compare-bars" aria-label="'+esc(away+" "+rawA+", "+home+" "+rawH)+'">'+
    '<span class="hzv-compare-track hzv-compare-track-away">'+(good?'<i class="hzv-compare-fill hzv-compare-fill-away" style="width:'+width(a)+'%"></i>':'')+'</span>'+
    '<span class="hzv-compare-track hzv-compare-track-home">'+(good?'<i class="hzv-compare-fill hzv-compare-fill-home" style="width:'+width(h)+'%"></i>':'')+'</span>'+
   '</div></div>';
 }).filter(Boolean).join("");
 return '<section class="hzv-compare-panel" aria-label="'+copy("scheduleCompare")+'">'+
 '<div class="hzv-compare-title"><h3>'+copy("scheduleTeamStats")+'</h3><span>ESPN · BOX SCORE</span></div>'+
 '<div class="hzv-compare-teams">'+team(away,"away")+'<b>VS</b>'+team(home,"home")+'</div>'+
 '<div class="hzv-compare-stats">'+rows+'</div>'+
 '<div class="hzv-compare-legend"><span><i class="hzv-dot-away"></i>'+esc(away)+'</span>'+
 '<small>'+copy("scheduleChartScale")+'</small>'+
 '<span><i class="hzv-dot-home"></i>'+esc(home)+'</span></div></section>';
}
function scoreFallbackGraph(game){
 const live=scheduleState(game)==="live";
 if((!live&&!gameCenterWinner(game))||!Number.isInteger(game.away_score)||game.away_score<0||
    !Number.isInteger(game.home_score)||game.home_score<0)
  return '<p class="hzv-history-empty">'+copy("scheduleNoQuarterGraph")+'</p>';
 const a=game.away_score,h=game.home_score,max=Math.max(a,h,1);
 return '<div class="hzv-xfactor-final" role="img" aria-label="'+copy(live?"scheduleLiveScore":"scheduleFinalScore",{away:game.away,a,home:game.home,h})+'">'+
  '<p>'+copy(live?"scheduleLiveScoreFallback":"scheduleFinalScoreFallback")+'</p>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.away)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-away" style="width:'+(100*a/max).toFixed(1)+'%"></i></div><strong>'+a+'</strong></div>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.home)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-home" style="width:'+(100*h/max).toFixed(1)+'%"></i></div><strong>'+h+'</strong></div>'+
 '</div>';
}
function pregameMarkup(data,game){
 const away=String(game.away||""),home=String(game.home||"");
 const status='<section class="hzv-game-card hzv-game-summary hzv-pregame-summary">'+
  '<div class="hzv-game-ribbon">'+copy("schedulePregameRibbon")+'</div>'+
  '<div class="hzv-pregame-teams">'+
   '<div>'+teamLogo(data,away,game,"away")+'<strong>'+esc(away)+'</strong></div>'+
   '<span>VS</span>'+
   '<div>'+teamLogo(data,home,game,"home")+'<strong>'+esc(home)+'</strong></div></div>'+
  '<p class="hzv-pregame-time">◷ '+esc(window.HoopzaroI18n?.displayTime(game.start,{year:"numeric",month:"short",day:"numeric"})??
   fullHistoryDate(game.start)+" · "+localTime(game.start))+'</p>'+
  '<div class="hzv-pregame-notice"><span aria-hidden="true">◷</span>'+
   '<h2>'+copy("scheduleNotStarted")+'</h2>'+
   '<p>'+copy("scheduleAfterGame")+'</p></div></section>';
 const right='<section class="hzv-game-card hzv-gc-history hzv-pregame-history">'+
  '<h2 class="hzv-pregame-history-title">'+copy("scheduleTeamHistory")+'</h2>'+
  '<div class="hzv-history-tabs" role="group" aria-label="'+copy("scheduleGameHistory")+'">'+
   '<button type="button" data-hzv-history="h2h" class="'+(historyTab==="h2h"?"selected":"")+'">Head to Head</button>'+
   '<button type="button" data-hzv-history="recent" class="'+(historyTab==="recent"?"selected":"")+'">'+copy("scheduleRecentGames")+'</button></div>'+
  '<div id="hzv-history-results">'+historyMarkup(data,game)+'</div></section>';
 return status+right;
}
function verifiedLeaderGroup(game,details,side,market){
 if(!gameCenterWinner(game)||details?.source!=="ESPN"||String(details.id)!==String(game.id)||
    details.away!==game.away||details.home!==game.home)return [];
 const group=details.leaders_by_market?.[side]?.[market];
 const players=group?.status==="verified"&&Array.isArray(group.players)?group.players:[];
 const ids=players.map(p=>String(p?.athlete_id??""));
 if(!players.length||new Set(ids).size!==players.length||!players.every((p,i)=>
    p&&/^[1-9][0-9]{0,14}$/.test(ids[i])&&p.team===game[side]&&
    typeof p.name==="string"&&p.name.trim()&&p.name.length<=75&&
    Number.isInteger(p.value)&&p.value>=0&&p.value<=150&&p.value===players[0].value))return [];
 return players;
}
function gameLeadersMarkup(game,details){
 let any=false;
 const teams=["away","home"].map(side=>{
  const team=game[side];
  const rows=[["PTS","propsPoints"],["REB","propsRebounds"],["AST","propsAssists"]].map(([market,key])=>{
   const players=verifiedLeaderGroup(game,details,side,market);
   any=any||players.length>0;
   return '<div class="hzv-leader-market" data-hzv-leader-market="'+market+'"><h4>'+copy(key)+
    (players.length>1?' <small>'+copy("scheduleLeaderTie")+'</small>':'')+'</h4>'+
    (players.length?'<ul>'+players.map(p=>'<li data-hzv-leader-id="'+esc(p.athlete_id)+'"><span class="hzv-leader-initials" aria-hidden="true">'+
    esc(initials(p.name))+'</span><span class="hzv-leader-name">'+esc(p.name)+'</span><strong>'+p.value+'</strong></li>').join("")+'</ul>':
    '<span class="hzv-leader-empty" aria-label="'+copy("scheduleLeaderMissing")+'">—</span>')+'</div>';
  }).join("");
  return '<article class="hzv-leader-side '+gameCenterTone(team,game)+'" data-hzv-leader-team="'+esc(team)+'"><h3>'+esc(team)+'</h3>'+rows+'</article>';
 }).join("");
 const status=game.state==="live"? "scheduleLeadersAfterFinal":any?"scheduleLeadersVerified":"scheduleLeaderMissing";
 return '<section class="hzv-game-card hzv-game-leaders" aria-label="'+copy("scheduleGameLeaders")+'"><h2>'+
  copy("scheduleGameLeaders")+'</h2><div class="hzv-game-leader-teams">'+teams+'</div><p class="hzv-game-leaders-source">'+copy(status)+'</p></section>';
}
function detailsMarkup(data,game,packet){
 const state=scheduleState(game);
 if(state==="scheduled")return pregameMarkup(data,game);
 if(!["live","final"].includes(state))return '<section class="hzv-game-card"><h2>'+esc(badge(game))+'</h2><p>'+copy("scheduleNoConfirmedBoxscore")+'</p></section>';
 const away=String(game.away||""),home=String(game.home||"");
 const statsAway=verified(data,away),statsHome=verified(data,home);
 const packetForGame=packet?.id===String(game.id)&&packet?.day===selectedDay?packet:null;
 const details=packetForGame?.data?.away===away&&packetForGame?.data?.home===home?packetForGame.data:null;
 const loading=game.state!=="scheduled"&&!details&&!packetForGame?.error;
 const reportedQuarters=details?.source==="ESPN"&&String(details.id)===String(game.id)&&Array.isArray(details?.quarters)&&details.quarters.every((q,i)=>
  q&&q.period===(i<4?"Q"+(i+1):"OT"+(i-3))&&Number.isInteger(q.away)&&q.away>=0&&Number.isInteger(q.home)&&q.home>=0)?details.quarters:[];
 // Never label a partial/corrected final-game series as its official total.
 // The established final-score fallback remains available without inventing Q3/Q4.
 const quarters=isFinal(game)&&reportedQuarters.length>=4&&["away","home"].every(side=>
  reportedQuarters.reduce((sum,q)=>sum+q[side],0)===game[side+"_score"])?reportedQuarters:[];
 const metrics=Array.isArray(details?.team_stats)?details.team_stats:[];
 const awayLeaders=verifiedLeaderGroup(game,details,"away","PTS");
 const homeLeaders=verifiedLeaderGroup(game,details,"home","PTS");
 const scoring=awayLeaders.length&&homeLeaders.length?[...awayLeaders,...homeLeaders]:[];
 const topScore=scoring.length?Math.max(...scoring.map(p=>p.value)):null;
 const topScorers=scoring.filter(p=>p.value===topScore);
 const won=gameCenterWinner(game);
 const teamClass=side=>"hzv-gc-team "+gameCenterTone(game[side],game)+(won?(won===side?" is-winner":" is-loser"):"");
 const winnerBadge=side=>won===side?'<span class="hzv-winner-badge"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 3h8v5a4 4 0 0 1-8 0V3Zm0 1H3v2a4 4 0 0 0 4 4m7-6h3v2a4 4 0 0 1-4 4M10 12v4m-4 1h8"/></svg>'+copy("scheduleWinner")+'</span>':"";
 let periodChange=t("scheduleNoPlayByPlay");
 if(quarters.length>=2){
  let prevDiff=0,maxChange=0,changedPeriod=quarters[0].period;
  let a=0,h=0;for(const q of quarters){a+=q.away;h+=q.home;const diff=h-a;const swing=Math.abs(diff-prevDiff);
   if(swing>maxChange){maxChange=swing;changedPeriod=q.period;}prevDiff=diff;}
  periodChange=t("scheduleSwing",{points:maxChange,period:changedPeriod});
 }
 const first='<section class="hzv-game-card hzv-game-summary">'+
 '<div class="hzv-game-ribbon">'+copy("scheduleGameRibbon")+'</div>'+
 '<div class="hzv-game-scoreboard"><div data-hzv-team="'+esc(away)+'" class="'+teamClass("away")+'">'+winnerBadge("away")+teamLogo(data,away,game,"away")+
 '<strong>'+esc(away)+'</strong><small>'+esc(codeLabel(data,away))+'</small><span>'+esc(statsAway?statsAway.wins+"–"+statsAway.losses:"—")+' W–L</span></div>'+
 '<div class="hzv-gc-score"><strong>'+gameCenterScore(game,game," – ")+'</strong><em>'+esc(badge(game))+'</em></div>'+
 '<div data-hzv-team="'+esc(home)+'" class="'+teamClass("home")+'">'+winnerBadge("home")+teamLogo(data,home,game,"home")+
 '<strong>'+esc(home)+'</strong><small>'+esc(codeLabel(data,home))+'</small><span>'+esc(statsHome?statsHome.wins+"–"+statsHome.losses:"—")+' W–L</span></div></div>'+
 '<div class="hzv-game-meta"><span>◷ '+copy("scheduleTimeLabel",{time:localTime(game.start)})+'</span>'+
 '<span>▦ '+esc(shortDate(game.day||selectedDay))+'</span>'+
 (details?.arena?'<span>⌖ '+esc(details.arena)+'</span>':'')+'</div>'+
 (quarters.length?'<div class="hzv-quarter-table"><h3>'+copy("scheduleQuarters")+'</h3><div style="--quarter-count:'+Math.min(quarters.length+1,9)+'" class="hzv-quarter-row hzv-quarter-head"><span>'+copy("scheduleTeam")+'</span>'+quarters.map(q=>'<span>'+esc(q.period)+'</span>').join("")+'<span>'+copy("scheduleTotal")+'</span></div>'+
 ['away','home'].map(side=>'<div style="--quarter-count:'+Math.min(quarters.length+1,9)+'" class="hzv-quarter-row"><strong>'+esc(game[side])+'</strong>'+quarters.map(q=>'<span>'+esc(q[side])+'</span>').join("")+
 '<span class="hzv-quarter-total '+gameCenterTone(game[side],game)+(won?(won===side?' is-winner':' is-loser'):'')+'">'+quarters.reduce((sum,q)=>sum+q[side],0)+'</span></div>').join("")+'</div>':'')+
 (metrics.length?teamComparisonMarkup(metrics,data,away,home,game):'<div class="hzv-history-empty">'+(packetForGame?.error?(preferences.language==="pl"?esc(packetForGame.error):copy("scheduleDetailsUnavailable")):loading?t("scheduleLoadingBoxScore"):t("scheduleNoTeamStats"))+
 (packetForGame?.error?'<div><button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">'+copy("scheduleRetryBoxScore")+'</button></div>':"")+'</div>')+
 '<p class="hzv-game-source">'+copy("scheduleESPNSource")+(details?.stale?t("scheduleStale"):'')+'</p>'+
 '</section>';
 const right='<div class="hzv-gc-right"><section class="hzv-game-card hzv-gc-xfactor">'+
 '<h2 class="hzv-xfactor-title"><span>ϟ</span> '+copy("scheduleXFactor")+'</h2>'+
 '<div class="hzv-xfactor-body"><div class="hzv-xfactor-player">'+
 (topScorers.length?'<span class="hzv-xfactor-avatar '+gameCenterTone(topScorers[0].team,game)+'" aria-hidden="true">'+esc(initials(topScorers[0].name))+'</span>'+
  '<strong>'+topScorers.map(p=>esc(p.name)).join(" · ")+'</strong><small>'+copy("scheduleScoringLeader")+(topScorers.length>1?' · '+copy("scheduleLeaderTie"):'')+'</small>'+
  '<small>'+topScore+' PTS</small>':
  '<p class="hzv-history-empty">'+copy("scheduleNoScoringLeader")+'</p>')+
 '</div><div class="hzv-xfactor-chart"><h3>'+(quarters.length?t("scheduleScoringProgress"):t("schedulePointsComparison"))+'</h3>'+
 (quarters.length?'<div class="hzv-chart-switch" role="group" aria-label="'+copy("scheduleScoringProgress")+'">'+
 [["score","scheduleChartScore"],["lead","scheduleChartLead"]].map(([mode,key])=>'<button type="button" data-hzv-chart-mode="'+mode+'" aria-pressed="'+(chartMode===mode)+'">'+copy(key)+'</button>').join("")+'</div>':"")+
 (quarters.length?(chartMode==="lead"?quarterLeadGraph(quarters,away,home):quarterGraph(quarters,away,home)):scoreFallbackGraph(game))+'</div></div>'+
 '<div class="hzv-gc-callout"><b><span aria-hidden="true">★</span> '+copy("scheduleKeyMoment")+'</b><span>'+esc(periodChange)+'</span></div>'+
 '</section><section class="hzv-game-card hzv-gc-history">'+
 '<div class="hzv-history-tabs" role="group" aria-label="'+copy("scheduleHistoryComparison")+'">'+
 '<button type="button" data-hzv-history="h2h" class="'+(historyTab==="h2h"?"selected":"")+'">Head to Head</button>'+
 '<button type="button" data-hzv-history="recent" class="'+(historyTab==="recent"?"selected":"")+'">'+copy("scheduleRecentGames")+'</button></div>'+
 '<div id="hzv-history-results">'+historyMarkup(data,game)+'</div>'+
 '</section></div>';
 return first+right+gameLeadersMarkup(game,details);
}
function renderGamePage(){
 const pane=$("schedule-pane"),page=$("hzv-game-page"),content=$("hzv-game-content");
 if(!pane||!page||!content)return;
 const game=selectedGameId&&lastData?gameFromSelected(lastData):null;
 const active=Boolean(game);
 pane.classList.toggle("hzv-show-game",active);page.hidden=!active;
 if(active){
  try{
   content.innerHTML=detailsMarkup(lastData,game,lastDetails);
  }catch(_){
   // Never leave a blank screen without a working Back button.
   content.innerHTML='<section class="hzv-game-card"><h2 class="hzv-gc-subheading">'+copy("scheduleDetails")+'</h2>'+
    '<p class="hzv-history-empty">'+copy("scheduleRenderError")+'</p></section>';
  }
  if(renderedGameId!==selectedGameId){
   renderedGameId=selectedGameId;
   const container=$("hzv-game-page");if(container)container.scrollTop=0;
  }
 }else{renderedGameId="";}
}
function render(data,packet,settings=preferences,form=teamRecentResults){
 teamRecentResults=form;
 const languageChanged=settings.language!==preferences.language;
 preferences=settings;
 const pane=$("schedule-pane");
 if(pane)pane.lang=preferences.language;
 lastData=data;lastDetails=packet||null;
 if(!selectedDay)selectedDay=safeDay(data?.calendar_today)?data.calendar_today:today();
 if(languageChanged&&$("hzv-calendar-popup")?.hidden===false)renderCalendar();
 dateNavigation();syncFilters();standings(data,"east");standings(data,"west");
 if(selectedGameId)renderGamePage();else{
  pane?.classList.remove("hzv-show-game");
  if($("hzv-game-page"))$("hzv-game-page").hidden=true;
 }
 renderBoard(data);
}
function openGame(id,fromHero=false,day=selectedDay){
 if(!lastData||!withinRange(day))return;const game=selectedGames(lastData,day).games.find(g=>String(g.id||"")===id);if(!game)return;
 listReturn={day:selectedDay,fromHero,board:$("hzs-board")?.scrollTop||0,list:document.querySelector?.("#schedule-pane .hzv-content")?.scrollTop||0,
  work:$("work")?.scrollTop||0,page:(document.querySelector("#app-shell.hz-mobile-layout")||document.scrollingElement)?.scrollTop||0};
 selectedDay=day;selectedGameId=id;historyTab="h2h";chartMode="score";toggleCalendar(false);
 saveOpenGame({id,day:selectedDay,filter:selectedFilter,query:searchText,listReturn});
 if(["scheduled","live","final"].includes(scheduleState(game))&&(!lastDetails||lastDetails.id!==id||lastDetails.day!==selectedDay)){
  if(requestedDetailsId!==id){requestedDetailsId=id;callback?.gameDetails?.({game_id:id,date:selectedDay});}
 }
 renderGamePage();const page=$("hzv-game-page");if(page)page.scrollTop=0;
 $("hzv-game-back")?.focus({preventScroll:true});
}
function closeGame(){
 const id=selectedGameId,position=listReturn;
 selectedGameId="";requestedDetailsId="";renderedGameId="";listReturn=null;saveOpenGame(null);
 $("schedule-pane")?.classList.remove("hzv-show-game");
 $("hzv-game-page").hidden=true;
 if(position?.day&&withinRange(position.day))selectedDay=position.day;
 dateNavigation();renderBoard(lastData);
 const board=$("hzs-board"),hero=$("hzv-featured-button"),list=document.querySelector?.("#schedule-pane .hzv-content");
 const card=Array.from(board?.querySelectorAll?.("[data-hzs-game]")||[]).find(el=>el.dataset.hzsGame===id);
 const restore=(el,key)=>{if(el&&Number.isFinite(position?.[key]))el.scrollTop=Math.max(0,position[key]);};
 restore(board,"board");restore(list,"list");restore($("work"),"work");restore(document.querySelector("#app-shell.hz-mobile-layout")||document.scrollingElement,"page");
 const opener=position?.fromHero&&hero?.dataset.hzsGame===id?hero:card;
 (opener||hero||$("hzv-search"))?.focus({preventScroll:true});
}
function init(api){
 callback=api;
 if($("hzv-search"))$("hzv-search").value=searchText;
 $("hzs-board")?.addEventListener("click",event=>{
  const starBtn=event.target.closest("[data-hzs-star]");
  if(starBtn){const code=starBtn.dataset.hzsStar;if(!VALID.has(code))return;
   if(favorites.has(code))favorites.delete(code);else favorites.add(code);
   persistFavorites();renderBoard(lastData);standings(lastData,"east");standings(lastData,"west");
   const replacement=[...document.querySelectorAll("#hzs-board [data-hzs-star]")].find(el=>
    el.dataset.hzsStar===code&&el.dataset.hzsStarGame===starBtn.dataset.hzsStarGame);
   replacement?.focus({preventScroll:true});return;
  }
  const button=event.target.closest("[data-hzs-game]");if(button)openGame(button.dataset.hzsGame);
 });
 $("hzv-hero")?.addEventListener("click",event=>{const btn=event.target.closest("[data-hzs-game]");if(btn)openGame(btn.dataset.hzsGame,true,btn.dataset.hzsHeroDay||selectedDay)});
 $("hzv-game-back")?.addEventListener("click",closeGame);
 $("hzv-game-content")?.addEventListener("click",event=>{
  const retry=event.target.closest("[data-hzv-retry-game]");
  if(retry&&retry.dataset.hzvRetryGame===selectedGameId&&withinRange(selectedDay)){
   requestedDetailsId=selectedGameId;
   lastDetails=null;
   renderGamePage();
   callback?.gameDetails?.({game_id:selectedGameId,date:selectedDay});
   return;
  }
  const mode=event.target.closest("[data-hzv-chart-mode]");
  if(mode&&["score","lead"].includes(mode.dataset.hzvChartMode)){
   chartMode=mode.dataset.hzvChartMode;
   const page=$("hzv-game-page"),scroll=page?.scrollTop||0;
   renderGamePage();if(page)page.scrollTop=scroll;
   document.querySelector('[data-hzv-chart-mode="'+chartMode+'"]')?.focus({preventScroll:true});
   return;
  }
  const button=event.target.closest("[data-hzv-history]");if(!button)return;
  if(!["h2h","recent"].includes(button.dataset.hzvHistory))return;
  historyTab=button.dataset.hzvHistory;
  document.querySelectorAll("[data-hzv-history]").forEach(b=>b.classList.toggle("selected",b.dataset.hzvHistory===historyTab));
  const game=gameFromSelected(lastData);
  if(game&&$("hzv-history-results"))$("hzv-history-results").innerHTML=historyMarkup(lastData,game);
 });
 document.querySelector(".hzs-filters")?.addEventListener("click",event=>{
  const button=event.target.closest("[data-hzs-filter]");if(!button||selectedFilter===button.dataset.hzsFilter)return;
  selectedFilter=button.dataset.hzsFilter;syncFilters();renderBoard(lastData);
 });
 $("hzs-date-strip")?.addEventListener("click",event=>{
  const button=event.target.closest("[data-hzs-day]");if(button&&!button.disabled)selectDay(button.dataset.hzsDay);
 });
 document.querySelectorAll("#schedule-pane [data-hzs-direction]").forEach(b=>
  b.addEventListener("click",()=>selectDay(shiftDay(selectedDay,Number(b.dataset.hzsDirection)))));
 $("hzs-today")?.addEventListener("click",()=>selectDay(today()));
 $("hzv-search")?.addEventListener("input",event=>{searchText=event.target.value.slice(0,100);renderBoard(lastData)});
 $("hzv-calendar-toggle")?.addEventListener("click",()=>toggleCalendar($("hzv-calendar-popup").hidden));
 $("hzv-calendar-popup")?.addEventListener("click",event=>{
  const month=event.target.closest("[data-hzv-month]");
  if(month){const d=noon(monthView);d.setUTCMonth(d.getUTCMonth()+Number(month.dataset.hzvMonth));monthView=d.toISOString().slice(0,7)+"-01";renderCalendar();return;}
  const date=event.target.closest("[data-hzv-calendar-day]");
  if(date&&!date.disabled)selectDay(date.dataset.hzvCalendarDay);
 });
 document.querySelectorAll("[data-hzv-table]").forEach(b=>b.addEventListener("click",()=>{
  const which=b.dataset.hzvTable;
  if(expandedTables.has(which))expandedTables.delete(which);else expandedTables.add(which);
  b.closest(".hzv-standing-card")?.classList.toggle("hzv-expanded",expandedTables.has(which));
  standings(lastData,which);
 }));
 document.addEventListener("click",event=>{
  if(!$("hzv-calendar-popup")?.hidden&&!event.target.closest(".hzv-week-panel"))toggleCalendar(false);
 });
 document.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!$("hzv-calendar-popup")?.hidden){toggleCalendar(false);$("hzv-calendar-toggle")?.focus();}
  else if(event.key==="Escape"&&selectedGameId&&$("schedule-pane")&&!$("schedule-pane").hidden)closeGame();
 });
}
function canOpenFromCentre(game,data){
 const id=String(game?.id||""),day=game?.day;
 if(!/^\d{6,15}$/.test(id)||!withinRange(day))return false;
 return selectedGames(data,day).games.some(g=>String(g.id)===id&&g.away===game.away&&g.home===game.home&&g.start===game.start);
}
window.HoopzaroSchedule={
 init,render,canOpenFromCentre,
 openFromCentre:game=>{if(canOpenFromCentre(game,lastData))openGame(String(game.id),false,game.day);},
 hasRestorableGame:()=>Boolean(readOpenGame()),
 dismissOnNavigation:()=>{selectedGameId="";requestedDetailsId="";renderedGameId="";listReturn=null;saveOpenGame(null);}
};
})();
