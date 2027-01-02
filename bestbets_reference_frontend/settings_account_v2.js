/* Settings v2: presentation only. Auth and consent remain server-owned. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const titles={profile:"Profil konta",plan:"Plan i dostęp",preferences:"Preferencje aplikacji",notifications:"Powiadomienia",privacy:"Prywatność i zgody",security:"Bezpieczeństwo",support:"Pomoc i wsparcie"};
let applied=false,current="",identity="",returnFocus=null,callbacks={};
function txt(id,value){$(id).textContent=value;}
function close(){if($("hza-dialog").open)$("hza-dialog").close();}
function setHeading(key){
 const {language}=window.HoopzaroLocale;
 const headings=language==="en"?{
  profile:["Account","settings","Manage your account and preferences."],
  plan:["Plan and","access","Check which Hoopzaro tools you can use."],
  preferences:["App","preferences","Customize how data is displayed."],
  notifications:["Notifications","","Planned alerts for important events."],
  privacy:["Privacy and","consent","Manage data, consent and privacy."],
  security:["Account","security","Manage sign-in and account protection."],
  support:["Help and","support","FAQs, contact and issue reporting."]
 }:{profile:["Ustawienia","konta","Zarządzaj swoim kontem i preferencjami aplikacji."],plan:["Plan i","dostęp","Zarządzaj dostępem do narzędzi Hoopzaro."],preferences:["Preferencje","aplikacji","Dostosuj sposób prezentacji danych."],notifications:["Powiadomienia","","Zaplanowane alerty o najważniejszych wydarzeniach."],privacy:["Prywatność i","zgody","Zarządzaj danymi, zgodami i prywatnością."],security:["Bezpieczeństwo","konta","Zarządzaj logowaniem i ochroną konta."],support:["Pomoc i","wsparcie","FAQ, kontakt oraz zgłaszanie problemów."]};
 const [first,accent,subtitle]=headings[key];
 const title=$("hza-title");title.replaceChildren(document.createTextNode(first+" "));
 const em=document.createElement("em");em.textContent=accent;title.append(em);
 txt("hza-subtitle",subtitle);
}
function open(key,trigger){
 if(!Object.hasOwn(titles,key)||$("hz-account").hidden)return;
 const dialog=$("hza-dialog");
 const opening=!dialog.open;
 if(opening)returnFocus=trigger;
 current=key;dialog.dataset.panel=key;
 setHeading(key);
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
function preferenceNotice(){
 const {t}=window.HoopzaroLocale;
 txt("hza-pref-status",applied?t("Zastosowano ustawienia w bieżącej sesji. Trwały zapis na koncie jest planowany.","Preferences applied for this session. Saving them to your account is planned."):
   t("Zakres i miejsce spotkania dotyczą Player Props tylko w bieżącej sesji.","Sample size and game location apply to Player Props for this session only."));
}
function render(visible,payload){
 const auth=payload?.auth||{},role=["admin","premium","free"].includes(auth.role)&&auth.logged_in===true?auth.role:"guest";
 const {t,language}=window.HoopzaroLocale;
 if(current)setHeading(current);
 const logged=role!=="guest",premium=role==="premium"||role==="admin";
 const next=String(auth.session_epoch??"")+":"+role+":"+String(auth.name??"");
 if(!visible||identity!==next)close();
 if(identity!==next)applied=false;
 preferenceNotice();
 identity=next;
 const prefs=callbacks.getPreferences?.()||{period:"L10",venue:"ALL"};
 $("hza-language").value=language;
 $("hza-pref-period").value=prefs.period;$("hza-pref-venue").value=prefs.venue;
 const name=logged?String(auth.name||t("Użytkownik","User")):t("Gość","Guest");
 const initials=logged?name.trim().split(/\s+/).slice(0,2).map(w=>Array.from(w)[0]||"").join("").toUpperCase():"HZ";
 const admin=role==="admin";
 const label=admin?"ADMINISTRATOR · PREMIUM":premium?"PREMIUM":logged?"FREE":t("GOŚĆ","GUEST");
 const level=admin?"Administrator":premium?t("Pełny","Full"):logged?t("Podstawowy","Basic"):t("Publiczny","Public");
 const plan=admin?"Admin":premium?"Premium":logged?"Free":t("Gość","Guest");
 const title=$("hz-account-role");
 title.textContent=admin?"ADMINISTRATOR · ":premium?"":logged?t("KONTO FREE","FREE ACCOUNT"):label;
 if(premium){
  const accent=document.createElement("span");
  accent.className="hza-premium-word";accent.textContent="PREMIUM";title.append(accent);
 }
 txt("hz-account-message",admin?t("Pełny dostęp bez płatnej subskrypcji.","Full access without a paid subscription."):
  premium?t("Wszystkie narzędzia Premium są aktywne.","All Premium tools are active."):
  logged?t("Player Props · 1 bezpłatna analiza dziennie.","Player Props · 1 free analysis per day."):
  auth.configured?t("Zaloguj się, aby sprawdzić dostęp.","Sign in to check access."):t("Logowanie jest niedostępne.","Sign-in is unavailable."));
 txt("hza-hero-initials",initials||"HZ");txt("hza-profile-avatar",initials||"HZ");
 $("hz-account").dataset.role=role;
 txt("hza-modules",premium?t("Aktywne","Active"):logged?"Free":t("Publiczne","Public"));
 txt("hza-plan",plan);txt("hza-access",admin?t("Pełny","Full"):level);
 const email=logged?String(auth.email||t("Brak zweryfikowanego adresu","No verified email")):"—";
 txt("hza-profile-name",name);txt("hza-profile-email",email);txt("hza-profile-role",label);txt("hza-current-plan",label);
 // Entitlement alone does not establish a paid subscription or renewal date.
 txt("hza-billing-state",admin?t("Dostęp administracyjny nie wymaga subskrypcji.","Administrative access requires no subscription."):
  premium?t("Brak potwierdzonych danych o planie rozliczeniowym i odnowieniu.","Billing plan and renewal details are unavailable."):
  t("Zakup planów jest obecnie niedostępny.","Purchases are currently unavailable."));
 $("hza-dialog").querySelector(".hza-billing-empty").hidden=admin;
 txt("hza-plan-explanation",premium?t("Pełny dostęp do analiz.","Full analytics access."):logged?t("1 analiza Player Props dziennie.","1 Player Props analysis per day."):t("Zaloguj się, aby sprawdzić dostęp.","Sign in to check access."));
 txt("hza-summary-profile",name);txt("hza-summary-plan",plan);
 txt("hza-preview-email",email);txt("hza-preview-access",level);
 txt("hza-current-language",t("Polski","English"));txt("hza-summary-preferences",t("Polski · Ciemny","English · Dark"));txt("hza-summary-notifications",t("Planowane","Planned"));
 txt("hza-summary-privacy",payload?.usage_consent_available?(payload.usage_consent_granted?t("Włączona","On"):t("Wyłączona","Off")):t("Informacje o danych","Data information"));
 txt("hza-summary-security",logged?t("Zalogowano","Signed in"):t("Nie zalogowano","Signed out"));txt("hza-summary-support",t("FAQ · kontakt","FAQ · contact"));
 // Google links only when server explicitly identifies a verified Google issuer.
 const subjects=["Privacy policy","Data access request","Data deletion request","Hoopzaro issue report"];
 $("hza-dialog").querySelectorAll('a[href^="mailto:"][href*="?subject="]').forEach((a,i)=>{
  a.dataset.original??=a.getAttribute("href");
  a.href=language==="en"?a.dataset.original.split("?")[0]+"?subject="+encodeURIComponent(subjects[i]):a.dataset.original;
 });
 const google=logged&&auth.provider==="google";
 $("hza-google-profile").hidden=!google;$("hza-google-security").hidden=!google;
 txt("hza-security-provider",google?"Google":logged?t("Dostawca tożsamości","Identity provider"):t("Brak aktywnej sesji","No active session"));txt("hza-profile-provider",google?"Google":logged?"OIDC":"—");txt("hza-session-state",logged?t("Zalogowano","Signed in"):t("Brak sesji","No session"));$("hza-dialog").dataset.role=role;txt("hza-preview-provider",google?t("Konto Google","Google Account"):logged?t("Konto Hoopzaro","Hoopzaro account"):t("Gość","Guest"));
 $("hza-privacy-unavailable").hidden=payload?.usage_consent_available===true;
 document.querySelectorAll("[data-hza-auth]").forEach(b=>b.hidden=!(auth.configured===true&&(b.dataset.hzaAuth==="login"?!logged:logged)));
}
function init(cb){
 callbacks=cb||{};
 $("hza-language").addEventListener("change",e=>window.HoopzaroLocale.set(e.target.value));
 for(const id of ["hza-pref-period","hza-pref-venue"]){$(id).addEventListener("change",()=>{applied=true;callbacks.preferences?.($("hza-pref-period").value,$("hza-pref-venue").value);preferenceNotice();});}
 document.addEventListener("click",e=>{
  const trigger=e.target.closest("[data-hza-open]");
  if(trigger){open(trigger.dataset.hzaOpen,trigger);return;}
  const auth=e.target.closest("[data-hza-auth]");
  if(auth&&!auth.hidden){close();callbacks.auth?.("auth_"+auth.dataset.hzaAuth);}
 });
 $("hza-close").addEventListener("click",close);$("hza-done").addEventListener("click",close);
 $("hza-dialog").addEventListener("click",e=>{if(e.target===$("hza-dialog")){const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close();}});
 $("hza-dialog").addEventListener("close",()=>{current="";if(returnFocus?.isConnected&&!$("hz-account").hidden)returnFocus.focus();returnFocus=null;});
}
window.HoopzaroAccount={init,render,open};
})();
