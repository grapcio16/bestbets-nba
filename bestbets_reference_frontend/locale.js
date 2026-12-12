(function(root){
"use strict";
const KEY="hoopzaro.locale.v1";
let language="pl";
try{if(localStorage.getItem(KEY)==="en")language="en";}catch(_){}
const t=(pl,en)=>language==="en"?en:pl;
function set(next){
 if(!["pl","en"].includes(next)||language===next)return;
 language=next;
 try{localStorage.setItem(KEY,next);}catch(_){}
 document.documentElement.lang=next;
 root.dispatchEvent(new CustomEvent("hoopzaro:language"));
}
document.documentElement.lang=language;
root.HoopzaroLocale={t,set,get language(){return language},get locale(){return t("pl-PL","en-GB")}};
})(window);
