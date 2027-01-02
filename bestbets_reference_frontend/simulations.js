/* Premium NBA simulation canvas: real ESPN fixtures; no fictional projections.
   Paid analytics data is supplied solely after a server-verified entitlement. */
(function(){
"use strict";
window.HoopzaroLabStatus=player=>{
 const tr=(pl,en)=>window.HoopzaroLocale?.t(pl,en)??pl;
 const status=player?.availability;
 const labels={Out:"Poza składem",Questionable:"Niepewny",Doubtful:"Mało prawdopodobny","Day-to-day":"Decyzja w dniu meczu",
  Available:"Dostępny",Probable:"Prawdopodobny",Sprzeczne:"Sprzeczne raporty","Inny / niepotwierdzony":"Niepotwierdzony"};
 const risk=!!labels[status]&&!["Available","Probable"].includes(status);
 const short=labels[status]?tr(labels[status],["Sprzeczne","Inny / niepotwierdzony"].includes(status)?"Unconfirmed":status):"";
 return {risk,short,text:short||(status==="Historyczny"?tr("Mecz historyczny","Past game"):tr("Występ niepotwierdzony","Participation unconfirmed"))};
};
const $=id=>document.getElementById(id);
const esc=value=>String(value==null?"":value).replace(/[&<>"']/g,char=>({
  "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
})[char]);
const safeDate=day=>/^\d{4}-\d{2}-\d{2}$/.test(String(day||""));
const WARSAW="Europe/Warsaw";
const fmt=value=>value!==null&&value!==undefined&&value!==""&&Number.isFinite(Number(value))
  ?Number(value).toFixed(1).replace(".",window.HoopzaroLocale?.language==="en"?".":","):"—";
const percent=value=>Number.isFinite(Number(value))?fmt(value)+"%":"—";
const modelLabel=()=>state.model==="legacy_v72"?"V7.2":state.model==="research_form_v74"?"V7.4":comparisonText("V7.5 · PEŁNY KONTEKST (BADAWCZY)","V7.5 · FULL CONTEXT (RESEARCH)");
const dayShift=(day,n)=>{const d=new Date(day+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
function localDay(iso){
  const parts=new Intl.DateTimeFormat("en-GB",{timeZone:WARSAW,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(iso));
  const get=type=>parts.find(part=>part.type===type)?.value||"";
  return get("year")+"-"+get("month")+"-"+get("day");
}
function clock(start){
  if(!start)return "—";
  const d=new Date(start);
  if(!Number.isFinite(d.getTime()))return "—";
  return new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{hour:"2-digit",minute:"2-digit",hour12:false}).format(d);
}
function labelDay(day,uppercase=true){
  if(!safeDate(day))return "Wybierz dzień";
  if(window.HoopzaroLocale?.language==="pl")return day.split("-").reverse().join(".");
  const label=new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{timeZone:"UTC",day:"numeric",month:"long",year:"numeric"})
    .format(new Date(day+"T12:00:00Z"));
  return uppercase?label.toUpperCase():label;
}
function withinRange(day){
  if(!safeDate(day))return false;
  return Math.abs(Math.round((new Date(day+"T12:00:00Z")-new Date(localDay(new Date().toISOString())+"T12:00:00Z"))/86400000))<=366;
}
const state={day:"",gameId:"",model:"research_form_v74",chart:"match",chartLine:{match:null,away:null,home:null},intervalWidth:20,view:"results",resultTeam:"all",playerMarket:"PTS",playerHistoryWindow:5,comparisonWindow:10,comparisonTrendWindow:10,backtestPending:false,expanded:false,playerTeam:"all",playerQuery:"",playerIndex:-1,fromProps:null,scenarioPct:0,offAwayPct:0,offHomePct:0,scenarioPending:"",scenarioOuLine:null,scenarioOuContext:"",minuteIndex:-1,minuteDelta:0,minutePending:"",minuteMenuOpen:false,minuteQuery:"",minuteTeam:"all",minuteUnavailable:null,requestedDay:"",localDayIntent:false,gamePending:"",playersPending:"",lastHome:null,lastPremium:null,lastAuth:null};
let callbacks=null;
const SCENARIO_PRESETS={fast:[5,0,0],slow:[-5,0,0],away:[0,5,0],home:[0,0,5],high:[0,5,5],low:[0,-5,-5],reset:[0,0,0]};
const MODEL_CHOICES=[
  {id:"research_context_v75",label:"V7.5 · PEŁNY KONTEKST"},
  {id:"research_form_v74",label:"V7.4 · FORMA + KONTEKST"},
  {id:"legacy_v72",label:"V7.2 · PODSTAWOWY"},
];
function syncModelDropdown(){
  $("hzm-model-select").value=state.model;
  const current=$("hzm-model-current");
  if(current){
    const labels={
      research_context_v75:["V7.5 · Pełny kontekst","V7.5 · Full context"],
      research_form_v74:["V7.4 · Forma + kontekst","V7.4 · Form + context"],
      legacy_v72:["V7.2 · Podstawowy","V7.2 · Baseline"],
    };
    current.textContent=["results","players","scenario","intelligence","comparison"].includes(state.view)?comparisonText(...labels[state.model]):
      MODEL_CHOICES.find(item=>item.id===state.model)?.label||"";
  }
  MODEL_CHOICES.forEach(item=>{
    const option=$("hzm-model-option-"+item.id);
    if(!option)return;
    const active=item.id===state.model;
    option.setAttribute("aria-selected",String(active));
    option.classList.toggle("selected",active);
  });
}
function toggleModelDropdown(open,restoreFocus=false){
  const menu=$("hzm-model-options"),trigger=$("hzm-model-trigger");
  if(!menu||!trigger)return;
  menu.hidden=!open;
  trigger.setAttribute("aria-expanded",String(open));
  if(open)$("hzm-model-option-"+state.model)?.focus();
  else if(restoreFocus)trigger.focus();
}
function chooseModel(model){
  if(!MODEL_CHOICES.some(item=>item.id===model)||model===state.model)return;
  if(state.view!=="comparison")state.gamePending="";
  state.model=model;state.chartLine={match:null,away:null,home:null};state.playersPending="";state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";state.minuteIndex=-1;state.minuteDelta=0;state.minutePending="";state.minuteUnavailable=null;state.minuteMenuOpen=false;state.minuteQuery="";state.minuteTeam="all";state.playerIndex=-1;state.playerQuery="";state.playerTeam="all";
  render(state.lastHome,state.lastPremium);
}
function toggleMatchPicker(open){
 const list=$("hzm-match-list"),trigger=$("hzm-match-picker");
 if(!list||!trigger)return;
 const visible=typeof open==="boolean"?open:list.hidden;
 list.hidden=!visible;
 trigger.setAttribute("aria-expanded",String(visible));
}
function chooseView(view){
 if(!["results","players","scenario","intelligence","flow","comparison","backtest"].includes(view)||view===state.view)return;
 // Flow is research-only until independently backtested. Never route public
 // users into its unreliably modeled timelines, including delegated clicks.
 // In isolated Chromium research QA the hidden/disabled button is explicitly
 // unlocked by the test harness. This is a UX gate, NOT an auth boundary.
 if(view==="flow"){
   const researchTab=$("hzm-lab-tab-flow");
   if(!researchTab||researchTab.hidden||researchTab.disabled)return;
 }
 state.view=view;
 state.expanded=view==="players";
 render(state.lastHome,state.lastPremium);
 // The native-width Match Intelligence phone layout must be enabled when
 // entering the tab and relinquished immediately when leaving it.
 window.dispatchEvent(new Event("resize"));
}
function openFromProps(ctx,home){
 const name=String(ctx?.name||"").trim(),team=String(ctx?.team||"").trim().toUpperCase();
 if(!name||name.length>85||!/^[A-Z]{3}$/.test(team)||!["PTS","REB","AST","PRA","FG3M"].includes(ctx?.market))
  return {ok:false,message:"Nieprawidłowy zawodnik lub rynek Player Props."};
 // Choose only a verified upcoming NBA fixture in the already received
 // trusted schedule. Never quietly open a different team's game.
 const all=(Array.isArray(home?.calendar_games)?home.calendar_games:[]).concat(
   Object.values(home?.calendar_extras||{}).flatMap(pack=>Array.isArray(pack?.games)?pack.games:[]));
 const unique=new Map();
 for(const g of all){
   if(!g||g.state!=="scheduled"||![g.away,g.home].includes(team)||
      !/^\d{6,15}$/.test(String(g.id||"")))continue;
   const day=safeDate(g.day)?g.day:(g.start?localDay(g.start):"");
   const start=Date.parse(g.start||"");
   if(!safeDate(day)||!withinRange(day)||!Number.isFinite(start)||start<=Date.now())continue;
   unique.set(String(g.id),{...g,day});
 }
 const games=[...unique.values()].sort((a,b)=>Date.parse(a.start)-Date.parse(b.start));
 const game=games.find(g=>g.id===state.gameId)||games[0];
 if(!game)return {ok:false,message:"Brak potwierdzonego nadchodzącego meczu "+team+
   " w pobranym terminarzu. Możesz wybrać datę w Simulation Lab."};
 state.day=game.day;state.localDayIntent=true;state.gameId=String(game.id);
 state.gamePending="";state.playersPending="";
 state.view="players";state.expanded=true;
 state.playerTeam=team===game.away?"away":"home";
 state.playerQuery=name;state.playerIndex=-1;
 state.fromProps={name,team,market:ctx.market,day:game.day,gameId:String(game.id)};
 state.lastHome=home;
 return {ok:true,day:game.day,gameId:String(game.id)};
}
function clearBridge(){state.fromProps=null}
function bridgeToHistory(market){
 if(!["PTS","REB","AST","PRA"].includes(market)||!state.lastPremium?.entitled)return;
 const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
 const pack=trustedPlayers(state.lastPremium,game);
 const item=pack?.players?.[state.playerIndex];
 if(!item||![game?.away,game?.home].includes(item.team))return;
 const a=safeProjection(item.pts),b=safeProjection(item.reb),c=safeProjection(item.ast);
 const values={PTS:a,REB:b,AST:c,PRA:a!==null&&b!==null&&c!==null?a+b+c:null};
 if(values[market]===null)return;
 callbacks?.openProps?.({
  name:item.name,team:item.team,market,day:state.day,
  gameId:String(game.id),model:state.model
 });
}
function syncLabView(){
 const pane=$("simulations-pane");
 if(pane)pane.dataset.hzmView=state.view;
 if($("hzm-detail-grid"))$("hzm-detail-grid").hidden=["players","scenario","intelligence","flow","comparison","backtest"].includes(state.view);
 if($("hzv3"))$("hzv3").hidden=state.view!=="players";
 if($("hzm-scenario-panel"))$("hzm-scenario-panel").hidden=state.view!=="scenario";
 if($("hzm-intel-panel"))$("hzm-intel-panel").hidden=state.view!=="intelligence";
 if($("hzm-flow-panel"))$("hzm-flow-panel").hidden=state.view!=="flow";
 if($("hzm-compare-panel"))$("hzm-compare-panel").hidden=state.view!=="comparison";
 if($("hzm-backtest-panel"))$("hzm-backtest-panel").hidden=state.view!=="backtest";
 const nav=$("hzm-lab-nav");
 if(nav)nav.querySelectorAll("[data-hzm-view]").forEach(tab=>{
   const active=tab.dataset.hzmView===state.view;
   tab.classList.toggle("selected",active);
   tab.setAttribute("aria-selected",String(active));
   tab.tabIndex=active?0:-1;
 });
 $("hzm-lab-main")?.setAttribute("aria-labelledby","hzm-lab-tab-"+state.view);
}
function fixtures(home){
  const extra=home?.calendar_extras?.[state.day];
  if(extra&&typeof extra==="object")return {known:true,rows:Array.isArray(extra.games)?extra.games:[]};
  const rows=(Array.isArray(home?.calendar_games)?home.calendar_games:[])
    .filter(game=>(game.day||localDay(game.start))===state.day);
  const known=rows.length>0||(home?.calendar_loaded_days||[]).includes(state.day);
  return {known,rows};
}
function gamesForDay(home){
  const found=fixtures(home);
  const unique=new Map();
  found.rows.forEach(game=>{
    if(!game||!game.away||!game.home)return;
    const key=String(game.id||[game.start,game.away,game.home].join("|"));
    unique.set(key,{...game,id:key});
  });
  return {known:found.known,games:[...unique.values()].sort((a,b)=>String(a.start||"").localeCompare(String(b.start||"")))};
}

/* Official team names are factual text, not third-party team artworks.
   Pre-game L10 records are displayed ONLY when the existing verified
   server context reports games already played before this matchup. */
const TEAM_LONG_NAMES=Object.freeze({
 ATL:"Atlanta Hawks",BOS:"Boston Celtics",BKN:"Brooklyn Nets",CHA:"Charlotte Hornets",
 CHI:"Chicago Bulls",CLE:"Cleveland Cavaliers",DAL:"Dallas Mavericks",DEN:"Denver Nuggets",
 DET:"Detroit Pistons",GSW:"Golden State Warriors",HOU:"Houston Rockets",IND:"Indiana Pacers",
 LAC:"LA Clippers",LAL:"Los Angeles Lakers",MEM:"Memphis Grizzlies",MIA:"Miami Heat",
 MIL:"Milwaukee Bucks",MIN:"Minnesota Timberwolves",NOP:"New Orleans Pelicans",
 NYK:"New York Knicks",OKC:"Oklahoma City Thunder",ORL:"Orlando Magic",
 PHI:"Philadelphia 76ers",PHX:"Phoenix Suns",POR:"Portland Trail Blazers",
 SAC:"Sacramento Kings",SAS:"San Antonio Spurs",TOR:"Toronto Raptors",
 UTA:"Utah Jazz",WAS:"Washington Wizards"
});
function verifiedTeamRecord(ctx,side,code){
 const row=ctx?.team_comparison?.[side];
 if(!row||String(row.team||"").toUpperCase()!==code)return "";
 const sample=Number(row.n10),wins=Number(row.wins10),losses=Number(row.losses10);
 if(!Number.isInteger(sample)||sample<1||sample>10||
   !Number.isInteger(wins)||!Number.isInteger(losses)||wins<0||losses<0||
   wins+losses>sample)return "";
 return "L"+sample+": "+wins+" W – "+losses+" L";
}
function matchupTeamHTML(code,side,ctx){
 const team=String(code||"NBA").toUpperCase();
 const name=TEAM_LONG_NAMES[team]||team,record=verifiedTeamRecord(ctx,side,team);
 return '<span class="hzm-hero-team '+side+'">'+teamLogo(team)+
   '<span class="hzm-team-copy"><strong>'+esc(team)+'</strong>'+
   '<small class="hzm-team-long-name" title="'+esc(name)+'">'+esc(name)+'</small>'+
   (record?'<small class="hzm-team-record" title="'+comparisonText("10 ostatnich meczów przed wybranym spotkaniem","Last 10 games before the selected matchup")+'" >'+
     esc(record)+'</small>':'')+
   '<span class="hz-lab-role"><svg class="hz-lab-ref-icon" aria-hidden="true"><use href="#hz-icon-'+
   (side==="home"?"home":"plane")+'"/></svg>'+comparisonText(side==="home"?"GOSPODARZ":"GOŚCIE",side==="home"?"HOME TEAM":"AWAY TEAM")+'</span>'+
   '</span></span>';
}

function teamLogo(code){
  return '<span class="hzm-mark">'+window.HoopzaroTeamLogo.render(code,"slot")+'</span>';
}
function gameButtons(games){
  const list=$("hzm-matches");
  if(!games.length){list.innerHTML='<div class="hzm-no-players">Brak potwierdzonych spotkań NBA w tym dniu.</div>';return}
  list.innerHTML=games.map(game=>{
    const away=String(game.away).toUpperCase(),home=String(game.home).toUpperCase();
    const finished=game.state==="final",live=game.state==="live";
    const status=finished?"Koniec":live?"Na żywo":clock(game.start);
    const selected=game.id===state.gameId;
    return '<button type="button" class="hzm-match'+(selected?' selected':'')+'" data-hzm-game="'+esc(game.id)+'"'+
      ' aria-pressed="'+selected+'" aria-label="'+esc(away+' – '+home+', '+status)+'">'+
      teamLogo(away)+'<span class="hzm-match-center"><strong>'+esc(away)+' – '+esc(home)+'</strong><small>'+esc(status)+'</small></span>'+teamLogo(home)+'</button>';
  }).join("");
}
function trustedResult(premium,game){
  const data=premium?.game;
  return premium?.entitled===true&&data&&data.date===state.day&&data.model_id===state.model&&String(data.game_id)===String(game?.id)
    ?data:null;
}
function comparisonResponse(premium,game){
  const record=premium?.game;
  // All supported models package the same historical comparison. Selection of
  // a different model does not invalidate already-loaded facts for this game.
  return premium?.entitled===true&&game&&record?.date===state.day&&
    String(record.game_id)===String(game.id)?record:null;
}
function trustedPlayers(premium,game){
  const data=premium?.players;
  if(!(premium?.entitled===true&&data&&data.date===state.day&&
      data.model_id===state.model&&String(data.game_id)===String(game?.id)))return null;
  if(game?.state!=="scheduled")return data;
  const watch=data.injury_watch;
  const until=Date.parse(String(watch?.valid_until||""));
  const checked=Date.parse(String(watch?.checked_at||""));
  const fresh=watch?.fresh===true&&Number.isFinite(until)&&until>Date.now()&&
    Number.isFinite(checked)&&checked<=Date.now()&&until-checked<=90*60*1000;
  // Missing ESPN availability cannot disable paid historical-based forecasts.
  // Every remaining result is explicitly CONDITIONAL on the player dressing.
  // Any prior explicit OUT/risk status remains excluded.
  const conditional=!fresh||data.availability_conditional===true;
  // Defense in depth for pre-deployment cached V7.2/V7.4 data. Always
  // cross-check the current shared injury entries independently of model.
  const blocked=new Set(["Out","Doubtful","Questionable","Day-to-day",
    "Sprzeczne","Inny / niepotwierdzony"]);
  const key=v=>String(v||"").normalize("NFKD")
    .replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]/g,"");
  const rows=Array.isArray(watch?.rows)?watch.rows:[];
  const eligible=p=>(!blocked.has(p?.availability)&&!rows.some(r=>
    r?.team===p?.team&&blocked.has(r.status)&&
    ((String(r.espn_id||"")&&String(p.espn_id||"")===String(r.espn_id))||
      (key(r.name)&&key(r.name)===key(p.name)))));
  const safe=Array.isArray(data.players)?data.players.filter(eligible):[];
  const roster=Array.isArray(data.minute_roster)?data.minute_roster.map(item=>{
    if(!item)return item;
    const index=safe.findIndex(p=>p.team===item.team&&
      ((String(p.espn_id||"")&&String(item.espn_id||"")===String(p.espn_id))||
       key(p.name)===key(item.name)));
    const risk=rows.find(r=>r?.team===item.team&&blocked.has(r.status)&&
      ((String(r.espn_id||"")&&String(item.espn_id||"")===String(r.espn_id))||
       key(r.name)===key(item.name)));
    return {...item,projection_index:index<0?null:index,
      availability:risk?.status||item.availability};
  }):[];
  return {...data,players:safe,minute_roster:roster,
    availability_conditional:conditional,
    injury_report_fresh:fresh,
    availability_policy:conditional?
      "Prognozy warunkowe — zakładamy, że zawodnik wystąpi; status niepotwierdzony.":
      data.availability_policy};
}
/* The slider follows the actual five-point histogram; each bin represents
   the probability of a five-point RANGE, not the chance of one exact score.
   Exact cumulative OVER/UNDER uses preaggregated counts from the same 5000
   score draws. No model or simulation settings are changed. */
function chartBins(dist){
 return Array.isArray(dist?.bins)?dist.bins.filter(row=>
   row&&Number.isFinite(Number(row.x))&&Number.isFinite(Number(row.p))&&
   Number(row.p)>=0).map(row=>({x:Number(row.x),p:Number(row.p)}))
   .sort((a,b)=>a.x-b.x):[];
}
function validChartLine(value){
 const raw=String(value??"").trim().replace(",",".");
 const n=Number(raw);
 return raw&&Number.isFinite(n)&&n>=0.5&&n<=499.5&&
   Math.abs(n-0.5-Math.round(n-0.5))<1e-8 ? n:null;
}
function chartLineFor(dist,bins){
 const saved=validChartLine(state.chartLine?.[state.chart]);
 if(saved!==null)return saved;
 const avg=Number(dist?.average);
 const center=Number.isFinite(avg)&&dist?.average!=null?avg:
   (bins.length?bins[Math.floor(bins.length/2)].x+2.5:220);
 return Math.max(0.5,Math.min(499.5,Math.floor(center)+0.5));
}
function chartOverUnderAt(dist,bins,line){
 const t=validChartLine(line);
 if(t===null||!bins.length)return null;
 const counts=Array.isArray(dist?.score_counts)?dist.score_counts
   .filter(v=>Array.isArray(v)&&v.length===2&&Number.isInteger(Number(v[0]))&&
     Number.isInteger(Number(v[1]))&&Number(v[1])>=0&&Number(v[1])<=5000)
   .map(v=>[Number(v[0]),Number(v[1])]):[];
 const countTotal=counts.reduce((n,item)=>n+item[1],0);
 const exact=countTotal===5000;
 const binsTotal=bins.reduce((n,item)=>n+item.p,0);
 let over=null;
 if(exact)over=100*counts.reduce((n,item)=>n+(item[0]>t?item[1]:0),0)/countTotal;
 else if(binsTotal>0)over=100*bins.reduce((n,item)=>{
   // Uniform interpolation WITHIN each 5-point histogram bucket: approximate.
   const countAbove=Math.max(0,Math.min(5,item.x+4-Math.floor(t)));
   return n+item.p*countAbove/5;
 },0)/binsTotal;
 if(over!==null)over=Math.max(0,Math.min(100,over));
 return {line:t,over,under:over===null?null:100-over,approx:!exact};
}
/* Adjustable 10/20/30-point span around the chosen OVER/UNDER line.
   Inclusive integer endpoints have a difference of "width" points.
   Uses only the SAME 5000 already simulated scores as side OVER/UNDER. */
function chartIntervalAt(dist,bins,line,width=20,bounds){
 const t=validChartLine(line);
 if(t===null||!bins.length||![10,20,30].includes(width))return null;
 const centre=Math.floor(t)+1;
 const half=width/2,from=bounds?.from??centre-half,to=bounds?.to??centre+half;
 const counts=Array.isArray(dist?.score_counts)?dist.score_counts
   .filter(item=>Array.isArray(item)&&item.length===2&&
     Number.isInteger(Number(item[0]))&&Number.isInteger(Number(item[1]))&&
     Number(item[1])>=0&&Number(item[1])<=5000)
   .map(item=>[Number(item[0]),Number(item[1])]):[];
 const total=counts.reduce((sum,item)=>sum+item[1],0);
 const exact=total===5000;
 const binsTotal=bins.reduce((sum,bin)=>sum+bin.p,0);
 let pct=null;
 if(exact){
   pct=100*counts.reduce((sum,item)=>
     sum+(item[0]>=from&&item[0]<=to?item[1]:0),0)/total;
 }else if(binsTotal>0){
   pct=100*bins.reduce((sum,bin)=>{
     const low=Math.max(from,bin.x),high=Math.min(to,bin.x+4);
     return sum+(high>=low?bin.p*(high-low+1)/5:0);
   },0)/binsTotal;
 }
 return {from,to,pct:pct===null?null:Math.max(0,Math.min(100,pct)),approx:!exact};
}
function chartMarkerGeometry(bins,line){
 const x0=43,x1=445,y0=15,y1=147;
 const xmin=bins[0].x,xmax=bins[bins.length-1].x+5;
 const maxp=Math.max(1,...bins.map(b=>b.p))*1.22;
 const px=x=>x0+(x-xmin)/(xmax-xmin)*(x1-x0);
 const x=Math.max(x0,Math.min(x1,px(line)));
 let p=bins[0].p;
 for(let i=1;i<bins.length;i++){
   const left=bins[i-1].x+2.5,right=bins[i].x+2.5;
   if(line<=right){
     const fraction=Math.max(0,Math.min(1,(line-left)/(right-left)));
     p=bins[i-1].p+(bins[i].p-bins[i-1].p)*fraction;
     break;
   }
   p=bins[i].p;
 }
 return {x,y:y1-p/maxp*(y1-y0),
   pillX:Math.max(x0,Math.min(x-80,x1-160)),
   outside:line<xmin||line>xmax};
}
function chartSvg(dist,code){
 const bins=chartBins(dist);
 if(bins.length<3)return '<div class="hzm-no-chart">Brak danych do wyświetlenia wykresu.</div>';
 const w=456,h=188,x0=43,y0=15,x1=w-11,y1=147;
 const xmin=bins[0].x,xmax=bins[bins.length-1].x+5;
 const peak=Math.max(1,...bins.map(row=>row.p)),maxp=peak*1.22;
 if(!Number.isFinite(xmin)||!Number.isFinite(xmax)||xmax<=xmin)
   return '<div class="hzm-no-chart">Brak poprawnej skali rozkładu.</div>';
 const px=x=>x0+(x-xmin)/(xmax-xmin)*(x1-x0);
 const py=p=>y1-p/maxp*(y1-y0);
 const coords=bins.map(row=>[px(row.x+2.5),py(row.p)]);
 const line=coords.map(([x,y],i)=>(i?'L':'M')+x.toFixed(2)+' '+y.toFixed(2)).join(' ');
 const area=line+' L '+coords[coords.length-1][0].toFixed(2)+' '+y1+
   ' L '+coords[0][0].toFixed(2)+' '+y1+' Z';
 const selectedLine=chartLineFor(dist,bins),selection=chartOverUnderAt(dist,bins,selectedLine);
 const geom=chartMarkerGeometry(bins,selectedLine);
 const mx=geom.x,my=geom.y,pillX=geom.pillX;
 const label=comparisonText("Linia ","Line ")+fmt(selectedLine)+" · OVER "+(selection?.over==null?"—":percent(selection.over));
 const grids=Array.from({length:5},(_,i)=>{
   const y=y1-i*(y1-y0)/4;
   return '<line x1="'+x0+'" y1="'+y+'" x2="'+x1+'" y2="'+y+
     '" stroke="#4275b2" stroke-opacity="'+(i===0?'.65':'.36')+'"/>'+
     '<text x="'+(x0-7)+'" y="'+(y+3)+
     '" text-anchor="end" fill="#b9cae8" font-size="10">'+(i*maxp/4).toFixed(0)+'%</text>';
 }).join("");
 const xticks=Array.from({length:6},(_,i)=>{
   const x=xmin+(xmax-xmin)*i/5;
   return '<text x="'+px(x)+'" y="164" text-anchor="middle" fill="#c4d7f4" font-size="11">'+Math.round(x)+'</text>';
 }).join("");
 return '<svg class="hzm-neon-curve" viewBox="0 0 '+w+' '+h+
   '" role="slider" tabindex="0" aria-label="'+comparisonText("Przesuń znacznik rozkładu punktów · ","Move the score distribution marker · ")+esc(code)+
   '" aria-valuemin="0.5" aria-valuemax="499.5"'+
   ' aria-valuenow="'+selectedLine+'" aria-valuetext="'+esc(comparisonText("Linia ","Line ")+fmt(selectedLine)+
   comparisonText(" punktów; OVER "," points; OVER ")+percent(selection?.over)+"; UNDER "+percent(selection?.under))+'">'+
   '<defs>'+
     '<linearGradient id="hzm-curve-fill" x1="0%" y1="0%" x2="100%" y2="0%">'+
       '<stop offset="0%" stop-color="#00eefb" stop-opacity=".40"/>'+
       '<stop offset="28%" stop-color="#03daff" stop-opacity=".64"/>'+
       '<stop offset="52%" stop-color="#357cff" stop-opacity=".68"/>'+
       '<stop offset="72%" stop-color="#b543f6" stop-opacity=".66"/>'+
       '<stop offset="100%" stop-color="#f16afa" stop-opacity=".34"/>'+
     '</linearGradient>'+
     '<linearGradient id="hzm-curve-stroke" x1="0%" y1="0%" x2="100%" y2="0%">'+
       '<stop offset="0%" stop-color="#07f6f4"/>'+
       '<stop offset="32%" stop-color="#19ecfc"/>'+
       '<stop offset="62%" stop-color="#866dfa"/>'+
       '<stop offset="100%" stop-color="#ef77ff"/>'+
     '</linearGradient>'+
     '<filter id="hzm-line-glow" x="-30%" y="-45%" width="170%" height="190%">'+
       '<feGaussianBlur stdDeviation="2.5"/>'+
     '</filter>'+
     '<filter id="hzm-peak-glow" x="-160%" y="-160%" width="420%" height="420%">'+
       '<feGaussianBlur stdDeviation="5"/>'+
     '</filter>'+
   '</defs>'+
   grids+
   '<path class="hzm-area-gradient" d="'+area+'" fill="url(#hzm-curve-fill)"/>'+
   '<path class="hzm-curve-glow" d="'+line+'" fill="none" stroke="url(#hzm-curve-stroke)" stroke-width="7" opacity=".66" filter="url(#hzm-line-glow)"/>'+
   '<path class="hzm-curve-line" d="'+line+'" fill="none" stroke="url(#hzm-curve-stroke)" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round"/>'+
   '<g class="hzm-selection-marker">'+
     '<line class="hzm-marker-guide" x1="'+mx+'" y1="'+(y0+3)+'" x2="'+mx+'" y2="'+y1+
       '" stroke="#f0e9ff" opacity=".78" stroke-dasharray="5 4" stroke-width="1.2"/>'+
     '<circle class="hzm-peak-halo hzm-marker-halo" cx="'+mx+'" cy="'+my+'" r="10" fill="#57deff" opacity=".55" filter="url(#hzm-peak-glow)"/>'+
     '<circle class="hzm-marker-ring" cx="'+mx+'" cy="'+my+'" r="6" fill="#0b2745" stroke="#69eaff" stroke-width="1.7"/>'+
     '<circle class="hzm-marker-centre" cx="'+mx+'" cy="'+my+'" r="3.5" fill="#f7ffff"/>'+
     '<rect class="hzm-marker-pill" x="'+pillX+'" y="1" width="160" height="23" rx="9" fill="#251538" stroke="#f4baff" stroke-width="1.15"/>'+
     '<text class="hzm-marker-pill-text" x="'+(pillX+80)+'" y="17" fill="#fff" font-weight="800" font-size="12" text-anchor="middle">'+esc(label)+'</text>'+
   '</g>'+
   bins.map(row=>'<rect x="'+px(row.x)+'" y="'+y0+'" width="'+(px(row.x+5)-px(row.x))+'" height="'+(y1-y0)+'" fill="transparent"><title>'+row.x+'–'+(row.x+4)+' '+comparisonText("pkt","pts")+' · '+percent(row.p)+'</title></rect>').join("")+
   xticks+'<text x="'+w/2+'" y="183" text-anchor="middle" fill="#c5dbef" font-size="10">Punkty – '+esc(code)+'</text></svg>';
}
function updateChartMarker(svg,dist,bins,lineValue){
 const probability=chartOverUnderAt(dist,bins,lineValue);
 if(!svg||!probability)return;
 const geom=chartMarkerGeometry(bins,lineValue),mx=geom.x,my=geom.y;
 const line=svg.querySelector(".hzm-marker-guide");
 if(line){line.setAttribute("x1",String(mx));line.setAttribute("x2",String(mx))}
 for(const cls of [".hzm-marker-halo",".hzm-marker-ring",".hzm-marker-centre"]){
   const node=svg.querySelector(cls);
   if(node){node.setAttribute("cx",String(mx));node.setAttribute("cy",String(my))}
 }
 const pill=svg.querySelector(".hzm-marker-pill"),text=svg.querySelector(".hzm-marker-pill-text");
 if(pill)pill.setAttribute("x",String(geom.pillX));
 if(text){
   text.setAttribute("x",String(geom.pillX+80));
   text.textContent=comparisonText("Linia ","Line ")+fmt(lineValue)+" · OVER "+percent(probability.over);
 }
 svg.setAttribute("aria-valuenow",String(lineValue));
 svg.setAttribute("aria-valuetext",comparisonText("Linia ","Line ")+fmt(lineValue)+comparisonText(" punktów; OVER "," points; OVER ")+
   percent(probability.over)+"; UNDER "+percent(probability.under));
}

