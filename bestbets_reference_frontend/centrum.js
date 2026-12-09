/* BestBets Centrum: real ESPN/NBA schedule only, no simulated fixtures or probabilities.
   This module is isolated from the approved Player Props rendering and sizing. */
(function(){
"use strict";
let api=null,homeData=null,selectedDay="",pendingDay="";
let preferences={language:"pl",locale:"pl-PL"};
const desktop=()=>typeof window.matchMedia==="function"&&!window.matchMedia("(max-width:768px), (max-width:1200px) and (max-height:500px) and (orientation:landscape)").matches;
const dc=(pl,en)=>preferences.language==="en"?en:pl;
let desktopFormPacket=null,desktopAnalysis=null,injuryTeam="",injuryTone="";
function teamRecord(code){
 const row=homeData?.form_options?.find(t=>t.team===code);
 return row?.record_verified===true&&Number.isInteger(row.wins)&&Number.isInteger(row.losses)?row.wins+"–"+row.losses:"—";
}
function desktopTeam(code,uri,winner){
 return '<span class="bc-gteam'+(winner?' bc-winner':'')+'">'+logo(code,uri)+
 '<span class="bc-team-label"><b>'+escapeHtml(code||"NBA")+'</b><small class="bc-desktop-only bc-desktop-record">'+escapeHtml(teamRecord(code))+'</small></span></span>';
}
function desktopHeader(data){
 const el=$("bc-desktop-summary");if(!el)return;
 const day=data?.calendar_today||dayFromTimestamp(new Date().toISOString());
 const helper=window.HoopzaroCentreDesktop;
 const verified=helper.complete(data,day),rows=verified?helper.games(data,day):[];
 const count=verified?rows.length:"—",finished=verified?rows.filter(g=>g.state==="final").length:"—";
 const stamp=data?.fetched_at||data?.as_of||"";
 el.innerHTML='<span class="bc-desktop-kpi"><b>'+count+'</b>'+dc("Mecze dzisiaj","Games today")+'</span>'+
 '<span class="bc-desktop-kpi"><b>'+finished+'</b>'+dc("Zakończone dzisiaj","Final today")+'</span>'+
 '<span class="bc-desktop-updated"><strong>'+escapeHtml(displayDay(day))+'</strong><span>'+
 escapeHtml(data?.stale?dc("Dane opóźnione","Delayed data"):data?.error?dc("Dane niedostępne","Data unavailable"):dc("Aktualizacja","Updated")+(stamp?" · "+stamp:""))+'</span></span>';
}
function renderDesktopAnalysis(data){
 const el=$("bc-desktop-analysis");if(!el)return;
 desktopAnalysis=window.HoopzaroCentreDesktop.analysis(data,selectedDay);
 const {state,game,next}=desktopAnalysis;
 const head='<h3><span aria-hidden="true">◇</span> '+dc("Spotkanie do analizy","Game to analyze")+'</h3>';
 if(game){
  el.innerHTML=head+'<div class="bc-desktop-analysis-line">'+desktopTeam(game.away,game.away_logo,false)+
   '<strong>VS</strong>'+desktopTeam(game.home,game.home_logo,false)+
   '<button type="button" class="bc-desktop-button" data-centre-analysis>'+dc("Otwórz Simulation Lab ›","Open Simulation Lab ›")+'</button></div>'+
   '<div class="bc-desktop-analysis-note">'+escapeHtml(displayDay(game.day))+' · '+escapeHtml(localTime(game.start))+' · '+dc("Analiza przedmeczowa · Premium","Pregame analysis · Premium")+'</div>';
  return;
 }
 const message=state==="finished"?dc("Wszystkie spotkania z tej daty zostały zakończone.","All games on this date have finished."):
  state==="empty"?dc("Brak zaplanowanych spotkań w tym dniu.","No games scheduled on this date."):
  state==="live"?dc("Brak spotkań przed rozpoczęciem. Model nie jest aktualizowany na żywo.","No pregame fixtures. The model is not updated live."):
  dc("Brak potwierdzonego meczu przed rozpoczęciem.","No verified pregame fixture.");
 el.innerHTML=head+'<div class="bc-desktop-analysis-note" role="status">'+message+'</div><div class="bc-desktop-analysis-line">'+
  '<button type="button" class="bc-desktop-button" data-centre-choose-date>'+dc("Wybierz inną datę","Choose a date")+'</button>'+
  (next?'<button type="button" class="bc-desktop-button" data-centre-next-fixture>'+dc("Najbliższy dostępny: ","Next available: ")+escapeHtml(next.away+" – "+next.home+" · "+displayDay(next.day))+'</button>':'')+'</div>';
}
function desktopFormMarkup(team){
 if(!window.HoopzaroCentreDesktop)return "";
 const form=window.HoopzaroCentreDesktop.recentForm(desktopFormPacket,team);
 if(!form)return '<span class="bc-desktop-only bc-desktop-form">'+dc("L5: brak danych","L5: unavailable")+'</span>';
 const number=v=>new Intl.NumberFormat(preferences.locale,{minimumFractionDigits:1,maximumFractionDigits:1}).format(v);
 return '<span class="bc-desktop-only bc-desktop-form"><span><span class="bc-desktop-form-outcomes">'+form.outcomes.map(v=>
 '<b class="'+(v==="L"?"loss":"")+'">'+v+'</b>').join("")+'</span><small>'+dc("Próba ","Sample ")+form.n+'/5'+(form.stale?" · "+dc("opóźnione","delayed"):form.partial?" · "+dc("częściowa","partial"):"")+'</small></span>'+
 '<span class="bc-desktop-form-stats"><span>'+dc("Śr. pkt / strac.","Avg for / against")+'</span><strong>'+number(form.points)+' / '+number(form.allowed)+'</strong></span>'+
 '<span class="bc-desktop-form-streak">'+dc("Seria","Streak")+'<br><strong>'+escapeHtml(form.streak)+'</strong></span></span>';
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
 picker.addEventListener("change",()=>selectCentreDay(picker.value));
 const today=document.createElement("button");today.type="button";today.className="bc-desktop-only bc-desktop-button";today.dataset.centreToday="";centre.querySelector(".bc-calendar-tools").appendChild(today);
 const filters=document.createElement("span");filters.className="bc-desktop-only bc-desktop-injury-filters";filters.innerHTML='<select id="bc-desktop-injury-team" class="bc-desktop-filter"></select><select id="bc-desktop-injury-tone" class="bc-desktop-filter"></select>';
 centre.querySelector(".bc-injury-panel .bc-small-head").appendChild(filters);
 filters.addEventListener("change",()=>{injuryTeam=$("bc-desktop-injury-team").value;injuryTone=$("bc-desktop-injury-tone").value;renderInjuryWatch(homeData);});
 const analysis=document.createElement("div");analysis.className="bc-desktop-only bc-desktop-analysis";analysis.id="bc-desktop-analysis";centre.querySelector(".bc-lock-preview").appendChild(analysis);
 // All desktop enhancements are reversible on viewport changes. The old
 // mobile layout and date fallback remain untouched.
 const mq=window.matchMedia("(max-width:768px), (max-width:1200px) and (max-height:500px) and (orientation:landscape)");
 mq.addEventListener?.("change",()=>{if(homeData){renderGames(homeData);renderInjuryWatch(homeData);renderForm(homeData);}});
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
 return new Intl.DateTimeFormat(preferences.locale,{weekday:"short",day:"numeric",month:"short",timeZone:"UTC"}).format(d);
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
const t=(key,values)=>window.HoopzaroI18n.translate(key,preferences,values);
const copy=(key,values)=>escapeHtml(t(key,values));
function logo(code,uri) {
 uri=window.hzResolveTeamLogo?.(uri)||"";
 if(typeof uri==="string" && uri.startsWith("data:image/png;base64,"))
   return '<img alt="" src="'+uri+'" loading="lazy">';
 // Deliberate brand-neutral monogram if an image is missing or delayed.
 return '<span class="bc-team-monogram" aria-hidden="true">'+
   escapeHtml(String(code||"NBA").slice(0,2))+'</span>';
}
function teamLogoUri(code){
 const list=Array.isArray(homeData?.form_options)?homeData.form_options:[];
 const row=list.find(item=>item.team===code);
 return row?.logo||"";
}
function teamBadge(code){
 const uri=window.hzResolveTeamLogo?.(teamLogoUri(code))||"";
 return '<span class="bc-free-team">'+
   (typeof uri==="string"&&uri.startsWith("data:image/png;base64,")?'<img src="'+uri+'" alt="" loading="lazy">':"")+
   '<strong>'+escapeHtml(code||"NBA")+'</strong></span>';
}
function localTime(iso){
 if(!iso)return "—";
 const d=new Date(iso);
 if(!Number.isFinite(d.getTime()))return "—";
 return window.HoopzaroI18n?.displayTime(iso,{calendarZone:"Europe/Warsaw"})??new Intl.DateTimeFormat(preferences.locale,{hour:"2-digit",minute:"2-digit"}).format(d);
}
function status(g){
 if(g.state==="live")return '<b class="bc-gstatus live">'+copy("scheduleLiveBadge")+'</b>';
 if(g.state==="final")return '<span class="bc-gstatus">'+copy("scheduleFinalBadge")+'</span>';
 if(desktop()&&g.state==="postponed")return '<span class="bc-gstatus">'+dc("Przełożony","Postponed")+'</span>';
 if(desktop()&&g.state==="canceled")return '<span class="bc-gstatus">'+dc("Odwołany","Canceled")+'</span>';
 return '<span class="bc-gstatus">'+escapeHtml(localTime(g.start))+'</span>';
}
function scoreboard(g) {
 if(g.state==="live"||g.state==="final"){
   if(g.home_score!=null && g.away_score!=null)
      return escapeHtml(String(g.away_score)+"–"+String(g.home_score));
 }
 return "vs";
}
function shortTeam(code,src){
 return logo(code,src)+'<b>'+escapeHtml(code||"NBA")+'</b>';
}
function tickerLogo(code,uri){
 uri=window.hzResolveTeamLogo?.(uri)||"";
 const safe=typeof uri==="string"&&/^data:image\/png;base64,[A-Za-z0-9+/=]+$/.test(uri);
 return '<span class="bc-ticker-team-mark">'+(safe
  ?'<img src="'+uri+'" alt="" loading="lazy">'
  :'<b>'+escapeHtml(String(code||"NBA").slice(0,3))+'</b>')+'</span>';
}
function tickerDay(iso){
 const date=new Date(iso);
 if(!Number.isFinite(date.getTime()))return t("centreUpcoming");
 const today=new Date();
 if(date.toDateString()===today.toDateString())return t("centreTickerToday");
 const tomorrow=new Date(today);tomorrow.setDate(today.getDate()+1);
 if(date.toDateString()===tomorrow.toDateString())return t("centreTickerTomorrow");
 return new Intl.DateTimeFormat(preferences.locale,{day:"numeric",month:"short"}).format(date);
}
function liveQuarter(statusText){
 const raw=String(statusText||"");
 const match=raw.match(/\bQ([1-4])\b/i)||raw.match(/\b([1-4])(?:st|nd|rd|th)\b/i);
 if(!match)return {label:raw||t("centreInProgress"),progress:null};
 const q=Number(match[1]);
 const clock=raw.match(/(\d{1,2}):(\d{2})/);
 const minutes=clock?Number(clock[1])+Number(clock[2])/60:0;
 const elapsed=(q-1)*12+(clock?Math.max(0,12-minutes):0);
 return {label:t("centreQuarter",{quarter:q})+(clock?" · "+clock[0]:""),progress:clock?Math.max(4,Math.min(100,Math.round(elapsed/48*100))):null};
}
function renderTicker(data){
 const host=$("bc-ticker-games");
 if(!host)return;
 const games=(data&&Array.isArray(data.ticker))?data.ticker.slice(0,5):[];
 const liveCount=games.filter(g=>g.state==="live").length;
 const indicator=$("bc-ticker-live-indicator");
 if(indicator){
  indicator.textContent=liveCount?t("centreLiveCount",{count:liveCount}):games.some(g=>g.state==="scheduled")?t("centreTickerSchedule"):games.length?t("centreRecentScores"):t("centreNoGames");
  indicator.classList.toggle("is-live",liveCount>0);
 }
 if(!games.length){
  host.innerHTML='<div class="bc-ticker-loading">'+(data&&data.error
    ? t("centreTickerFailure")
    : t("centreTickerEmpty"))+'</div>';
  return;
 }
 host.innerHTML=games.map((g,i)=>{
  const live=g.state==="live",final=g.state==="final";
  const away=escapeHtml(g.away||"NBA"),home=escapeHtml(g.home||"NBA");
  const marks=tickerLogo(g.away,g.away_logo)+tickerLogo(g.home,g.home_logo);
  const quarter=liveQuarter(g.status);
  const top=live
   ?'<span class="bc-ticker-team-marks">'+marks+'</span><span class="bc-ticker-live-label"><span></span> '+copy("scheduleLiveBadge")+'</span>'
   :'<span class="bc-ticker-team-marks">'+marks+'</span><span class="bc-ticker-time">'+escapeHtml(final?t("scheduleFinalBadge"):localTime(g.start))+'</span>';
  const score=live||final
   ?away+' <span class="bc-ticker-score">'+escapeHtml(scoreboard(g))+'</span> '+home
   :away+' <span class="bc-ticker-vs">–</span> '+home;
  const caption=live?quarter.label:final?t("centreFinalScore"):tickerDay(g.start);
  const progress=live&&quarter.progress!=null
   ?'<span class="bc-ticker-progress" role="progressbar" aria-label="'+copy("centreProgressLabel")+'" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+quarter.progress+'"><i style="width:'+quarter.progress+'%"></i></span>':'';
  return '<button type="button" class="bc-ticker-card'+(live?' live':final?' final':' upcoming')+'" data-centre-game="'+i+'" aria-label="'+copy("scheduleDetailsPair",{away:g.away||"NBA",home:g.home||"NBA"})+'">'+
    '<span class="bc-ticker-card-top">'+top+'</span><strong>'+score+'</strong><small>'+escapeHtml(caption)+'</small>'+progress+'</button>';
 }).join("");
}
function renderGames(data){
 const host=$("bc-games-list");if(!host)return;
 renderedDayRows=[];
 const today=data?.calendar_today||
    (data?.games?.[0]&&dayOfGame(data.games[0]))||dayFromTimestamp(new Date().toISOString());
 if(!selectedDay)selectedDay=data?.calendar_requested_day||today;
 const dateLabel=$("bc-selected-day");
 if(dateLabel){
  dateLabel.textContent=displayDay(selectedDay);
  dateLabel.title=selectedDay+(selectedDay===today?t("centreTodayDateSuffix"):"");
 }
 const mobileDateLabel=$("hz-mobile-day-label");
 if(mobileDateLabel){
  mobileDateLabel.textContent=new Intl.DateTimeFormat(preferences.locale,{
   weekday:"long",day:"numeric",month:"long",timeZone:"UTC"
  }).format(new Date(selectedDay+"T12:00:00Z"));
 }
 const picker=$("bc-desktop-date"),todayButton=document.querySelector("[data-centre-today]");
 if(picker){picker.value=selectedDay;picker.min=offsetDay(today,-366);picker.max=offsetDay(today,366);
 picker.setAttribute("aria-label",dc("Wybierz datę meczów (Europe/Warsaw)","Select game date (Europe/Warsaw)"));
 picker.title=dc("Daty terminarza: Europe/Warsaw","Schedule dates: Europe/Warsaw");}
 if(todayButton)todayButton.textContent=dc("Dzisiaj","Today");
 desktopHeader(data);renderDesktopAnalysis(data);
 const day=loadedGames(data,selectedDay);
 if(day.known && pendingDay===selectedDay)pendingDay="";
 const title=host.closest(".bc-panel").querySelector(".bc-panel-title");
 if(title)title.setAttribute("aria-label",t("centreGamesDayLabel",{day:selectedDay}));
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
     ?copy("centreLoadingGamesDay",{day:selectedDay})
     :t("centreChooseDate"))+'</div>';
  return;
 }
 const fallback=desktop()||day.games.length?null:nextGameOnEmptyDay(data,selectedDay,today);
 const games=fallback?[fallback]:day.games;
 if(!games.length){
  host.innerHTML='<div class="bc-muted">'+(day.error
    ?(preferences.language==="pl"?escapeHtml(day.error):copy("centreScheduleFailure"))
    :data?.error?t("centreScheduleFailure")
    :copy("centreDateNoGames",{day:selectedDay}))+'</div>';
  return;
 }
 renderedDayRows=games.slice(0,20);
 const fallbackDay=fallback?dayOfGame(fallback):"";
 const note=fallback?'<div class="bc-muted">'+copy("centreNextGameNote",{selected:displayDay(selectedDay),next:displayDay(fallbackDay),date:fallbackDay})+'</div>':"";
 if(fallback&&title)title.setAttribute("aria-label",t("centreNextGameLabel",{selected:selectedDay,next:fallbackDay}));
 host.innerHTML=note+renderedDayRows.map((g,i)=>{
   const scored=(g.state==="final"||g.state==="live");
   const valid=(g.away_score!=null && g.home_score!=null);
   const result=scored
     ?'<span class="bc-row-score'+(g.state==="live"?' live':'')+'" title="'+copy("centreScoreLabel",{away:g.away,home:g.home})+'">'+
        (valid?escapeHtml(String(g.away_score)+" : "+String(g.home_score)):"—")+'</span>'
     :'<span class="bc-mini-btn">'+(desktop()&&(g.state==="canceled"||g.state==="postponed")?dc("Szczegóły ›","Details ›"):copy("centreGamePreview"))+'</span>';
   return '<button class="bc-game" type="button" data-centre-row="'+i+'">'+
    (desktop()?desktopTeam(g.away,g.away_logo,g.state==="final"&&valid&&g.away_score>g.home_score):'<span class="bc-gteam">'+shortTeam(g.away,g.away_logo)+'</span>')+
    (desktop()?desktopTeam(g.home,g.home_logo,g.state==="final"&&valid&&g.home_score>g.away_score):'<span class="bc-gteam">'+shortTeam(g.home,g.home_logo)+'</span>')+
    status(g)+result+'</button>';
 }).join("");
}
function renderFinals(data){
 const host=$("bc-finals");if(!host)return;
 const games=data&&Array.isArray(data.finals)?data.finals.slice(0,2):[];
 if(!games.length){host.innerHTML='<div class="bc-muted">'+(data&&data.error
   ?t("centreScoresUnavailable")
   :t("centreScoresEmpty"))+'</div>';return}
 host.innerHTML=games.map(g=>
   '<div class="bc-result">'+
   '<span>'+logo(g.away,g.away_logo)+' '+escapeHtml(g.away)+'</span>'+
   '<strong>'+scoreboard(g)+'</strong>'+
   '<span>'+escapeHtml(g.home)+' '+logo(g.home,g.home_logo)+'</span>'+
   '<span class="bc-result-time">'+copy("scheduleFinalBadge")+'</span></div>'
 ).join("");
}

function injuryRow(p){
 const avatar=freeAvatar(p,true).replace('bc-free-avatar','bc-free-avatar bc-injury-avatar');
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
 if(source)source.textContent=report?.stale?t("centreInjurySourceStale"):'ESPN · NBA';
 renderDesktopFilters(rows);
 const visible=desktop()?rows.filter(p=>(!injuryTeam||p.team===injuryTeam)&&(!injuryTone||p.tone===injuryTone)):rows;
 const signature=JSON.stringify([preferences.language,visible,report?.available,report?.stale,desktop()]);
 if(signature===injuryRenderSignature)return;
 injuryRenderSignature=signature;
 const scrollTop=host.scrollTop;
 if(!report || report.available!==true){
  host.innerHTML='<div class="bc-muted">'+copy("centreInjuryUnavailable")+'</div>';
 }else if(!rows.length){
  host.innerHTML='<div class="bc-muted">'+copy("centreInjuryEmpty")+'</div>';
 }else{
  host.innerHTML=visible.length?visible.map(injuryRow).join(''):'<div class="bc-muted">'+dc("Brak wpisów pasujących do filtrów.","No entries match the filters.")+'</div>';
  host.scrollTop=scrollTop;
  if(homeData?.free_photos_enabled===true)window.HoopzaroPortraits?.observe(host);
 }
}
function renderInjuryReport(){
 const report=homeData?.injury_watch;
 const rows=Array.isArray(report?.rows)?report.rows:[];
 setText('bc-dialog-title',t("centreInjuryReportTitle"));
 const age=report?.as_of?new Date(report.as_of):null;
 const asOf=age&&Number.isFinite(age.getTime())
  ?t("centreInjuryFetched",{time:window.HoopzaroI18n?.displayTime(report.as_of,{day:"2-digit",month:"2-digit"})??
    new Intl.DateTimeFormat(preferences.locale,{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(age)})
  :'';
 const message=report?.available===true
  ?t("centreInjuryReported")+asOf+(report.stale?t("centreInjuryReportStale"):'')+t("centreInjuryCanChange")
  :t("centreInjuryOfficialFallback");
 const list=report?.available===true?(rows.length?rows.map(injuryRow).join(''):
  '<div class="bc-muted">'+copy("centreInjuryReportEmpty")+'</div>'):'';
 const body=$('bc-dialog-body');
 body.innerHTML='<p class="bc-injury-report-intro">'+escapeHtml(message)+'</p>'+
  '<div class="bc-injury-report-list">'+list+'</div>'+
  '<a class="bc-injury-official" href="https://official.nba.com/nba-injury-report-2026-27-season/" target="_blank" rel="noopener noreferrer">'+copy("centreOfficialInjuryReport")+'</a>';
 if(homeData?.free_photos_enabled===true)window.HoopzaroPortraits?.observe(body);
}
function openInjuryReport(){
 presentDialog(renderInjuryReport,"injury");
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
   '" aria-label="'+(selected?copy("centreRemoveFavoriteTeam",{team}):copy("centreAddFavoriteTeam",{team}))+
   '" title="'+(selected?t("centreRemoveFavorite"):t("centreAddFavorite"))+'">'+(selected?'★':'☆')+'</button>';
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
   '<div class="bc-form-picker-head"><strong>'+copy("centreChooseTeamPicker")+'</strong>'+
   '<span>'+copy("centreFavoritesCount",{count:favoriteTeams.length})+'</span></div>'+
   '<div class="bc-form-picker-hint" id="bc-form-picker-hint">'+copy("centreFavoriteGuide")+'</div>'+
   '<div class="bc-form-picker-list" role="group" aria-label="'+copy("centreAllTeams")+'">'+
   (catalog.length?catalog.map(team=>{
    const sample=Number(team.sample)||0;
    const known=team.record_verified===true || (!data?.form_period && sample>0);
    const recent=known?copy("centreSeasonRecord",{season:data?.form_period||'NBA',wins:team.wins,losses:team.losses}):
      t("centreNoSeasonRecord");
    return '<div class="bc-form-option'+(favoriteTeams.includes(team.team)?' is-favorite':'')+'">'+
      logo(team.team,team.logo)+
      '<span class="bc-form-option-label"><strong>'+escapeHtml(team.name||team.team)+'</strong>'+
      '<small>'+escapeHtml(team.team)+' · '+recent+'</small></span>'+
      favoriteStar(team.team)+'</div>';
   }).join(""):'<div class="bc-muted">'+copy("centreTeamsUnavailable")+'</div>')+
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
  host.innerHTML='<div class="bc-muted">'+copy("centreEmptyForm")+'</div>';
 }else{
  host.innerHTML=visible.map(team=>{
   const sample=Number(team.sample)||0;
   const known=team.record_verified===true || (!data?.form_period && sample>0);
   return '<div class="bc-team-form">'+logo(team.team,team.logo)+
    '<strong>'+escapeHtml(team.team)+'</strong>'+
    '<span class="bc-form-record">'+(known?copy("centreRecord",{wins:team.wins,losses:team.losses}):copy("centreNoData"))+'</span>'+
    '<i>'+(known?copy("centreGameSample",{count:sample}):'—')+'</i>'+desktopFormMarkup(team.team)+
    favoriteStar(team.team)+'</div>';
  }).join("");
 }
 const note=document.querySelector("#bestbets-centre .bc-team-panel .bc-panel-note");
 if(note && data?.form_period){
  note.textContent=data.form_available
    ?t(data.form_stale?"centreSeasonStale":"centreSeasonFavorites",{season:data.form_period})
    :t("centreSeasonUnavailable",{season:data.form_period});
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
   hint.textContent=t("centreTooManyFavorites");
   hint.classList.add("bc-form-limit");
  }else{
   const toggle=$("bc-form-toggle");
   if(toggle){teamPickerOpen=true;renderFormPicker(homeData);}
   const message=$("bc-form-picker-hint");
   if(message){message.textContent=t("centreFavoritesLimitReached");message.classList.add("bc-form-limit");}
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
   watch.innerHTML='<div class="bc-muted">'+copy("centrePlayersUnavailable")+'</div>';
   return;
 }
 const initial=p=>String(p.name).trim().split(/\\s+/).map(n=>n[0]||"").slice(0,2).join("").toUpperCase();
 const sampleLine=p=>Math.max(.5,Math.floor(Number(p.value))-.5).toFixed(1);
 const query=p=>p.name+" over "+sampleLine(p)+" "+mappers[p.market];
 const safeQuery=p=>escapeHtml(query(p));
 watch.innerHTML=real.map(p=>
  '<button type="button" data-centre-query="'+safeQuery(p)+'" title="'+copy("centreSampleLineTitle")+'">'+
  freeAvatar(p,false,true).replace('bc-free-avatar','bc-free-avatar bc-watch-avatar')+
  '<span class="bc-watch-name">'+escapeHtml(p.name)+'</span>'+positionBadge(p,'bc-watch-position')+teamBadge(p.team)+
  '<span class="bc-watch-chevron">›</span></button>').join("");
}
let pendingFreeLeaderKey=null, freeRenderSignature="",freeInfoOpen=false,injuryInfoOpen=false;
const freeLabels={PTS:"centrePointsLeader",REB:"centreReboundsLeader",AST:"centreAssistsLeader"};
function freeReferralQuery(p){
 const markets={PTS:"points",REB:"rebounds",AST:"assists"};
 const value=Number(p.value);
 if(!markets[p.market]||!Number.isFinite(value)||value<=0)return "";
 return p.name+" over "+Math.max(.5,Math.floor(value)-.5).toFixed(1)+" "+markets[p.market];
}
function referralButton(p,verified){
 if(!verified||!freeReferralQuery(p))return "";
 return '<div class="bc-free-referral"><span>'+copy("centreSampleLineHelp")+'</span>'+
  '<button type="button" data-centre-free-props="'+escapeHtml(p.detail_key)+'">'+copy("centreOpenProps")+'</button></div>';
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
 return knownPositions.has(position)?'<span class="bc-pos-badge '+extraClass+'" title="'+copy("centrePlayerPosition")+'">'+escapeHtml(position)+'</span>':"";
}
function freeAvatar(p,studioOnly=false,identity=false){
 const id=/^\d{1,20}$/.test(String(p.athlete_id||""))?String(p.athlete_id):"";
 const nbaId=/^\d{1,20}$/.test(String(p.nba_id||""))?String(p.nba_id):"";
 return '<span class="bc-player-circle bc-free-avatar'+(identity?' bc-identity-avatar':'')+'" data-hoop-player="'+escapeHtml(p.name||"")+
  '" data-hoop-team="'+escapeHtml(p.team||'')+
  '" data-hoop-id="'+escapeHtml(id)+'" data-hoop-nba-id="'+escapeHtml(nbaId)+
  '"'+(studioOnly?' data-hoop-studio-only="true"':'')+'><span>'+escapeHtml(initials(p))+'</span></span>';
}
function renderFreeLeaders(data){
 const host=document.querySelector(".bc-pick-list");if(!host)return;
 const rows=Array.isArray(data?.free_leaders)?data.free_leaders:[];
 const signature=JSON.stringify([preferences.language,rows,data?.free_leader_day,data?.free_warning,data?.free_photos_enabled]);
 if(signature===freeRenderSignature)return;
 freeRenderSignature=signature;
 if(!data?.free_leader_day || data?.free_warning){
  host.innerHTML='<div class="bc-muted">'+(data?.free_warning?(preferences.language==="pl"?escapeHtml(data.free_warning):copy("centreLeadersUnverified")):copy("centreNoLeaders"))+'</div>';return;
 }
 host.innerHTML=Object.keys(freeLabels).map(market=>{
  const p=rows.find(r=>r.market===market && /^[0-9a-f]{64}$/.test(r.detail_key||""));
  if(!p)return '<div class="bc-pick bc-free-missing"><span class="bc-pick-tag">'+market+
    '</span><span>'+copy("centreMissingMarket",{market,date:data.free_leader_day})+'</span></div>';
  return '<button class="bc-pick" type="button" data-centre-free-key="'+p.detail_key+
    '" title="'+escapeHtml(p.name)+' · '+copy(freeLabels[market])+
    (p.tie_count>1?' ('+copy("centreTied")+')':'')+' — '+copy("centreCompletedGames")+'">'+freeAvatar(p,false,true)+
    '<span class="bc-pick-info"><span class="bc-name-line"><strong>'+escapeHtml(p.name)+'</strong>'+positionBadge(p)+'</span><small>'+copy(freeLabels[market])+
    ' · '+escapeHtml(p.value)+' '+market+(p.tie_count>1?' · '+copy("centreTied"):'')+'</small></span>'+
    '<span class="bc-pick-tag">'+market+'</span><span class="bc-desktop-only bc-desktop-leader"><b>'+escapeHtml(p.value)+'</b>'+market+'</span><span class="bc-pick-explain">'+teamBadge(p.team)+' vs '+
    teamBadge(p.opponent)+'<br><i>'+escapeHtml(p.date)+' NBA/ET</i></span>'+
    '<span class="bc-mini-btn">'+copy("centreDetails")+'</span></button>';
 }).join("");
}
function freeDetailsBody(p,stats,note,verified=false){
 return '<div class="bc-free-heading">'+freeAvatar(p,false,true)+'<div><strong>'+escapeHtml(p.name)+
  '</strong><div class="bc-free-match">'+teamBadge(p.team)+' vs '+teamBadge(p.opponent)+
  ' · '+escapeHtml(p.date)+' NBA/ET</div></div></div><div class="bc-free-stats">'+
  ["PTS","REB","AST","3PM"].map(key=>'<div class="bc-free-stat"><strong>'+escapeHtml(stats?.[key]??"—")+
  '</strong><span>'+key+'</span></div>').join("")+'</div><p class="bc-free-note" role="status">'+escapeHtml(note)+
  '</p>'+referralButton(p,verified)+'<div class="bc-free-premium"><strong>'+copy("centreMorePremium")+'</strong>'+
  '<span>'+copy("centrePremiumFeatures")+'</span>'+
  '<button type="button" data-centre-premium>'+copy("centrePremiumSoon")+'</button></div>';
}
function showFreeDetails(p,stats,note,verified=false){
 presentDialog(()=>{
  setText("bc-dialog-title",t("centrePlayerPerformance",{player:p.name}));
  $("bc-dialog-body").innerHTML=freeDetailsBody(p,stats,note(),verified);
 },"free",false);
}
function openFreeLeader(key){
 const leader=(homeData?.free_leaders||[]).find(p=>p.detail_key===key);
 if(!leader)return;
 pendingFreeLeaderKey=key;
 showFreeDetails(leader,null,()=>t("centreLoadingStats"));
 $("bc-dialog").querySelector(".bc-dialog-close").focus();
 if(api.leaderDetails)api.leaderDetails(key);
}
function renderFreeLeaderDetails(reply){
 if(!reply||!pendingFreeLeaderKey||reply.key!==pendingFreeLeaderKey)return;
 const leader=(homeData?.free_leaders||[]).find(p=>p.detail_key===pendingFreeLeaderKey);
 pendingFreeLeaderKey=null;
 if(!leader){modal(()=>t("centreGameStats"),()=>t("centreLeaderListChanged"));return;}
 const p=reply.data;
 const valid=p?.verified===true && p.athlete_id===leader.athlete_id && p.date===leader.date &&
   ["PTS","REB","AST","3PM"].every(k=>Number.isInteger(p[k])&&p[k]>=0);
 if(reply.error||!valid){
  showFreeDetails(leader,null,()=>preferences.language==="pl"&&reply.error?String(reply.error):t("centreStatsUnavailable"));
  return;
 }
 showFreeDetails(leader,p,()=>(p.stale?t("centreStatsStale"):"")+t("centreStatsVerified"),true);
}
function renderSimulationPreview(data){
 const box=document.querySelector(".bc-lock-teams");
 if(!box)return;
 const teams=box.querySelectorAll(":scope > span");
 if(teams.length<2)return;
 const games=Array.isArray(data&&data.games)?data.games:[];
 const g=games.find(x=>x.state==="scheduled") || games[0];
 teams[0].textContent=g?g.away:"—";
 teams[1].textContent=g?g.home:"—";
}
function setText(id,v){const e=$(id);if(e)e.textContent=v}
let lastHomeSignature=null;
function coverageMessage(coverage){
 if(!coverage)return t("centreSelectedPeriod");
 if(desktop())coverage=coverage.replace(/(\d{4})(\d{2})(\d{2})/g,"$1-$2-$3");
 if(preferences.language==="pl")return coverage;
 const days=/^Zweryfikowane dni (\d{4}-\d{2}-\d{2})–(\d{4}-\d{2}-\d{2})$/.exec(coverage);
 if(days)return t("centreCoverageDays",{first:days[1],last:days[2]});
 if(coverage==="Źródło zapasowe — bez liderów zawodników")return t("centreCoverageBackup");
 if(coverage==="Brak dostępnych danych")return t("centreNoData");
 return coverage;
}
function dataMessage(data){
 if(data.handshakeTimeout)return t("centreDataError",{error:t("centreHandshakeTimeout")});
 if(data.error)return preferences.language==="pl"?t("centreDataError",{error:data.error}):t("centreSourceUnavailable");
 const fetched=data.fetched_at||data.as_of||"";
 const formatted=window.HoopzaroI18n.displayTime(fetched,{year:"numeric",month:"2-digit",day:"2-digit"});
 return t("centreSourceMeta",{source:data.source||"NBA / ESPN",coverage:coverageMessage(data.coverage),time:formatted??fetched});
}
function renderHome(data,details,next=preferences){
 const languageChanged=next.language!==preferences.language;
 const clockChanged=next.timeZone!==preferences.timeZone||
   next.hourCycle!==preferences.hourCycle||next.formatGameTimes!==preferences.formatGameTimes;
 preferences=next;
 homeData=data;
 // Unrelated Streamlit reruns must retain the live cards, focus and scroll.
 const signature=JSON.stringify(data||null);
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
   button.setAttribute("aria-label",t("centreRefreshLabel"));
   button.title=data?.error?(data.handshakeTimeout?t("centreHandshakeTimeout"):
     preferences.language==="pl"?String(data.error):t("centreSourceUnavailable")):t("centreRefresh");
 }
 const signal=$("bc-source-state");
 if(signal){
   const color=data?(data.error?"#ff9b40":data.stale?"#ffb24a":"#04ee8a"):"#8aa9c5";
   signal.style.color=color;
   signal.textContent=t(data?(data.error?"centreSourceProblem":"centreSourceNBA"):"centreSourceLoading");
 }
 if(languageChanged||clockChanged)renderOpenDialog?.();
 if(!data){
  if(snapshotChanged||languageChanged){renderPlayers(null);renderFreeLeaders(null);}
  setText("bc-data-meta",t("centreLoadingVerified"));
  return;
 }
 if(snapshotChanged||languageChanged){
  renderTicker(data);renderGames(data);renderInjuryWatch(data);
  renderForm(data);renderPlayers(data);renderFreeLeaders(data);
  renderSimulationPreview(data);
 }else if(clockChanged){
  renderTicker(data);renderGames(data);
 }
 // The on-demand details response can arrive without a scoreboard change.
 renderFreeLeaderDetails(details);
 setText("bc-data-meta",dataMessage(data));
}
let renderOpenDialog=null;
function presentDialog(draw,kind="",focus=true){
 const dialog=$("bc-dialog");
 const closeButton=dialog.querySelector(".bc-dialog-close");
 const body=$("bc-dialog-body");
 dialog.classList.toggle("bc-free-detail-dialog",kind==="free");
 dialog.classList.toggle("bc-injury-detail-dialog",kind==="injury");
 if(kind!=="free")pendingFreeLeaderKey=null;
 renderOpenDialog=()=>{
  const previousFocus=document.activeElement;
  const scrollTop=body.scrollTop;
  const reportScroll=body.querySelector(".bc-injury-report-list")?.scrollTop||0;
  dialog.lang=preferences.language;
  closeButton.setAttribute("aria-label",t(kind==="premium"?"premiumPreviewClose":"centreDialogClose"));
  dialog.querySelector(".bc-dialog-ok").textContent=t(kind==="premium"?"premiumPreviewConfirm":"centreDialogConfirm");
  draw();
  body.scrollTop=scrollTop;
  const report=body.querySelector(".bc-injury-report-list");
  if(report)report.scrollTop=reportScroll;
  if(previousFocus&&!previousFocus.isConnected)closeButton.focus({preventScroll:true});
 };
 renderOpenDialog();
 dialog.hidden=false;
 if(focus)closeButton.focus();
}
function modal(title,body,kind){
 presentDialog(()=>{
  setText("bc-dialog-title",title());
  setText("bc-dialog-body",body());
 },kind);
}
function close(){
 pendingFreeLeaderKey=null;
 renderOpenDialog=null;
 $("bc-dialog").hidden=true;
}
function gameDetails(g){
 if(!g)return;
 modal(()=>t("centreGameTitle"),()=>{
  const state=t(g.state==="live"?"centreGameLive":g.state==="final"?"centreGameFinal":"centreGameScheduled");
  const description=state+".\n"+g.away+" vs "+g.home+" · "+dayOfGame(g)+" · "+localTime(g.start);
  const score=g.state!=="scheduled"&&g.away_score!=null&&g.home_score!=null
    ?"\n"+t("centreGameResult",{away:g.away,awayScore:g.away_score,home:g.home,homeScore:g.home_score}):"";
  return description+score+"\n"+t("centreGameSource",{source:homeData?.source||"NBA / ESPN"});
 });
}
function showSchedule(){
 modal(()=>t("centreScheduleTitle"),()=>{
  const list=homeData&&(homeData.all_games||homeData.games)||[];
  return list.length?list.map(g=>g.day+" · "+g.away+" vs "+g.home+" • "+
    (g.state==="live"?t("scheduleLiveBadge"):g.state==="final"?t("centreFinished"):localTime(g.start))).join("\n"):
    t("centreNoSchedule");
 });
}
function premium(){
 api?.premium?.(document.activeElement);
}
function photoCredits(){
 presentDialog(()=>{
  const photos=window.HoopzaroPortraits?.credits()||[];
  setText("bc-dialog-title",t("centrePhotoCredits"));
  const body=$("bc-dialog-body");
  body.innerHTML='<div class="bc-photo-credit-list"><p>'+copy("centreCreditsIntro")+'</p>'+
   (photos.length?'<ul>'+photos.map(p=>'<li>'+escapeHtml(p.artist)+' · '+
    '<a target="_blank" rel="noopener noreferrer" href="'+escapeHtml(p.source)+'">'+copy("centreOriginalPhoto")+'</a> · '+
    '<a target="_blank" rel="noopener noreferrer" href="'+escapeHtml(p.licenseUrl)+'">'+escapeHtml(p.license)+'</a> · '+copy("centreThumbnailCrop")+'</li>').join("")+'</ul>':
    '<p>'+copy("centreNoPhotos")+'</p>')+
    '<p>'+copy("centrePhotoRights")+'</p></div>';
 });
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
   const badge=document.createElement("span");
   badge.id="bc-source-state";badge.textContent=t("centreSourceLoading");
   badge.className="bc-ticker-source-state";
   badge.setAttribute("aria-live","polite");
   tickerHead.appendChild(badge);
   const refresh=document.createElement("button");
   refresh.type="button";refresh.id="bc-refresh";
   refresh.textContent="⟳";
   refresh.className="bc-ticker-refresh";
   refresh.setAttribute("data-centre-refresh","");
   refresh.setAttribute("aria-label",t("centreRefreshLabel"));
   refresh.title=t("centreRefresh");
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
  if(button.matches("[data-centre-choose-date]")){
   const input=$("bc-desktop-date");input?.focus();try{input?.showPicker?.();}catch(_){}return;
  }
  if(button.matches("[data-centre-next-fixture]")){
   const next=window.HoopzaroCentreDesktop.analysis(homeData,selectedDay).next;
   if(next)selectCentreDay(next.day);return;
  }
  if(button.matches("[data-centre-analysis]")){
   const game=window.HoopzaroCentreDesktop.analysis(homeData,selectedDay).game;
   if(game)api?.openAnalysis?.(game);else renderDesktopAnalysis(homeData);return;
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
   const row=(homeData?.free_leaders||[]).find(p=>p.detail_key===freeProps);
   if(!row||!api.prepareProps)return;
   const query=freeReferralQuery(row);
   if(!query)return;
   close();api.prepareProps(query);return;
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
    setText("bc-data-meta",t("centreRefreshing"));
    if(api.refresh)api.refresh();
    return;
  }
  if(button.matches("[data-centre-premium]")){premium();return}
  if(button.matches("[data-centre-all-games]")){showSchedule();return}
  if(button.matches("[data-centre-close]")){close();return}
  const row=button.getAttribute("data-centre-row");
  if(row!=null){
    const game=renderedDayRows[Number(row)];
    if(desktop()&&game&&api?.openGame?.(game))return;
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
window.BestBetsCentre={init:init,render:renderHome,openPremium:premium,updateDesktopForm};
window.addEventListener("hoopzaro:favorites-changed",()=>{
 restoreTeamFavorites();if(homeData)renderForm(homeData);
});
})();
