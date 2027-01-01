(function(){
"use strict";
const faq=[
  {
    "pl": {
      "question": "Jak działa subskrypcja Premium?",
      "answer": "Hoopzaro Premium zapewnia dostęp do Simulation Lab, Player Props bez limitu, projekcji zawodników oraz zaawansowanych statystyk. Plan tygodniowy kosztuje 5,99 USD i odnawia się co tydzień. Plan miesięczny kosztuje 14,99 USD za miesięczny okres rozliczeniowy i odnawia się automatycznie."
    },
    "en": {
      "question": "How does Hoopzaro Premium work?",
      "answer": "Hoopzaro Premium gives you access to Simulation Lab, Player Props without the Free daily limit, player projections and advanced statistics. Weekly renews at $5.99 per week. The Monthly plan costs $14.99 per monthly billing period and renews automatically."
    }
  },
  {
    "pl": {
      "question": "Czy mogę anulować subskrypcję?",
      "answer": "Tak. Automatyczne odnowienie obu planów można anulować przed kolejnym rozliczeniem. Dostęp pozostaje aktywny do końca opłaconego okresu."
    },
    "en": {
      "question": "Can I cancel my subscription?",
      "answer": "Yes. You can cancel automatic renewal of either plan before the next billing date. Your access remains active until the end of the paid period."
    }
  },
  {
    "pl": {
      "question": "Jakie metody płatności są dostępne?",
      "answer": "Płatności będą obsługiwane przez Stripe. Dostępne metody płatności zostaną wyświetlone podczas składania zamówienia i mogą zależeć od kraju użytkownika. Obecnie zakup Premium nie jest jeszcze dostępny."
    },
    "en": {
      "question": "Which payment methods are available?",
      "answer": "Payments will be processed through Stripe. Available payment methods will be shown at checkout and may depend on your country. Premium purchases are not available yet."
    }
  },
  {
    "pl": {
      "question": "Co się stanie po zakończeniu dostępu?",
      "answer": "Po zakończeniu opłaconego okresu, jeśli dostęp nie zostanie odnowiony i nie masz innych uprawnień Premium, Twoje konto automatycznie powróci do planu Free. Nadal będziesz mieć dostęp do bezpłatnych funkcji Hoopzaro. Ponowne wykupienie Premium odblokuje funkcje objęte tym planem."
    },
    "en": {
      "question": "What happens when my Premium access ends?",
      "answer": "When the paid period ends, if access is not renewed and you have no other Premium entitlement, your account returns to the Free plan. You will still be able to use Hoopzaro’s free features. Purchasing Premium again unlocks the features included in that plan."
    }
  },
  {
    "pl": {
      "question": "Czy plany tygodniowy i miesięczny różnią się funkcjonalnością?",
      "answer": "Nie. Oba pakiety zapewniają taki sam zakres funkcji Premium. Różnią się ceną, okresem dostępu oraz sposobem odnawiania."
    },
    "en": {
      "question": "Do Weekly and Monthly include different features?",
      "answer": "No. Both plans include the same Premium features. They differ in price, access period and renewal terms."
    }
  },
  {
    "pl": {
      "question": "Czy Hoopzaro gwarantuje trafność prognoz?",
      "answer": "Nie. Hoopzaro dostarcza narzędzia statystyczne, symulacje i projekcje oparte na dostępnych danych. Wyniki analiz mają charakter informacyjny i nie stanowią gwarancji przyszłych rezultatów sportowych."
    },
    "en": {
      "question": "Does Hoopzaro guarantee prediction accuracy?",
      "answer": "No. Hoopzaro provides statistical tools, simulations and projections based on available data. Analysis results are for informational purposes and do not guarantee future sporting outcomes."
    }
  },
  {
    "pl": {
      "question": "Gdzie mogę uzyskać pomoc?",
      "answer": "W przypadku problemów z aplikacją, kontem lub dostępem Premium skorzystaj z sekcji Pomoc i wsparcie w ustawieniach albo skontaktuj się z zespołem Hoopzaro."
    },
    "en": {
      "question": "Where can I get help?",
      "answer": "If you experience problems with the app, your account or Premium access, visit Help and Support in Settings or contact the Hoopzaro team."
    }
  }
];
const features=[
 ["Simulation Lab","Simulation Lab","Symulacje wyników, rozkłady punktowe i scenariusze.","Score simulations, point distributions and scenarios.","flask"],
 ["Player Props","Player Props","Historia występów, statystyki i analiza Over/Under.","Game logs, statistics and Over/Under analysis.","target"],
 ["Projekcje zawodników","Player projections","Prognozy modelu i kontekst historyczny.","Model projections with historical context.","players"],
 ["Zaawansowane statystyki","Advanced statistics","Forma, trendy i kontekst drużyn.","Form, trends and team context.","performance"]
];
const escape=value=>String(value??"").replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
function icon(name){
 return '<i class="hz-offer-feature-icon" aria-hidden="true"><svg class="hz-ui-icon"><use href="#hz-icon-'+name+'"/></svg></i>';
}
function badgeIcon(name){
 return '<svg class="hz-ui-icon hz-offer-badge-icon" aria-hidden="true"><use href="#hz-icon-'+name+'"/></svg>';
}
function render(payload){
 const {t,language}=window.HoopzaroLocale;
 const pane=document.getElementById("hz-offer-content");
 const role=payload?.auth?.logged_in===true?payload.auth.role:"guest",premium=role==="premium"||role==="admin";
 if(pane.dataset.view===language+":"+role)return;
 pane.dataset.view=language+":"+role;
 const open=pane.querySelector("details[open]")?.dataset.faq;
 const featuresList=[...features.map(([pl,en])=>t(pl,en)),t("Scenariusze i analiza meczu","Scenarios and game analysis")];
 function plan(month){
   const name=month?t("Miesięczny","Monthly"):t("Tygodniowy","Weekly");
   const price=month?t("14,99 USD","$14.99"):t("5,99 USD","$5.99");
   const period=month?t("miesiąc","month"):t("tydzień","week");
   return  '<article class="hz-offer-plan '+(month?"monthly":"weekly")+'"><header><b aria-hidden="true">'+badgeIcon(month?"offer-crown":"bolt")+'</b><div><h2>Premium '+name+'</h2><p>'+
     escape(month?t("Miesiąc pełnego dostępu","Monthly access"):t("7 dni pełnego dostępu","7 days of full access"))+'</p></div>'+
     (month?'<span class="hz-offer-value">'+badgeIcon('star')+escape(t("Najlepsza wartość","Best value"))+'</span>':"")+'</header>'+
     '<p class="hz-offer-price"><strong>'+price+'</strong> / '+period+'</p>'+
     '<p class="hz-offer-saving">'+(month?t("8,97 USD mniej (37,4%) niż 4 płatności tygodniowe","Save $8.97 (37.4%) vs. 4 weekly payments"):
       t("4 × 5,99 USD = 23,96 USD (28 dni)","4 × $5.99 = $23.96 (28 days)"))+'</p>'+
     '<ul>'+featuresList.map(name=>'<li>'+escape(name==='Player Props'?t('Player Props bez limitu','Unlimited Player Props'):name)+'</li>').join("")+'</ul>'+
     (premium?"":'<button type="button" disabled title="'+t("Zakupy są obecnie niedostępne","Purchases are currently unavailable")+'">'+
       (month?t("Wybierz plan miesięczny","Choose Monthly"):t("Wybierz plan tygodniowy","Choose Weekly"))+'</button>')+
     '<small>'+badgeIcon("reload")+(month?t("Automatyczne odnowienie co miesiąc","Renews automatically every month"):
       t("Automatyczne odnowienie co tydzień","Renews automatically every week"))+'</small></article>';
 }
 const rows=[
  [t("Centrum NBA i Terminarz","NBA Home and Schedule"),"✓","✓"],
  [t("Podstawowe dane drużyn i zawodników","Basic team and player data"),"✓","✓"],
  ["Player Props",t("1 analiza dziennie","1 analysis per day"),t("Bez limitu","Unlimited")],
  ...(featuresList.filter(name=>name!=="Player Props").map(name=>[name,"—","✓"]))
 ];
 pane.innerHTML='<header class="hz-offer-head"><span class="hz-offer-gem" aria-hidden="true">'+badgeIcon("offer-crown")+'</span><div><div>HOOPZARO <span>PREMIUM</span></div><h1>'+
  (role==="admin"?t("Administrator","Administrator"):premium?t("Aktywny dostęp Premium","Premium access active"):t("Odblokuj pełny potencjał","Unlock everything in"))+(premium?'':' <em>Hoopzaro</em>')+'</h1><p>'+
  (role==="admin"?t("Pełny dostęp Premium bez opłat i subskrypcji.","Full Premium access without a paid subscription."):
   premium?t("Wszystkie funkcje Premium są dostępne na Twoim koncie.","Your account includes all Premium features."):
   role==="free"?t("Konto Free · 1 analiza Player Props dziennie. Zakup planów jest obecnie niedostępny.","Free account · 1 Player Props analysis per day. Purchases are currently unavailable."):
   t("Zaloguj się, aby sprawdzić dostęp.","Sign in to check access."))+
  '</p></div><div class="props-orbit" aria-hidden="true"></div></header>'+
  '<div class="hz-offer-strip">'+[features[0],features[3],features[2],features[1]].map(([pl,en,,,symbol])=>
    '<span>'+icon(({target:'bolt',players:'target'})[symbol]||symbol)+t(...(symbol==="target"?["Player Props bez limitu","Unlimited Player Props"]:[pl,en]))+'</span>').join("")+'</div>'+
  '<div class="hz-offer-plan-grid">'+plan(false)+plan(true)+
  '<section class="hz-offer-benefits"><h2>'+t("Co zyskujesz w Premium?","What comes with Premium?")+'</h2>'+
  features.map(([pl,en,desc,descEn,symbol])=>'<article>'+icon(symbol==='target'?'bars':symbol)+'<b>'+t(pl,en)+'</b><p>'+t(desc,descEn)+'</p></article>').join("")+'</section></div>'+
  '<div class="hz-offer-details"><section class="hz-offer-compare"><h2>'+icon("stack")+t("Porównaj dostęp","Compare access")+
  '</h2><table><thead><tr><th scope="col">'+t("Funkcjonalność","Feature")+'</th><th scope="col"><span>Free</span></th><th scope="col"><span>Premium</span></th></tr></thead><tbody>'+
  rows.map(([name,...cells])=>'<tr><th scope="row">'+escape(name)+'</th>'+
    cells.map(value=>'<td>'+(value==="✓"?'<span class="hz-available" aria-label="'+t("Dostępne","Included")+'">✓</span>':escape(value))+'</td>').join("")+'</tr>').join("")+
  '</tbody></table></section><section class="hz-offer-faq"><h2>'+icon("chat")+t("Najczęstsze pytania","Frequently asked questions")+'</h2>'+
  faq.map((row,i)=>'<details name="hoopzaro-premium-faq" data-faq="'+i+'"'+(String(i)===open?" open":"")+'><summary>'+
     escape(row[language].question)+'</summary><p>'+escape(row[language].answer)+'</p></details>').join("")+'</section></div>'+
  '<footer class="hz-offer-footer"><span role="status">'+icon("shield")+(premium?t("Pełny dostęp do analiz","Full access to analytics"):
     t("Zakup w tym środowisku jest niedostępny","Purchases are unavailable in this environment"))+'</span>'+
  '<button type="button" data-hz-premium-support="privacy">'+icon("list")+t("Prywatność","Privacy")+'</button>'+
  '<button type="button" data-hz-premium-support="support">'+icon("headphones")+t("Pomoc i wsparcie","Help and support")+'</button><b>HOOP<em>ZARO</em> · NBA ANALYTICS</b></footer>';
}
window.HoopzaroOffer={render};
})();