/* Results screenshot: derive every metric from the entitled game simulation.
   The histogram is grouped into five-point buckets, hence estimates are
   explicitly approximate. No bookmaker ROI or hit rate is synthesized. */
/* All percentages on Results are conditional on a SINGLE model run.
   OVER/UNDER percentages are complementary for the chosen half-point line. */
/* One selected market line powers both distinct analytical readouts:
   right-side Over/Under probabilities and 20-point concentration KPI below. */
let manualInterval=null;
function showDistributionOverview(sim,game,premium){
 const paid=premium?.entitled===true&&sim&&!sim.error&&game;
 const set=(id,value)=>{const el=$(id);if(el)el.textContent=value};
 const dist=paid?sim.distributions?.[state.chart]:null;
 const bins=paid?chartBins(dist):[];
 const avg=Number(dist?.average);
 const valid=!!paid&&bins.length>=3&&dist?.average!=null&&Number.isFinite(avg);
 const line=valid?chartLineFor(dist,bins):null;
 const profile=valid?chartOverUnderAt(dist,bins,line):null;
 const width=[10,20,30].includes(state.intervalWidth)?state.intervalWidth:20;
 const intervalKey=game?[game.id,state.model,state.chart].join(":"):"";
 const concentration=valid?chartIntervalAt(dist,bins,line,width):null;
 const interval=$("hzm-interval-panel");
 if(interval){
   interval.hidden=state.view!=="results";
   const from=$("hzm-interval-from"),to=$("hzm-interval-to");
   const bounds=manualInterval?.key===intervalKey?manualInterval:null;
   const displayed=bounds?chartIntervalAt(dist,bins,line,width,bounds):concentration;
   interval.dataset.key=intervalKey;
   from.disabled=to.disabled=!valid;
   if(document.activeElement!==from)from.value=displayed?.from??"";
   if(document.activeElement!==to)to.value=displayed?.to??"";
   set("hzm-interval-chance",displayed?.pct==null?"—":(displayed.approx?"≈":"")+percent(displayed.pct));
 }
 $("hzm-window-kpi")?.querySelectorAll("[data-hzm-interval-width]").forEach(button=>{
   const selected=Number(button.dataset.hzmIntervalWidth)===width;
   button.setAttribute("aria-pressed",String(selected));
   button.disabled=!valid;
 });
 const explanation=$("hzm-prob-explanation"),input=$("hzm-ou-line");
 if(input){
   input.disabled=!valid;
   input.parentElement?.querySelectorAll?.("[data-hzm-step]").forEach(b=>b.disabled=!valid);
   input.title=valid?"Podaj linię np. 229,5 i zatwierdź Enter":"Wybierz mecz Premium";
   if(document.activeElement!==input)input.value=profile?fmt(profile.line):"";
 }
 set("hzm-ou-over",profile?.over!=null?(profile.approx?"≈":"")+percent(profile.over):"—");
 set("hzm-ou-under",profile?.under!=null?(profile.approx?"≈":"")+percent(profile.under):"—");
 if(explanation)explanation.textContent=!valid?
   "Wybierz mecz Premium, aby sprawdzić linię":
   profile?.approx?"≈ prognoza z histogramu · nie kurs":
   "Z 5 000 symulacji · nie kurs bukmacherski";
 set("hzm-result-range",concentration?concentration.from+"–"+concentration.to:"—");
 set("hzm-result-range-pct",concentration?.pct!=null?
   (concentration.approx?"≈":"")+percent(concentration.pct)+" szans":"—");
 set("hzm-result-favorite",paid?(sim.home_win_pct>=sim.away_win_pct?
   String(game.home)+" "+percent(sim.home_win_pct):String(game.away)+" "+percent(sim.away_win_pct)):"—");
 set("hzm-result-total",paid?fmt(sim.total_points):"—");
 const bounds=valid&&Number.isFinite(dist?.p10)&&Number.isFinite(dist?.p90);
 const precision=value=>Number.isInteger(value)?String(value):fmt(value);
 set("hzr-central-range",bounds?precision(dist.p10)+" – "+precision(dist.p90):"—");
 const total=bins.reduce((sum,row)=>sum+row.p,0);
 const variance=total>0&&Number.isFinite(avg)?
   bins.reduce((sum,row)=>sum+Math.pow(row.x+2.5-avg,2)*row.p,0)/total:null;
 set("hzm-result-sd",paid&&variance!==null?"±"+fmt(Math.sqrt(variance)):"—");
}


/* Results: explain the exact selected game's forecast using existing,
   entitlement-checked simulation results and pre-tipoff ESPN evidence.
   Descriptive form is never presented as an isolated causal coefficient. */
function buildSimulationFindings(game,sim,ctx,paid,modelId){
 const unavailable={
   winner:paid?"Trwa obliczanie szans zwycięstwa.":"Dostępne po aktywacji Premium.",
   context:paid?"Czekam na prognozę sumy punktów.":"Dostępne po aktywacji Premium.",
   form:paid?"Weryfikuję historię ataku i obrony obu drużyn.":"Dostępne po aktywacji Premium.",
   tempo:paid?"Przedział niepewności pojawi się po obliczeniu modelu.":"Dostępne po aktywacji Premium."
 };
 if(!paid||!game||!sim||sim.error)return sim?.error&&paid?
   Object.fromEntries(Object.keys(unavailable).map(key=>[key,"Brak wiarygodnej prognozy: "+String(sim.error).slice(0,95)])):unavailable;
 const number=value=>value!==null&&value!==undefined&&value!==""&&
   Number.isFinite(Number(value))?Number(value):null;
 const chanceAway=number(sim.away_win_pct),chanceHome=number(sim.home_win_pct);
 const ptsAway=number(sim.away_points),ptsHome=number(sim.home_points);
 const total=number(sim.total_points);
 const validChances=chanceAway!==null&&chanceHome!==null&&
   chanceAway>=0&&chanceAway<=100&&chanceHome>=0&&chanceHome<=100;
 const validPoints=ptsAway!==null&&ptsHome!==null&&ptsAway>0&&ptsHome>0;
 const away=String(game.away||"GOŚCIE").toUpperCase();
 const home=String(game.home||"GOSPODARZE").toUpperCase();
 const favoriteSide=validChances&&chanceAway>chanceHome?"away":"home";
 const favourite=favoriteSide==="home"?home:away;
 const opponent=favoriteSide==="home"?away:home;
 const favouritePct=favoriteSide==="home"?chanceHome:chanceAway;
 const favouritePts=favoriteSide==="home"?ptsHome:ptsAway;
 const opponentPts=favoriteSide==="home"?ptsAway:ptsHome;
 const edge=validChances?Math.abs(chanceHome-chanceAway):null;
 const expectedEdge=validPoints?favouritePts-opponentPts:null;
 const results={...unavailable};
 if(validChances&&validPoints){
   const narrow=edge<8;
   results.winner=(narrow?"Wyrównany mecz: ":"Model częściej wskazuje ")+
     favourite+" ("+percent(favouritePct)+
     " symulacji). Śr. "+favourite+" "+fmt(favouritePts)+
     " vs "+opponent+" "+fmt(opponentPts)+
     " pkt (różnica "+(expectedEdge>=0?"+":"")+fmt(expectedEdge)+" pkt)."+
     (expectedEdge<0?" Wyższa szansa mimo niższej średniej punktowej.":"");
 }else if(validChances){
   results.winner=favourite+" uzyskuje "+percent(favouritePct)+
     " wygranych symulacji; brak kompletnych danych o średnich punktach.";
 }
 if(validPoints&&total!==null){
   let method="";
   if(!ctx||typeof ctx!=="object")method="brak potwierdzonego kontekstu wejściowego";
   else if(modelId==="legacy_v72"){
     method=ctx?.advanced_available===true?"PACE i ratingi ataku/obrony NBA Advanced":
       "ostatnie wyniki ataku i obrony ESPN (do 12 meczów)";
   }else{
     method=ctx?.advanced_available===true?
       "PACE i ratingi NBA Advanced; forma ESPN, gdy wystarczy danych":
       "ważona forma ataku i obrony ESPN, siła rywali i regresja do średniej";
   }
   results.context=fmt(total)+" pkt = "+away+" "+fmt(ptsAway)+" + "+
     home+" "+fmt(ptsHome)+". Podstawa modelu: "+method+".";
 }else if(total!==null)results.context="Średnia suma to "+fmt(total)+" pkt. Brak pełnego rozbicia na drużyny.";
 const t=ctx?.team_comparison;
 const favouriteRow=t?.[favoriteSide];
 const otherSide=favoriteSide==="away"?"home":"away";
 const otherRow=t?.[otherSide];
 const validRow=(row,code)=>row&&String(row.team||"").toUpperCase()===code&&
   Number.isInteger(row.n5)&&row.n5>=3&&row.n5<=5;
 const fValid=validRow(favouriteRow,favourite);
 const oValid=validRow(otherRow,opponent);
 const scored=fValid?number(favouriteRow.pts5):null;
 const allowed=oValid?number(otherRow.allowed5):null;
 const wins=fValid?number(favouriteRow.wins5):null;
 const losses=fValid?number(favouriteRow.losses5):null;
 const oppWins=oValid?number(otherRow.wins5):null;
 const oppLosses=oValid?number(otherRow.losses5):null;
 const recordValid=(w,l,n)=>Number.isInteger(w)&&Number.isInteger(l)&&
   w>=0&&l>=0&&w+l===n;
 if(scored!==null&&allowed!==null){
   const records=recordValid(wins,losses,favouriteRow?.n5)&&
     recordValid(oppWins,oppLosses,otherRow?.n5)?
       " Bilans: "+favourite+" "+wins+"–"+losses+", "+opponent+" "+oppWins+"–"+oppLosses+".":"";
   results.form="L5: "+favourite+" zdobywało "+fmt(scored)+
     " pkt/mecz; "+opponent+" traciło "+fmt(allowed)+" pkt/mecz."+records;
 }else if(recordValid(wins,losses,favouriteRow?.n5)&&
          recordValid(oppWins,oppLosses,otherRow?.n5)){
   results.form="Bilans L5: "+favourite+" "+wins+"–"+losses+
     ", "+opponent+" "+oppWins+"–"+oppLosses+
     ". Za mało kompletnych średnich ataku i obrony do porównania.";
 }else{
   results.form="Brak wystarczającej, zweryfikowanej historii L5 obu drużyn; "+
     "nie wyciągamy wniosków z niepełnej próby.";
 }
 const d=sim.distributions?.match;
 const low=number(d?.p10),high=number(d?.p90);
 const bounds=low!==null&&high!==null&&low<=high?
   "80% symulowanych sum: "+Math.round(low)+"–"+Math.round(high)+" pkt. ":"";
 let conditions="";
 if(modelId==="research_context_v75"&&ctx?.v75_factors){
   const factors=ctx.v75_factors,adjustments=[];
   for(const side of ["away","home"]){
     const team=side==="away"?away:home;
     for(const [kind,label] of [["venue","dom/wyjazd"],["rest","odpoczynek"],["injury","ESPN OUT"]]){
       const effect=number(factors[kind+"_"+side+"_pts"]);
       if(effect!==null&&Math.abs(effect)>=0.15)
         adjustments.push({team,label,effect});
     }
   }
   adjustments.sort((a,b)=>Math.abs(b.effect)-Math.abs(a.effect));
   if(adjustments.length){
     const strongest=adjustments[0];
     conditions="V7.5: korekta "+strongest.label+" dla "+strongest.team+" "+
       (strongest.effect>0?"+":"")+fmt(strongest.effect)+
       " pkt; wpływ eksperymentalny.";
   }else conditions="V7.5: brak istotnych korekt dom/wyjazd, odpoczynku lub absencji.";
   if(factors.injuries_espn_fresh!==true)
     conditions+=" Brak świeżego raportu kontuzji ESPN.";
 }else if(modelId==="research_context_v75"){
   conditions="V7.5: brak potwierdzonego rozbicia korekt; szanse niekalibrowane.";
 }else if(modelId==="research_form_v74"){
   conditions="V7.4 bez indywidualnych korekt absencji i odpoczynku; szanse niekalibrowane.";
 }else{
   conditions="V7.2 to model bazowy bez zweryfikowanej korekty absencji; szanse niekalibrowane.";
 }
 results.tempo=bounds+conditions;
 return results;
}

function showResultsDashboard(game,sim,premium){
 const paid=premium?.entitled===true;
 const ctx=paid&&sim&&!sim.error?sim.model_context:null;
 const set=(id,value)=>{const el=$(id);if(el)el.textContent=value};
 set("hzm-hero-away-label",game?.away||"goście");
 set("hzm-hero-home-label",game?.home||"gospodarze");
 set("hzm-hero-away-points",paid&&sim&&!sim.error?fmt(sim.away_points):"—");
 set("hzm-hero-home-points",paid&&sim&&!sim.error?fmt(sim.home_points):"—");
 set("hzm-mini-away-code",game?.away||"gości");
 set("hzm-mini-home-code",game?.home||"gospodarzy");
 const sliders=[["hzm-mini-pace","hzm-mini-pace-output",state.scenarioPct],
                ["hzm-mini-off-away","hzm-mini-off-away-output",state.offAwayPct],
                ["hzm-mini-off-home","hzm-mini-off-home-output",state.offHomePct]];
 sliders.forEach(([id,output,value])=>{
   const element=$(id);if(element&&Number(element.value)!==value)element.value=String(value);
   set(output,(value>0?"+":"")+value+"%");
 });
 const eligible=paid&&game?.state==="scheduled"&&Date.parse(game?.start||"")>Date.now()&&sim&&!sim.error;
 const run=$("hzm-mini-run");if(run)run.disabled=!eligible;
 const findings=buildSimulationFindings(game,sim,ctx,paid,state.model);
 for(const [key,id] of [["winner","hzm-mini-finding-winner"],["context","hzm-mini-finding-context"],
   ["form","hzm-mini-finding-form"],["tempo","hzm-mini-finding-tempo"]]){
   const element=$(id);
   if(element){
     const dist=sim?.distributions?.match;
     const brief=paid&&sim&&!sim.error&&state.view==="results"&&Number.isFinite(sim.home_win_pct)&&Number.isFinite(sim.away_win_pct);
     const compact=brief?{
       winner:(sim.home_win_pct>=sim.away_win_pct?game.home:game.away)+" · "+percent(Math.max(sim.home_win_pct,sim.away_win_pct))+comparisonText(" zwycięstw"," wins"),
       context:fmt(sim.total_points)+comparisonText(" pkt"," pts")+(Math.abs(sim.home_points+sim.away_points-sim.total_points)>.049?" ≈ ":" = ")+game.home+" "+fmt(sim.home_points)+" + "+game.away+" "+fmt(sim.away_points),
       tempo:Number.isFinite(dist?.p10)&&Number.isFinite(dist?.p90)?comparisonText("80% symulacji: ","80% of simulations: ")+Math.round(dist.p10)+"–"+Math.round(dist.p90)+comparisonText(" pkt"," pts"):null
     }:{};
     element.textContent=compact[key]||findings[key];element.title=element.textContent;
   }
 }
 // Tracker accuracy is measured on stored pre-tipoff forecasts, not on
 // the currently selected live 5,000-draw result. Admin-only server data;
 // never derive historical success from the current matchup.
 const tracker=paid?premium?.tracker_snapshot:null;
 const modelStats=tracker?.status==="ready"?tracker?.models?.[state.model]:null;
 const trackerValid=modelStats&&Number.isInteger(modelStats.games)&&
   modelStats.games>0&&modelStats.games<=1500&&
   Number.isFinite(Number(modelStats.winner_accuracy_pct))&&
   Number(modelStats.winner_accuracy_pct)>=0&&Number(modelStats.winner_accuracy_pct)<=100;
 const report=paid?premium?.backtest:null;
 const key=state.model==="legacy_v72"?"old":state.model==="research_form_v74"?"enriched":"v75";
 const tested=report&&!report.error&&Array.isArray(report.models)?
   report.models.find(row=>row?.key===key):null;
 const testedValid=Number.isInteger(report?.games)&&report.games>0&&report.games<=40&&
   tested&&Number.isFinite(Number(tested.winner_accuracy_pct))&&
   Number(tested.winner_accuracy_pct)>=0&&Number(tested.winner_accuracy_pct)<=100;
 set("hzm-recent-accuracy",trackerValid?percent(modelStats.winner_accuracy_pct):
   testedValid?percent(tested.winner_accuracy_pct):"—");
 set("hzm-recent-roi","N/D");
 set("hzm-recent-sample",trackerValid?String(modelStats.games):
   testedValid?String(report.games):"—");
 const trackerStatus=tracker?.status;
 const statusNote=trackerStatus==="setup_required"?
   "Brak TRACKER_DATABASE_URL w Streamlit Secrets — połącz serwer z Neon, aby pokazać wyniki.":
   trackerStatus==="connection_issue"?
   "Nie udało się odczytać Neon. Sprawdź połączenie serwera z bazą danych.":
   trackerStatus==="invalid_archive"?
   "Archiwum prognoz ma niekompletny schemat; wyników nie można zweryfikować.":
   trackerStatus==="no_results"?
   "Brak rozliczonych prognoz z tego sezonu w podłączonym archiwum Neon.":
   "Uruchom Model i skuteczność, aby zobaczyć historię. ROI wymaga kursów.";
 set("hzm-recent-note",trackerValid?
   "Tracker "+String(tracker.season||"")+
   " · "+modelStats.games+" rozliczonych meczów · prognozy zapisane przed meczem. ROI: brak kursów.":
   testedValid?
   "Backtest offline, "+report.games+" meczów · nie oznacza skuteczności produkcyjnej. ROI: brak kursów.":
   statusNote);
}


/* Interactive histogram: event listeners stay on the persistent plot wrapper,
   so a Streamlit re-render or a team switch cannot disconnect the slider. */
function selectedChartContext(){
 const game=gamesForDay(state.lastHome).games.find(item=>item.id===state.gameId);
 return {game,sim:trustedResult(state.lastPremium,game)};
}

function chooseChartLine(value,source="drag"){
 const newLine=validChartLine(value);
 const {game,sim}=selectedChartContext();
 const dist=sim?.distributions?.[state.chart],bins=chartBins(dist);
 if(newLine===null||!game||!sim||bins.length<3||state.lastPremium?.entitled!==true)return false;
 state.chartLine[state.chart]=newLine;
 const svg=$("hzm-plot")?.querySelector("svg.hzm-neon-curve");
 if(svg)updateChartMarker(svg,dist,bins,newLine);
 showDistributionOverview(sim,game,state.lastPremium);
 const outOfScale=newLine<bins[0].x||newLine>bins[bins.length-1].x+5;
 const sourceText=$("hzm-chart-source");
 if(sourceText)sourceText.textContent=comparisonText("Linia ","Line ")+fmt(newLine)+" pkt · "+
   (outOfScale?"poza widoczną skalą · ":"")+
   "O "+(chartOverUnderAt(dist,bins,newLine)?.approx?"≈":"")+
   percent(chartOverUnderAt(dist,bins,newLine)?.over)+
   " · U "+percent(chartOverUnderAt(dist,bins,newLine)?.under);
 const input=$("hzm-ou-line");
 if(input){
   input.setAttribute("aria-invalid","false");
   if(source!=="input"||document.activeElement!==input)input.value=fmt(newLine);
 }
 return true;
}
function chartLineAtPointer(event,svg,bins){
 const matrix=svg.getScreenCTM?.();
 if(!matrix||bins.length<3)return null;
 let x;
 try{
   if(typeof svg.createSVGPoint==="function"){
     const p=svg.createSVGPoint();p.x=event.clientX;p.y=event.clientY;
     x=p.matrixTransform(matrix.inverse()).x;
   }else{
     const rect=svg.getBoundingClientRect();
     x=(event.clientX-rect.left)/Math.max(1,rect.width)*456;
   }
 }catch(error){return null}
 if(!Number.isFinite(x))return null;
 const xmin=bins[0].x,xmax=bins[bins.length-1].x+5;
 if(xmax<=xmin)return null;
 const score=xmin+(Math.max(43,Math.min(445,x))-43)/(445-43)*(xmax-xmin);
 return Math.max(0.5,Math.min(499.5,Math.floor(score)+0.5));
}
/* Set the interval width independently of the selected model/market line.
   Recompute from cached 5000 scores; no server requests or redraw needed. */
function bindWindowInterval(){
 const card=$("hzm-window-kpi");
 card?.addEventListener("click",event=>{
   const button=event.target.closest?.("[data-hzm-interval-width]");
   if(!button||button.disabled)return;
   const width=Number(button.dataset.hzmIntervalWidth);
   if(![10,20,30].includes(width))return;
   event.preventDefault();
   event.stopPropagation();
   state.intervalWidth=width;
   const {game,sim}=selectedChartContext();
   showDistributionOverview(sim,game,state.lastPremium);
 });
}

/* Simulation glossary uses the same viewport-level modal and blurred
   backdrop as Centrum. No changes to distributions or Monte Carlo logic. */
function bindDeviationInfo(){
 const trigger=$("hzm-sd-info-trigger");
 const backdrop=$("hzm-sd-info-backdrop");
 const dialog=$("hzm-sd-info-dialog");
 if(!trigger||!backdrop||!dialog)return;
 let returnTo=null;
 function closeDeviation(restore=true){
   if(backdrop.hidden)return;
   backdrop.hidden=true;
   trigger.setAttribute("aria-expanded","false");
   if(restore)(returnTo?.isConnected?returnTo:trigger).focus({preventScroll:true});
 }
 function openDeviation(){
   const {game,sim}=selectedChartContext();
   const paid=state.lastPremium?.entitled===true&&game&&sim&&!sim.error;
   const dist=paid?sim.distributions?.[state.chart]:null;
   const bins=chartBins(dist);
   const mean=dist?.average==null?NaN:Number(dist.average);
   const total=bins.reduce((sum,row)=>sum+row.p,0);
   const variance=Number.isFinite(mean)&&total>0?
     bins.reduce((sum,row)=>sum+Math.pow(row.x+2.5-mean,2)*row.p,0)/total:null;
   const sd=variance!==null?Math.sqrt(variance):null;
   const label=state.chart==="away"?game?.away:state.chart==="home"?game?.home:"MECZ";
   const unit=comparisonText(" pkt"," pts");
   $("hzm-sd-info-chart").textContent=label&&label!=="MECZ"?label:comparisonText("MECZ","GAME");
   $("hzm-sd-info-mean").textContent=Number.isFinite(mean)&&sd!==null?fmt(mean)+unit:"—";
   $("hzm-sd-info-deviation").textContent=sd!==null?"±"+fmt(sd)+unit:"—";
   $("hzm-sd-info-interval").textContent=sd!==null?fmt(mean-sd)+"–"+fmt(mean+sd)+unit:"—";
   returnTo=document.activeElement;
   backdrop.hidden=false;
   trigger.setAttribute("aria-expanded","true");
   $("hzm-sd-info-close")?.focus({preventScroll:true});
 }
 trigger.addEventListener("click",event=>{
   event.preventDefault();
   event.stopPropagation();
   if(backdrop.hidden)openDeviation();
   else closeDeviation();
 });
 for(const id of ["hzm-sd-info-close","hzm-sd-info-ok"]){
   $(id)?.addEventListener("click",()=>closeDeviation());
 }
 backdrop.addEventListener("click",event=>{
   if(event.target===backdrop)closeDeviation();
 });
 document.addEventListener("keydown",event=>{
   if(backdrop.hidden)return;
   if(event.key==="Escape"){event.preventDefault();closeDeviation();return}
   if(event.key!=="Tab")return;
   const focusable=Array.from(dialog.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),[tabindex]:not([tabindex="-1"])'))
     .filter(node=>!node.hidden);
   if(!focusable.length){event.preventDefault();dialog.focus();return}
   const first=focusable[0],last=focusable[focusable.length-1];
   if(event.shiftKey&&(document.activeElement===first||!dialog.contains(document.activeElement))){
     event.preventDefault();last.focus();
   }else if(!event.shiftKey&&(document.activeElement===last||!dialog.contains(document.activeElement))){
     event.preventDefault();first.focus();
   }
 });
}

/* Unified interactive explanations for every information symbol in the
   Simulation Lab and its player views. The older STD-dev detail modal stays
   available and uses the same centered, blurred presentation. */
