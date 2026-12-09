/* Settings v2: presentation only. Auth and consent remain server-owned. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const titles={profile:"Profil konta",plan:"Plan i dostęp",preferences:"Preferencje aplikacji",notifications:"Powiadomienia",privacy:"Prywatność i zgody",security:"Bezpieczeństwo",support:"Pomoc i wsparcie"};
let current="",identity="",returnFocus=null,callbacks={};
const displayFields={language:"hza-display-language",timeZone:"hza-display-zone",hourCycle:"hza-display-clock"};
let savedDisplaySignature="", displayStatusSignature="";
const i18n=()=>window.HoopzaroI18n;
function selectedDisplay(){
 return Object.fromEntries(Object.entries(displayFields).map(([key,id])=>[key,$(id).value]));
}
function refreshDisplayLabels(){
 const prefs=i18n().browserPreferences(selectedDisplay());
 const t=key=>i18n().translate(key,prefs);
 txt("hza-display-language-label",t("language"));
 txt("hza-display-zone-label",t("timeZone"));
 txt("hza-display-clock-label",t("clock"));
 for(const id of Object.values(displayFields))$(id).options[0].textContent=t("automatic");
 $(displayFields.hourCycle).options[1].textContent=t("twelveHours");
 $(displayFields.hourCycle).options[2].textContent=t("twentyFourHours");
 txt("hza-display-zone-preview",prefs.timeZone);
 txt("hza-display-save",t("save"));
 return prefs;
}
function renderDisplaySettings(role, identityChanged, payload){
 const settings=callbacks.getDisplaySettings?.();
 const signature=JSON.stringify(settings);
 const settingsChanged=identityChanged||signature!==savedDisplaySignature;
 if(settingsChanged){
  savedDisplaySignature=signature;
  for(const [key,id] of Object.entries(displayFields)){
   const value=settings?.[key]||"";
   const select=$(id);
   if(key==="timeZone"&&value&&!Array.from(select.options).some(option=>option.value===value))
    select.add(new Option(value,value));
   select.value=value;
  }
 }
 const storage=payload?.display_preferences_storage;
 const warning=role!=="guest"&&["storageUnavailable","saveFailed"].includes(storage);
 const message=warning?storage:!settings?"":role==="guest"?callbacks.displayStorageStatus():
  storage==="accountStorage"?storage:"sessionStorage";
 const statusSignature=JSON.stringify([message,payload?.display_preferences_event]);
 if(settingsChanged||statusSignature!==displayStatusSignature){
  displayStatusSignature=statusSignature;
  const prefs=refreshDisplayLabels();
  txt("hza-display-status",message?i18n().translate(message,prefs):"");
 }
}
function txt(id,value){$(id).textContent=value;}
function close(){if($("hza-dialog").open)$("hza-dialog").close();}
function open(key,trigger){
 if(!Object.hasOwn(titles,key)||$("hz-account").hidden)return;
 const dialog=$("hza-dialog");
 const opening=!dialog.open;
 if(opening)returnFocus=trigger;
 current=key;dialog.dataset.panel=key;
 if(key==="preferences")refreshDisplayLabels();
 const headings={profile:["Ustawienia","konta","Zarządzaj swoim kontem i preferencjami aplikacji."],plan:["Plan i","dostęp","Zarządzaj dostępem do narzędzi Hoopzaro."],preferences:["Preferencje","aplikacji","Dostosuj sposób prezentacji danych."],notifications:["Powiadomienia","","Zaplanowane alerty o najważniejszych wydarzeniach."],privacy:["Prywatność i","zgody","Zarządzaj danymi, zgodami i prywatnością."],security:["Bezpieczeństwo","konta","Zarządzaj logowaniem i ochroną konta."],support:["Pomoc i","wsparcie","FAQ, kontakt oraz zgłaszanie problemów."]};
 const [first,accent,subtitle]=headings[key];
 const title=$("hza-title");title.replaceChildren(document.createTextNode(first+" "));
 const em=document.createElement("em");em.textContent=accent;title.append(em);
 txt("hza-subtitle",subtitle);
 const mark=dialog.querySelector('.hza-dialog-nav [data-hza-open="'+key+'"] svg');
 $("hza-dialog-icon").replaceChildren(...(mark?[mark.cloneNode(true)]:[]));
 $("hza-art-symbol").replaceChildren(...(mark?[mark.cloneNode(true)]:[]));
 dialog.querySelectorAll("[data-hza-panel]").forEach(p=>p.hidden=p.dataset.hzaPanel!==key);
 dialog.querySelectorAll("[data-hza-open]").forEach(b=>{if(b.dataset.hzaOpen===key)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 if(opening)dialog.showModal();
 $("hza-close").focus({preventScroll:true});
 dialog.querySelector(".hza-dialog-body").scrollTop=0;
 const nav=dialog.querySelector(".hza-dialog-nav");
 nav.scrollTop=0;nav.scrollLeft=0;
 const selected=nav.querySelector("[aria-current=page]");
 if(selected&&nav.scrollWidth>nav.clientWidth+1){nav.scrollLeft=Math.max(0,selected.offsetLeft-nav.offsetLeft-8);}
}
function render(visible,payload){
 const auth=payload?.auth||{},role=["admin","premium","free"].includes(auth.role)&&auth.logged_in===true?auth.role:"guest";
 const logged=role!=="guest",premium=role==="premium"||role==="admin";
 const next=String(auth.session_epoch??"")+":"+role+":"+String(auth.name??"");
 const identityChanged=identity!==next;
 if(!visible||identityChanged)close();
 identity=next;
 renderDisplaySettings(role,identityChanged,payload);
 const prefs=callbacks.getPreferences?.()||{period:"L10",venue:"ALL"};
 $("hza-pref-period").value=prefs.period;$("hza-pref-venue").value=prefs.venue;
 const name=logged?String(auth.name||"Użytkownik"):"Gość";
 const initials=logged?name.trim().split(/\s+/).slice(0,2).map(w=>Array.from(w)[0]||"").join("").toUpperCase():"HZ";
 const label=role==="admin"?"ADMINISTRATOR · PREMIUM":premium?"PREMIUM":logged?"FREE":"GOŚĆ";
 txt("hza-avatar",initials||"HZ");txt("hza-profile-avatar",initials||"HZ");
 $("hz-account").dataset.role=role;txt("hza-modules",premium?"Aktywne":logged?"Free":"Publiczne");
 txt("hza-plan",premium?"Premium":logged?"Free":"Gość");
 txt("hza-access",role==="admin"?"Administrator":premium?"Pełny":"Podstawowy");
 txt("hza-profile-name",name);txt("hza-profile-email",logged?String(auth.email||"Brak zweryfikowanego adresu"):"—");txt("hza-profile-role",label);txt("hza-current-plan",label);
 $("hza-offer-entry").hidden=premium;
 $("hza-plan-expiry").hidden=role!=="premium";
 $("hza-free-props-benefit").hidden=payload?.free_props_enabled!==true;
 txt("hza-billing-state",role==="admin"?"Dostęp bez opłat. Brak wymaganej subskrypcji.":"Płatności produkcyjne nie są uruchomione.");
 txt("hza-plan-explanation",role==="admin"?"Bezpłatny dostęp administracyjny; nie wymaga subskrypcji.":premium?"Dostęp Premium potwierdzony przez serwer.":logged?"Konto podstawowe.":"Zaloguj się, aby sprawdzić uprawnienia.");
 txt("hza-summary-profile",name);txt("hza-summary-plan",premium?"Premium":logged?"Free":"Gość");
 txt("hza-preview-email",logged?String(auth.email||"Brak zweryfikowanego adresu"):"Zaloguj się do konta");txt("hza-preview-access",premium?"Pełny":logged?"Podstawowy":"Publiczny");
 const display=callbacks.getDisplaySettings?.();
 txt("hza-summary-preferences",display?(i18n().browserPreferences(display).language==="pl"?"Polski":"English")+" · Dark":"Polski · Dark");txt("hza-summary-notifications","W przygotowaniu");
 txt("hza-summary-privacy",payload?.usage_consent_available?(payload.usage_consent_granted?"Włączona":"Wyłączona"):"Informacje o danych");
 txt("hza-summary-security",logged?"Logowanie aktywne":"Nie zalogowano");txt("hza-summary-support","FAQ · kontakt");
 // Google links only when server explicitly identifies a verified Google issuer.
 const google=logged&&auth.provider==="google";
 $("hza-google-profile").hidden=!google;$("hza-google-security").hidden=!google;
 txt("hza-security-provider",google?"Google":logged?"Dostawca tożsamości":"Brak aktywnej sesji");txt("hza-profile-provider",google?"Google":logged?"OIDC":"—");txt("hza-session-state",logged?"Zalogowano":"Brak sesji");$("hza-dialog").dataset.role=role;txt("hza-preview-provider",google?"Konto Google":logged?"Konto Hoopzaro":"Gość");
 $("hza-privacy-unavailable").hidden=payload?.usage_consent_available===true;
 document.querySelectorAll("[data-hza-auth]").forEach(b=>b.hidden=!(auth.configured===true&&(b.dataset.hzaAuth==="login"?!logged:logged)));
}
function init(cb){
 callbacks=cb||{};
 const commonZones=["UTC","Europe/Warsaw","America/New_York","America/Los_Angeles","Asia/Tokyo","Australia/Sydney"];
 for(const zone of [...new Set([...commonZones,...(Intl.supportedValuesOf?.("timeZone")||[])])].sort())
  $(displayFields.timeZone).add(new Option(zone,zone));
 $("hza-display-form").addEventListener("change",()=>{
  refreshDisplayLabels();
  txt("hza-display-status","");
 });
 $("hza-display-form").addEventListener("submit",event=>{
  event.preventDefault();
  const prefs=refreshDisplayLabels();
  const result=callbacks.saveDisplaySettings?.(i18n().normalizeSettings(selectedDisplay()));
  if(result)txt("hza-display-status",i18n().translate(result,prefs));
 });
 for(const id of ["hza-pref-period","hza-pref-venue"]){$(id).addEventListener("change",()=>{callbacks.preferences?.($("hza-pref-period").value,$("hza-pref-venue").value);txt("hza-pref-status","Zastosowano ustawienia w bieżącej sesji. Trwały zapis na koncie jest planowany.");});}
 document.addEventListener("click",e=>{
  const trigger=e.target.closest("[data-hza-open]");
  if(trigger){open(trigger.dataset.hzaOpen,trigger);return;}
  const offer=e.target.closest("[data-hza-premium]");
  if(offer&&!$("hza-offer-entry").hidden){
   const trigger=returnFocus||document.querySelector('.hza-tile[data-hza-open="plan"]');
   returnFocus=null;close();callbacks.premium?.(trigger);return;
  }
  const auth=e.target.closest("[data-hza-auth]");
  if(auth&&!auth.hidden){close();callbacks.auth?.("auth_"+auth.dataset.hzaAuth);}
 });
 $("hza-close").addEventListener("click",close);$("hza-done").addEventListener("click",close);
 $("hza-dialog").addEventListener("click",e=>{if(e.target===$("hza-dialog")){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close();}});
 $("hza-dialog").addEventListener("close",()=>{current="";if(returnFocus?.isConnected&&!$("hz-account").hidden)returnFocus.focus();returnFocus=null;});
}
window.HoopzaroAccount={init,render};
})();
