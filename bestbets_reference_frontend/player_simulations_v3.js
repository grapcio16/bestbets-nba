/* HOOPZARO Player Simulations v3 — standalone, model-safe Premium view.
 * A clean implementation with no dependency on legacy .hzm-player-lab-body.
 * Only verified selected-fixture server data reaches this component.
 */
(function(){
"use strict";
const root=document.getElementById("hzv3");
if(!root)return;
const tr=(pl,en)=>window.HoopzaroLocale?.t(pl,en)??pl;
window.HoopzaroLabStatus=player=>{
 const status=player?.availability;
 const labels={Out:"Poza składem",Questionable:"Niepewny",Doubtful:"Mało prawdopodobny","Day-to-day":"Decyzja w dniu meczu",
  Available:"Dostępny",Probable:"Prawdopodobny",Sprzeczne:"Sprzeczne raporty","Inny / niepotwierdzony":"Niepotwierdzony"};
 const risk=!!labels[status]&&!["Available","Probable"].includes(status);
 const short=labels[status]?tr(labels[status],["Sprzeczne","Inny / niepotwierdzony"].includes(status)?"Unconfirmed":status):"";
 return {risk,short,text:short||(status==="Historyczny"?tr("Mecz historyczny","Past game"):tr("Występ niepotwierdzony","Participation unconfirmed"))};
};
const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num=v=>v!==null&&v!==undefined&&v!==""&&Number.isFinite(Number(v))?Number(v):null;
const fmt=v=>num(v)===null?"—":Number(v).toLocaleString(window.HoopzaroLocale?.locale||"pl-PL",{minimumFractionDigits:1,maximumFractionDigits:1});
const int=v=>v!==null&&v!==undefined&&v!==""&&Number.isInteger(Number(v))&&Number(v)>=0?Number(v):null;
const version=id=>id==="research_context_v75"?"V7.5":id==="research_form_v74"?"V7.4":"V7.2";
let active=null,projectionSort="",expanded=false,historyLines=new Map(),fixtureKey="";

function metric(player,key){
 if(!player)return null;
 if(["Out","Doubtful","Questionable","Day-to-day","Sprzeczne","Inny / niepotwierdzony"].includes(player.availability))return null;
 const clean=v=>num(v)!==null&&num(v)>=0?num(v):null;
 const p=clean(player.pts),r=clean(player.reb),a=clean(player.ast);
 return key==="PTS"?p:key==="REB"?r:key==="AST"?a:
   key==="PRA"&&[p,r,a].every(v=>v!==null)?p+r+a:null;
}
function history(player,key){
 if(!Array.isArray(player?.history))return [];
 const k=key.toLowerCase();
 return player.history.filter(row=>row&&/^\d{4}-\d{2}-\d{2}$/.test(String(row.date||""))&&
   num(row[k])!==null&&num(row[k])>=0)
   .slice(-15).map(row=>({date:row.date,value:Number(row[k]),
     opponent:/^[A-Z]{2,3}$/.test(row.opponent||"")?row.opponent:"",
     venue:/^(?:H|A|HOME|AWAY)$/i.test(row.venue||"")?String(row.venue)[0].toUpperCase():""}));
}
function mean(rows,n){
 if(rows.length<n)return null;
 return rows.slice(-n).reduce((a,b)=>a+b.value,0)/n;
}
function teamOf(player){return String(player?.team||"").trim().toUpperCase();}
function initials(name){
 return String(name||"").trim().split(/\s+/).slice(0,2).map(v=>v.charAt(0)).join("").toUpperCase();
}
// Preserve a readable surname instead of trimming both the name AND the
// team abbreviation to a handful of characters in the 390px roster card.
// The complete identity remains in the row title and aria-label.
function rosterName(name){
 const parts=String(name||"").trim().split(/\s+/);
 if(parts.length<2)return parts[0]||"";
 return parts[0].slice(0,1)+". "+parts.slice(1).join(" ");
}
function portrait(player,large){
 const caption=esc(initials(player?.name));
 return '<span class="'+(large?"hzv3-athlete-photo":"hzv3-face")+'" aria-hidden="true">'+
   '<span class="hzv3-avatar-fallback">'+caption+'</span></span>';
}
function fullList(){
 const {players,game,state,premium}=active;
 if(premium?.entitled!==true||!game||!Array.isArray(players?.players))return [];
 // A missing injury feed means conditional projections, NOT an empty paid
 // feature. Exclude only reported OUT and known high-risk athlete statuses.
 const teams=[String(game.away||"").toUpperCase(),String(game.home||"").toUpperCase()];
 const excluded=new Set(["Out","Doubtful","Questionable","Day-to-day",
                          "Sprzeczne","Inny / niepotwierdzony"]);
 const entries=players.players.map((player,index)=>({player,index})).filter(
   ({player})=>player&&teams.includes(teamOf(player))&&
       !excluded.has(player.availability)&&String(player.name||"").trim());
 const team=state.playerTeam==="away"?teams[0]:state.playerTeam==="home"?teams[1]:"";
 const query=String(state.playerQuery||"").trim().toLocaleLowerCase("pl");
 return entries.filter(({player})=>(!team||teamOf(player)===team)&&
   (!query||String(player.name||"").toLocaleLowerCase("pl").includes(query)))
   .sort((a,b)=>projectionSort?
   ((metric(b.player,projectionSort)??-Infinity)-(metric(a.player,projectionSort)??-Infinity)||
    String(a.player.id||a.index).localeCompare(String(b.player.id||b.index),"en",{numeric:true})):a.index-b.index);
}
function selected(entries){
 const s=active.state;
 if(!entries.length){s.playerIndex=-1;return null;}
 if(!entries.some(e=>e.index===s.playerIndex))s.playerIndex=entries[0].index;
 return entries.find(e=>e.index===s.playerIndex)?.player||null;
}
function showList(entries){
 const {state}=active,roster=$("hzv3-roster");
 const scroll=roster.scrollTop;
 if(!entries.length){
   $("hzv3-expand").hidden=true;
   roster.innerHTML='<div class="hzv3-muted">Brak zawodników pasujących do filtra lub zweryfikowanej próbki.</div>';return;
 }
 const conditional=active.game?.state==="scheduled"&&
   active.players?.availability_conditional===true;
 const banner=conditional?
   '<div class="hzv3-availability-banner" role="status">'+
   '⚠ PROGNOZY WARUNKOWE · Statusy występów niepotwierdzone. '+
   'Wartości zakładają, że zawodnik wystąpi. Weryfikuj skład przed meczem.</div>':"";
 const limit=expanded?entries.length:5;
 const toggle=$("hzv3-expand");
 toggle.hidden=entries.length<=5;toggle.setAttribute("aria-expanded",String(expanded));
 toggle.textContent=expanded?"Zwiń listę":"Pokaż wszystkich zawodników ("+entries.length+")";
 roster.innerHTML=banner+entries.slice(0,limit).map(({player,index})=>{
  const team=teamOf(player);
  const vals=["PTS","REB","AST","PRA"].map(m=>
   '<span class="hzv3-player-stat" title="'+m+': '+esc(fmt(metric(player,m)))+'">'+fmt(metric(player,m))+'</span>').join("");
  const selected=index===state.playerIndex;
  return '<button class="hzv3-player" type="button" data-hzv3-pick="'+index+'" aria-pressed="'+selected+
    '" aria-label="'+esc(player.name)+' · '+esc(team)+'" title="'+esc(player.name)+' · '+esc(team)+'">'+portrait(player,false)+
    '<span class="hzv3-player-name"><strong>'+esc(rosterName(player.name))+'</strong><small>'+esc(team)+
      (conditional||player.availability==="Niezweryfikowany"?' · JEŚLI ZAGRA':'')+'</small></span>'+
    vals+'</button>';
 }).join("");
 roster.scrollTop=scroll;
}
function status(player){
 const v=String(player?.availability||"").trim();
 const model=active.model;
 if(v==="Historyczny")return {text:"Mecz zakończony · historyczny wynik",kind:"neutral",icon:"ⓘ"};
 if(active.players?.availability_conditional===true&&active.game?.state==="scheduled")
  return {text:"PROGNOZA WARUNKOWA · zakładamy występ; nie mamy aktualnego potwierdzenia składu",kind:"neutral",icon:"!"};
 if(v==="Niezweryfikowany")return {text:"Prognoza warunkowa · brak potwierdzonego statusu występu",kind:"neutral",icon:"!"};
 if(v==="Out")return {text:"ESPN: OUT — prognoza nieaktywna",kind:"negative",icon:"×"};
 if(v==="Available")return {text:"Raport: Available — zgłoszony jako dostępny, nie gwarancja minut",kind:"positive",icon:"✓"};
 if(v==="Probable")return {text:"Raport: prawdopodobny występ (Probable)",kind:"positive",icon:"✓"};
 if(["Questionable","Doubtful","Day-to-day","Sprzeczne"].includes(v))
  return {text:"ESPN: "+v+" — występ niepewny",kind:"neutral",icon:"!"};
 return {text:"Status ESPN: "+(v||"brak potwierdzenia"),kind:"neutral",icon:"ⓘ"};
}
function drawInspector(player){
 const pane=$("hzv3-inspector"),{model,state}=active;
 const insight=$("hzv3-selected-insight");
 insight.textContent="";
 if(!player){pane.innerHTML='<div class="hzv3-muted">Wybierz zawodnika, aby zobaczyć projekcje i historię ESPN.</div>';return;}
 const badge=status(player),rows=history(player,state.playerMarket),avg=mean(rows,5);
 const minuteRows=history(player,"MIN");
 const verifiedMinutes=mean(minuteRows,5);
 const position=["PG","SG","SF","PF","C","G","F"].includes(player.position)?player.position:"";
 const minutes=model==="research_context_v75"?num(player.minutes):null;
 const projectedMinutes=minutes!==null&&player.availability!=="Out";
 pane.dataset.projectedMinutes=String(projectedMinutes);
 // V7.2/V7.4 have NO predicted minutes; display actual ESPN L5 minutes,
 // clearly labeled as history, rather than a misleading empty projection.
 const minutesLabel=projectedMinutes?fmt(minutes)+" min":
   verifiedMinutes!==null?fmt(verifiedMinutes)+" min":"—";
 const minutesType=projectedMinutes?"Minuty (proj.)":"Minuty (ESPN L5)";
 const minutesSample=projectedMinutes
   ?int(player.minutes_sample)
   :minuteRows.length;
 const metrics=["PTS","REB","AST","PRA","MIN"].map(k=>{
   const value=k==="MIN"?(projectedMinutes?minutes:null):metric(player,k);
   return '<div class="hzv3-metric" data-hzv3-metric="'+k+'" data-active="'+(k===state.playerMarket)+'">'+
     '<small>'+k+'</small><strong>'+fmt(value)+'</strong></div>';
 }).join("");
 const t=window.HoopzaroLocale.t, projection=metric(player,state.playerMarket);
 if(projection!==null){
   const context=[player.name,t("Projekcja","Projection")+" "+fmt(projection)+" "+state.playerMarket];
   if(avg!==null)context.push(t("Średnia ESPN L5","ESPN L5 average")+" "+fmt(avg));
   insight.textContent=context.join(" · ");
 }
 const actions=["PTS","REB","AST","PRA"].map(k=>
   '<button type="button" data-hzv3-props="'+k+'"'+(metric(player,k)===null?' disabled':'')+
   '>Historia '+k+' ›</button>').join("");
 const venue=teamOf(player)===String(active.game?.home).toUpperCase()?"HOME":
   teamOf(player)===String(active.game?.away).toUpperCase()?"AWAY":"";
 pane.innerHTML='<div class="hzv3-athlete-top">'+portrait(player,true)+
   '<div class="hzv3-athlete-info"><span class="hzv3-forecast-label">PLAYER FORECAST <b>'+version(model)+'</b></span>'+
   '<span class="hzv3-athlete-team">'+window.HoopzaroTeamLogo.render(teamOf(player),"micro")+esc(teamOf(player))+(position?' · '+position:'')+'</span>'+
   '<h3 class="hzv3-athlete-name">'+esc(player.name)+'</h3>'+
   (venue?'<span class="hzv3-venue '+venue+'"><svg class="hz-ui-icon" aria-hidden="true"><use href="#hz-icon-'+(venue==="HOME"?"home":"plane")+'"/></svg>'+venue+'</span>':"")+'</div></div>'+
   '<div class="hzv3-metrics">'+metrics+'</div>'+
   '<div class="hzv3-status" data-kind="'+badge.kind+'"><span class="hzv3-status-dot">'+badge.icon+'</span>'+
   '<span>'+esc(badge.text)+'</span></div>'+
   '<div class="hzv3-facts">'+
   '<div class="hzv3-fact" title="'+esc(projectedMinutes?"Minuty prognozowane przez "+version(model)+", próba: "+(minutesSample??"brak"):"Średnie rzeczywiste minuty z ostatnich 5 potwierdzonych meczów ESPN, nie prognoza")+'"><span>◷</span><span>'+minutesType+'</span><strong>'+minutesLabel+'</strong></div>'+
   '<div class="hzv3-fact"><span>⌁</span><span>Forma L5 ('+state.playerMarket+')</span><strong>'+fmt(avg)+'</strong></div>'+
   '<div class="hzv3-fact"><span>▥</span><span>Próba ESPN</span><strong>'+rows.length+' występów</strong></div>'+
   '<div class="hzv3-fact"><span>ⓘ</span><span>Model</span><strong>'+version(model)+'</strong></div></div>'+
   '<p class="hzv3-inspector-note">PRA = średnie PTS + REB + AST. Wykresy i over to wyłącznie wcześniejsze mecze ESPN.</p>'+
   '<div class="hzv3-history-actions">'+actions+'</div>'+
   (state.fromProps?.name===player.name&&state.fromProps?.team===teamOf(player)?
      '<button type="button" class="hzv3-return-props" data-hzv3-return>← Wróć do Player Props</button>':'');
}
function empty(label){
 return '<p class="hzv3-muted">'+esc(label)+'</p>';
}
// Each bar is a share of verified appearances in the labeled range.
function histogram(player,m){
 const rows=history(player,m),projected=metric(player,m),plot=$("hzv3-hist");
 if(rows.length<3){plot.innerHTML=empty("Wykres wymaga minimum 3 potwierdzonych występów.");return;}
 const desktop=!!plot.closest(".hz-native-lab");
 const values=rows.map(x=>x.value),n=values.length,bins=24;
 const min=Math.max(0,Math.floor(Math.min(...values,projected??Infinity))-1);
 const end=Math.max(min+6,Math.ceil(Math.max(...values,projected??0))+1);
 // Whole-number boundaries on the six displayed groups. Each stack
 // retains its four source intervals, counts and individual tooltips.
 const max=desktop?min+6*Math.ceil((end-min)/6):end;
 const dx=(max-min)/bins, counts=Array(bins).fill(0);
 for(const value of values)counts[Math.min(bins-1,Math.floor((value-min)/dx))]++;
 const stride=desktop?4:1;
 const groups=Array.from({length:bins/stride},(_,i)=>counts.slice(i*stride,(i+1)*stride));
 const probs=groups.map(group=>100*group.reduce((a,b)=>a+b,0)/n);
 const w=555,h=desktop?243:190,x0=desktop?55:40,x1=543,y0=desktop?60:20,y1=h-32;
 const ceiling=Math.max(12,Math.ceil(Math.max(...probs)/4)*4);
 const x=v=>x0+(v-min)/(max-min)*(x1-x0);
 const y=p=>y1-p/ceiling*(y1-y0);
 const ticks=Array.from({length:5},(_,i)=>{
   const value=i*ceiling/4;
   return '<line x1="'+x0+'" y1="'+y(value).toFixed(1)+'" x2="'+x1+'" y2="'+y(value).toFixed(1)+
    '" stroke="#25466f" stroke-width="0.8"/><text x="'+(x0-8)+'" y="'+(y(value)+4).toFixed(1)+
    '" text-anchor="end" font-size="11" fill="#b2c8e1">'+value.toFixed(0)+'%</text>';
 }).join("");
 const bars=probs.map((v,i)=>{
   if(desktop){
     const left=x(min+i*stride*dx)+3,width=(x1-x0)/groups.length-6;
     const tone=i<groups.length/2?"cyan":"purple",id="hzv3-stack-"+i;
     const top=y(v),radius=Math.min(8,(y1-top)/2);
     const groupCount=groups[i].reduce((a,b)=>a+b,0);
     let total=0;
     const segments=groups[i].map((count,j)=>{
       const start=min+(i*stride+j)*dx,base=y(100*total/n);
       total+=count;
       const edge=y(100*total/n);
       return '<rect data-count="'+count+'" x="'+left+'" y="'+edge+'" width="'+width+'" height="'+(base-edge)+
        '" fill="url(#'+id+')"><title>'+esc(m)+' · '+groupCount+'/'+n+' ('+fmt(v)+'%)\n['+start+', '+(start+dx)+') · '+count+'/'+n+' ('+fmt(100*count/n)+'%)</title></rect>';
     }).join("");
     return '<defs><linearGradient id="'+id+'" href="#hzv3-'+tone+'" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="'+top+'" y2="'+y1+'"/>'+
       '<clipPath id="'+id+'-clip"><path d="M'+left+' '+y1+' V'+(top+radius)+' Q'+left+' '+top+' '+(left+radius)+' '+top+
       ' H'+(left+width-radius)+' Q'+(left+width)+' '+top+' '+(left+width)+' '+(top+radius)+' V'+y1+'Z"/></clipPath></defs>'+
       '<g class="hzv3-stack" clip-path="url(#'+id+'-clip)">'+segments+
       (groupCount?'<path class="hzv3-lit-edge" d="M'+(left+radius)+' '+(top+1)+'h'+(width-2*radius)+'"/>':'')+'</g>'+
       (groupCount?'':'<path class="hzv3-empty-bin" d="M'+left+' '+(y1-1)+'h'+width+'"><title>0 / '+n+'</title></path>');
   }
   const bx=x0+i*(x1-x0)/bins+1, barw=(x1-x0)/bins-1.5;
   return '<rect x="'+bx.toFixed(1)+'" y="'+y(v).toFixed(1)+'" width="'+barw.toFixed(1)+
      '" height="'+Math.max(0,y1-y(v)).toFixed(1)+'" rx="2" fill="'+(i<bins*.5?'url(#hzv3-cyan)':'url(#hzv3-purple)')+
      '" data-count="'+counts[i]+'"><title>'+fmt(min+i*dx)+' – '+fmt(min+(i+1)*dx)+': '+counts[i]+'/'+n+' ('+fmt(v)+'%)</title></rect>';
 }).join("");
 const xt=Array.from({length:desktop?6:7},(_,i)=>{
   const value=min+i*(max-min)/6;
   if(desktop){
     const upper=value+dx*4;
     const label=values.every(Number.isInteger)?(upper-value===1?value:value+'–'+(upper-1)):value+'–<'+upper;
     return '<text x="'+x(value+dx*2)+'" y="'+(h-8)+'" text-anchor="middle">'+esc(String(label))+'</text>';
   }
   return '<text x="'+x(value).toFixed(1)+'" y="'+(h-11)+'" text-anchor="middle" font-size="10.5" fill="#b9cbe3">'+Math.round(value)+'</text>';
 }).join("");
 let marker="";
 if(projected!==null){
   const mx=Math.max(x0,Math.min(x1,x(projected)));
   const badge=desktop?158:67,bx=Math.max(x0,Math.min(x1-badge,mx-badge/2));
   marker='<line x1="'+mx+'" y1="20" x2="'+mx+'" y2="'+y1+
    '" stroke="#f7e5ff" stroke-dasharray="5 3" stroke-width="1.8"/>'+
    '<rect x="'+bx+'" y="1" width="'+badge+'" height="'+(desktop?32:23)+'" rx="7" fill="#9c29c9"/>'+
    '<text x="'+(bx+badge/2)+'" y="'+(desktop?23:17)+'" text-anchor="middle" font-size="11.5" font-weight="900" fill="#fff">Proj. '+fmt(projected)+(desktop?' '+esc(m):'')+'</text>';
 }
 // Label occupied bins in chart coordinates. Stagger equal-height adjacent
 // bars and leave the full count and range on every bar's native tooltip.
 const placed=[];
 const labels=desktop?probs.map((v,i)=>{
   const cx=x(min+(i+.5)*stride*dx),cy=y(v)-7;
   const top=[cy,cy-20,cy-40].find(t=>t>=36&&!placed.some(([x,y])=>cx-x<53&&Math.abs(t-y)<19));
   if(top===undefined)return "";
   placed.push([cx,top]);
   return '<text class="hzv3-frequency" text-anchor="middle" fill="#f3fbff" font-size="16" font-weight="750" x="'+cx.toFixed(1)+'" y="'+top.toFixed(1)+'">'+fmt(v)+'%</text>';
 }).join(""):"";
 plot.innerHTML='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Histogram wcześniejszych '+m+
  ' z '+n+' meczów. Nie jest prognozą przyszłego rozkładu."><defs>'+
  '<linearGradient id="hzv3-cyan" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#25f8ff"/><stop offset="1" stop-color="#006bc3"/></linearGradient>'+
  '<linearGradient id="hzv3-purple" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#fa58f8"/><stop offset="1" stop-color="#6820ad"/></linearGradient></defs>'+
  ticks+bars+marker+xt+labels+'</svg>';
}
function trendChart(player,m){
 const all=history(player,m);
 const win=active.state.playerHistoryWindow,needed=win==="season"?all.length:Number(win);
 const rows=all.slice(-Math.max(1,needed)),plot=$("hzv3-trend");
 if(rows.length<3){plot.innerHTML=empty("Brak minimum 3 potwierdzonych występów ESPN.");return;}
 const vals=rows.map(r=>r.value),lo=Math.max(0,Math.floor(Math.min(...vals)-3)),hi=Math.ceil(Math.max(...vals)+3);
 const desktop=!!plot.closest(".hz-native-lab");
 const details=desktop&&rows.length<=7&&rows.some(r=>r.opponent||r.venue);
 const x0=desktop?79:36,x1=desktop?510:535,y0=desktop?34:17,y1=details?120:desktop?141:150,h=175;
 const x=i=>x0+i/(rows.length-1)*(x1-x0),y=v=>y1-(v-lo)/(hi-lo)*(y1-y0);
 const xy=vals.map((v,i)=>[x(i),y(v)]);
 const line=xy.map(([xx,yy])=>xx.toFixed(1)+','+yy.toFixed(1)).join(' ');
 const area='M'+x0+','+y1+' L '+line.replace(/ /g,' L ')+' L '+x1+','+y1+' Z';
 const ticks=Array.from({length:5},(_,i)=>{
  const val=lo+(hi-lo)*i/4,yy=y(val);
  return '<line x1="'+(desktop?52:x0)+'" y1="'+yy+'" x2="'+(desktop?537:x1)+'" y2="'+yy+'" stroke="#2a4b71" opacity=".7"/>'+
  '<text x="'+(desktop?42:x0-9)+'" y="'+(yy+3)+'" text-anchor="end" font-size="11" fill="#aec7dc">'+Math.round(val)+'</text>';
 }).join("");
 const dots=xy.map(([xx,yy],i)=>{
  const textY=Math.max(13,yy-10),below=yy<35?yy+20:textY;
  const label=Number.isInteger(vals[i])?String(vals[i]):fmt(vals[i]);
  const {date,opponent,venue}=rows[i];
  const caption=desktop&&(rows.length<=7||i%Math.ceil(rows.length/6)===0)?
   '<text class="hzv3-game-date" x="'+xx+'" y="'+(details?140:165)+'" text-anchor="middle">'+date.slice(5).replace("-","/")+'</text>'+
   (details?'<g class="hz-game-meta" transform="translate('+xx+',160)">'+
    (opponent?'<text x="'+(venue?-16:0)+'" y="6" text-anchor="middle">'+esc(opponent)+'</text>':'')+
    (venue?'<g class="venue-'+venue+'" transform="translate('+(opponent?21:0)+',0)"><rect x="-13" y="-10" width="26" height="22" rx="5"/><text text-anchor="middle" y="6">'+venue+'</text></g>':'')+'</g>':''):"";
  return '<circle cx="'+xx+'" cy="'+yy+'" r="5.2" fill="#f7f6ff" stroke="#56eefd" stroke-width="1.1"><title>'+[date,opponent,venue].filter(Boolean).map(esc).join(' · ')+' · '+esc(label)+' '+esc(m)+'</title></circle>'+
   '<text class="hzv3-point-label" x="'+xx+'" y="'+(desktop?yy-12:below)+'" text-anchor="middle" fill="#f1ecff" font-size="11" font-weight="850">'+(desktop?label:fmt(vals[i]))+'</text>'+caption;
 }).join("");
 plot.innerHTML='<svg viewBox="0 0 550 '+h+'" role="img" aria-label="Historyczna forma '+m+' z '+rows.length+' występów">'+
  '<defs><linearGradient id="hzv3-area" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#bb4bf5" stop-opacity=".48"/>'+
  '<stop offset="1" stop-color="#5716a0" stop-opacity=".04"/></linearGradient></defs>'+
  ticks+'<path d="'+area+'" fill="url(#hzv3-area)"/><polyline points="'+line+'" stroke="#1af1f4" stroke-width="1.8" fill="none"/>'+
  dots+(desktop?'':'<text x="'+x1+'" y="169" text-anchor="end" fill="#89adcf" font-size="10">'+
  (win==="season"?"Dostępna próba":'L'+needed)+'</text>')+'</svg>';
}
function drawCharts(player){
 const m=active.state.playerMarket;
 const titles={PTS:"punkty",REB:"zbiórki",AST:"asysty",PRA:"PTS + REB + AST"};
 // Preserve the original accessible help buttons. Replacing headings
 // through innerHTML used to delete both click handlers and dialog semantics.
 function titleWithHelp(id,label){
   const h=$(id),button=h?.querySelector('button.hzm-help-trigger');
   if(!h)return;
   const text=document.createElement('span');
   text.className='hzv4-chart-title-text';
   text.textContent=label;
   h.replaceChildren(text);
   if(button)h.append(button);
   h.title=label;
 }
 titleWithHelp("hzv3-hist-title","Rozkład historyczny — "+m);
 if(player?.name)$("hzv3-hist-title").title+=" · "+player.name;
 $("hzv3-rates-title").textContent="Historyczne Over / Under ("+m+")";
 titleWithHelp("hzv3-trend-title","Forma historyczna — "+titles[m]);
 $("hzv3-averages-title").textContent="Średnie "+titles[m];
 root.querySelectorAll("[data-hzv3-window]").forEach(b=>b.setAttribute("aria-pressed",
   String(b.dataset.hzv3Window===String(active.state.playerHistoryWindow))));
 $("hzv3-history-line").disabled=!player;
 if(!player)root.querySelectorAll("[data-hzv3-step]").forEach(b=>b.disabled=true);
 if(!player){
  ["hzv3-hist","hzv3-trend","hzv3-rates","hzv3-averages"].forEach(id=>$(id).innerHTML=empty("Wybierz zawodnika."));
  return;
 }
 const rows=history(player,m),model=metric(player,m);
 histogram(player,m);trendChart(player,m);
 $("hzv3-rates-note").textContent="ESPN · "+rows.length+" meczów · tylko historia";
 $("hzv3-rates-note").title="Odsetki osiągnięte w rzeczywistych wcześniejszych meczach dla progów wyznaczonych na podstawie projekcji. To nie są skalibrowane szanse na kolejny mecz ani linie bukmachera.";
 const selectedWindow=active.state.playerHistoryWindow;
 const sample=selectedWindow==="season"?rows:rows.slice(-Math.max(1,Number(selectedWindow)||5));
 const input=$("hzv3-history-line");
 const key=String(player.id||player.name)+":"+m;
 const line=historyLines.get(key)??(model===null?null:Math.floor(model)+.5);
 input.dataset.key=key;input.disabled=sample.length<1;
 root.querySelectorAll("[data-hzv3-step]").forEach(b=>b.disabled=input.disabled||line===null);
 if(document.activeElement!==input)input.value=line===null?"":fmt(line);
 if(sample.length&&line!==null){
   const over=sample.filter(row=>row.value>line).length,under=sample.filter(row=>row.value<line).length;
   const total=sample.length,push=total-over-under;
   $("hzv3-rates").innerHTML=[["OVER",over],["UNDER",under]].map(([label,count])=>
     '<div><span>'+label+' · '+count+'/'+total+'</span><strong>'+fmt(100*count/total)+'%</strong></div>').join("")+
     '<small>Push: '+push+' · wyłącznie historia ESPN'+(selectedWindow==="season"?" · dostępna próba":"")+'</small>';
 }else $("hzv3-rates").innerHTML=empty("Brak dostępnej próby lub linii.");
 const complete=player.season_team_mean&&typeof player.season_team_mean==="object";
 const seasonValue=complete?num(player.season_team_mean[m.toLowerCase()]):null;
 const seasonGames=int(player.season_team_games);
 $("hzv3-averages").innerHTML=[5,10,15].map(n=>
   '<div data-window="'+n+'" aria-current="'+(String(n)===String(selectedWindow))+'" title="'+(rows.length<n?'Zarejestrowano tylko '+rows.length+' występów — minimum '+n+' potrzebnych do L'+n:'Średnia z ostatnich '+n+' rzeczywiście rozegranych meczów ESPN')+
   '"><span>L'+n+(rows.length<n?' ('+rows.length+'/'+n+')':'')+'</span><strong>'+fmt(mean(rows,n))+'</strong></div>').join("")+
   '<div data-window="season" aria-current="'+(selectedWindow==="season")+'" title="'+(seasonValue!==null?'Zweryfikowana średnia sezonu w tej drużynie z '+seasonGames+' meczów ESPN. Nie obejmuje poprzednich drużyn zawodnika.':'Nie mamy pełnego archiwum wszystkich dotychczasowych spotkań tej drużyny. Nie pokazujemy średniej z części danych jako całego sezonu.')+
   '"><span>Sezon'+(seasonValue!==null?' · '+esc(teamOf(player)):'')+'</span><strong>'+fmt(seasonValue)+'</strong></div>';
}
function drawSummary(){
 const {game,sim,premium}=active,ctx=sim?.model_context||{};
 const c=ctx.team_comparison||{},teams=[c.away,c.home];
 const team=Array.isArray(teams)?teams:[];
 if(premium?.entitled!==true||!sim){
  ["hzv3-teamform","hzv3-pace","hzv3-rest"].forEach(id=>$(id).innerHTML=empty("Brak zweryfikowanych danych meczu."));return;
 }
 $("hzv3-teamform").innerHTML=team.map(t=>
  '<div class="hzv3-teamline"><strong>'+esc(t?.team||"—")+'</strong>'+
  '<span>'+((int(t?.wins10)!==null&&int(t?.losses10)!==null)?t.wins10+'–'+t.losses10:'—')+'</span>'+
  '<strong>'+fmt(t?.pts10)+' PTS</strong><span>'+fmt(t?.allowed10)+' STR</span></div>').join("");
 const pace=(c.advanced_available===true&&num(c.away?.pace)!==null&&num(c.home?.pace)!==null)
  ?fmt((Number(c.away.pace)+Number(c.home.pace))/2):"—";
 const sd=Array.isArray(ctx.score_sd_points)?ctx.score_sd_points:[];
 const sample=Array.isArray(ctx.score_sd_samples)?ctx.score_sd_samples:[];
 const sdValid=active.model!=="legacy_v72"&&sd.length===2&&sd.every(v=>num(v)!==null&&num(v)>=0);
 const deviation=sdValid?"±"+fmt(Math.sqrt((Number(sd[0])**2+Number(sd[1])**2)/2)):"—";
 const sampleLabel=sample.length===2&&sample.every(n=>int(n)!==null)
   ?'Próby: '+sample.join(" / "):"Brak potwierdzonej próby";
 $("hzv3-pace").innerHTML='<div class="hzv3-pace-cols">'+
  '<div title="PACE wyłącznie z aktualnego NBA Advanced dla obu drużyn"><small>PACE</small><strong>'+pace+'</strong></div>'+
  '<div title="Orientacyjne modelowe SD punktów drużyn; '+esc(sampleLabel)+'. To nie jest liczba meczów ani pewny zakres."><small>Model SD</small><strong>'+deviation+'</strong></div>'+
  '<div title="Prognozowana suma punktów z modelu '+version(active.model)+'"><small>Total (proj.)</small><strong>'+fmt(sim.total_points)+'</strong></div></div>';
 const rest=Array.isArray(ctx.rest_days)?ctx.rest_days:[];
 const injury=ctx.v75_factors;
 $("hzv3-rest").innerHTML=[game?.away,game?.home].map((code,i)=>{
  const day=int(rest[i]);const label=day===null?"brak danych":day===0?"B2B · 0 dni":day===1?"1 dzień":day+" dni";
  const fresh=injury?.injuries_espn_fresh===true;
  const uncertain=fresh?(i===0?int(injury.injury_uncertain_away):int(injury.injury_uncertain_home)):null;
  const stat=fresh?(uncertain===null?"raport ESPN":uncertain+" niepewnych"):"raport niezweryfikowany";
  return '<div class="hzv3-restline"><strong>'+esc(code||"—")+'</strong><span>'+label+'</span>'+
    '<span style="grid-column:span 2">'+stat+'</span></div>';
 }).join("");
}
function refresh(){
 if(!active)return;
 const {premium,game,players,state}=active;
 const v=version(active.model);
 root.querySelectorAll("[data-hzv3-sort]").forEach(button=>{
   const selected=button.dataset.hzv3Sort===projectionSort&&premium?.entitled===true;
   button.textContent=button.dataset.hzv3Sort+(selected?" ↓":"");
   button.setAttribute("aria-pressed",String(selected));button.disabled=premium?.entitled!==true;
 });
 $("hzv3-version").textContent=v;
 $("hzv3-model-context").textContent="MODEL "+v+" · PROJEKCJA";
 $("hzv3-away-filter").textContent=game?.away||"GOŚCIE";
 $("hzv3-home-filter").textContent=game?.home||"GOSPODARZE";
 root.querySelectorAll("[data-hzv3-team]").forEach(button=>button.setAttribute("aria-pressed",
    String(button.dataset.hzv3Team===(state.playerTeam||"all"))));
 root.querySelectorAll("[data-hzv3-market]").forEach(button=>button.setAttribute("aria-pressed",
    String(button.dataset.hzv3Market===(state.playerMarket||"PTS"))));
 if($("hzv3-query").value!==String(state.playerQuery||""))$("hzv3-query").value=state.playerQuery||"";
 if(premium?.entitled!==true){
  $("hzv3-expand").hidden=true;
  $("hzv3-count").textContent="Premium";
  $("hzv3-roster").innerHTML=empty("Zaloguj się na konto Premium, aby zobaczyć projekcje.");
  $("hzv3-inspector").innerHTML=empty("Dane zawodników są dostępne wyłącznie dla Premium.");
  drawCharts(null);drawSummary();return;
 }
 if(players?.error){
  $("hzv3-expand").hidden=true;
  $("hzv3-count").textContent="PROJEKCJE WSTRZYMANE";
  $("hzv3-roster").innerHTML=empty(String(players.error).slice(0,250));
  $("hzv3-inspector").innerHTML=empty("Brak potwierdzonej dostępności zawodników. Użyj odświeżania ESPN.");
  drawCharts(null);drawSummary();return;
 }
 const all=Array.isArray(players?.players)?players.players:[];
 const entries=fullList();
 const held=Array.isArray(players?.excluded_players)?players.excluded_players.length:0;
 $("hzv3-count").textContent=players?entries.length+" projekcji"+
   (players.availability_conditional===true?" · ⚠ warunkowe":"")+
   (held?" · "+held+" wstrzymanych":""):"Ładowanie zawodników…";
 const chosen=selected(entries);
 showList(entries);drawInspector(chosen);drawCharts(chosen);drawSummary();
}
function render(args){
 const key=[args.game?.id,args.model,args.premium?.entitled===true].join(":");
 if(key!==fixtureKey){fixtureKey=key;projectionSort="";expanded=false;historyLines.clear();}
 active=args;
 root.hidden=false;
 refresh();
}
root.addEventListener("click",event=>{
 if(!active)return;
 const target=event.target;
 const sort=target.closest("[data-hzv3-sort]");
 if(sort&&active.premium?.entitled===true){
    projectionSort=projectionSort===sort.dataset.hzv3Sort?"":sort.dataset.hzv3Sort;refresh();return;
 }
 if(target.closest("#hzv3-expand")){expanded=!expanded;refresh();return;}
 if(target.closest("[data-hzv3-return]")){
   if(active.premium?.entitled===true&&active.state.fromProps)active.onReturn?.();
   return;
 }
 const m=target.closest("[data-hzv3-market]");
 if(m){const v=m.dataset.hzv3Market;
  if(["PTS","REB","AST","PRA"].includes(v)){active.state.playerMarket=v;refresh();}return;}
 const t=target.closest("[data-hzv3-team]");
 if(t){const v=t.dataset.hzv3Team;
  if(["all","away","home"].includes(v)){active.state.playerTeam=v;active.state.playerIndex=-1;refresh();}return;}
 const w=target.closest("[data-hzv3-window]");
 if(w){const v=w.dataset.hzv3Window;
  if(["5","10","15","season"].includes(v)){active.state.playerHistoryWindow=v==="season"?"season":Number(v);refresh();}return;}
 const pick=target.closest("[data-hzv3-pick]");
 if(pick){
   const i=Number(pick.dataset.hzv3Pick),all=active.players?.players;
   if(active.premium?.entitled===true&&Number.isInteger(i)&&i>=0&&i<all?.length){
    active.state.playerIndex=i;refresh();
   }return;
 }
 const props=target.closest("[data-hzv3-props]");
 if(props){
  const m=props.dataset.hzv3Props,all=active.players?.players,item=all?.[active.state.playerIndex];
  if(active.premium?.entitled===true&&item&&["PTS","REB","AST","PRA"].includes(m)&&metric(item,m)!==null)
    active.onHistory?.(item,m);
 }
});
root.querySelectorAll("[data-hzv3-step]").forEach(button=>button.addEventListener("click",()=>{
 const input=$("hzv3-history-line");
 const value=Number(input.value.replace(",","."));
 const next=value+(button.dataset.hzv3Step==="+"?1:-1);
 if(input.disabled||!input.value||!Number.isFinite(next)||next<0||next>150)return;
 input.value=String(Number(next.toFixed(2)));
 input.dispatchEvent(new Event("change",{bubbles:true}));
}));
$("hzv3-history-line").addEventListener("change",event=>{
 const input=event.target;
 const raw=input.value.trim(),line=/^\d+(?:[.,]\d{1,2})?$/.test(raw)?Number(raw.replace(",",".")):NaN;
 const valid=Number.isFinite(line)&&line>=0&&line<=150;
 input.setAttribute("aria-invalid",String(!valid));
 if(valid){historyLines.set(input.dataset.key,line);refresh();}
});
$("hzv3-query").addEventListener("input",event=>{
 if(!active||active.premium?.entitled!==true)return;
 active.state.playerQuery=String(event.target.value||"").slice(0,80);
 active.state.playerIndex=-1;
 refresh();
 $("hzv3-query").focus();
});
root.addEventListener("error",event=>{
 if(event.target?.matches?.(".hzv3-face img,.hzv3-athlete-photo img")){
   event.target.remove();
 }
},true);
window.HoopzaroPlayerV3={render,clear(){
 active=null;
 root.hidden=true;
 $("hzv3-roster").replaceChildren();
 $("hzv3-inspector").replaceChildren();
 ["hzv3-hist","hzv3-trend","hzv3-rates","hzv3-averages","hzv3-teamform","hzv3-pace","hzv3-rest"]
   .forEach(id=>$(id).replaceChildren());
}};
})();