const LAB_HELP_CONTENT=Object.freeze({
 interval:{
  title:"Zakres punktowy",
  lead:"Wpisz dolną i górną granicę. Wynik pokazuje odsetek symulacji w tym przedziale.",
  points:[["Granice","Obie granice wchodzą do przedziału."],["Symbol ≈","Oznacza oszacowanie na podstawie koszyków histogramu."]]
 },
 scenario:{
  kicker:"SCENARIUSZE · ANALIZA WRAŻLIWOŚCI",
  title:"Jak działają scenariusze meczu?",
  lead:"Suwaki pozwalają sprawdzić, jak hipotetyczna zmiana parametrów wpłynęłaby na przewidywany wynik. Nie są to nowe, potwierdzone informacje o drużynach.",
  points:[
   ["Tempo gry","Zmiana tempa o kilka procent to założenie analityczne. Więcej posiadań może podnieść przewidywaną sumę punktów obu drużyn."],
   ["Atak DET / ATL","Suwaki ataku gości i gospodarzy modyfikują założenia ofensywne. Wskazania procentowe pokazują zmianę względem modelowego punktu wyjścia, a nie potwierdzoną formę NBA."],
   ["Minuty kluczowych graczy","Sekcja Player Minutes umożliwia analizę wrażliwości na przyjęte minuty zawodnika, gdy model i dostęp do danych na to pozwalają."],
   ["Przelicz scenariusz","Zmiana suwaka sama nie przelicza prognozy. Dopiero kliknięcie przycisku uruchamia nowy scenariusz dla dostępnego przyszłego meczu Premium."]
  ],
  note:"Wynik scenariusza jest warunkowy: pokazuje «co by było, gdyby», a nie oficjalną prognozę obsady, urazów czy tempa."
 },
 findings:{
  kicker:"ANALIZA · WYJAŚNIENIA PROGNOZY",
  title:"Skąd biorą się kluczowe wnioski?",
  lead:"Cztery opisy dotyczą aktualnie wybranego meczu i modelu. Łączą wartości prognozy z dostępną, zweryfikowaną historią obu zespołów.",
  points:[
   ["Faworyt","Pokazuje drużynę, która wygrała większy odsetek symulacji, jej średnią punktową i porównanie z rywalem. To prognoza, nie pewny zwycięzca."],
   ["Suma punktów","Wyjaśnia, ile punktów model przypisuje każdemu zespołowi oraz z jakich kategorii danych tworzy projekcję, np. zdobywanych i traconych punktów lub NBA Advanced, gdy są dostępne."],
   ["Atak kontra obrona","Porównuje średnią punktów zdobytych przez faworyta z punktami traconymi przez rywala w zweryfikowanych wcześniejszych meczach, najczęściej L5."],
   ["Ryzyko prognozy","Wskazuje szerokość rozkładu wyników, przedział 80% oraz brakujące dane, np. niepotwierdzony raport kontuzji czy małą próbę."]
  ],
  note:"Są to interpretacje statystyk i założeń modelu, a nie udowodniony wpływ pojedynczego czynnika na zwycięstwo. Prawdopodobieństwa modelu nie są jeszcze skalibrowane."
 },
 tracker:{
  kicker:"TRACKER · ROZLICZONE PROGNOZY",
  title:"Co pokazuje skuteczność modelu?",
  lead:"Ten panel mierzy wyniki wcześniej zapisanych prognoz, rozliczonych dopiero po zakończeniu rzeczywistych meczów NBA.",
  points:[
   ["Trafność zwycięzcy","Odsetek spotkań, w których model wskazał faktycznego zwycięzcę. Liczymy tylko prognozy zapisane przed rozpoczęciem meczu, z potwierdzonym wynikiem końcowym."],
   ["Próba meczów","Liczba zakończonych i kwalifikujących się do rozliczenia spotkań dla wybranego wariantu. Większa próba poprawia ocenę stabilności wyników, ale nie gwarantuje trafności."],
   ["ROI — N/D","Zwrot z inwestycji wymaga historycznych kursów, stawek i zdefiniowanego sposobu zawierania zakładów. Bez tych danych nie da się uczciwie obliczyć ROI."],
   ["Porównywanie modeli","Warianty mogą mieć różną liczbę ocenionych spotkań. Rzetelne bezpośrednie porównanie wymaga tych samych meczów i zasad oceny."]
  ],
  note:"To historyczna skuteczność wskazań zwycięzcy, nie skuteczność OVER/UNDER ani gwarantowany wynik w przyszłości. Dane pochodzą z archiwum Trackera."
 },
 "player-history":{
  kicker:"ZAWODNICY · RZECZYWISTA HISTORIA",
  title:"Co przedstawia rozkład historyczny?",
  lead:"Histogram pokazuje, jak często zawodnik uzyskiwał określoną liczbę punktów, zbiórek, asyst lub innych statystyk we wcześniejszych, zakończonych meczach.",
  points:[
   ["Oś pozioma","Wartość wybranego rynku, np. punkty zdobyte w meczu."],
   ["Wysokość słupka","Częstość, z jaką dany wynik lub zakres pojawiał się w dostępnej historii."],
   ["Historia a prognoza","Historyczna częstość nie jest prawdopodobieństwem przyszłego występu. Rozkład symulacji modelu jest osobną analizą."],
   ["Ograniczenia próby","Wyniki zależą od liczby dostępnych spotkań; zmiany minut, składu i rywala mogą istotnie zmienić przyszły rezultat."]
  ],
  note:"Na wykresie historycznym używane są jedynie dostępne potwierdzone mecze z danych źródłowych."
 },
 "player-trend":{
  kicker:"ZAWODNICY · OSTATNIE WYSTĘPY",
  title:"Jak czytać wykres formy zawodnika?",
  lead:"Linia lub słupki przedstawiają rzeczywiste statystyki zawodnika w kolejnych zakończonych spotkaniach sprzed wybranego meczu.",
  points:[
   ["L5 / L10 / L15","Ostatnie 5, 10 lub 15 dostępnych spotkań, gdy historia zawiera wystarczającą liczbę wyników."],
   ["Sezon","Przekrój występów dostępnych w źródle. Nie musi oznaczać kompletnego sezonu."],
   ["Trend wzrostowy","Oznacza lepsze ostatnie rezultaty w wybranej statystyce, ale sam trend nie dowodzi, że wzrosła przyszła szansa na OVER."],
   ["Co jeszcze sprawdzić?","Minuty zawodnika, przeciwnika, rolę w drużynie, absencje i liczbę meczów wykorzystanych w próbie."]
  ],
  note:"To historia ESPN, a nie wynik symulacji przyszłego meczu."
 },
 "projection-history":{
  kicker:"PROJEKCJE ZAWODNIKÓW · HISTORIA",
  title:"Rozkład punktów — jak go interpretować?",
  lead:"Wykres obrazuje rozrzut punktów zdobytych przez zawodnika w przeszłych spotkaniach, dostępnych dla wybranego zakresu historii.",
  points:[
   ["Wierzchołki rozkładu","Najczęściej występujące wyniki lub ich grupy w badanej próbie."],
   ["Szeroki rozkład","Wyniki historyczne znacznie się różnią; mała próbka może dodatkowo wzmocnić ten efekt."],
   ["Częstość historyczna","Każdy słupek pokazuje udział potwierdzonych występów w danym przedziale statystyki. Linia projekcji ma znaczenie porównawcze."]
  ],
  note:"Danych z wcześniejszych meczów nie należy utożsamiać z 5 000 symulacji przyszłego spotkania."
 },
 "projection-trend":{
  kicker:"PROJEKCJE ZAWODNIKÓW · FORMA",
  title:"Co oznacza forma w ostatnich meczach?",
  lead:"Wykres przedstawia kolejne zakończone występy zawodnika oraz wybraną metrykę, aby łatwiej zauważyć zmiany produkcji punktowej.",
  points:[
   ["L5 / L10 / L15","Ustalają liczbę ostatnich występów użytych do prezentacji trendu."],
   ["Linia trendu","Wzrost lub spadek to opis historii, a nie potwierdzona zmiana przyszłych możliwości zawodnika."],
   ["Przydatny kontekst","Porównaj wynik z minutami, rolą gracza, absencjami drużyny i rywalem. Liczba dostępnych meczów ma znaczenie."]
  ],
  note:"Statystyki pochodzą z zakończonych meczów; nie są symulacjami modelu."
 }
});
function labGuide(key){
 const t=comparisonText;
 const guides={
  scenario:[t("Scenariusze","Scenarios"),t("Tempo zmienia obie średnie, ofensywa tylko wybraną drużynę. Po zmianie uruchom symulację.","Pace adjusts both means. Offence changes only that team. Run the simulation after editing."),t("Eksperyment względem modelu bazowego. Zmiany szans podano w punktach procentowych.","Experimental comparison to the baseline. Probability changes are in percentage points.")],
  minutes:[t("Minuty zawodnika","Player minutes"),t("Korekta zakłada stałą produkcję na minutę. Porównaj PTS, REB, AST i ich sumę PRA.","The adjustment assumes constant production per minute. Compare PTS, REB, AST and their sum PRA."),t("Punktem wyjścia są minuty z historii lub oszacowanie modelu. Zmiana nie wpływa na wynik zespołu ani nie potwierdza występu.","Uses historical or estimated minutes. Does not change the team score or confirm participation.")],
  health:[t("Dostępność","Availability"),t("Status dotyczy chwili odczytu. Brak wpisu nie gwarantuje gry.","Statuses reflect the latest report. Missing entries do not guarantee participation."),t("Tylko V7.5 może uwzględnić zgłoszoną absencję ze świeżego raportu.","Only V7.5 can apply an absence from a current report.")],
  factors:[t("Korekty","Adjustments"),t("Słupki pokazują zmianę średniej V7.4 w punktach. Lewa strona oznacza spadek.","Bars show changes to the V7.4 mean in points. Left means lower."),t("Bez raportu model nie stosuje korekty absencji. Nie oznacza to pełnego składu.","No injury adjustment without a report. This does not imply a full roster.")],
  quality:[t("Jakość danych","Data quality"),t("Data oznacza ostatni mecz w próbie przed analizowanym spotkaniem.","The date shows the most recent game in the pregame sample."),t("Szacowane tempo nie zastępuje oficjalnych danych zaawansowanych.","Estimated pace does not replace official advanced metrics.")],
  trend:[t("Porównanie","Comparison"),t("Kolejność od najstarszego meczu. Numery to kolejne występy, a nie wspólne daty.","Oldest first. Indices denote appearances, not shared dates."),t("Mniej straconych punktów oznacza lepszą obronę. Wyniki historyczne nie gwarantują wygranej.","Fewer points allowed indicate better defence. Past results do not guarantee wins.")],
  radar:[t("Profil drużyn","Team profile"),t("Osie przeliczono na wspólną skalę. Mniej traconych punktów zwiększa ocenę obrony.","Axes use a common scale. Allowing fewer points increases the defensive score."),t("Najedź na punkt, aby sprawdzić wartość. Pole nie oznacza prawdopodobieństwa.","Hover a point for its actual value. Area is not probability.")],
  roster:[t("Projekcje zawodników","Player projections"),t("Średnie modelu zakładają występ zawodnika. Brak wpisu w raporcie nie potwierdza gry.","Model averages assume participation. A missing injury entry does not confirm availability."),t("MIN to szacunek modelu. L5 opisuje pięć ostatnich występów. Strzałka pokazuje różnicę, bez oceny wyniku.","MIN is estimated playing time. L5 covers five recent appearances. The arrow shows a difference, not a rating.")],
  distribution:[t("Rozkład punktów","Point distribution"),t("Krzywa pokazuje udział symulacji w przedziałach po pięć punktów. Średnie drużyn i sumę zaokrąglamy niezależnie.","Team means and totals are rounded independently. The curve groups simulated scores into five-point bins."),t("Przesuń znacznik lub zmień linię. Oba odsetki korzystają z tej samej próby.","Drag the marker or edit the line. Over and Under use the same outcomes.")],
  interval:[t("Zakres punktowy","Points range"),t("Odsetek symulacji w wybranym zakresie, łącznie z granicami.","Share of simulations within the selected range, including both endpoints."),t("Zmiana granic nie uruchamia modelu ponownie.","Changing bounds does not rerun the model.")],
  findings:[t("Wnioski modelu","Model insights"),t("Faworyt wygrywa częściej w symulacjach. Suma to średnia punktów obu drużyn.","The favourite wins more simulations. The total is the average combined score."),t("Przedział obejmuje percentyle 10–90. Wynik zależy od wersji modelu, historii ataku i obrony oraz dostępnych danych.","The interval spans percentiles 10–90. Estimates depend on model version, past offence and defence, and available data.")],
  context:[t("Forma, tempo i składy","Form, pace and availability"),t("L10: bilans, zdobyte i stracone punkty. SD opisuje zmienność punktów drużyn. PACE ≈ oznacza szacunek posiadań na 48 minut z ostatnich meczów obu drużyn.","L10 shows record, points scored and allowed. SD describes team score variability. PACE ≈ estimates possessions per 48 minutes from both teams’ recent games."),t("Dni odpoczynku dotyczą drużyny. Niepełny raport nie oznacza braku urazów.","Rest days apply to teams. An incomplete report does not mean everyone is healthy.")],
  "projection-trend":[t("Forma historyczna","Historical form"),t("Punkty to rzeczywiste występy. Linia przerywana oznacza projekcję, Ø włącza średnią próby.","Dots are actual appearances. The dashed line marks the projection. Ø toggles the sample mean."),t("Sezon obejmuje zweryfikowane mecze w tej drużynie przed wybranym spotkaniem.","Season covers verified appearances for this team before the fixture.")],
  "projection-history":[t("Historia i linia","History and line"),t("Słupki pokazują częstość wyników w wybranej próbie. Zwrot oznacza wynik równy linii.","Bars show observed frequencies for the selected sample. A push is a result equal to the line."),t("Historyczne odsetki nie są prognozą prawdopodobieństwa.","Historical rates do not predict future probabilities.")]
 };
 const g=guides[key];
 return g&&{kicker:"HOOPZARO · SIMULATION LAB",title:g[0],lead:g[1],points:[[t("Interpretacja","Interpretation"),g[2]]],note:t("Model eksperymentalny. Prawdopodobieństwa nie są skalibrowane.","Experimental model with uncalibrated probabilities.")};
}
function bindLabGlossary(){
 const overlay=$("hzm-glossary-backdrop"),dialog=$("hzm-glossary-dialog");
 if(!overlay||!dialog)return;
 let owner=null,methodSlot=null;
 function restoreMethod(){
   if(!methodSlot)return;
   const details=$("hzm-compare-method");
   details.open=false;
   methodSlot.replaceWith(details);
   methodSlot=null;
 }
 function close(){
   restoreMethod();
   if(overlay.hidden)return;
   overlay.hidden=true;
   if(owner){owner.setAttribute("aria-expanded","false");owner.focus({preventScroll:true})}
   owner=null;
 }
 function open(button){
   const key=button.dataset.hzmHelp;
   const topic=labGuide(key)||LAB_HELP_CONTENT[key];
   if(!topic)return;
   owner=button;
   $("hzm-glossary-kicker").textContent=topic.kicker;
   $("hzm-glossary-title").textContent=topic.title;
   $("hzm-glossary-intro").textContent=topic.lead;
   const content=$("hzm-glossary-content");
   restoreMethod();
   content.replaceChildren();
   for(const [heading,body] of topic.points){
     const card=document.createElement("div");card.className="hzm-glossary-item";
     const h=document.createElement("strong");h.textContent=heading;
     const paragraph=document.createElement("p");paragraph.textContent=body;
     card.append(h,paragraph);content.appendChild(card);
   }
   if(key==="radar"||key==="trend"){
     $("lab-range-context").textContent=$("hzm-compare-status").textContent;
     const details=$("hzm-compare-method");
     methodSlot=document.createComment("comparison-method");
     details.replaceWith(methodSlot);
     content.appendChild(details);
     details.open=true;
   }
   if(key==="quality"){
     const detail=document.createElement("p");
     detail.className="hzm-glossary-item";
     detail.textContent=comparisonText(
       "Zestaw statystyk zaawansowanych wymaga tempa i obu wskaźników efektywności dla obu drużyn. Symbol ≈ oznacza szacunek tempa na podstawie rzutów, zbiórek w ataku i strat z zakończonych meczów. Raport przy obliczeniu może różnić się od bieżącego.",
       "Advanced data requires pace and both ratings for both teams. ≈ marks estimated pace from shots, offensive rebounds and turnovers in completed games. The report at calculation time may differ from the current one.");
     content.appendChild(detail);
   }
   const note=document.createElement("p");note.className="hzm-glossary-note";
   note.textContent=topic.note;content.appendChild(note);
   overlay.hidden=false;
   button.setAttribute("aria-expanded","true");
   $("hzm-glossary-close")?.focus({preventScroll:true});
 }
 // Event delegation also covers any info icons reinserted by page render.
 document.addEventListener("click",event=>{
   const btn=event.target.closest?.("[data-hzm-help]");
   if(!btn||(!LAB_HELP_CONTENT[btn.dataset.hzmHelp]&&!labGuide(btn.dataset.hzmHelp)))return;
   event.preventDefault();event.stopPropagation();
   if(!overlay.hidden)close();
   open(btn);
 });
 for(const id of ["hzm-glossary-close","hzm-glossary-ok"])
   $(id)?.addEventListener("click",close);
 overlay.addEventListener("click",event=>{if(event.target===overlay)close()});
 document.addEventListener("keydown",event=>{
   if(overlay.hidden)return;
   if(event.key==="Escape"){event.preventDefault();close();return}
   if(event.key!=="Tab")return;
   const items=Array.from(dialog.querySelectorAll("button:not([disabled]),a[href],[tabindex]:not([tabindex='-1'])"))
     .filter(node=>!node.hidden);
   if(!items.length){event.preventDefault();dialog.focus();return}
   const first=items[0],last=items[items.length-1];
   if(event.shiftKey&&(document.activeElement===first||!dialog.contains(document.activeElement))){
     event.preventDefault();last.focus();
   }else if(!event.shiftKey&&(document.activeElement===last||!dialog.contains(document.activeElement))){
     event.preventDefault();first.focus();
   }
 });
}

function bindChartInteraction(){
 const interval=$("hzm-interval-panel");
 if(interval)interval.addEventListener("change",()=>{
   const inputs=[$("hzm-interval-from"),$("hzm-interval-to")];
   const [from,to]=inputs.map(input=>input.valueAsNumber);
   const valid=Number.isInteger(from)&&Number.isInteger(to)&&from>=0&&to<=600&&to>=from;
   inputs.forEach(input=>input.setAttribute("aria-invalid",String(!valid)));
   if(!valid){$("hzm-interval-chance").textContent="Zakres 0–600, od ≤ do";return;}
   manualInterval={key:interval.dataset.key,from,to};
   const game=gamesForDay(state.lastHome).games.find(item=>item.id===state.gameId);
   showDistributionOverview(trustedResult(state.lastPremium,game),game,state.lastPremium);
 });
 const plot=$("hzm-plot"),tabs=$("hzm-chart-tabs");
 let activePointer=null;
 if(!plot||!tabs)return;
 const handlePointer=event=>{
   const svg=plot.querySelector("svg.hzm-neon-curve");
   const {sim}=selectedChartContext();
   const bins=chartBins(sim?.distributions?.[state.chart]);
   if(!svg||bins.length<3)return;
   const line=chartLineAtPointer(event,svg,bins);
   if(line!==null)chooseChartLine(line);
 };
 plot.addEventListener("pointerdown",event=>{
   if(!event.target.closest?.("svg.hzm-neon-curve")||
     (event.button!==undefined&&event.button!==0))return;
   activePointer=event.pointerId;
   try{plot.setPointerCapture(event.pointerId)}catch(error){}
   handlePointer(event);
   event.preventDefault();
 });
 plot.addEventListener("pointermove",event=>{
   if(activePointer!==event.pointerId)return;
   handlePointer(event);
   event.preventDefault();
 });
 const finish=event=>{
   if(activePointer!==event.pointerId)return;
   if(event.type==="pointerup")handlePointer(event);
   activePointer=null;
   try{if(plot.hasPointerCapture?.(event.pointerId))plot.releasePointerCapture(event.pointerId)}catch(error){}
 };
 plot.addEventListener("pointerup",finish);
 plot.addEventListener("pointercancel",finish);
 plot.addEventListener("lostpointercapture",()=>{activePointer=null});
 plot.addEventListener("keydown",event=>{
   if(!event.target.closest?.("svg.hzm-neon-curve"))return;
   if(!["ArrowLeft","ArrowRight","Home","End","PageUp","PageDown"].includes(event.key))return;
   const {sim}=selectedChartContext();
   const dist=sim?.distributions?.[state.chart],bins=chartBins(dist);
   if(bins.length<3)return;
   const current=chartLineFor(dist,bins);
   const min=Math.max(0.5,bins[0].x+0.5);
   const max=Math.min(499.5,bins[bins.length-1].x+4.5);
   const next=event.key==="Home"?min:event.key==="End"?max:
     Math.max(min,Math.min(max,current+
       (event.key==="ArrowRight"?1:event.key==="ArrowLeft"?-1:event.key==="PageUp"?5:-5)));
   event.preventDefault();
   chooseChartLine(next);
 });
 // A manual line (e.g. sportsbook 229.5) need not coincide with a five-point
 // histogram bin. Use the same exact simulation counts as dragging.
 const input=$("hzm-ou-line");
 const applyInput=final=>{
   if(!input||input.disabled)return;
   const parsed=validChartLine(input.value);
   if(parsed!==null){chooseChartLine(parsed,"input");return}
   if(!final)return; // allow intermediate typing
   input.setAttribute("aria-invalid","true");
   const hint=$("hzm-chart-source");
   if(hint)hint.textContent="Podaj linię z końcówką ,5 (np. 229,5); dozwolony zakres: 0,5–499,5.";
 };
 input?.parentElement?.querySelectorAll?.("[data-hzm-step]").forEach(button=>{
   button.addEventListener("click",()=>{
     const current=validChartLine(input.value);
     if(!input.disabled&&current!==null)chooseChartLine(current+(button.dataset.hzmStep==="+"?1:-1),"step");
   });
 });
 input?.addEventListener("input",()=>applyInput(false));
 input?.addEventListener("change",()=>applyInput(true));
 input?.addEventListener("keydown",event=>{
   if(event.key==="Enter"){event.preventDefault();applyInput(true);input.blur()}
 });
 tabs.addEventListener("click",event=>{
   const tab=event.target.closest?.("[data-hzm-chart]");
   if(!tab||!["match","away","home"].includes(tab.dataset.hzmChart))return;
   event.preventDefault();event.stopPropagation();
   if(state.chart===tab.dataset.hzmChart)return;
   state.chart=tab.dataset.hzmChart;
   const {game,sim}=selectedChartContext();
   showChart(sim,game,state.lastPremium);
 });
}

function showChart(sim,game,premium){
  showDistributionOverview(sim,game,premium);
  const tabs=$("hzm-chart-tabs").querySelectorAll("button");
  tabs.forEach(btn=>{
    btn.classList.toggle("active",btn.dataset.hzmChart===state.chart);
    if(btn.dataset.hzmChart==="away")btn.textContent=game?.away||"GOŚCIE";
    if(btn.dataset.hzmChart==="home")btn.textContent=game?.home||"GOSPODARZE";
    btn.setAttribute("aria-pressed",String(btn.dataset.hzmChart===state.chart));
  });
  $("hzm-away-average-label").textContent="Śr. "+(game?.away||"goście");
  $("hzm-home-average-label").textContent="Śr. "+(game?.home||"gospodarze");
  $("hzm-away-average").textContent=sim&&!sim.error?fmt(sim.away_points):"—";
  $("hzm-home-average").textContent=sim&&!sim.error?fmt(sim.home_points):"—";
  $("hzm-total-average").textContent=sim&&!sim.error?fmt(sim.total_points):"—";
  const code=state.chart==="match"?"MECZ":state.chart==="away"?game?.away:game?.home;
  const heading=$("hzm-chart-heading");if(heading)heading.textContent=state.chart==="match"?comparisonText("Rozkład punktów meczu","Game score distribution"):comparisonText("Rozkład punktów ","Score distribution · ")+(code||comparisonText("drużyny","team"));
  $("hzm-chart-context").textContent=(code==="MECZ"?comparisonText("MECZ","GAME"):code||"NBA")+comparisonText(" · 5 000 symulacji · "," · 5,000 simulations · ")+modelLabel();
  $("hzm-chart-source").textContent="Średnie wyłącznie z 5 000 symulacji; model eksperymentalny.";
  const range=$("hzm-lab-range");
  if(range)range.textContent="Przedział 80%: —";
  const plot=$("hzm-plot");
  if(!premium?.entitled){
    const auth=state.lastAuth||{};
    const configured=auth.configured===true,role=String(auth.role||"guest");
    const message=!configured?
      "Na serwerze nie skonfigurowano logowania kont Premium. Administrator musi włączyć OIDC w Streamlit Cloud Secrets.":
      role==="free"?
      "Ta sesja ma rolę FREE. Zaloguj się na konto administratora lub sprawdź przypisanie uprawnień konta w konfiguracji serwera.":
      "Nie jesteś zalogowany na konto z dostępem Premium. Administrator uzyskuje Premium bez abonamentu po uwierzytelnieniu.";
    const action=configured&&role==="guest"?"Zaloguj się":
      "Otwórz Ustawienia konta";
    plot.innerHTML='<div class="hzm-no-chart hzm-locked-diagnostic" role="status">'+
      '<strong>Symulacje wymagają uwierzytelnienia</strong>'+
      '<span>'+esc(message)+'</span>'+
      '<button id="hzm-sim-auth-action" type="button" class="hzm-sim-auth-action">'+
      esc(action)+'</button></div>';
    return;
  }
  if(!game){plot.innerHTML='<div class="hzm-no-chart">Wybierz spotkanie NBA.</div>';return}
  if(!sim){plot.innerHTML='<div class="hzm-no-chart">Obliczanie symulacji wybranego meczu…</div>';return}
  if(sim.error){plot.innerHTML='<div class="hzm-no-chart">'+esc(sim.error)+'</div>';return}
  const dist=sim.distributions?.[state.chart];
  plot.innerHTML=chartSvg(dist,code);
  if(range&&dist&&Number.isFinite(Number(dist.p10))&&Number.isFinite(Number(dist.p90))&&
     dist.p10!==null&&dist.p90!==null){
   range.textContent="Przedział 80%: "+fmt(dist.p10)+" – "+fmt(dist.p90)+" pkt";
  }
  if(chartBins(dist).length){
    const bins=chartBins(dist),line=chartLineFor(dist,bins);
    const profile=chartOverUnderAt(dist,bins,line);
    $("hzm-chart-source").textContent="Przesuń punkt lub wpisz linię OVER/UNDER · "+
      fmt(line)+" pkt · O "+(profile?.approx?"≈":"")+percent(profile?.over)+
      " / U "+(profile?.approx?"≈":"")+percent(profile?.under);
  }
}
function safeProjection(value){
 return value!==null&&value!==undefined&&value!==""&&Number.isFinite(Number(value))&&Number(value)>=0
  ?Number(value):null;
}

