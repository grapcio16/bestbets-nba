(function(root){
"use strict";
const words=value=>String(value??"").normalize("NFKD").replace(/\p{M}/gu,"").toLowerCase().match(/[\p{L}\d]+/gu)||[];

function matchPlayers(roster,input,followed=false){
 const query=words(input);
 if(!query.length&&!followed)return [];
 return roster.filter(p=>{
  const name=words(p.name);
  return name.length&&query.length<=name.length&&name.some((_,start)=>
   query.every((part,index)=>name[start+index]?.startsWith(part)));
 }).sort((a,b)=>a.name.localeCompare(b.name,"en")||String(a.id).localeCompare(String(b.id)));
}

function createPicker(input,list,choose,request){
 let roster=[],options=[],selection=-1,followed=false;
 const close=()=>{
  list.hidden=true;
  selection=-1;
  input.setAttribute("aria-expanded","false");
  input.removeAttribute("aria-activedescendant");
 };
 function draw(open=true){
  if(!open){close();return;}
  const query=input.value.trim();
  options=matchPlayers(roster,query,followed);
  if(!followed&&(!query||!words(query).length)){close();return;}
  input.setAttribute("aria-expanded","true");
  list.replaceChildren();
  list.hidden=false;
  selection=-1;
  input.removeAttribute("aria-activedescendant");
  options.forEach((p,index)=>{
   const option=document.createElement("div");
   option.id="hz-props-option-"+index;
   option.dataset.option=String(index);
   option.setAttribute("role","option");
   option.setAttribute("aria-selected","false");
   const initials=document.createElement("span");
   initials.className="hz-props-option-avatar";
   initials.textContent=p.name.trim().split(/\s+/).slice(0,2).map(s=>s[0]).join("").toUpperCase();
   const name=document.createElement("strong");
   name.textContent=p.name;
   const context=document.createElement("small");
   context.textContent=[p.team,p.position].filter(Boolean).join(" · ");
   option.append(initials,name,context);
   list.append(option);
  });
  if(!options.length){
   const empty=document.createElement("div");
   empty.className="hz-props-option-empty";
   empty.setAttribute("role","status");
   empty.textContent=followed?"Brak zapisanych zawodników albo wyników wyszukiwania.":
     roster.length?"Brak pasujących zawodników.":"Katalog NBA jest ładowany lub chwilowo niedostępny.";
   list.append(empty);
  }
 }
 function commit(index){
  if(index<0||index>=options.length)return false;
  const player=options[index];
  followed=false;close();choose(player);
  return true;
 }
 function focus(index){
  if(!options.length)return;
  selection=(index+options.length)%options.length;
  for(const [i,item] of Array.from(list.children).entries())item.setAttribute("aria-selected",String(i===selection));
  const active=list.children[selection];
  input.setAttribute("aria-activedescendant",active.id);
  active.scrollIntoView({block:"nearest"});
 }
 input.addEventListener("input",()=>{request();draw();});
 input.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!list.hidden){close();event.preventDefault();}
  if(event.key==="ArrowDown"||event.key==="ArrowUp"){
   if(list.hidden){request();draw();}
   if(list.hidden)return;
   event.preventDefault();
   focus(selection<0?(event.key==="ArrowDown"?0:options.length-1):
     selection+(event.key==="ArrowDown"?1:-1));
  }else if(event.key==="Enter"&&!list.hidden&&options.length&&commit(Math.max(0,selection))){
   event.preventDefault();
  }else if(event.key==="Tab")close();
 });
 list.addEventListener("pointerdown",event=>event.preventDefault());
 list.addEventListener("click",event=>{
  const option=event.target.closest("[data-option]");
  if(option)commit(Number(option.dataset.option));
 });
 document.addEventListener("pointerdown",event=>{
  if(!list.contains(event.target)&&event.target!==input&&event.target.id!=="hz-props-watch-list")close();
 });
 return {
  close,
  update(data){
   const next=Array.isArray(data?.players)?data.players:[];
   if(roster===next||followed)return;
   roster=next;
   if(!list.hidden)draw();
  },
  showWatched(players){
   followed=true;roster=players;input.value="";input.focus();draw();
  },
  resetWatched(data){
   if(!followed)return;
   followed=false;
   roster=Array.isArray(data?.players)?data.players:[];
  }
 };
}
const api={matchPlayers,createPicker};
if(typeof module==="object"&&module.exports)module.exports=api;
else root.HoopzaroPropsSearch=api;
})(globalThis);
