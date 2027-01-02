/* HOOPZARO Teams: all 30 NBA franchises use the shared team registry.
   Free records must be ESPN-verified. The paid analytics object is supplied
   only by the Streamlit server after a verified account entitlement. */
(function(global){
"use strict";
const $=id=>document.getElementById(id);
const FAV_KEY="bestbets.centrum.favoriteTeams.v1",PAGE_SIZE=6;
// Immutable team identities and conference membership, not sports results.
const DATA=[
 ["ATL","Atlanta Hawks","east","255,91,85","#ff7364"],
 ["BOS","Boston Celtics","east","27,242,164","#27f2a4"],
 ["BKN","Brooklyn Nets","east","200,208,233","#ced9f3"],
 ["CHA","Charlotte Hornets","east","58,210,231","#3ad2e7"],
 ["CHI","Chicago Bulls","east","252,80,113","#fc5071"],
 ["CLE","Cleveland Cavaliers","east","244,172,85","#f4ac55"],
 ["DAL","Dallas Mavericks","west","75,171,255","#4babff"],
 ["DEN","Denver Nuggets","west","255,210,87","#ffd257"],
 ["DET","Detroit Pistons","east","87,143,255","#578fff"],
 ["GSW","Golden State Warriors","west","45,164,255","#2da4ff"],
 ["HOU","Houston Rockets","west","244,89,118","#f45976"],
 ["IND","Indiana Pacers","east","255,200,90","#ffc85a"],
 ["LAC","Los Angeles Clippers","west","87,157,255","#579dff"],
 ["LAL","Los Angeles Lakers","west","204,111,255","#cc6fff"],
 ["MEM","Memphis Grizzlies","west","109,192,255","#6dc0ff"],
 ["MIA","Miami Heat","east","255,127,80","#ff7f50"],
 ["MIL","Milwaukee Bucks","east","59,206,161","#3bcea1"],
 ["MIN","Minnesota Timberwolves","west","102,166,235","#66a6eb"],
 ["NOP","New Orleans Pelicans","west","121,180,250","#79b4fa"],
 ["NYK","New York Knicks","east","255,142,57","#ff8e39"],
 ["OKC","Oklahoma City Thunder","west","24,229,251","#18e5fb"],
 ["ORL","Orlando Magic","east","52,132,255","#3484ff"],
 ["PHI","Philadelphia 76ers","east","124,173,255","#7cadff"],
 ["PHX","Phoenix Suns","west","202,99,255","#ca63ff"],
 ["POR","Portland Trail Blazers","west","255,108,108","#ff6c6c"],
 ["SAC","Sacramento Kings","west","179,115,255","#b373ff"],
 ["SAS","San Antonio Spurs","west","172,218,246","#acdaf6"],
 ["TOR","Toronto Raptors","east","250,95,106","#fa5f6a"],
 ["UTA","Utah Jazz","west","240,211,93","#f0d35d"],
 ["WAS","Washington Wizards","east","112,162,255","#70a2ff"]
].map(([code,name,conference,rgb,accent])=>({code,name,conference,rgb,accent}));
const byCode=new Map(DATA.map(team=>[team.code,team]));
const featured=["BOS","GSW","NYK","LAL","OKC","DEN"];
const nf=s=>String(s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
const fmt=n=>typeof n==="number"&&Number.isFinite(n)?n.toFixed(1).replace(".",document.documentElement.lang==="en"?".":","):"—";
const observed=n=>typeof n==="number"&&Number.isFinite(n)?fmt(n):"Brak danych";
let api={},home=null,analytics=null,recent=null,role="guest",conference="all",query="",page=0,selected="BOS",compare="",message="",sort="";
const standings=new Map();
const ratingPending=new Set();
const entitled=()=>role==="premium"||role==="admin";
const hasRatings=row=>["off","def","pace"].every(key=>typeof row?.[key]==="number"&&Number.isFinite(row[key]));
const ratingValue=(value,row)=>typeof value==="number"&&Number.isFinite(value)?fmt(value):
  row?.rating_attempted?"Brak danych":"Pobieranie…";
function requestMissingRating(code){
 if(!entitled()||!analytics?.teams||!byCode.has(code)||typeof api.requestAdvanced!=="function")return;
 const row=analytics.teams[code];
 if(hasRatings(row)||row?.rating_attempted||ratingPending.has(code))return;
 ratingPending.add(code);api.requestAdvanced(code);
}
function favorites(){
 try{const raw=JSON.parse(localStorage.getItem(FAV_KEY)||"[]");
   return Array.isArray(raw)?[...new Set(raw.filter(code=>byCode.has(code)))].slice(0,2):[];
 }catch(_){return []}
}
function record(team){
 const option=standings.get(team.code);
 return option?.record_verified===true && Number.isInteger(option.wins) &&
   Number.isInteger(option.losses) && option.wins>=0 && option.losses>=0
   ?`${option.wins}–${option.losses}`:"—";
}
function winRate(team){
 const row=standings.get(team.code);
 return row?.record_verified===true&&row.wins+row.losses>0?row.wins/(row.wins+row.losses):null;
}
function teamStats(team){
 const row=standings.get(team.code),data=entitled()?analytics?.teams?.[team.code]:null;
 const form=global.HoopzaroCentreDesktop.recentForm(recent,team.code)?.outcomes||
   String(data?.last5||"").split("").filter(outcome=>outcome==="W"||outcome==="L");
 return {ppg:row?.record_verified?row.ppg:null,against:data?.season_allowed,form,data};
}
function teamNumbers(team,spotlight=false){
 const rate=winRate(team),stat=teamStats(team);
 const values=[
   ...(spotlight?[]:[["Bilans",record(team)]]),["Win%",rate===null?"—":fmt(100*rate)+"%"],
   ["PPG",fmt(stat.ppg)],["Opp PPG",fmt(stat.against)],
 ];
 return values.map(([label,value])=>'<span><small>'+label+'</small><b>'+value+'</b></span>').join("")+
  '<span><small>Forma (L5)</small><b class="hzt-form">'+(stat.form.length?
    stat.form.map(item=>'<i class="'+(item==="L"?"loss":"")+'">'+item+'</i>').join(""):"—")+'</b></span>';
}
function matchesTeam(team){
 const term=nf(query).trim().replace(/\s+/g," ");
 if(!term||nf(team.code)===term)return true;
 const words=nf(team.name).split(" ");
 let start=0;
 return term.split(" ").every(part=>{
   while(start<words.length)if(words[start++].startsWith(part))return true;
   return false;
 });
}
function candidates(){
 const favs=favorites();return DATA.filter(team=>
   (conference==="all"||team.conference===conference||conference==="watched"&&favs.includes(team.code))&&
   matchesTeam(team))
   .sort((a,b)=>{
     if(sort==="rank")return (winRate(b)??-1)-(winRate(a)??-1)||a.name.localeCompare(b.name);
     if(sort==="points")return (teamStats(b).ppg??-1)-(teamStats(a).ppg??-1)||a.name.localeCompare(b.name);
     if(sort==="name")return a.name.localeCompare(b.name);

     const x=favs.indexOf(a.code),y=favs.indexOf(b.code);
     if(x>=0||y>=0)return x<0?1:y<0?-1:x-y;
     const i=featured.indexOf(a.code),j=featured.indexOf(b.code);
     if(i>=0||j>=0)return i<0?1:j<0?-1:i-j;
     return a.name.localeCompare(b.name,"en");
   });
}
function markup(team){
 const fav=favorites().includes(team.code),isSelected=team.code===selected;
 const conf=team.conference==="east"?"Wschód":"Zachód";
 return `<article class="hzt-team-card${isSelected?" is-selected":""}${fav?" is-favorite":""}"
   style="--hzt-accent:${team.accent};--hzt-rgb:${team.rgb}"
   role="button" tabindex="0" data-hzt-team="${team.code}" aria-pressed="${isSelected}"
   aria-label="Pokaż drużynę ${team.name}">
   <span class="hzt-card-mark" aria-hidden="true">${global.HoopzaroTeamLogo.render(team.code,"slot")}</span>
   <span class="hzt-card-body"><span class="hzt-card-code">${team.code}</span>
   <strong>${team.name}</strong><small>Konferencja: <em>${conf}</em></small>
   <span class="hzt-record">Bilans W–L: ${record(team)}</span></span><span class="hzt-card-metrics">${teamNumbers(team)}</span><span class="hzt-card-link">Analiza ›</span>
   <button type="button" class="hzt-card-fav${fav?" is-favorite":""}" data-hzt-fav="${team.code}"
   aria-pressed="${fav}" aria-label="${fav?"Usuń":"Dodaj"} ${team.name} ${fav?"z":"do"} ulubionych"
   title="${fav?"Usuń z ulubionych":"Dodaj do ulubionych"}">${fav?"★":"☆"}</button></article>`;
}
let ratingTimer;
function feature(){
 const team=byCode.get(selected)||DATA[0];
 const spotlight=$("hzt-feature-mark").closest(".hzt-spotlight");
 spotlight.style.setProperty("--hzt-accent",team.accent);
 spotlight.style.setProperty("--hzt-rgb",team.rgb);
 $("hzt-feature-mark").innerHTML=global.HoopzaroTeamLogo.render(team.code,"slot");
 $("hzt-feature-name").textContent=team.name;
 $("hzt-feature-conference").textContent=team.conference==="east"?"Wschód":"Zachód";
 $("hzt-feature-record").textContent=record(team);
 $("hzt-feature-metrics").innerHTML=teamNumbers(team,true);
 const insight=$("hzt-insight"),data=teamStats(team).data;
 clearTimeout(ratingTimer);
 if(entitled()&&analytics?.teams&&!hasRatings(data)&&!data?.rating_attempted&&!$("hzt-teams-pane").hidden){
   ratingTimer=setTimeout(()=>{
     if(!$("hzt-teams-pane").hidden&&team.code===selected)requestMissingRating(team.code);
   },350);
 }
 const trend=Array.isArray(data?.recent_points)?data.recent_points.filter(Number.isFinite):[];
 let chart='<p>Brak potwierdzonej próby do wykresu.</p>';
 if(trend.length>1){
   const min=Math.min(...trend)-2,max=Math.max(...trend)+2;
   const coordinates=trend.map((points,i)=>[32+i*226/(trend.length-1),67-(points-min)*54/(max-min)]);
   const trace=coordinates.map(point=>point.join(",")).join(" ");
   chart='<svg role="img" aria-label="Punkty w ostatnich meczach" viewBox="0 0 270 80">'+
      '<defs><linearGradient id="hzt-trend-fill" x2="0" y2="100%"><stop stop-color="#10f4e3" stop-opacity=".46"/><stop offset="1" stop-color="#036274" stop-opacity=".1"/></linearGradient></defs>'+
      '<path d="M32 67H258 M32 40H258 M32 13H258" stroke="#37577c" stroke-dasharray="3 2"/>'+
      [[min,67],[(min+max)/2,40],[max,13]].map(([value,y])=>
        '<text x="27" y="'+(y+3)+'" fill="#b9d1ec" font-size="8" text-anchor="end">'+Math.round(value)+'</text>').join("")+
      '<polygon fill="url(#hzt-trend-fill)" points="32,67 '+trace+' 258,67"/>'+
      '<polyline fill="none" stroke="#32f4fa" stroke-width="2.4" points="'+trace+'"/>'+
      coordinates.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="3" fill="#b5fbff"><title>'+fmt(trend[i])+' PTS</title></circle>').join("")+'</svg>';
 }
 const rating=Number.isFinite(data?.off)&&Number.isFinite(data?.def)?fmt(data.off-data.def):"—";
 insight.innerHTML= '<header><strong>HOOP<em>ZARO</em> Insight</strong><small>'+team.name+'</small></header>'+
   '<div><b>Trend punktowy</b>'+chart+'</div>'+
   '<div><b>Kluczowe wskaźniki'+(data?.rating_estimated?' · ESPN ≈ L'+Number(data.rating_sample):'')+'</b>'+[["Net Rating",rating],["Pace",fmt(data?.pace)],["Off Rating",fmt(data?.off)],["Def Rating",fmt(data?.def)]]
     .map(([label,value])=>'<p>'+label+'<strong>'+value+'</strong></p>').join("")+'</div>'+
   '<div class="hzt-findings"><b>Wnioski analityczne</b><p>Bilans sezonu: '+record(team)+'</p><p>Potwierdzona próba: '+(Number.isInteger(data?.sample)?data.sample:"—")+'</p>'+
   (trend.length?'<p>Średnia punktów z wykresu: '+fmt(trend.reduce((a,b)=>a+b,0)/trend.length)+'</p>':"")+
   (Number.isFinite(data?.season_allowed)?'<p>Tracone punkty / mecz: '+fmt(data.season_allowed)+'</p>':"")+'</div>';
 $("hzt-feature-status").textContent=home?.form_stale?"Dane ESPN opóźnione":
   home?.form_available?"Sezon "+(home.form_period||"2026/27"):"Bilans sezonu niedostępny";
}
function dialogOpen(){return !$("hzt-modal-backdrop").hidden}
function updateDialog(){
 const team=byCode.get(selected)||DATA[0],dialog=$("hzt-team-dialog");
 dialog.style.setProperty("--hzt-accent",team.accent);
 dialog.style.setProperty("--hzt-rgb",team.rgb);
 $("hzt-modal-mark").innerHTML=global.HoopzaroTeamLogo.render(team.code,"slot");
 $("hzt-modal-code").textContent=team.code;
 $("hzt-modal-name").textContent=team.name;
 $("hzt-modal-conference").textContent=team.conference==="east"?"Wschód":"Zachód";
 $("hzt-modal-record").textContent=record(team);
 $("hzt-modal-season").textContent=home?.form_period||"2026/27";
}
function openModal(code){
 if(!byCode.has(code))return;
 selected=code;render(home,analytics,role);updateDialog();
 $("hzt-modal-backdrop").hidden=false;
 renderPremium();
 $("hzt-modal-close").focus({preventScroll:true});
}
function closeModal(restoreFocus=true){
 if(!dialogOpen())return;
 $("hzt-modal-backdrop").hidden=true;
 if(restoreFocus){
   const card=$("hzt-team-grid").querySelector(`[data-hzt-team="${selected}"]`);
   if(card)card.focus({preventScroll:true});
 }
}
function onDialogKeydown(event){
 if(!dialogOpen()||!$("hz-paywall-backdrop").hidden)return;
 if(event.key==="Escape"){
   event.preventDefault();closeModal();return;
 }
 if(event.key!=="Tab")return;
 const controls=[...$("hzt-team-dialog").querySelectorAll("button,select,a[href]")]
   .filter(el=>!el.hidden&&!el.disabled&&el.getClientRects().length);
 if(!controls.length){event.preventDefault();$("hzt-team-dialog").focus();return}
 const first=controls[0],last=controls[controls.length-1];
 if(event.shiftKey&&(document.activeElement===first||!$("hzt-team-dialog").contains(document.activeElement))){
   event.preventDefault();last.focus();
 }else if(!event.shiftKey&&(document.activeElement===last||!$("hzt-team-dialog").contains(document.activeElement))){
   event.preventDefault();first.focus();
 }
}
function metric(label,key,formatter=observed){
 const first=analytics?.teams?.[selected],second=compare?analytics?.teams?.[compare]:null;
 const a=formatter(first?.[key],first),b=compare?formatter(second?.[key],second):null;
 return `<div class="hzt-metric"><small>${label}</small><strong${a==="Brak danych"||a==="Pobieranie…"?' class="hzt-metric-empty"':""}>${a}</strong>${compare?`<em>${compare}: ${b}</em>`:""}</div>`;
}
function renderPremium(){
 const paid=entitled();$("hzt-premium-locked").hidden=paid;$("hzt-premium-unlocked").hidden=!paid;
 $("hzt-premium-cta").hidden=paid;
 $("hzt-premium-intro").textContent=paid?"Ostatnie mecze · dane historyczne":"Odblokuj statystyki i metryki zespołowe";
 if(!paid){$("hzt-premium-metrics").replaceChildren();return}
 const select=$("hzt-compare");
 const options=DATA.filter(t=>t.code!==selected).sort((a,b)=>a.name.localeCompare(b.name));
 select.replaceChildren(new Option("Bez porównania",""));
 options.forEach(team=>select.append(new Option(team.code+" · "+team.name,team.code)));
 compare=options.some(t=>t.code===compare)?compare:"";select.value=compare;
 if(!analytics){$("hzt-premium-metrics").textContent="Ładowanie zweryfikowanych wyników ESPN…";return}
 const first=analytics.teams?.[selected];
 const official=hasRatings(first)&&first.rating_source==="NBA Stats — advanced";
 const estimated=hasRatings(first)&&first.rating_estimated===true;
 const details=first?`L10: ${first.sample} mecz.`:"Brak potwierdzonych wyników drużyny";
 $("hzt-analytics-source").textContent=official?
   `NBA Stats · oficjalne wskaźniki sezonu · ${details}`:estimated?
   `ESPN · szacunek z ${first.rating_sample} boxscore · posiadania ≈ FGA + 0,44×FTA − OREB + TOV`:
   analytics.error||`ESPN · ${details}`;
 $("hzt-premium-intro").textContent=official?
   "Oficjalne NBA Advanced + ostatnie mecze":estimated?
   "OFF/DEF/PACE obliczone z rzeczywistych statystyk meczowych (szacunek)":
   first?.rating_attempted?"Nie udało się pobrać kompletnych boxscore · spróbuj później":
   "Pobieranie OFF/DEF/PACE z rozegranych spotkań…";
 $("hzt-premium-metrics").innerHTML=[metric("PTS / mecz L10","points"),
  metric("Stracone L10","allowed"),metric("OFF RATING","off",ratingValue),
  metric("DEF RATING","def",ratingValue),metric("PACE","pace",ratingValue)].join("");
 if(dialogOpen()){
   requestMissingRating(selected);
   if(compare)requestMissingRating(compare);
 }
}
function render(nextHome,nextAnalytics,nextRole,nextRecent=recent){
 if(String(nextRole||"guest")!==role)ratingPending.clear();
 home=nextHome&&typeof nextHome==="object"?nextHome:null;
 recent=nextRecent;
 standings.clear();
 for(const row of home?.form_options||[])standings.set(row.team,row);
 analytics=nextAnalytics&&typeof nextAnalytics==="object"?nextAnalytics:null;
 role=String(nextRole||"guest");
 const rows=candidates(),pages=Math.max(1,Math.ceil(rows.length/PAGE_SIZE));page=Math.min(page,pages-1);
 const visible=rows.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE);
 if(rows.length&&!rows.some(team=>team.code===selected))selected=rows[0].code;
 $("hzt-team-grid").innerHTML=visible.length?visible.map(markup).join(""):
   '<div class="hzt-no-data">Nie znaleziono drużyny. Zmień filtr lub wyszukiwane hasło.</div>';
 $("hzt-page").textContent=`${page+1} / ${pages}`;
 $("hzt-prev").disabled=page===0;$("hzt-next").disabled=page+1>=pages;
 $("hzt-team-summary").textContent=`${rows.length} zespołów · ★ ${favorites().length}/2 ulubione`;
 $("hzt-team-message").textContent=message;
 document.querySelectorAll("[data-hzt-conference]").forEach(button=>{
   const active=button.dataset.hztConference===conference;
   button.classList.toggle("active",active);button.setAttribute("aria-pressed",String(active));
 });
 feature();renderPremium();
 if(dialogOpen())updateDialog();
}
function toggleFavorite(code){
 const current=favorites();message="";
 if(current.includes(code))current.splice(current.indexOf(code),1);
 else if(current.length>=2){message="Maksymalnie 2 ulubione. Usuń najpierw jedną gwiazdkę.";render(home,analytics,role);return}
 else current.push(code);
 try{localStorage.setItem(FAV_KEY,JSON.stringify(current))}catch(_){}
 global.dispatchEvent(new CustomEvent("hoopzaro:favorites-changed"));
 page=0;render(home,analytics,role);
}
function init(callbacks){
 api=callbacks||{};
 $("hzt-feature-analysis").addEventListener("click",()=>openModal(selected));
 $("hzt-sort").addEventListener("change",e=>{sort=e.target.value;page=0;render(home,analytics,role);});
 const search=$("hzt-search"),clear=$("hzt-clear");
 clear.addEventListener("click",()=>{
   search.value="";search.dispatchEvent(new Event("input"));search.focus();
 });
 search.addEventListener("input",e=>{query=e.target.value;clear.hidden=!query;page=0;message="";render(home,analytics,role)});
 document.querySelectorAll("[data-hzt-conference]").forEach(button=>button.addEventListener("click",()=>{
   conference=button.dataset.hztConference;page=0;message="";render(home,analytics,role)}));
 $("hzt-team-grid").addEventListener("click",e=>{
   const star=e.target.closest("[data-hzt-fav]");
   if(star){e.stopPropagation();toggleFavorite(star.dataset.hztFav);return}
   const card=e.target.closest("[data-hzt-team]");if(card)openModal(card.dataset.hztTeam);
 });
 $("hzt-team-grid").addEventListener("keydown",e=>{
   const card=e.target.closest("[data-hzt-team]");
   if(card&&e.target===card&&(e.key==="Enter"||e.key===" ")){
     e.preventDefault();openModal(card.dataset.hztTeam);
   }
 });
 $("hzt-modal-close").addEventListener("click",()=>closeModal());
 $("hzt-modal-backdrop").addEventListener("click",e=>{
   if(e.target===$("hzt-modal-backdrop"))closeModal();
 });
 document.addEventListener("keydown",onDialogKeydown);
 $("hzt-prev").addEventListener("click",()=>{page=Math.max(0,page-1);render(home,analytics,role)});
 $("hzt-next").addEventListener("click",()=>{page++;render(home,analytics,role)});
 $("hzt-compare").addEventListener("change",e=>{compare=e.target.value;renderPremium()});
 $("hzt-premium-cta").addEventListener("click",()=>api.openPremium?.());
 global.addEventListener("hoopzaro:favorites-changed",()=>render(home,analytics,role));
 global.addEventListener("storage",e=>{if(e.key===FAV_KEY)render(home,analytics,role)});
}
global.HoopzaroTeams={init,render,closeModal,fullName:code=>byCode.get(code)?.name,resetRequests:()=>ratingPending.clear()};
})(window);
