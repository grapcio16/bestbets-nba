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
const MONTHS=["stycznia","lutego","marca","kwietnia","maja","czerwca","lipca","sierpnia","września","października","listopada","grudnia"];
const MONTH_CAP=["Styczeń","Luty","Marzec","Kwiecień","Maj","Czerwiec","Lipiec","Sierpień","Wrzesień","Październik","Listopad","Grudzień"];
let callback=null,selectedDay="",selectedGameId="",selectedFilter="all",requestedDay="";
let requestedDetailsId="",lastData=null,lastDetails=null,monthView="",searchText="",historyTab="h2h";
let renderedGameId="",teamRecent=null;
const expandedTables=new Set();
const readFavorites=()=>{try{const obj=JSON.parse(localStorage.getItem(FAV_KEY)||"[]");return Array.isArray(obj)?obj.filter(x=>VALID.has(x)):[];}catch(_){return [];}};
const favorites=new Set(readFavorites());
const safeDay=value=>/^\d{4}-\d{2}-\d{2}$/.test(String(value||""))&&!Number.isNaN(Date.parse(value+"T12:00:00Z"));
const noon=day=>new Date(day+"T12:00:00Z");
function shiftDay(day,offset){const d=noon(day);d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
const warsawDate=new Intl.DateTimeFormat("en-GB",{timeZone:WARSAW,year:"numeric",month:"2-digit",day:"2-digit"});
function localDay(value){const d=new Date(value);if(!Number.isFinite(d.getTime()))return "";
 const parts=warsawDate.formatToParts(d);
 const part=k=>parts.find(p=>p.type===k)?.value||"";return part("year")+"-"+part("month")+"-"+part("day");
}
function today(){return localDay(new Date().toISOString())}
function withinRange(day){return safeDay(day)&&Math.abs((noon(day)-noon(today()))/86400000)<=366}
/* Streamlit can remount a custom component after a server rerun (for example
   while loading ESPN box scores). Preserve ONLY the public selected game ID,
   never player data, and guard browsers that disallow iframe sessionStorage. */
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
if(previousGame){selectedGameId=String(previousGame.id);selectedDay=previousGame.day;}

function shortDate(day){
 const d=noon(day);
 return window.HoopzaroLocale?.language==="en"?new Intl.DateTimeFormat("en-GB",{day:"numeric",month:"long",timeZone:"UTC"}).format(d):
   d.getUTCDate()+" "+MONTHS[d.getUTCMonth()];
}
function monthTitle(year,month){
 const d=new Date(Date.UTC(year,month,1));
 if(window.HoopzaroLocale?.language!=="en")return MONTH_CAP[month]+" "+year;
 return new Intl.DateTimeFormat("en-GB",{month:"long",year:"numeric",timeZone:"UTC"}).format(d);
}
function fullHistoryDate(start){
 const day=localDay(start);
 if(!safeDay(day))return "—";
 const d=noon(day);
 return shortDate(day)+" "+d.getUTCFullYear();
}
function localTime(value){const d=new Date(value);return Number.isFinite(d.getTime())?
 new Intl.DateTimeFormat("pl-PL",{timeZone:WARSAW,hour:"2-digit",minute:"2-digit",hour12:false}).format(d):"—"}
function displayDate(day){return day===today()?"Dzisiaj, "+shortDate(day):shortDate(day)+(noon(day).getUTCFullYear()===noon(today()).getUTCFullYear()?"":" "+noon(day).getUTCFullYear())}
/* The middle selector shows the selected Warsaw-local day.
   It still acts as a quick return-to-today control on other dates. */
function selectedDateLabel(day){
 const reference=today();
 if(day===reference)return "Dzisiaj";
 if(day===shiftDay(reference,-1))return "Wczoraj";
 if(day===shiftDay(reference,1))return "Jutro";
 return shortDate(day)+(noon(day).getUTCFullYear()!==noon(reference).getUTCFullYear()?" "+noon(day).getUTCFullYear():"");
}
function persistFavorites(){try{localStorage.setItem(FAV_KEY,JSON.stringify([...favorites].sort()))}catch(_){}}
function favGame(game){return favorites.has(game.away)||favorites.has(game.home)}
function star(code,id,side){if(!VALID.has(code))return "";
 const is=favorites.has(code),title=(is?"Usuń ":"Dodaj ")+"z ulubionych: "+code;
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
 const list=[...(data?.calendar_games||data?.games||[])];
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
function teamLogo(code){
 return '<span class="hzs-team-mark">'+window.HoopzaroTeamLogo.render(code,"slot")+'</span>';
}
function codeLabel(data,code){
 const given=String(seasonRow(data,code)?.name||"").trim();
 return window.HoopzaroTeams?.fullName?.(code)||given||code;
}
function score(g){if(g.state==="scheduled")return localTime(g.start);
 return Number.isInteger(g.away_score)&&Number.isInteger(g.home_score)?g.away_score+" – "+g.home_score:"—"}
function badge(g){return g.state==="live"?"NA ŻYWO":g.state==="final"?"KONIEC":"WKRÓTCE"}
function isFinal(g){return g.state==="final"&&Number.isInteger(g.away_score)&&Number.isInteger(g.home_score)}
function teamLabel(data,code,side){
 const row=verified(data,code);
 if(window.HoopzaroLocale?.language==="pl")side=side==="HOME"?"DOM":"WYJAZD";
 const name=codeLabel(data,code);
 return '<span class="hzv-team-caption"><strong>'+esc(code)+' <span class="hzv-venue">'+side+'</span></strong>'+
   (name===code?"":'<small>'+esc(name)+'</small>')+
   (row?'<small>'+esc(row.wins+"–"+row.losses+(Number.isFinite(row.ppg)?" · "+row.ppg.toFixed(1).replace(".",window.HoopzaroLocale?.language==="pl"?",":".")+" PPG":""))+'</small>':"")+'</span>';
}
function unavailableLabel(game){
 const state=window.HoopzaroCentreDesktop.unavailableStatus(game);
 return ({canceled:"Odwołany",postponed:"Przełożony",suspended:"Zawieszony"})[state]||"";
}
function sharedScore(game){
 return window.HoopzaroScoreboard.render(game,{
  kickoff:localTime(game.start),liveDetail:game.state==="live"?game.status:"",language:window.HoopzaroLocale?.language||"pl",unavailable:unavailableLabel(game)
 });
}
function winnerTone(game){
 const unavailable=window.HoopzaroCentreDesktop.unavailableStatus(game);
 const side=window.HoopzaroScoreboard.winner(game,unavailable);
 return side?' hzv-won-'+side:"";
}
function heroMarkup(game,data){
 if(!game)return '<div class="hzv-skeleton">Brak zweryfikowanego meczu dnia dla wybranej daty</div>';
 const away=String(game.away||""),home=String(game.home||"");
 return '<button type="button" id="hzv-featured-button" class="hzv-featured-button'+winnerTone(game)+'" data-hzs-game="'+esc(game.id)+'" aria-label="Szczegóły meczu '+esc(away)+' – '+esc(home)+'">'+
 '<span class="hzv-featured-team hzv-away">'+teamLogo(away)+teamLabel(data,away,"AWAY")+'</span>'+
 '<span class="hzv-featured-center"><span class="hzv-featured-label">MECZ DNIA</span>'+sharedScore(game)+'</span>'+
 '<span class="hzv-featured-team hzv-home">'+teamLogo(home)+teamLabel(data,home,"HOME")+'</span></button>';
}
function card(game,data){
 const a=String(game.away||"NBA"),h=String(game.home||"NBA"),id=String(game.id||"");
 return '<div class="hzs-game-shell'+(favGame(game)?' hzs-favorite-game':'')+winnerTone(game)+'" data-hzs-shell-id="'+esc(id)+'">'+
 '<button type="button" class="hzs-game hzs-'+esc(game.state||"scheduled")+'" data-hzs-game="'+esc(id)+
 '" aria-label="'+esc("Otwórz Game Center: "+codeLabel(data,a)+" – "+codeLabel(data,h))+'">'+
 '<span class="hzs-mini-middle"><span class="hzs-mini-team hzv-away">'+teamLogo(a)+teamLabel(data,a,"AWAY")+'</span>'+
 sharedScore(game)+'<span class="hzs-mini-team hzv-home">'+teamLogo(h)+teamLabel(data,h,"HOME")+'</span></span>'+
 '<span class="hzs-mini-bottom">'+(unavailableLabel(game)?"":game.state==="scheduled"?"Planowany początek: ":game.state==="live"?"LIVE · ":"Wynik meczu · ")+
 esc(fullHistoryDate(game.start))+'</span></button>'+
 star(a,id,"away")+star(h,id,"home")+'<svg class="hz-owner-game-arrow hz-ui-icon" aria-hidden="true"><use href="#hz-icon-chevron"/></svg></div>';
}
function dateNavigation(){
 const date=$("hzv-day-title");if(date)date.textContent=displayDate(selectedDay);
 const week=$("hzv-week-label"),picker=$("hzv-calendar-date");
 if(week){const day=noon(selectedDay);week.textContent=monthTitle(day.getUTCFullYear(),day.getUTCMonth());}
 if(picker){picker.value=selectedDay;picker.min=shiftDay(today(),-366);picker.max=shiftDay(today(),366);}
 const strip=$("hzs-date-strip");if(strip){
  const names=window.HoopzaroLocale?.language==="en"?["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]:["Nd","Pn","Wt","Śr","Cz","Pt","Sb"];
  strip.innerHTML=Array.from({length:7},(_,i)=>{
   const weekday=noon(selectedDay).getUTCDay();
   const day=shiftDay(selectedDay,i-(weekday+6)%7),d=noon(day);
   const selected=day===selectedDay;
   return '<button type="button" class="hzs-date'+(selected?' selected':'')+'" data-hzs-day="'+day+
     '" aria-label="Pokaż mecze '+esc(day)+'" aria-pressed="'+String(selected)+'"'+(!withinRange(day)?' disabled':'')+
     '><strong>'+names[d.getUTCDay()]+'</strong><span>'+d.getUTCDate()+'</span></button>';
  }).join("");
 }
 document.querySelectorAll("#schedule-pane [data-hzs-direction]").forEach(b=>b.disabled=!withinRange(shiftDay(selectedDay,Number(b.dataset.hzsDirection))));
 document.querySelectorAll("[data-hzs-week]").forEach(b=>b.disabled=!withinRange(shiftDay(selectedDay,Number(b.dataset.hzsWeek))));
 const dayButton=$("hzs-today");
 if(dayButton){
  const isToday=selectedDay===today();
  const label=selectedDateLabel(selectedDay);
  dayButton.textContent=label;
  dayButton.disabled=isToday;
  dayButton.setAttribute("aria-label",isToday?"Wybrano dzisiejszy dzień":"Wybrano "+label+". Kliknij, aby wrócić do dzisiaj");
  dayButton.title=isToday?"Dzisiejsze mecze":"Powrót do dzisiejszych meczów";
 }
}
function renderCalendar(){
 const host=$("hzv-calendar-grid");if(!host)return;
 const base=noon(monthView||selectedDay),year=base.getUTCFullYear(),month=base.getUTCMonth();
 $("hzv-month-title").textContent=monthTitle(year,month);
 const first=new Date(Date.UTC(year,month,1,12)),days=new Date(Date.UTC(year,month+1,0,12)).getUTCDate();
 const leading=(first.getUTCDay()+6)%7;
 host.innerHTML=Array.from({length:leading},()=>'<span aria-hidden="true"></span>').join("")+
 Array.from({length:days},(_,i)=>{
  const day=year+"-"+String(month+1).padStart(2,"0")+"-"+String(i+1).padStart(2,"0");
  return '<button type="button" data-hzv-calendar-day="'+day+'"'+(!withinRange(day)?' disabled':'')+
   ' aria-pressed="'+String(day===selectedDay)+'" aria-label="Wybierz '+day+'">'+(i+1)+'</button>';
 }).join("");
 const monthFirst=year+"-"+String(month+1).padStart(2,"0")+"-01";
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
// Share the same dated sample between the two tables, including idle teams.
// The calendar can also supply finals when the monthly packet is partial.
let scheduleForm=null;
function standingsForm(data){
 const result=new Map();
 if(!seasonMatches(selectedDay))return result;
 const packet=(scheduleForm?.day===selectedDay&&scheduleForm.packet)||teamRecent;
 const teams={};
 const now=Date.now();
 for(const code of VALID){
   const games=packet?.season_year===2027?packet.teams?.[code]:null;
   teams[code]=Array.isArray(games)?games.filter(g=>g?.start_utc&&localDay(g.start_utc)<=selectedDay):[];
 }
 for(const game of allKnownGames(data)){
   if(!isFinal(game)||!VALID.has(game.home)||!VALID.has(game.away)||game.home===game.away||
      !game.start||window.HoopzaroCentreDesktop.unavailableStatus(game))continue;
   const day=localDay(game.start);
   if(!seasonMatches(day)||day>selectedDay||game.day&&game.day>selectedDay)continue;
   for(const [side,other] of [["home","away"],["away","home"]]){
     const points=game[side+"_score"],allowed=game[other+"_score"];
     teams[game[side]].push({id:game.id,start_utc:game.start,points,allowed,won:points>allowed});
   }
 }
 const combined={season_year:2027,teams};
 for(const code of VALID)result.set(code,window.HoopzaroCentreDesktop.recentForm(combined,code,now)?.outcomes||[]);
 return result;
}
function standings(data,conference,form=standingsForm(data)){
 const host=$(conference==="east"?"hzv-east":"hzv-west");if(!host)return;
 const pool=conference==="east"?EAST:WEST,all=(data?.form_options||[]).filter(row=>pool.has(row.team)&&row.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)&&row.wins+row.losses>0);
 if(!all.length){host.innerHTML='<p>Brak potwierdzonej tabeli sezonu 2026/27.</p>';return;}
 all.sort((a,b)=>b.wins/(b.wins+b.losses)-a.wins/(a.wins+a.losses)||b.wins-a.wins||a.team.localeCompare(b.team));
 const shown=expandedTables.has(conference)?all:all.slice(0,5);
 const head='<div class="hzv-stand-row hzv-stand-head"><span>#</span><span>Drużyna</span><span>W</span><span>L</span><span>WIN%</span><span class="hzv-stand-form">L5</span></div>';
 host.innerHTML=head+shown.map((row,i)=>{
  const played=row.wins+row.losses;
  const pct=played?(100*row.wins/played).toFixed(1).replace(".",window.HoopzaroLocale?.language==="pl"?",":".")+"%":"—";
  const outcomes=form.get(row.team)||[];
  const streak=outcomes.length?outcomes.map(outcome=>'<b class="'+(outcome==="L"?"loss":"")+'">'+outcome+'</b>').join(""):"—";
  const fullName=codeLabel(data,row.team);
  const name=fullName.replace(/^(?:Los Angeles|New York|Golden State|Oklahoma City|Portland|San Antonio|New Orleans|[A-Za-z]+)\s+/,"");
  return '<div class="hzv-stand-row"><span>'+(i+1)+'</span><span class="hzv-stand-team">'+teamLogo(row.team)+
   '<b title="'+esc(fullName)+'">'+esc(name)+'</b></span><span>'+row.wins+'</span><span>'+row.losses+'</span><span>'+pct+'</span><span class="hzv-stand-form">'+streak+'</span></div>';
 }).join("")+'<p class="hzv-standing-foot">Kolejność wg % zwycięstw · ESPN'+(data?.form_stale?' · dane opóźnione':'')+'</p>';
 document.querySelector('[data-hzv-table="'+conference+'"]')?.setAttribute("aria-expanded",String(expandedTables.has(conference)));
 const control=document.querySelector('[data-hzv-table="'+conference+'"]');
 if(control)control.textContent=expandedTables.has(conference)?"Pokaż mniej ↑":window.HoopzaroLocale.t("Pełna tabela ›","Full table ›");
}
function renderBoard(data){
 const host=$("hzs-board");if(!host)return;
 const keepScroll=host.scrollTop;
 const counter=$("hzs-match-count");
 if(!data){host.innerHTML='<div class="hzs-empty">Wczytywanie terminarza NBA…</div>';return;}
 const selected=selectedGames(data);
 if(!selected.known){
  if($("hzv-insight-counts"))$("hzv-insight-counts").textContent="Pobieranie spotkań dla wybranej daty…";
  if(counter)counter.textContent="— meczów";
  $("hzv-hero").innerHTML='<p class="hzv-skeleton">Wybierz datę, aby zobaczyć mecz dnia.</p>';
  host.innerHTML='<div class="hzs-empty">'+(requestedDay===selectedDay?'Pobieranie meczów NBA z '+esc(selectedDay)+'…':'Pobieranie terminarza NBA…')+'</div>';
  if(requestedDay!==selectedDay)requestDay(selectedDay);
  return;
 }
 if(requestedDay===selectedDay)requestedDay="";
 const unique=new Map();for(const game of selected.games)if(game){const key=game.id||[game.start,game.away,game.home].join("|");unique.set(String(key),game);}
 const games=[...unique.values()].sort((a,b)=>String(a.start||"").localeCompare(String(b.start||"")));
 if(counter)counter.textContent=games.length+" "+(games.length===1?"mecz":games.length<5&&games.length>1?"mecze":"meczów");
 const hero=gameOfDay(games,data);
 $("hzv-hero").innerHTML=heroMarkup(hero,data);
 const insight=$("hzv-insight-counts");
 if(insight){
  const count=state=>window.HoopzaroCentreDesktop.countStatus(games,state);
  const t=window.HoopzaroLocale.t;
  const summary=[
   shortDate(selectedDay),
   games.length+t(" spotk."," games"),
   count("final")+t(" zakończonych"," final"),
   count("live")+t(" na żywo"," live"),
   count("scheduled")+t(" zaplanowanych"," scheduled")
  ];
  insight.replaceChildren(...summary.map(value=>{
   const item=document.createElement("span");
   item.textContent=value;
   return item;
  }));
 }
 const alert=selected.error?'<div class="hzs-alert">'+esc(selected.error.slice(0,150))+'</div>':"";
 let filtered=selectedFilter==="all"?games:selectedFilter==="favorites"?games.filter(favGame):games.filter(g=>g.state===selectedFilter);
 const query=searchText.trim().toLocaleLowerCase("pl");
 if(query)filtered=filtered.filter(g=>[g.away,g.home,codeLabel(data,g.away),codeLabel(data,g.home)].some(v=>String(v).toLocaleLowerCase("pl").includes(query)));
 if(counter&&filtered.length!==games.length)counter.textContent=filtered.length+" / "+games.length+" spotk.";
 if(!filtered.length){
  const empty=selectedFilter==="favorites"?(favorites.size===0?"Oznacz gwiazdką ulubioną drużynę.":"Ulubione drużyny nie grają w wybranym dniu."):"Brak meczów spełniających filtry.";
  host.innerHTML=alert+'<div class="hzs-empty">'+(games.length?empty:'Brak potwierdzonych spotkań NBA '+esc(selectedDay)+'.')+'</div>';return;
 }
 const favs=filtered.filter(favGame),others=filtered.filter(g=>!favGame(g));
 const group=(label,items)=>items.length?'<div class="hzs-section-title"><span class="hzs-section-dot"></span>'+esc(label)+' · '+items.length+'</div><div class="hzs-rows">'+items.map(g=>card(g,data)).join("")+'</div>':"";
 const showGroups=favs.length>0&&selectedFilter!=="favorites";
 host.innerHTML=alert+'<section class="hzs-section" aria-label="Mecze NBA">'+
  (showGroups?group("★ ULUBIONE",favs):"")+group(showGroups?"POZOSTAŁE MECZE":"MECZE",showGroups?others:filtered)+'</section>';
 host.scrollTop=keepScroll;
}
function requestDay(day){if(!callback?.selectDay||!withinRange(day)||requestedDay===day)return;requestedDay=day;callback.selectDay(day);}
function selectDay(day){
 if(!withinRange(day))return;
 toggleCalendar(false);
 if(day===selectedDay)return;
 selectedDay=day;selectedFilter="all";selectedGameId="";renderedGameId="";requestedDetailsId="";requestedDay="";searchText="";
 saveOpenGame(null);
 if($("hzv-search"))$("hzv-search").value="";
 $("hzv-game-page").hidden=true;$("schedule-pane").classList.remove("hzv-show-game");
 render(lastData,lastDetails);
 if(selectedDay<today()&&seasonMatches(selectedDay)&&scheduleForm?.day!==selectedDay&&selectedGames(lastData).known)requestDay(selectedDay);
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
 if(!Number.isInteger(game.away_score)||!Number.isInteger(game.home_score))return esc(score(game));
 const won=gameCenterWinner(game);
 return ["away","home"].map(side=>'<span data-hzv-score-team="'+esc(game[side])+'" class="hzv-score-value '+
  gameCenterTone(game[side],selected)+(won?(won===side?' is-winner':' is-loser'):'')+'">'+game[side+"_score"]+'</span>')
  .join('<span class="hzv-score-separator">'+separator+'</span>');
}
function quarterGraph(quarters,away,home){
 if(!quarters.length)return '<p class="hzv-history-empty">Brak potwierdzonych wyników kwart do wykresu.</p>';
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
 return '<svg viewBox="0 0 360 130" role="img" aria-label="Zweryfikowany przebieg punktów na koniec każdej kwarty">'+grid+
 '<path class="hzv-quarter-line hzv-quarter-line-away" d="'+path(av)+'" fill="none" stroke="#02e5ef" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'+
 '<path class="hzv-quarter-line hzv-quarter-line-home" d="'+path(hv)+'" fill="none" stroke="#cb57ef" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'+
 quarters.map((q,i)=>'<text class="hzv-period-label" x="'+x(i)+'" y="121" fill="#c0d7ed" font-size="10" text-anchor="middle">'+esc(q.period)+'</text>').join("")+
 endpoint(away,a,ay,"#20e9f4","away")+endpoint(home,h,hy,"#df83ff","home")+
 '</svg><small class="hzv-quarter-legend">Cyan: '+esc(away)+' · Fiolet: '+esc(home)+' · końce kwart</small>';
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
 const renderRows=games=>'<div class="hzv-history-list">'+games.map(g=>{
  const won=gameCenterWinner(g);
  const participant=side=>'<span data-hzv-team="'+esc(g[side])+'" class="hzv-history-participant '+
   gameCenterTone(g[side],game)+(won?(won===side?' is-winner':' is-loser'):'')+'"'+
   (won===side?' aria-label="'+esc(g[side])+' — zwycięzca"':'')+'>'+teamLogo(g[side])+'<b>'+esc(g[side])+'</b></span>';
  return '<div class="hzv-history-row" data-hzv-winner="'+esc(won?g[won]:"")+'">'+
   '<time class="hzv-history-date" datetime="'+esc(localDay(g.start))+'">'+
    '<svg class="hzv-calendar-icon" viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M5 1v4m6-4v4M2 7h12M5 10h1m3 0h1m-5 2h1"/></svg>'+
    '<span>'+esc(fullHistoryDate(g.start))+'</span></time>'+
   '<span class="hzv-history-matchup">'+participant("away")+'<span class="hzv-history-versus">–</span>'+participant("home")+'</span>'+
   '<strong class="hzv-history-score">'+gameCenterScore(g,game," : ")+'</strong></div>';
 }).join("")+'</div>';
 if(official){
  const coverage=Array.isArray(history.coverage)?history.coverage:[];
  if(historyTab==="h2h"){
   const games=history.h2h.filter(g=>g.state==="final"&&Number.isInteger(g.away_score)&&Number.isInteger(g.home_score));
   if(games.length)return renderRows(games);
   return '<div class="hzv-history-empty">'+(history.error?esc(history.error):
    'Brak potwierdzonych wcześniejszych spotkań tych drużyn w pobranych sezonach ESPN.')+
    (coverage.length?'<small class="hzv-history-coverage"> Zweryfikowano '+esc([...new Set(coverage.map(x=>x.season-1+"/"+String(x.season).slice(-2)))].join(", "))+'.</small>':'')+'</div>';
  }
  const recent=history.recent||{};
  const teams=[game.away,game.home];
  const panels=teams.map(team=>{
   const games=(Array.isArray(recent[team])?recent[team]:[]).filter(g=>
    g?.state==="final"&&Number.isInteger(g.away_score)&&Number.isInteger(g.home_score));
   return '<div class="hzv-history-team"><h3>'+teamLogo(team)+esc(team)+' · ostatnie mecze</h3>'+
    (games.length?renderRows(games):'<p class="hzv-history-empty">Brak potwierdzonych spotkań.</p>')+'</div>';
  });
  if(panels.some(panel=>panel.includes("hzv-history-row")))return panels.join("");
  return '<p class="hzv-history-empty">'+esc(history.error||"Brak potwierdzonych poprzednich meczów w pobranej historii ESPN.")+'</p>';
 }
 // Before the on-demand history arrives, never present a short cached
 // scoreboard selection as though it were complete historical coverage.
 if(active)return '<p class="hzv-history-empty">Pobieranie potwierdzonej historii ESPN…</p>';
 if(lastDetails?.id===String(game.id)&&lastDetails?.day===selectedDay&&lastDetails?.error){
  return '<p class="hzv-history-empty">Historia ESPN jest chwilowo niedostępna.'+
   (game.state==="scheduled"?' <button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">Ponów pobieranie historii</button>':"")+'</p>';
 }
 return '<p class="hzv-history-empty">'+(game.state==="scheduled"?
  'Pobieranie Head to Head i ostatnich meczów z ESPN…':
  'Pobieranie historii bezpośrednich spotkań i ostatnich meczów z ESPN…')+'</p>';
}
/* Verified ESPN data only. For turnovers and fouls fewer is favorable. */
function teamComparisonMarkup(metrics,data,away,home){
 const team=(code,side)=>'<div class="hzv-compare-team hzv-compare-'+side+'">'+
  teamLogo(code)+'<span><strong>'+esc(code)+'</strong><small>'+esc(codeLabel(data,code))+'</small></span></div>';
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
   '<span>'+esc(label)+'</span><strong'+(advantage==="home"?' class="is-leading"':'')+'>'+esc(rawH)+'</strong></div>'+
   '<div class="hzv-compare-bars" aria-label="'+esc(away+" "+rawA+", "+home+" "+rawH)+'">'+
    '<span class="hzv-compare-track hzv-compare-track-away">'+(good?'<i class="hzv-compare-fill hzv-compare-fill-away" style="width:'+width(a)+'%"></i>':'')+'</span>'+
    '<span class="hzv-compare-track hzv-compare-track-home">'+(good?'<i class="hzv-compare-fill hzv-compare-fill-home" style="width:'+width(h)+'%"></i>':'')+'</span>'+
   '</div></div>';
 }).filter(Boolean).join("");
 return '<section class="hzv-compare-panel" aria-label="Porównanie drużyn NBA">'+
 '<div class="hzv-compare-title"><h3>▥ STATYSTYKI DRUŻYN</h3><span>ESPN · BOX SCORE</span></div>'+
 '<div class="hzv-compare-teams">'+team(away,"away")+'<b>VS</b>'+team(home,"home")+'</div>'+
 '<div class="hzv-compare-stats">'+rows+'</div>'+
 '<div class="hzv-compare-legend"><span><i class="hzv-dot-away"></i>'+esc(away)+'</span>'+
 '<small>% do 100 · pozostałe: skala wiersza</small>'+
 '<span><i class="hzv-dot-home"></i>'+esc(home)+'</span></div></section>';
}
function scoreFallbackGraph(game){
 if(!Number.isInteger(game.away_score)||!Number.isInteger(game.home_score))
  return '<p class="hzv-history-empty">Brak potwierdzonego wykresu kwartowego ESPN.</p>';
 const a=game.away_score,h=game.home_score,max=Math.max(a,h,1);
 return '<div class="hzv-xfactor-final" role="img" aria-label="'+esc("Wynik końcowy "+game.away+" "+a+", "+game.home+" "+h)+'">'+
  '<p>Przebieg kwartowy niedostępny. Wynik końcowy:</p>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.away)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-away" style="width:'+(100*a/max).toFixed(1)+'%"></i></div><strong>'+a+'</strong></div>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.home)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-home" style="width:'+(100*h/max).toFixed(1)+'%"></i></div><strong>'+h+'</strong></div>'+
 '</div>';
}
function pregameMarkup(data,game){
 const away=String(game.away||""),home=String(game.home||"");
 const status='<section class="hzv-game-card hzv-game-summary hzv-pregame-summary">'+
  '<div class="hzv-game-ribbon">✦ NADCHODZĄCY MECZ NBA ✦</div>'+
  '<div class="hzv-pregame-teams">'+
   '<div>'+teamLogo(away)+'<strong>'+esc(away)+'</strong></div>'+
   '<span>VS</span>'+
   '<div>'+teamLogo(home)+'<strong>'+esc(home)+'</strong></div></div>'+
  '<p class="hzv-pregame-time">◷ '+esc(fullHistoryDate(game.start))+' · '+esc(localTime(game.start))+'</p>'+
  '<div class="hzv-pregame-notice"><span aria-hidden="true">◷</span>'+
   '<h2>Mecz jeszcze się nie rozpoczął</h2>'+
   '<p>Statystyki drużyn, X-Factor i przebieg punktacji będą dostępne po meczu.</p></div></section>';
 const right='<section class="hzv-game-card hzv-gc-history hzv-pregame-history">'+
  '<h2 class="hzv-pregame-history-title">Historia drużyn</h2>'+
  '<div class="hzv-history-tabs" role="group" aria-label="Historia spotkań">'+
   '<button type="button" data-hzv-history="h2h" class="'+(historyTab==="h2h"?"selected":"")+'">Head to Head</button>'+
   '<button type="button" data-hzv-history="recent" class="'+(historyTab==="recent"?"selected":"")+'">Ostatnie mecze</button></div>'+
  '<div id="hzv-history-results">'+historyMarkup(data,game)+'</div></section>';
 return status+right;
}
function detailsMarkup(data,game,packet){
 const blocked=unavailableLabel(game);
 if(blocked)return '<section class="hzv-game-card"><h2 class="hzv-gc-subheading">'+esc(game.away)+' – '+esc(game.home)+'</h2><p class="hzv-history-empty">'+blocked+'</p></section>';
 if(game.state==="scheduled")return pregameMarkup(data,game);
 const away=String(game.away||""),home=String(game.home||"");
 const statsAway=verified(data,away),statsHome=verified(data,home);
 const packetForGame=packet?.id===String(game.id)&&packet?.day===selectedDay?packet:null;
 const details=packetForGame?.data?.away===away&&packetForGame?.data?.home===home?packetForGame.data:null;
 const loading=game.state!=="scheduled"&&!details&&!packetForGame?.error;
 const reportedQuarters=Array.isArray(details?.quarters)?details.quarters.filter(q=>Number.isInteger(q.away)&&q.away>=0&&Number.isInteger(q.home)&&q.home>=0):[];
 // Never label a partial/corrected final-game series as its official total.
 // The established final-score fallback remains available without inventing Q3/Q4.
 const quarters=isFinal(game)&&(reportedQuarters.length<4||["away","home"].some(side=>
  reportedQuarters.reduce((sum,q)=>sum+q[side],0)!==game[side+"_score"]))?[]:reportedQuarters;
 const metrics=Array.isArray(details?.team_stats)?details.team_stats:[];
 const leaderRows=[...(details?.leaders?.away||[]).map(p=>({...p,team:away})),...(details?.leaders?.home||[]).map(p=>({...p,team:home}))];
 leaderRows.sort((a,b)=>b.pts-a.pts||b.reb-a.reb);
 const leader=leaderRows[0]||null;
 const won=gameCenterWinner(game);
 const teamClass=side=>"hzv-gc-team "+gameCenterTone(game[side],game)+(won?(won===side?" is-winner":" is-loser"):"");
 const winnerBadge=side=>won===side?'<span class="hzv-winner-badge"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 3h8v5a4 4 0 0 1-8 0V3Zm0 1H3v2a4 4 0 0 0 4 4m7-6h3v2a4 4 0 0 1-4 4M10 12v4m-4 1h8"/></svg>ZWYCIĘZCA</span>':"";
 let periodChange="Kluczowe momenty wymagają potwierdzonych danych play-by-play.";
 if(quarters.length>=2){
  let prevDiff=0,maxChange=0,changedPeriod="";
  let a=0,h=0;for(const q of quarters){a+=q.away;h+=q.home;const diff=h-a;const swing=Math.abs(diff-prevDiff);
   if(swing>maxChange){maxChange=swing;changedPeriod=q.period;}prevDiff=diff;}
  periodChange="Największa zmiana różnicy punktów między końcami kwart: "+maxChange+" pkt ("+changedPeriod+").";
 }
 const first='<section class="hzv-game-card hzv-game-summary">'+
 '<div class="hzv-game-ribbon">✦ MECZ NBA ✦</div>'+
 '<div class="hzv-game-scoreboard"><div data-hzv-team="'+esc(away)+'" class="'+teamClass("away")+'">'+winnerBadge("away")+teamLogo(away)+
 '<strong>'+esc(away)+'</strong><small>'+esc(codeLabel(data,away))+'</small><span>'+esc(statsAway?statsAway.wins+"–"+statsAway.losses:"—")+' W–L</span></div>'+
 '<div class="hzv-gc-score"><strong>'+gameCenterScore(game,game," – ")+'</strong><em>'+esc(badge(game))+'</em></div>'+
 '<div data-hzv-team="'+esc(home)+'" class="'+teamClass("home")+'">'+winnerBadge("home")+teamLogo(home)+
 '<strong>'+esc(home)+'</strong><small>'+esc(codeLabel(data,home))+'</small><span>'+esc(statsHome?statsHome.wins+"–"+statsHome.losses:"—")+' W–L</span></div></div>'+
 '<div class="hzv-game-meta"><span>◷ '+esc(game.state==="scheduled"?"Rozpoczęcie "+localTime(game.start):"Czas "+localTime(game.start))+'</span>'+
 '<span>▦ '+esc(shortDate(game.day||selectedDay))+'</span>'+
 (details?.arena?'<span>⌖ '+esc(details.arena)+'</span>':'')+'</div>'+
 (quarters.length?'<div class="hzv-quarter-table"><h3>Przebieg meczu · kwarty</h3><div style="--quarter-count:'+Math.min(quarters.length+1,9)+'" class="hzv-quarter-row hzv-quarter-head"><span>Drużyna</span>'+quarters.map(q=>'<span>'+esc(q.period)+'</span>').join("")+'<span>SUMA</span></div>'+
 ['away','home'].map(side=>'<div style="--quarter-count:'+Math.min(quarters.length+1,9)+'" class="hzv-quarter-row"><strong>'+esc(game[side])+'</strong>'+quarters.map(q=>'<span>'+esc(q[side])+'</span>').join("")+
 '<span class="hzv-quarter-total '+gameCenterTone(game[side],game)+(won?(won===side?' is-winner':' is-loser'):'')+'">'+quarters.reduce((sum,q)=>sum+q[side],0)+'</span></div>').join("")+'</div>':'')+
 (metrics.length?teamComparisonMarkup(metrics,data,away,home):'<div class="hzv-history-empty">'+(game.state==="scheduled"?"Spotkanie jeszcze się nie rozpoczęło — statystyki będą dostępne po ich publikacji przez ESPN.":packetForGame?.error?esc(packetForGame.error):loading?"Pobieranie zweryfikowanego box score ESPN…":"Brak potwierdzonych statystyk drużyn.")+
 (packetForGame?.error?'<div><button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">Ponów pobieranie statystyk</button></div>':"")+'</div>')+
 '<p class="hzv-game-source">Źródło: ESPN · statystyki historyczne, bez symulacji i prognoz'+(details?.stale?' · dane opóźnione':'')+'</p>'+
 '</section>';
 const right='<div class="hzv-gc-right"><section class="hzv-game-card hzv-gc-xfactor">'+
 '<h2 class="hzv-xfactor-title"><span>ϟ</span> X-FACTOR MECZU</h2>'+
 '<div class="hzv-xfactor-body"><div class="hzv-xfactor-player">'+
 (leader?'<span class="hzv-xfactor-avatar '+gameCenterTone(leader.team,game)+'" aria-hidden="true">'+esc(initials(leader.name))+'</span>'+
  '<strong>'+esc(leader.name)+'</strong><small>'+esc(leader.team)+' · lider punktowy</small>'+
  '<small>'+leader.pts+' PTS · '+leader.reb+' REB · '+leader.ast+' AST</small>':
  '<p class="hzv-history-empty">Brak potwierdzonego lidera punktowego.</p>')+
 '</div><div class="hzv-xfactor-chart"><h3>'+(quarters.length?"Przebieg punktacji":"Porównanie punktów")+'</h3>'+
 (quarters.length?quarterGraph(quarters,away,home):scoreFallbackGraph(game))+'</div></div>'+
 '<div class="hzv-gc-callout"><b><span aria-hidden="true">★</span> KLUCZOWY MOMENT</b><span>'+esc(periodChange)+'</span></div>'+
 '</section><section class="hzv-game-card hzv-gc-history">'+
 '<div class="hzv-history-tabs" role="group" aria-label="Porównanie historyczne">'+
 '<button type="button" data-hzv-history="h2h" class="'+(historyTab==="h2h"?"selected":"")+'">Head to Head</button>'+
 '<button type="button" data-hzv-history="recent" class="'+(historyTab==="recent"?"selected":"")+'">Ostatnie mecze</button></div>'+
 '<div id="hzv-history-results">'+historyMarkup(data,game)+'</div>'+
 '</section></div>';
 return first+right;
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
   content.innerHTML='<section class="hzv-game-card"><h2 class="hzv-gc-subheading">Szczegóły meczu</h2>'+
    '<p class="hzv-history-empty">Nie udało się wyświetlić wszystkich szczegółów. Wróć do Terminarza i spróbuj ponownie.</p></section>';
  }
  if(renderedGameId!==selectedGameId){
   renderedGameId=selectedGameId;
   const container=$("hzv-game-page");if(container)container.scrollTop=0;
  }
 }else{renderedGameId="";}
}
function render(data,packet,recent=teamRecent,dated=scheduleForm){
 scheduleForm=dated;
 lastData=data;lastDetails=packet||null;teamRecent=recent;
 if(!selectedDay)selectedDay=safeDay(data?.calendar_today)?data.calendar_today:today();
 const form=standingsForm(data);
 dateNavigation();syncFilters();standings(data,"east",form);standings(data,"west",form);
 if(selectedGameId)renderGamePage();else{
  const pane=$("schedule-pane");pane?.classList.remove("hzv-show-game");
  if($("hzv-game-page"))$("hzv-game-page").hidden=true;
 }
 renderBoard(data);
}
function openGame(id,day=selectedDay){
 if(!lastData||!withinRange(day))return;const game=selectedGames(lastData,day).games.find(g=>String(g.id||"")===id);if(!game)return;
 selectedDay=day;selectedGameId=id;historyTab="h2h";toggleCalendar(false);
 saveOpenGame({id,day:selectedDay});
 if(!lastDetails||lastDetails.id!==id||lastDetails.day!==selectedDay){
  if(!unavailableLabel(game)&&requestedDetailsId!==id){requestedDetailsId=id;callback?.gameDetails?.({game_id:id,date:selectedDay});}
 }
 renderGamePage();const page=$("hzv-game-page");if(page)page.scrollTop=0;
}
function closeGame(){selectedGameId="";requestedDetailsId="";renderedGameId="";saveOpenGame(null);$("schedule-pane")?.classList.remove("hzv-show-game");
 $("hzv-game-page").hidden=true;renderBoard(lastData);$("hzv-featured-button")?.focus({preventScroll:true});}
