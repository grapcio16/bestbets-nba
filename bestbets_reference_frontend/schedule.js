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
let requestedDetailsId="",lastData=null,lastDetails=null,monthView="",searchText="",historyTab="h2h",chartMode="score";
let renderedGameId="",listReturn=null,teamRecentResults=null;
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
   while loading ESPN box scores). Keep the public fixture selection and
   the list position for Back, including browsers that disallow storage. */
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
 if(["all","live","scheduled","final","favorites"].includes(previousGame.filter))
  selectedFilter=previousGame.filter;
 if(typeof previousGame.query==="string")searchText=previousGame.query.slice(0,100);
 listReturn=previousGame.listReturn;
}

function shortDate(day){const d=noon(day);return d.getUTCDate()+" "+MONTHS[d.getUTCMonth()]}
function fullHistoryDate(start){
 const day=localDay(start);
 if(!safeDay(day))return "—";
 const d=noon(day);
 return d.getUTCDate()+" "+MONTHS[d.getUTCMonth()]+" "+d.getUTCFullYear();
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
function teamMark(code){
 return '<span class="hzs-team-mark" aria-hidden="true"><b>'+esc(code)+'</b></span>';
}
function codeLabel(data,code){const name=seasonRow(data,code)?.name||code;return String(name||code)}
function recordMarkup(data,code){
 const row=verified(data,code);
 return row?'<small class="hzv-schedule-record">'+row.wins+'–'+row.losses+'</small>':"";
}
function scheduleState(game){
 const status=String(game.status||"").trim();
 if(game.state==="postponed"||/^(game )?postponed$/i.test(status))return "postponed";
 if(game.state==="canceled"||/^(game )?cancell?ed$/i.test(status))return "canceled";
 if(game.state==="live"||game.state==="final")return game.state;
 return "scheduled";
}
function score(g){
 const state=scheduleState(g);
 if(state==="scheduled")return esc(localTime(g.start));
 if((state!=="live"&&state!=="final")||!Number.isInteger(g.away_score)||!Number.isInteger(g.home_score))return "—";
 const value=side=>'<span'+(winner(g,side)?' class="hzv-schedule-winner"':'')+'>'+g[side+"_score"]+'</span>';
 return value("away")+' – '+value("home");
}
function badge(g){
 const state=scheduleState(g);
 if(state==="live"){
  const status=String(g.status||"").trim();
  const clock=/^(?:Q[1-4]|OT\d*)\s+(?:[0-5]?\d):[0-5]\d$|^(?:[0-5]?\d):[0-5]\d\s*[-–·]\s*(?:[1-4](?:st|nd|rd|th)|OT\d*)$|^halftime$/i;
  return "NA ŻYWO"+(clock.test(status)?" · "+(status.toLowerCase()==="halftime"?"Przerwa":status):"");
 }
 return {final:"KONIEC",postponed:"PRZEŁOŻONY",canceled:"ODWOŁANY",scheduled:"WKRÓTCE"}[state];
}
function isFinal(g){return g.state==="final"&&Number.isInteger(g.away_score)&&Number.isInteger(g.home_score)}
function winner(g,side){return isFinal(g)&&g.away_score!==g.home_score&&g[side+"_score"]>g[(side==="home"?"away":"home")+"_score"]}
function heroMarkup(game,data){
 if(!game)return '<div class="hzv-skeleton">Brak zweryfikowanego meczu dnia dla wybranej daty</div>';
 const away=String(game.away||""),home=String(game.home||"");
 const team=code=>'<span class="hzv-featured-team">'+teamMark(code)+'<strong>'+esc(code)+'</strong>'+
  '<small class="hzv-schedule-name">'+esc(codeLabel(data,code))+'</small>'+recordMarkup(data,code)+'</span>';
 const state=scheduleState(game);
 const when=safeDay(game.day)?game.day:localDay(game.start);
 const detail=state==="scheduled"&&safeDay(when)?shortDate(when):badge(game);
 return '<button type="button" id="hzv-featured-button" class="hzv-featured-button" data-hzs-game="'+esc(game.id)+'" data-hzs-hero-day="'+
  esc(when)+'" aria-label="Szczegóły meczu '+esc(away)+' – '+esc(home)+'">'+
  team(away)+'<span class="hzv-featured-center"><span class="hzv-featured-label">'+(when===selectedDay?'♛ MECZ DNIA':'NAJBLIŻSZY MECZ')+
  '</span><strong class="hzv-featured-score">'+score(game)+'</strong><span class="hzv-featured-status">'+esc(detail)+'</span></span>'+
  team(home)+'</button>';
}
function card(game,data){
 const a=String(game.away||"NBA"),h=String(game.home||"NBA"),id=String(game.id||"");
 const state=scheduleState(game);
 const team=code=>'<span class="hzs-mini-team">'+teamMark(code)+'<span class="hzv-schedule-team-copy">'+
  '<strong>'+esc(code)+'</strong><small class="hzv-schedule-name">'+esc(codeLabel(data,code))+'</small>'+
  recordMarkup(data,code)+'</span></span>';
 const day=safeDay(game.day)?game.day:localDay(game.start);
 return '<div class="hzs-game-shell'+(favGame(game)?' hzs-favorite-game':'')+'" data-hzs-shell-id="'+esc(id)+'">'+
  '<button type="button" class="hzs-game hzs-'+state+'" data-hzs-game="'+esc(id)+
  '" aria-label="'+esc("Otwórz Game Center: "+codeLabel(data,a)+" – "+codeLabel(data,h))+'">'+
  '<span class="hzs-mini-top"><span>NBA</span><span class="hzs-status">'+esc(badge(game))+'</span></span>'+
  '<span class="hzs-mini-middle">'+team(a)+'<strong class="hzs-mini-score">'+
  score(game)+'</strong>'+team(h)+'<span class="hzv-game-chevron" aria-hidden="true">›</span></span>'+
  '<span class="hzs-mini-bottom">'+esc(safeDay(day)?shortDate(day):"—")+'</span></button>'+
  star(a,id,"away")+star(h,id,"home")+'</div>';
}
function dateNavigation(){
 const date=$("hzv-day-title");if(date)date.textContent=displayDate(selectedDay);
 const month=$("hzv-visible-month");
 if(month){const selected=noon(selectedDay);month.textContent=MONTH_CAP[selected.getUTCMonth()]+" "+selected.getUTCFullYear();}
 const strip=$("hzs-date-strip");if(strip){
  const names=["Nd","Pn","Wt","Śr","Cz","Pt","Sb"];
  strip.innerHTML=Array.from({length:7},(_,i)=>{
   const day=shiftDay(selectedDay,i-(noon(selectedDay).getUTCDay()+6)%7),d=noon(day);
   const selected=day===selectedDay;
   return '<button type="button" class="hzs-date'+(selected?' selected':'')+'" data-hzs-day="'+day+
     '" aria-label="Pokaż mecze '+esc(day)+'" aria-pressed="'+String(selected)+'"'+(!withinRange(day)?' disabled':'')+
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
  dayButton.setAttribute("aria-label",isToday?"Wybrano dzisiejszy dzień":"Wybrano "+label+". Kliknij, aby wrócić do dzisiaj");
  dayButton.title=isToday?"Dzisiejsze mecze":"Powrót do dzisiejszych meczów";
 }
}
function renderCalendar(){
 const host=$("hzv-calendar-grid");if(!host)return;
 const base=noon(monthView||selectedDay),year=base.getUTCFullYear(),month=base.getUTCMonth();
 $("hzv-month-title").textContent=MONTH_CAP[month]+" "+year;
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
function standingsForm(team){
 const history=teamRecentResults?.teams?.[team];
 const recent=(Array.isArray(history)?history.slice(-5):[]).filter(game=>typeof game?.won==="boolean");
 if(!recent.length)return '<span class="hzv-stand-form" aria-label="Brak potwierdzonej formy L5">—</span>';
 const label="Ostatnie mecze od najstarszego: "+recent.map(game=>game.won?"wygrana":"porażka").join(", ");
 return '<span class="hzv-stand-form" role="img" aria-label="'+label+'">'+recent.map(game=>
  '<span class="hzv-form-result '+(game.won?'is-win':'is-loss')+'" aria-hidden="true">'+(game.won?'W':'P')+'</span>'
 ).join("")+'</span>';
}
function standings(data,conference){
 const host=$(conference==="east"?"hzv-east":"hzv-west");if(!host)return;
 const pool=conference==="east"?EAST:WEST,all=(data?.form_options||[]).filter(row=>pool.has(row.team)&&row.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)&&row.wins+row.losses>0);
 if(!all.length){host.innerHTML='<p>Brak potwierdzonej tabeli sezonu 2026/27.</p>';return;}
 all.sort((a,b)=>b.wins/(b.wins+b.losses)-a.wins/(a.wins+a.losses)||b.wins-a.wins||a.team.localeCompare(b.team));
 const shown=expandedTables.has(conference)?all:all.slice(0,5);
 const head='<div class="hzv-stand-row hzv-stand-head"><span>#</span><span>Drużyna</span><span>W</span><span>P</span><span>%</span><span class="hzv-stand-form" title="Ostatnie pięć finałów sezonu zasadniczego">L5</span></div>';
 const formNotice=teamRecentResults?.stale?' · L5 opóźnione':teamRecentResults?.coverage==="partial"?
  ' · L5 niepełne':teamRecentResults?.coverage==="unavailable"?' · L5 niedostępne':"";
 host.innerHTML=head+shown.map(row=>{
  const pct=(row.wins/(row.wins+row.losses)).toLocaleString("pl-PL",{style:"percent",minimumFractionDigits:1,maximumFractionDigits:1});
  const rank=all.findIndex(club=>club.wins*(row.wins+row.losses)===row.wins*(club.wins+club.losses))+1;
  const name=String(row.name||row.team).replace(/^(?:Los Angeles|New York|Golden State|Oklahoma City|Portland|San Antonio|New Orleans|Minnesota|Philadelphia|Sacramento)\s+/,"");
  const favorite=favorites.has(row.team);
  return '<div class="hzv-stand-row'+(favorite?' is-favorite':'')+'"><span>'+rank+'</span><span class="hzv-stand-team">'+teamMark(row.team)+
   '<b title="'+esc(row.name||row.team)+'">'+esc(name)+'</b>'+
   (favorite?'<span class="hzv-standing-favorite" aria-label="Ulubiona drużyna">★</span>':"")+'</span><span>'+row.wins+'</span><span>'+row.losses+'</span><span>'+pct+'</span>'+standingsForm(row.team)+'</div>';
 }).join("")+'<p class="hzv-standing-foot">Kolejność wg % zwycięstw · ESPN'+(data?.form_stale?' · dane opóźnione':'')+
  (formNotice?'<span class="hzv-stand-form">'+formNotice+'</span>':"")+'</p>';
 document.querySelector('[data-hzv-table="'+conference+'"]')?.setAttribute("aria-expanded",String(expandedTables.has(conference)));
 const control=document.querySelector('[data-hzv-table="'+conference+'"]');
 if(control)control.textContent=expandedTables.has(conference)?"Pokaż mniej ↑":"Zobacz całość ›";
}
function renderBoard(data){
 const host=$("hzs-board");if(!host)return;
 const keepScroll=host.scrollTop;
 const counter=$("hzs-match-count");
 if(!data){host.innerHTML='<div class="hzs-empty">Wczytywanie terminarza NBA…</div>';return;}
 const selected=selectedGames(data);
 if(!selected.known){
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
 const eligible=games.filter(game=>["scheduled","live","final"].includes(scheduleState(game)));
 const hero=gameOfDay(eligible,data)||(!games.length&&!selected.error?
  allKnownGames(data).filter(game=>scheduleState(game)==="scheduled"&&localDay(game.start)>selectedDay&&
   Date.parse(game.start)>=Date.now()).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start))[0]:null);
 $("hzv-hero").innerHTML=heroMarkup(hero,data);
 const alert=selected.error?'<div class="hzs-alert">'+esc(selected.error.slice(0,150))+'</div>':"";
 let filtered=selectedFilter==="all"?games:selectedFilter==="favorites"?games.filter(favGame):games.filter(g=>scheduleState(g)===selectedFilter);
 const query=searchText.trim().toLocaleLowerCase("pl");
 if(query)filtered=filtered.filter(g=>[g.away,g.home,codeLabel(data,g.away),codeLabel(data,g.home)].some(v=>String(v).toLocaleLowerCase("pl").includes(query)));
 if(!filtered.length){
  const empty=selectedFilter==="favorites"?(favorites.size===0?"Oznacz gwiazdką ulubioną drużynę.":"Ulubione drużyny nie grają w wybranym dniu."):"Brak meczów spełniających filtry.";
  host.innerHTML=alert+'<div class="hzs-empty">'+(games.length?empty:'Brak potwierdzonych spotkań NBA '+esc(selectedDay)+'.')+'</div>';return;
 }
 const favs=filtered.filter(favGame),others=filtered.filter(g=>!favGame(g));
 const group=(label,items)=>items.length?'<div class="hzs-section-title"><span class="hzs-section-dot"></span>'+esc(label)+' · '+items.length+(label==="MECZE"?'<small>'+esc(fullHistoryDate(noon(selectedDay)))+'</small>':"")+'</div><div class="hzs-rows">'+items.map(g=>card(g,data)).join("")+'</div>':"";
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
 selectedDay=day;selectedFilter="all";selectedGameId="";renderedGameId="";requestedDetailsId="";requestedDay="";searchText="";listReturn=null;
 saveOpenGame(null);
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
 if(!Number.isInteger(game.away_score)||!Number.isInteger(game.home_score))return esc(score(game));
 const won=gameCenterWinner(game);
 return ["away","home"].map(side=>'<span data-hzv-score-team="'+esc(game[side])+'" class="hzv-score-value '+
  gameCenterTone(game[side],selected)+(won?(won===side?' is-winner':' is-loser'):'')+'">'+game[side+"_score"]+'</span>')
  .join('<span class="hzv-score-separator">'+separator+'</span>');
}
function quarterTable(quarters,game,won){
 if(!quarters.length)return "";
 const columnCount=quarters.length;
 const label=q=>'<span>'+esc(q.period)+'</span>';
 const team=side=>{
  const opposite=side==="away"?"home":"away";
  const tone=gameCenterTone(game[side],game);
  const values=quarters.map(q=>{
   const isLeader=q[side]>q[opposite];
   return '<span class="hzv-quarter-value '+tone+(isLeader?' is-leading':'')+'"'+
    (isLeader?' aria-label="'+q[side]+' pkt · wygrana '+esc(q.period)+'"':'')+'>'+q[side]+'</span>';
  }).join("");
  return '<div class="hzv-quarter-row" data-hzv-quarter-team="'+esc(game[side])+'"><strong>'+esc(game[side])+'</strong>'+values+
   '<span class="hzv-quarter-total '+tone+(won?(won===side?' is-winner':' is-loser'):'')+'">'+
   quarters.reduce((sum,q)=>sum+q[side],0)+'</span></div>';
 };
 return '<div class="hzv-quarter-table" style="--quarter-count:'+columnCount+'"><h3>Przebieg meczu · kwarty</h3>'+
  '<div class="hzv-quarter-row hzv-quarter-head"><span aria-label="Drużyna">Zesp.</span>'+
  quarters.map(label).join("")+'<span>Suma</span></div>'+team("away")+team("home")+'</div>';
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
function quarterLeadGraph(quarters,away,home){
 let lead=0;
 const values=quarters.map(q=>lead+=q.home-q.away);
 const limit=Math.max(5,Math.ceil(Math.max(...values.map(Math.abs))/5)*5);
 const x=index=>32+284*(index+1)/quarters.length;
 const y=value=>56-44*value/limit;
 const color=value=>value>0?"#df83ff":value<0?"#20e9f4":"#b1c7df";
 const points=values.map((value,index)=>{
  const position=x(index),vertical=y(value);
  return '<circle class="hzv-lead-point" data-hzv-lead="'+value+'" cx="'+position+'" cy="'+vertical+
   '" r="4" fill="'+color(value)+'"><title>'+esc(quarters[index].period)+': '+(value>0?"+":"")+value+'</title></circle>'+
   '<text x="'+position+'" y="117" text-anchor="middle" fill="#c0d7ed" font-size="10">'+esc(quarters[index].period)+'</text>';
 }).join("");
 const path="M"+values.map((value,index)=>x(index)+","+y(value)).join(" L");
 return '<svg viewBox="0 0 343 126" role="img" aria-label="Przewaga gospodarzy nad gośćmi na koniec kwart">'+
  '<defs><linearGradient id="hzv-lead-colors" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="112">'+
  '<stop offset="0.5" stop-color="#df83ff"/><stop offset="0.5" stop-color="#20e9f4"/></linearGradient></defs>'+
  '<path d="M32 12H316 M32 56H316 M32 100H316" stroke="#39566f" fill="none"/>'+
  '<text x="26" y="15" text-anchor="end" fill="#c0d7ed" font-size="9">+'+limit+'</text>'+
  '<text x="26" y="59" text-anchor="end" fill="#c0d7ed" font-size="9">0</text>'+
  '<text x="26" y="103" text-anchor="end" fill="#c0d7ed" font-size="9">−'+limit+'</text>'+
  '<path d="'+path+'" stroke="'+(values.every(value=>value===0)?"#b1c7df":"url(#hzv-lead-colors)")+'" stroke-width="2.5" fill="none"/>'+
  points+'</svg><small class="hzv-quarter-legend">Na koniec kwart · + '+esc(home)+' · − '+esc(away)+'</small>';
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
function matchingPacket(packet,game){
 return packet?.id===String(game.id)&&packet?.day===selectedDay?packet:null;
}
function verifiedDetails(packet,game){
 const details=matchingPacket(packet,game)?.data;
 return details?.source==="ESPN"&&details.id===String(game.id)&&
  details.away===game.away&&details.home===game.home?details:null;
}
function historyMarkup(data,game,view=historyTab){
 const details=verifiedDetails(lastDetails,game);
 const history=details?.history;
 const official=history&&Array.isArray(history.h2h)&&history.recent;
 const before=Date.parse(game.start);
 const verifiedGames=(games,includesTeams,limit)=>{
  const seen=new Set();
  return games.filter(g=>g?.state==="final"&&g.id&&String(g.id)!==String(game.id)&&
   Date.parse(g.start)<before&&includesTeams(g)&&gameCenterWinner(g))
   .sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)).filter(g=>{
    const id=String(g.id);
    if(seen.has(id))return false;
    seen.add(id);
    return true;
   }).slice(0,limit);
 };
 const renderRows=(games,team)=>'<div class="hzv-history-list">'+games.map(g=>{
  const won=gameCenterWinner(g);
  const outcome=team&&won?g[won]===team?"Z":"P":"";
  const participant=side=>'<span data-hzv-team="'+esc(g[side])+'" class="hzv-history-participant '+
   gameCenterTone(g[side],game)+(won?(won===side?' is-winner':' is-loser'):'')+'"'+
   (won===side?' aria-label="'+esc(g[side])+' — zwycięzca"':'')+'>'+teamMark(g[side])+'<b>'+esc(g[side])+'</b></span>';
  return '<div class="hzv-history-row" data-hzv-winner="'+esc(won?g[won]:"")+'">'+
   '<time class="hzv-history-date" datetime="'+esc(localDay(g.start))+'">'+
    '<svg class="hzv-calendar-icon" viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M5 1v4m6-4v4M2 7h12M5 10h1m3 0h1m-5 2h1"/></svg>'+
    '<span>'+esc(fullHistoryDate(g.start))+'</span></time>'+
   '<span class="hzv-history-matchup">'+participant("away")+'<span class="hzv-history-versus">–</span>'+participant("home")+'</span>'+
   '<strong class="hzv-history-score">'+gameCenterScore(g,game," : ")+'</strong>'+
   (outcome?'<span class="hzv-history-outcome" data-hzv-outcome="'+outcome+
    '" aria-label="'+(outcome==="Z"?"Zwycięstwo":"Porażka")+' '+esc(team)+'">'+outcome+'</span>':"")+'</div>';
 }).join("")+'</div>';
 if(official){
  const coverage=Array.isArray(history.coverage)?history.coverage:[];
  if(view==="h2h"){
   const games=verifiedGames(history.h2h,g=>
    (g.away===game.away&&g.home===game.home)||(g.away===game.home&&g.home===game.away),6);
   if(games.length){
    const teams=[game.away,game.home];
    const summarize=team=>games.reduce((sample,g)=>{
     const side=g.away===team?"away":"home";
     sample.points+=g[side+"_score"];
     sample.wins+=Number(gameCenterWinner(g)===side);
     return sample;
    },{points:0,wins:0});
    const [away,home]=teams.map(summarize);
    const average=points=>(points/games.length).toLocaleString("pl-PL",{maximumFractionDigits:1});
    const summary=game.state!=="scheduled"?
     '<div class="hzv-h2h-sample"><strong>'+esc(game.away)+' '+away.wins+'–'+home.wins+' '+esc(game.home)+
     '</strong><small>Bilans zweryfikowanych spotkań · n='+games.length+'</small>'+
     '<small>Śr. pkt · '+esc(game.away)+' '+average(away.points)+' · '+esc(game.home)+' '+average(home.points)+'</small></div>':"";
    return summary+renderRows(games);
   }
   return '<div class="hzv-history-empty">'+(history.error?esc(history.error):
    'Brak potwierdzonych wcześniejszych spotkań tych drużyn w pobranych sezonach ESPN.')+
    (coverage.length?'<small class="hzv-history-coverage"> Zweryfikowano '+esc([...new Set(coverage.map(x=>x.season-1+"/"+String(x.season).slice(-2)))].join(", "))+'.</small>':'')+'</div>';
  }
  const recent=history.recent||{};
  const stale=Array.isArray(history.recent_stale)?history.recent_stale:[];
  const teams=[game.away,game.home];
  const panels=teams.map(team=>{
   const games=verifiedGames(Array.isArray(recent[team])?recent[team]:[],g=>g.away===team||g.home===team,5);
   return '<div class="hzv-history-team"><h3>'+teamMark(team)+esc(team)+' · ostatnie mecze'+
    ' <small>'+games.length+'/5'+(stale.includes(team)?' · dane opóźnione':'')+'</small></h3>'+
    (games.length?renderRows(games,team):'<p class="hzv-history-empty">Brak potwierdzonych spotkań.</p>')+'</div>';
  });
  if(panels.some(panel=>panel.includes("hzv-history-row")))return panels.join("");
  return '<p class="hzv-history-empty">'+esc(history.error||"Brak potwierdzonych poprzednich meczów w pobranej historii ESPN.")+'</p>';
 }
 // Before the on-demand history arrives, never present a short cached
 // scoreboard selection as though it were complete historical coverage.
 if(matchingPacket(lastDetails,game)){
  return '<p class="hzv-history-empty">Historia ESPN jest chwilowo niedostępna.'+
   (game.state==="scheduled"?' <button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">Ponów pobieranie historii</button>':"")+'</p>';
 }
 return '<p class="hzv-history-empty">'+(game.state==="scheduled"?
  'Pobieranie Head to Head i ostatnich meczów z ESPN…':
  'Pobieranie historii bezpośrednich spotkań i ostatnich meczów z ESPN…')+'</p>';
}
/* Verified ESPN data only. For turnovers and fouls fewer is favorable. */
function teamComparisonMarkup(metrics,data,away,home,game){
 const team=(code,side)=>'<div class="hzv-compare-team hzv-compare-'+side+'">'+
  teamMark(code)+'<span><strong>'+esc(code)+'</strong><small>'+esc(codeLabel(data,code))+'</small></span></div>';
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
 const label=isFinal(game)?"Wynik końcowy":"Aktualny wynik";
 return '<div class="hzv-xfactor-final" role="img" aria-label="'+esc(label+" "+game.away+" "+a+", "+game.home+" "+h)+'">'+
  '<p>Przebieg kwartowy niedostępny. '+label+':</p>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.away)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-away" style="width:'+(100*a/max).toFixed(1)+'%"></i></div><strong>'+a+'</strong></div>'+
  '<div class="hzv-xfactor-final-row"><b>'+esc(game.home)+'</b><div class="hzv-xfactor-final-track"><i class="hzv-xfactor-final-home" style="width:'+(100*h/max).toFixed(1)+'%"></i></div><strong>'+h+'</strong></div>'+
 '</div>';
}
function pregameMarkup(data,game){
 const away=String(game.away||""),home=String(game.home||"");
 const state=scheduleState(game);
 const upcoming=state==="scheduled";
 const status='<section class="hzv-game-card hzv-game-summary hzv-pregame-summary">'+
  '<div class="hzv-game-ribbon">✦ '+(upcoming?'NADCHODZĄCY MECZ NBA':esc(badge(game)))+' ✦</div>'+
  '<div class="hzv-pregame-teams">'+
   '<div>'+teamMark(away)+'<strong>'+esc(away)+'</strong></div>'+
   '<span>VS</span>'+
   '<div>'+teamMark(home)+'<strong>'+esc(home)+'</strong></div></div>'+
  '<p class="hzv-pregame-time">◷ '+esc(fullHistoryDate(game.start))+' · '+esc(localTime(game.start))+'</p>'+
  '<div class="hzv-pregame-notice"><span aria-hidden="true">◷</span>'+
   (upcoming?'<h2>Mecz jeszcze się nie rozpoczął</h2>'+
    '<p>Statystyki drużyn, X-Factor i przebieg punktacji będą dostępne po meczu.</p>':
    '<h2>'+esc(state==="postponed"?"Mecz przełożony":"Mecz odwołany")+'</h2><p>Termin podany przed zmianą statusu.</p>')+'</div></section>';
 const right='<section class="hzv-game-card hzv-gc-history hzv-pregame-history">'+
  '<h2 class="hzv-pregame-history-title">Historia drużyn</h2>'+
  '<div class="hzv-history-tabs" role="group" aria-label="Historia spotkań">'+
   '<button type="button" data-hzv-history="h2h" class="'+(historyTab==="h2h"?"selected":"")+'">Head to Head</button>'+
   '<button type="button" data-hzv-history="recent" class="'+(historyTab==="recent"?"selected":"")+'">Ostatnie mecze</button></div>'+
  '<div id="hzv-history-results">'+historyMarkup(data,game)+'</div></section>';
 return status+right;
}
function gameLeadersMarkup(game,details){
 const final=isFinal(game);
 const verified=final&&details?.source==="ESPN"&&String(details.id)===String(game.id)
  ?details.leaders_by_market:null;
 const categories=[["PTS","Punkty"],["REB","Zbiórki"],["AST","Asysty"]];
 const teams=["away","home"].map(side=>{
  const team=game[side];
  const rows=categories.map(([market,label])=>{
   const group=verified?.[side]?.[market];
   const players=group?.status==="verified"&&Array.isArray(group.players)?group.players:[];
   const ids=players.map(p=>String(p?.athlete_id??""));
   const hasLeaders=players.length>0&&new Set(ids).size===players.length&&players.every((p,index)=>
    /^[1-9][0-9]{0,14}$/.test(ids[index])&&p.team===team&&typeof p.name==="string"&&p.name.trim()&&
    Number.isInteger(p.value)&&p.value>=0&&p.value===players[0].value);
   return '<div class="hzv-leader-market" data-hzv-leader-market="'+market+'">'+
    '<h4>'+label+(hasLeaders&&players.length>1?' <small>ex aequo</small>':'')+'</h4>'+
    (hasLeaders?'<ul>'+players.map(p=>
     '<li data-hzv-leader-id="'+esc(p.athlete_id)+'"><span class="hzv-leader-initials" aria-hidden="true">'+
     esc(initials(p.name))+'</span><span class="hzv-leader-name">'+esc(p.name)+'</span><strong>'+
     p.value+'</strong></li>').join("")+'</ul>':
     '<span class="hzv-leader-empty" aria-label="Brak potwierdzonych danych">—</span>')+'</div>';
  }).join("");
  return '<article class="hzv-leader-side hzv-leader-'+side+'" data-hzv-leader-team="'+esc(team)+'">'+
   '<h3>'+esc(team)+'</h3>'+rows+'</article>';
 }).join("");
 const status=!final?"Zestawienie dostępne po potwierdzonym finale.":
  verified?"ESPN · zestawienie zweryfikowane dla każdej dostępnej statystyki.":
  "Brak potwierdzonego zestawienia dla tego meczu.";
 return '<section class="hzv-game-card hzv-game-leaders" aria-label="Liderzy spotkania">'+
  '<h2>Liderzy spotkania</h2><div class="hzv-game-leader-teams">'+teams+
  '</div><p class="hzv-game-leaders-source">'+status+'</p></section>';
}
function detailsMarkup(data,game,packet){
 if(!["live","final"].includes(scheduleState(game)))return pregameMarkup(data,game);
 const away=String(game.away||""),home=String(game.home||"");
 const statsAway=verified(data,away),statsHome=verified(data,home);
 const packetForGame=matchingPacket(packet,game);
 const details=verifiedDetails(packetForGame,game);
 const loading=!packetForGame;
 const reportedQuarters=Array.isArray(details?.quarters)?details.quarters.filter(q=>Number.isInteger(q?.away)&&q.away>=0&&Number.isInteger(q.home)&&q.home>=0):[];
 // Never label a partial/corrected final-game series as its official total.
 // The established final-score fallback remains available without inventing Q3/Q4.
 const quarters=isFinal(game)&&reportedQuarters.length>=4&&reportedQuarters.every((q,index)=>
  q.period===(index<4?"Q"+(index+1):"OT"+(index-3)))&&["away","home"].every(side=>
  reportedQuarters.reduce((sum,q)=>sum+q[side],0)===game[side+"_score"])?reportedQuarters:[];
 const metrics=Array.isArray(details?.team_stats)?details.team_stats:[];
 const leaderRows=["away","home"].flatMap(side=>
  (Array.isArray(details?.leaders?.[side])?details.leaders[side]:[])
   .filter(p=>typeof p?.name==="string"&&p.name.trim()&&[p.pts,p.reb,p.ast].every(value=>Number.isInteger(value)&&value>=0))
   .map(p=>({...p,team:game[side]})));
 leaderRows.sort((a,b)=>b.pts-a.pts||b.reb-a.reb);
 const leader=leaderRows[0]||null;
 const won=gameCenterWinner(game);
 const teamClass=side=>"hzv-gc-team "+gameCenterTone(game[side],game)+(won?(won===side?" is-winner":" is-loser"):"");
 const winnerBadge=side=>won===side?'<span class="hzv-winner-badge"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 3h8v5a4 4 0 0 1-8 0V3Zm0 1H3v2a4 4 0 0 0 4 4m7-6h3v2a4 4 0 0 1-4 4M10 12v4m-4 1h8"/></svg>ZWYCIĘZCA</span>':"";
 let periodChange="Kluczowe momenty wymagają potwierdzonych danych play-by-play.";
 if(quarters.length>=2){
  let prevDiff=0,maxChange=0,changedPeriod=quarters[0].period;
  let a=0,h=0;for(const q of quarters){a+=q.away;h+=q.home;const diff=h-a;const swing=Math.abs(diff-prevDiff);
   if(swing>maxChange){maxChange=swing;changedPeriod=q.period;}prevDiff=diff;}
  periodChange="Największa zmiana różnicy punktów między końcami kwart: "+maxChange+" pkt ("+changedPeriod+").";
 }
 const summary='<section class="hzv-game-card hzv-game-summary">'+
 '<div class="hzv-gc-score-area"><div class="hzv-game-ribbon">✦ MECZ NBA ✦</div>'+
 '<div class="hzv-game-scoreboard"><div data-hzv-team="'+esc(away)+'" class="'+teamClass("away")+'">'+winnerBadge("away")+teamMark(away)+
 '<strong>'+esc(away)+'</strong><small>'+esc(codeLabel(data,away))+'</small><span>'+esc(statsAway?statsAway.wins+"–"+statsAway.losses:"—")+' W–L</span></div>'+
 '<div class="hzv-gc-score"><strong>'+gameCenterScore(game,game," – ")+'</strong><em>'+esc(badge(game))+'</em></div>'+
 '<div data-hzv-team="'+esc(home)+'" class="'+teamClass("home")+'">'+winnerBadge("home")+teamMark(home)+
 '<strong>'+esc(home)+'</strong><small>'+esc(codeLabel(data,home))+'</small><span>'+esc(statsHome?statsHome.wins+"–"+statsHome.losses:"—")+' W–L</span></div></div></div>'+
 quarterTable(quarters,game,won)+
 '<div class="hzv-game-meta"><span>◷ '+esc("Czas "+localTime(game.start))+'</span>'+
 '<span>▦ '+esc(fullHistoryDate(game.start))+'</span>'+
 (details?.arena?'<span>⌖ '+esc(details.arena)+'</span>':'')+'</div></section>';
 const stats='<section class="hzv-game-card hzv-gc-stats">'+
 (metrics.length?teamComparisonMarkup(metrics,data,away,home,game):'<div class="hzv-history-empty">'+(game.state==="scheduled"?"Spotkanie jeszcze się nie rozpoczęło — statystyki będą dostępne po ich publikacji przez ESPN.":packetForGame?.error?esc(packetForGame.error):loading?"Pobieranie zweryfikowanego box score ESPN…":"Brak potwierdzonych statystyk drużyn.")+
 (packetForGame?.error?'<div><button type="button" class="hzv-retry-button" data-hzv-retry-game="'+esc(game.id)+'">Ponów pobieranie statystyk</button></div>':"")+'</div>')+
 '<p class="hzv-game-source">Źródło: ESPN · statystyki historyczne, bez symulacji i prognoz'+(details?.stale?' · dane opóźnione':'')+'</p>'+
 '</section>';
 const xfactor='<section class="hzv-game-card hzv-gc-xfactor">'+
 '<h2 class="hzv-xfactor-title"><span>ϟ</span> X-FACTOR MECZU</h2>'+
 '<div class="hzv-xfactor-body"><div class="hzv-xfactor-player">'+
 (leader?'<span class="hzv-xfactor-avatar '+gameCenterTone(leader.team,game)+'" aria-hidden="true">'+esc(initials(leader.name))+'</span>'+
  '<strong>'+esc(leader.name)+'</strong><small>'+esc(leader.team)+' · lider punktowy</small>'+
  '<small>'+leader.pts+' PTS · '+leader.reb+' REB · '+leader.ast+' AST</small>':
  '<p class="hzv-history-empty">Brak potwierdzonego lidera punktowego.</p>')+
 '</div><div class="hzv-gc-callout"><b><span aria-hidden="true">★</span> KLUCZOWY MOMENT</b><span>'+esc(periodChange)+'</span></div>'+
 '</div></section>';
 const chart='<section class="hzv-game-card hzv-gc-chart"><div class="hzv-game-chart-head"><h2>Przebieg meczu</h2>'+
 (quarters.length?'<div class="hzv-history-tabs" role="group" aria-label="Przebieg meczu">'+
 [["score","Punktacja"],["lead","Przewaga"]].map(([mode,label])=>
  '<button type="button" data-hzv-chart-mode="'+mode+'" aria-pressed="'+(mode===chartMode)+'" class="'+
  (mode===chartMode?"selected":"")+'">'+label+'</button>').join("")+'</div>':'')+'</div>'+
 '<div class="hzv-xfactor-chart">'+
 (quarters.length?(chartMode==="lead"?quarterLeadGraph(quarters,away,home):quarterGraph(quarters,away,home)):scoreFallbackGraph(game))+
 '</div></section>';
 const history='<section class="hzv-game-card hzv-gc-history" data-hzv-history-panel="h2h"><h2>Head to Head</h2>'+
 historyMarkup(data,game,"h2h")+'</section>'+
 '<section class="hzv-game-card hzv-gc-history" data-hzv-history-panel="recent"><h2>Ostatnie mecze</h2>'+
 '<div class="hzv-recent-teams">'+historyMarkup(data,game,"recent")+'</div></section>';
 return '<div class="hzv-gc-top">'+summary+xfactor+'</div>'+
 '<div class="hzv-gc-middle">'+chart+stats+gameLeadersMarkup(game,details)+'</div>'+
 '<div class="hzv-gc-bottom">'+history+'</div>';
}
function renderGamePage(){
 const pane=$("schedule-pane"),page=$("hzv-game-page"),content=$("hzv-game-content");
 if(!pane||!page||!content)return;
 const game=selectedGameId&&lastData?gameFromSelected(lastData):null;
 const active=Boolean(game);
 pane.classList.toggle("hzv-show-game",active);page.hidden=!active;
 content.classList.toggle("hzv-game-content-v12",active&&["live","final"].includes(scheduleState(game)));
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
function render(data,packet,recentResults){
 lastData=data;lastDetails=packet||null;teamRecentResults=recentResults||null;
 if(!selectedDay)selectedDay=safeDay(data?.calendar_today)?data.calendar_today:today();
 dateNavigation();syncFilters();standings(data,"east");standings(data,"west");
 if(selectedGameId)renderGamePage();else{
  const pane=$("schedule-pane");pane?.classList.remove("hzv-show-game");
  if($("hzv-game-page"))$("hzv-game-page").hidden=true;
 }
 renderBoard(data);
}
function openGame(id, fromHero, day=selectedDay){
 if(!lastData||!withinRange(day))return;
 const game=selectedGames(lastData,day).games.find(g=>String(g.id||"")===id);
 if(!game)return;
 listReturn={
  fromHero,day:selectedDay,board:$("hzs-board")?.scrollTop||0,list:$("hzv-list-view")?.scrollTop||0,work:$("work")?.scrollTop||0,
  page:document.scrollingElement?.scrollTop||0,body:document.body.scrollTop
 };
 selectedDay=day;selectedGameId=id;historyTab="h2h";chartMode="score";toggleCalendar(false);
 saveOpenGame({id,day:selectedDay,filter:selectedFilter,query:searchText,listReturn});
 if(!lastDetails||lastDetails.id!==id||lastDetails.day!==selectedDay){
  if(requestedDetailsId!==id){requestedDetailsId=id;callback?.gameDetails?.({game_id:id,date:selectedDay});}
 }
 renderGamePage();
 $("hzv-game-page").scrollTop=0;
 $("hzv-game-back")?.focus({preventScroll:true});
}
function closeGame(){
 const id=selectedGameId,position=listReturn;
 selectedGameId="";requestedDetailsId="";renderedGameId="";listReturn=null;
 saveOpenGame(null);
 $("schedule-pane")?.classList.remove("hzv-show-game");
 $("hzv-game-page").hidden=true;
 if(position?.day&&withinRange(position.day))selectedDay=position.day;
 dateNavigation();
 renderBoard(lastData);
 const board=$("hzs-board"),hero=$("hzv-featured-button");
 const card=[...board.querySelectorAll("[data-hzs-game]")].find(item=>item.dataset.hzsGame===id);
 const opener=position?.fromHero?(hero?.dataset.hzsGame===id?hero:card):card;
 if(Number.isFinite(position?.board))board.scrollTop=position.board;
 if(Number.isFinite(position?.list))$("hzv-list-view").scrollTop=position.list;
 if(Number.isFinite(position?.work))$("work").scrollTop=position.work;
 if(Number.isFinite(position?.page))document.scrollingElement.scrollTop=position.page;
 if(Number.isFinite(position?.body))document.body.scrollTop=position.body;
 if(opener)opener.focus({preventScroll:true});
 else (hero||$("hzv-search"))?.focus();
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
  const button=event.target.closest("[data-hzs-game]");if(button)openGame(button.dataset.hzsGame,false);
 });
 $("hzv-hero")?.addEventListener("click",event=>{
  const btn=event.target.closest("[data-hzs-game]");
  if(!btn)return;
  openGame(btn.dataset.hzsGame,true,btn.dataset.hzsHeroDay||selectedDay);
 });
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
  const chartButton=event.target.closest("[data-hzv-chart-mode]");
  if(chartButton){
   const mode=chartButton.dataset.hzvChartMode;
   if(["score","lead"].includes(mode)&&mode!==chartMode){
    chartMode=mode;renderGamePage();
    $("hzv-game-content").querySelector('[data-hzv-chart-mode="'+mode+'"]')?.focus({preventScroll:true});
   }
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
window.HoopzaroSchedule={
 init,render,
 hasRestorableGame:()=>Boolean(readOpenGame()),
 dismissOnNavigation:()=>{selectedGameId="";requestedDetailsId="";renderedGameId="";listReturn=null;saveOpenGame(null);}
};
})();