function playerInitials(item){
 return String(item?.name||"").split(/\s+/).filter(Boolean).slice(0,2)
   .map(name=>name[0]).join("").toUpperCase().slice(0,3);
}
function playerAvatar(item,large=false){
 // Keep the retired/legacy roster copyright-safe too: the hidden old view
 // must not make unintended ESPN headshot network requests in parallel.
 const initials=playerInitials(item);
 return '<span class="hzm-player-avatar'+(large?' large':'')+'" aria-hidden="true">'+
   '<span class="hzm-avatar-fallback">'+esc(initials||"NBA")+'</span></span>';
}
function playerMetric(item,market){
 const a=safeProjection(item?.pts),b=safeProjection(item?.reb),c=safeProjection(item?.ast);
 if(["Out","Doubtful","Questionable","Day-to-day","Sprzeczne","Inny / niepotwierdzony"].includes(item?.availability))return null;
 return market==="PTS"?a:market==="REB"?b:market==="AST"?c:
   market==="PRA"&&a!==null&&b!==null&&c!==null?a+b+c:null;
}
function playerHistory(item,market){
 const data=Array.isArray(item?.history)?item.history:[];
 const key=market.toLowerCase();
 return data.filter(row=>row&&/^\d{4}-\d{2}-\d{2}$/.test(String(row.date||""))&&
    safeProjection(row[key])!==null).slice(-15).map(row=>({
     date:row.date,value:Number(row[key])
   }));
}
function historyMean(rows,count){
 return rows.length>=count?rows.slice(-count).reduce((sum,row)=>sum+row.value,0)/count:null;
}
function playerInspector(item,players,game,withMinutes){
 const container=$("hzm-player-inspector");
 if(!container)return;
 if(!item){
  container.innerHTML='<div class="hzm-inspector-placeholder">Wybierz zawodnika, aby zobaczyć jego projekcję i historyczne występy.</div>';
  return;
 }
 const name=String(item.name||"").slice(0,70),code=String(item.team||"").slice(0,4);
 const status=withMinutes?String(item.availability||"Niezweryfikowany").slice(0,50):"";
 const out=withMinutes&&status==="Out";
 const forecasts=["PTS","REB","AST","PRA"].map(key=>[key,playerMetric(item,key)]);
 const metrics=forecasts.map(([key,value])=>
  '<div class="hzm-inspector-metric'+(key==="PRA"?' pra':'')+
  (key===state.playerMarket?' current':'')+'"><span>'+key+
  '</span><strong>'+fmt(value)+'</strong></div>').join("");
 const sample=withMinutes&&Number.isInteger(Number(item.minutes_sample))?Math.max(0,Number(item.minutes_sample)):0;
 const minutes=withMinutes?safeProjection(item.minutes):null;
 const minuteLabel=withMinutes
  ?minutes===null?'— · brak danych':fmt(minutes)+' min ('+sample+' gier)'
  :'— · '+esc(modelLabel());
 const recent=playerHistory(item,state.playerMarket);
 const l5=historyMean(recent,5);
 const statusText=withMinutes?("ESPN: "+status):"Dostępność: nieoceniana w tym modelu";
 const statusClass=out?" is-out":["Questionable","Doubtful","Day-to-day","Sprzeczne"].includes(status)?" is-uncertain":"";
 const playerPosition=["PG","SG","SF","PF","C","G","F"].includes(item.position)?item.position:"";
 container.innerHTML=
  '<div class="hzm-inspector-identity">'+playerAvatar(item,true)+
  '<div class="hzm-inspector-identity-copy"><div class="hzm-inspector-top"><span>PLAYER FORECAST · '+esc(modelLabel())+'</span><strong>'+esc(code)+'</strong></div>'+
  '<h3>'+esc(name)+'</h3><div class="hzm-inspector-sub">'+esc(code)+
  (playerPosition?' · '+esc(playerPosition):'')+' · szacunek na wybrany mecz</div></div></div>'+
  '<div class="hzm-inspector-metrics">'+metrics+'</div>'+
  '<span class="hzm-inspector-status'+statusClass+'">'+esc(statusText)+'</span>'+
  '<div class="hzm-inspector-facts"><div title="Minuty: brak zweryfikowanego szacunku w modelach bez estymatora minut"><span>◷</span> Minuty<strong>'+minuteLabel+'</strong></div>'+
  '<div><span>⌁</span> Forma L5 · '+state.playerMarket+'<strong>'+(l5!==null?fmt(l5):'— · '+recent.length+'/5')+'</strong></div>'+
  '<div><span>▥</span> Historia ESPN<strong>'+recent.length+' występów</strong></div>'+
  '<div><span>ⓘ</span> Model<strong>'+esc(modelLabel())+'</strong></div></div>'+
  '<p class="hzm-inspector-disclaimer">'+(out?
    'ESPN: OUT — model nie pokazuje projekcji aktywnego występu.':
    'PRA to suma średnich PTS + REB + AST, nie odrębny rozkład. Historia to rzeczywiste wyniki, a nie prognoza.')+
  '</p>'+(withMinutes&&players?.minutes_warning?
    '<small class="hzm-inspector-warning">'+esc(players.minutes_warning)+'</small>':'')+
  '<div class="hzm-inspector-actions" role="group" aria-label="Historia w Player Props">'+
  (out?'':forecasts.map(([key,value])=>value===null?'':'<button type="button" data-hzm-history-market="'+key+'"'+
    (state.fromProps?.market===key?' class="is-related"':'')+
    '>Historia '+key+' ›</button>').join(""))+'</div>'+
  (state.fromProps?.name===name&&state.fromProps?.team===code?
    '<button type="button" class="hzm-return-to-props" data-hzm-return-props>← Wróć do Player Props</button>':'');
}
function playerHistogramMarkup(item,market){
 const history=playerHistory(item,market);
 const model=playerMetric(item,market);
 if(history.length<3)return '<div class="hzm-player-plot-empty">Za mało potwierdzonych występów do wykresu (min. 3).</div>';
 const values=history.map(row=>row.value);
 const lo=Math.max(0,Math.floor(Math.min(...values,model??Infinity)-3));
 const hi=Math.max(lo+6,Math.ceil(Math.max(...values,model??0)+3));
 const count=Math.min(17,Math.max(7,Math.ceil((hi-lo)/3)));
 const step=(hi-lo)/count,bins=Array(count).fill(0);
 values.forEach(v=>{const index=Math.min(count-1,Math.max(0,Math.floor((v-lo)/step)));bins[index]++});
 const max=Math.max(...bins,1),x0=34,x1=552,y0=22,y1=164;
 const toX=v=>x0+((v-lo)/(hi-lo))*(x1-x0);
 const bars=bins.map((c,i)=>{
  const x=x0+i*(x1-x0)/count+1.4,w=(x1-x0)/count-2.8;
  const y=y1-c/max*117;
  return '<rect x="'+x.toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+Math.max(1,w).toFixed(1)+
   '" height="'+(y1-y).toFixed(1)+'" rx="2" fill="'+(i<count*.55?'url(#hzm-hist-blue)':'url(#hzm-hist-purple)')+'"/>';
 }).join("");
 const tickValues=Array.from({length:6},(_,i)=>lo+(hi-lo)*i/5);
 const ticks=tickValues.map(v=>'<text x="'+toX(v).toFixed(1)+'" y="188" fill="#a2bdd9" font-size="12" text-anchor="middle">'+
  Math.round(v)+'</text>').join("");
 const grids=Array.from({length:4},(_,i)=>'<line x1="'+x0+'" y1="'+(y1-i*35)+'" x2="'+x1+
  '" y2="'+(y1-i*35)+'" stroke="#365179" opacity=".55" stroke-width=".7"/>').join("");
 const projection=model===null?'':('<line x1="'+toX(Math.max(lo,Math.min(hi,model))).toFixed(1)+
  '" y1="17" x2="'+toX(Math.max(lo,Math.min(hi,model))).toFixed(1)+
  '" y2="'+y1+'" stroke="#f0c2ff" stroke-width="2" stroke-dasharray="5 4"/>'+
  '<text x="'+Math.min(x1-50,Math.max(x0+54,toX(model))).toFixed(1)+
  '" y="14" text-anchor="middle" fill="#f4ddff" font-weight="900" font-size="11">Proj. '+fmt(model)+'</text>');
 return '<svg viewBox="0 0 574 205" role="img" aria-label="'+esc('Historyczny histogram '+market+', '+history.length+' meczów')+'">'+
  '<defs><linearGradient id="hzm-hist-blue" x2="0" y2="1"><stop stop-color="#14efff"/><stop offset="1" stop-color="#1460ad"/></linearGradient>'+
  '<linearGradient id="hzm-hist-purple" x2="0" y2="1"><stop stop-color="#f369f6"/><stop offset="1" stop-color="#5d35b2"/></linearGradient></defs>'+
  grids+bars+projection+ticks+'</svg>';
}
function playerTrendMarkup(item,market,n){
 const history=playerHistory(item,market);
 if(history.length<3)return '<div class="hzm-player-plot-empty">Brak przynajmniej 3 potwierdzonych występów ESPN.</div>';
 const rows=history.slice(-n),values=rows.map(row=>row.value);
 const low=Math.max(0,Math.floor(Math.min(...values)-3));
 const high=Math.max(low+4,Math.ceil(Math.max(...values)+3));
 const x0=38,x1=526,y0=20,y1=154;
 const xy=(v,i)=>[x0+(rows.length<2?0:i/(rows.length-1)*(x1-x0)),
   y1-(v-low)/(high-low)*(y1-y0)];
 const points=values.map((v,i)=>xy(v,i));
 const line=points.map(([x,y])=>x.toFixed(2)+','+y.toFixed(2)).join(' ');
 const area='M '+points[0][0]+','+y1+' L '+points.map(([x,y])=>x.toFixed(1)+','+y.toFixed(1)).join(' L ')+
  ' L '+points[points.length-1][0]+','+y1+' Z';
 const circles=points.map(([x,y],i)=>'<circle cx="'+x.toFixed(1)+'" cy="'+y.toFixed(1)+'" r="4.2" fill="#f4fcff" stroke="#48eaff" stroke-width="2"/>'+
  '<text x="'+x.toFixed(1)+'" y="'+Math.max(13,y-11).toFixed(1)+'" font-size="10" font-weight="800" text-anchor="middle" fill="#e8dcff">'+fmt(values[i])+'</text>').join("");
 const grids=Array.from({length:4},(_,i)=>'<line x1="'+x0+'" x2="'+x1+'" y1="'+(y1-38*i)+'" y2="'+(y1-38*i)+'" stroke="#365179" stroke-width=".7" opacity=".55"/>').join("");
 return '<svg viewBox="0 0 552 184" role="img" aria-label="'+esc('Forma historyczna '+market+', '+rows.length+' z '+n+' meczów')+'">'+
  '<defs><linearGradient id="hzm-trend-glow" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#bc6eff" stop-opacity=".38"/><stop offset="1" stop-color="#0a2446" stop-opacity="0"/></linearGradient></defs>'+
  grids+'<path d="'+area+'" fill="url(#hzm-trend-glow)"/><polyline points="'+line+
  '" fill="none" stroke="#18eafa" stroke-width="2.3"/>'+circles+
  '<text x="'+x1+'" y="179" fill="#91b9d5" text-anchor="end" font-size="10">ESPN · '+rows.length+' obserwacji</text></svg>';
}
function showPlayerAnalytics(item){
 const hist=$("hzm-player-histogram"),trend=$("hzm-player-trend"),rates=$("hzm-player-rates"),averages=$("hzm-player-averages");
 if(!hist||!trend||!rates||!averages)return;
 const market=state.playerMarket;
 $("hzm-player-chart-name").textContent=item?.name||"wybrany zawodnik";
 $("hzm-player-rate-metric").textContent=market;
 $("hzm-player-trend-metric").textContent=market;
 $("hzm-player-average-metric").textContent=market;
 for(const b of document.querySelectorAll("[data-hzm-player-market]")){
  const active=b.dataset.hzmPlayerMarket===market;
  b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active));
 }
 for(const b of document.querySelectorAll("[data-hzm-history-window]")){
  const active=b.dataset.hzmHistoryWindow==="season"
     ?state.playerHistoryWindow==="season"
     :Number(b.dataset.hzmHistoryWindow)===state.playerHistoryWindow;
  b.classList.toggle("active",active);b.setAttribute("aria-pressed",String(active));
 }
 if(!item){
  hist.innerHTML='<div class="hzm-player-plot-empty">Wybierz zawodnika z listy.</div>';
  trend.innerHTML='<div class="hzm-player-plot-empty">Brak wybranego zawodnika.</div>';
  rates.innerHTML='<div class="hzm-player-plot-empty">—</div>';
  averages.innerHTML='<div class="hzm-player-plot-empty">—</div>';
  $("hzm-player-rates-source").textContent="Źródło: wcześniejsze mecze ESPN";
  return;
 }
 const rows=playerHistory(item,market);
 hist.innerHTML=playerHistogramMarkup(item,market);
 trend.innerHTML=playerTrendMarkup(item,market,
  state.playerHistoryWindow==="season"?rows.length:state.playerHistoryWindow);
 $("hzm-player-rates-source").textContent="Historyczna częstość · "+rows.length+" meczów (nie prawdopodobieństwo modelu)";
 const projection=playerMetric(item,market);
 if(projection!==null&&rows.length>=3){
  const anchor=Math.max(0.5,Math.round(projection/5)*5-7.5);
  rates.innerHTML=[0,5,10,15].map(k=>{
   const line=anchor+k;
   const over=rows.filter(r=>r.value>line).length;
   const pct=over/rows.length*100;
   return '<div><span>&gt; '+fmt(line)+'</span><strong>'+fmt(pct)+'%</strong></div>';
  }).join('');
 }else rates.innerHTML='<div class="hzm-player-plot-empty">Niepełna próba historyczna.</div>';
 averages.innerHTML=[5,10,15].map(n=>{
  const mean=historyMean(rows,n);
  return '<div><span>L'+n+'</span><strong>'+fmt(mean)+'</strong>'+
    '<small>'+(rows.length>=n?n+' meczów':'próba '+rows.length+'/'+n)+'</small></div>';
 }).join('')+'<div><span>Sezon</span><strong>—</strong><small>brak pełnej próby</small></div>';
 $("hzm-player-averages-source").textContent="Przed wybranym meczem · "+rows.length+
  " potwierdzonych występów; niepełne okna i sezon oznaczono —.";
}
function showPlayers(premium,players,game){
 const panel=$("hzm-players-panel"),button=$("hzm-expand-players"),rows=$("hzm-player-rows");
 const projections=$("hzr-open-projections"),total=premium?.entitled===true&&Array.isArray(players?.players)?players.players.length:0;
 if(projections){
   projections.disabled=total===0;
   projections.textContent=comparisonText("Zobacz wszystkie projekcje zawodników","View all player projections")+(total?" ("+total+")":"")+" ›";
 }
 const focused=state.view==="players",withMinutes=state.model==="research_context_v75"&&focused;
 const version=$("hzm-player-version");
 if(version)version.textContent=state.model==="research_context_v75"?"V7.5":state.model==="research_form_v74"?"V7.4":"V7.2";
 const headings=$("hzm-player-headings");
 headings.classList.toggle("with-min",withMinutes);
 headings.innerHTML=focused?(withMinutes?'<span>MIN</span>':'')+'<span>PTS</span><span>REB</span><span>AST</span>':
   '<span>PTS</span><span>REB</span><span>AST</span><span>PRA</span>';
 for(const side of ["away","home"]){
   const btn=$("hzm-result-team-"+side);
   if(btn)btn.textContent=game?.[side]|| (side==="away"?"GOŚCIE":"GOSP.");
 }
 $("hzm-players-panel")?.querySelectorAll("[data-hzm-result-team]").forEach(button=>{
   if(button.dataset.hzmResultTeam==="all")button.textContent=comparisonText("WSZYSCY","ALL");
   button.setAttribute("aria-pressed",String(button.dataset.hzmResultTeam===state.resultTeam));
 });
 panel.classList.toggle("expanded",state.expanded);
 button.setAttribute("aria-expanded",String(state.expanded));
 button.innerHTML=(state.expanded?'Zwiń listę':'Rozwiń pełną listę zawodników')+' <span aria-hidden="true">⌄</span>';
 const search=$("hzm-player-search"),count=$("hzm-player-count");
 if(search&&search.value!==state.playerQuery)search.value=state.playerQuery;
 const codes={away:game?.away||"Goście",home:game?.home||"Gospodarze"};
 for(const side of ["away","home"]){const element=$("hzm-player-team-"+side);if(element)element.textContent=codes[side]}
 $("hzm-player-tools")?.querySelectorAll("[data-hzm-player-team]").forEach(element=>{
   const active=element.dataset.hzmPlayerTeam===state.playerTeam;
   element.setAttribute("aria-pressed",String(active));element.classList.toggle("selected",active);
 });
 const inspector=$("hzm-player-inspector");
 if(!premium?.entitled){
   rows.innerHTML='<div class="hzm-no-players">'+(state.expanded
     ?'Pełna lista i projekcje graczy wymagają zweryfikowanej subskrypcji Premium.'
     :'Projekcje PTS, REB i AST są dostępne w Premium.')+'</div>';
   if(count)count.textContent="";
   if(inspector)inspector.innerHTML='<div class="hzm-inspector-placeholder">Dane zawodników dostępne wyłącznie z aktywnym Premium.</div>';
   showPlayerAnalytics(null);
   return;
 }
 if(!players){
   rows.innerHTML='<div class="hzm-no-players">Pobieranie projekcji zawodników z ESPN…</div>';
   if(count)count.textContent="";
   playerInspector(null,players,game,withMinutes);showPlayerAnalytics(null);return;
 }
 if(!Array.isArray(players.players)||!players.players.length){
   rows.innerHTML='<div class="hzm-no-players">'+esc(players.error||'Brak zweryfikowanych danych zawodników.')+'</div>';
   if(count)count.textContent="0 zawodników";
   playerInspector(null,players,game,withMinutes);showPlayerAnalytics(null);return;
 }
 // Team and fixture identities come from the server-entitled selected game.
 const athletes=players.players.map((item,index)=>({item,index})).filter(({item})=>
   item&&[String(game?.away||"").toUpperCase(),String(game?.home||"").toUpperCase()]
     .includes(String(item.team||"").toUpperCase()));
 const query=state.playerQuery.trim().toLocaleLowerCase("pl");
 const filtered=focused?athletes.filter(({item})=>
   (state.playerTeam==="all"||String(item.team).toUpperCase()===String(codes[state.playerTeam]||"").toUpperCase())&&
   (!query||String(item.name||"").toLocaleLowerCase("pl").includes(query))):
   athletes.filter(({item})=>state.resultTeam==="all"||
     String(item.team||"").toUpperCase()===String(game?.[state.resultTeam]||"").toUpperCase());
 if(!focused)filtered.sort((a,b)=>(safeProjection(b.item.pts)??-1)-(safeProjection(a.item.pts)??-1));
 if(focused){
   const market=state.playerMarket;
   filtered.sort((a,b)=>(playerMetric(b.item,market)??-1)-(playerMetric(a.item,market)??-1));
 }
 const visible=filtered;
 if(count)count.textContent=focused?filtered.length+" z "+athletes.length+" zawodników":"";
 if(focused&&!filtered.some(p=>p.index===state.playerIndex))state.playerIndex=filtered[0]?.index??-1;
 if(!visible.length){
   rows.innerHTML='<div class="hzm-no-players">Brak zawodników spełniających wybrane filtry.</div>';
   playerInspector(null,players,game,withMinutes);showPlayerAnalytics(null);return;
 }
 const lastScroll=rows.scrollTop;
 rows.innerHTML=visible.map(({item,index})=>{
   const initials=playerInitials(item);
   const report=window.HoopzaroLabStatus(item);
   const statusHtml='<small class="'+(report.risk?"hzm-injured":"")+'">'+esc(item.team)+(report.short?" · "+esc(report.short):"")+'</small>';
   const avatar=focused?playerAvatar(item):'<span class="hzm-player-initials lab6-face" data-team="'+esc(item.team)+'">'+esc(initials)+'</span>';
   if(focused){
     const market=state.playerMarket;
     const scores=["PTS","REB","AST","PRA"].map(key=>
       '<span class="hzm-focus-stat'+(key===market?' active':'')+'">'+fmt(playerMetric(item,key))+'</span>').join("");
     return '<button type="button" class="hzm-player-row hzm-player-row-rich" data-hzm-player-index="'+index+
       '" aria-pressed="'+(index===state.playerIndex)+'" aria-label="'+esc('Projekcja '+item.name+', '+item.team)+'">'+
       avatar+'<span class="hzm-player-info"><strong title="'+esc(item.name)+'">'+esc(item.name)+'</strong>'+statusHtml+'</span>'+
       '<span class="hzm-player-stats">'+scores+'</span></button>';
   }
   const pts=safeProjection(item.pts);
   const meter=pts===null?0:Math.max(0,Math.min(100,Math.round(pts/40*100)));
   const pra=playerMetric(item,"PRA");
   const position=String(item.position||"").trim().toUpperCase();
   const positionLabel=/^(PG|SG|SF|PF|C|G|F|G-F|F-G|F-C|C-F)$/.test(position)?
     '<span class="hzm-position-tag" title="Potwierdzona pozycja: '+esc(position)+'">'+esc(position)+'</span>':"";
   return '<button type="button" class="hzm-player-row" data-hzm-player-index="'+index+
      '" aria-pressed="false" aria-label="'+esc('Szczegóły prognozy '+item.name+', '+item.team)+'">'+
     avatar+'<span class="hzm-player-info"><span class="hzm-player-name-line"><strong title="'+esc(item.name)+'">'+esc(item.name)+'</strong>'+positionLabel+'</span>'+statusHtml+
     '<span class="hzm-result-roster-bar" aria-hidden="true" title="Względna projekcja PTS, nie prawdopodobieństwo trafienia"><i style="width:'+meter+'%"></i></span></span>'+
     '<span class="hzm-player-stats"><span>'+fmt(item.pts)+'</span><span>'+fmt(item.reb)+
     '</span><span>'+fmt(item.ast)+'</span><span>'+fmt(pra)+'</span></span></button>';
 }).join("");
 rows.scrollTop=lastScroll;
 if(!state.expanded&&filtered.length>4)button.textContent=comparisonText("Pokaż wszystkich zawodników","Show all players")+" ("+filtered.length+") ▾";
 if(focused){
   const item=filtered.find(p=>p.index===state.playerIndex)?.item||null;
   playerInspector(item,players,game,withMinutes);
   showPlayerAnalytics(item);
 }else if(inspector)inspector.innerHTML='';
}

function maybeLoadPaid(game,premium,sim,players){
  if(!premium?.entitled||!game||!["scheduled","final"].includes(game.state))return;
  // The Backtest panel has its own server endpoint and needs no selected-game
  // simulation. Team Comparison reuses the historical facts for its fixture.
  if(state.view==="backtest")return;
  const fixtureKey=state.day+"|"+game.id+"|";
  const key=fixtureKey+state.model;
  if(state.view==="comparison"&&(comparisonResponse(premium,game)||state.gamePending.startsWith(fixtureKey)))return;
  if(!sim&&state.gamePending!==key){
    state.gamePending=key;
    callbacks?.loadGame?.(state.day,game.id,state.model);
  }
  const needsPlayers=state.view==="players"||state.view==="results"||
    state.view==="scenario"||state.view==="flow";
  if(needsPlayers&&sim&&!sim.error&&!players&&state.playersPending!==key){
    state.playersPending=key;
    callbacks?.loadPlayers?.(state.day,game.id,state.model);
  }
}
/* Approved Premium Scenario Lab: one verified comparison pipeline for
   counters, OVER/UNDER, two Monte Carlo curves and explanatory insights.
   No data is invented while a what-if job is pending. */
function scenarioResultContext(game,sim,premium){
 const eligible=premium?.entitled===true&&game?.state==="scheduled"&&
   Date.parse(game?.start||"")>Date.now()&&sim&&!sim.error;
 const r=eligible?premium?.scenario:null;
 const matched=!!r&&r.date===state.day&&String(r.game_id)===String(game.id)&&
   r.model_id===state.model&&r.pace_pct===state.scenarioPct&&
   Number(r.off_away_pct??0)===state.offAwayPct&&
   Number(r.off_home_pct??0)===state.offHomePct&&!r.error;
 const valid=(n)=>n!==null&&n!==undefined&&n!==""&&Number.isFinite(Number(n));
 return {eligible:!!eligible,record:matched?r:null,
   ready:matched&&valid(r?.scenario?.total_points)&&valid(r?.baseline?.total_points)};
}
function scenarioCurveMarkup(baseDistribution,newDistribution){
 const binsBase=chartBins(baseDistribution),binsNew=chartBins(newDistribution);
 if(binsBase.length<3)return '<text x="250" y="78" font-size="12" text-anchor="middle" fill="#a5c8e5">Wykres będzie dostępny po symulacji modelu</text>';
 const all=binsBase.concat(binsNew),left=45,right=484,top=22,bottom=128;
 const xmin=Math.min(...all.map(b=>b.x)),xmax=Math.max(...all.map(b=>b.x))+5;
 const pmax=Math.max(10,...all.map(b=>b.p))*1.18;
 const xx=x=>left+(x-xmin)/(xmax-xmin)*(right-left);
 const yy=p=>bottom-p/pmax*(bottom-top);
 function curve(bins){
   const pts=bins.map(b=>({x:xx(b.x+2.5),y:yy(b.p)}));
   if(!pts.length)return "";
   let d='M '+pts[0].x.toFixed(2)+' '+pts[0].y.toFixed(2);
   for(let i=0;i<pts.length-1;i++){
     const p0=pts[Math.max(0,i-1)],p1=pts[i],p2=pts[i+1],p3=pts[Math.min(pts.length-1,i+2)];
     const c1x=p1.x+(p2.x-p0.x)/6,c1y=p1.y+(p2.y-p0.y)/6;
     const c2x=p2.x-(p3.x-p1.x)/6,c2y=p2.y-(p3.y-p1.y)/6;
     d+=' C '+[c1x,c1y,c2x,c2y,p2.x,p2.y].map(n=>n.toFixed(2)).join(' ');
   }
   return d;
 }
 const b=curve(binsBase),n=binsNew.length>=3?curve(binsNew):"";
 const area=(path,arr)=>path+' L '+xx(arr[arr.length-1].x+2.5).toFixed(2)+' '+bottom+
   ' L '+xx(arr[0].x+2.5).toFixed(2)+' '+bottom+' Z';
 const grid=Array.from({length:5},(_,i)=>{
   const p=Math.round(pmax*i/4),y=yy(p).toFixed(2);
   return '<line x1="'+left+'" x2="'+right+'" y1="'+y+'" y2="'+y+'" class="hzm-scenario-gridline"/>'+
     '<text x="37" y="'+(Number(y)+3)+'" text-anchor="end" class="hzm-scenario-axis">'+p+'%</text>';
 }).join('');
 const tickCount=Math.min(8,Math.max(1,Math.floor((xmax-xmin)/5)));
 const ticks=Array.from({length:tickCount+1},(_,i)=>{
   const val=Math.round((xmin+(xmax-xmin)*i/tickCount)/5)*5;
   return '<text x="'+xx(val).toFixed(2)+'" y="151" text-anchor="middle" class="hzm-scenario-axis">'+val+'</text>';
 }).join('');
 function avgMarker(dist,style){
   const mean=Number(dist?.average);
   if(!Number.isFinite(mean)||mean<xmin||mean>xmax)return "";
   const x=xx(mean),other=style==="base"?newDistribution:baseDistribution;
   const second=Number(other?.average);
   const close=n&&Number.isFinite(second)&&second>=xmin&&second<=xmax&&Math.abs(xx(second)-x)<64;
   // Separate labels only. The dashed guides stay on the true means.
   const first=mean<second||(mean===second&&style==="base");
   const pairStart=close?Math.max(left,Math.min(right-124,(x+xx(second))/2-62)):0;
   const px=close?pairStart+(first?0:64):Math.max(left,Math.min(right-60,x-30));
   return '<line x1="'+x.toFixed(2)+'" x2="'+x.toFixed(2)+'" y1="28" y2="'+bottom+
     '" class="hzm-scenario-avg-guide '+style+'"/>'+
     '<path d="M'+(px+30)+' 22 L'+x+' 28" class="hzm-scenario-avg-guide '+style+'"/>'+
     '<rect x="'+px.toFixed(2)+'" y="1" width="60" height="22" rx="5" class="hzm-scenario-avg-bg '+style+'"/>'+
     '<text x="'+(px+30).toFixed(2)+'" y="17" text-anchor="middle" class="hzm-scenario-avg-label">'+fmt(mean)+'</text>';
 }
 return '<defs>'+
   '<linearGradient id="hzm-scenario-fill-base" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#0ceefa" stop-opacity=".49"/><stop offset="1" stop-color="#08b7e4" stop-opacity=".02"/></linearGradient>'+
   '<linearGradient id="hzm-scenario-fill-new" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#f368ff" stop-opacity=".42"/><stop offset="1" stop-color="#8a37ec" stop-opacity=".01"/></linearGradient>'+
   '<filter id="hzm-scenario-glow"><feGaussianBlur stdDeviation="2.4"/></filter>'+
   '</defs>'+
   grid+ticks+'<path d="'+area(b,binsBase)+'" fill="url(#hzm-scenario-fill-base)"/>'+
   '<path class="hzm-scenario-line base glow" d="'+b+'" filter="url(#hzm-scenario-glow)"/>'+
   '<path class="hzm-scenario-line base" d="'+b+'"/>'+
   (n?'<path d="'+area(n,binsNew)+'" fill="url(#hzm-scenario-fill-new)"/>'+
      '<path class="hzm-scenario-line whatif glow" d="'+n+'" filter="url(#hzm-scenario-glow)"/>'+
      '<path class="hzm-scenario-line whatif" d="'+n+'"/>':"")+
   binsBase.map(bin=>{
    const alt=binsNew.find(v=>v.x===bin.x);
    return '<rect x="'+xx(bin.x)+'" y="'+top+'" width="'+(xx(bin.x+5)-xx(bin.x))+'" height="'+(bottom-top)+'" fill="transparent"><title>'+bin.x+'–'+(bin.x+4)+' · '+comparisonText("Baza ","Base ")+percent(bin.p)+(alt?comparisonText(" · Scenariusz "," · Scenario ")+percent(alt.p):"")+'</title></rect>';
   }).join("")+avgMarker(baseDistribution,"base")+
   (n?avgMarker(newDistribution,"whatif"):"");
}
function updateScenarioPremiumDetails(game,sim,premium){
 const current=scenarioResultContext(game,sim,premium);
 const eligible=!!(premium?.entitled&&game&&sim&&!sim.error);
 const neutral=eligible&&!state.scenarioPct&&!state.offAwayPct&&!state.offHomePct;
 const ready=current.ready&&!neutral,record=ready?current.record:null;
 const set=(id,value)=>{const el=$(id);if(el)el.textContent=value};
 const n=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v))?Number(v):null;
 const pct=v=>n(v)!==null&&n(v)>=0&&n(v)<=100?percent(v):"—";
 const get=side=>game?.[side]|| (side==="away"?"GOŚCIE":"GOSPODARZE");
 const contextKey=state.day+"|"+String(game?.id||"")+"|"+state.model;
 if(state.scenarioOuContext!==contextKey){
   state.scenarioOuContext=contextKey;
   state.scenarioOuLine=n(sim?.total_points)!==null?Math.floor(Number(sim.total_points))+0.5:229.5;
 }
 for(const [id,team] of [["hzm-scenario-row-away",get("away")],["hzm-scenario-row-home",get("home")]])
   set(id,team+" — punkty");
 $("hzm-scenario-panel")?.querySelectorAll("[data-hzm-away-name]").forEach(el=>el.textContent=get("away"));
 $("hzm-scenario-panel")?.querySelectorAll("[data-hzm-home-name]").forEach(el=>el.textContent=get("home"));
 $("hzm-scenario-panel")?.querySelectorAll("[data-hzm-scenario-preset]").forEach(button=>{
   const v=SCENARIO_PRESETS[button.dataset.hzmScenarioPreset];
   const selected=v&&v[0]===state.scenarioPct&&v[1]===state.offAwayPct&&v[2]===state.offHomePct;
   button.classList.toggle("is-active",!!selected);button.setAttribute("aria-pressed",String(!!selected));
 });
 const base=eligible?sim:null,result=ready?record.scenario:neutral?base:null,baseline=ready?record.baseline:sim;
 for(const side of ["away","home"]){
   const from=n(baseline?.[side+"_points"]),to=n(result?.[side+"_points"]);
   const prefix="hz-win-"+side;
   const before=eligible?n(baseline?.[side+"_win_pct"]):null,after=n(result?.[side+"_win_pct"]);
   const delta=before!==null&&after!==null?after-before:null;
   set(prefix+"-team",comparisonText("Wygrana ","Win ")+get(side));
   set(prefix+"-base",pct(before));
   set(prefix+"-new",pct(after));
   set(prefix+"-delta",delta===null?"—":(delta>0?"+":"")+fmt(delta)+" pp");
   const el=$( "hzm-scenario-table-"+side+"-delta");
   set("hzm-scenario-table-"+side+"-base",from===null?"—":fmt(from));
   set("hzm-scenario-table-"+side+"-new",to===null?"—":fmt(to));
   if(el){
     el.textContent=from!==null&&to!==null?(to-from>0?"+":"")+fmt(to-from):"—";
     el.classList.toggle("is-negative",from!==null&&to!==null&&to<from);
   }
 }
 const baseTotal=n(baseline?.total_points),newTotal=n(result?.total_points),change=baseTotal!==null&&newTotal!==null?newTotal-baseTotal:null;
 set("hzm-scenario-table-total-base",eligible&&baseTotal!==null?fmt(baseTotal):"—");
 set("hzm-scenario-table-total-new",newTotal!==null?fmt(newTotal):"—");
 set("hzm-scenario-table-total-delta",change===null?"—":(change>0?"+":"")+fmt(change));
 set("hzm-scenario-delta-badge",change===null?"—":(change>0?"+":"")+fmt(change)+" pkt");
 const lineInput=$("hzm-scenario-ou-line");
 let line=validChartLine(state.scenarioOuLine);
 if(line===null)line=229.5;
 if(lineInput&&document.activeElement!==lineInput)lineInput.value=fmt(line);
 const baselineDist=eligible?(record?.baseline_distribution||sim?.distributions?.match):null;
 const scenarioDist=ready?record?.scenario_distribution:null;
 const baseBins=chartBins(baselineDist),newBins=chartBins(scenarioDist);
 const overBase=eligible?chartOverUnderAt(baselineDist,baseBins,line):null;
 const overNew=ready?chartOverUnderAt(scenarioDist,newBins,line):neutral?overBase:null;
 const overDelta=overBase?.over!=null&&overNew?.over!=null?overNew.over-overBase.over:null;
 set("hzm-scenario-table-over-base",overBase?.over==null?"—":(overBase.approx?"≈":"")+percent(overBase.over));
 set("hzm-scenario-table-over-new",overNew?.over==null?"—":(overNew.approx?"≈":"")+percent(overNew.over));
 set("hzm-scenario-table-over-delta",overDelta===null?"—":(overDelta>0?"+":"")+fmt(overDelta)+" pp");
 for(const cell of $("hzm-scenario-panel")?.querySelectorAll?.(".hzm-scenario-table-row strong")||[]){
   cell.dataset.shift=cell.textContent.startsWith("+")?"up":cell.textContent.startsWith("-")?"down":"flat";
 }
 const chart=$("hzm-scenario-curve");
 if(chart)chart.innerHTML=scenarioCurveMarkup(baselineDist,scenarioDist);
 const t=comparisonText;
 const legend=document.querySelector?.(".hzm-scenario-curve-legend span:last-child");
 if(legend)legend.hidden=!ready||!newBins.length;
 set("hzm-scenario-curve-caption",ready?t("Po przeliczeniu","Calculated"):t("Model bazowy","Baseline"));
 if(neutral){
   set("hzm-scenario-delta",fmt(0)+t(" pkt"," pts"));
   set("hzm-scenario-whatif-score",$("hzm-scenario-base-score")?.textContent);
   set("hzm-scenario-whatif",$("hzm-scenario-base")?.textContent);
 }
 const shown=result||base,dist=ready?scenarioDist:baselineDist;
 const wp=n(shown?.home_win_pct),ap=n(shown?.away_win_pct);
 const favorite=wp===null||ap===null?"—":wp===ap?t("Równe szanse","Even odds"):(wp>ap?get("home"):get("away"))+" · "+percent(Math.max(wp,ap));
 const shift=v=>v===null?"":v===0?fmt(0):(v>0?"↑ ":"↓ ")+fmt(Math.abs(v));
 const diff=ready&&wp!==null&&n(baseline.home_win_pct)!==null?wp-baseline.home_win_pct:null;
 set("hzm-scenario-insight-winner-title",t("Faworyt meczu","Favourite"));
 set("hzm-scenario-insight-total-title",t("Suma punktów","Total points"));
 set("hzm-scenario-insight-winner",favorite+(diff===null?"":" · "+get("home")+" "+shift(diff)+" pp"));
 set("hzm-scenario-insight-total",(ready?t("Scenariusz · ","Scenario · "):"")+fmt(shown?.total_points)+t(" pkt"," pts")+(ready?" · "+shift(change):""));
 set("hzm-scenario-insight-offense",ready?t("Tempo ","Pace ")+state.scenarioPct+"% · "+get("home")+" "+state.offHomePct+"% · "+get("away")+" "+state.offAwayPct+"%":eligible?t("Bazowe tempo i atak","Baseline pace and offence"):"—");
 set("hzm-scenario-insight-risk",n(dist?.p10)!==null&&n(dist?.p90)!==null?t("80% sum: ","80% of totals: ")+Math.round(dist.p10)+"–"+Math.round(dist.p90):"—");
}
function bindScenarioPremiumExtras(){
 const panel=$("hzm-scenario-panel");
 if(!panel)return;
 panel.addEventListener("click",event=>{
   const button=event.target.closest?.("[data-hzm-scenario-preset]");
   if(!button)return;
   const pair=SCENARIO_PRESETS[button.dataset.hzmScenarioPreset];if(!pair)return;
   event.preventDefault();
   [state.scenarioPct,state.offAwayPct,state.offHomePct]=pair;
   state.scenarioPending="";
   const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
   showScenario(game,trustedResult(state.lastPremium,game),state.lastPremium);
 });
 $("hzm-scenario-minute-link")?.addEventListener("click",event=>{
   event.preventDefault();
   $("hzm-minute-panel")?.scrollIntoView({behavior:"smooth",block:"center"});
   $("hzm-minute-player")?.focus({preventScroll:true});
 });
 const input=$("hzm-scenario-ou-line");
 const update=finish=>{
   if(!input)return;
   const line=validChartLine(input.value);
   if(line===null){
     input.setAttribute("aria-invalid","true");
     if(finish)input.title="Podaj linię z końcówką ,5 (np. 229,5).";
     return;
   }
   input.setAttribute("aria-invalid","false");
   state.scenarioOuLine=line;
   const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
   updateScenarioPremiumDetails(game,trustedResult(state.lastPremium,game),state.lastPremium);
 };
 input?.addEventListener("input",()=>update(false));
 input?.addEventListener("change",()=>update(true));
 input?.addEventListener("keydown",event=>{
   if(event.key==="Enter"){event.preventDefault();update(true);input.blur()}
 });
}

