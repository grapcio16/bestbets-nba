(function(){
"use strict";
const entries=new Map([
 ["Wszystko, co ważne dzisiaj","Everything that matters today"],
 ["Mecze na żywo i wkrótce","Live and upcoming games"],
 ["Mecze dnia","Games of the day"],["Terminarz ›","Schedule ›"],["Dzisiaj","Today"],
 ["Najbliższy mecz","Next available game"],["Najlepsze występy","Top performances"],
 ["Historyczne statystyki, nie prognozy","Historical stats, not forecasts"],
 ["Forma drużyn","Team form"],["Obserwowani zawodnicy","Followed players"],
 ["Pełny raport ›","Full report ›"],["Wybierz ▾","Choose ▾"],
 ["Zarządzaj listą ›","Manage list ›"],["Pełny dostęp do analiz","Full analysis access"],
 ["Zaloguj się do analiz","Sign in for analysis"],["Dostęp do analiz","Analysis access"],
 ["Limit Free niedostępny","Free allowance unavailable"],["Sprawdzanie limitu Free…","Checking Free allowance…"],
 ["Kierunek","Direction"],["Linia","Line"],["Zakres spotkań","Game window"],
 ["Miejsce spotkań","Venue"],["Wybierz analizę","Choose a stat"],["Wszystkie","All"],
 ["Sezon","Season"],["Średnie wartości","Averages"],["śr. sezonowa","season average"],
 ["Historyczna skuteczność","Historical hit rate"],["☆ Moja lista","☆ My watch list"],["Filtry","Filters"],
 ["Prawdziwe dane NBA / ESPN · bez przykładowych statystyk","Verified NBA / ESPN data"],
 ["Wyszukaj zawodnika i linię, aby zobaczyć analizę.","Select a player and set a line to view the analysis."],
 ["Wpisz zdarzenie w wyszukiwarce","Search for a player"],
 ["Brak potwierdzonych danych rywala","Opponent data unavailable"],
 ["Rywal do potwierdzenia","Opponent pending"],
 ["Wszystkie mecze NBA · Wyniki na żywo · Statystyki","All NBA games · Live scores · Statistics"],
 ["Kalendarz","Calendar"],["Na żywo","Live"],["Nadchodzące","Upcoming"],
 ["Zakończone","Final"],["★ Ulubione","★ Favorites"],["MECZ DNIA","GAME OF THE DAY"],
 ["Konferencja Wschodnia","Eastern Conference"],["Konferencja Zachodnia","Western Conference"],
 ["Zobacz całość ›","Full standings ›"],["Pokaż mniej ↑","Show less ↑"],
 ["Powrót do terminarza","Back to schedule"],["Ostatnie mecze","Recent games"],
 ["Mecz jeszcze się nie rozpoczął","Tip-off is still ahead"],
 ["Brak potwierdzonych spotkań","No verified fixtures"],
 ["Koniec","Final"],["Początek","Tip-off"],["Przełożony","Postponed"],["Odwołany","Canceled"],["Zawieszony","Suspended"],
 ["Szukaj zawodnika NBA","Find an NBA player"],["Wyszukaj mecz NBA","Find an NBA game"],
 ["Wyszukaj drużynę lub mecz…","Find a team or game…"],["Wyszukaj drużynę…","Find a team…"],
 ["Zawodnicy NBA","NBA players"],["Zawodnicy","Players"],["Drużyny","Teams"],["Symulacje","Simulations"],
 ["Terminarz","Schedule"],["Ustawienia","Settings"],["Centrum","Home"],
 ["Drużyna","Team"],["DRUŻYNA","TEAM"],["ZAWODNIK","PLAYER"],["Pozycja","Position"],
 ["☆ Obserwowani","☆ Followed"],["☆ Obserwowane","☆ Followed"],
 ["Odśwież","Refresh"],["Wszystkie drużyny","All teams"],["Sortuj","Sort"],
 ["Sortowanie zawodników","Player sorting"],["Sortowanie drużyn","Team sorting"],
 ["Domyślnie","Default"],["Nazwa","Name"],["Wschód","East"],["Zachód","West"],
 ["Poznaj wszystkie 30 zespołów","Explore all 30 teams"],["Konferencja:","Conference"],
 ["Pełna analiza ›","Full analysis ›"],["Analiza ›","Analysis ›"],["Bilans:","Record"],
 ["Trend punktowy","Scoring trend"],["Kluczowe wskaźniki","Key metrics"],
 ["Dane historyczne","Historical data"],["Średnia PTS · ostatnie występy","Average PTS · recent appearances"],
 ["Wyłącznie zakończone mecze sprzed tip-off · ESPN","Final games before tip-off only · ESPN"],
 ["Konto, dostęp, preferencje i bezpieczeństwo","Account, access, preferences and security"],
 ["Profil konta","Account profile"],["Plan i dostęp","Plan and access"],["Preferencje aplikacji","App preferences"],
 ["Powiadomienia","Notifications"],["Prywatność i zgody","Privacy and consent"],["Bezpieczeństwo","Security"],
 ["Pomoc i wsparcie","Help and support"],["Zarządzaj kontem ›","Manage account ›"],["Wyloguj się","Sign out"],
 ["Język aplikacji","App language"],["Język","Language"],["Strefa czasowa","Time zone"],
 ["Wygląd","Appearance"],["Ciemny","Dark"],["Sesja","Session"],["Logowanie","Sign-in"],
 ["Logowanie aktywne","Signed in"],["Dostawca logowania","Identity provider"],
 ["Ulubione drużyny","Favorite teams"],["Mecze i kontuzje","Games and injuries"],
 ["Aktualizacje","Updates"],["Analityka","Analytics"],["Prywatność","Privacy"],
 ["Wnioski dotyczące danych","Data requests"],["Informacje o danych","Data information"],
 ["Planowane","Planned"],["Planowana","Planned"],["W przygotowaniu","Coming later"],
 ["Informacje","Information"],["Kontakt","Contact"],["Szczegóły","Details"],["Szczegóły ›","Details ›"],
 ["Pełny","Full"],["Dostęp","Access"],["Poziom dostępu","Access level"],
 ["Twój plan","Your plan"],["Moduły","Modules"],["Aktywne","Active"],
 ["Administrator","Administrator"],["ADMINISTRATOR · PREMIUM","ADMINISTRATOR · PREMIUM"],
 ["Gość","Guest"],["GOŚĆ","GUEST"],["Czas trwania sesji","Session duration"],
 ["Centrum pomocy","Help center"],["FAQ i odpowiedzi","FAQ and answers"],
 ["Kontakt z zespołem","Contact our team"],["Zgłoś problem","Report an issue"],
 ["Pomoc techniczna","Technical support"],["Masz pytania lub potrzebujesz pomocy?","Questions or need help?"],
 ["Ustawienia konta","Account settings"],["Data spotkania","Game date"],
 ["Wybór spotkania","Choose a game"],["Wybierz mecz","Choose a game"],
 ["Model symulacji","Simulation model"],["LICZBA SYMULACJI","SIMULATION RUNS"],
 ["Zaawansowane symulacje i projekcje NBA","Advanced NBA simulations and projections"],
 ["Wyniki i rozkłady","Results and distributions"],["Projekcje zawodników","Player projections"],
 ["Scenariusze","Scenarios"],["Analiza meczu","Match intelligence"],["Porównanie drużyn","Team comparison"],
 ["PROJEKTOWANY WYNIK","PROJECTED SCORE"],["SZANSE","WIN"],
 ["WYGRANEJ","PROBABILITY"],["Rozkład punktów meczu","Game point distribution"],
 ["Zakres punktowy","Point range"],["Szansa, że wynik zmieści się w wybranym przedziale.","Probability of a result within this interval."],
 ["Od","From"],["Do","To"],["MECZ","GAME"],["GOŚCIE","AWAY"],["GOSPODARZE","HOME"],
 ["GOSP.","HOME"],["Obie drużyny","Both teams"],["Średnia punktów","Average points"],
 ["Tempo i zmienność","Pace and variance"],["Tempo i zmienność spotkania","Game pace and variance"],
 ["Odpoczynek i składy","Rest and lineups"],["Tempo gry","Game pace"],
 ["Gotowe scenariusze","Scenario presets"],["Resetuj","Reset"],["Przelicz 5 000 symulacji","Run 5,000 simulations"],
 ["Scenariusze meczu","Match scenarios"],["Porównanie scenariuszy","Scenario comparison"],
 ["Model bazowy","Baseline model"],["Nowy scenariusz","New scenario"],["Wskaźnik","Metric"],["Zmiana","Change"],
 ["Korekta minut","Minutes adjustment"],["Oblicz projekcję","Calculate projection"],
 ["Injury Watch · skład i kontuzje","Injury Watch · roster and injuries"],
 ["Zmienność wyników","Outcome variance"],["Składniki modelu","Model inputs"],
 ["Kontekst przedmeczowy","Pregame context"],["Próba drużyny przed meczem","Pregame sample"],
 ["Forma ostatnich 10 meczów","Form over the last 10 games"],["Śr. zdobyte punkty · L10","Points scored · L10 average"],
 ["Śr. stracone punkty · L10","Points allowed · L10 average"],["Mecze na wyjeździe","Away games"],
 ["Mecze u siebie","Home games"],["Odpoczynek przed meczem","Rest before tip-off"],
 ["Metodologia próby","Sample methodology"],["Próba zmienności punktów","Scoring variance sample"],
 ["Zweryfikowane mecze przed tip-off","Verified pregame fixtures"],["Źródło modelu","Model source"],
 ["Historia dostępna w chwili prognozy","History available at forecast time"],
 ["Rozbicie korekt średniej liczby punktów","Mean score adjustment breakdown"],
 ["Dom / wyjazd","Home / away"],["Odpoczynek / B2B","Rest / back-to-back"],
 ["Przedział 80%","80% interval"],["Odchylenie ≈","Std. deviation ≈"],
 ["Dom kontra wyjazd","Home vs away"],["Forma punktowa drużyn","Team scoring form"],
 ["Profil drużyn","Team profile"],["Statystyka","Statistic"],["STATYSTYKA","STATISTIC"],
 ["Zdobyte","Scored"],["Stracone","Allowed"],["Różnica","Margin"],["Wygrane","Wins"],
 ["Atak","Offense"],["Obrona","Defense"],["Dostępne","Available"],["Brak danych","Data unavailable"],
 ["Pobieranie zweryfikowanych danych modelu…","Loading verified model data…"],
 ["Wybierz zawodnika.","Select a player."],["Pokaż wszystkich zawodników","Show all players"],
 ["Zwiń listę","Collapse list"],["Brak potwierdzonej próby do wykresu.","No verified sample for this chart."],
 ["Zamknij","Close"],["Rozumiem","Got it"],["Zastosuj","Apply"],
 ["Wróć do Player Props","Back to Player Props"],["Zwiększ linię","Increase line"],["Zmniejsz linię","Decrease line"],
 ["Wyczyść wyszukiwanie","Clear search"],["Szukaj zawodnika...","Find a player…"],["Szukaj zawodnika…","Find a player…"]
]);
const dynamic=[
 [/^Dostępne analizy Free: (\d+) \/ 1$/,"Free analyses available: $1 / 1"],
 [/^LISTA ZAWODNIKÓW(.*)$/,"PLAYER LIST$1"],
 [/^Pokaż wszystkich zawodników \((\d+)\)$/,"Show all players ($1)"],
 [/^(\d+) projekcji$/,"$1 projections"],
 [/^Bilans sezonu: (.*)$/,"Season record: $1"],
 [/^Zaobserwowane: (\d+) \/ (\d+) meczów$/,"Observed: $1 / $2 games"],
 [/^Historyczne Over \/ Under (.*)$/,"Historical Over / Under $1"],
 [/^Forma historyczna — punkty$/,"Historical form — points"],
 [/^Średnie punkty$/,"Scoring averages"]
];
function en(value){
 const trimmed=value.trim();
 if(!trimmed)return value;
 let translated=entries.get(trimmed);
 if(translated===undefined){
  const found=dynamic.find(([pattern])=>pattern.test(trimmed));
  if(found)translated=trimmed.replace(...found);
 }
 return translated===undefined?value:value.replace(trimmed,translated);
}
const nodes=new WeakMap(),attrs=new WeakMap();
const names=["aria-label","placeholder","title"];
function update(node,tag,key,store,apply){
 const value=key?node.getAttribute(key):node.nodeValue;
 if(value==null)return;
 const previous=store.get(tag);
 const source=previous?.translated===value?previous.source:value;
 const translated=en(source);
 const expected=window.HoopzaroLocale.language==="en"?translated:source;
 if(value!==expected){
    store.set(tag,{source,translated:expected});
    apply(expected);
 }else if(previous?.translated!==value)store.delete(tag);
}
function visit(root){
 if(root.nodeType===3){
   if(root.parentElement?.closest("script,style,svg defs,textarea,[contenteditable]"))return;
   update(root,root,null,nodes,value=>{root.nodeValue=value;});
   return;
 }
 if(root.nodeType!==1||root.matches("script,style,textarea,[contenteditable]"))return;
 let state=attrs.get(root);
 if(!state){state=new Map();attrs.set(root,state);}
 for(const key of names)update(root,key,key,state,value=>root.setAttribute(key,value));
 for(const child of root.childNodes)visit(child);
}
const observer=new MutationObserver(records=>{
 if(window.HoopzaroLocale.language!=="en")return;
 for(const record of records){
   if(record.type==="childList"){for(const node of record.addedNodes)visit(node);}
   else visit(record.target);
 }
});
observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:names});
window.addEventListener("hoopzaro:language",()=>visit(document.body));
if(window.HoopzaroLocale.language==="en")visit(document.body);
})();
