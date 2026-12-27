/* BestBets Centrum: real ESPN/NBA schedule only, no simulated fixtures or probabilities.
   This module is isolated from the approved Player Props rendering and sizing. */
(function(){
"use strict";
let api=null,homeData=null,selectedDay="",pendingDay="";
let preferences={language:"pl",locale:"pl-PL"};
const desktop=()=>typeof window.matchMedia==="function"&&!window.matchMedia("(max-width:767px), (max-width:1200px) and (max-height:500px) and (orientation:landscape)").matches;
const dc=(pl,en)=>preferences.language==="en"?en:pl;
let desktopFormPacket=null,injuryTeam="",injuryTone="";
const centreTimeZone="Europe/Warsaw";
const icon=(name,classes="")=>'<svg class="hz-ui-icon '+classes+'" aria-hidden="true"><use href="#hz-icon-'+name+'"/></svg>';
function teamRecord(code){
 const row=homeData?.form_options?.find(t=>t.team===code);
 return row?.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)?row.wins+"–"+row.losses:"—";
}
function desktopTeam(code,winner,size="row"){
 return '<span class="bc-gteam'+(winner?' bc-winner':'')+'">'+window.HoopzaroTeamLogo.render(code,size)+
 '<span class="bc-team-label"><b>'+escapeHtml(code||"NBA")+'</b><small class="bc-desktop-only bc-desktop-record">'+escapeHtml(teamRecord(code))+'</small></span></span>';
}
function centreDate(day){
 return window.HoopzaroCentreDesktop.displayDate(day,preferences.language);
}
function desktopHeader(data,now){
 const el=$("bc-desktop-summary");if(!el)return;
 const helper=window.HoopzaroCentreDesktop;
 const today=helper.dayValid(data?.calendar_today)?data.calendar_today:dayFromTimestamp(new Date().toISOString());
 const day=helper.dayValid(selectedDay)?selectedDay:today;
 const verified=helper.complete(data,day),rows=verified?helper.games(data,day):[];
 const dayLabel=preferences.language==="pl"?centreDate(day):new Intl.DateTimeFormat(preferences.locale,{weekday:"short",day:"numeric",month:"short",year:"numeric",timeZone:"UTC"})
  .format(new Date(day+"T12:00:00Z"));
 const timestamp=String(data?.fetched_at||data?.as_of||"");
 const stamp=timestamp.startsWith(day+" ")?timestamp.slice(day.length+1):timestamp;
 const kpis=[
  ["simulations",rows.length,day===today?dc("Mecze dzisiaj","Games today"):dc("Mecze dnia","Games on this date")],
  ["clock",helper.countStatus(rows.filter(g=>Date.parse(g.start)>now),"scheduled"),dc("Nadchodzące","Upcoming")],
  ["confirmed",helper.countStatus(rows,"final"),dc("Zakończone","Final")]
 ];
 el.innerHTML='<span class="bc-desktop-updated">'+icon("games")+'<span><strong>'+escapeHtml(dayLabel)+'</strong><span>'+
 escapeHtml(data?.stale?dc("Dane opóźnione","Delayed data"):data?.error?dc("Dane niedostępne","Data unavailable"):dc("Aktualizacja","Updated")+(stamp?": "+stamp:""))+'</span></span></span>'+
 kpis.map(([symbol,count,label])=>'<span class="bc-desktop-kpi">'+icon(symbol)+'<span><b>'+
  (verified?count:"—")+'</b>'+label+'</span></span>').join("");
}
function renderDesktopAnalysis(selection){
 const el=$("bc-desktop-analysis");if(!el)return;
 const {state,game,next}=selection;
 const fixture=game||next;
 const message=state==="finished"?dc("Wszystkie spotkania z tej daty zostały zakończone.","All games on this date have finished."):
  state==="empty"?dc("Brak zaplanowanych spotkań w tym dniu.","No games scheduled on this date."):
  state==="live"?dc("Brak spotkań przed rozpoczęciem. Model nie jest aktualizowany na żywo.","No pregame fixtures. The model is not updated live."):
  dc("Brak potwierdzonego meczu przed rozpoczęciem.","No verified pregame fixture.");
 const head='<div class="bc-analysis-head"><h3>'+icon("target","hz-panel-icon")+' '+
   dc("Spotkanie do analizy","Game to analyze")+'</h3>'+
   (next?'<button type="button" class="bc-analysis-state bc-desktop-button" data-centre-next-fixture title="'+
    escapeHtml(message+" "+dc("Pokaż datę tego meczu w terminarzu dnia.","Show this fixture’s date in the daily schedule."))+
    '">'+dc("Najbliższy mecz","Next available")+'</button>':"")+'</div>';
 if(fixture){
  const date=preferences.language==="pl"?centreDate(fixture.day):new Intl.DateTimeFormat(preferences.locale,{weekday:"short",day:"2-digit",month:"2-digit",year:"numeric",timeZone:"UTC"})
   .format(new Date(fixture.day+"T12:00:00Z"));
  el.innerHTML=head+(next?'<span class="bc-screenreader-only">'+message+'</span>':"")+
   '<div class="bc-desktop-analysis-line">'+desktopTeam(fixture.away,false,"feature")+'<strong>VS</strong>'+desktopTeam(fixture.home,false,"feature")+'</div>'+
   '<div class="bc-desktop-analysis-note">'+icon("games","bc-analysis-date-icon")+escapeHtml(date+"  •  "+localTime(fixture.start,true))+'</div>'+
   '<button type="button" class="bc-desktop-button bc-analysis-action hz-neon-cta" '+(next?"data-centre-analysis-next":"data-centre-analysis")+' data-fixture-id="'+escapeHtml(String(fixture.id))+'">'+
   dc("Przejdź do analizy spotkania","Open game analysis")+' <span aria-hidden="true">›</span></button>';
  return;
 }
 el.innerHTML=head+'<div class="bc-desktop-analysis-note bc-analysis-empty" role="status">'+message+'</div>'+
  '<button type="button" class="bc-desktop-button bc-analysis-action hz-neon-cta" data-centre-choose-date>'+dc("Wybierz inną datę","Choose a date")+'</button>';
}
function desktopFormMarkup(team){
 if(!window.HoopzaroCentreDesktop)return "";
 const form=window.HoopzaroCentreDesktop.recentForm(desktopFormPacket,team);
 if(!form)return '<span class="bc-desktop-only bc-desktop-form">'+dc("L5: brak danych","L5: unavailable")+'</span>';
 const number=v=>new Intl.NumberFormat(preferences.locale,{minimumFractionDigits:1,maximumFractionDigits:1}).format(v);
 const sample=dc("Próba ","Sample ")+form.n+"/5";
 const qualifier=form.stale?sample+" · "+dc("opóźnione","delayed"):form.partial?sample+" · "+dc("częściowa","partial"):"";
 const detail=sample+" · "+dc("Śr. pkt / strac.: ","Avg for / against: ")+number(form.points)+" / "+number(form.allowed)+
  " · "+dc("Seria: ","Streak: ")+form.streak;
 return '<span class="bc-desktop-only bc-desktop-form" title="'+escapeHtml(detail)+'"><span class="bc-desktop-form-outcomes">'+form.outcomes.map(v=>
 '<b class="'+(v==="L"?"loss":"")+'">'+v+'</b>').join("")+'</span>'+
 (qualifier?'<small>'+escapeHtml(qualifier)+'</small>':"")+
 '<small class="bc-desktop-form-caption" aria-label="'+escapeHtml(detail)+'">'+
 escapeHtml(number(form.points)+" / "+number(form.allowed)+" · "+form.streak)+'</small></span>';
}
function updateDesktopForm(packet){
 if(JSON.stringify(packet||null)===JSON.stringify(desktopFormPacket||null))return;
 desktopFormPacket=packet||null;if(homeData)renderForm(homeData);
}
function initDesktop(){
 const centre=$("bestbets-centre"),hero=centre?.querySelector(".bc-hero");
 if(!window.HoopzaroCentreDesktop||!hero||!centre.querySelector(".bc-calendar-nav")||!centre.querySelector(".bc-injury-panel .bc-small-head"))return;
 const summary=document.createElement("div");summary.id="bc-desktop-summary";summary.className="bc-desktop-only bc-desktop-summary";hero.insertBefore(summary,hero.querySelector(".bc-hero-art"));
 const nav=centre.querySelector(".bc-calendar-nav"),label=$("bc-selected-day");
 const picker=document.createElement("input");picker.id="bc-desktop-date";picker.type="date";picker.className="bc-desktop-only bc-desktop-date";nav.insertBefore(picker,label);
 const updatePickedDay=()=>selectCentreDay(picker.value);
 picker.addEventListener("input",updatePickedDay);
 picker.addEventListener("change",updatePickedDay);
 const calendar=document.createElement("button");
 calendar.type="button";calendar.className="bc-desktop-only bc-date-open";
 calendar.dataset.centreOpenDate="";calendar.setAttribute("aria-label",dc("Otwórz kalendarz","Open calendar"));
 calendar.innerHTML=icon("games");nav.insertBefore(calendar,label);
 const today=document.createElement("button");today.type="button";today.className="bc-desktop-only bc-desktop-button";today.dataset.centreToday="";centre.querySelector(".bc-calendar-tools").appendChild(today);
 const filters=document.createElement("span");filters.className="bc-desktop-only bc-desktop-injury-filters";filters.innerHTML='<select id="bc-desktop-injury-team" class="bc-desktop-filter"></select><select id="bc-desktop-injury-tone" class="bc-desktop-filter"></select>';
 centre.querySelector(".bc-injury-panel .bc-small-head").appendChild(filters);
 filters.addEventListener("change",()=>{injuryTeam=$("bc-desktop-injury-team").value;injuryTone=$("bc-desktop-injury-tone").value;renderInjuryWatch(homeData);});
 const analysisPanel=centre.querySelector(".bc-lock-preview");
 const analysis=document.createElement("div");analysis.className="bc-desktop-only bc-desktop-analysis";analysis.id="bc-desktop-analysis";analysisPanel.appendChild(analysis);
 const mobilePosition=document.createComment("Original mobile analysis panel position");
 analysisPanel.before(mobilePosition);
 const placeAnalysis=()=>{
  const anchor=desktop()?centre.querySelector(".bc-schedule"):mobilePosition;
  if(anchor.nextSibling!==analysisPanel)anchor.after(analysisPanel);
 };
 placeAnalysis();
 const ticker=$("bc-ticker-games");
 ticker.addEventListener("scroll",updateTickerControls,{passive:true});
 if(typeof ResizeObserver==="function")new ResizeObserver(updateTickerControls).observe(ticker);
 // All desktop enhancements are reversible on viewport changes. The old
 // mobile layout and date fallback remain untouched.
 const mq=window.matchMedia("(max-width:767px), (max-width:1200px) and (max-height:500px) and (orientation:landscape)");
 mq.addEventListener?.("change",()=>{
  placeAnalysis();
  if(homeData){renderGames(homeData);renderInjuryWatch(homeData);renderForm(homeData);}
 });
}
function renderDesktopFilters(rows){
 const team=$("bc-desktop-injury-team"),tone=$("bc-desktop-injury-tone");
 if(!team||!tone)return;
 const codes=[...new Set(rows.map(p=>p.team).filter(t=>/^[A-Z]{3}$/.test(t||"")))].sort();
 if(!codes.includes(injuryTeam))injuryTeam="";
 const options='<option value="">'+dc("Drużyny","Teams")+'</option>'+codes.map(code=>'<option value="'+code+'">'+code+'</option>').join("");
 const statuses='<option value="">'+dc("Statusy","Statuses")+'</option>'+[["out","OUT"],["question",dc("Niepewny","Questionable")],["probable","PROBABLE"],["unknown",dc("Inny","Other")]].map(([v,n])=>'<option value="'+v+'">'+n+'</option>').join("");
 if(team.innerHTML!==options)team.innerHTML=options;
 if(tone.innerHTML!==statuses)tone.innerHTML=statuses;
 team.value=injuryTeam;tone.value=injuryTone;
 team.setAttribute("aria-label",dc("Filtr drużyny","Filter team"));tone.setAttribute("aria-label",dc("Filtr statusu","Filter status"));
}


function dayFromTimestamp(iso){
 const date=new Date(iso);if(!Number.isFinite(date.getTime()))return "";
 const parts=new Intl.DateTimeFormat("en-GB",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(date);
 const get=type=>parts.find(p=>p.type===type)?.value||"";
 return get("year")+"-"+get("month")+"-"+get("day");
}
function dayOfGame(game){return game.day||dayFromTimestamp(game.start)}
function offsetDay(day,delta){
 const d=new Date(day+"T12:00:00Z");
 if(!Number.isFinite(d.getTime()))return day;
 d.setUTCDate(d.getUTCDate()+delta);
 return d.toISOString().slice(0,10);
}
function displayDay(day){
 const d=new Date(day+"T12:00:00Z");
 if(!Number.isFinite(d.getTime()))return day;
 return new Intl.DateTimeFormat("pl-PL",{weekday:"short",day:"numeric",month:"short",timeZone:"UTC"}).format(d);
}
function loadedGames(data,day){
 const extras=data?.calendar_extras||{};
 if(Object.prototype.hasOwnProperty.call(extras,day)){
   const extra=extras[day]||{};
   return {games:Array.isArray(extra.games)?extra.games:[],known:true,error:extra.error||""};
 }
 const loaded=Array.isArray(data?.calendar_loaded_days)?data.calendar_loaded_days:[];
 const all=Array.isArray(data?.calendar_games)?data.calendar_games:
           Array.isArray(data?.games)?data.games:[];
 const matches=all.filter(g=>dayOfGame(g)===day);
 // Old fixtures without calendar metadata still render, for regression QA.
 const known=loaded.includes(day)||matches.length>0||
  (!Array.isArray(data?.calendar_games) && Array.isArray(data?.games));
 return {games:matches,known:known,error:""};
}
// Only a verified empty current/future date may show a later fixture.
 // Walk consecutive covered days, so a missing day is never silently skipped.
 function nextGameOnEmptyDay(data,day,today){
  const covered=Array.isArray(data?.calendar_loaded_days)?data.calendar_loaded_days:[];
  const extras=data?.calendar_extras||{};
  const complete=date=>Object.prototype.hasOwnProperty.call(extras,date)
    ?extras[date]?.complete===true&&!extras[date]?.error
    :covered.includes(date);
  if(!data||data.error||data.stale||day<today||!complete(day))return null;
  const current=loadedGames(data,day);
  if(current.error||current.games.length)return null;
  for(let i=1;i<=8;i++){
   const date=offsetDay(day,i);
   if(date===day||!complete(date))return null;
   const candidate=loadedGames(data,date);
   if(candidate.error)return null;
   if(!candidate.games.length)continue;
   const upcoming=candidate.games.filter(g=>g.state==="scheduled"&&
     dayFromTimestamp(g.start)===date&&Number.isFinite(Date.parse(g.start))&&
     g.id&&g.away&&g.home&&g.away!==g.home&&g.away!=="NBA"&&g.home!=="NBA")
     .sort((a,b)=>Date.parse(a.start)-Date.parse(b.start));
   return upcoming[0]||null;
  }
  return null;
 }
 let renderedDayRows=[];
 function changeDay(direction){selectCentreDay(offsetDay(selectedDay,direction));}
function selectCentreDay(next){
 if(!homeData||!/^\d{4}-\d{2}-\d{2}$/.test(next||"")||
    (window.HoopzaroCentreDesktop&&!window.HoopzaroCentreDesktop.dayValid(next))||next===selectedDay)return;
 const today=homeData.calendar_today||selectedDay;
 const diff=Math.round((Date.parse(next+"T12:00:00Z")-Date.parse(today+"T12:00:00Z"))/86400000);
 if(!Number.isFinite(diff)||Math.abs(diff)>366)return;
 selectedDay=next;
 const state=loadedGames(homeData,next);
 pendingDay=state.known?"":next;
 renderGames(homeData);
 if(pendingDay && api?.selectDay)api.selectDay(next);
}

const $=id=>document.getElementById(id);
const escapeHtml=raw=>String(raw==null?"":raw).replace(/[&<>"']/g,ch=>({
 "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
})[ch]);
function teamBadge(code){
 code=window.HoopzaroTeamLogo.teamKey(code);
 return '<span class="bc-free-team">'+window.HoopzaroTeamLogo.render(code,"micro")+
   '<strong>'+escapeHtml(code||"NBA")+'</strong></span>';
}
function localTime(iso,includeZone=false){
 if(!iso)return "—";
 const d=new Date(iso);
 if(!Number.isFinite(d.getTime()))return "—";
 const format={hour:"2-digit",minute:"2-digit",timeZone:centreTimeZone};
 if(includeZone)format.timeZoneName="short";
 return new Intl.DateTimeFormat(preferences.locale,format).format(d);
}
function unavailableLabel(game){
 const code=window.HoopzaroCentreDesktop?.unavailableStatus(game);
 if(code==="postponed")return dc("Przełożony","Postponed");
 if(code==="canceled")return dc("Odwołany","Canceled");
 if(code==="suspended")return dc("Zawieszony","Suspended");
 return "";
}
function scoreboard(g) {
 if(g.state==="live"||g.state==="final"){
   if(g.home_score!=null && g.away_score!=null)
      return escapeHtml(String(g.away_score)+"–"+String(g.home_score));
 }
 return "vs";
}
function shortTeam(code){
 return window.HoopzaroTeamLogo.render(code)+'<b>'+escapeHtml(code||"NBA")+'</b>';
}
function tickerLogo(code){
 return '<span class="bc-ticker-team-mark">'+window.HoopzaroTeamLogo.render(code,"compact")+'</span>';
}
function tickerDay(iso){
 const date=new Date(iso);
 if(!Number.isFinite(date.getTime()))return "NADCHODZI";
 if(desktop()&&preferences.language==="pl")return centreDate(dayFromTimestamp(iso));
 return new Intl.DateTimeFormat(preferences.locale,{day:"numeric",month:"short",timeZone:centreTimeZone}).format(date);
}
function liveQuarter(statusText){
 const raw=String(statusText||"");
 const match=raw.match(/\bQ([1-4])\b/i)||raw.match(/\b([1-4])(?:st|nd|rd|th)\b/i);
 if(!match)return {label:raw||"W toku",compact:raw.slice(0,18),progress:null};
 const q=Number(match[1]);
 const clock=raw.match(/(\d{1,2}):(\d{2})/);
 const minutes=clock?Number(clock[1])+Number(clock[2])/60:0;
 const elapsed=(q-1)*12+(clock?Math.max(0,12-minutes):0);
 return {label:q+". kwarta"+(clock?" · "+clock[0]:""),compact:"Q"+q+(clock?" · "+clock[0]:""),
  progress:clock?Math.max(4,Math.min(100,Math.round(elapsed/48*100))):null};
}
function updateTickerControls(){
 const host=$("bc-ticker-games");
 if(!host)return;
 const {clientWidth,scrollWidth,scrollLeft}=host;
 document.querySelectorAll("[data-centre-ticker-dir]").forEach(button=>{
  button.disabled=button.dataset.centreTickerDir==="-1"?scrollLeft<2:scrollWidth-clientWidth-scrollLeft<2;
 });
}
function renderTicker(data,now){
 const host=$("bc-ticker-games");
 if(!host)return;
 const entries=Array.isArray(data?.ticker)?data.ticker.map((game,index)=>({game,index})).filter(({game})=>!unavailableLabel(game)):[];
 const games=desktop()?entries.filter(({game})=>game.state!=="scheduled"||Date.parse(game.start)>now):entries.slice(0,5);
 const liveCount=games.filter(({game})=>game.state==="live").length;
 const indicator=$("bc-ticker-live-indicator");
 if(indicator){
  indicator.textContent=liveCount?liveCount+" NA ŻYWO":games.some(({game})=>game.state==="scheduled")?"TERMINARZ":games.length?"OSTATNIE WYNIKI":"BRAK MECZÓW";
  indicator.classList.toggle("is-live",liveCount>0);
 }
 if(!games.length){
  host.innerHTML='<div class="bc-ticker-loading">'+(data&&data.error
    ? 'Dane terminarza niedostępne. Użyj ⟳, aby ponowić próbę.'
    : 'Brak potwierdzonych spotkań w najbliższym terminarzu.')+'</div>';
  updateTickerControls();return;
 }
 const scrollLeft=host.scrollLeft;
 host.innerHTML=games.map(({game:g,index})=>{
  const live=g.state==="live",final=g.state==="final";
  const away=escapeHtml(g.away||"NBA"),home=escapeHtml(g.home||"NBA");
  const marks=tickerLogo(g.away)+tickerLogo(g.home);
  const quarter=liveQuarter(g.status);
  const top=live
   ?'<span class="bc-ticker-team-marks">'+marks+'</span><span class="bc-ticker-live-label"><span></span> NA ŻYWO</span>'
   :'<span class="bc-ticker-team-marks">'+marks+'</span><span class="bc-ticker-time">'+escapeHtml(final?"KONIEC":localTime(g.start))+'</span>';
  const score=live||final
   ?away+' <span class="bc-ticker-score">'+escapeHtml(scoreboard(g))+'</span> '+home
   :away+' <span class="bc-ticker-vs">–</span> '+home;
  const caption=live?quarter.label:final?"WYNIK KOŃCOWY":tickerDay(g.start);
  const progress=live&&quarter.progress!=null
   ?'<span class="bc-ticker-progress" role="progressbar" aria-label="Przybliżony upływ czasu regulaminowego" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+quarter.progress+'"><i style="width:'+quarter.progress+'%"></i></span>':'';
  const time=live||final?scoreboard(g):localTime(g.start);
  const won=window.HoopzaroScoreboard.winner(g);
  const hasScore=(live||final)&&Number.isSafeInteger(g.away_score)&&Number.isSafeInteger(g.home_score);
  const tickerValue=hasScore?["away","home"].map(side=>
    '<span class="'+(won===side?"winner":"")+'">'+g[side+"_score"]+'</span>'
  ).join('<span class="divider">–</span>'):escapeHtml(time);
  const desktopMark={desktopOnly:true};
  const desktopCaption=live?quarter.compact||dc("W toku","In progress"):final?dc("Koniec","Final"):tickerDay(g.start);
  const desktopCard=window.HoopzaroTeamLogo.render(g.away,"ticker",desktopMark)+
   '<span class="bc-desktop-only bc-desktop-ticker-time"><b class="'+(hasScore?"has-score":"")+'">'+tickerValue+'</b>'+
   '<span class="bc-desktop-ticker-matchup" aria-hidden="true">'+away+' – '+home+'</span>'+
   '<small>'+(live?'<span class="bc-desktop-ticker-live">LIVE</span> ':'')+
   escapeHtml(desktopCaption)+'</small></span>'+window.HoopzaroTeamLogo.render(g.home,"ticker",desktopMark);
  return '<button type="button" class="bc-ticker-card'+(live?' live':final?' final':' upcoming')+'" data-centre-game="'+index+'" aria-label="'+
    dc("Szczegóły meczu ","Game details ")+away+' – '+home+', '+escapeHtml(time)+
    ', '+escapeHtml(live?quarter.label:desktopCaption)+'">'+
    '<span class="bc-ticker-card-top">'+top+'</span><strong>'+score+'</strong><small>'+escapeHtml(caption)+'</small>'+progress+desktopCard+'</button>';
 }).join("");
 host.scrollLeft=scrollLeft;
 updateTickerControls();
}
let fixtureTimer;
function renderGames(data){
 const host=$("bc-games-list");if(!host)return;
 renderedDayRows=[];
 const today=data?.calendar_today||
    (data?.games?.[0]&&dayOfGame(data.games[0]))||dayFromTimestamp(new Date().toISOString());
 if(!selectedDay)selectedDay=data?.calendar_requested_day||today;
 const dateLabel=$("bc-selected-day");
 if(dateLabel){
  dateLabel.textContent=desktop()&&preferences.language==="pl"?centreDate(selectedDay):displayDay(selectedDay);
  dateLabel.title=centreDate(selectedDay)+(selectedDay===today?" — dzisiaj":"");
 }
 const mobileDateLabel=$("hz-mobile-day-label");
 if(mobileDateLabel){
  mobileDateLabel.textContent=new Intl.DateTimeFormat("pl-PL",{
   weekday:"long",day:"numeric",month:"long",timeZone:"UTC"
  }).format(new Date(selectedDay+"T12:00:00Z"));
 }
 const picker=$("bc-desktop-date"),todayButton=document.querySelector("[data-centre-today]");
 if(picker){if(picker.value!==selectedDay)picker.value=selectedDay;picker.min=offsetDay(today,-366);picker.max=offsetDay(today,366);
 picker.setAttribute("aria-label",dc("Wybierz datę meczów (Europe/Warsaw)","Select game date (Europe/Warsaw)"));
 picker.title=dc("Daty terminarza: Europe/Warsaw","Schedule dates: Europe/Warsaw");}
 if(todayButton)todayButton.textContent=dc("Dzisiaj","Today");
 const now=Date.now();
 renderTicker(data,now);
 const selection=window.HoopzaroCentreDesktop.analysis(data,selectedDay,now);
 desktopHeader(data,now);renderDesktopAnalysis(selection);renderSimulationPreview(selection);
 // Re-evaluate the displayed fixture at tip-off even if Streamlit reuses the packet.
 clearTimeout(fixtureTimer);
 const starts=[selection.game||selection.next,...(Array.isArray(data.ticker)?data.ticker:[])]
   .filter(g=>g?.state==="scheduled").map(g=>Date.parse(g.start)).filter(time=>time>now);
 const delay=Math.min(...starts)-now;
 if(delay>0&&delay<2147483647)fixtureTimer=setTimeout(()=>{if(homeData)renderGames(homeData)},delay+1);
 const day=loadedGames(data,selectedDay);
 renderedDayRows=[];
 host.style.setProperty("--bc-day-game-count","1");
 if(day.known && pendingDay===selectedDay)pendingDay="";

 const title=host.closest(".bc-panel").querySelector(".bc-panel-title");
 if(title)title.setAttribute("aria-label","Mecze NBA: "+selectedDay);
 const prev=host.closest(".bc-panel").querySelector('[data-centre-day-dir="-1"]');
 const next=host.closest(".bc-panel").querySelector('[data-centre-day-dir="1"]');
 for(const control of [prev,next]){
  if(!control)continue;
  const diff=Number(control.getAttribute("data-centre-day-dir"));
  const boundary=Math.abs(Math.round((Date.parse(offsetDay(selectedDay,diff)+"T12:00:00Z")-
                  Date.parse(today+"T12:00:00Z"))/86400000))>366;
  control.disabled=boundary;
 }
 if(!day.known){
  host.innerHTML='<div class="bc-muted">'+(pendingDay===selectedDay
     ?'Pobieranie potwierdzonych spotkań z '+escapeHtml(selectedDay)+'…'
     :'Wybierz datę, aby pobrać spotkania.')+'</div>';
  return;
 }
 const fallback=desktop()||day.games.length?null:nextGameOnEmptyDay(data,selectedDay,today);
 const games=fallback?[fallback]:day.games;
 if(!games.length){
  host.innerHTML='<div class="bc-muted">'+(day.error
    ?escapeHtml(day.error)
    :data?.error?'Terminarz niedostępny. Spróbuj odświeżyć dane NBA.'
    :'Brak spotkań NBA '+escapeHtml(centreDate(selectedDay))+'.')+'</div>';
  return;
 }
 renderedDayRows=desktop()?games:games.slice(0,20);
 host.style.setProperty("--bc-day-game-count",String(renderedDayRows.length));
 const note=fallback?'<div class="bc-muted">Brak meczów '+escapeHtml(displayDay(selectedDay))+' · Najbliższy: '+escapeHtml(displayDay(dayOfGame(fallback)))+' ('+escapeHtml(dayOfGame(fallback))+')</div>':"";
 if(fallback&&title)title.setAttribute("aria-label","Brak meczów "+selectedDay+". Najbliższy zaplanowany mecz: "+dayOfGame(fallback));
 host.innerHTML=note+renderedDayRows.map((g,i)=>{
   const pending=desktop()&&g.state==="scheduled"&&Date.parse(g.start)<=now;
   const unavailable=unavailableLabel(g)||(pending?dc("Czekamy na wynik","Awaiting score"):"");
   const winner=window.HoopzaroScoreboard.winner(g,unavailable);
   const results=window.HoopzaroScoreboard.render(g,{
    kickoff:localTime(g.start),unavailable,language:preferences.language,
    liveDetail:g.state==="live"&&g.status?liveQuarter(g.status).compact:""
   });
   return '<button class="bc-game" type="button" data-centre-row="'+i+'">'+
    (desktop()?desktopTeam(g.away,winner==="away"):'<span class="bc-gteam">'+shortTeam(g.away)+'</span>')+
    (desktop()?desktopTeam(g.home,winner==="home"):'<span class="bc-gteam">'+shortTeam(g.home)+'</span>')+
    results+'</button>';
 }).join("");
}
function renderFinals(data){
 const host=$("bc-finals");if(!host)return;
 const games=data&&Array.isArray(data.finals)?data.finals.slice(0,2):[];
 if(!games.length){host.innerHTML='<div class="bc-muted">'+(data&&data.error
   ?'Wyniki niedostępne — źródło danych nie odpowiedziało.'
   :'Brak wyników potwierdzonych w bieżącym źródle.')+'</div>';return}
 host.innerHTML=games.map(g=>
   '<div class="bc-result">'+
   '<span>'+window.HoopzaroTeamLogo.render(g.away,"micro")+' '+escapeHtml(g.away)+'</span>'+
   '<strong>'+scoreboard(g)+'</strong>'+
   '<span>'+escapeHtml(g.home)+' '+window.HoopzaroTeamLogo.render(g.home,"micro")+'</span>'+
   '<span class="bc-result-time">KONIEC</span></div>'
 ).join("");
}

function injuryRow(p){
 const avatar=freeAvatar({...p,team:window.HoopzaroTeamLogo.teamKey(p.team)},true,false,true).replace('bc-free-avatar','bc-free-avatar bc-injury-avatar');
 const tone=new Set(['out','question','probable','unknown']).has(p.tone)?p.tone:'unknown';
 return '<div class="bc-injury-row">'+avatar+
  '<span class="bc-injury-person"><span class="bc-injury-name"><strong title="'+escapeHtml(p.name)+'">'+escapeHtml(p.name)+
  '</strong><span class="bc-injury-team">'+escapeHtml(p.team||'NBA')+'</span></span>'+
  '<small class="bc-injury-note" title="'+escapeHtml(p.note||p.status)+'">'+escapeHtml(p.note||p.status)+'</small></span>'+
  '<span class="bc-injury-status '+tone+'" title="'+escapeHtml(p.status)+'">'+escapeHtml(p.badge)+'</span></div>';
}
let injuryRenderSignature='';
function renderInjuryWatch(data){
 const host=$('bc-injury-watch');if(!host)return;
 const report=data?.injury_watch;
 const rows=Array.isArray(report?.rows)?report.rows:[];
 const source=$('bc-injury-source');
 if(source)source.textContent=report?.stale?'ESPN · opóźnione':'ESPN · NBA';
 renderDesktopFilters(rows);
 const visible=desktop()?rows.filter(p=>(!injuryTeam||p.team===injuryTeam)&&(!injuryTone||p.tone===injuryTone)):rows;
 const signature=JSON.stringify([visible,report?.available,report?.stale,desktop()]);
 if(signature===injuryRenderSignature)return;
 injuryRenderSignature=signature;
 const scrollTop=host.scrollTop;
 if(!report || report.available!==true){
  host.innerHTML='<div class="bc-muted">Raport kontuzji jest chwilowo niedostępny. Sprawdź pełny raport NBA.</div>';
 }else if(!rows.length){
  host.innerHTML='<div class="bc-muted">Brak pozycji w dostępnym raporcie kontuzji.</div>';
 }else{
  host.innerHTML=visible.length?visible.map(injuryRow).join(''):'<div class="bc-muted">Brak wpisów pasujących do filtrów.</div>';
  host.scrollTop=scrollTop;
  if(homeData?.free_photos_enabled===true)window.HoopzaroPortraits?.observe(host);
 }
}
function openInjuryReport(){
 const report=homeData?.injury_watch;
 const rows=Array.isArray(report?.rows)?report.rows:[];
 setText('bc-dialog-title','NBA Injury Watch — pełny raport');
 const age=report?.as_of?new Date(report.as_of):null;
 const asOf=age&&Number.isFinite(age.getTime())
  ?'Ostatnie pobranie: '+new Intl.DateTimeFormat('pl-PL',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(age)+'. '
  :'';
 const message=report?.available===true
  ?'Statusy zgłoszone przez ESPN. '+asOf+(report.stale?'Źródło jest opóźnione. ':'')+'Dostępność zawodników może się zmienić przed spotkaniem.'
  :'Bieżących statusów nie udało się potwierdzić. Skorzystaj z oficjalnego raportu NBA.';
 const list=report?.available===true?(rows.length?rows.map(injuryRow).join(''):
  '<div class="bc-muted">Brak pozycji w otrzymanym raporcie.</div>'):'';
 const body=$('bc-dialog-body');
 body.innerHTML='<p class="bc-injury-report-intro">'+escapeHtml(message)+'</p>'+
  '<div class="bc-injury-report-list">'+list+'</div>'+
  '<a class="bc-injury-official" href="https://official.nba.com/nba-injury-report-2026-27-season/" target="_blank" rel="noopener noreferrer">Oficjalny raport kontuzji NBA ↗</a>';
 const dialog=$('bc-dialog');
 dialog.classList.remove('bc-free-detail-dialog');
 dialog.classList.add('bc-injury-detail-dialog');
 dialog.hidden=false;
 if(homeData?.free_photos_enabled===true)window.HoopzaroPortraits?.observe(body);
 dialog.querySelector('.bc-dialog-close')?.focus();
}

const TEAM_FAVORITES_KEY="bestbets.centrum.favoriteTeams.v1";
let favoriteTeams=[],teamPickerOpen=false;
function restoreTeamFavorites(){
 try{
  const stored=JSON.parse(window.localStorage.getItem(TEAM_FAVORITES_KEY)||"[]");
  if(Array.isArray(stored)){
   favoriteTeams=[...new Set(stored.filter(code=>typeof code==="string" && /^[A-Z]{3}$/.test(code)))].slice(0,2);
  }
 }catch(_){favoriteTeams=[];}
}
function storeTeamFavorites(){
 try{window.localStorage.setItem(TEAM_FAVORITES_KEY,JSON.stringify(favoriteTeams));}catch(_){}
 window.dispatchEvent(new CustomEvent("hoopzaro:favorites-changed"));
}
function formCatalog(data){
 const options=Array.isArray(data?.form_options)?data.form_options:[];
 return options.filter(t=>t && /^[A-Z]{3}$/.test(t.team||""));
}
function favoriteStar(team){
 const selected=favoriteTeams.includes(team);
 return '<button type="button" class="bc-form-star'+(selected?' is-favorite':'')+
   '" data-centre-favorite="'+escapeHtml(team)+'" aria-pressed="'+String(selected)+
   '" aria-label="'+(selected?'Usuń '+escapeHtml(team)+' z ulubionych':'Dodaj '+escapeHtml(team)+' do ulubionych')+
   '" title="'+(selected?'Usuń z ulubionych':'Dodaj do ulubionych')+'">'+(selected?'★':'☆')+'</button>';
}
function renderFormPicker(data){
 const picker=$("bc-form-picker"),toggle=$("bc-form-toggle");
 if(!picker||!toggle)return;
 toggle.setAttribute("aria-expanded",String(teamPickerOpen));
 if(!teamPickerOpen){picker.hidden=true;return;}
 const oldScroll=picker.querySelector(".bc-form-picker-list")?.scrollTop||0;
 const catalog=formCatalog(data).sort((a,b)=>{
  const af=favoriteTeams.indexOf(a.team),bf=favoriteTeams.indexOf(b.team);
  if(af!==-1||bf!==-1)return af===-1?1:bf===-1?-1:af-bf;
  return String(a.name||a.team).localeCompare(String(b.name||b.team),"en");
 });
 picker.hidden=false;
 picker.innerHTML=
   '<div class="bc-form-picker-head"><strong>Wybierz drużyny</strong>'+
   '<span>'+favoriteTeams.length+'/2 ulubione</span></div>'+
   '<div class="bc-form-picker-hint" id="bc-form-picker-hint">Kliknij ☆, aby przypiąć drużynę u góry.</div>'+
   '<div class="bc-form-picker-list" role="group" aria-label="Wszystkie drużyny NBA">'+
   (catalog.length?catalog.map(t=>{
    const sample=Number(t.sample)||0;
    const known=t.record_verified===true || (!data?.form_period && sample>0);
    const recent=known?'Sezon '+escapeHtml(data?.form_period||'NBA')+
      ': '+escapeHtml(t.wins)+'–'+escapeHtml(t.losses):
      'Bilans sezonu niedostępny';
    return '<div class="bc-form-option'+(favoriteTeams.includes(t.team)?' is-favorite':'')+'">'+
      window.HoopzaroTeamLogo.render(t.team)+
      '<span class="bc-form-option-label"><strong>'+escapeHtml(t.name||t.team)+'</strong>'+
      '<small>'+escapeHtml(t.team)+' · '+recent+'</small></span>'+
      favoriteStar(t.team)+'</div>';
   }).join(""):'<div class="bc-muted">Lista drużyn jest tymczasowo niedostępna.</div>')+
   '</div>';
 const scroll=picker.querySelector(".bc-form-picker-list");
 if(scroll)scroll.scrollTop=oldScroll;
}
function renderForm(data){
 const host=$("bc-forms");if(!host)return;
 const defaults=Array.isArray(data?.form)?data.form:[];
 const catalog=formCatalog(data);
 const byCode=new Map([...catalog,...defaults].filter(t=>t && t.team).map(t=>[t.team,t]));
 const visible=[],seen=new Set();
 for(const entry of [...favoriteTeams.map(code=>byCode.get(code)),...defaults]){
  if(!entry||seen.has(entry.team))continue;
  seen.add(entry.team);visible.push(entry);
  if(visible.length===2)break;
 }
 if(!visible.length){
  host.innerHTML='<div class="bc-muted">Brak wyników. Wybierz ulubione drużyny ☆.</div>';
 }else{
  host.innerHTML=visible.map(t=>{
   const sample=Number(t.sample)||0;
   const known=t.record_verified===true || (!data?.form_period && sample>0);
   const identity='<strong>'+escapeHtml(t.team)+'</strong><span class="bc-form-record">'+
    (known?dc("Bilans ","Record ")+escapeHtml(t.wins)+'–'+escapeHtml(t.losses):dc("Brak danych","Data unavailable"))+'</span>';
   const team=desktop()?window.HoopzaroTeamLogo.render(t.team,"form")+'<span class="bc-form-identity">'+identity+'</span>':window.HoopzaroTeamLogo.render(t.team)+identity;
   return '<div class="bc-team-form">'+team+
    '<i>'+(known?escapeHtml(sample)+' mecz.':'—')+'</i>'+desktopFormMarkup(t.team)+
    favoriteStar(t.team)+'</div>';
  }).join("");
 }
 const note=document.querySelector("#bestbets-centre .bc-team-panel .bc-panel-note");
 if(note && data?.form_period){
  note.textContent=data.form_available
    ?'☆ Sezon zasadniczy '+data.form_period+(data.form_stale?' · dane opóźnione':' · maks. 2 ulubione')
    :'☆ Sezon '+data.form_period+' · tabela niedostępna';
 }
 renderFormPicker(data);
}
function toggleTeamFavorite(code){
 if(!formCatalog(homeData).some(team=>team.team===code))return;
 if(favoriteTeams.includes(code)){
  favoriteTeams=favoriteTeams.filter(item=>item!==code);
 }else if(favoriteTeams.length>=2){
  const hint=$("bc-form-picker-hint");
  if(hint){
   hint.textContent="Możesz wybrać maksymalnie 2 drużyny. Najpierw usuń jedną gwiazdkę.";
   hint.classList.add("bc-form-limit");
  }else{
   const toggle=$("bc-form-toggle");
   if(toggle){teamPickerOpen=true;renderFormPicker(homeData);}
   const message=$("bc-form-picker-hint");
   if(message){message.textContent="Limit 2 ulubionych. Odznacz jedną drużynę.";message.classList.add("bc-form-limit");}
  }
  return;
 }else{
  favoriteTeams.push(code);
 }
 storeTeamFavorites();
 renderForm(homeData);
}
function renderPlayers(data){
 const rows=Array.isArray(data&&data.players)?data.players.slice(0,3):[];
 const watch=document.querySelector(".bc-watch");
 if(!watch)return;
 const mappers={PTS:"points",REB:"rebounds",AST:"assists","3PM":"three-pointers"};
 const real=rows.filter(p=>p && typeof p.name==="string" &&
   Number.isFinite(Number(p.value)) && Number(p.value)>0 && mappers[p.market]);
 if(!real.length){
   watch.innerHTML='<div class="bc-muted">Dane zawodników są tymczasowo niedostępne.</div>';
   return;
 }
 const initial=p=>String(p.name).trim().split(/\\s+/).map(n=>n[0]||"").slice(0,2).join("").toUpperCase();
 const sampleLine=p=>Math.max(.5,Math.floor(Number(p.value))-.5).toFixed(1);
 const query=p=>p.name+" over "+sampleLine(p)+" "+mappers[p.market];
 const safeQuery=p=>escapeHtml(query(p));
 watch.innerHTML=real.map(p=>
  '<button type="button" data-centre-query="'+safeQuery(p)+'" title="Przykładowy próg do analizy historii, nie typ bukmacherski">'+
  freeAvatar(p,false,true).replace('bc-free-avatar','bc-free-avatar bc-watch-avatar')+
  '<span class="bc-watch-name">'+escapeHtml(p.name)+'</span>'+positionBadge(p,'bc-watch-position')+teamBadge(p.team)+
  '<span class="bc-watch-chevron">›</span></button>').join("");
}
let pendingFreeLeaderKey=null, freeRenderSignature="",freeInfoOpen=false,injuryInfoOpen=false,pendingFreeReferral=null;
const freeLabels={PTS:"Lider punktów",REB:"Lider zbiórek",AST:"Lider asyst"};
const FREE_REFERRAL_KEY="hoopzaro.freePropsReferral.v1";
function localDay(){
 const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
}
function usedFreeReferral(){
 try{
  const stored=JSON.parse(localStorage.getItem(FREE_REFERRAL_KEY)||"null");
  return stored&&stored.day===localDay()&&typeof stored.leaderKey==="string"?stored:null;
 }catch(_){return null;}
}
function freeReferralQuery(p){
 const markets={PTS:"points",REB:"rebounds",AST:"assists"};
 const value=Number(p.value);
 if(!markets[p.market]||!Number.isFinite(value)||value<=0)return "";
 return p.name+" over "+Math.max(.5,Math.floor(value)-.5).toFixed(1)+" "+markets[p.market];
}
function referralButton(p,verified){
 if(!verified)return "";
 const query=freeReferralQuery(p),used=usedFreeReferral();
 if(!query)return "";
 if(used&&used.leaderKey!==p.detail_key){
  return '<div class="bc-free-referral used">Dzisiejsze darmowe przejście do Player Props zostało wykorzystane. Kolejne analizy będą dostępne w Premium.</div>';
 }
 return '<div class="bc-free-referral"><span>'+(used?"Otwórz ponownie dzisiejszą analizę":"1 darmowe przejście do Player Props dziennie")+
  ' · próg przykładowy, nie rekomendacja zakładu</span><button type="button" data-centre-free-props="'+
  escapeHtml(p.detail_key)+'">'+(used?"Otwórz ponownie ›":"Przejdź do Player Props ›")+'</button></div>';
}
function recordFreePropsResult(player,error,currentQuery){
 if(!pendingFreeReferral)return;
 if(error||!player){if(error)pendingFreeReferral=null;return;}
 if(currentQuery!==pendingFreeReferral.query)return;
 if(!Array.isArray(player.games)||!player.games.length){pendingFreeReferral=null;return;}
 try{localStorage.setItem(FREE_REFERRAL_KEY,JSON.stringify({day:pendingFreeReferral.day,leaderKey:pendingFreeReferral.leaderKey}));}catch(_){}
 pendingFreeReferral=null;
}
const initials=p=>String(p.name||"").trim().split(/\s+/).slice(0,2).map(v=>v[0]||"").join("").toUpperCase();
const knownPositions=new Set(["PG","SG","SF","PF","C","G","F","G-F","F-G","F-C","C-F"]);
// NBA.com 2026/27 roster positions for initially featured athletes. Scoreboard
// leaders don't always expose a position; a matching team is required so these
// verified labels never follow an athlete to a different franchise.
const featuredPositions={
 "Alperen Sengun|HOU":"C", "Karl-Anthony Towns|NYK":"C-F",
 "Davion Mitchell|MIA":"G", "Jayson Tatum|BOS":"F-G",
 "Bam Adebayo|MIA":"C-F", "Franz Wagner|ORL":"F"
};
function positionBadge(p,extraClass=""){
 const reported=String(p?.position||"").trim().toUpperCase();
 const position=knownPositions.has(reported)?reported:(featuredPositions[String(p?.name||"")+"|"+String(p?.team||"")]||"");
 return knownPositions.has(position)?'<span class="bc-pos-badge '+extraClass+'" title="Pozycja zawodnika">'+escapeHtml(position)+'</span>':"";
}
function freeAvatar(p,studioOnly=false,identity=false,leader=false){
 const id=/^\d{1,20}$/.test(String(p.athlete_id||""))?String(p.athlete_id):"";
 const nbaId=/^\d{1,20}$/.test(String(p.nba_id||""))?String(p.nba_id):"";
 return '<span class="bc-player-circle bc-free-avatar'+(identity?' bc-identity-avatar':'')+
  (leader?' bc-leader-portrait" data-team="'+escapeHtml(p.team||""):'')+'" data-hoop-player="'+escapeHtml(p.name||"")+
  '" data-hoop-team="'+escapeHtml(p.team||'')+
  '" data-hoop-id="'+escapeHtml(id)+'" data-hoop-nba-id="'+escapeHtml(nbaId)+
  '"'+(studioOnly?' data-hoop-studio-only="true"':'')+'><span>'+escapeHtml(initials(p))+'</span></span>';
}
function highlights(data){
 return [...(data?.free_leaders||[]),...(data?.free_highlights||[])];
}
function renderFreeLeaders(data){
 const host=document.querySelector(".bc-pick-list");if(!host)return;
 const rows=highlights(data);
 const signature=JSON.stringify([desktop(),rows,data?.free_leader_day,data?.free_warning,data?.free_leader_lines]);
 if(signature===freeRenderSignature)return;
 freeRenderSignature=signature;
 if(!data?.free_leader_day || data?.free_warning){
  host.innerHTML='<div class="bc-muted">'+escapeHtml(data?.free_warning||
    "Brak potwierdzonych liderów zakończonych spotkań NBA. Sprawdź ponownie po meczach.")+'</div>';return;
 }
 const focusedKey=host.contains(document.activeElement)?document.activeElement.dataset.centreFreeKey:"";
 const categories=Object.keys(freeLabels);
 let entries=desktop()?window.HoopzaroCentreDesktop.performances(rows,data.free_leader_lines,categories):
  categories.map(market=>({market,player:rows.find(r=>r.market===market&&/^[0-9a-f]{64}$/.test(r.detail_key||""))}));
 if(desktop()&&data.free_highlights?.length){
  entries=entries.filter(item=>item.player);
  for(const player of data.free_highlights){
   if(entries.length>=3)break;
   entries.push({market:player.market,player,awards:new Map()});
  }
 }
 host.innerHTML=entries.map(({market,player:p,awards,stats,stale})=>{
  if(!p)return '<div class="bc-pick bc-free-missing"><span class="bc-pick-tag">'+market+
    '</span><span>Brak pełnych danych '+market+' · '+escapeHtml(data.free_leader_day)+' · Warszawa</span></div>';
  const line=stats||data.free_leader_lines?.[p.detail_key];
  const values=Object.keys(freeLabels).map(category=>{
   const winner=awards?.get(category)||(!p.highlight&&category===market?p:null);
   const active=!!winner;
   const observed=active?winner.value:line?.[category]??(category===market?p.value:null);
   const value=Number.isSafeInteger(observed)&&observed>=0?observed:"—";
   return '<span class="bc-leader-stat'+(active?' is-leader':'')+'"'+
    (active?' aria-label="'+escapeHtml(freeLabels[category]+" — "+value)+'"':'')+'><b>'+
    value+'</b><small>'+category+'</small></span>';
  }).join("");
  return '<button class="bc-pick" type="button" data-centre-free-key="'+p.detail_key+
    '" title="'+escapeHtml(p.name)+' · '+escapeHtml(p.highlight?dc("Wyróżniony występ","Featured performance"):awards?[...awards.keys()].map(k=>freeLabels[k]).join(" · "):freeLabels[market])+
    (p.tie_count>1?' (ex aequo)':'')+' — zakończone mecze NBA/ET">'+freeAvatar(p,false,true,true)+
    '<span class="bc-pick-info"><span class="bc-name-line"><strong>'+escapeHtml(p.name)+'</strong>'+positionBadge(p)+'</span><small class="bc-desktop-only bc-leader-game">'+
    escapeHtml(p.team+' vs '+p.opponent+' · '+centreDate(p.local_date||p.date))+(p.tie_count>1?' · ex aequo':'')+
    '</small><small class="bc-leader-mobile">'+escapeHtml(freeLabels[market])+
    (p.tie_count>1?' · ex aequo':'')+'</small></span>'+
    '<span class="bc-leader-stats"'+(stale||line?.stale?' title="Statystyki z pamięci podręcznej ESPN"':'')+'>'+values+'</span><span class="bc-pick-explain">'+teamBadge(p.team)+' vs '+
    teamBadge(p.opponent)+'<br><i>'+escapeHtml(centreDate(p.local_date||p.date))+' · Warszawa</i></span>'+
    '<span class="bc-mini-btn">Szczegóły ›</span></button>';
 }).join("");
 if(/^[0-9a-f]{64}$/.test(focusedKey||""))host.querySelector('[data-centre-free-key="'+focusedKey+'"]')?.focus({preventScroll:true});
}
function freeDetailsBody(p,stats,note,verified=false){
 return '<div class="bc-free-heading">'+freeAvatar(p,false,true)+'<div><strong>'+escapeHtml(p.name)+
  '</strong><div class="bc-free-match">'+teamBadge(p.team)+' vs '+teamBadge(p.opponent)+
  ' · '+escapeHtml(centreDate(p.local_date||p.date))+' · Warszawa</div></div></div><div class="bc-free-stats">'+
  ["PTS","REB","AST","3PM"].map(key=>'<div class="bc-free-stat"><strong>'+escapeHtml(stats?.[key]??"—")+
  '</strong><span>'+key+'</span></div>').join("")+'</div><p class="bc-free-note" role="status">'+escapeHtml(note)+
  '</p>'+referralButton(p,verified)+'<div class="bc-free-premium"><strong>Odkryj więcej z HOOPZARO Premium</strong>'+
  '<span>Zaawansowane wykresy, analizy zawodników i symulacje.</span>'+
  '<button type="button" data-centre-premium>Premium — wkrótce ›</button></div>';
}
function showFreeDetails(p,stats,note,verified=false){
 setText("bc-dialog-title",p.name+" — występ NBA");
 $("bc-dialog-body").innerHTML=freeDetailsBody(p,stats,note,verified);
 $("bc-dialog").classList.add("bc-free-detail-dialog");
 $("bc-dialog").classList.remove("bc-injury-detail-dialog");
 $("bc-dialog").hidden=false;
}
function openFreeLeader(key){
 const leader=highlights(homeData).find(p=>p.detail_key===key);
 if(!leader)return;
 pendingFreeLeaderKey=key;
 showFreeDetails(leader,null,"Pobieram statystyki tego spotkania z ESPN…");
 $("bc-dialog").querySelector(".bc-dialog-close").focus();
 if(api.leaderDetails)api.leaderDetails(key);
}
function renderFreeLeaderDetails(reply){
 if(!reply||!pendingFreeLeaderKey||reply.key!==pendingFreeLeaderKey)return;
 const leader=highlights(homeData).find(p=>p.detail_key===pendingFreeLeaderKey);
 pendingFreeLeaderKey=null;
 if(!leader){modal("Statystyki meczu","Lista liderów została zaktualizowana. Otwórz szczegóły ponownie.");return;}
 const p=reply.data;
 const valid=p?.verified===true && p.athlete_id===leader.athlete_id && p.date===leader.date &&
   ["PTS","REB","AST","3PM"].every(k=>Number.isInteger(p[k])&&p[k]>=0);
 if(reply.error||!valid){
  showFreeDetails(leader,null,String(reply.error||"Pełne statystyki tego meczu są chwilowo niedostępne w ESPN."));return;
 }
 showFreeDetails(leader,p,(p.stale?"Dane z pamięci podręcznej — ESPN chwilowo niedostępne. ":"")+
  "Potwierdzony wynik jednego zakończonego meczu ESPN. Nie jest prognozą przyszłego występu.",true);
}
function renderSimulationPreview(selection){
 const box=document.querySelector(".bc-lock-teams");
 if(!box)return;
 const teams=box.querySelectorAll(":scope > span");
 if(teams.length<2)return;
 const {game,next}=selection;
 const fixture=game||next;
 for(const [index,side] of ["away","home"].entries()){
  const team=fixture?.[side];
  teams[index].innerHTML=team?window.HoopzaroTeamLogo.render(team,"slot"):"—";
  if(team){
   teams[index].setAttribute("role","img");
   teams[index].setAttribute("aria-label",team);
  }else{
   teams[index].removeAttribute("role");
   teams[index].removeAttribute("aria-label");
  }
 }
}
function setText(id,v){const e=$(id);if(e)e.textContent=v}
let lastHomeSignature=null;
function renderHome(data,details){
 homeData=data;
 // Streamlit sends the complete payload again for unrelated actions (login,
 // catalog, Props, Premium). Preserve live-card DOM, desktop scroll position,
 // and focus when the NBA snapshot itself has not changed.
 const {free_leader_lines,...snapshot}=data||{};
 const signature=JSON.stringify([snapshot,window.HoopzaroTeamLogo.version()]);
 const snapshotChanged=signature!==lastHomeSignature;
 lastHomeSignature=signature;
 if(data && !selectedDay){
   selectedDay=data.calendar_requested_day||data.calendar_today||
     (data.games?.[0]&&dayOfGame(data.games[0]))||
     dayFromTimestamp(new Date().toISOString());
 }
 const button=$("bc-refresh");
 if(button){
   button.disabled=false;
   button.title=data&&data.error?data.error:"Odśwież terminarz, wyniki i statystyki";
 }
 const signal=$("bc-source-state");
 if(signal){
   const color=data?(data.error?"#ff9b40":data.stale?"#ffb24a":"#04ee8a"):"#8aa9c5";
   signal.style.color=color;
   if(desktop()){
     signal.setAttribute("aria-label",dc("Źródła i aktualizacja","Sources and updates"));
     signal.innerHTML='<svg class="hz-ui-icon" aria-hidden="true"><use href="#hz-icon-info"/></svg>';
   }else signal.textContent=data?(data.error?"● Problem":"● Dane NBA"):"● Ładowanie";
 }
 if(!data){
  if(snapshotChanged){renderPlayers({players:[]});renderFreeLeaders(null)}
  setText("bc-data-meta","Ładowanie potwierdzonych danych NBA / ESPN…");
  return snapshotChanged;
 }
 if(snapshotChanged){
  renderGames(data);renderInjuryWatch(data);
  renderForm(data);renderPlayers(data);
 }
 renderFreeLeaders(data);
 // Details are a separate, on-demand response: update the open modal even
 // when the scoreboard has not changed.
 renderFreeLeaderDetails(details);
 const message=data.error
  ? "Aktualne dane chwilowo niedostępne: "+data.error
  : dc("Dane: ","Source: ")+(data.source||"NBA / ESPN")+" · "+(data.coverage||"wybrany okres").replace(/(\d{4})(\d{2})(\d{2})/g,"$1-$2-$3")+dc(" · aktualizacja "," · updated ")+(data.fetched_at||data.as_of||"")+dc(". Status LIVE może być opóźniony.",". Live updates may be delayed.");
 setText("bc-data-meta",message);
 return snapshotChanged;
}
function modal(title,body){
 setText("bc-dialog-title",title);
 const e=$("bc-dialog-body");if(e)e.textContent=body;
 $("bc-dialog").classList.remove("bc-free-detail-dialog");
 $("bc-dialog").classList.remove("bc-injury-detail-dialog");
 $("bc-dialog").hidden=false;
 $("bc-dialog").querySelector(".bc-dialog-close").focus();
}
function close(){pendingFreeLeaderKey=null;$("bc-dialog").hidden=true}
function gameDetails(g){
 if(!g)return;
 const kick=localTime(g.start);
 const description=(unavailableLabel(g)||(g.state==="live"?"Mecz trwa":g.state==="final"?"Mecz zakończony":"Mecz zaplanowany"))+
  ".\n"+g.away+" vs "+g.home+" · "+dayOfGame(g)+" · "+kick+
  (g.state!=="scheduled" && g.away_score!=null && g.home_score!=null
   ? "\nWynik: "+g.away+" "+g.away_score+" – "+g.home_score+" "+g.home_score:"")+
   "\nŹródło: "+(homeData&&homeData.source||"NBA / ESPN");
 modal("Mecz NBA",description);
}
function showSchedule(){
 const list=homeData&&(homeData.all_games||homeData.games)||[];
 modal("Terminarz NBA — pobrane spotkania",list.length
  ?list.map(g=>g.day+" · "+g.away+" vs "+g.home+" • "+(g.state==="live"?"NA ŻYWO":g.state==="final"?"Koniec":localTime(g.start))).join("\n")
  :"Nie ma obecnie dostępnego, potwierdzonego terminarza dla tej daty.");
}
function premium(){
 modal("HOOPZARO Premium — wkrótce",
   "Przygotowujemy rozbudowane modele, głębsze analizy zawodników i symulacje NBA.\n\n"+
   "Subskrypcje i płatności NIE są jeszcze uruchomione. Wszystkie widoczne informacje w Centrum są darmowe.");
}
function photoCredits(){
 const photos=window.HoopzaroPortraits?.credits()||[];
 setText("bc-dialog-title","Zdjęcia zawodników — autorzy i licencje");
 const body=$("bc-dialog-body");
 body.innerHTML='<div class="bc-photo-credit-list"><p>Fotografie pochodzą z Wikimedia Commons. Autorzy i warunki użycia dla zdjęć załadowanych na tym ekranie:</p>'+
  (photos.length?'<ul>'+photos.map(p=>'<li>'+escapeHtml(p.artist)+' · '+
   '<a target="_blank" rel="noopener noreferrer" href="'+escapeHtml(p.source)+'">oryginalne zdjęcie</a> · '+
   '<a target="_blank" rel="noopener noreferrer" href="'+escapeHtml(p.licenseUrl)+'">'+escapeHtml(p.license)+'</a> · kadrowanie do miniatury</li>').join("")+'</ul>':
   '<p>Nie załadowano jeszcze zdjęć z otwartą licencją. Dla niedostępnych fotografii wyświetlamy inicjały.</p>')+
   '<p>Publiczne wykorzystanie wizerunków sportowców i dodatkowe prawa należy osobno zweryfikować przed premierą płatną.</p></div>';
 $("bc-dialog").classList.remove("bc-free-detail-dialog");
 $("bc-dialog").classList.remove("bc-injury-detail-dialog");
 $("bc-dialog").hidden=false;
 $("bc-dialog").querySelector(".bc-dialog-close")?.focus();
}
function toggleFreeInfo(force){
 const panel=$("bc-free-info-popup"),button=$("bc-free-info-toggle"),backdrop=$("bc-free-info-backdrop");
 if(!panel||!button||!backdrop)return;
 freeInfoOpen=typeof force==="boolean"?force:!freeInfoOpen;
 if(freeInfoOpen&&injuryInfoOpen)toggleInjuryInfo(false);
 backdrop.hidden=!freeInfoOpen;
 button.setAttribute("aria-expanded",String(freeInfoOpen));
 if(freeInfoOpen)panel.querySelector(".bc-free-info-heading button")?.focus();
}
function toggleInjuryInfo(force){
 const panel=$("bc-injury-info-popup"),button=$("bc-injury-info-toggle"),backdrop=$("bc-injury-info-backdrop");
 if(!panel||!button||!backdrop)return;
 injuryInfoOpen=typeof force==="boolean"?force:!injuryInfoOpen;
 if(injuryInfoOpen&&freeInfoOpen)toggleFreeInfo(false);
 backdrop.hidden=!injuryInfoOpen;
 button.setAttribute("aria-expanded",String(injuryInfoOpen));
 if(injuryInfoOpen)panel.querySelector(".bc-free-info-heading button")?.focus();
}
function init(context){
 api=context;
 const centre=$("bestbets-centre");
 if(!centre || centre.dataset.ready==="1")return;
 centre.dataset.ready="1";
 restoreTeamFavorites();
 initDesktop();
 // A transformed app stage would constrain position:fixed to the scaled canvas.
 // Move the glossary into <body> so the backdrop can cover the full iframe.
 const freeInfoPopup=$("bc-free-info-popup");
 if(freeInfoPopup && !$("bc-free-info-backdrop")){
  const backdrop=document.createElement("div");
  backdrop.id="bc-free-info-backdrop";
  backdrop.className="bc-free-info-backdrop";
  backdrop.hidden=true;
  document.body.appendChild(backdrop);
  backdrop.appendChild(freeInfoPopup);
  freeInfoPopup.hidden=false;
 }
 const injuryInfoPopup=$("bc-injury-info-popup");
 if(injuryInfoPopup && !$("bc-injury-info-backdrop")){
  const backdrop=document.createElement("div");
  backdrop.id="bc-injury-info-backdrop";
  backdrop.className="bc-free-info-backdrop bc-injury-info-backdrop";
  backdrop.hidden=true;
  document.body.appendChild(backdrop);
  backdrop.appendChild(injuryInfoPopup);
  injuryInfoPopup.hidden=false;
 }
 // Data freshness and manual refresh controls share the ticker's header.
 const tickerHead=centre.querySelector(".bc-ticker-head");
 if(tickerHead){
   tickerHead.style.position="relative";
   const badge=document.createElement("button");
   badge.type="button";badge.id="bc-source-state";
   const sourceTitle=()=>dc("Źródła i aktualizacja","Sources and updates");
   badge.setAttribute("aria-label",sourceTitle());
   badge.addEventListener("click",()=>modal(sourceTitle(),$("bc-data-meta").textContent));
   badge.textContent=dc("● Ładowanie","● Loading");
   badge.className="bc-ticker-source-state";
   badge.setAttribute("aria-live","polite");
   tickerHead.appendChild(badge);
   const refresh=document.createElement("button");
   refresh.type="button";refresh.id="bc-refresh";
   refresh.textContent="⟳";
   refresh.className="bc-ticker-refresh";
   refresh.setAttribute("data-centre-refresh","");
   refresh.setAttribute("aria-label","Odśwież dane NBA");
   refresh.title="Odśwież terminarz, wyniki i statystyki";
   tickerHead.appendChild(refresh);
 }
 centre.addEventListener("load",event=>{
  const img=event.target;if(!img.matches?.(".bc-free-avatar img"))return;
  img.hidden=false;img.previousElementSibling.hidden=true;
 },true);
 centre.addEventListener("error",event=>{
  const img=event.target;if(!img.matches?.(".bc-free-avatar img"))return;
  img.hidden=true;img.previousElementSibling.hidden=false;img.removeAttribute("src");
 },true);
 centre.addEventListener("click",function(event){
  const button=event.target.closest("button");
  if(!button)return;
  if(button.matches("[data-centre-free-info]")){
   toggleFreeInfo(button.id==="bc-free-info-toggle"?!freeInfoOpen:false);
   if(!freeInfoOpen && button.id!=="bc-free-info-toggle")$("bc-free-info-toggle")?.focus();
   return;
  }
  if(button.matches("[data-centre-injury-info]")){
   toggleInjuryInfo(button.id==="bc-injury-info-toggle"?!injuryInfoOpen:false);
   if(!injuryInfoOpen&&button.id!=="bc-injury-info-toggle")$("bc-injury-info-toggle")?.focus();
   return;
  }
  if(button.matches("[data-centre-photo-credits]")){photoCredits();return;}
  if(button.matches("[data-centre-injury-report]")){openInjuryReport();return;}
  if(button.matches("[data-centre-today]")){selectCentreDay(homeData?.calendar_today);return;}
  if(button.matches("[data-centre-ticker-dir]")){
   const host=$("bc-ticker-games"),card=host.querySelector(".bc-ticker-card");
   if(card)host.scrollBy({left:Number(button.dataset.centreTickerDir)*(card.offsetWidth+11)});
   return;
  }
  if(button.matches("[data-centre-choose-date],[data-centre-open-date]")){
   const input=$("bc-desktop-date");
   if(input){
    input.focus();
    if(typeof input.showPicker==="function"){try{input.showPicker();}catch(_){}}
    else input.click();
   }
   return;
  }
  if(button.matches("[data-centre-next-fixture]")){
   const next=window.HoopzaroCentreDesktop.analysis(homeData,selectedDay).next;
   if(next)selectCentreDay(next.day);return;
  }
  if(button.matches("[data-centre-analysis],[data-centre-analysis-next]")){
   const {game,next}=window.HoopzaroCentreDesktop.analysis(homeData,selectedDay);
   const fixture=game||next;
   if(fixture&&String(fixture.id)===button.dataset.fixtureId)api?.openAnalysis?.(fixture);
   else renderGames(homeData);
   return;
  }
  if(button.matches("[data-centre-form-toggle]")){
   teamPickerOpen=!teamPickerOpen;
   renderFormPicker(homeData);
   return;
  }
  const team=button.getAttribute("data-centre-favorite");
  if(team!==null){event.stopPropagation();toggleTeamFavorite(team);return;}
  const leader=button.getAttribute("data-centre-free-key");
  if(leader!==null){openFreeLeader(leader);return;}
  const freeProps=button.getAttribute("data-centre-free-props");
  if(freeProps!==null){
   const row=highlights(homeData).find(p=>p.detail_key===freeProps);
   if(!row||!api.search)return;
   const used=usedFreeReferral();
   if(used&&used.leaderKey!==freeProps){premium();return;}
   const query=freeReferralQuery(row);
   if(!query)return;
   pendingFreeReferral={day:localDay(),leaderKey:freeProps,query:query};
   close();api.search(query);return;
  }
  const nav=button.getAttribute("data-centre-nav");
  const query=button.getAttribute("data-centre-query");
  if(desktop()&&button.closest(".bc-watch")&&api.prepareProps){
   const name=button.querySelector("[data-hoop-player]")?.dataset.hoopPlayer;
   if(query||name){api.prepareProps(query||name);return;}
  }
  if(nav&&api.go){api.go(nav);return}
  if(query&&api.search){api.search(query);return}
  const dayDirection=button.getAttribute("data-centre-day-dir");
  if(dayDirection==="1"||dayDirection==="-1"){changeDay(Number(dayDirection));return}
  if(button.matches("[data-centre-refresh]")){
    setText("bc-data-meta","Sprawdzanie dostępnych aktualizacji danych NBA…");
    if(api.refresh)api.refresh();
    return;
  }
  if(button.matches("[data-centre-premium]")){premium();return}
  if(button.matches("[data-centre-all-games]")){
   if(desktop()&&api?.goSchedule)api.goSchedule(selectedDay);
   else showSchedule();
   return;
  }
  if(button.matches("[data-centre-close]")){close();return}
  const row=button.getAttribute("data-centre-row");
  if(row!=null){
    const game=renderedDayRows[Number(row)];
    if(desktop()&&game&&!unavailableLabel(game)&&api?.openGame?.(game))return;
    gameDetails(game);return
  }
  const idx=button.getAttribute("data-centre-game");
  if(idx!=null){
    const game=homeData?.ticker?.[Number(idx)];
    if(desktop()&&game&&api?.openGame?.(game))return;
    gameDetails(game);return
  }
 });
 $("bc-dialog").addEventListener("click",ev=>{if(ev.target===$("bc-dialog"))close()});
 document.addEventListener("click",ev=>{
  if(teamPickerOpen && !ev.target.closest("#bestbets-centre .bc-team-panel")){
   teamPickerOpen=false;renderFormPicker(homeData);
  }
  if(freeInfoOpen&&!ev.target.closest("#bc-free-info-backdrop .bc-free-info-popup") &&
     !ev.target.closest("#bc-free-info-toggle"))toggleFreeInfo(false);
  if(injuryInfoOpen&&!ev.target.closest("#bc-injury-info-backdrop .bc-free-info-popup") &&
     !ev.target.closest("#bc-injury-info-toggle"))toggleInjuryInfo(false);
 });
 // The close button is outside the Centrum click delegate after the popup is moved.
 $("bc-free-info-popup")?.addEventListener("click",ev=>{
  if(ev.target.closest("[data-centre-free-info]")){
   toggleFreeInfo(false);$("bc-free-info-toggle")?.focus();
  }
 });
 $("bc-injury-info-popup")?.addEventListener("click",ev=>{
  if(ev.target.closest("[data-centre-injury-info]")){
   toggleInjuryInfo(false);$("bc-injury-info-toggle")?.focus();
  }
 });
 document.addEventListener("keydown",ev=>{
  if(ev.key!=="Escape")return;
  if(freeInfoOpen){
   toggleFreeInfo(false);
   $("bc-free-info-toggle")?.focus();
  }else if(injuryInfoOpen){
   toggleInjuryInfo(false);
   $("bc-injury-info-toggle")?.focus();
  }else if(teamPickerOpen){
   teamPickerOpen=false;renderFormPicker(homeData);
   $("bc-form-toggle")?.focus();
  }else if(!$("bc-dialog").hidden)close();
 });
}
function useLocale(language,locale){
 if(preferences.language===language)return;
 preferences={language,locale};lastHomeSignature=null;
}
window.BestBetsCentre={init:init,render:renderHome,openPremium:premium,recordFreePropsResult:recordFreePropsResult,updateDesktopForm,useLocale};
window.addEventListener("hoopzaro:favorites-changed",()=>{
 restoreTeamFavorites();if(homeData)renderForm(homeData);
});
})();