// Position the coloured track from the actual range, including preset/reset changes.
function paintTrack(el){
 if(el?.style?.setProperty&&Number(el.max)>Number(el.min))
   el.style.setProperty("--hz-position",100*(el.value-el.min)/(el.max-el.min)+"%");
}
function showScenario(game,sim,premium){
 const panel=$("hzm-scenario-panel");
 if(!panel)return;
 const paid=premium?.entitled===true;
 const eligible=paid&&game?.state==="scheduled"&&Date.parse(game?.start||"")>Date.now()&&sim&&!sim.error;
 const pace=$("hzm-scenario-pace"),run=$("hzm-scenario-run");
 if(pace&&Number(pace.value)!==state.scenarioPct)pace.value=String(state.scenarioPct);
 paintTrack(pace);
 const label=$("hzm-scenario-pace-display");
 if(label)label.textContent=(state.scenarioPct>0?"+":"")+state.scenarioPct+"%";
 for(const side of ["away","home"]){
   const val=side==="away"?state.offAwayPct:state.offHomePct;
   const input=$("hzm-scenario-off-"+side),value=$("hzm-scenario-off-"+side+"-display"),code=$("hzm-scenario-off-"+side+"-code");
   if(input&&Number(input.value)!==val)input.value=String(val);
   paintTrack(input);
   if(value)value.textContent=(val>0?"+":"")+val+"%";
   if(code)code.textContent=game?.[side]||(side==="away"?"GOŚCIE":"GOSPODARZE");
 }
 if(run)run.disabled=!eligible;
 const baseline=$("hzm-scenario-base"),changed=$("hzm-scenario-whatif"),delta=$("hzm-scenario-delta"),status=$("hzm-scenario-status");
 if(!baseline||!changed||!delta||!status)return;
 const hasBase=paid&&sim&&!sim.error&&game;
 baseline.textContent=hasBase?fmt(sim.total_points)+" pkt":"—";
 changed.textContent="—";delta.textContent="—";
 const valid=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v));
 const points=v=>valid(v)?fmt(v)+" pkt":"—";
 const scoreSummary=row=>valid(row?.home_points)&&valid(row?.away_points)
   ?[Math.round(row.home_points),Math.round(row.away_points)].join(" – ")
   :"—";
 const baselineScore=$("hzm-scenario-base-score"),changedScore=$("hzm-scenario-whatif-score");
 setScenarioScoreTeams("hzm-scenario-base-teams");
 setScenarioScoreTeams("hzm-scenario-whatif-teams");
 function setScenarioScoreTeams(id){
   $(id).textContent=hasBase?game.home+" · "+game.away:"";
 }
 baselineScore.textContent=hasBase?scoreSummary(sim):"—";
 changedScore.textContent="—";
 const wins=v=>valid(v)&&Number(v)>=0&&Number(v)<=100?fmt(v)+"%":"—";
 for(const side of ["away","home"]){
   const code=$("hzm-scenario-"+side+"-code"),pt=$("hzm-scenario-"+side+"-points"),win=$("hzm-scenario-"+side+"-win");
   if(code)code.textContent=game?.[side]|| (side==="away"?"GOŚCIE":"GOSPODARZE");
   if(pt)pt.textContent=eligible?points(sim[side+"_points"])+" → —":"—";
   if(win)win.textContent=eligible?wins(sim[side+"_win_pct"])+" → —":"—";
 }
 updateScenarioPremiumDetails(game,sim,premium);
 if(!paid){status.textContent="Wymagane aktywne Premium. Scenariusz nie ujawnia danych modelu.";return}
 if(!game){status.textContent="Wybierz mecz.";return}
 if(game.state!=="scheduled"||!(Date.parse(game.start||"")>Date.now())){
   status.textContent="Scenariusze dostępne tylko dla potwierdzonych przyszłych spotkań.";return
 }
 if(!sim){status.textContent="Pobieranie bazowej prognozy…";return}
 if(sim.error){status.textContent=sim.error;return}
 const data=premium?.scenario;
 const matched=data&&data.date===state.day&&String(data.game_id)===String(game.id)&&
   data.model_id===state.model&&data.pace_pct===state.scenarioPct&&
   Number(data.off_away_pct??0)===state.offAwayPct&&
   Number(data.off_home_pct??0)===state.offHomePct;
 if(matched){
   if(data.error){status.textContent=String(data.error).slice(0,180);return}
   const total=data.scenario?.total_points,base=data.baseline?.total_points;
   if(valid(total)&&valid(base)){
     baselineScore.textContent=scoreSummary(data.baseline);
     changedScore.textContent=scoreSummary(data.scenario);
     changed.textContent=fmt(total)+" pkt";
     delta.textContent=(total-base>0?"+":"")+fmt(total-base)+" pkt";
     for(const side of ["away","home"]){
       const a=data.baseline||{},b=data.scenario||{};
       const pt=$("hzm-scenario-"+side+"-points"),win=$("hzm-scenario-"+side+"-win");
       if(pt)pt.textContent=points(a[side+"_points"])+" → "+points(b[side+"_points"]);
       const aw=a[side+"_win_pct"],bw=b[side+"_win_pct"];
       if(win)win.textContent=wins(aw)+" → "+wins(bw)+
         (valid(aw)&&valid(bw)&&Number(aw)<=100&&Number(bw)<=100
           ?" ("+(bw-aw>0?"+":"")+fmt(bw-aw)+" pp)":"");
     }
     status.textContent="5 000 symulacji · tempo: "+(state.scenarioPct>0?"+":"")+state.scenarioPct+
       "% · ofensywa "+esc(game.away)+": "+(state.offAwayPct>0?"+":"")+state.offAwayPct+
       "% / "+esc(game.home)+": "+(state.offHomePct>0?"+":"")+state.offHomePct+"%.";
     status.textContent=comparisonText("Przeliczono","Calculated");
     updateScenarioPremiumDetails(game,sim,premium);
     return;
   }
 }
 status.textContent=state.scenarioPending===state.day+"|"+game.id+"|"+state.model+"|"+state.scenarioPct+"|"+state.offAwayPct+"|"+state.offHomePct
   ?"Trwa przeliczanie scenariusza…":(state.scenarioPct||state.offHomePct||state.offAwayPct?comparisonText("Wymaga przeliczenia · Insight pokazuje bazę","Recalculate · insights show the baseline"):comparisonText("Wariant bazowy","Baseline"));
}


/* The selected fixture roster is informational. Never turn a roster
   membership or an unverified OUT/DTD status into projected production. */
function minuteNameKey(name){
 return String(name||"").normalize("NFKD").replace(/[\u0300-\u036f]/g,"")
   .toLowerCase().replace(/[^a-z0-9]/g,"");
}
function minuteCanProject(p,game){
 return !!p&&!["Out","Doubtful","Questionable","Day-to-day","Sprzeczne",
   "Inny / niepotwierdzony"].includes(p.availability)&&[game?.away,game?.home].includes(p.team)&&
  Number.isInteger(Number(p.minutes_sample))&&Number(p.minutes_sample)>=3&&
  safeProjection(p.minutes)!==null&&Number(p.minutes)>=5&&Number(p.minutes)<=44&&
  ["pts","reb","ast"].every(k=>safeProjection(p[k])!==null);
}
function minuteRosterRows(game,players){
 const projections=Array.isArray(players?.players)?players.players:[];
 const catalog=Array.isArray(players?.minute_roster)&&players.minute_roster.length
  ?players.minute_roster
  :projections.map((p,i)=>({name:p.name,team:p.team,position:p.position||"",
     availability:p.availability,projection_index:i}));
 const seen=new Set();
 return catalog.filter(p=>p&&typeof p.name==="string"&&p.name.trim()&&
   [game?.away,game?.home].includes(p.team)).filter(p=>{
     const key=p.team+"|"+minuteNameKey(p.name);
     if(seen.has(key))return false;seen.add(key);return true;
   }).map(p=>{
     const i=Number.isInteger(p.projection_index)&&p.projection_index>=0&&
       projections[p.projection_index]?.team===p.team &&
       minuteNameKey(projections[p.projection_index]?.name)===minuteNameKey(p.name)
       ?p.projection_index:-1;
     const model=i>=0?projections[i]:null;
     const possible=minuteCanProject(model,game);
     const isOut=p.availability==="Out"||model?.availability==="Out";
     const label=isOut?"OUT":possible?"Analiza ✓":
       model&&Number(model.minutes_sample)<3?"Za mało gier":"Brak danych";
     return {name:p.name,team:p.team,position:p.position||model?.position||"",
       i,possible,label,historicalOnly:p.historical_only===true};
   });
}
function renderMinutePicker(game,players,allowed){
 const menu=$("hzm-minute-picker-menu"),trigger=$("hzm-minute-picker-trigger");
 if(!menu||!trigger)return;
 const rows=allowed?minuteRosterRows(game,players):[];
 const selected=players?.players?.[state.minuteIndex];
 const caption=$("hzm-minute-picker-value");
 if(caption)caption.textContent=!allowed?"Wybierz przyszły mecz":
   state.minuteUnavailable
  ?state.minuteUnavailable.name+" · "+state.minuteUnavailable.team
  :selected?.name?selected.name+" · "+selected.team:
   "Brak dostępnych zawodników";
 trigger.disabled=!allowed||!rows.length;
 menu.hidden=trigger.disabled||!state.minuteMenuOpen;
 trigger.setAttribute("aria-expanded",String(!menu.hidden));
 const input=$("hzm-minute-search");if(input&&input.value!==state.minuteQuery)input.value=state.minuteQuery;
 (menu.querySelectorAll?.("[data-hzm-minute-team]")||[]).forEach(b=>{
   const mode=b.dataset.hzmMinuteTeam,active=mode===state.minuteTeam;
   b.classList.toggle("selected",active);b.setAttribute("aria-pressed",String(active));
   if(mode==="away")b.textContent=game?.away||"Goście";
   if(mode==="home")b.textContent=game?.home||"Gospodarze";
 });
 const q=state.minuteQuery.toLocaleLowerCase("pl-PL").trim();
 const filtered=rows.filter(r=>(state.minuteTeam==="all"||
      r.team===game?.[state.minuteTeam])&&
      (!q||(r.name+" "+r.team).toLocaleLowerCase("pl-PL").includes(q)));
 const counter=$("hzm-minute-menu-count");
 if(counter)counter.textContent=filtered.length+" / "+rows.length+comparisonText(" zawodników"," players");
 const warning=$("hzm-minute-menu-footnote");
 if(warning)warning.textContent=players?.minute_roster_warning
   ?comparisonText("Składy są niepełne. Brak wpisu nie oznacza nieobecności.","Rosters are incomplete. A missing entry does not imply absence.")
   :comparisonText("Składy informacyjne. Analiza wymaga 3 występów z minutami. Bez projekcji dla nieobecnych.","Provisional rosters. Analysis requires minutes in 3 games. No projection for players ruled out.");
 const list=$("hzm-minute-menu-list");if(!list)return;
 if(!filtered.length){list.innerHTML='<p class="hzm-minute-menu-empty">Brak zawodników dla wybranego filtra.</p>';return}
 // Only athletes with a verified minute scenario belong in the top group.
 // Sort across BOTH teams, so an OUT player from the away team never appears
 // above a projectable player from the home team.
 const sections=[
   {key:"eligible",name:"Dostępni do analizy",items:filtered.filter(r=>r.possible)},
   {key:"unavailable",name:"Bez dostępnej analizy",items:filtered.filter(r=>!r.possible)}
 ];
 const renderTeam=(team,group)=>{
   if(!group.length)return "";
   const count=group.filter(r=>r.possible).length;
   const markup=group.map(r=>{
     const initials=r.name.split(/\s+/).filter(Boolean).slice(0,2).map(x=>x[0]).join("").toUpperCase().slice(0,3);
     const active=state.minuteUnavailable
       ?r.name===state.minuteUnavailable.name&&r.team===state.minuteUnavailable.team
       :r.i>=0&&r.i===state.minuteIndex;
     return '<button type="button" role="option" aria-selected="'+active+
       '" class="hzm-minute-option '+(team===game.home?"home ":"")+
       (!r.possible?"no-model":"")+'" data-hzm-minute-index="'+r.i+
       '" data-hzm-minute-name="'+esc(r.name)+'" data-hzm-minute-team-code="'+esc(team)+'">'+
       '<span class="hzm-minute-initials" aria-hidden="true">'+esc(initials)+'</span>'+
       '<span class="hzm-minute-option-identity"><strong>'+esc(r.name)+'</strong>'+
       '<small>'+esc(team)+(r.position?' · '+esc(r.position):'')+
       (r.historicalOnly?comparisonText(' · historia',' · history'):'')+'</small></span>'+
       '<span class="hzm-minute-option-flag '+(r.label==="OUT"?"out":!r.possible?"unavailable":"")+'">'+
       esc(r.label)+'</span></button>';
   }).join("");
   return '<div class="hzm-minute-team-title '+(team===game.home?"home":"")+'"><span>'+
      esc(team)+' · '+group.length+comparisonText(' zawodników',' players')+'</span><small>'+count+
      comparisonText(' z projekcją',' projected')+'</small></div>'+markup;
 };
 list.innerHTML=sections.filter(section=>section.items.length).map(section=>{
   const separated=section.items.slice().sort((a,b)=>{
     // OUT at the very bottom, preceded by missing data and insufficient history.
     const priority=r=>r.label==="OUT"?3:r.label==="Brak danych"?2:1;
     return (priority(a)-priority(b))||
       a.name.localeCompare(b.name,"pl",{sensitivity:"base"});
   });
   return '<div class="hzm-minute-group-title '+section.key+'">'+
      esc(section.name)+' <small>'+separated.length+'</small></div>'+
      [game?.away,game?.home].map(team=>renderTeam(team,separated.filter(r=>r.team===team))).join("");
 }).join("");
}
function closeMinutePicker(focus=false){
 state.minuteMenuOpen=false;
 $("hzm-minute-panel")?.classList.remove("menu-open");
 const menu=$("hzm-minute-picker-menu"),trigger=$("hzm-minute-picker-trigger");
 if(menu)menu.hidden=true;
 if(trigger)trigger.setAttribute("aria-expanded","false");
 if(focus)trigger?.focus();
}

function showPlayerMinutes(game,players,premium){
 const select=$("hzm-minute-player"),slider=$("hzm-minute-delta"),run=$("hzm-minute-run");
 const status=$("hzm-minute-status"),display=$("hzm-minute-delta-output");
 if(!select||!slider||!run||!status||!display)return;
 const ids=["minutes","pts","reb","ast","pra"];
 const clear=()=>{
   for(const id of ids){const el=$("hzm-minute-"+id);if(el)el.textContent=(id==="minutes"?"Minuty":id.toUpperCase())+": —";}
   for(const variant of ["base","new"])
     for(const metric of ["min","pts","reb","ast","pra"]){
       const el=$("hzm-minute-"+variant+"-"+metric);
       if(el){el.textContent="—";if(metric==="min")el.removeAttribute("title")}
     }
   const title=$("hzm-minute-source-header");
   if(title)title.title="Minuty bazowe nie są potwierdzonym czasem gry.";
   const delta=$("hzm-minute-pra-delta");if(delta)delta.textContent="—";
 };
 clear();
 const validGame=game?.state==="scheduled"&&Date.parse(game?.start||"")>Date.now();
 const entitled=premium?.entitled===true;
 const allowed=entitled&&validGame;
 if(!allowed){state.minuteMenuOpen=false;state.minuteUnavailable=null}
 $("hzm-minute-panel")?.classList.toggle("menu-open",state.minuteMenuOpen);
 const list=allowed&&Array.isArray(players?.players)?players.players:[];
 const validMetric=p=>safeProjection(p?.pts)!==null&&safeProjection(p?.reb)!==null&&safeProjection(p?.ast)!==null;
 const eligible=list.map((p,i)=>({p,i})).filter(x=>minuteCanProject(x.p,game));
 if(!eligible.some(x=>x.i===state.minuteIndex)&&!state.minuteUnavailable){
   state.minuteIndex=eligible.length?eligible[0].i:-1;
   state.minuteDelta=0;state.minutePending="";
 }
 renderMinutePicker(game,players,allowed);
 select.innerHTML=eligible.length
  ?eligible.map(({p,i})=>'<option value="'+i+'">'+esc(p.name)+' · '+esc(p.team)+'</option>').join("")
  :'<option value="">Brak dostępnych minut</option>';
 select.disabled=!eligible.length;
 select.value=state.minuteIndex<0?"":String(state.minuteIndex);
 slider.disabled=!eligible.length||!!state.minuteUnavailable;
 slider.value=String(state.minuteDelta);
 paintTrack(slider);
 const resetMinutes=$("hz-minute-reset"),avatar=$("hz-minute-avatar");
 if(resetMinutes)resetMinutes.disabled=slider.disabled||state.minuteDelta===0;
 if(avatar)avatar.textContent=allowed&&!state.minuteUnavailable&&list[state.minuteIndex]?.name?
   playerInitials(list[state.minuteIndex]):"";
 display.textContent=(state.minuteDelta>0?"+":"")+state.minuteDelta+" min";
 const item=list[state.minuteIndex];
 if(item&&validMetric(item)){
   const values={pts:safeProjection(item.pts),reb:safeProjection(item.reb),ast:safeProjection(item.ast)};
   values.pra=Object.values(values).every(v=>v!==null)?values.pts+values.reb+values.ast:null;
   for(const metric of ["pts","reb","ast","pra"])
     if(values[metric]!==null)$("hzm-minute-base-"+metric).textContent=fmt(values[metric]);
 }
 // Selected-model baseline: historical ESPN minutes in V7.2/V7.4,
 // evidence-based estimate in V7.5. Never claim a confirmed lineup.
 const baseMinutes=!state.minuteUnavailable&&minuteCanProject(item,game)
   ?safeProjection(item.minutes):null;
 const newMinutes=baseMinutes===null?null:baseMinutes+state.minuteDelta;
 const validNewMinutes=newMinutes!==null&&newMinutes>=5&&newMinutes<=44;
 if(baseMinutes!==null){
   const source=String(item.minutes_source||"").startsWith("V7.5")
     ?comparisonText("szacunek V7.5 z historii występów","V7.5 estimate from past games")
     :comparisonText("średnia z ostatnich występów","recent game average");
   $("hzm-minute-base-min").textContent=fmt(baseMinutes);
   $("hzm-minute-base-min").title=comparisonText("Minuty bazowe: ","Baseline minutes: ")+source+comparisonText(". Czas gry nie jest potwierdzony.",". Playing time is not confirmed.");
   const heading=$("hzm-minute-source-header");
   if(heading)heading.title=comparisonText("Minuty bazowe: ","Baseline minutes: ")+source+comparisonText(". Suwak ustawia hipotetyczną zmianę.",". The slider sets a hypothetical adjustment.");
 }
 if(validNewMinutes){
   $("hzm-minute-new-min").textContent=fmt(newMinutes);
   $("hzm-minute-new-min").title="Minuty po Twojej korekcie. Projekcje PTS/REB/AST/PRA wymagają przeliczenia.";
 }
 run.disabled=!validNewMinutes;
 if(!entitled){status.textContent="Dostępne tylko w Premium.";return}
 if(!validGame){status.textContent="Analiza minut dostępna wyłącznie przed potwierdzonym meczem.";return}
 if(!players){status.textContent=comparisonText("Pobieranie historii minut i składów…","Loading minutes and rosters…");return}
 if(state.minuteUnavailable){
   status.textContent=state.minuteUnavailable.name+" · "+state.minuteUnavailable.team+
     ": "+state.minuteUnavailable.reason+". Bez wystarczających danych nie wykonujemy projekcji.";
   return;
 }
 if(!eligible.length){status.textContent=comparisonText("Brak zawodnika z 3 występami i pełnymi statystykami PTS/REB/AST.","No player has 3 appearances with complete PTS/REB/AST data.");return}
 if(run.disabled){status.textContent="Zakładany czas gry musi mieścić się w zakresie 5–44 minut.";return}
 if(state.minuteDelta===0){
   for(const k of ["pts","reb","ast","pra"])$("hzm-minute-new-"+k).textContent=$("hzm-minute-base-"+k).textContent;
   $("hzm-minute-pra-delta").textContent=fmt(0);
   status.textContent=comparisonText("Wariant bazowy","Baseline");return;
 }
 const record=premium?.minute_scenario;
 const matched=record&&record.date===state.day&&record.game_id===String(game.id)&&
    record.model_id===state.model&&record.name===item.name&&record.team===item.team&&
    record.minute_delta===state.minuteDelta;
 if(matched){
   if(record.error){status.textContent=String(record.error).slice(0,180);return}
   const base=record.baseline||{},hyp=record.scenario||{};
   if(["pts","reb","ast","pra"].every(k=>safeProjection(base[k])!==null&&safeProjection(hyp[k])!==null)&&
      safeProjection(record.baseline_minutes)!==null&&safeProjection(record.scenario_minutes)!==null){
     $("hzm-minute-minutes").textContent="MIN: "+fmt(record.baseline_minutes)+" → "+fmt(record.scenario_minutes);
     $("hzm-minute-base-min").textContent=fmt(record.baseline_minutes);
     $("hzm-minute-new-min").textContent=fmt(record.scenario_minutes);
     for(const k of ["pts","reb","ast","pra"]){
       $("hzm-minute-"+k).textContent=k.toUpperCase()+": "+fmt(base[k])+" → "+fmt(hyp[k]);
       $("hzm-minute-base-"+k).textContent=fmt(base[k]);
       $("hzm-minute-new-"+k).textContent=fmt(hyp[k]);
     }
     const change=Number(hyp.pra)-Number(base.pra);
     const changePct=Number(base.pra)>0?100*change/Number(base.pra):null;
     $("hzm-minute-pra-delta").textContent=(change>0?"+":"")+fmt(change)+
       (changePct!==null?" ("+(changePct>0?"+":"")+fmt(changePct)+"%)":"");
     status.textContent=fmt(item.minutes)+" → "+fmt(newMinutes)+" min";
     return;
   }
 }
 const key=state.day+"|"+game.id+"|"+state.model+"|"+item.team+"|"+item.name+"|"+state.minuteDelta;
 status.textContent=state.minutePending===key?"Obliczanie wrażliwości minut…":
    fmt(item.minutes)+" → "+fmt(newMinutes)+comparisonText(" min · przelicz projekcję"," min · recalculate");
}
function showAvailability(game,players,sim,premium){
 const message=$("hzm-availability-message"),freshness=$("hzm-availability-freshness");
 const refresh=$("hzm-availability-refresh");
 if(!message||!freshness)return;
 if(refresh)refresh.disabled=premium?.entitled!==true||
   game?.state!=="scheduled"||!(Date.parse(game?.start||"")>Date.now());
 for(const side of ["away","home"]){
   $("hzm-availability-"+side+"-code").textContent=game?.[side]||
     (side==="away"?"GOŚCIE":"GOSPODARZE");
   $("hzm-availability-"+side+"-count").textContent="—";
   $("hzm-availability-"+side+"-list").textContent=comparisonText("Brak aktualnego raportu","No current report");
   $("hzm-availability-"+side+"-impact").textContent=
     state.model==="research_context_v75"?"Korekta modelu V7.5: —":
     "Wybrany model nie uwzględnia statusów kontuzji.";
 }
 freshness.textContent="BRAK POTWIERDZENIA";
 if(premium?.entitled!==true){
   message.textContent="Wymagane Premium. Informacje medyczne nie są dostępne bez autoryzacji.";
   return;
 }
 if(game?.state!=="scheduled"||!(Date.parse(game?.start||"")>Date.now())){
   message.textContent=comparisonText("Mecz historyczny","Past game");
   return;
 }
 if(!players){
   message.textContent=comparisonText("Pobieranie raportu…","Loading report…");
   return;
 }
 const watch=players.injury_watch;
 const until=Date.parse(String(watch?.valid_until||""));
 const valid=watch?.fresh===true&&Number.isFinite(until)&&until>Date.now();
 if(!valid){
   freshness.textContent="BRAK ŚWIEŻEGO ODCZYTU";
   message.textContent=comparisonText("Dostępność niepotwierdzona","Availability unconfirmed");return;
 }
 const checked=Date.parse(String(watch.checked_at||""));
 freshness.textContent=Number.isFinite(checked)?new Date(checked).toLocaleTimeString(window.HoopzaroLocale?.locale||"pl-PL",{timeZone:WARSAW,hour:"2-digit",minute:"2-digit"}):"—";
 message.textContent=watch.partial?comparisonText("Raport częściowy","Partial report"):comparisonText("Aktualny raport","Current report");
 const rows=Array.isArray(watch.rows)?watch.rows:[];
 const statusSet=new Set(["Available","Out","Questionable","Doubtful","Day-to-day","Probable","Sprzeczne","Inny / niepotwierdzony"]);
 const isRisk=new Set(["Questionable","Doubtful","Day-to-day","Sprzeczne","Inny / niepotwierdzony"]);
 const factors=state.model==="research_context_v75"&&
     sim?.model_context?.v75_factors?.injuries_espn_fresh===true?
     sim.model_context.v75_factors:null;
 for(const side of ["away","home"]){
   const team=game[side];
   const entries=rows.filter(p=>p?.team===team&&
     typeof p.name==="string"&&statusSet.has(p.status)).slice(0,40);
   const out=entries.filter(p=>p.status==="Out").length;
   const uncertain=entries.filter(p=>isRisk.has(p.status)).length;
   $("hzm-availability-"+side+"-count").textContent=
      entries.length?comparisonText("Poza składem ","Out ")+out+" · "+comparisonText("Niepewni ","Uncertain ")+uncertain:"—";
   const list=$("hzm-availability-"+side+"-list");
   if(!entries.length){
     list.textContent=watch.partial?comparisonText("Brak potwierdzenia","Unconfirmed"):comparisonText("Brak zgłoszonych absencji","No absences reported");
   }else{
     list.innerHTML=entries.map(p=>{
       const severity=p.status==="Out"?"out":isRisk.has(p.status)?"uncertain":"probable";
       return '<div class="hzm-availability-row"><span class="hzm-availability-name">'+
         esc(p.name)+'</span><span class="hzm-availability-status '+severity+'">'+
         esc(window.HoopzaroLabStatus({availability:p.status}).text)+'</span></div>';
     }).join("");
   }
   const label=$("hzm-availability-"+side+"-impact");
   if(state.model!=="research_context_v75"){
     label.textContent="Statusy informacyjne · brak korekty prognozy "+modelLabel()+".";
   }else if(!factors){
     label.textContent="V7.5: korekta OUT niedostępna lub raport nie był świeży podczas symulacji.";
   }else{
     const value=Number(factors["injury_"+side+"_pts"]);
     const applied=Number(factors["injury_out_"+side]);
     label.textContent=Number.isFinite(value)&&value>=-3.5&&value<=0&&
       Number.isInteger(applied)&&applied>=0?
       "Korekta V7.5 w prognozie: "+fmt(value)+" pkt · OUT uwzględnione: "+applied:
       "V7.5: brak wiarygodnej korekty kontuzji.";
   }
 }
}

