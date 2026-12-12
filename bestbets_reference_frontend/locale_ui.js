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
 ["Wyczyść wyszukiwanie","Clear search"],["Szukaj zawodnika...","Find a player…"],["Szukaj zawodnika…","Find a player…"],
 ["Pełny raport","Full report"],
 ["Otwórz Premium","Open Premium"],
 ["Zamknij okno Premium","Close Premium dialog"],
 ["Zobacz plany Premium","View Premium plans"],
 ["Przejdź do Ustawień","Open Settings"],
 ["Otwórz testowy Stripe","Open Stripe test checkout"],
 ["Testowa płatność Stripe. Cena w środowisku testowym może się różnić od oferty.","Stripe test checkout. Test pricing can differ from the offer."],
 ["Płatności są w przygotowaniu. Zaloguj się w Ustawieniach, aby sprawdzić dostęp.","Payments are being prepared. Sign in through Settings to check access."],
 ["Przejdź na","Upgrade to"],
 ["Wykorzystano dzisiejszą analizę Free. Limit odnowi się o północy czasu warszawskiego.","You used today's Free analysis. Your allowance resets at midnight Warsaw time."],
 ["Zaloguj się w Ustawieniach, aby skorzystać z analizy Free.","Sign in through Settings to use your Free analysis."],
 ["◈ Zobacz prognozę w Simulation Lab","◈ View projection in Simulation Lab"],
 ["Obrona całej drużyny · bez rankingu pozycji","Team defense · no position rankings"],
 ["Brak potwierdzonych występów domowych dla wybranego rynku.","No verified home appearances for this market."],
 ["Brak potwierdzonych występów wyjazdowych dla wybranego rynku.","No verified away appearances for this market."],
 ["Brak występów dla tego rynku i linii.","No appearances for this market and line."],
 ["HOOPZARO · Statystyki historyczne NBA / ESPN · nie są gwarancją przyszłego wyniku.","HOOPZARO · Historical NBA / ESPN data · future results may differ."],
 ["Kolejność wg % zwycięstw · ESPN","Ranked by win percentage · ESPN"],
 ["Poprzedni miesiąc","Previous month"],
 ["Następny miesiąc","Next month"],
 ["Poprzedni dzień","Previous day"],
 ["Następny dzień","Next day"],
 ["Zamknij kalendarz","Close calendar"],
 ["Pn","Mon"],
 ["Wt","Tue"],
 ["Śr","Wed"],
 ["Cz","Thu"],
 ["Pt","Fri"],
 ["So","Sat"],
 ["Nd","Sun"],
 ["SKUTECZNOŚĆ ZA 3","3-POINT PERCENTAGE"],
 ["MECZÓW","GAMES"],
 ["Średnie z potwierdzonych występów · nie są prognozą.","Averages from verified games · historical data."],
 ["3PA = próby za 3 na mecz · 3P% = celne trójki / próby","3PA = three-point attempts per game · 3P% = made threes / attempts"],
 ["Chcesz przeanalizować kolejny mecz?","Want to analyze another game?"],
 ["Otwórz Player Props","Open Player Props"],
 ["✦ WYRÓŻNIONA DRUŻYNA","✦ FEATURED TEAM"],
 ["Bezpłatny dostęp administracyjny.","Complimentary administrator access."],
 ["Symulacja Monte Carlo · prognoza, nie wynik na żywo","Monte Carlo simulation · model projection"],
 ["Śr.","Avg."],
 ["Suma punktów","Total points"],
 ["Σ Suma punktów","Σ Total points"],
 ["Zwycięzca (proj.)","Projected winner"],
 ["Prognozy warunkowe · jeśli zawodnik wystąpi","Conditional projections · if the player appears"],
 ["PROGNOZA WARUNKOWA · zakładamy występ; nie mamy aktualnego potwierdzenia składu","CONDITIONAL PROJECTION · assumes the player appears · current lineup unconfirmed"],
 ["Próba ESPN","ESPN sample"],
 ["PRA = średnie PTS + REB + AST. Wykresy i over to wyłącznie wcześniejsze mecze ESPN.","PRA = average PTS + REB + AST. Charts and over rates use previous ESPN games."],
 ["⚠ PROGNOZY WARUNKOWE · Statusy występów niepotwierdzone. Wartości zakładają, że zawodnik wystąpi. Weryfikuj skład przed meczem.","⚠ CONDITIONAL PROJECTIONS · Availability is unconfirmed. Values assume the player appears. Check the lineup before tip-off."],
 ["= wyłącznie wcześniejsze, zweryfikowane występy ESPN. To nie są losowania zawodnika w Monte Carlo. PRA = suma prognoz PTS + REB + AST.","= previous, verified ESPN appearances. The charts use observed games. PRA = projected PTS + REB + AST."],
 ["Forma drużyn (L10)","Team form (L10)"],
 ["1 dzień","1 day"],
 ["2 dni","2 days"],
 ["Źródło: NBA / ESPN · model eksperymentalny, nieskalibrowane prawdopodobieństwa","Source: NBA / ESPN · experimental model with uncalibrated probabilities"],
 ["Sprawdź Premium ›","Explore Premium ›"],
 ["Zmodyfikuj założenia modelu, a następnie przelicz wariant. To analiza warunkowa, nie oficjalna prognoza przyszłego tempa lub składu.","Adjust the model inputs and run the variant. The analysis is conditional on the selected pace and lineup assumptions."],
 ["Dostosuj kluczowe założenia meczu i sprawdź wpływ na prognozę.","Adjust key game assumptions to see how they change the projection."],
 ["Zmiany tempa i ofensywy to hipotetyczne założenia użytkownika, nie potwierdzone statystyki NBA. Moduł Player Minutes jest oddzielny i","Pace and offense changes are hypothetical inputs. Player Minutes runs separately and"],
 ["nie przelicza wyniku zespołowego.","leaves the projected team score unchanged."],
 ["Zmiana średniej sumy punktów:","Change in average total points:"],
 ["Zmień założenie i kliknij Przelicz 5 000 symulacji.","Change an assumption and select Run 5,000 simulations."],
 ["Wariant warunkowy · 5 000 losowań na dostępny wariant · prawdopodobieństwa są nieskalibrowane, nie są kursami bukmachera.","Conditional variant · 5,000 draws per available variant · uncalibrated model probabilities."],
 ["Przelicz scenariusz, aby otrzymać uzasadnienie.","Run the scenario to see the explanation."],
 ["Wpływ tempa i ofensywy","Effects of pace and offense"],
 ["Bazowy rozkład · nowy po przeliczeniu","Baseline distribution · variant available after a run"],
 ["✚ Injury Watch · skład i kontuzje","✚ Injury Watch · roster and injuries"],
 ["↻ Odśwież ESPN","↻ Refresh ESPN"],
 ["BRAK ŚWIEŻEGO ODCZYTU","NO FRESH REPORT"],
 ["Brak aktualnych danych ESPN dla tego meczu. Brak wpisu o zawodniku nie oznacza, że jest zdrowy.","There is no current ESPN report for this game. Check player availability before tip-off."],
 ["Wpisy ESPN są nieoficjalne i mogą się zmieniać. Brak wpisu nie potwierdza dostępności zawodnika. V7.2 i V7.4 nie zmieniają prognozy na podstawie tych statusów; ewentualna ograniczona korekta OUT dotyczy tylko V7.5 i wyłącznie świeżego raportu.","ESPN statuses are unofficial and may change. Check player availability before tip-off. Only V7.5 can apply a limited OUT adjustment from a fresh report."],
 ["Co naprawdę wpływa na prognozę meczu?","What drives the game projection?"],
 ["V7.5 · Korekty wyliczone względem modelu V7.4. Użyto świeżego raportu ESPN w chwili symulacji.","V7.5 · Adjustments relative to V7.4. A fresh ESPN report was available at simulation time."],
 ["Źródła rzeczywiście użyte w analizie","Sources used in this analysis"],
 ["NBA Advanced (obie drużyny)","NBA Advanced (both teams)"],
 ["Dane NBA Advanced obu drużyn uwzględnione w kontekście","NBA Advanced data for both teams included"],
 ["GOŚCIE · HISTORIA ESPN","AWAY · ESPN HISTORY"],
 ["GOSPODARZE · HISTORIA ESPN","HOME · ESPN HISTORY"],
 ["Wpływ udokumentowanych czynników na średnią V7.4, w punktach.","Effects of verified factors on the V7.4 average, in points."],
 ["Łącznie względem bazowej średniej V7.4","Total compared with the V7.4 average"],
 ["Śr. punkty zdobyte","Average points scored"],
 ["Śr. punkty stracone","Average points allowed"],
 ["Śr. różnica punktów","Average scoring margin"],
 ["Śr. zdobyte na wyjeździe / u siebie","Average points scored away / home"],
 ["Śr. stracone na wyjeździe / u siebie","Average points allowed away / home"],
 ["OFFRTG · na 100 posiadań","OFFRTG · per 100 possessions"],
 ["DEFRTG · na 100 posiadań (niższe = lepiej)","DEFRTG · per 100 possessions (lower is better)"],
 ["To nie są prognozy ani modelowane prawdopodobieństwa.","The chart describes observed results."],
 ["Pobieranie projekcji zawodników z ESPN…","Loading player projections based on ESPN data…"],
 ["Logowanie Premium nie jest skonfigurowane","Premium sign-in is unavailable"],
 ["Konto FREE — sprawdź rolę w Ustawieniach","Free account · check access in Settings"],
 ["Zaloguj się, aby odblokować Premium","Sign in to unlock Premium"],
 ["Trwa obliczanie modelu","Running the simulation"],
 ["Przelicz scenariusz w Premium ›","Run scenario with Premium ›"],
 ["Dane dostępne w Premium","Data available with Premium"],
 ["Projekcje PTS, REB i AST są dostępne w Premium.","PTS, REB and AST projections are available with Premium."],
 ["Faworyt","Projected favorite"],
 ["Atak kontra obrona","Offense vs. defense"],
 ["Ryzyko prognozy","Forecast uncertainty"]
]);
const dynamic=[
 [/^Statystyki zawodników · sezon (.*)$/,"Player stats · $1 season"],
 [/^NBA (\S+) · (\d+) zweryfikowanych występów(.*)$/,"NBA $1 · $2 verified appearances$3"],
 [/^(.*) · (\d+) spotk\. · (\d+) zakończonych · (\d+) na żywo · (\d+) zaplanowanych$/,"$1 · $2 games · $3 final · $4 live · $5 scheduled"],
 [/^Wyświetlono (\d+) z (\d+) zawodników$/,"Showing $1 of $2 players"],
 [/^Ostatnie występy: (\d+)$/,"Recent appearances: $1"],
 [/^Analiza drużyny · (.+)$/,"Team analysis · $1"],
 [/^(\d+) zespołów · ★ (.*) ulubione$/,"$1 teams · ★ $2 favorites"],
 [/^Witaj, (.*)\. Masz bezpłatny, pełny dostęp do narzędzi Premium\.$/,"Welcome, $1. You have complimentary access to all Premium tools."],
 [/^V7\.5 · PEŁNY KONTEKST(?: \(BADAWCZY\))?$/,"V7.5 · FULL CONTEXT"],
 [/^V7\.4 · FORMA \+ KONTEKST(?: \(BADAWCZY\))?$/,"V7.4 · FORM + CONTEXT"],
 [/^Przedział 80%: (.*) pkt$/,"80% interval: $1 points"],
 [/^Pokaż wszystkich zawodników \((\d+)\) ▾$/,"Show all $1 players ▾"],
 [/^([A-Z]{3}) · JEŚLI ZAGRA$/,"$1 · IF AVAILABLE"],
 [/^ESPN · (\d+) meczów · tylko historia$/,"ESPN · $1 games · historical data"],
 [/^Push: (\d+) · wyłącznie historia ESPN$/,"Push: $1 · verified ESPN history"],
 [/^(\d+) występów$/,"$1 appearances"],
 [/^Rozkład historyczny — punkty · (.+)$/,"Historical scoring distribution · $1"],
 [/^Średnia punktów · (L\d+)$/,"Average points · $1"],
 [/^Średnia straconych · (L\d+)$/,"Average points allowed · $1"],
 [/^Forma (L\d+): ([A-Z]{3}) (\d+) meczów · ([A-Z]{3}) (\d+) meczów; wyłącznie zakończone spotkania sprzed rozpoczęcia wybranego meczu\.$/,"Form $1: $2 $3 games · $4 $5 games · final games before tip-off."],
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
