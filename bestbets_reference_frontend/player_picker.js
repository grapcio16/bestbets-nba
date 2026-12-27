/* Lazy full-NBA player catalog for the Centrum watch panel.
   Loaded only on demand; intentionally never delays public first paint. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const KEY="bestbets.centrum.watchedPlayers.v1";
let catalog=null,api=null,isOpen=false,filter="",nativeWatch="",refreshing=false;
let recentLeaders=[],watchPacket=null,leaderSnapshot=null;
let favorites=[];
try{
 const rows=JSON.parse(localStorage.getItem(KEY)||"[]");
 if(Array.isArray(rows)){
  const seen=new Set();
  favorites=rows.filter(p=>{
   if(!p||!/^\d+$/.test(String(p.id||""))||typeof p.name!=="string"||
      !p.name.trim()||seen.has(String(p.id)))return false;
   seen.add(String(p.id));return true;
  }).slice(0,3).map(p=>({id:String(p.id),name:String(p.name).slice(0,90),team:String(p.team||"").slice(0,4),position:safePosition(p.position)}));
 }
}catch(_){}
const escape=s=>String(s||"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
function safePosition(p){const value=String(p||"").trim().toUpperCase();return /^(PG|SG|SF|PF|C|G|F|G-F|F-G|F-C|C-F)$/.test(value)?value:"";}
// Same verified 2026/27 NBA.com positions as Centrum's initial highlights.
const featuredPositions={"Alperen Sengun|HOU":"C","Karl-Anthony Towns|NYK":"C-F",
 "Davion Mitchell|MIA":"G","Jayson Tatum|BOS":"F-G",
 "Bam Adebayo|MIA":"C-F","Franz Wagner|ORL":"F"};
function positionBadge(p){
 const pos=safePosition(p.position)||featuredPositions[String(p.name||"")+"|"+String(p.team||"")]||"";
 return pos?'<span class="bc-pos-badge bc-watch-position" title="Pozycja zawodnika">'+escape(pos)+'</span>':"";
}
function teamBadge(code){
 return '<span class="bc-free-team">'+window.HoopzaroTeamLogo.render(code,"micro")+
  '<strong>'+escape(code||"NBA")+'</strong></span>';
}
function avatar(p,cls){
 const abbrev=String(p.name||"").trim().split(/\s+/).slice(0,2).map(s=>s[0]||"").join("").toUpperCase();
 const id=String(p.id||"");
 return '<span class="bc-player-circle bc-free-avatar '+cls+
  (cls==="bc-watch-avatar"||cls==="bc-catalog-avatar"?' bc-identity-avatar':'')+
  '" data-hoop-player="'+escape(p.name)+'" data-hoop-team="'+escape(p.team||'')+
  '" data-hoop-id="'+(/^\d{1,20}$/.test(id)?escape(id):'')+'"><span>'+escape(abbrev)+'</span></span>';
}
function save(){try{localStorage.setItem(KEY,JSON.stringify(favorites));}catch(_){}}
function watchStar(p){
 const id=String(p.id||""),chosen=favorites.some(item=>item.id===id),valid=/^\d{1,20}$/.test(id);
 const label=(chosen?"Usuń ":"Dodaj ")+String(p.name||"zawodnika")+(chosen?" z obserwowanych":" do obserwowanych");
 return '<button type="button" class="bc-watch-star'+(chosen?' is-favorite':'')+
  '" data-bb-watch-id="'+escape(id)+'" data-bb-watch-name="'+escape(p.name)+
  '" data-bb-watch-team="'+escape(p.team||'')+'" data-bb-watch-position="'+escape(safePosition(p.position))+
  '" aria-label="'+escape(label)+'" aria-pressed="'+String(chosen)+'" title="'+escape(label)+'"'+
  (valid?'':' disabled')+'>'+(chosen?'★':'☆')+'</button>';
}
function watchRow(button,p){return '<div class="bc-watch-row">'+button+watchStar(p)+'</div>';}
function watch(){
 const node=$("bestbets-centre")?.querySelector(".bc-watch");
 if(!node)return;
 const selected=new Set(favorites.map(p=>p.name.toLocaleLowerCase("pl-PL")));
 const rows=favorites.map(p=>watchRow(
  '<button type="button" data-centre-nav="props" title="Otwórz Player Props i wybierz linię">'+
  avatar(p,"bc-watch-avatar")+'<span class="bc-watch-name">'+escape(p.name)+'</span>'+
  positionBadge(p)+teamBadge(p.team)+'<span class="bc-watch-chevron">›</span></button>',p));
 const rest=document.createElement("div");
 rest.innerHTML=nativeWatch;
 for(const b of rest.querySelectorAll("button[data-centre-query]")){
  if(rows.length>=3)break;
  const avatarNode=b.querySelector("[data-hoop-player]");
  const name=avatarNode?.dataset.hoopPlayer||"";
  if(!name||selected.has(name.toLocaleLowerCase("pl-PL")))continue;
  rows.push(watchRow(b.outerHTML,{id:avatarNode?.dataset.hoopId||"",name,
    team:b.querySelector(".bc-free-team strong")?.textContent||"",
    position:b.querySelector(".bc-watch-position")?.textContent||""}));
 }
 node.innerHTML=rows.length?rows.join(""):'<div class="bc-muted">Brak dostępnych występów. Możesz wybrać zawodników z katalogu NBA.</div>';
 // Present a complete verified appearance separately from a leader's single metric.
 for(const button of node.querySelectorAll(".bc-watch-row>button:not(.bc-watch-star)")){
  const player=button.querySelector("[data-hoop-player]"),pid=String(player?.dataset.hoopId||"");
  const result=pid?recentLeaders.find(p=>String(p.athlete_id||"")===pid&&
    ["PTS","REB","AST","3PM"].includes(p.market)&&typeof p.value==="number"&&Number.isFinite(p.value)&&p.value>=0&&/^\d{4}-\d{2}-\d{2}$/.test(p.date||"")):null;
  const detail=document.createElement("span");detail.className="bc-desktop-only bc-desktop-last";
  const identity=document.createElement("span");identity.className="bc-watch-identity";
  for(const item of button.querySelectorAll(".bc-free-team, .bc-watch-position"))identity.appendChild(item);
  button.querySelector(".bc-watch-name")?.after(identity);
  const last=watchPacket?.rows?.[pid]||window.HoopzaroCentreDesktop?.verifiedWatchLine?.(result,leaderSnapshot,window.HoopzaroTeamLogo.teamKey);
  const valid=last&&/^\d{4}-\d{2}-\d{2}$/.test(last.date||"")&&[last.pts,last.reb,last.ast].every(v=>Number.isInteger(v)&&v>=0);
  if(valid||result){
   const metrics=valid?[["PTS",last.pts],["REB",last.reb],["AST",last.ast]]:[[result.market,result.value]];
   const date=window.HoopzaroCentreDesktop.displayDate(valid?last.local_date||last.date:result.date,window.HoopzaroLocale.language);
   const qualifier=valid&&last.stale?" · opóźnione":valid&&last.partial?" · próba częściowa":"";
   const summary=(valid?"Ostatni potw.: ":"Potw. występ: ")+date+qualifier;
   detail.title=summary;
   detail.innerHTML='<span class="bc-watch-metrics">'+metrics.map(([label,value])=>
    '<span><b>'+value+'</b><small>'+label+'</small></span>').join("")+'</span>'+
    '<span class="bc-watch-date">'+escape(date+qualifier)+'</span>';
  }else{
   detail.textContent="Brak potw. występu";
  }
  button.appendChild(detail);
 }
 // Keep the free watch avatars as consistent HOOPZARO identity badges;
 // the original mixed-context Commons photos are not used in this panel.
}
function options(){
 const node=$("bc-players-picker"),toggle=$("bc-players-toggle");
 if(!node||!toggle)return;
 toggle.setAttribute("aria-expanded",String(isOpen));
 if(!isOpen){node.hidden=true;return;}
 node.hidden=false;
 const people=Array.isArray(catalog?.players)?catalog.players:[];
 const meta=catalog?.coverage||{};
 const chosen=new Set(favorites.map(p=>p.id));
 const needle=filter.trim().toLocaleLowerCase("pl-PL");
 const matches=people.filter(p=>(String(p.name||"")+" "+String(p.team||"")).toLocaleLowerCase("pl-PL").includes(needle));
 matches.sort((a,b)=>Number(chosen.has(String(b.id)))-Number(chosen.has(String(a.id)))||
  String(a.name).localeCompare(String(b.name),"pl"));
 const missing=[...(meta.missing_teams||[]),...(meta.sparse_teams||[]),...(meta.stale_teams||[])];
 const error=missing.length
  ?'<p class="bc-catalog-note">Składy wymagające ponownego sprawdzenia (brakujące, niepełne lub starsze): '+escape([...new Set(missing)].join(", "))+'</p>'
  :'';
 const rows=matches.map(p=>{
  const id=String(p.id),on=chosen.has(id);
  return '<div class="bc-catalog-athlete'+(on?' active':'')+'">'+
   avatar(p,"bc-catalog-avatar")+
   '<span class="bc-catalog-identity"><strong>'+escape(p.name)+'</strong><small>'+teamBadge(p.team)+positionBadge(p)+'</small></span>'+
   '<button type="button" data-bb-watch-id="'+escape(id)+'" class="bc-form-star'+(on?' is-favorite':'')+
   '" title="'+(on?'Usuń z obserwowanych':'Dodaj do obserwowanych')+
   '" aria-pressed="'+String(on)+'">'+(on?'★':'☆')+'</button></div>';
 }).join("");
 const info=!catalog?'Pobieranie pełnej listy NBA z ESPN…':
  catalog.error?escape(catalog.error):
  !people.length?'ESPN nie zwrócił katalogu zawodników.':
  !matches.length?'Brak pasujących nazwisk.':'';
 const oldScroll=node.querySelector(".bc-catalog-list")?.scrollTop||0;
 const stamp=meta.fetched_at?new Date(meta.fetched_at):null;
 const stampLabel=stamp&&Number.isFinite(stamp.getTime())?
  ' · aktualizacja '+new Intl.DateTimeFormat("pl-PL",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"}).format(stamp):"";
 node.innerHTML=
  '<div class="bc-catalog-head"><b>Aktualne składy NBA</b><div class="bc-catalog-actions"><span>'+favorites.length+'/3</span>'+
  '<button type="button" class="bc-catalog-refresh" data-bb-catalog-refresh '+(refreshing?'disabled ':'')+
  'aria-label="Odśwież składy wszystkich 30 drużyn">'+(refreshing?'Ładowanie…':'⟳ Odśwież')+'</button></div></div>'+
  '<div class="bc-catalog-meta">'+people.length+' graczy · '+(meta.teams_loaded||0)+'/30 drużyn'+stampLabel+'</div>'+error+
  '<input id="bc-players-search" autocomplete="off" type="search" maxlength="70"'+
  ' placeholder="Znajdź zawodnika lub drużynę…" value="'+escape(filter)+'" aria-label="Wyszukaj gracza">'+
  '<div class="bc-catalog-help" id="bc-catalog-help">Kliknij ☆, aby obserwować. '+
  'Wyświetlamy oryginalne awatary HOOPZARO — bez zdjęć wymagających licencji.</div>'+
  '<div class="bc-catalog-list">'+(rows||'<div class="bc-muted">'+info+'</div>')+'</div>';
 const list=node.querySelector(".bc-catalog-list");
 if(list)list.scrollTop=oldScroll;
}
function toggleFavorite(id,button,verifiedTarget){
 const fromVisible=button?.closest(".bc-watch-row")?{
  id,name:button.dataset.bbWatchName,team:button.dataset.bbWatchTeam,
  position:button.dataset.bbWatchPosition}:null;
 const target=(catalog?.players||[]).find(p=>String(p.id)===id)||fromVisible||verifiedTarget;
 if(!target)return false;
 if(favorites.some(p=>p.id===id))favorites=favorites.filter(p=>p.id!==id);
 else if(favorites.length>=3){
  const msg=$("bc-catalog-help");if(msg){msg.textContent="Maksymalnie 3 obserwowani. Najpierw odznacz jednego.";msg.classList.add("bc-form-limit");}
  return false;
 }else favorites.push({id:String(target.id),name:target.name,team:target.team,position:safePosition(target.position)});
 save();watch();options();api?.loadWatch?.();
 window.dispatchEvent(new CustomEvent("hoopzaro:watched-players"));
 return true;
}
function install(){
 const centre=$("bestbets-centre");
 if(!centre||centre.dataset.playerPickerReady)return;
 centre.dataset.playerPickerReady="1";
 centre.addEventListener("click",ev=>{
  const button=ev.target.closest("button");
  if(!button)return;
  if(button.matches("[data-centre-players-toggle]")){
   isOpen=!isOpen;
   options();
   if(isOpen&&!catalog&&api?.loadPlayers)api.loadPlayers();
   return;
  }
  if(button.matches("[data-bb-catalog-refresh]")){
   ev.stopPropagation();
   if(refreshing||!api?.refreshPlayers)return;
   refreshing=true;options();api.refreshPlayers();return;
  }
  const id=button.getAttribute("data-bb-watch-id");
  if(id!==null){ev.stopPropagation();toggleFavorite(id,button);}
 });
 centre.addEventListener("input",ev=>{
  if(ev.target.id!=="bc-players-search")return;
  filter=ev.target.value.slice(0,70);
  const cursor=ev.target.selectionStart;
  options();
  const input=$("bc-players-search");
  if(input){input.focus();input.setSelectionRange(cursor,cursor);}
 });
 document.addEventListener("click",ev=>{
  if(isOpen&&!ev.target.closest("#bestbets-centre .bc-player-panel")){
   isOpen=false;options();
  }
 });
 document.addEventListener("keydown",ev=>{
  if(ev.key==="Escape"&&isOpen){isOpen=false;options();$("bc-players-toggle")?.focus();}
 });
}
if(!window.BestBetsCentre)return;
const originalInit=window.BestBetsCentre.init,originalRender=window.BestBetsCentre.render;
let lastCatalogSignature=null;
window.BestBetsCentre.init=function(ctx){api=ctx;originalInit(ctx);install();};
window.BestBetsCentre.watchedPlayers=()=>favorites.map(player=>({...player}));
window.BestBetsCentre.toggleWatchedPlayer=player=>{
 const id=String(player?.id||"");
 return /^\d{1,20}$/.test(id)&&!!player.name&&toggleFavorite(id,null,player);
};
window.BestBetsCentre.watchTargets=()=>[...new Set(Array.from(document.querySelectorAll(".bc-watch [data-hoop-id]"),node=>String(node.dataset.hoopId||"")).filter(id=>/^\d{1,12}$/.test(id)))].slice(0,3).sort();
window.BestBetsCentre.updateWatchResults=packet=>{
 if(JSON.stringify(packet||null)===JSON.stringify(watchPacket||null))return;
 watchPacket=packet||null;watch();
};
window.BestBetsCentre.render=function(data,players,freeDetails){
 const catalogSignature=JSON.stringify([players||null,window.HoopzaroTeamLogo.version()]);
 const catalogChanged=catalogSignature!==lastCatalogSignature;
 lastCatalogSignature=catalogSignature;
 const homeChanged=originalRender(data,freeDetails);
 const linesChanged=JSON.stringify(leaderSnapshot?.free_leader_lines)!==JSON.stringify(data?.free_leader_lines);
 leaderSnapshot=data;
 if(data&&homeChanged){
  recentLeaders=Array.isArray(data.players)?data.players:[];
 }
 if(catalogChanged&&players&&typeof players==="object"){
  catalog=players;refreshing=false;
  const known=new Map((Array.isArray(players.players)?players.players:[]).map(p=>[String(p.id),p]));
  let changed=false;
  favorites=favorites.map(p=>{
   const fresh=known.get(p.id);
   if(!fresh)return p;
   const position=safePosition(fresh.position);
   if(fresh.name===p.name&&fresh.team===p.team&&position===p.position)return p;
   changed=true;return {id:p.id,name:fresh.name,team:fresh.team,position};
  });
  if(changed)save();
 }
 const watchBox=$("bestbets-centre")?.querySelector(".bc-watch");
 // Without this guard, a harmless iframe re-render replaces the native
 // watch fallback with our already-enhanced rows, and destroys the search
 // field while the user types in the player picker.
 if(watchBox&&homeChanged){nativeWatch=watchBox.innerHTML;watch();}
 else if(watchBox&&linesChanged)watch();
 if(homeChanged||catalogChanged)options();
};
})();