function compactSeries(series,label){
 const values=series.flatMap(line=>line.values);
 if(values.length<2)return "<p>Brak potwierdzonej próby do wykresu.</p>";
 const low=Math.min(...values),high=Math.max(...values);
 const span=Math.max(high-low,1);
 return '<svg viewBox="0 0 250 106" role="img" aria-label="'+esc(label)+'"><path d="M26 18H240 M26 55H240 M26 92H240" stroke="#345274"/>'+
  '<text x="1" y="21" fill="#b9c9e6" font-size="8">'+fmt(high)+'</text><text x="1" y="95" fill="#b9c9e6" font-size="8">'+fmt(low)+'</text>'+
  series.map(({values,color})=>{
    if(values.length<2)return "";
    const points=values.map((y,index)=>[27+index*212/(values.length-1),92-(y-low)/span*70]);
    return '<polyline fill="none" stroke="'+color+'" stroke-width="2.4" points="'+points.map(point=>point.join(",")).join(" ")+'"/>'+
      points.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="2" fill="'+color+'"/>').join("");
  }).join("")+'</svg>';
}
function showIntelVariance(sim,estimate){
 const cards=$("hzm-intel-variance-values"),plot=$("hzm-intel-variance-plot");
 if(!cards||!plot)return;
 const comparison=sim?.model_context?.team_comparison;
 const pace=comparison?.advanced_available===true&&
   [comparison.away?.pace,comparison.home?.pace].every(Number.isFinite)?
   (comparison.away.pace+comparison.home.pace)/2:null;
 const dist=sim?.distributions?.match,bins=chartBins(dist);
 const weight=bins.reduce((sum,bin)=>sum+bin.p,0);
 const sd=weight>0&&Number.isFinite(dist?.average)?
   Math.sqrt(bins.reduce((sum,bin)=>sum+bin.p*(bin.x+2.5-dist.average)**2,0)/weight):null;
 const range=[dist?.p10,dist?.p90].every(Number.isFinite)&&dist.p10<=dist.p90?
   Math.round(dist.p10)+"–"+Math.round(dist.p90):"—";
 cards.innerHTML=[[pace!=null?"PACE · NBA.com":"PACE",pace??(Number.isFinite(estimate)?"≈ "+fmt(estimate):null)],["Średnia punktów",dist?.average],
    ["Odchylenie ≈",sd],["Przedział 80%",range]].map(([label,value])=>
    '<div><small>'+label+'</small><strong>'+esc(typeof value==="string"?value:fmt(value))+'</strong></div>').join("");
 if(bins.length<2||weight<=0){
   plot.innerHTML=compactSeries([],comparisonText("Brak rozkładu symulacji","No simulated distribution"));
   return;
 }
 const first=bins[0].x,last=bins.at(-1).x;
 const peak=Math.max(...bins.map(bin=>bin.p));
 const xpos=v=>35+323*(v-first)/(last-first);
 const points=bins.map(bin=>xpos(bin.x).toFixed(2)+","+(94-76*bin.p/peak).toFixed(2)).join(" ");
 const ticks=Array.from({length:6},(_,i)=>Math.round(first+(last-first)*i/5));
 const center=Number.isFinite(dist.average)&&dist.average>=first&&dist.average<=last?xpos(dist.average):null;
 plot.innerHTML='<svg class="hz-intel-curve" viewBox="0 0 384 114" role="img" aria-label="'+
   comparisonText("Histogram symulowanych punktów, udziały koszyków w procentach","Simulated points histogram, bucket percentages")+'">'+
   '<defs><linearGradient id="hz-intel-curve-fill" x2="0" y2="100%"><stop stop-color="#cd62ff" stop-opacity=".76"/><stop offset="1" stop-color="#7928e9" stop-opacity=".12"/></linearGradient></defs>'+
   [0,.5,1].map(fraction=>{
     const y=94-76*fraction;
     return '<line x1="35" x2="358" y1="'+y+'" y2="'+y+'" stroke="#45678c" stroke-dasharray="3 3"/>'+
       '<text x="31" y="'+(y+3)+'" text-anchor="end">'+Math.round(peak*fraction)+'%</text>';
   }).join("")+ticks.map(v=>'<text x="'+xpos(v)+'" y="109" text-anchor="middle">'+v+'</text>').join("")+
   '<polygon points="35,94 '+points+' 358,94" fill="url(#hz-intel-curve-fill)"/>'+
   (center===null?"":'<line x1="'+center+'" x2="'+center+'" y1="16" y2="94" stroke="#f2d5ff" stroke-dasharray="3 3"/>')+
   '<polyline points="'+points+'" fill="none" stroke="#04eafa" stroke-width="2"/></svg>';
}
function showMatchIntelligence(game,sim,premium){
 const accessible=premium?.entitled===true;
 const accessibleModel=accessible&&sim&&!sim.error?sim:null;
 showIntelVariance(accessibleModel,accessibleModel?(trustedPlayers(premium,game)?.display_pace??sim?.display_pace):null);
 const findings=buildSimulationFindings(game,accessibleModel,accessibleModel?.model_context,accessible,state.model);
 for(const key of ["form","tempo","context"]){
   const el=$("hzm-intel-insight-"+key);
   if(el)el.textContent=findings[key];
 }
 // All statistics come from the selected model's verified, pre-tipoff
 // context. No synthetic confidence scores or invented attribution.
 const set=(id,value)=>{
   const el=$("hzm-intel-"+id);
   if(el)el.textContent=value;
 };
 const ids=["completed","source","advanced","feed","base-model","selected-model","away-venue-scored","away-venue-allowed",
   "home-venue-scored","home-venue-allowed","away-sample","away-venue-sample",
   "away-rest","away-sd-sample","away-form","away-scored","away-allowed",
   "home-sample","home-venue-sample","home-rest","home-sd-sample","home-form",
   "home-scored","home-allowed","venue-away","venue-home","rest-away",
   "rest-home","injury-away","injury-home","total-away","total-home"];
 ids.forEach(id=>set(id,"—"));
 const panel=$("hzm-intel-panel"),status=$("hzm-intel-status"),
   caveat=$("hzm-intel-caveat"),model=$("hzm-intel-model");
 const factorBody=$("hzm-intel-factors-v75"),
   factorInfo=$("hzm-intel-factors-info");
 if(!status||!caveat||!model)return;
 if(panel)panel.dataset.hzmIntelModel=state.model||"";
 panel.dataset.ready="false";
 panel.dataset.advancedStatus="unknown";
 panel.dataset.reportStatus="unknown";
 $("lab-model-evidence")?.replaceChildren();
 if(factorBody)factorBody.hidden=true;
 if(factorInfo)factorInfo.hidden=false;
 model.textContent=state.model==="legacy_v72"?"V7.2":state.model==="research_form_v74"?"V7.4":"V7.5";
 model.title=modelLabel();
 const isV75=state.model==="research_context_v75";
 set("selected-model",model.textContent);
 set("factor-title",isV75?comparisonText("Wpływ czynników na model V7.5","Factor impact on V7.5"):
     "Co uwzględnia wybrany model?");
 set("factor-description",isV75?
     "Wpływ udokumentowanych czynników na średnią V7.4, w punktach.":
     "Zamiast nieistniejących korekt pokazujemy dane historyczne.");
 set("factor-label",isV75?"V7.5 · TRYB BADAWCZY":"ZWERYFIKOWANE DANE");
 set("factors-info-title","Bez fikcyjnych korekt");
 set("factors-info-copy","Nie przedstawiamy rozbicia punktowego, którego wybrany model nie oblicza.");
 set("advanced-note","Bez zastępowania braków danymi szacowanymi");
 for(const side of ["away","home"]){
   const code=game?.[side]||(side==="away"?"GOŚCIE":"GOSPODARZE");
   set(side+"-name",code);
   set("factor-"+side,code);
   const total=$("hzm-intel-total-"+side);
   if(total)total.dataset.team=code;
   const logo=$("hz-intel-"+side+"-logo"),name=$("hz-intel-"+side+"-full-name"),form=$("hz-intel-"+side+"-last-results");
   if(logo)logo.innerHTML=game?.[side]?window.HoopzaroTeamLogo.render(code,"slot"):"";
   if(name)name.textContent=TEAM_LONG_NAMES[code]||code;
   if(form)form.replaceChildren();
   for(const kind of ["venue","rest","injury"]){
     const cell=$("hzm-intel-"+kind+"-"+side);
     cell?.style.removeProperty("--intel-impact");
     if(cell)delete cell.dataset.intelDirection;
   }
 }
 caveat.textContent="Eksperymentalne prognozy modelowe, bez potwierdzonej kalibracji. "+
   "Zestawienie historycznych danych nie gwarantuje zwycięstwa ani wyniku zakładu.";
 if(premium?.entitled!==true){
   status.textContent="Szczegóły czynników modelu są dostępne w Premium.";
   set("factors-info-copy","Zaloguj się na uprawnione konto Premium, aby zobaczyć dane wybranego meczu.");
   return;
 }
 if(!game){status.textContent="Wybierz potwierdzone spotkanie NBA.";return;}
 if(!sim){status.textContent="Pobieranie zweryfikowanych danych modelu…";return;}
 if(sim.error){status.textContent=String(sim.error).slice(0,180);return;}
 const ctx=sim.model_context;
 if(!ctx||typeof ctx!=="object"){
   status.textContent="Wybrany model nie udostępnił udokumentowanych czynników.";
   return;
 }
 panel.dataset.ready="true";
 const asNumber=n=>n!==null&&n!==undefined&&n!==""&&Number.isFinite(Number(n))?Number(n):null;
 const count=n=>Number.isInteger(n)&&n>=0?String(n):"—";
 const asRest=n=>asNumber(n)!==null&&Number(n)>=0?Number(n)+comparisonText(Number(n)===1?" dzień":" dni",Number(n)===1?" day":" days"):"—";
 const asPoints=n=>asNumber(n)===null?"—":fmt(n);
 const signed=n=>asNumber(n)===null?"—":(Number(n)>0?"+":"")+
   (Number(n)!==0&&Math.abs(Number(n))<0.1?Number(n).toLocaleString(window.HoopzaroLocale?.locale||"pl-PL",{maximumFractionDigits:4}):fmt(n))+t(" pkt"," pts");
 const record=stats=>{
   const wins=asNumber(stats?.wins10),losses=asNumber(stats?.losses10);
   return wins!==null&&losses!==null&&stats?.n10>0?
     count(wins)+" W / "+count(losses)+" L":"Brak danych";
 };
 set("completed",count(ctx.completed_games));
 const t=comparisonText;
 const asOf=Date.parse(sim.as_of);
 set("source",Number.isFinite(asOf)?new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{timeZone:WARSAW,day:"2-digit",month:"2-digit",year:"numeric"}).format(asOf):"—");
 set("base-model",Number.isInteger(sim.n_sims)?sim.n_sims.toLocaleString(window.HoopzaroLocale?.locale||"pl-PL",{useGrouping:"always"}):"—");
 const report=trustedPlayers(premium,game)?.injury_watch;
 set("feed",sim.retrospective?t("Historyczny","Past game"):report?.fresh&&Date.parse(report.valid_until)>Date.now()?
   (report.partial?t("Częściowy","Partial"):t("Aktualny","Current")):t("Brak raportu","Unavailable"));
 const diff=Number.isFinite(sim.home_points)&&Number.isFinite(sim.away_points)?sim.home_points-sim.away_points:null;
 const unit=t(" pkt"," pts");
 set("insight-form",diff===null?"—":diff===0?t("Równo","Level"):game[diff>0?"home":"away"]+" +"+fmt(Math.abs(diff))+unit);
 const impacts=[];
 if(isV75&&ctx.v75_factors)for(const side of ["home","away"]){
   for(const [key,label] of [["venue",t("Dom / wyjazd","Venue")],["rest",t("Odpoczynek","Rest")],["injury",t("Absencje","Absences")]]){
     const value=ctx.v75_factors[key+"_"+side+"_pts"];
     if(Number.isFinite(value)&&value&&(key!=="injury"||ctx.v75_factors.injuries_espn_fresh))impacts.push({label,side,value});
   }
 }
 const top=impacts.sort((a,b)=>Math.abs(b.value)-Math.abs(a.value))[0];
 set("insight-tempo",top?top.label+" · "+game[top.side]+" "+signed(top.value):isV75?t("Brak niezerowej korekty","No nonzero adjustment"):t("Model nie rozdziela korekt","No individual effects reported"));
 const range=sim.distributions?.match;
 set("insight-context",Number.isFinite(range?.p10)&&Number.isFinite(range?.p90)?t("80% sum · ","80% of totals · ")+Math.round(range.p10)+"–"+Math.round(range.p90)+unit:"—");
 panel.dataset.advancedStatus=ctx.advanced_available===true?"available":"unavailable";
 const hasEstimate=Number.isFinite(trustedPlayers(premium,game)?.display_pace??sim.display_pace);
 set("advanced",ctx.advanced_available===true?t("Dostępne","Available"):
     hasEstimate?t("PACE · szacunek","PACE · estimate"):
     ctx.advanced_available===false?"Brak danych":"Niepotwierdzone");
 set("advanced-note",ctx.advanced_available===true?
     "Dane NBA Advanced obu drużyn uwzględnione w kontekście":
     "Nie przypisujemy nieznanych statystyk NBA Advanced");
 for(const [side,i] of [["away",0],["home",1]]){
   const stats=ctx.team_comparison?.[side];
   set(side+"-sample",count(ctx[side+"_sample"]));
   set(side+"-venue-sample",count(ctx.venue_samples?.[i]??stats?.venue_sample));
   set(side+"-rest",asRest(ctx.rest_days?.[i]));
   set(side+"-sd-sample",count(ctx.score_sd_samples?.[i]));
   set(side+"-form",record(stats));
   set(side+"-scored",asPoints(stats?.pts10));
   set(side+"-allowed",asPoints(stats?.allowed10));
   set(side+"-venue-scored",asPoints(stats?.venue_scored));
   set(side+"-venue-allowed",asPoints(stats?.venue_allowed));
   const form=$("hz-intel-"+side+"-last-results");
   if(form&&Array.isArray(stats?.recent_games)){
     form.innerHTML=stats.recent_games.slice(-5).filter(row=>Number.isFinite(row?.points)&&Number.isFinite(row?.allowed)&&row.points!==row.allowed)
       .map(row=>row.points>row.allowed?'<span class="win">W</span>':'<span class="loss">L</span>').join("");
   }
 }
 const factor=ctx.v75_factors;
 if(isV75&&factor&&typeof factor==="object"){
   if(factorBody)factorBody.hidden=false;
   if(factorInfo)factorInfo.hidden=true;

   panel.dataset.reportStatus=factor.injuries_espn_fresh===true?"available":"unavailable";

   const keys=["venue","rest","injury"];
   const visibleKeys=keys.filter(key=>key!=="injury"||factor.injuries_espn_fresh===true);
   const maxImpact=Math.max(0,...COMPARISON_SIDES.flatMap(side=>visibleKeys.map(key=>Math.abs(asNumber(factor[key+"_"+side+"_pts"])??0))));
   for(const side of ["away","home"]){
     const venue=asNumber(factor["venue_"+side+"_pts"]);
     const restPts=asNumber(factor["rest_"+side+"_pts"]);
     const injury=asNumber(factor["injury_"+side+"_pts"]);
     set("venue-"+side,signed(venue));
     set("rest-"+side,signed(restPts));
     // No confirmed ESPN report => never present an assumed zero as
     // evidence of a healthy or injury-free roster.
     set("injury-"+side,factor.injuries_espn_fresh===true?
       signed(injury):t("Brak raportu","No report"));
     for(const [key,value] of [["venue",venue],["rest",restPts],["injury",factor.injuries_espn_fresh===true?injury:null]]){
       const cell=$("hzm-intel-"+key+"-"+side);
       if(cell&&value!==null&&value!==0&&maxImpact>0){
         cell.dataset.intelDirection=value<0?"negative":"positive";
         cell.style.setProperty("--intel-impact",(Math.abs(value)/maxImpact*30)+"%");
       }
     }
     if([venue,restPts,injury].every(x=>x!==null)){
       set("total-"+side,signed(venue+restPts+injury));
     }
     for(const kind of ["venue","rest","injury","total"]){
       const el=$("hzm-intel-"+kind+"-"+side);
       if(!el)continue;
       const v=kind==="total"&&[venue,restPts,injury].every(x=>x!==null)?
         venue+restPts+injury:kind==="venue"?venue:kind==="rest"?restPts:injury;
       el.dataset.impact=asNumber(v)===null?"missing":v>0?"positive":v<0?"negative":"neutral";
       if(kind==="injury"&&factor.injuries_espn_fresh!==true)
         el.dataset.impact="missing";
     }
   }
   const fresh=factor.injuries_espn_fresh===true;
   set("feed",fresh?t("Aktualny przy obliczeniu","Fresh at run time"):t("Brak przy symulacji","Missing at run time"));
   status.textContent=fresh?t("V7.5 · Użyto raportu aktualnego w chwili symulacji.","V7.5 · Report verified at simulation time."):
     t("V7.5 · Brak świeżego raportu przy symulacji. Dostępność niepotwierdzona.","V7.5 · No fresh report at simulation time. Availability unconfirmed.");
   const warnings=Array.isArray(ctx.warnings)?
     ctx.warnings.filter(x=>typeof x==="string").slice(0,2):[];
   caveat.textContent="Korekty V7.5 są badawcze i nieskalibrowane. "+
     "Łączny wpływ obejmuje zastosowaną w modelu zmianę OUT równą 0 pkt, "+
     "jeśli nie pobrano raportu (to nie oznacza braku kontuzji). "+
     warnings.join(" · ").slice(0,170);
 }else{
   status.textContent=state.model==="legacy_v72"?
     t("V7.2 · Zweryfikowana historia punktów przed meczem. "+
     "Model nie raportuje osobnych korekt dom/wyjazd, B2B ani absencji.","V7.2 · Verified pregame scores. No separate venue, back-to-back or injury adjustments."):
     t("V7.4 · Oddzielne korekty dom/wyjazd, B2B i OUT są dostępne w V7.5.","V7.4 · V7.5 reports separate venue, B2B and OUT adjustments.");
   set("factors-info-title",state.model==="legacy_v72"?
     t("Model bazowy V7.2","Baseline V7.2"):t("Model formy V7.4","Form model V7.4"));
   const legacy=state.model==="legacy_v72";
   const cards=$("lab-model-evidence");
   const parts=[
     ctx.advanced_available
       ?[t("Tempo i efektywność","Pace and efficiency"),t("Średnie tempo obu drużyn oraz atak każdej z nich na tle obrony rywala.","Both teams’ pace and each offense against the opposing defense.")]
       :[t("Historia punktów","Scoring history"),legacy?t("Średnie punktów z maksymalnie 12 poprzednich spotkań.","Scoring averages from up to 12 prior games."):t("Większe znaczenie mają nowsze wyniki. Krótkie serie mają ograniczony wpływ.","Recent games weigh more. Small samples have limited influence.")],
     legacy?[t("Zmienność","Variability"),t("Stały rozrzut wyników w symulacji.","The simulation uses fixed scoring variance.")]:
       [t("Forma i zmienność","Form and variability"),t("Model korzysta z historii wyników do oceny rozrzutu punktów drużyn.","The model uses prior scores to estimate scoring variability.")],
     [t("Dostępność graczy","Player availability"),t("Absencje nie zmieniają wyniku w tym wariancie.","Absences do not adjust the score in this version.")]
   ];
   if(cards)for(const [heading,body] of parts){
     const card=document.createElement("div"),title=document.createElement("strong");
     title.textContent=heading;card.append(title,document.createTextNode(body));cards.appendChild(card);
   }
   set("factors-info-copy",t("Model nie podaje oddzielnych korekt punktowych. Pokazuje je V7.5.","See V7.5 for individual point adjustments."));
 }
}

const COMPARISON_SIDES=["home","away"];
const comparisonText=(pl,en)=>window.HoopzaroLocale?.t(pl,en)??pl;
const comparisonNumber=value=>typeof value==="number"&&Number.isFinite(value)?value:null;
const comparisonFmt=value=>value===null?"—":comparisonText(fmt(value),value.toFixed(1));
const comparisonSigned=value=>value===null?"—":(value>0?"+":"")+comparisonFmt(value);
const comparisonIcon=name=>'<svg class="hz-compare-icon" aria-hidden="true"><use href="#hz-icon-'+name+'"/></svg>';
const comparisonSample=(row,n)=>Number.isInteger(row?.["n"+n])&&row["n"+n]>0?row["n"+n]:null;
const comparisonRate=(row,n)=>{
 const rate=comparisonNumber(row?.["win_pct"+n]);
 return rate!==null&&rate>=0&&rate<=100?rate:null;
};
const comparisonVenue=(row,key)=>Number.isInteger(row?.venue_sample)&&row.venue_sample>0
 ?comparisonNumber(row[key]):null;
const comparisonEqual=(a,b)=>a===null||b===null||a.toFixed(1)===b.toFixed(1);

const rangeLabel=n=>n?"L"+n:comparisonText("Sezon","Season");
const venueLabel=side=>side==="home"?comparisonText("DOM","HOME"):comparisonText("WYJAZD","AWAY");
function renderComparisonProfile(game,data,n){
 // Fixed descriptive display scales. No probabilities or imputed values.
 const svg=$("hzm-compare-profile-svg"),empty=$("hzm-compare-profile-empty");
 const chartPoints=$("hzm-compare-radar-points");
 $("hzm-radar-margin-caption").textContent=comparisonText("Różnica","Point");
 $("hzm-radar-margin-unit").textContent=comparisonText("punktów","margin");
 const labels=[
   comparisonText("Ofensywa","Offense"),
   comparisonText("Forma W/L","W/L form"),
   comparisonText("Różnica punktów","Point margin"),
   comparisonText("Defensywa","Defense"),
   comparisonText("Dom / wyjazd","Home / away")
 ];
 const raw=COMPARISON_SIDES.map(side=>{
   const t=data?.[side];
   $("hzm-compare-legend-"+side).textContent=game?.[side]||"—";
   const vals=[t?.["pts"+n],comparisonRate(t,n),t?.["margin"+n],t?.["allowed"+n],t?.venue_scored].map(comparisonNumber);
   if(comparisonSample(t,n)<5||!Number.isInteger(t?.venue_sample)||t.venue_sample<1||vals.some(v=>v===null))return null;
   if(vals[0]<60||vals[0]>180||Math.abs(vals[2])>80||
      vals[3]<60||vals[3]>180||vals[4]<60||vals[4]>180)return null;
   return vals;
 });
 $("hzm-compare-profile-window").textContent=rangeLabel(n);
 const ready=raw.every(Boolean);
 svg.toggleAttribute("hidden",!ready);
 empty.hidden=ready;
 empty.querySelector("p").textContent=data
  ?comparisonText("Brak dostatecznej próby "+rangeLabel(n)+" lub kompletnych danych dom/wyjazd.",
                  "Insufficient "+rangeLabel(n)+" or home/away data.")
  :comparisonText("Wybierz mecz z kompletnymi historycznymi danymi obu drużyn.",
                  "Select a match with complete historical data for both teams.");
 const clip=v=>Math.min(1,Math.max(0,v));
 const normalized=raw.map(values=>values&&[
   (values[0]-85)/60,values[1]/100,(values[2]+30)/60,(145-values[3])/60,(values[4]-85)/60
 ]);
 const plot=normalized.map(values=>values?.map((value,i)=>{
   const angle=-Math.PI/2+i*2*Math.PI/5;
   return [(170+112*clip(value)*Math.cos(angle)).toFixed(1),
           (156+112*clip(value)*Math.sin(angle)).toFixed(1)];
 }));
 chartPoints.innerHTML=COMPARISON_SIDES.map((side,j)=>{
   const coords=ready?plot[j]:[];
   $("hzm-compare-polygon-"+side).setAttribute("points",coords.map(pair=>pair.join(",")).join(" "));
   return coords.map(([x,y],i)=>{
     const sample=i===4?data[side].venue_sample:comparisonSample(data[side],n);
     const clamped=normalized[j][i]<0||normalized[j][i]>1;
     const label=esc(game[side]+" · "+labels[i]+": "+comparisonFmt(raw[j][i])+(i===1?"%":comparisonText(" pkt"," pts"))+" · n="+sample+
       (clamped?comparisonText(" · poza skalą wykresu"," · outside chart range"):""));
     return '<circle class="'+side+'" cx="'+x+'" cy="'+y+'" r="3.3" tabindex="0" role="img" aria-label="'+label+'"><title>'+label+'</title></circle>';
   }).join("");
 }).join("");
}

