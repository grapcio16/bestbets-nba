/* HOOPZARO historical player directory: no fake numbers and no forecasts. */
(function(global){
"use strict";
const $=id=>document.getElementById(id);
const PAGE_SIZE=7;
const REQUEST_TIMEOUT_MS=60000;
const REQUEST_ATTEMPTS=2;
let callbacks={},catalog=null,averages=null,role="guest",page=0,query="",team="",position="";
let selectedKey="",propsSelection=null,historyRequest=null,catalogRequest=null,catalogAttempts=0;
let spotlight=null,spotlightSequence=0;
const historyAttempts=new Map();
const METRICS=[
  ["PTS","pts","PTS"], ["PRA","pra","PRA"], ["REB","reb","REB"], ["AST","ast","AST"],
  ["MIN","min","MIN"], ["3PM","three_pm","FG3M"], ["3PA","three_pa","FG3A"]
];
const norm=name=>String(name||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"")
  .toLowerCase().replace(/[^a-z0-9]/g,"");
const entitled=()=>role==="premium"||role==="admin";
const isPlayerId=value=>/^\d{1,12}$/.test(String(value||""));
const safeNumber=(value,percent)=>{
  if(typeof value!=="number"||!Number.isFinite(value))return "—";
  return value.toFixed(1).replace(".",",")+(percent?"%":"");
};
function setOptions(players){
  const select=$("hzp-team"),existing=select.value;
  const values=Array.from(new Set(players.map(p=>String(p.team||"").trim()).filter(Boolean))).sort();
  const signature=values.join("|");
  if(select.dataset.signature===signature)return;
  select.dataset.signature=signature;
  select.replaceChildren(new Option("Wszystkie",""));
  values.forEach(value=>select.append(new Option(value,value)));
  select.value=values.includes(existing)?existing:"";
  team=select.value;
}
function make(tag,cls,text){
  const el=document.createElement(tag);if(cls)el.className=cls;
  if(text!==undefined)el.textContent=String(text);return el;
}
function filteredPlayers(){
  const players=Array.isArray(catalog?.players)?catalog.players:[];
  const found=players.filter(p=>(!query||norm(p.name).includes(norm(query)))&&
    (!team||p.team===team)&&(!position||String(p.position||"").split("-").includes(position)));
  // Featured players are only a visual default ordering, never fabricated.
  const featured=["jaysontatum","stephencurry","nikolajokic","lukadoncic",
                  "shaigilgeousalexander","anthonyedwards"];
  return found.sort((a,b)=>{
    const i=featured.indexOf(norm(a.name)),j=featured.indexOf(norm(b.name));
    if(i!==j)return (i<0?999:i)-(j<0?999:j);
    return String(a.name).localeCompare(String(b.name),"pl");
  });
}
const keyFor=player=>String(player.id||"")||norm(player.name)+"@"+String(player.team||"");
function showMobileSpotlight(key){
  if(!$("app-shell").classList.contains("hz-player-tools-mobile")||spotlight)return;
  const rowList=$("hzp-table-rows");
  const entry=Date.now()+":"+(++spotlightSequence);
  spotlight={key,entry,scrollY:global.scrollY,rowsTop:rowList.scrollTop};
  try{
    global.history.pushState({...global.history.state,hoopzaroSpotlight:entry},"");
  }catch(error){
    if(error.name!=="SecurityError")throw error;
  }
  $("hzp-players-pane").setAttribute("data-hzp-detail","");
  global.scrollTo(0,0);
  $("hzp-back").focus({preventScroll:true});
}
function hideMobileSpotlight(restoreList){
  if(!spotlight)return;
  const previous=spotlight;
  spotlight=null;
  closePropsDialog();
  const pane=$("hzp-players-pane");
  pane.removeAttribute("data-hzp-detail");
  if(restoreList)global.requestAnimationFrame(()=>{
    if(spotlight||pane.hidden||!entitled())return;
    const rows=$("hzp-table-rows");
    const row=Array.from(rows.children).find(button=>button.dataset.playerKey===previous.key);
    (row||$("hzp-search")).focus({preventScroll:true});
    rows.scrollTop=previous.rowsTop;
    global.scrollTo(0,previous.scrollY);
  });
}
function hasSpotlightEntry(){
  return spotlight&&global.history.state?.hoopzaroSpotlight===spotlight.entry;
}
function historyTimedOut(id){
  return (historyAttempts.get(id)||0)>=REQUEST_ATTEMPTS&&!historyRequest?.ids.includes(id);
}
function avatarFor(player,spotlight=false){
  const initials=String(player.name||"").trim().split(/\s+/).filter(Boolean)
    .slice(0,2).map(part=>part[0]).join("").toUpperCase();
  const avatar=make("span","hzp-player-avatar"+(spotlight?" hzp-spotlight-avatar":""));
  avatar.setAttribute("aria-hidden","true");
  avatar.append(make("span","hzp-avatar-fallback",initials));
  return avatar;
}
function dataFor(player){
  const id=String(player.id||"");
  // The ESPN ID is the authority for identity. Names can collide and a
  // player's roster team can differ from the team in historical game logs.
  const data=averages?.id_rows?.[id];
  const reportedGames=Number(data?.games);
  const gameCount=Number.isInteger(reportedGames)&&reportedGames>0?reportedGames:0;
  const unavailable=(averages?.unavailable_ids||[]).includes(id)||historyTimedOut(id);
  const waiting=entitled()&&isPlayerId(id)&&!data&&!unavailable&&!((averages?.attempted_ids||[]).includes(id));
  return {data,id,gameCount,waiting,unavailable};
}
const countFor=(info,field)=>info.data?.[field+"_games"];

function sampleDescription(data){
  const source=String(data?.sample_source||"");
  if(/dane testowe/i.test(source))return "dane testowe";
  if(source.includes("ostatnie potwierdzone boxscore drużyny"))return "ostatnie potwierdzone mecze drużyny";
  return "";
}
function statFor(info,field,percent=false){
  const {data,gameCount,waiting,unavailable}=info;
  const description=sampleDescription(data);
  if(waiting)return {text:"…",status:"is-loading",title:"Pobieranie zweryfikowanej historii zawodnika…"};
  const value=field==="games"?gameCount:data?.[field];
  const valid=field==="games"?gameCount>0:typeof value==="number"&&Number.isFinite(value);
  if(!valid){
    let title="Brak zweryfikowanych występów";
    if(unavailable)title="Nie udało się pobrać potwierdzonej historii. Spróbuj odświeżyć.";
    else if(gameCount>0)title="Brak tej statystyki · potwierdzone występy: 0/"+gameCount+
      (description?" · "+description:"");
    return {text:"—",status:"is-missing",title};
  }
  const sample=countFor(info,field);
  const count=Number.isFinite(sample)?sample:gameCount;
  return {text:field==="games"?String(gameCount):safeNumber(value,percent),status:"",title:
    "Potwierdzone występy: "+count+"/"+gameCount+
    (field!=="games"&&Number.isFinite(sample)&&count<gameCount?" · część meczów bez tej statystyki":"")+
    (data?.partial?" · historia może być niepełna":"")+
    (data?.last_game?" · ostatni: "+data.last_game:"")+
    (description?" · "+description:"")};
}
function playerRow(player,active){
  const row=make("button","hzp-player-row"+(active?" is-active":""));row.type="button";
  row.dataset.playerKey=keyFor(player);
  row.setAttribute("aria-pressed",String(active));
  row.setAttribute("aria-label","Pokaż profil zawodnika: "+player.name);
  const name=make("span","hzp-player-name");
  name.append(avatarFor(player));
  const identity=make("span","hzp-player-identity");
  identity.title=player.name;
  identity.append(make("strong","",player.name),make("small","",player.position||"—"));
  name.append(identity);row.append(name);
  row.append(make("span","hzp-player-position",player.position||"—"));
  const teamCell=make("span","hzp-player-team");teamCell.append(make("span","hzp-team-tag",player.team||"—"));
  row.append(teamCell);
  const info=dataFor(player),games=statFor(info,"games");
  const gpCell=make("span","hzp-games "+games.status,games.text);
  gpCell.title=games.title;
  row.append(gpCell);
  const pts=statFor(info,"pts");
  const ptsCell=make("span","hzp-stat hzp-stat-primary "+pts.status,pts.text);
  ptsCell.title=pts.title;row.append(ptsCell);
  const minutes=statFor(info,"min"),minuteCell=make("span","hzp-stat "+minutes.status,minutes.text);
  minuteCell.title=minutes.title;
  const extra=make("span","hzp-row-extra");
  for(const [label,field] of [["REB","reb"],["AST","ast"]]){
    const stat=statFor(info,field),line=make("span","hzp-extra-line");
    line.append(make("span","",label));
    const value=make("strong",stat.status,stat.text);value.title=stat.title;
    line.append(value);extra.append(line);
  }
  row.append(extra,minuteCell);
  row.addEventListener("click",()=>{
    selectedKey=keyFor(player);
    $("hzp-table-rows").querySelectorAll(".hzp-player-row").forEach(button=>{
      const selected=button.dataset.playerKey===selectedKey;
      button.classList.toggle("is-active",selected);
      button.setAttribute("aria-pressed",String(selected));
    });
    renderSpotlight(player,"");
    showMobileSpotlight(selectedKey);
  });
  return row;
}
function statTile(player, info, [label, field, market], main=false){
  const stat=statFor(info,field);
  const tile=make("button",main?"hzp-spotlight-points":"hzp-spotlight-metric");
  tile.type="button";
  tile.dataset.hzpMarket=market;
  tile.setAttribute("aria-haspopup","dialog");
  tile.setAttribute("aria-label",label+": "+stat.text+" · Przejdź do Player Props");
  tile.setAttribute("aria-description",stat.title);
  const value=make("strong",stat.status,stat.text);
  tile.title=stat.title;
  if(main)tile.append(value,make("span","","PTS / MECZ"));
  else tile.append(make("span","",label),value);
  tile.addEventListener("click",()=>{
    if(!entitled()||!isPlayerId(player.id))return;
    const dialog=$("hzp-props-dialog");
    propsSelection={id:String(player.id),name:player.name,market,trigger:tile};
    $("hzp-props-selection").textContent=player.name+" · "+label;
    dialog.returnValue="";
    dialog.showModal();
  });
  return tile;
}
function renderSpotlight(player,note){
  const target=$("hzp-spotlight-body");
  const active=document.activeElement;
  const focusedMarket=target.contains(active)?active.dataset.hzpMarket:null;
  target.replaceChildren();
  if(player)target.dataset.playerKey=keyFor(player);
  else delete target.dataset.playerKey;
  if(!player){
    target.append(make("div","hzp-empty",note));
    return;
  }
  const info=dataFor(player);
  const hero=make("div","hzp-spotlight-hero");
  hero.append(avatarFor(player,true));
  const copy=make("div","hzp-spotlight-identity");
  copy.append(make("h2","",player.name));
  copy.append(make("p","",(player.team||"—")+" · "+(player.position||"—")));
  hero.append(copy);target.append(hero);
  const metrics=make("div","hzp-spotlight-metrics");
  metrics.append(statTile(player,info,METRICS[0],true));
  const secondary=make("div","hzp-spotlight-secondary");
  METRICS.slice(1).forEach(metric=>secondary.append(statTile(player,info,metric)));
  metrics.append(secondary);target.append(metrics);
  const bottom=make("div","hzp-spotlight-bottom");
  const accuracy=make("div","hzp-spotlight-accuracy");
  const accuracyHead=make("div","hzp-spotlight-accuracy-head");
  accuracyHead.append(make("span","","SKUTECZNOŚĆ ZA 3"));
  const pct=statFor(info,"three_pct",true);
  const pctValue=make("strong",pct.status,pct.text);pctValue.title=pct.title;
  accuracyHead.append(pctValue);accuracy.append(accuracyHead);
  const track=make("div","hzp-spotlight-meter");
  const fill=make("span");
  const percentage=info.data?.three_pct;
  fill.style.width=Number.isFinite(percentage)?Math.max(0,Math.min(100,percentage))+"%":"0%";
  track.append(fill);accuracy.append(track);bottom.append(accuracy);
  const gp=statFor(info,"games"),games=make("div","hzp-spotlight-games");
  const gpValue=make("strong",gp.status,gp.text);gpValue.title=gp.title;
  games.append(gpValue,make("span","","ROZEGRANYCH\nMECZÓW"));bottom.append(games);
  target.append(bottom);
  const foot=make("div","hzp-spotlight-note");
  foot.append(make("span","hzp-note-icon","ⓘ"));
  const sampleSource=sampleDescription(info.data);
  const historyStatus=info.waiting?"Pobieranie potwierdzonej historii zawodnika…":info.unavailable&&!info.data?
    "Historia zawodnika jest chwilowo niedostępna. Wróć do listy i wybierz Odśwież.":
    !info.gameCount?"Brak potwierdzonych występów zawodnika.":"";
  foot.append(make("span","",note||historyStatus||[
    "Średnie z potwierdzonych występów", sampleSource,
    info.data?.partial?"dostępna próbka sezonu":""
  ].filter(Boolean).join(" · ")));
  target.append(foot);
  if(focusedMarket)metrics.querySelector('[data-hzp-market="'+focusedMarket+'"]')?.focus({preventScroll:true});
}
function clearHistoryRequest(){
  clearTimeout(historyRequest?.timer);
  historyRequest=null;
}
function clearCatalogRequest(){
  clearTimeout(catalogRequest?.timer);
  catalogRequest=null;
  catalogAttempts=0;
}
function resetHistoryRequests(){
  clearHistoryRequest();
  historyAttempts.clear();
}
function resetRequests(){
  clearCatalogRequest();
  resetHistoryRequests();
}
function requestCatalog(force){
  if(!entitled()||catalogRequest||typeof callbacks.requestCatalog!=="function")return;
  catalogAttempts++;
  catalogRequest={revision:catalog?.revision,timer:setTimeout(()=>{
    catalogRequest=null;
    if($("hzp-players-pane").hidden)return;
    if(catalogAttempts<REQUEST_ATTEMPTS)requestCatalog(force);
    else render(catalog,averages,role);
  },REQUEST_TIMEOUT_MS)};
  callbacks.requestCatalog(force);
}
function requestHistory(visible){
  const done=new Set(averages?.attempted_ids||[]);
  if(historyRequest?.ids.every(id=>done.has(id)))clearHistoryRequest();
  if(historyRequest||!catalog||typeof callbacks.requestAverages!=="function")return;
  const ids=visible.map(p=>String(p.id||"")).filter(id=>
    isPlayerId(id)&&!done.has(id)&&!historyTimedOut(id));
  if(!ids.length)return;
  ids.forEach(id=>historyAttempts.set(id,(historyAttempts.get(id)||0)+1));
  historyRequest={ids,timer:setTimeout(()=>{
    historyRequest=null;
    if(!$("hzp-players-pane").hidden)render(catalog,averages,role);
  },REQUEST_TIMEOUT_MS)};
  callbacks.requestAverages(ids);
}
function render(nextCatalog,nextAverages,nextRole){
  role=String(nextRole||"guest");
  if(!entitled()){clear();return;}
  catalog=nextCatalog&&typeof nextCatalog==="object"?nextCatalog:null;
  averages=nextAverages&&typeof nextAverages==="object"?nextAverages:null;
  const players=Array.isArray(catalog?.players)?catalog.players:[];
  setOptions(players);
  const matches=filteredPlayers(),limit=matches.length;
  const totalPages=Math.max(1,Math.ceil(limit/PAGE_SIZE));page=Math.min(page,totalPages-1);
  const visible=matches.slice(page*PAGE_SIZE,Math.min((page+1)*PAGE_SIZE,limit));
  if(catalogRequest&&catalog&&catalog.revision!==catalogRequest.revision)clearCatalogRequest();
  if(!catalog&&catalogAttempts<REQUEST_ATTEMPTS)requestCatalog(false);
  if(!catalogRequest)requestHistory(visible);
  const selected=visible.find(p=>keyFor(p)===selectedKey);
  const chosen=selected||(spotlight?null:visible[0]);
  if(!spotlight)selectedKey=chosen?keyFor(chosen):"";
  const catalogTimedOut=!catalogRequest&&catalogAttempts>=REQUEST_ATTEMPTS;
  const rosterStatus=catalogTimedOut?"Nie udało się pobrać składów. Wybierz Odśwież.":"Pobieranie aktualnych składów…";
  const catalogError=catalog?.error?"Lista zawodników jest chwilowo niedostępna. Wybierz Odśwież.":"";
  renderSpotlight(chosen,!catalog?rosterStatus:
    catalogError||(!chosen?(spotlight?"Profil zawodnika jest niedostępny.":"Brak zawodników dla wybranych filtrów."):""));
  const rows=$("hzp-table-rows"),scroll=rows.scrollTop;
  const active=document.activeElement;
  const focusedPlayer=rows.contains(active)?active.dataset.playerKey:null;
  rows.replaceChildren();
  if(!catalog){rows.append(make("div","hzp-empty",rosterStatus));}
  else if(catalog.error||!players.length){
    rows.append(make("div","hzp-empty",catalogError||"Brak potwierdzonych składów. Spróbuj odświeżyć."));
  }else if(!matches.length){rows.append(make("div","hzp-empty","Nie znaleziono zawodnika dla wybranych filtrów."));}
  else{
    visible.forEach(p=>rows.append(playerRow(p,keyFor(p)===selectedKey)));
  }
  rows.scrollTop=scroll;
  if(focusedPlayer)Array.from(rows.children).find(row=>row.dataset.playerKey===focusedPlayer)?.focus({preventScroll:true});
  $("hzp-page").textContent=(page+1)+" / "+totalPages;
  $("hzp-prev").disabled=page===0;$("hzp-next").disabled=page+1>=totalPages;
  $("hzp-table-count").textContent=!catalog?(catalogTimedOut?"Lista niedostępna":"Trwa pobieranie…"):
    "Wyświetlono "+visible.length+" z "+matches.length+" zawodników";
  const source=$("hzp-source");
  const loaded=visible.filter(p=>dataFor(p).data).length;
  const failed=visible.filter(p=>{const info=dataFor(p);return !info.data&&info.unavailable}).length;
  source.textContent="Potwierdzone dane · sezon 2026/27 · "+loaded+"/"+visible.length+" historii na tej stronie"+
    (failed?" · "+failed+" chwilowo niedostępnych (Odśwież)":"")+
    (catalog&&catalogTimedOut?" · odświeżanie składu nie powiodło się":"")+
    " · średnie z potwierdzonych występów · najedź na statystykę, aby sprawdzić próbkę";
}
function closePropsDialog(){
  propsSelection=null;
  const dialog=$("hzp-props-dialog");
  if(dialog.open)dialog.close();
}
function dismiss(){
  const hasEntry=hasSpotlightEntry();
  if(!spotlight)closePropsDialog();
  hideMobileSpotlight(false);
  if(hasEntry)global.history.back();
  resetRequests();
}
function clear(){
  dismiss();
  catalog=null;averages=null;selectedKey="";page=0;query="";team="";position="";
  $("hzp-search").value="";$("hzp-position").value="";
  setOptions([]);
  $("hzp-table-rows").replaceChildren();
  const target=$("hzp-spotlight-body");
  delete target.dataset.playerKey;
  target.replaceChildren();
}
function init(api){
  callbacks=api||{};
  const dialog=$("hzp-props-dialog");
  dialog.addEventListener("close",()=>{
    const selection=propsSelection;
    propsSelection=null;
    if(!selection)return;
    if(dialog.returnValue==="confirm"&&entitled()){
      callbacks.openProps?.(selection);
      return;
    }
    const target=selection.trigger.isConnected?selection.trigger:
      $("hzp-spotlight-body").querySelector('[data-hzp-market="'+selection.market+'"]');
    target?.focus({preventScroll:true});
  });
  $("hzp-back").addEventListener("click",()=>{
    if(hasSpotlightEntry())global.history.back();
    else hideMobileSpotlight(true);
  });
  global.addEventListener("popstate",()=>{
    if(spotlight&&!hasSpotlightEntry())hideMobileSpotlight(true);
  });
  const resetListScroll=()=>{$("hzp-table-rows").scrollTop=0};
  $("hzp-search").addEventListener("input",e=>{query=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-team").addEventListener("change",e=>{team=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-position").addEventListener("change",e=>{position=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-prev").addEventListener("click",()=>{page=Math.max(0,page-1);resetListScroll();render(catalog,averages,role)});
  $("hzp-next").addEventListener("click",()=>{page++;resetListScroll();render(catalog,averages,role)});
  $("hzp-refresh").addEventListener("click",()=>{
    if(!entitled())return;
    resetRequests();
    requestCatalog(true);
    if(!catalog)render(catalog,averages,role);
  });
  $("hzp-cta").addEventListener("click",()=>callbacks.openProps?.());
}
global.HoopzaroPlayers={init,render,clear,dismiss};
})(window);