function init(api){
 callback=api;
 $("hzs-board")?.addEventListener("click",event=>{
  const starBtn=event.target.closest("[data-hzs-star]");
  if(starBtn){const code=starBtn.dataset.hzsStar;if(!VALID.has(code))return;
   if(favorites.has(code))favorites.delete(code);else favorites.add(code);
   persistFavorites();renderBoard(lastData);
   const replacement=[...document.querySelectorAll("#hzs-board [data-hzs-star]")].find(el=>
    el.dataset.hzsStar===code&&el.dataset.hzsStarGame===starBtn.dataset.hzsStarGame);
   replacement?.focus({preventScroll:true});return;
  }
  const button=event.target.closest("[data-hzs-game]");if(button)openGame(button.dataset.hzsGame);
 });
 $("hzv-hero")?.addEventListener("click",event=>{const btn=event.target.closest("[data-hzs-game]");if(btn)openGame(btn.dataset.hzsGame)});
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
 $("hzv-calendar-today")?.addEventListener("click",()=>selectDay(today()));
 $("hzv-calendar-date")?.addEventListener("change",e=>selectDay(e.target.value));
 document.querySelectorAll("[data-hzs-week]").forEach(b=>b.addEventListener("click",()=>selectDay(shiftDay(selectedDay,Number(b.dataset.hzsWeek)))));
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
 selectDay,
 openFromCentre:game=>{if(canOpenFromCentre(game,lastData))openGame(String(game.id),game.day);},
 hasRestorableGame:()=>Boolean(readOpenGame()),
 dismissOnNavigation:()=>{selectedGameId="";requestedDetailsId="";renderedGameId="";saveOpenGame(null);}
};
})();