function renderComparisonTrend(game,data,n){
 const trend=$("hzm-compare-trend");
 for(const button of document.querySelectorAll("[data-hzm-comparison-trend]")){
   const active=Number(button.dataset.hzmComparisonTrend)===n;
   button.classList.toggle("selected",active);
   button.setAttribute("aria-pressed",String(active));
 }
 const series=COMPARISON_SIDES.map(side=>{
   const row=data?.[side],scores=Array.isArray(row?.recent_points)?row.recent_points:[];
   const meta=Array.isArray(row?.recent_games)&&row.recent_games.length===scores.length?row.recent_games:[];
   return scores.map((value,i)=>({value,game:meta[i]}))
    .filter(item=>Number.isFinite(item.value)&&item.value>=0).slice(-n);
 });
 const all=series.flat().map(game=>game.value);
 if(!all.length){
   trend.innerHTML='<p class="hzm-compare-chart-empty">'+comparisonText("Brak potwierdzonej historii punktowej.","No verified scoring history.")+'</p>';
   return;
 }
 const min=Math.min(...all),max=Math.max(...all);
 const step=Math.max(10,Math.ceil((max-min)/50)*10);
 const low=Math.floor((min-2)/step)*step,high=Math.ceil((max+2)/step)*step;
 const count=Math.max(...series.map(games=>games.length));
 const left=43,right=424,top=11,bottom=114,pad=12;
 const x=i=>count>1?left+pad+i*(right-left-2*pad)/(count-1):(left+right)/2;
 const y=v=>bottom-(v-low)/(high-low)*(bottom-top);
 const yGrid=Array.from({length:Math.round((high-low)/step)+1},(_,i)=>low+i*step).map(v=>
   '<line x1="'+left+'" x2="'+right+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="29" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>'
 ).join("");
 const xLabels=Array.from({length:count},(_,i)=>{
   if(count>15&&i%Math.ceil(count/9))return "";
   const label=n===5?comparisonText("Mecz ","Game ")+(i+1):String(i+1);
   return '<text x="'+x(i)+'" y="134" text-anchor="middle">'+label+'</text>';
 }).join("");
 const formatter=new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{timeZone:WARSAW,day:"2-digit",month:"2-digit",year:"numeric"});
 const plots=series.map((games,j)=>{
   const side=COMPARISON_SIDES[j];
   if(!games.length)return "";
   const start=count-games.length;
   const coords=games.map((item,i)=>[x(start+i),y(item.value)]);
   const line=coords.map(pair=>pair.join(",")).join(" ");
   const dots=games.map((item,i)=>{
     const [cx,cy]=coords[i];
     const date=new Date(item.game?.start||"");
     const other=typeof item.game?.opponent==="string"?item.game.opponent:"";
     const allowed=comparisonNumber(item.game?.allowed);
     const venue=item.game?.venue==="H"?venueLabel("home"):item.game?.venue==="A"?venueLabel("away"):"";
     const score=allowed===null?item.value+" pts":item.value+"–"+allowed+
       (item.value===allowed?"":" · "+(item.value>allowed?"W":"L"));
     const detail=[game[side],comparisonText("Mecz ","Game ")+(start+i+1),
       Number.isFinite(date.getTime())?formatter.format(date):"",other,venue,score].filter(Boolean).join(" · ");
     return '<circle class="'+side+'" cx="'+cx+'" cy="'+cy+'" r="3.9" tabindex="0" role="img" aria-label="'+esc(detail)+'"><title>'+esc(detail)+'</title></circle>';
   }).join("");
   const area=games.length>1?'<polygon points="'+coords[0][0]+','+bottom+' '+line+' '+coords.at(-1)[0]+','+bottom+'" fill="url(#hzm-trend-fill-'+side+')"/>':"";
   return area+'<polyline class="'+side+'" points="'+line+'"/>'+dots;
 }).join("");
 trend.innerHTML='<svg class="hzm-comparison-trend-svg" viewBox="0 0 438 142" role="group" aria-label="'+
   comparisonText("Punkty obu drużyn w ostatnich zakończonych meczach","Team scoring in recent completed games")+'">'+
   '<defs><linearGradient id="hzm-trend-fill-home" x2="0" y2="100%"><stop stop-color="#05e7fb" stop-opacity=".43"/><stop offset=".5" stop-color="#0086bf" stop-opacity=".30"/><stop offset="1" stop-color="#155389" stop-opacity=".10"/></linearGradient>'+
   '<linearGradient id="hzm-trend-fill-away" x2="0" y2="100%"><stop stop-color="#e674ff" stop-opacity=".32"/><stop offset=".57" stop-color="#7055d3" stop-opacity=".23"/><stop offset="1" stop-color="#382665" stop-opacity=".11"/></linearGradient></defs>'+
   '<g class="hzm-comparison-trend-grid">'+yGrid+'<path d="M'+left+' '+top+'V'+bottom+'H'+right+'"/>'+xLabels+'</g>'+plots+'</svg>'+
   '<div class="hzm-trend-legend">'+COMPARISON_SIDES.map(side=>'<span class="'+side+'"><i aria-hidden="true"></i>'+esc(game[side])+'</span>').join("")+'</div>';
}

function renderComparisonVenue(game,data){
 const card=document.querySelector(".hzm-compare-venue-card"),stack=card.parentElement;
 card.hidden=Boolean(data)&&COMPARISON_SIDES.some(side=>comparisonVenue(data[side],"venue_scored")===null||
   comparisonVenue(data[side],"venue_allowed")===null);
 stack.classList.toggle("hzm-compare-no-venue",card.hidden);
 $("hzm-compare-venue").innerHTML=COMPARISON_SIDES.map(side=>{
   const row=data?.[side],scored=comparisonVenue(row,"venue_scored"),allowed=comparisonVenue(row,"venue_allowed");
   const gap=scored===null||allowed===null?null:Math.round((scored-allowed)*10)/10;
   const sample=Number.isInteger(row?.venue_sample)&&row.venue_sample>0?row.venue_sample:"—";
   return '<div class="'+side+'"><h4 title="'+comparisonText("Obserwowane mecze","Observed games")+': '+sample+'">'+
     esc(game?.[side]||"—")+' · '+venueLabel(side)+'</h4><dl>'+
     '<div><dt>'+comparisonText("Zdobywane punkty","Points scored")+'</dt><dd>'+comparisonFmt(scored)+'</dd></div>'+
     '<div><dt>'+comparisonText("Tracone punkty","Points allowed")+'</dt><dd>'+comparisonFmt(allowed)+'</dd></div>'+
     '<div><dt>'+comparisonText("Różnica punktów","Point margin")+'</dt><dd>'+comparisonSigned(gap)+'</dd></div></dl></div>';
 }).join("");
}

function renderComparisonInsight(game,data,n){
 $("hzm-compare-insight-window").textContent=comparisonText("Kluczowe wnioski z porównania drużyn","Key takeaways from the team comparison")+" ("+rangeLabel(n)+")";
 const summary=$("hzm-compare-insight");
 if(!data){
   summary.textContent=comparisonText("Wnioski pojawią się po wczytaniu zweryfikowanej historii.","Insights are available after verified history loads.");
   return;
 }
 const edges=[["pts","comparison-target","Przewaga ofensywna","Offensive edge"],["allowed","shield","Przewaga defensywna","Defensive edge"]];
 const neutral=comparisonText("Brak porównywalnej próby obu drużyn.","No comparable sample for both teams.");
 const item=(icon,tone,label,copy)=>'<div class="'+tone+'">'+comparisonIcon(icon)+'<div><strong>'+esc(label)+'</strong><p>'+esc(copy)+'</p></div></div>';
 const takeaways=edges.map(([field,icon,pl,en],i)=>{
   const [home,away]=COMPARISON_SIDES.map(side=>comparisonNumber(data[side][field+n]));
   const tone=i===0?"offense":"defense";
   if(home===null||away===null)return item(icon,tone,comparisonText(pl,en),neutral);
   if(comparisonEqual(home,away))return item(icon,tone,comparisonText(i===0?"Remis w ataku":"Remis w obronie",i===0?"Even on offense":"Even on defense"),
     comparisonText("Obie drużyny: ","Both teams: ")+comparisonFmt(home)+comparisonText(" pkt na mecz."," pts per game."));
   const side=(i===0?home>away:home<away)?"home":"away",other=side==="home"?"away":"home";
   const team=game[side],gap=comparisonFmt(Math.abs(home-away));
   return item(icon,tone,comparisonText(pl,en)+" "+team,
     comparisonText(team+(i===0?" zdobywa ":" traci ")+gap+" pkt "+(i===0?"więcej":"mniej")+" na mecz niż "+game[other]+".",
       team+(i===0?" scores ":" allows ")+gap+(i===0?" more":" fewer")+" pts per game than "+game[other]+"."));
 });
 const form=COMPARISON_SIDES.map(side=>{
   const rate=comparisonRate(data[side],n),sample=comparisonSample(data[side],n);
   if(rate===null||sample===null)return "";
   const value=Number.isInteger(rate)?String(rate):comparisonFmt(rate);
   return game[side]+" "+value+comparisonText("% w "+sample+" meczach","% in "+sample+" games");
 }).filter(Boolean).join(" · ");
 summary.innerHTML=takeaways.join("")+item("comparison-form","form",comparisonText("Aktualna forma","Recent form"),form||neutral);
}

function showTeamComparison(game,sim,premium){
 const status=$("hzm-compare-status"),disclaimer=$("hzm-compare-disclaimer");
 if(!status||!disclaimer)return;
 let n=state.comparisonWindow;
 const candidate=sim?.model_context?.team_comparison;
 let data=premium?.entitled===true&&game&&!sim?.error&&
   candidate?.home?.team===game.home&&candidate?.away?.team===game.away?candidate:null;
 const history=sim?.comparison_games;
 const available=size=>!!data&&COMPARISON_SIDES.every(side=>history
   ? history[side]?.length>=(size||1)&&(size!==0||sim.season_available===true)
   : [5,10].includes(size)&&comparisonSample(data[side],size)>=size);
 for(const button of document.querySelectorAll("[data-hzm-comparison-window],[data-hzm-comparison-trend]")){
   const size=Number(button.dataset.hzmComparisonWindow??button.dataset.hzmComparisonTrend);
   button.disabled=!available(size);
   if(!size)button.textContent=rangeLabel(size);
 }
 if(data&&!available(n))n=state.comparisonTrendWindow=state.comparisonWindow=[10,5,0].find(available)??5;
 if(data&&history){
   data={...data};
   for(const side of COMPARISON_SIDES){
     const rows=history[side].slice(-n);
     const venue=rows.filter(g=>g.venue===(side==="home"?"H":"A"));
     const mean=(sample,key)=>sample.length?sample.reduce((sum,g)=>sum+g[key],0)/sample.length:null;
     const wins=rows.filter(g=>g.points>g.allowed).length;
     const pts=mean(rows,"points"),allowed=mean(rows,"allowed");
     data[side]={...data[side],["n"+n]:rows.length,["pts"+n]:pts,["allowed"+n]:allowed,
       ["wins"+n]:wins,["losses"+n]:rows.length-wins,["win_pct"+n]:rows.length?100*wins/rows.length:null,
       ["margin"+n]:rows.length?pts-allowed:null,venue_sample:venue.length,venue_scored:mean(venue,"points"),
       venue_allowed:mean(venue,"allowed"),recent_games:rows,recent_points:rows.map(g=>g.points)};
   }
 }
 const advanced=data?.advanced_available===true;
 const count=v=>Number.isInteger(v)&&v>=0&&v<=200?String(v):"—";
 const fields=[
   ["pts",row=>comparisonNumber(row?.["pts"+n])],
   ["allowed",row=>comparisonNumber(row?.["allowed"+n]),true],
   ["margin",row=>comparisonNumber(row?.["margin"+n])],
   ["win-pct",row=>comparisonRate(row,n)],
   ["venue-scored",row=>comparisonVenue(row,"venue_scored")],
   ["venue-allowed",row=>comparisonVenue(row,"venue_allowed"),true]
 ];
 for(const side of COMPARISON_SIDES){
   const code=game?.[side],row=data?.[side],rate=comparisonRate(row,n),sample=comparisonSample(row,n);
   $("hzm-compare-"+side+"-name").textContent=code||"—";
   const name=$("hzm-compare-"+side+"-full-name");
   name.textContent=TEAM_LONG_NAMES[code]||code||"—";
   name.title=TEAM_LONG_NAMES[code]||code||"";
   const logo=$("hzm-compare-"+side+"-logo");
   const logoHtml=code?window.HoopzaroTeamLogo.render(code,"slot"):"";
   if(logo.innerHTML!==logoHtml)logo.innerHTML=logoHtml;
   $("hzm-compare-"+side+"-record").textContent=count(row?.["wins"+n])+" W / "+count(row?.["losses"+n])+" L";
   const observed=$("hzm-compare-"+side+"-observed");
   observed.textContent=(rate===null?"—":Number.isInteger(rate)?String(rate)+"%":comparisonFmt(rate)+"%")+
     comparisonText(" zwycięstw"," wins")+" · "+rangeLabel(n);
   observed.title=comparisonText("Zaobserwowane: ","Observed: ")+count(sample)+" / "+n;
   for(const [key,val] of [["pace",row?.pace],["off-rating",row?.off_rating],["def-rating",row?.def_rating]])
     $("hzm-compare-"+side+"-"+key).textContent=advanced?comparisonFmt(comparisonNumber(val)):"—";
 }
 for(const [field,value,lower] of fields){
   const [home,away]=COMPARISON_SIDES.map(side=>value(data?.[side]));
   const tied=comparisonEqual(home,away);
   const max=field==="win-pct"?100:Math.max(Math.abs(home??0),Math.abs(away??0));
   const row=$("hzm-compare-home-"+field).closest(".hzm-compare-row");
   const winner=(lower?home<away:home>away)?"home":"away";
   const label=row.querySelector(":scope > span");
   label.dataset.diff=tied?"":game[winner]+(lower?" −":" +")+comparisonFmt(Math.abs(home-away))+
     (field==="win-pct"?" p.p.":comparisonText(" pkt"," pts"));
   label.dataset.side=winner;
   for(const [side,v,opponent] of [["home",home,away],["away",away,home]]){
     const cell=$("hzm-compare-"+side+"-"+field);
     const printed=field==="margin"?comparisonSigned(v):comparisonFmt(v)+(field==="win-pct"&&v!==null?"%":"");
     cell.textContent=printed;
     const sample=field.startsWith("venue")?data?.[side]?.venue_sample:comparisonSample(data?.[side],n);
     const leading=!tied&&(lower?v<opponent:v>opponent);
     const descriptor=field.startsWith("venue")?venueLabel(side):rangeLabel(n);
     const unit=field!=="win-pct"&&v!==null?comparisonText(" pkt"," pts"):"";
     const better=lower?comparisonText("Niższa wartość jest korzystniejsza","Lower is better"):
       comparisonText("Wyższa wartość jest korzystniejsza","Higher is better");
     const bar=field==="margin"?comparisonText("Pasek: wartość bezwzględna","Bar: absolute value"):better;
     const tooltip=[game?.[side],printed+unit,descriptor,"n="+count(sample),bar].filter(Boolean).join(" · ");
     cell.parentElement.dataset.leading=String(leading);
     cell.parentElement.title=tooltip;
     cell.setAttribute("aria-label",leading?tooltip+comparisonText(" · korzystniejsza wartość"," · better value"):tooltip);
     row.style.setProperty("--"+side+"-bar",max&&v!==null?(100*Math.abs(v)/max)+"%":"0%");
   }
 }
 for(const key of ["pts","allowed","margin","win","table"])
   $("hzm-compare-"+key+"-window").textContent=rangeLabel(n);
 for(const button of document.querySelectorAll("[data-hzm-comparison-window]")){
   const active=Number(button.dataset.hzmComparisonWindow)===n;
   button.classList.toggle("selected",active);
   button.setAttribute("aria-pressed",String(active));
 }
 $("hzm-compare-panel").dataset.ready=String(Boolean(data));
 const detail=$("hzm-compare-advanced");
 if(detail)detail.hidden=!advanced;
 renderComparisonProfile(game,data,n);
 renderComparisonVenue(game,data);
 renderComparisonTrend(game,data,state.comparisonTrendWindow);
 renderComparisonInsight(game,data,n);
 const cutoff=new Date(game?.start||"");
 const cutoffNote=$("hzm-compare-cutoff");
 cutoffNote.hidden=!data||!Number.isFinite(cutoff.getTime());
 if(!cutoffNote.hidden){
   const date=new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{
     timeZone:WARSAW,day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit"
   }).format(cutoff);
   cutoffNote.textContent=comparisonText("Początek meczu: ","Tip-off: ")+date+" (Europe/Warsaw) · "+
     COMPARISON_SIDES.map(side=>game[side]+" n="+count(comparisonSample(data[side],n))+
       " ("+venueLabel(side)+" n="+count(data[side].venue_sample)+")").join(" · ");
 }
 disclaimer.textContent=comparisonText(
  "Zakończone mecze sprzed pierwszego gwizdka. Tabela, radar i wykres korzystają z jednego zakresu. Forma jest wyrównana do ostatniego występu każdej drużyny. Paski różnicy pokazują wielkość, znak określa kierunek. PACE, OFFRTG i DEFRTG wymagają kompletnych danych obu drużyn.",
  "Only games completed before tip-off. The table, radar and chart share one range. Trends align at the last game for each team. Margin bars show magnitude and sign gives direction. PACE, OFFRTG and DEFRTG require complete data for both teams.");
 const retrospective=data&&game?.state==="final";
 $("hzm-compare-panel").dataset.retrospective=String(Boolean(retrospective));
 if(data){
   status.textContent=(retrospective?comparisonText("Analiza retrospektywna · ","Retrospective analysis · "):"")+rangeLabel(n)+" · "+COMPARISON_SIDES.map(side=>game[side]+": "+count(comparisonSample(data[side],n))).join(" · ")+
     comparisonText(" · zakończone mecze sprzed rozpoczęcia spotkania"," · completed pre-tipoff games");
 }else if(premium?.entitled!==true){
   status.textContent=comparisonText("Team Comparison wymaga aktywnego Premium.","Team Comparison requires an active Premium plan.");
 }else if(!game){
   status.textContent=comparisonText("Wybierz spotkanie i model.","Select a fixture and model.");
 }else if(!sim){
   status.textContent=comparisonText("Pobieranie danych obu drużyn…","Loading team data…");
 }else{
   status.textContent=sim.error?String(sim.error).slice(0,170):comparisonText("Brak kompletnych danych drużyn dla wybranego meczu.","No complete team data for the selected game.");
 }
}

function showModelBacktest(premium){
 const status=$("hzm-backtest-status"),run=$("hzm-backtest-run"),note=$("hzm-backtest-caveat");
 if(!status||!run||!note)return;
 const paid=premium?.entitled===true;
 const report=paid?premium.backtest:null;
 for(const key of ["old","new","enriched","v75"])
   for(const metric of ["total","team","accuracy","brier"])
     $("hzm-backtest-"+key+"-"+metric).textContent="—";
 for(const metric of ["games","season","range"])$("hzm-backtest-"+metric).textContent="—";
 note.textContent="Walk-forward (tylko zweryfikowane wcześniejsze mecze). Raport offline nie odtwarza dostępności NBA Advanced ani dawnych raportów kontuzji ESPN — nie przedstawia pełnej skuteczności produkcyjnego V7.5.";
 if(!paid){
   state.backtestPending=false;run.disabled=true;
   status.textContent="Model i skuteczność jest dostępny wyłącznie w Premium.";
   return;
 }
 if(report)state.backtestPending=false;
 run.disabled=state.backtestPending;
 if(!report){
   status.textContent=state.backtestPending?"Analizowanie maks. 40 meczów w walidacji kroczącej…":
     "Uruchom test historyczny. Dane nie są pobierane przy otwieraniu aplikacji.";
   return;
 }
 if(report.error){
   status.textContent=String(report.error).slice(0,180);return;
 }
 if(!/^\d{4}-\d{2}$/.test(String(report.season||""))||
    !Number.isInteger(report.games)||report.games<1||report.games>40||
    !Array.isArray(report.models)){
   status.textContent="Niekompletny raport walidacyjny.";return;
 }
 $("hzm-backtest-season").textContent=report.season;
 $("hzm-backtest-games").textContent=String(report.games)+" / "+String(report.max_games||40);
 if(/^\d{4}-\d{2}-\d{2}$/.test(String(report.first_game||""))&&
    /^\d{4}-\d{2}-\d{2}$/.test(String(report.last_game||"")))
    $("hzm-backtest-range").textContent=report.first_game+" – "+report.last_game;
 const keys=new Set(["old","new","enriched","v75"]);
 let shown=0;
 for(const row of report.models){
   if(!row||!keys.has(row.key))continue;
   const n=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v))?Number(v):null;
   const total=n(row.total_mae),team=n(row.team_mae),acc=n(row.winner_accuracy_pct),brier=n(row.brier);
   if([total,team,acc,brier].some(v=>v===null)||total<0||team<0||
      acc<0||acc>100||brier<0||brier>1)continue;
   $("hzm-backtest-"+row.key+"-total").textContent=fmt(total);
   $("hzm-backtest-"+row.key+"-team").textContent=fmt(team);
   $("hzm-backtest-"+row.key+"-accuracy").textContent=fmt(acc)+"%";
   $("hzm-backtest-"+row.key+"-brier").textContent=brier.toFixed(4).replace(".",",");
   shown++;
 }
 if(shown!==4){
   status.textContent="Wyniki nie wszystkich metod są dostępne; brakujące metryki pozostają puste.";
 }else{
   const stamped=Date.parse(String(report.as_of_utc||""));
   const when=Number.isFinite(stamped)?new Date(stamped).toISOString().slice(0,16).replace("T"," ")+" UTC":"brak godziny";
   status.textContent="Walidacja krocząca gotowa: "+report.games+" ukończonych spotkań. Opracowano: "+when+
      ". Próbka ograniczona do maks. 40 ostatnich ocenionych meczów.";
 }
 if(typeof report.limitation==="string")note.textContent=report.limitation.slice(0,320)+
   " Bez kursów historycznych ROI pozostaje niedostępne.";
}
function render(home,premium,auth){
  state.lastHome=home;state.lastPremium=premium;
  if(auth&&typeof auth==="object")state.lastAuth=auth;
  syncModelDropdown();
  syncLabView();
  // Streamlit may deliver its first payload after the user opens the tab.
  // A fallback day initialized before that packet must not prevent restoring
  // the server-confirmed day, even if state.day is already nonempty.
  // Local clicks win over stale/out-of-order server packets until acknowledged.
  const serverDay=home?.calendar_requested_day;
  if(withinRange(serverDay)&&(!state.localDayIntent||serverDay===state.day)){
    if(serverDay!==state.day){
      state.day=serverDay;
      state.gameId="";state.gamePending="";state.playersPending="";
      state.playerIndex=-1;state.fromProps=null;
      state.requestedDay="";
    }
    state.localDayIntent=false;
  }
  if(!state.day)
    state.day=withinRange(home?.calendar_today)?home.calendar_today:localDay(new Date().toISOString());
  const data=gamesForDay(home);
  // Persist all user choices, including dates already cached in calendar_extras.
  // Otherwise a later Streamlit remount silently restores an older date.
  if(home&&state.requestedDay!==state.day&&
     ((state.localDayIntent&&serverDay!==state.day)||!data.known)){
    state.requestedDay=state.day;
    callbacks?.selectDay?.(state.day);
  }
  if(withinRange(serverDay)&&serverDay===state.day){
    state.requestedDay="";state.localDayIntent=false;
  }
  if(!data.games.some(game=>game.id===state.gameId)){
    const next=data.games.find(game=>game.state==="scheduled")||data.games[0];
    state.gameId=next?.id||"";state.chartLine={match:null,away:null,home:null};state.gamePending="";state.playersPending="";state.expanded=state.view==="players";state.playerIndex=-1;state.fromProps=null;state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";state.minuteIndex=-1;state.minuteDelta=0;state.minutePending="";state.minuteUnavailable=null;state.minuteMenuOpen=false;state.minuteQuery="";state.minuteTeam="all";
  }
  $("hzm-day-title").textContent=labelDay(state.day,!["results","players","scenario","intelligence","comparison"].includes(state.view));
  $("hzm-day-title").setAttribute("aria-label","Otwórz kalendarz: "+labelDay(state.day));
  $("hzm-day-input").value=state.day;
  if(!$("hzm-calendar-popover")?.hidden)renderCalendar();
  gameButtons(data.games);
  const game=data.games.find(item=>item.id===state.gameId);
  const sim=trustedResult(premium,game),players=trustedPlayers(premium,game);
  const ctx=sim?.model_context;
  // The header shows the model's nominal 5,000-draw configuration until
  // a genuine server result reports the exact count actually executed.
  const actualRuns=Number(sim?.n_sims);
  const count=$("hzm-simulation-count-value");
  if(count){
    const reported=sim?.n_sims!=null&&Number.isInteger(actualRuns)&&actualRuns>=100&&actualRuns<=100000;
    count.textContent=new Intl.NumberFormat(window.HoopzaroLocale?.locale||"pl-PL",{useGrouping:"always"}).format(reported?actualRuns:5000);
  }
  $("hzm-evidence-form").textContent=ctx
    ?"Zweryfikowane mecze: "+ctx.away_sample+" / "+ctx.home_sample+
       (ctx.v75_factors?" · dom/wyjazd: "+ctx.v75_factors.away_venue_games+" / "+ctx.v75_factors.home_venue_games:"")
    :"Ostatnie potwierdzone mecze";
  $("hzm-evidence-pace").textContent=ctx?.advanced_available
    ?"NBA Advanced: PACE / OFF / DEF + historia ESPN"
    :ctx?(state.model==="legacy_v72"?"Stała zmienność punktów V7.2; brak NBA Advanced":"Rzeczywiste odchylenia punktów; brak NBA Advanced")
    :"Heurystyczna zmienność punktów";
  const availability=ctx?.v75_factors;
  const injuryLine=availability?(availability.injuries_espn_fresh
    ?" · OUT ESPN: "+(availability.injury_out_away||0)+" / "+(availability.injury_out_home||0)+
      " · wpływ pkt: "+fmt(availability.injury_away_pts)+" / "+fmt(availability.injury_home_pts)
    :" · brak świeżego raportu kontuzji")
    :" · kontuzje niezweryfikowane";
  $("hzm-evidence-rest").textContent=ctx?.rest_days?.every(n=>Number.isFinite(n))
    ?"Dni odpoczynku: "+ctx.rest_days.join(" / ")+
      (availability?" · korekta B2B: "+fmt(availability.rest_away_pts)+" / "+fmt(availability.rest_home_pts):"")+
      injuryLine
    :"Raport ESPN nie jest oficjalnym potwierdzeniem składu";
  const away=game?.away||"NBA",homeCode=game?.home||"NBA";
  const pickerLabel=$("hzm-match-picker-label");
  if(pickerLabel)pickerLabel.innerHTML=game
    ?window.HoopzaroTeamLogo.render(away,"micro")+
      '<span>'+esc(away)+" – "+esc(homeCode)+'</span>'+window.HoopzaroTeamLogo.render(homeCode,"micro")
    :"Wybierz mecz";
  $("hzm-match-label").innerHTML=matchupTeamHTML(away,"away",ctx)+
    '<span class="hzm-versus-divider">VS</span>'+
    matchupTeamHTML(homeCode,"home",ctx);
  const ribbon=$("hzm-fixture-ribbon");
  if(ribbon){
    const shell=document.getElementById("app-shell");
    const desktop=shell?.classList.contains("hz-desktop-lab")||shell?.classList.contains("hz-native-lab");
    const headings={scenario:".hzm-scenario-v2-heading",intelligence:".hzm-intel-head"};
    const header=desktop&&headings[state.view]?document.querySelector(headings[state.view]):null;
    const nav=$("hzm-lab-nav");
    if(header&&ribbon.parentElement!==header)header.insertBefore(ribbon,header.lastElementChild);
    else if(!header&&ribbon.previousElementSibling!==nav)nav?.after(ribbon);
    ribbon.hidden=!game||!["players","scenario","intelligence"].includes(state.view);
    ribbon.innerHTML=game?matchupTeamHTML(away,"away",ctx)+
      '<span class="hz-lab-match-bridge" aria-hidden="true"><b>'+esc(homeCode)+'</b> VS <b>'+esc(away)+'</b></span>'+
      matchupTeamHTML(homeCode,"home",ctx):"";
  }
  $("hzm-away-code").textContent=away;$("hzm-home-code").textContent=homeCode;
  // Shared hero lives above all seven tabs. Always refresh model averages,
  // not just when Results dashboard is shown. No guest or stale values.
  const validMean=v=>v!==null&&v!==undefined&&Number.isFinite(Number(v));
  const useMeans=premium?.entitled===true&&sim&&!sim.error&&
    validMean(sim.away_points)&&validMean(sim.home_points);
  for(const [id,value] of [
    ["hzm-hero-away-label",away],["hzm-hero-home-label",homeCode],
    ["hzm-hero-away-points",useMeans?fmt(sim.away_points):"—"],
    ["hzm-hero-home-points",useMeans?fmt(sim.home_points):"—"]
  ]){const el=$(id);if(el)el.textContent=value;}
  const isValid=sim&&!sim.error;
  const scoreAway=isValid?String(Math.round(sim.away_points)):"—";
  const scoreHome=isValid?String(Math.round(sim.home_points)):"—";
  $("hzm-score").innerHTML='<span class="hzr-score-away">'+scoreAway+'</span><span> : </span><span class="hzr-score-home">'+scoreHome+'</span>';
  $("hzm-away-win").textContent=isValid?percent(sim.away_win_pct):"—";
  $("hzm-home-win").textContent=isValid?percent(sim.home_win_pct):"—";
  const chanceAvailable=isValid&&Number.isFinite(sim.away_win_pct);
  const winSplit=chanceAvailable?Math.min(100,Math.max(0,sim.away_win_pct))+"%":"50%";
  $("hzm-donut").style.background=chanceAvailable
    ?'conic-gradient(#16e9f6 0 '+winSplit+',#b15cef '+winSplit+' 100%)'
    :'conic-gradient(#193d5c 0 50%,#351a54 50% 100%)';
  const oddsBar=$("hzm-odds-bar");
  if(oddsBar){
    oddsBar.style.setProperty("--hz-odds-away",winSplit);
    oddsBar.classList.toggle("hz-unavailable",!chanceAvailable);
  }
  $("hzm-simulation-message").textContent=!premium?.entitled
    ?(state.lastAuth?.configured===false?"Logowanie Premium nie jest skonfigurowane":
      state.lastAuth?.role==="free"?"Konto FREE — sprawdź rolę w Ustawieniach":
      "Zaloguj się, aby odblokować Premium"):!game?"Wybierz mecz":sim?.error||(!sim?"Trwa obliczanie modelu":
      sim.retrospective?comparisonText("Analiza retrospektywna · bez zapisu przed meczem","Retrospective analysis · no pregame record"):comparisonText("Średnia z 5 000 symulacji · ","Average of 5,000 simulations · ")+modelLabel());
  $("simulations-pane").classList.toggle("hzm-premium-locked",!premium?.entitled);
  if(state.view==="results"||premium?.entitled!==true)showResultsDashboard(game,sim,premium);
  // Heavy charts, player lists and scenario cards are only rebuilt while
  // visible. On entitlement revocation update everything so hidden Premium
  // panes cannot retain a paid result in the in-memory DOM.
  const revoking=premium?.entitled!==true;
  if(revoking||state.view==="results"||
     (state.view==="players"&&!window.HoopzaroPlayerV3)){
    // Legacy Results view stays intact; the Node mock harness intentionally
    // runs without the browser-only Player V3 module.
    showChart(sim,game,premium);showPlayers(premium,players,game);
  }
  if(state.view==="players"){
    window.HoopzaroPlayerV3?.render({
      game,sim,players,premium,model:state.model,state,
      onReturn:()=>callbacks?.backToProps?.(),
      onHistory:(item,market)=>{
        if(!premium?.entitled||!game||!players||!item)return;
        if(players.players?.[state.playerIndex]!==item)return;
        bridgeToHistory(market);
      }
    });
  }else if(revoking){
    window.HoopzaroPlayerV3?.clear();
  }
  if(revoking||state.view==="scenario"){
    showScenario(game,sim,premium);showPlayerMinutes(game,players,premium);
    showAvailability(game,players,sim,premium);
  }
  if(revoking||state.view==="flow")window.HoopzaroFlow?.render({
    game,sim,players,premium,day:state.day,model:state.model,
    selection:{pacePct:state.scenarioPct,offAwayPct:state.offAwayPct,
               offHomePct:state.offHomePct}
  });
  if(revoking||state.view==="intelligence")showMatchIntelligence(game,sim,premium);
 if(revoking||state.view==="comparison")showTeamComparison(game,comparisonResponse(premium,game),premium);
  if(revoking||state.view==="backtest")showModelBacktest(premium);
  maybeLoadPaid(game,premium,sim,players);
}

