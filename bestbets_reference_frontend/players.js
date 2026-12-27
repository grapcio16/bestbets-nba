/* HOOPZARO historical player directory: no fake numbers and no forecasts. */
(function(global){
"use strict";
const $=id=>document.getElementById(id);
const PAGE_SIZE=8;
let recentResults=null;
let callbacks={},catalog=null,averages=null,role="guest",page=0,query="",team="",position="";
let selectedKey="",lastSelectedPlayer=null,sortKey="",watchedOnly=false,searchPicker;
const fields={games:"GP",pts:"PTS",reb:"REB",ast:"AST",three_pm:"3PM"};
const requestedIds=new Set();
const norm=name=>String(name||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"")
  .toLowerCase().replace(/[^a-z0-9]/g,"");
const entitled=()=>role==="premium"||role==="admin";
const safeNumber=(value,percent)=>{
  if(typeof value!=="number"||!Number.isFinite(value))return "—";
  return value.toFixed(1).replace(".",global.HoopzaroLocale.t(",","."))+(percent?"%":"");
};
function setOptions(players){
  const select=$("hzp-team"),existing=select.value;
  const values=Array.from(new Set(players.map(p=>String(p.team||"").trim()).filter(Boolean))).sort();
  const signature=values.join("|");
  if(select.dataset.signature===signature)return;
  select.dataset.signature=signature;
  select.replaceChildren(new Option("Wszystkie drużyny",""));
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
  const names=query.trim()?global.HoopzaroPropsSearch.matchPlayers(players,query):players;
  const watched=new Set((global.BestBetsCentre?.watchedPlayers()||[]).map(player=>player.id));
  const found=names.filter(p=>(!watchedOnly||watched.has(String(p.id)))&&
    (!team||p.team===team)&&(!position||String(p.position||"").split("-").includes(position)));
  const order=p=>{
    let hash=0;
    for(const char of keyFor(p))hash=Math.imul(hash,131)+char.charCodeAt(0)|0;
    return hash;
  };
  const ranking=p=>{
    const value=dataFor(p).data?.[sortKey];
    return typeof value==="number"&&Number.isFinite(value)?value:-Infinity;
  };
  return found.sort((a,b)=>entitled()&&sortKey?
    (ranking(b)-ranking(a)||keyFor(a).localeCompare(keyFor(b),"en",{numeric:true})):
    (order(a)-order(b)||keyFor(a).localeCompare(keyFor(b))));

}
const keyFor=player=>String(player.id||"")||norm(player.name)+"@"+String(player.team||"");
function avatarFor(player,spotlight=false){
  const initials=String(player.name||"").trim().split(/\s+/).filter(Boolean)
    .slice(0,2).map(part=>part[0]).join("").toUpperCase();
  const avatar=make("span","hzp-player-avatar"+(spotlight?" hzp-spotlight-avatar":""));
  avatar.setAttribute("aria-hidden","true");
  avatar.dataset.hoopPlayer=String(player.name||"");
  avatar.dataset.hoopTeam=String(player.team||"");
  avatar.dataset.team=avatar.dataset.hoopTeam;
  if(/^\d{1,20}$/.test(String(player.id||"")))avatar.dataset.hoopId=String(player.id);
  avatar.append(make("span","hzp-avatar-fallback",initials));
  return avatar;
}
function dataFor(player){
  const id=String(player.id||"");
  // The ESPN ID is the authority for identity. Names can collide and a
  // player's roster team can differ from the team in historical game logs.
  const data=entitled()?(averages?.id_rows?averages.id_rows[id]:averages?.rows?.[norm(player.name)]):null;
  const reportedGames=Number(data?.games);
  const gameCount=Number.isInteger(reportedGames)&&reportedGames>0?reportedGames:0;
  const waiting=entitled()&&!data&&!((averages?.attempted_ids||[]).includes(id));
  const unavailable=(averages?.unavailable_ids||[]).includes(id);
  return {data,id,gameCount,waiting,unavailable};
}
const countFor=(info,field)=>({three_pm:info.data?.three_pm_games,
  three_pa:info.data?.three_pa_games,three_pct:info.data?.three_pct_games})[field];
function statFor(info,field,percent=false){
  const {data,gameCount,waiting,unavailable}=info;
  if(!entitled())return {text:"♢",status:"is-locked",title:"Dostępne w Hoopzaro Premium"};
  if(waiting)return {text:"…",status:"is-loading",title:"Pobieranie zweryfikowanej historii zawodnika…"};
  const value=field==="games"?gameCount:data?.[field];
  const valid=field==="games"?gameCount>0:typeof value==="number"&&Number.isFinite(value);
  if(!valid)return {text:"—",status:"is-missing",title:unavailable?
    "ESPN nie udostępnia teraz potwierdzonej historii. Spróbuj odświeżyć.":"Brak zweryfikowanych występów"};
  const sample=countFor(info,field);
  const count=Number.isFinite(sample)?sample:gameCount;
  return {text:field==="games"?String(gameCount):safeNumber(value,percent),status:"",title:
    "Potwierdzone występy: "+count+"/"+gameCount+
    (field!=="games"&&Number.isFinite(sample)&&count<gameCount?" · część meczów bez danych rzutowych":"")+
    (data?.partial?" · historia może być niepełna":"")+
    (data?.last_game?" · ostatni: "+data.last_game:"")+
    (data?.sample_source?" · "+data.sample_source:"")};
}
function playerRow(player,active){
  const row=make("button","hzp-player-row"+(active?" is-active":""));row.type="button";
  row.dataset.playerKey=keyFor(player);
  row.setAttribute("aria-pressed",String(active));
  row.setAttribute("aria-label","Pokaż profil zawodnika: "+player.name);
  const name=make("span","hzp-player-name");
  name.append(avatarFor(player));
  const identity=make("span","hzp-player-identity");
  identity.append(make("strong","",player.name),make("small","",player.position||"NBA"));
  name.append(identity);row.append(name);
  const teamCell=make("span","hzp-player-team"),tag=make("span","hzp-team-tag");
  tag.innerHTML=global.HoopzaroTeamLogo.render(player.team,"micro");
  tag.append(document.createTextNode(player.team||"NBA"));
  teamCell.append(tag);
  row.append(teamCell);
  const info=dataFor(player),games=statFor(info,"games");
  const gpCell=make("span","hzp-games "+games.status,games.text);
  gpCell.title=games.title;
  gpCell.classList.toggle("is-sorted",entitled()&&sortKey==="games");
  if(!entitled())gpCell.setAttribute("aria-label","Liczba meczów Premium");
  row.append(gpCell);
  const pts=statFor(info,"pts");
  const ptsCell=make("span","hzp-stat hzp-stat-primary "+pts.status,pts.text);
  ptsCell.title=pts.title;ptsCell.classList.toggle("is-sorted",entitled()&&sortKey==="pts");row.append(ptsCell);
  for(const [label,field] of [["REB","reb"],["AST","ast"],["3PM","three_pm"]]){
    const stat=statFor(info,field),cell=make("span","hzp-stat "+stat.status,stat.text);
    cell.setAttribute("aria-label",label+" "+stat.text);
    cell.title=stat.title;cell.classList.toggle("is-sorted",entitled()&&sortKey===field);row.append(cell);
  }
  row.addEventListener("click",()=>{
    selectedKey=keyFor(player);lastSelectedPlayer=player;
    $("hzp-table-rows").querySelectorAll(".hzp-player-row").forEach(button=>{
      const selected=button.dataset.playerKey===selectedKey;
      button.classList.toggle("is-active",selected);
      button.setAttribute("aria-pressed",String(selected));
    });
    renderSpotlight(player,"");
  });
  const entry=make("div","hzp-player-entry");
  entry.append(watchButton(player),row);
  return entry;
}
function watchButton(player){
  const followed=global.BestBetsCentre?.watchedPlayers().some(item=>item.id===String(player.id));
  const button=make("button","hzp-watch-star",followed?"★":"☆");
  button.type="button";button.setAttribute("aria-pressed",String(!!followed));
  button.setAttribute("aria-label",(followed?"Przestań obserwować ":"Obserwuj ")+player.name);
  button.addEventListener("click",()=>{
    if(!global.BestBetsCentre?.toggleWatchedPlayer(player)){
      $("hzp-source").textContent="Lista ma maksymalnie 3 obserwowanych zawodników.";
      $("hzp-info").showPopover();
    }
  });
  return button;
}
function renderSpotlight(player,note){
  const target=$("hzp-spotlight-body");target.replaceChildren();
  const insight=$("hzp-insight-summary");insight.replaceChildren();
  $("hzp-spotlight-props").hidden=!player||!entitled();
  if(!player){target.append(make("div","hzp-empty",note||"Wybierz zawodnika z listy."));return;}
  const info=dataFor(player);
  const hero=make("div","hzp-spotlight-hero");
  const localize=global.HoopzaroLocale.t;
  hero.dataset.team=String(player.team||"");
  hero.append(avatarFor(player,true));
  const copy=make("div","hzp-spotlight-identity");
  copy.append(make("h2","",player.name));
  const meta=make("p","hzp-spotlight-team");
  meta.innerHTML=global.HoopzaroTeamLogo.render(player.team);
  meta.append(document.createTextNode((global.HoopzaroTeams?.fullName?.(player.team)||player.team||"NBA")+" · "+(player.position||"NBA")));
  copy.append(meta,make("p","hzp-season",localize("Sezon","Season")+" 2026/27"));
  hero.append(copy,watchButton(player));target.append(hero);
  const metrics=make("div","hzp-spotlight-metrics");
  const main=make("div","hzp-spotlight-points");
  const pts=statFor(info,"pts");
  const big=make("strong",pts.status,pts.text);big.title=pts.title;
  const unit=localize(" / mecz"," / game");
  main.append(big,make("span","","PTS"+unit));metrics.append(main);
  const secondary=make("div","hzp-spotlight-secondary");
  for(const [label,field] of [["REB","reb"],["AST","ast"],["3PM","three_pm"],["3PA","three_pa"],["MIN","minutes"]]){
    const stat=statFor(info,field),cell=make("div","hzp-spotlight-metric");
    cell.append(make("span","",label+unit));
    const value=make("strong",stat.status,stat.text);value.title=stat.title;
    cell.append(value);secondary.append(cell);
  }
  metrics.append(secondary);target.append(metrics);
  const bottom=make("div","hzp-spotlight-bottom");
  const accuracy=make("div","hzp-spotlight-accuracy");
  const accuracyHead=make("div","hzp-spotlight-accuracy-head");
  accuracyHead.append(make("span","",localize("Skuteczność za 3 punkty","Three-point percentage")));
  const pct=statFor(info,"three_pct",true);
  const pctValue=make("strong",pct.status,pct.text);pctValue.title=pct.title;
  accuracyHead.append(pctValue);accuracy.append(accuracyHead);
  const track=make("div","hzp-spotlight-meter");
  const fill=make("span");
  const percentage=info.data?.three_pct;
  fill.style.width=entitled()&&Number.isFinite(percentage)?Math.max(0,Math.min(100,percentage))+"%":"0%";
  const previous=target.dataset.lastFill;
  target.dataset.lastFill=fill.style.width;
  if(previous&&entitled()&&Number.isFinite(percentage)&&previous!==fill.style.width&&global.matchMedia("(min-width:1500px) and (prefers-reduced-motion:no-preference)").matches)
    fill.animate([{width:previous},{width:fill.style.width}],{duration:210,easing:"ease-out"});
  track.append(fill);accuracy.append(track);bottom.append(accuracy);
  const gp=statFor(info,"games"),games=make("div","hzp-spotlight-games");
  const gpValue=make("strong",gp.status,gp.text);gpValue.title=gp.title;
  games.append(gpValue,make("span","",localize("Rozgrane spotkania","Games played")));bottom.append(games);
  target.append(bottom);
  const t=global.HoopzaroLocale.t;
  if(entitled()){
    insight.append(make("span","hzp-insight-name",player.name));
    for(const [label,stat] of [["PTS",pts],[t("Mecze","Games"),gp],["3P%",pct],["AST",statFor(info,"ast")]]){
      if(stat.status)continue;
      const item=make("span","hzp-insight-metric");
      item.append(make("small","",label),make("strong","",stat.text));
      insight.append(item);
    }
  }
  const last=make("div","hzp-recent");
  const average=statFor(info,"l5_pts");
  const sample=entitled()&&Number.isInteger(info.data?.l5_games)?info.data.l5_games:null;
  last.append(make("span","",t("Śr. punkty","Avg PTS")+(sample?t(" (ostatnie "," (last ")+sample+")":"")),make("strong",average.status,average.text));
  const form=make("div","hzp-team-form");
  form.append(make("span","",t("Forma drużyny","Team form")+" · L5"));
  const outcomes=entitled()&&global.HoopzaroCentreDesktop?.recentForm(recentResults,player.team)?.outcomes;
  const chips=make("div","hzp-outcomes");
  if(outcomes?.length){
    for(const outcome of outcomes.slice(-5))chips.append(make("b",outcome==="W"?"win":"loss",outcome));
  }else chips.textContent="—";
  form.append(chips);
  for(const [cell,symbol] of [[games,"games"],[last,"target"],[form,"comparison-trend"]]){
    const icon=make("i","hzp-summary-icon");
    icon.setAttribute("aria-hidden","true");
    icon.innerHTML='<svg class="hz-ui-icon"><use href="#hz-icon-'+symbol+'"/></svg>';
    cell.prepend(icon);
  }
  target.append(last,form);
  const foot=make("div","hzp-spotlight-note");
  foot.classList.toggle("hzp-source-only",entitled()&&!note);
  foot.append(make("span","hzp-note-icon","ⓘ"));
  foot.append(make("span","",note||(!entitled()?
    "Statystyki tego zawodnika dostępne są w Premium.":
    "Średnie z potwierdzonych występów · nie są prognozą.")));
  target.append(foot);
}
function renderPages(count){
  const host=$("hzp-pages");
  const hadFocus=host.contains(document.activeElement);
  host.replaceChildren();
  const start=Math.max(0,Math.min(page-2,count-5));
  let prev=-1;
  for(const index of new Set([0,...Array.from({length:Math.min(count,5)},(_,i)=>start+i),count-1])){
    if(index-prev>1)host.append(make("span","","…"));
    const button=make("button","",index+1);
    button.type="button";
    button.setAttribute("aria-label",global.HoopzaroLocale.t("Strona ","Page ")+(index+1));
    if(index===page)button.setAttribute("aria-current","page");
    button.addEventListener("click",()=>{
      page=index;$("hzp-table-rows").scrollTop=0;render(catalog,averages,role);
    });
    host.append(button);prev=index;
  }
  if(hadFocus)host.querySelector("[aria-current]")?.focus({preventScroll:true});
}
function render(nextCatalog,nextAverages,nextRole,nextRecent=recentResults){
  recentResults=nextRecent;
  catalog=nextCatalog&&typeof nextCatalog==="object"?nextCatalog:null;
  averages=nextAverages&&typeof nextAverages==="object"?nextAverages:null;
  role=String(nextRole||"guest");
  const players=Array.isArray(catalog?.players)?catalog.players:[];
  setOptions(players);
  searchPicker?.update(catalog);
  $("hzp-sort").disabled=!entitled();
  $("hzp-sort").value=sortKey;
  $("hzp-watched").setAttribute("aria-pressed",String(watchedOnly));
  document.querySelectorAll("[data-hzp-sort]").forEach(button=>{
    const active=entitled()&&button.dataset.hzpSort===sortKey;
    button.classList.toggle("selected",active);
    button.disabled=!entitled();
    button.setAttribute("aria-pressed",String(active));
    button.textContent=fields[button.dataset.hzpSort]+(active?" ↓":"");
  });
  const matches=filteredPlayers(),limit=entitled()?matches.length:Math.min(matches.length,7);
  const totalPages=Math.max(1,Math.ceil(limit/PAGE_SIZE));page=Math.min(page,totalPages-1);
  const visible=matches.slice(page*PAGE_SIZE,Math.min((page+1)*PAGE_SIZE,limit));
  const chosen=visible.find(p=>keyFor(p)===selectedKey)||visible[0]||lastSelectedPlayer;
  if(chosen){selectedKey=keyFor(chosen);lastSelectedPlayer=chosen;}
  $("hzp-list-title").textContent="LISTA ZAWODNIKÓW"+(catalog?" ("+matches.length+")":"");
  renderSpotlight(chosen,
    !catalog?"Trwa pobieranie składów NBA / ESPN. Statystyki pojawią się po weryfikacji.":
    catalog.error?"Nie udało się odświeżyć składów · ostatnio wybrany profil.":
    !matches.length?(chosen?"Brak wyników filtrowania · ostatnio wybrany profil.":"Brak zawodników dla wybranych filtrów."):"");
  const rows=$("hzp-table-rows"),scroll=rows.scrollTop;rows.replaceChildren();
  if(!catalog){rows.append(make("div","hzp-empty","Pobieranie aktualnych składów NBA / ESPN…"));}
  else if(catalog.error||!players.length){
    rows.append(make("div","hzp-empty",catalog.error||"Brak potwierdzonych składów NBA. Spróbuj odświeżyć."));
  }else if(!matches.length){rows.append(make("div","hzp-empty","Nie znaleziono zawodnika dla wybranych filtrów."));}
  else{
    visible.forEach(p=>rows.append(playerRow(p,keyFor(p)===selectedKey)));
    // Original HOOPZARO identity badges are shown instead of unlicensed
    // ESPN/NBA photographs, for both free and premium visitors.
  }
  rows.scrollTop=scroll;
  $("hzp-page").textContent=(page+1)+" / "+totalPages;
  renderPages(totalPages);
  $("hzp-players-pane").classList.toggle("hzp-unlocked",entitled());
  $("hzp-pages").hidden=false;
  $("hzp-prev").disabled=page===0;$("hzp-next").disabled=page+1>=totalPages;
  $("hzp-table-count").textContent=!catalog?"Trwa pobieranie…":
    !entitled()?"Darmowy podgląd · odblokuj statystyki Premium":
    global.HoopzaroLocale.t("Pokazano ","Showing ")+(visible.length?page*PAGE_SIZE+1:0)+"–"+(page*PAGE_SIZE+visible.length)+global.HoopzaroLocale.t(" z "," of ")+matches.length+global.HoopzaroLocale.t(" zawodników"," players");
  const source=$("hzp-source");
  const loaded=visible.filter(p=>dataFor(p).gameCount>0).length;
  const failed=visible.filter(p=>(averages?.unavailable_ids||[]).includes(String(p.id||""))).length;
  const sourceText=global.HoopzaroLocale.t;
  $("hzp-info").previousElementSibling.setAttribute("aria-label",sourceText("Źródło danych","Data source"));
  source.textContent=!entitled()?sourceText("Lista zawodników: ESPN · Statystyki zablokowane w Premium.","Roster: ESPN · Statistics require Premium."):
    sourceText("Źródło: ESPN · sezon 2026/27 · ","Source: ESPN · 2026/27 season · ")+loaded+"/"+visible.length+
    sourceText(" historii na tej stronie"," histories on this page")+
    (sortKey?sourceText(" · Sortowanie wg dostępnych danych: "," · Sorted by available data: ")+matches.filter(p=>Number.isFinite(dataFor(p).data?.[sortKey])).length+"/"+matches.length:"")+
    (failed?" · "+failed+sourceText(" chwilowo niedostępnych (Odśwież)"," temporarily unavailable (Refresh)"):"")+
    sourceText(" · średnie z potwierdzonych występów"," · averages from verified appearances");
  $("hzp-cta-title").textContent=entitled()?"Hoopzaro Insight":"Odblokuj statystyki zawodników";
  if(entitled())$("hzp-cta-title").innerHTML="HOOP<em>ZARO</em> Insight";
  $("hzp-cta-text").textContent=entitled()?global.HoopzaroLocale.t("Zweryfikowana próba zawodnika","Verified player sample"):
    "Średnie PTS, REB, AST, 3PM, 3PA i 3P% dostępne z Hoopzaro Premium.";
  $("hzp-cta").firstChild.textContent=entitled()?"Otwórz Player Props ":"Zobacz Premium ";
  if(entitled()&&catalog&&visible.length&&typeof callbacks.requestAverages==="function"){
    const done=new Set(averages?.attempted_ids||[]);
    const missing=visible.map(p=>String(p.id||"")).filter(id=>
      id&&/^\d+$/.test(id)&&!done.has(id)&&!averages?.id_rows?.[id]&&!requestedIds.has(id));
    if(missing.length){
      missing.forEach(id=>requestedIds.add(id));
      callbacks.requestAverages(missing.slice(0,PAGE_SIZE));
    }
  }
}
function init(api){
  callbacks=api||{};
  const resetListScroll=()=>{$("hzp-table-rows").scrollTop=0};
  const updateSort=key=>{sortKey=Object.hasOwn(fields,key)&&sortKey!==key?key:"";page=0;resetListScroll();render(catalog,averages,role);};
  $("hzp-sort").addEventListener("change",e=>updateSort(e.target.value));
  document.querySelectorAll("[data-hzp-sort]").forEach(button=>button.addEventListener("click",()=>updateSort(button.dataset.hzpSort)));
  $("hzp-watched").addEventListener("click",()=>{watchedOnly=!watchedOnly;page=0;resetListScroll();render(catalog,averages,role);});
  $("hzp-spotlight-props").addEventListener("click",()=>callbacks.openProps?.(lastSelectedPlayer));
  global.addEventListener("hoopzaro:watched-players",()=>{if(!$("hzp-players-pane").hidden)render(catalog,averages,role);});
  searchPicker=global.HoopzaroPropsSearch.createPicker($("hzp-search"),$("hzp-search-options"),player=>{
    $("hzp-search").value=player.name;query=player.name;selectedKey=keyFor(player);page=0;render(catalog,averages,role);
  },()=>{});
  $("hzp-search").addEventListener("input",e=>{query=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-team").addEventListener("change",e=>{team=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-position").addEventListener("change",e=>{position=e.target.value;page=0;resetListScroll();render(catalog,averages,role)});
  $("hzp-prev").addEventListener("click",()=>{page=Math.max(0,page-1);resetListScroll();render(catalog,averages,role)});
  $("hzp-next").addEventListener("click",()=>{page++;resetListScroll();render(catalog,averages,role)});
  $("hzp-refresh").addEventListener("click",()=>callbacks.refresh?.());
  $("hzp-cta").addEventListener("click",()=>entitled()?callbacks.openProps?.(lastSelectedPlayer):callbacks.openPremium?.());
}
global.HoopzaroPlayers={init,render,resetRequests:()=>requestedIds.clear()};
})(window);