/* Custom neon calendar: a deterministic Monday-first Polish month grid.
   It selects dates through the existing navigate() path, so server cache,
   subscription guards and scheduled-game data behavior are unchanged. */
let visibleCalendarMonth="";
function calendarMonthKey(day){
 return safeDate(day)?day.slice(0,7):localDay(new Date().toISOString()).slice(0,7);
}
function calendarMonthShift(month,step){
 const first=month+"-01",shift=new Date(first+"T12:00:00Z");
 if(!Number.isFinite(shift.getTime()))return "";
 shift.setUTCMonth(shift.getUTCMonth()+step);
 return shift.toISOString().slice(0,7);
}
function calendarMonthAllowed(month){
 if(!/^\d{4}-\d{2}$/.test(month))return false;
 const first=month+"-01",following=calendarMonthShift(month,1);
 if(!following)return false;
 const last=dayShift(following+"-01",-1);
 return withinRange(first)||withinRange(last);
}
function renderCalendar(){
 const panel=$("hzm-calendar-popover"),grid=$("hzm-calendar-grid");
 if(!panel||panel.hidden||!grid)return;
 const month=visibleCalendarMonth||calendarMonthKey(state.day);
 if(!calendarMonthAllowed(month))visibleCalendarMonth=calendarMonthKey(state.day);
 else visibleCalendarMonth=month;
 const monthFirst=visibleCalendarMonth+"-01";
 const firstDate=new Date(monthFirst+"T12:00:00Z");
 const offset=(firstDate.getUTCDay()+6)%7;
 $("hzm-calendar-month").textContent=new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{
   timeZone:"UTC",month:"long",year:"numeric"
 }).format(firstDate);
 const today=localDay(new Date().toISOString());
 const rowCount=Math.ceil((offset+new Date(Date.UTC(firstDate.getUTCFullYear(),
   firstDate.getUTCMonth()+1,0)).getUTCDate())/7);
 const cells=Array.from({length:rowCount*7},(_,i)=>{
   const day=dayShift(monthFirst,i-offset);
   const valid=withinRange(day),current=day.slice(0,7)===visibleCalendarMonth;
   const selected=day===state.day,todayMark=day===today;
   const dateLabel=new Intl.DateTimeFormat(window.HoopzaroLocale?.locale||"pl-PL",{timeZone:"UTC",
     day:"numeric",month:"long",year:"numeric"}).format(new Date(day+"T12:00:00Z"));
   return '<button type="button" class="hzm-calendar-day'+
      (current?"":" is-outside")+(todayMark?" is-today":"")+
      (selected?" is-selected":"")+
      '" data-hzm-calendar-day="'+day+'" role="gridcell"'+
      ' aria-label="'+esc(dateLabel)+(todayMark?", dzisiaj":"")+
      (selected?", wybrany":"")+'" aria-selected="'+selected+'"'+
      (valid?"":" disabled")+'>'+Number(day.slice(8,10))+
      (todayMark?'<i aria-hidden="true"></i>':'')+'</button>';
 });
 grid.innerHTML=cells.join("");
 $("hzm-calendar-selected").textContent="Wybrano: "+state.day.split("-").reverse().join(".");
 for(const [id,step] of [["hzm-calendar-prev-month",-1],["hzm-calendar-next-month",1]]){
   const nav=$(id);if(nav)nav.disabled=!calendarMonthAllowed(calendarMonthShift(visibleCalendarMonth,step));
 }
 const nowBtn=$("hzm-calendar-today");if(nowBtn)nowBtn.disabled=!withinRange(today);
}
function toggleCalendar(open,returnFocus=false){
 const panel=$("hzm-calendar-popover");
 if(!panel)return;
 if(open){
   visibleCalendarMonth=calendarMonthKey(state.day);
   panel.hidden=false;
   renderCalendar();
 }else panel.hidden=true;
 for(const id of ["hzm-day-title","hzm-calendar-toggle"])
   $(id)?.setAttribute("aria-expanded",String(!!open));
 if(open){
   (panel.querySelector('[data-hzm-calendar-day][aria-selected="true"]:not([disabled])')||
    panel.querySelector('[data-hzm-calendar-day]:not([disabled])'))?.focus();
 }else if(returnFocus)$("hzm-day-title")?.focus();
}
function calendarFocusDay(day){
 if(!withinRange(day))return;
 const month=calendarMonthKey(day);
 if(month!==visibleCalendarMonth){visibleCalendarMonth=month;renderCalendar()}
 $("hzm-calendar-grid")?.querySelector('[data-hzm-calendar-day="'+day+'"]')?.focus();
}
function bindCalendar(){
 const toggle=event=>{event.preventDefault();event.stopPropagation();
   const panel=$("hzm-calendar-popover");
   if(panel)toggleCalendar(panel.hidden);
 };
 for(const id of ["hzm-day-title","hzm-calendar-toggle"])
   $(id)?.addEventListener("click",toggle);
 $("hzm-calendar-popover")?.addEventListener("click",event=>{
   const target=event.target.closest("button");
   if(!target)return;
   const day=target.dataset.hzmCalendarDay;
   if(day){
     if(!withinRange(day))return;
     toggleCalendar(false);navigate(day);return;
   }
   if(target.id==="hzm-calendar-close"){toggleCalendar(false,true);return}
   if(target.id==="hzm-calendar-today"){
     const today=localDay(new Date().toISOString());
     if(withinRange(today)){toggleCalendar(false);navigate(today)}
     return;
   }
   const delta=target.id==="hzm-calendar-prev-month"?-1:
     target.id==="hzm-calendar-next-month"?1:0;
   if(delta){
     const month=calendarMonthShift(visibleCalendarMonth,delta);
     if(!calendarMonthAllowed(month))return;
     visibleCalendarMonth=month;renderCalendar();
     $("hzm-calendar-popover")?.querySelector('[data-hzm-calendar-day]:not([disabled]):not(.is-outside)')?.focus();
   }
 });
 $("hzm-calendar-popover")?.addEventListener("keydown",event=>{
   const cell=event.target.closest("[data-hzm-calendar-day]");
   if(!cell||!withinRange(cell.dataset.hzmCalendarDay))return;
   const shifts={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
   let next="";
   if(Object.prototype.hasOwnProperty.call(shifts,event.key))
     next=dayShift(cell.dataset.hzmCalendarDay,shifts[event.key]);
   else if(event.key==="Home")next=dayShift(cell.dataset.hzmCalendarDay,-(new Date(
     cell.dataset.hzmCalendarDay+"T12:00:00Z").getUTCDay()+6)%7);
   else if(event.key==="End")next=dayShift(cell.dataset.hzmCalendarDay,
     6-(new Date(cell.dataset.hzmCalendarDay+"T12:00:00Z").getUTCDay()+6)%7);
   else if(event.key==="PageUp"||event.key==="PageDown"){
     const month=calendarMonthShift(cell.dataset.hzmCalendarDay.slice(0,7),
       event.key==="PageDown"?1:-1);
     const last=new Date(Date.UTC(Number(month.slice(0,4)),Number(month.slice(5,7)),0)).getUTCDate();
     next=month+"-"+String(Math.min(Number(cell.dataset.hzmCalendarDay.slice(8,10)),last)).padStart(2,"0");
   }
   if(next&&withinRange(next)){event.preventDefault();calendarFocusDay(next)}
 });
 // Document-level close handles the backdrop and any other navigation tab.
 document.addEventListener?.("pointerdown",event=>{
   const panel=$("hzm-calendar-popover");
   if(panel&&!panel.hidden&&!event.target.closest("#hzm-day-control,.hzm-day-control"))
     toggleCalendar(false);
 });
 document.addEventListener?.("keydown",event=>{
   const panel=$("hzm-calendar-popover");
   if(panel&&!panel.hidden&&event.key==="Escape"){
     event.preventDefault();toggleCalendar(false,true);
   }
 });
}

function navigate(day){
  if(!safeDate(day)||!withinRange(day)||state.day===day)return;
  toggleCalendar(false);
  state.day=day;state.localDayIntent=true;state.chartLine={match:null,away:null,home:null};state.gameId="";state.chart="match";state.fromProps=null;state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";state.minuteIndex=-1;state.minuteDelta=0;state.minutePending="";state.minuteUnavailable=null;state.minuteMenuOpen=false;state.minuteQuery="";state.minuteTeam="all";state.expanded=state.view==="players";state.gamePending="";state.playersPending="";state.playerIndex=-1;state.playerQuery="";state.playerTeam="all";
  render(state.lastHome,state.lastPremium);
}
function init(api){
  callbacks=api;
  bindChartInteraction();
  bindWindowInterval();
  bindDeviationInfo();
  bindLabGlossary();
  bindScenarioPremiumExtras();
  window.HoopzaroFlow?.init({
    onSave:(day,id,model,variant)=>callbacks?.saveFlow?.(day,id,model,variant),
    onExport:(day,id,model,variant)=>callbacks?.exportFlow?.(day,id,model,variant),
    onPlayers:(day,id,model)=>{
      // Explicit retry is allowed; automatic loading remains deduped.
      state.playersPending=day+"|"+id+"|"+model;
      callbacks?.loadPlayers?.(day,id,model);
    },
    onScenario:()=>chooseView("scenario")
  });
  // Bind calendar navigation directly to persistent controls. Delegating
  // through the scrolling premium canvas can miss clicks near its top edge.
  // stopPropagation avoids a second date shift from older delegated routes.
  for(const [id,amount] of [["hzm-day-prev",-1],["hzm-day-next",1]]){
    $(id)?.addEventListener("click",event=>{
      event.preventDefault();event.stopPropagation();
      toggleCalendar(false);
      navigate(dayShift(state.day,amount));
    });
  }
  bindCalendar();
    $("hzm-model-select").addEventListener("change",event=>chooseModel(event.target.value));
  // Give the model dropdown its own control listeners. The new Simulation Lab
  // has a scrollable canvas and overlay fixture picker: model controls must
  // not depend on event delegation through the entire pane.
  $("hzm-model-trigger").addEventListener("click",event=>{
    event.stopPropagation();
    toggleModelDropdown($("hzm-model-options").hidden);
  });
  MODEL_CHOICES.forEach(choice=>{
    $("hzm-model-option-"+choice.id)?.addEventListener("click",event=>{
      event.stopPropagation();
      toggleModelDropdown(false,true);
      chooseModel(choice.id);
    });
  });
  // Popup buttons are rerendered in place, but the list container stays
  // mounted. Handle its clicks directly so selecting a game always closes it.
  for(const [id,stateKey] of [["hzm-mini-pace","scenarioPct"],["hzm-mini-off-away","offAwayPct"],["hzm-mini-off-home","offHomePct"]]){
    $(id)?.addEventListener("input",event=>{
      const value=Number(event.target.value);
      if(!Number.isInteger(value)||value< -5||value>5)return;
      state[stateKey]=value;state.scenarioPending="";
      const out=$(id+"-output");if(out)out.textContent=(value>0?"+":"")+value+"%";
    });
  }
  $("hzm-scenario-pace")?.addEventListener("input",event=>{
    const value=Number(event.target.value);
    if(!Number.isInteger(value)||value< -5||value>5)return;
    state.scenarioPct=value;state.scenarioPending="";
    showScenario(gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId),
      trustedResult(state.lastPremium,gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId)),state.lastPremium);
  });
  for(const side of ["away","home"]){
    $("hzm-scenario-off-"+side)?.addEventListener("input",event=>{
      const value=Number(event.target.value);
      if(!Number.isInteger(value)||value < -5||value>5)return;
      if(side==="away")state.offAwayPct=value;else state.offHomePct=value;
      state.scenarioPending="";
      const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
      showScenario(game,trustedResult(state.lastPremium,game),state.lastPremium);
    });
  }
  $("hzm-scenario-run")?.addEventListener("click",()=>{
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    const sim=trustedResult(state.lastPremium,game);
    if(!state.lastPremium?.entitled||!sim||sim.error||game?.state!=="scheduled"||
       !(Date.parse(game.start||"")>Date.now()))return;
    const key=state.day+"|"+game.id+"|"+state.model+"|"+state.scenarioPct+"|"+state.offAwayPct+"|"+state.offHomePct;
    state.scenarioPending=key;
    callbacks?.loadScenario?.(state.day,game.id,state.model,state.scenarioPct,state.offAwayPct,state.offHomePct);
    showScenario(game,sim,state.lastPremium);
  });
  $("hzm-availability-refresh")?.addEventListener("click",event=>{
    event.preventDefault();
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    if(!state.lastPremium?.entitled||!game||game.state!=="scheduled"||
      !(Date.parse(game.start||"")>Date.now()))return;
    const message=$("hzm-availability-message");
    if(message)message.textContent=comparisonText("Odświeżanie raportu…","Refreshing report…");
    callbacks?.refreshPlayers?.(state.day,game.id,state.model);
  });
  $("hzm-minute-picker-trigger")?.addEventListener("click",event=>{
    event.preventDefault();event.stopPropagation();
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    const players=trustedPlayers(state.lastPremium,game);
    if(!state.lastPremium?.entitled||game?.state!=="scheduled"||
       !(Date.parse(game?.start||"")>Date.now())||!players)return;
    state.minuteMenuOpen=!state.minuteMenuOpen;
    const popup=$("hzm-minute-picker-menu");
    if(popup&&state.minuteMenuOpen){
      const rect=event.currentTarget?.getBoundingClientRect?.();
      const height=Number(window.innerHeight)||0;
      popup.dataset.side=rect&&height-rect.bottom<310&&rect.top>=340?"top":"bottom";
    }
    showPlayerMinutes(game,players,state.lastPremium);
    if(state.minuteMenuOpen)$("hzm-minute-search")?.focus();
  });
  $("hzm-minute-search")?.addEventListener("input",event=>{
    state.minuteQuery=String(event.target.value||"").slice(0,75);
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    renderMinutePicker(game,trustedPlayers(state.lastPremium,game),
      state.lastPremium?.entitled===true&&game?.state==="scheduled"&&
      Date.parse(game?.start||"")>Date.now());
  });
  $("hzm-minute-picker-menu")?.addEventListener("click",event=>{
    event.stopPropagation();
    const filter=event.target.closest?.("[data-hzm-minute-team]");
    if(filter){
      const mode=filter.dataset.hzmMinuteTeam;
      if(!["all","away","home"].includes(mode))return;
      state.minuteTeam=mode;
      const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
      renderMinutePicker(game,trustedPlayers(state.lastPremium,game),
        state.lastPremium?.entitled===true&&game?.state==="scheduled"&&
        Date.parse(game?.start||"")>Date.now());
      return;
    }
    const item=event.target.closest?.("[data-hzm-minute-index]");
    if(!item)return;
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    const players=trustedPlayers(state.lastPremium,game);
    if(!players||!state.lastPremium?.entitled)return;
    const i=Number(item.dataset.hzmMinuteIndex);
    const name=String(item.dataset.hzmMinuteName||"");
    const team=String(item.dataset.hzmMinuteTeamCode||"");
    if(![game?.away,game?.home].includes(team)||!name)return;
    const projected=Number.isInteger(i)&&i>=0&&
      minuteNameKey(players.players?.[i]?.name)===minuteNameKey(name)&&
      players.players?.[i]?.team===team?
      players.players[i]:null;
    if(minuteCanProject(projected,game)){
      state.minuteIndex=i;state.minuteUnavailable=null;
    }else{
      state.minuteIndex=-1;
      state.minuteUnavailable={name,team,reason:
        projected?.availability==="Out"?"status OUT":
        projected&&Number(projected.minutes_sample)<3?"za mało występów z minutami":
        "brak wiarygodnych minut lub kompletu PTS/REB/AST"};
    }
    state.minuteDelta=0;state.minutePending="";
    closeMinutePicker();
    showPlayerMinutes(game,players,state.lastPremium);
    $("hzm-minute-picker-trigger")?.focus();
  });
  $("hzm-minute-picker-menu")?.addEventListener("keydown",event=>{
    if(event.key==="Escape"){event.preventDefault();closeMinutePicker(true)}
  });
  document.addEventListener?.("click",event=>{
    if(state.minuteMenuOpen&&!event.target.closest?.(".hzm-minute-picker"))
      closeMinutePicker();
  });
  $("hzm-minute-player")?.addEventListener("change",event=>{
    const next=Number(event.target.value);
    if(!Number.isInteger(next)||next<0)return;
    state.minuteIndex=next;state.minuteUnavailable=null;state.minuteDelta=0;state.minutePending="";
    closeMinutePicker();
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    showPlayerMinutes(game,trustedPlayers(state.lastPremium,game),state.lastPremium);
  });
  $("hz-minute-reset")?.addEventListener("click",()=>{
    const slider=$("hzm-minute-delta");
    if(!slider||slider.disabled)return;
    slider.value="0";
    slider.dispatchEvent(new Event("input",{bubbles:true}));
  });
  $("hzm-minute-delta")?.addEventListener("input",event=>{
    const v=Number(event.target.value);
    if(!Number.isInteger(v)||v< -5||v>5)return;
    state.minuteDelta=v;state.minutePending="";
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    showPlayerMinutes(game,trustedPlayers(state.lastPremium,game),state.lastPremium);
  });
  $("hzm-minute-run")?.addEventListener("click",()=>{
    const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
    const players=trustedPlayers(state.lastPremium,game);
    const player=players?.players?.[state.minuteIndex];
    if(!state.lastPremium?.entitled||
       game?.state!=="scheduled"||!(Date.parse(game.start||"")>Date.now())||
       !player||player.availability==="Out"||
       ![game.away,game.home].includes(player.team)||
       !Number.isInteger(Number(player.minutes_sample))||Number(player.minutes_sample)<3||
       safeProjection(player.minutes)===null||Number(player.minutes)+state.minuteDelta<5||
       Number(player.minutes)+state.minuteDelta>44||
       ["pts","reb","ast"].some(k=>safeProjection(player[k])===null))return;
    state.minutePending=state.day+"|"+game.id+"|"+state.model+"|"+
      player.team+"|"+player.name+"|"+state.minuteDelta;
    callbacks?.loadMinuteScenario?.({
      day:state.day,gameId:String(game.id),modelId:state.model,
      playerName:String(player.name),team:String(player.team),minuteDelta:state.minuteDelta
    });
    showPlayerMinutes(game,players,state.lastPremium);
  });
  $("hzm-player-search").addEventListener("input",event=>{
    state.playerQuery=String(event.target.value||"").slice(0,70);
    state.playerIndex=-1;
    render(state.lastHome,state.lastPremium);
  });
  $("hzm-player-tools").addEventListener("click",event=>{
    const button=event.target.closest("[data-hzm-player-team]");
    if(!button||!["all","away","home"].includes(button.dataset.hzmPlayerTeam))return;
    state.playerTeam=button.dataset.hzmPlayerTeam;state.playerIndex=-1;
    render(state.lastHome,state.lastPremium);
  });
  $("hzm-player-inspector").addEventListener("click",event=>{
    const link=event.target.closest("[data-hzm-history-market]");
    if(link){bridgeToHistory(link.dataset.hzmHistoryMarket);return;}
    if(event.target.closest("[data-hzm-return-props]")&&state.fromProps)
      callbacks?.backToProps?.();
  });
  $("hzm-player-rows").addEventListener("click",event=>{
    const row=event.target.closest("[data-hzm-player-index]");
    if(!row)return;
    const idx=Number(row.dataset.hzmPlayerIndex);
    if(!Number.isInteger(idx)||idx<0)return;
    state.playerIndex=idx;
    if(state.view!=="players"){state.view="players";state.expanded=true}
    render(state.lastHome,state.lastPremium);
  });
  $("hzm-matches").addEventListener("click",event=>{
    const selected=event.target.closest("[data-hzm-game]");
    if(!selected)return;
    event.stopPropagation();
    state.gameId=selected.dataset.hzmGame;state.chartLine={match:null,away:null,home:null};state.gamePending="";state.playersPending="";state.chart="match";state.playerIndex=-1;state.fromProps=null;state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";state.minuteIndex=-1;state.minuteDelta=0;state.minutePending="";state.minuteUnavailable=null;state.minuteMenuOpen=false;state.minuteQuery="";state.minuteTeam="all";
    state.expanded=state.view==="players";state.resultTeam="all";
    toggleMatchPicker(false);
    render(state.lastHome,state.lastPremium);
  });
  // The expand button stays in the DOM while switching lab modules. Handling
  // it directly avoids a missed delegated click after a panel reflow.
  $("hzm-expand-players").addEventListener("click",event=>{
    event.stopPropagation();
    state.expanded=!state.expanded;
    render(state.lastHome,state.lastPremium);
  });
  $("simulations-pane").addEventListener("click",event=>{
    if(event.target.closest("#hzr-open-projections")){chooseView("players");return;}
    const resultTeam=event.target.closest("[data-hzm-result-team]");
    if(resultTeam&&["all","away","home"].includes(resultTeam.dataset.hzmResultTeam)){
      state.resultTeam=resultTeam.dataset.hzmResultTeam;
      const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
      showPlayers(state.lastPremium,trustedPlayers(state.lastPremium,game),game);return;
    }
    if(event.target.closest("#hzm-mini-run")){
      if($("hzm-mini-run").disabled)return;
      chooseView("scenario");
      $("hzm-scenario-run")?.click();return;
    }
    if(event.target.closest("#hzm-mini-minutes")){
      chooseView("scenario");
      $("hzm-minute-player")?.focus();return;
    }
    if(event.target.closest("#hzm-mini-backtest")){
      chooseView("backtest");
      if(state.lastPremium?.entitled)$("hzm-backtest-run")?.click();
      return;
    }
    if(event.target.closest("#hzm-backtest-run")){
      if(state.lastPremium?.entitled===true&&!state.backtestPending){
        state.backtestPending=true;
        showModelBacktest(state.lastPremium);
        callbacks?.loadBacktest?.();
      }
      return;
    }
    const marketButton=event.target.closest("[data-hzm-player-market]");
    if(marketButton){
      const next=marketButton.dataset.hzmPlayerMarket;
      if(state.view==="players"&&["PTS","REB","AST","PRA"].includes(next)){
        state.playerMarket=next;
        render(state.lastHome,state.lastPremium);
      }
      return;
    }
    const historyButton=event.target.closest("[data-hzm-history-window]");
    if(historyButton){
      const raw=historyButton.dataset.hzmHistoryWindow;
      const next=raw==="season"?"season":Number(raw);
      if(state.view==="players"&&(next==="season"||[5,10,15].includes(next))){
        state.playerHistoryWindow=next;
        const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
        const pack=trustedPlayers(state.lastPremium,game);
        const item=pack?.players?.[state.playerIndex];
        showPlayerAnalytics(item);
      }
      return;
    }
    const comparison=event.target.closest("[data-hzm-comparison-window],[data-hzm-comparison-trend]");
    if(comparison){
      const trend=comparison.dataset.hzmComparisonTrend;
      const n=Number(trend??comparison.dataset.hzmComparisonWindow);
      if(state.view==="comparison"&&!comparison.disabled&&[0,5,10,15].includes(n)){
        state.comparisonTrendWindow=state.comparisonWindow=n;
        const game=gamesForDay(state.lastHome).games.find(g=>g.id===state.gameId);
        showTeamComparison(game,comparisonResponse(state.lastPremium,game),state.lastPremium);
      }
      return;
    }

    if(event.target.closest("#hzm-match-picker")){toggleMatchPicker();return}
    const viewButton=event.target.closest("[data-hzm-view]");
    if(viewButton){chooseView(viewButton.dataset.hzmView);return}
    if(event.target.closest("#hzm-model-trigger")){
      toggleModelDropdown($("hzm-model-options").hidden);return;
    }
    const modelOption=event.target.closest("[data-hzm-model]");
    if(modelOption){toggleModelDropdown(false,true);chooseModel(modelOption.dataset.hzmModel);return}
    // The date buttons are wired directly above rather than delegated.
    const gameButton=event.target.closest("[data-hzm-game]");
    if(gameButton){
      state.gameId=gameButton.dataset.hzmGame;state.chartLine={match:null,away:null,home:null};state.gamePending="";state.playersPending="";state.chart="match";state.playerIndex=-1;state.fromProps=null;state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";
      state.expanded=state.view==="players";toggleMatchPicker(false);
      render(state.lastHome,state.lastPremium);return;
    }
    // #hzm-chart-tabs has a dedicated handler; no full-page rerender on team switch.
    if(event.target.closest("#hzm-expand-players")){state.expanded=!state.expanded;render(state.lastHome,state.lastPremium);return}
    if(event.target.closest("#hzm-premium-link")){callbacks?.premium?.()}
  });
  $("hzm-plot").addEventListener("click",event=>{
    if(!event.target.closest?.("#hzm-sim-auth-action"))return;
    event.preventDefault();
    if(state.lastAuth?.configured===true&&state.lastAuth?.role==="guest")
      callbacks?.login?.();
    else callbacks?.openAccount?.();
  });
  $("simulations-pane").addEventListener("keydown",event=>{
    if(event.key==="Escape" &&
       (event.target.closest("#hzm-match-picker")||event.target.closest("#hzm-match-list"))){
      toggleMatchPicker(false);$("hzm-match-picker")?.focus();return;
    }
    const trigger=event.target.closest("#hzm-model-trigger");
    const option=event.target.closest("[data-hzm-model]");
    if(!trigger&&!option)return;
    if(event.key==="Escape"){
      if(!$("hzm-model-options").hidden){event.preventDefault();toggleModelDropdown(false,true)}
      return;
    }
    if(event.key==="Tab"){toggleModelDropdown(false);return}
    if(!["ArrowDown","ArrowUp","Home","End"].includes(event.key))return;
    event.preventDefault();
    const index=MODEL_CHOICES.findIndex(item=>item.id===(option?.dataset.hzmModel||state.model));
    const next=event.key==="Home"?0:event.key==="End"?MODEL_CHOICES.length-1:
      (index+(event.key==="ArrowDown"?1:-1)+MODEL_CHOICES.length)%MODEL_CHOICES.length;
    toggleModelDropdown(true);
    $("hzm-model-option-"+MODEL_CHOICES[next].id)?.focus();
  });
  document.addEventListener?.("pointerdown",event=>{
    if(!event.target.closest(".hzm-model-choice"))toggleModelDropdown(false);
    if(!event.target.closest("#hzm-match-picker")&&!event.target.closest("#hzm-match-list"))
      toggleMatchPicker(false);
  });
  $("hzm-day-input").addEventListener("change",event=>{
    const chosen=event.target.value;
    if(withinRange(chosen))navigate(chosen);
    else event.target.value=state.day; // reject invalid or out-of-range dates
  });
}
function selectFromCentre(game,home){
 const helper=window.HoopzaroCentreDesktop;
 if(!helper||!helper.complete(home,game?.day)||!helper.upcoming(game,Date.now())||!withinRange(game.day))return false;
 const verified=helper.games(home,game.day).find(g=>String(g.id)===String(game.id)&&
  g.away===game.away&&g.home===game.home&&g.start===game.start&&helper.upcoming(g,Date.now()));
 if(!verified)return false;
 state.chartLine={match:null,away:null,home:null};state.gamePending="";state.playersPending="";state.scenarioPct=0;state.offAwayPct=0;state.offHomePct=0;state.scenarioPending="";state.minuteIndex=-1;state.minuteDelta=0;state.minutePending="";state.minuteUnavailable=null;state.minuteMenuOpen=false;state.minuteQuery="";state.minuteTeam="all";state.playerIndex=-1;state.playerQuery="";state.playerTeam="all";
 state.day=verified.day;state.localDayIntent=true;state.requestedDay="";state.gameId=String(verified.id);
 state.view="results";state.expanded=false;state.fromProps=null;state.chart="match";state.resultTeam="all";
 state.scenarioOuLine=null;state.scenarioOuContext="";
 return true;
}
window.HoopzaroSimulations={init,render,openFromProps,clearBridge,selectFromCentre};
})();
