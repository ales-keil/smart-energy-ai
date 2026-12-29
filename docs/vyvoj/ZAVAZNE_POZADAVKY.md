# Závazné požadavky a akceptace — živý registr

## REQ-1411-RELEASE-20261228 · vydáno 28. 12. 2026 · 8/8

Požadavek na stabilní vydání splněn. [Latest v1.4.11](https://github.com/ales-keil/smart-energy-ai/releases/tag/v1.4.11), [publikace](https://github.com/ales-keil/smart-energy-ai/actions/runs/52269777563) a [výsledky kontrol](PREDANI.md). Ověřena shoda tagu, main a manifestu, přímá aktualizace z 1.4.10 i příslušné technické kontroly. Zůstává fyzická akceptace a dvě dřívější výhrady katalogu HACS.

## REQ-1411-RELEASE-20261228 · blok 08/08 · 28. 12. 2026

Vlastník požádal o provedení posledního [bloku 08](PLAN_SOUBEH_PREDEHREV_20261222.md) a rovnou výslovně schválil publikaci. Následující opravná verze je 1.4.11. Vydat standardní GitHub Latest z ověřeného main pro aktualizaci přes nativní Marketplace. Bez meziverze a změny distribuční cesty. Ověřit regresní testy, prohlížeč, Hassfest, zátěž úložiště, čisté HA Core a přímý přechod z 1.4.10. Následně ověřit shodu tagu, manifestu a zveřejněného vydání. Fyzickou zkoušku oddělit od CI.

## REQ-REGRESE-07-20261228 · blok 07/08 · 28. 12. 2026

Na žádost vlastníka pokračovat dalším blokem [plánu z 22. 12.](PLAN_SOUBEH_PREDEHREV_20261222.md) doplněny [povinné regrese](../../test_night_regression.py). Samostatně ověřit čekání na FAST a odběr, všechny cílové stavy EV, vlastnictví a obnovu šesti programů, proudy, konce NT, výpadky měření, přepočet, předehřev a konkrétní důvody v historii i exportech. Při 18 000 W se regulace nespustí. Až po překročení lze při souběhu omezit nabíjení baterie nejvýše na 5 000 W. Při zbytkovém překročení s nulovým nabíjením pouze záznam a upozornění. Rozsah oprav je omezen na prokázanou ztrátu příčiny v diagnostice. Stav fyzického ověření a výsledky jsou v [předání](PREDANI.md).

## REQ-PREHEAT-06-20261228 · blok 06/08 · 28. 12. 2026

Pokyn vlastníka pokračovat dalším blokem [plánu z 22. 12.](PLAN_SOUBEH_PREDEHREV_20261222.md). [Předehřev auta](../../custom_components/energie_ai_sim/preheat.py) musí fungovat v NT i VT při 100 % a nulovém odběru, čekat na připojení, respektovat sezónní rezervu a předat FAST běžnému požadavku bez zbytečného STOP. Bez časovače, plánování a povelu klimatizaci. Vypnutí ani změna sezóny nesmějí smazat plán baterie. Platí ochrany, centrální STOP a měřené limity bloku 04. Výchozí Zimní je technická volba. Po restartu je předehřev vypnutý. [Testy](../../test_preheat.py) doplňuje samostatné ověření na skutečném zařízení, které zatím neproběhlo.

## REQ-DIAG-05-20261227 · blok 05/08 · 27. 12. 2026

Na pokyn vlastníka pokračovat dalším blokem [plánu z 22. 12.](PLAN_SOUBEH_PREDEHREV_20261222.md) doplněna [diagnostika](../../DIAGNOSTIKA.md) pro Zappi, Deye, Grid, změny plánu a upozornění. Bez změn řízení, uživatelských limitů a vydané verze.

Ověřit samostatné potvrzení režimu a odběru, důvod STOP při dosažení cíle, alarmu i centrálním STOP. U každé regulace porovnat původní hodnoty, požadavek a odečty šesti TOU i obou proudů. Po zavření oznámení zachovat obsah v soukromé diagnostice. Při výjimce ověřit místo vzniku a očištěný traceback v ZIP, v reportu pro GitHub jen bezpečné kódy a hodnoty. [Testy](../../test_decision_evidence.py) · [předání](PREDANI.md).

## REQ-GRID-04-20261227 · blok 04/08 · 27. 12. 2026

Vlastník zadal další blok [plánu](PLAN_SOUBEH_PREDEHREV_20261222.md) a potvrdil výchozí hodnoty 18 000 W pro celkový odběr a 5 000 W pro domácí baterii při omezeném souběhu. Nahrazují původní ilustrační hodnoty 17 200 a 3 000 W. [Nastavení](../../custom_components/energie_ai_sim/setting_limits.py) umožní celé W v rozsahu 1 000–30 000 pro Grid a 0–15 000 pro baterii. Stávající volby zachovat. Hodnoty musí odpovídat konkrétní přípojce.

Akceptace při neaktivní regulaci a 18 000 W nevyžaduje žádný zásah do proudů. Při 18 001 W a souběhu lze použít nejvýše 5 000 W podle rezervy, plánu, měniče a BMS. Bez EV se speciální strop nepoužije. Při nulové rezervě pozastavit nabíjení baterie a upozornit na zbývající překročení. Kvůli odběru neomezovat auto ani neposílat STOP. Po stabilizaci obnovit výkon a původní proudy. [Implementace](../../custom_components/energie_ai_sim/grid_control.py) · [panel](../../custom_components/energie_ai_sim/frontend/panel.js) · [testy](../../test_grid_control.py) · [předání a stav ověření](PREDANI.md). Fyzická zkouška dosud neproběhla.

## REQ-DEYE-03-20261227 · ověření Deye a šesti programů

27. 12. 2026 vlastník zadal blok 03 [schváleného plánu](PLAN_SOUBEH_PREDEHREV_20261222.md). Ověřit napojení Deye, skutečné hodnoty, omezení výkonu a proudu, platnost TOU, správný cíl a čas dle HDO či ručního okna. Zachovat zálohu do potvrzení obnovy a při rozporu rozlišit vlastní zápis, návrat původní hodnoty a cizí změnu. Realizace a rozsah fyzického ověření jsou v [předání](PREDANI.md).

## REQ-SOUBEH-02-20261227 · předání řízení Deye a Zappi

27. 12. 2026 vlastník zadal druhý blok [plánu po 1.4.10](PLAN_SOUBEH_PREDEHREV_20261222.md). Zachovat schválený vlastní i ruční plán, souběžné požadavky, původní zálohy a ochrany. Připojení EV, vlastní limit vozu, SOC a samostatné cíle a konce obou akcí rozhodují o vlastnictví. Lokální chyba jednoho zařízení nemá zablokovat druhé. Centrální STOP, společná rizika a priorita ručního prodeje zůstávají nadřazené.

Implementace na vývojové větvi nahrazuje staré očekávání cyklu STOP/FAST při přidání baterie a vypnutí Grid při každém odchodu EV. Při shodném platném programu a bezpečných měřeních se mění jen potřebné registry. Kontroly zahrnují oba směry předání a pořadí spuštění, výpadek potvrzení, odpojení, oba cíle, souběh v NT, různé časy konce, alarm a restart. [Testy](../../test_coexistence.py) · [technické podmínky](ZNALOSTI.md) · [výsledky](PREDANI.md).

## REQ-ZAPPI-01-20261227 · přechody Zappi

27. 12. 2026 vlastník zadal první blok [plánu po 1.4.10](PLAN_SOUBEH_PREDEHREV_20261222.md). Zachovat ochrany Deye a centrální STOP. Potvrzení režimu vyžaduje nový údaj Zappi. Samotné watty nestačí. Při opožděném FAST znovu ověřit aktuální stav před opakováním i před ukončením. Zachovat nejvýše 3 pokusy po 180 s dle REQ-PARITY-MODES. Teprve potvrzením FAST začít nezávislých 180 s na odběr. Při 0 W ověřit požadavek, připojení a SOC, zaznamenat důvod a ponechat FAST, pokud trvají podmínky. Zapsat i důvod STOP.

Implementováno na vývojové větvi. Akceptační scénáře zahrnují 35/70/150/180 s, pozdní potvrzení, měření bez FAST, timeout bez cyklení, odpojení, dosažení cíle, alarm a STOP. [Testy](../../test_zappi_transitions.py) · [stav ověření](PREDANI.md).

## REQ-1410-NT-20261221 · návrat časových registrů Deye

21. 12. 2026, vlastník po diagnostice verze 1.4.9 výslovně schválil opravu a přímé stabilní vydání 1.4.10 Latest. Při nabíjení Baterií AI v NT ověřit nové odečty šesti časů a jejich trvání. Při doloženém návratu časů na původní hodnoty obnovit zařízení bezpečnou posloupností, omezeně zopakovat konfiguraci dle aktuálního plánu a ověřit příkon. Při opakovaném selhání upozornit na telefon s názvy registrů. Zachovat ochrany, STOP a odlišit jiné změny registrů. Akceptace zahrnuje původní časy programů 1, 3, 5 a 6 z incidentu, vyčerpání pokusů, konec NT a restart. Implementováno a technicky ověřeno, vydáno 21. 12. jako stabilní 1.4.10 Latest. Fyzické ověření otevřené, výsledky viz [předání](PREDANI.md).

## REQ-149-NT-20261221 · proud při souběhu a návrat k plánu

21. 12. 2026, výslovný souhlas vlastníka s opravou pěti bodů a přímým vydáním standardní 1.4.9 Latest. Navazuje na REQ-NOC-20261221. Při souběhu zachovat šest limitů do 3000 W a doplnit omezení Battery Grid Charging Current podle napětí a nižších limitů. Před změnou uložit původní A. Ověřit A i W před spuštěním. Po ukončení auta ověřit zastavení, obnovit původní proud, použít aktuální schválený plán a ověřit čerstvý měřený tok. Logovat původní, žádané a skutečné hodnoty všech dotčených registrů. Bez platného registru nepovolit souběh. Otestovat i restart, nedostupný registr, nižší limit, chybějící tok a konec NT. Implementováno a technicky ověřeno, vydáno jako stabilní 1.4.9 Latest dne 21. 12. 2026. Fyzické potvrzení otevřené. Výsledky viz [předání](PREDANI.md).

## REQ-148-RELEASE-20261221 · vydání 1.4.8

Vlastník výslovně schválil standardní vydání 1.4.8 jako Latest v rozsahu dokončených REQ-LIVE-20261220, REQ-ZAPPI-STOP-20261220 a kontroly REQ-NOC-20261221. Bez změny logiky mimo připravené opravy. Ověřit přímý přechod z 1.4.7 a technické brány přesného main, následně shodu tagu a Latest. Fyzická akceptace zůstává otevřená.

## REQ-NOC-20261221 · kontrola podle nového exportu

Na žádost vlastníka ověřit, zda opravený řadič zvládne noční změnu hodin, která ukončila nabíjení na 1.4.7. Zvlášť zkontrolovat souběh s autem. [Výsledek a omezení](PREDANI.md). Bez změny chování nebo vydání.


## REQ-LIVE-20261220

Za provozu měnit nastavení, konflikt omezit na dotčené řízení, při odmítnutí zachovat průvodce. Přesné názvy údajů auta a důvod chyb B1/B2. Jednorázové ovládání ohřevu. U Deye zobrazit jednotlivé skutečné a požadované hodnoty, nabídnout bezpečnou opravu v panelu. Pro nabíjení baterie Low SOC a šest programových SOC 99 %, pro Auto NT Low SOC 99 %. Zůstává softwarový cíl a obnova. Při Stopped neopakovat STOP kvůli měření. Požadovanou hranici 5 kW oddělit od ověření fyzického odběru. V historii vynechat prodej pod 100 W, u detailu SOC přidat NT a kurzor.

## REQ-ZAPPI-STOP-20261220

Incident z 1.4.6, stejná logika obnovy v 1.4.7. Při prokazatelně zastaveném Zappi nevyžadovat druhé čekání 180 s ani znovu neposílat STOP. Ověřit příkon, kabel, opožděné Fast, opakování při skutečně nepotvrzeném režimu, restart a návrat k platnému nabíjení baterie. Nezasahovat do plánu ani do nezávislých ochran. Bez vydání.

## REQ-PANEL-20261220 · vydání 1.4.7

Vlastník výslovně schválil standardní vydání 1.4.7 jako Latest v rozsahu [napojení, panelu a bojlerů](NASTAVENI_20261220.md). Ověřit přímý přechod z 1.4.6, kontroly na přesném main a po publikaci shodu tagu i Latest. Fyzické ověření zůstává otevřené.

## REQ-PANEL-20261220

[Zadání vlastníka, rozsah a akceptace](NASTAVENI_20261220.md). Bez změny verze a vydání.

## REQ-HDO-146-20261220

Hlásit výpadek HDO přes nastavenou mobilní službu i mimo aktivní úkon. Zprávu neopakovat při každém cyklu ani při restartu. Po návratu dat ohlásit případný další výpadek. Rozlišit nedostupný rozvrh při známém tarifu a následnou ztrátu tarifu. Výpadek HDO ani chyba služby telefonu samy nepřepínají integraci do STOP. Vydání 1.4.6 schváleno.

## REQ-PARITY-MODES-20261220

Vlastník upřesnil: neznámé HDO omezuje jen úkon, pro který je HDO podmínkou. Zapnuto zůstává; návrat dat obnoví vyhodnocení bez dalšího potvrzení. Ruční časové nabíjení je nezávislé na tarifu/spotu; VT nebo nedostupné HDO oznámit na stávající mobilní službu. Auto NT a Zappi podle původního referenčního protokolu (90/180/540 s, tři pokusy, potvrzené vypnutí před obnovou). Ruční prodej obnovit podle samostatných parametrů: Low SOC, volitelný koncový SOC, cena, čas, délka, výkon po prodeji. Bez dodatečných uživatelských podmínek; zachovat hardware/BMS, skutečné časové pojistky, schválený souběh 3 kW a smluvní limit 4,6 kW. Lokální chyba zastavuje jen dotčený úkon, upozorní na telefon; sdílené fyzické prostředky zůstávají rezervované do bezpečné obnovy. Žádné vydání bez pokynu. [Výsledky](AUDIT_AUTO_NT_RUCNI_20261220.md).

## REQ-NT-06-RELEASE-20261220

Dokončit všech šest bloků, odstranit aktivní pozůstatky starého řadiče i simulace a vydat běžný Latest 1.4.5. Bez dalších pomocníků či uživatelských podmínek. Historie a fyzické ochrany zůstávají.

## REQ-NT-05-20261220 – kompletní veřejný report 24h

Vlastník požaduje odstranit zbytečné ořezávání logů. V ručním uploadu na diagnostics musí být všechny dostupné záznamy za posledních 24 hodin z databáze i log souborů, bezpečně filtrované pro veřejné zveřejnění. Nezavádět nový režim, pomocníka, omezení objemu ani potvrzení spouštění. Zachovat stávající veřejné potvrzení odeslání a soukromý ZIP. Manifest musí uvést skutečný rozsah, počet, integritu a případnou neúplnost; report nesmí tvrdit, že obnovil chybějící historii. Akceptace: [blok 05](PLAN_STABILIZACE_NT_20261219.md), [testy](../../test_github_diagnostics.py). Implementováno a technicky ověřeno v [CI](https://github.com/ales-keil/smart-energy-ai/actions/runs/50610428816) pro 9bcc71d; skutečný upload z HA neověřen.

## REQ-PROD-RESTART-20261220 – zachovat režim po restartu

Vlastník výslovně požaduje zachování poslední volby Zapnuto/STOP po restartu HA. Zapnuto se automaticky obnoví bez potvrzení po případné obnově fyzických hodnot a dostupnosti aktuálních vstupů. STOP zůstává STOP a při čekání ruší navázání. Neplatný/historický neprodukční stav se neaktivuje. Tento požadavek nahrazuje starší automatický STOP při restartu; zachovat nastavení, vlastní plán a beze změny ostatní funkce.

## REQ-NT-20261219 – blok 03, 20. 12. 2026

Domácnost NT má prioritu ochrany, nesmí automaticky vyloučit kompatibilní schválené ani ruční nabíjení baterie. Low SOC 99 % a původní uživatelský limit udržovat v jediné trvalé záloze. Ruční prodej je výhradní, pouze při platném požadavku. Při souběhu s autem zachovat limit 3 kW, STOP, potvrzení registrů, BMS a obnovu. Nové ovladače ani pomocníky nepřidávat. [Realizace a akceptace](PLAN_STABILIZACE_NT_20261219.md).

## REQ-NT-20261219 – blok 02, 20. 12. 2026

Vlastník po kontrole bloku 01 výslovně schválil opravu nabíjení. [Realizace](PLAN_STABILIZACE_NT_20261219.md) zachovává schválený plán, skutečný NT, časové a výkonové limity, STOP i obnovu registrů. Samostatný start nevyžaduje již zapnutý Week ani zapnutý export. Výpadek budoucího HDO sám o sobě neblokuje schválené samostatné AI nabíjení. Ověřeno [20 novými testy](../../test_nt_charge.py) a opakováním cyklů; fyzické zařízení zatím neověřeno. Nezavádět další uživatelská nastavení. Bez změny ostatních priorit a distribuce. Bloky 03–06 zůstávají otevřené.

## REQ-NT-20261219 – kontrola prvního bloku 20. 12. 2026

Vlastník požaduje důkladné zopakování prvního bloku [plánu NT](PLAN_STABILIZACE_NT_20261219.md). [Zadání](REQ_NT_REGRESE_20261219.md) zůstává otevřené. Ověřit přechody příprava, nabíjení, obnova, oddělit měření od povelu, prověřit důvody blokací a neúplnosti logů. Proveden rozbor a [regresní testy](../../test_nt_audit.py). Výjimka pro chybějící aktuální výkupní cenu se týká běžného schváleného AI nabíjení. Pravidla vlastního plánu a prodeje zůstávají. Bez dalších režimů, pomocníků a vydání.

## Připravené změny (nevydáno)

**19. 12. 2026 • REQ-PROD-20261219** podle [upřesnění vlastníka](https://github.com/ales-keil/smart-energy-ai/issues/15).

- Zapnout jedním kliknutím spustí výpočet a kontrolu vstupů. STOP má přednost. Po restartu zůstává STOP a případná obnova zařízení. Staré návrhy se neaktivují.
- Auto NT, Domácnost NT a ruční řízení baterie zůstávají v integraci. Vypnutý samostatný přepínač Auto NT není potřeba. Domácnost NT může mít přednost před nabíjením.
- Interní doména a čtení starších záznamů zůstávají kvůli aktualizacím. Ověřit přechod z 1.4.4 a fyzické chování Deye a Zappi před vydáním. Lokální testy používají náhradu zařízení.

## REQ-PROD-20261218 — další vydání pouze pro produkci

Požadavek vlastníka ze dne 18. 12. 2026 po přesunu původního balíčku a restartu HA. Stav **implementováno ve vývojovém bloku NT 04**, vydaná verze nezměněna. Výsledky ověření v [plánu NT](PLAN_STABILIZACE_NT_20261219.md) a předání.

- Odstranit celý provozní režim simulace, jeho řadič, přepínače, API příkazy, entity, simulované výsledky v grafech a související texty. Výpočet náhledu produkčního plánu musí zůstat bez zápisů do zařízení.
- Odstranit z dodávané integrace veškeré zmínky o 2.x.x, párový režim a srovnávání s původním řadičem. Projít i konfiguraci, překlady, nápovědu, diagnostiku, exporty, API a aktuální dokumentaci.
- Zachovat bezpečný STOP, obnovu hodnot a ochranu proti souběžnému ovládání. Aktualizace ani restart nesmí změnit simulovaný plán na příkaz pro zařízení. Zachovat nastavení, mapování, uživatelská data a platné ruční plány.
- Ověřit čistou instalaci i aktualizaci z 1.4.4. Na mobilu i PC musí být dostupné pouze produkční řízení a bezpečné zastavení. Při blokaci ukázat konkrétní důvod a odpovídající stav startu. Ověřit chybějící profil, neaktivní zbytek entity i skutečný konflikt řadičů.

[Podklad a ověření hlášky](PREDANI.md)

## REQ-144-RELEASE • 18. 12. 2026
Vlastník výslovně schválil vydání 1.4.4 jako standardní Latest po dokončení 6/6 bloků. Toto schválení nahrazuje předchozí čekání na pokyn. Rozsah zahrnuje verzi, identifikátory panelu a cache, testy a dokumentaci. Použít stávající jednorázový postup po technických kontrolách přesného main commitu. Stav ověřit v [Releases/latest](https://github.com/ales-keil/smart-energy-ai/releases/latest). Fyzický LIVE, reálný upload a přehrání provozního incidentu zůstávají neověřené.

## Nejnovější požadavky vlastníka — REQ-144-01 až 06 (18.12.2026)
[Plán dalšího vydání v 6 blocích](PLAN_OPRAV_PO_1_4_3.md): 01 pevný čas denního přepočtu (nyní 14:30), čekání a retry při absenci cen; 02 zachovat vlastní manuální plán; 03 správné zobrazení uloženého plánu ve všech grafech; 04 audit duplicit a jednotný zdroj nastavení; 05 zjednodušit běžné nastavení bez ztráty logiky a schválených funkcí; 06 diagnostika 24 h GitHub a technické ověření. Přednost před historickými návrhy okamžitého přepočtu při zveřejnění cen. Stav: **IMPLEMENTOVÁNO, 6/6**. Vlastník schválil body 1–13 kromě bodu 5 přehledu (SP05, změny již zveřejněných spotových cen považuje za mimo rozsah; stávající ochrany beze změny). Retry 5 min schválen. Scénáře, hranice, matice schválení a dotčené zdroje jsou v plánu. REQ-144-01 až 06 implementovány dle [předání](PREDANI.md). Provozní ověření čeká na report z instalace. Release zatím neschválen.

## Nový požadavek vlastníka — REQ-GITHUB-DIAG-20261218
18. 12. 2026: ručně z integrace poslat jeden den diagnostiky do stávajícího veřejného repozitáře (telefon, ZIP nedostupný). [Podrobné zadání, implementace a akceptace](REQ_GITHUB_DIAGNOSTIKA_20261218.md). Výhradně klouzavých 24 h, tlačítko a potvrzení; větev diagnostics, veřejná technická data, nikoli přístupové údaje, soukromé mapování nebo neomezené raw ZIPy. Stav: implementováno a ověřeno offline/mock (30/30 cíleně), CI a reálné HA/GitHub ověření otevřeno. Původní ZIP zůstává, bez automatického uploadu, bez změny plánování a bez vydání.

## Aktualizace po vydání 1.4.2 — 2026-12-11
Nejnovější [matice shody a plán oprav po 1.4.2](PLAN_OPRAV_PO_1_4_2.md) vychází z konverzací, schváleného obrázku, skutečného screenshotu a provozní diagnostiky. Zahrnuje potvrzené nesoulady i otevřenou akceptaci; nepřepisuje poslední výslovně schválené požadavky. Návrh 8 bloků, 0/8, žádné implementační schválení tímto zápisem. Stav starších záznamů níže je historický.
Aktualizováno 2026-12-09. Vlastník výslovně žádá ukládat požadavky, rozhodnutí, návrhy UI včetně obrázků a stav do GitHubu, aby přechod do nového chatu nezpůsobil ztrátu zadání. Toto je rozcestník a doplnění stávajícího plánu, nikoli náhrada historie. Novější explicitní rozhodnutí vlastníka má přednost. Stav implementováno není totéž co funkčně přijato vlastníkem nebo fyzicky ověřeno.
 
## Aktuální výchozí stav
- GitHub Latest ověřen 2026-12-09: v1.4.0, standardní release, manifest 1.4.0. Vývojový HEAD před tímto zápisem cf57e1eb2d4ee9cdde87910968b31f441d9aebc0. Staré tvrzení o Latest 1.3.10 v PREDANI je historické.
- Tento zápis je dokumentační. Žádné změny runtime, verze, tagu, releasu, merge ani fyzické povely. Dříve zelená CI nezaručuje použitelnost na reálných datech.
- Zdroje: [studium dvou PDF exportů](historie_pozadavku/2026-12-09_EXPORTY.md), [plán 1.4](PLAN_ROZVOJE_1_4.md), [znalosti](ZNALOSTI.md), [předání](PREDANI.md). Aktuální chat: dvě uživatelská hlášení k 1.4.0. Vizuální reference níže jsou nové statické rekonstrukce, nikoli původní interaktivní widgety nebo screenshoty skutečné implementace.

## Otevřené opravy po nasazení 1.4.0
| ID | Požadavek vlastníka | Stav / důkaz | Akceptace |
|---|---|---|---|
| FIX-140-01 | Při ručním přepočtu vytvořit skutečně odlišné varianty s různými nastaveními, aby si uživatel mohl vybrat. | OTEVŘENO. Reálný SIM dialog s požadavkem 5 nabídl 1, hlásí neúplnou společnou ekonomiku (09.12. 13:11). N14-13 tento fallback výslovně implementuje. | Viz podrobná kritéria níže. |
| FIX-140-02 | Baterie AI musí mít hlavní třípolohový posuvník Vypnuto / Manuál / AI. | OTEVŘENO. panel.js L176 používá modeToggle('battery_ai'); live.py pracuje s enabled boolean. N14-02..04 rozdělují skupiny a stupně autonomie, ne hlavní režim. | Viz podrobná kritéria níže. |
| TUV-NEXT-01 | Univerzální B2 s možností samostatné spirály namísto čerpadla. | ODLOŽENO podle výslovného souhlasu v exportu 2, str. 2; 1.4 podporuje transfer, viz ROZVOJ_TUV §3g a N14-20/21. | Podpora druhé spirály podle §3g, zachovat stávající čerpadlo a oddělené modely, STOP, nezávislé ochrany; žádný automatický souhlas B2 NT. |
 
### FIX-140-01 — varianty plánu
Zadání vlastníka z aktuálního chatu: „ty plany tak aby se zobrazili a pouzily rutzne nastaveni aa bych si vybral jake chci“. Původní R11/R12 a N14-13..17 zachovat, ale opravit omezení výpočtu. [Vizuální návrh](ui-navrhy/varianty-planu.svg).
- N = 1..10, default 5. Na stejném snapshotu generovat skutečné alternativy s různými přípustnými strategiemi (nabíjení, prodej, rezerva, šetrnost, délka prodeje apod.). Ne pouze různý název či opakování téhož plánu. Neslibovat N, pokud neexistuje N různých bezpečně proveditelných plánů; důvody a neprohledané kombinace viditelné.
- Chybějící ekonomika sama nesmí zakázat výpočet bezpečné alternativy. Chybějící údaje označit, nepočítat falešný zisk nebo nevydávat neporovnatelné metriky za srovnatelné. Zobrazit které vstupy chybí a jak je doplnit. Tvrdá bezpečnostní omezení nikdy nepovolit obcházet.
- U každé varianty přehled použitého nastavení a odchylek od aktuálního, očekávaný nákup/prodej, náklad/tržba či společná ekonomická hodnota pokud je doložitelná, průtok/EFC, konečný SOC, důvod doporučení. Hodnoty odlišit od skutečných měření. Pět ukázkových strategií v obrázku jsou příklady, ne pět natvrdo předepsaných algoritmů.
- Zachovat schválené tmavé kompaktní okno: počet nahoře, společný graf Dnes/Zítra se stejnou cenovou osou, reference mimo N, karty variant a jejich zvýraznění, Přegenerovat, Uložit přesně vybraný plán, Zrušit, dostupný STOP. Přegenerování a prohlížení nemění aktivní plán ani nastavení ani model učení. Vybraný plán aplikovat přes existující bezpečnou validaci; nezaměňovat dočasné parametry kandidáta za tichou trvalou změnu konfigurace.
- Testovat případ uživatele 5/1 s neúplnou ekonomií, různé strategie na stejném snapshotu, N=1/5/10, chybějící vstupy, zrušení, skutečnou odlišnost plánů, viditelnost karet a grafu PC/mobil, uložení přesného ID, učení jen po úspěšném uložení, stale guard, SIM bez zápisu, LIVE ochrany. Nestačí mock test s plnou ekonomikou.
- Podrobnosti existující implementace: [N14-13](N14_13_VARIANTS.md), [N14-14](N14_14_DIALOG.md), [N14-15](N14_15_SELECTION.md), [N14-16](N14_16_FEEDBACK.md), [N14-17](N14_17_PREFERENCE_APPLICATION.md). Neoznačovat za vyřešené, dokud není změna implementována a ověřena.

### FIX-140-02 — hlavní režim Baterie AI
Zadání vlastníka v aktuálním chatu: „posuvnik abych si vybral jak se to ma chovat kompletne ai, pak manual a pak vypnuto“. Předchozí exporty potvrzují dělení základní/pokročilé/AI a posuvníky, nikoli explicitně tuto třípolohovou volbu. Novější zadání je výslovné. [Vizuální návrh](ui-navrhy/baterie-rezimy.svg).
- Vypnuto: vypnout automatické řízení Baterie AI a bezpečně ukončit její aktivitu/obnovit registry podle existující koordinace; sběr dat/diagnostika mohou pokračovat. Nezasahovat do jiných samostatných režimů bez pokynu.
- Manuál (vlastní parametry): automatické plánování a řízení podle uživatelem nastavených strategií; není to samostatný ruční nabíjecí nebo prodejní příkaz.
- AI: automatický výběr strategií a odhadů, optimalizace plánu a adaptivní rozhodování v povolených mezích; zobrazit aktuálně vybrané hodnoty a důvod. Technické detaily/fallback mohou zůstat dostupné v pokročilém nastavení; schválené stupnice samostatnosti a šetrnosti oddělené.
- Jeden diskrétní posuvník s názvy všech tří poloh, žádný redundantní dvoustavový přepínač. Přechody musí odpovídat skutečnému backendu, nikoli jen CSS. Zachovat uložené ruční hodnoty při přepnutí, upgrade starého enabled=false -> Vypnuto; enabled=true -> kompatibilní Manuál/Vlastní bez automatické nové autorizace (technický návrh k ověření). Žádný nový fyzický povel jen posunem ovladače bez existujících ochran. Globální STOP/SIM/LIVE je nezávislý.
- Nezměnit tvrdé limity a souhlasy: BMS, SoC, 4,6 kW, souběh auta 3 kW, HDO, výhradní vlastnictví, časové pojistky/recovery. Testy všech přechodů, restart/upgrade, ruční hodnoty, UI PC/mobil, automatický výběr a provedení v SIM/mock LIVE, STOP, zachování ostatních režimů. Fyzická akceptace odděleně.
 
## Zachované závazky předchozího vývoje
| Oblast | Závazek | Zdroj |
|---|---|---|
| Organizace | 24 úseků seskupených do 10 bloků; pokyn na celý blok, testy úseků i regrese, aktualizace GitHubu, vydání jen na pokyn | export 1 str. 5–8, PLAN_ROZVOJE_1_4 |
| Nastavení | Původních 66 klíčů, základní/pokročilé/AI, zachovat volby a revize, stupňové posuvníky; denní doplnění OFF/HH:MM | export 1 str. 9–12, N14-02/03 |
| Autonomie | Vlastní/LOW/MED/HIGH/EXTRA HIGH jako strop oprávnění; neaktivovat vypnuté funkce | export 1 str. 10–11, N14-04 |
| Odchylka | Běžný posuvník citlivosti odstraněn; interní fallback 5 p.b., učit z rozdílů, vyhodnotit dopad, upozornit na potřebu přepočtu pokud jej AI nemůže udělat; logovat, kontroly nevypínat | export 1 str. 13–17, N14-04_DOPLNENI |
| Export | 4,6 kW smluvní strop pro AI i manuální nové povely, při ruční vyšší hodnotě upozornění, skutečné překročení persistentní alarm | export 1 str. 16–17, N14-05 |
| Prodej | 30 min / AI / 15 min; výchozí 30 min, fyzické 15min jen po ověření; společná ekonomika, i přínos 1–2 Kč, při srovnatelném výsledku méně změn | export 1 str. 17–20, N14-07/08 |
| Nabíjení | Maximální aktuálně povolený výkon; historie pro odhad, ne umělé snížení; BMS/teplota/3 kW při souběhu auta, noční NT vysoký SOC; publikované ceny před statistikou | export 1 str. 21–23, N14-09/10 |
| Šetrnost | Nezávislá LOW/MED/HIGH/EXTRA HIGH; omezení zbytečných cyklů, hlubokého vybití a přepínání, bez snížení max výkonu nebo umělého stropu SOC; volitelný kompromis default 0 Kč | export 1 str. 24–25, N14-11 |
| Týdenní SOC | Nový default 99 %, 7 dní, 22–06, vše editovatelné, staré 95 % zachovat; uznat skutečný SOC dle zvoleného pravidla, žádné náhradní VT | export 1 str. 25–27, N14-12 |
| TUV | B1/B2 čerpadlo nebo nezávislá spirála (odložena), volitelné W, čerpadlo jen s B1 ohřevem, start cca 10 °C pod max, nastavitelný stop, 4 polohy B2, kritický NT s volitelnou cirkulací, učení i z manuálu | export 2 str. 2, ROZVOJ_TUV §3g, N14-20/21 |
| Bezpečnost a distribuce | STOP/SIM/LIVE, bez paralelního řadiče, výhradní řízení, native Marketplace, bez povinných meziverzí, žádná změna kódu ani release bez pokynu | AGENTS, PLAN_ROZVOJE_1_4 |

## Vizuální reference
- [Varianty plánu](ui-navrhy/varianty-planu.svg) — rekonstrukce návrhu z aktuálního chatu, nikoli původní screenshot; modelová čísla.
- [Baterie — hlavní režim](ui-navrhy/baterie-rezimy.svg) — rekonstrukce tří poloh z aktuálního chatu.
- [Historické ovladače 1.4 a TUV](ui-navrhy/historicke-ovladace.svg) — rekonstrukce exportu 1 str. 11, 13, 18, 24–25 a exportu 2 str. 2. Citlivost v základním UI je překonaná novějším rozhodnutím.
- Budoucí vizuální návrh archivovat spolu s popisem stavů a chování, zdrojem, datem a stavem schválení. Před finálním vydáním porovnat s reálným UI; screenshot/CI nenahrazují fyzické ověření.

## Navazující audit shody 2026-12-09
[Audit R01–R19 proti vydanému v1.4.0](AUDIT_SHODY_1_4_0.md) potvrzuje FIX-140-01/02 v kódu a odklad TUV-NEXT-01. Doplňuje výhradu modelového 15min prodeje, riziko přísné aktuálnosti při uložení a návrh HH:MM týdenního okna (nové UX upřesnění zatím neschváleno). Žádná implementace ani vydání.

## Další připomínky vlastníka — rozložení, napojení, diagnostika (2026-12-09)
| ID | Závazné zadání | Stav |
|---|---|---|
| FIX-140-03 | Číselné pořadí karet vedle existujícího přesouvání, PC/mobil. | OTEVŘENO |
| FIX-140-04 | Konfigurace napojení samostatná záložka vedle Nastavení automatizací, tlačítko Test, filtr nenastavených. | OTEVŘENO |
| FIX-140-05 | Nastavení diagnostiky první, LOW/MED/HIGH/DEBUG, integrovat Prohlížeč logů, Export pro rozbor, Správa modelu AI, Úplná záloha. | OTEVŘENO |
| FIX-140-06 | Stručné souhrny s rozbalením, odstranit dlouhé samostatné tabulky z hlavního pohledu, zachovat data a funkce. | OTEVŘENO |
Podrobné zadání, inventura a akceptace: [ROZVOJ_UI_DIAGNOSTIKA.md](ROZVOJ_UI_DIAGNOSTIKA.md); [obrazový návrh](ui-navrhy/rozlozeni-napojeni-diagnostika.svg). Ekonomika uvedena v zadání dvakrát, interpretace jedna stručná karta s detailem, bez duplicity. Přesné mapování úrovní logování je návrh, povinná bezpečnostní a učící data zachovat. Žádná implementace ani vydání.

## Další připomínky vlastníka — Přehled a plán (2026-12-09)
| ID | Požadavek | Stav |
|---|---|---|
| FIX-140-07 | Grafická živá měření s BMS, poslední a plánované vysoké SOC; stručný stav automatizací. | OTEVŘENO |
| FIX-140-08 | Obchodování s baterií v jedné tabulce dnes/7/30/celkem; přípojka navíc 1 uzavřený den. | OTEVŘENO |
| FIX-140-09 | Aktuální spot zvýraznit nad grafy; kliknutí ukáže vybranou cenu nad grafem Dnes/Zítra, vysvětlit první/poslední plán. | OTEVŘENO |
| FIX-140-10 | Stručný detail Baterie AI, zachovat tabulky ze screenshotu, společná časová osa bez duplicit a odstranit vyjmenované technické panely z hlavního přehledu. | OTEVŘENO |
[Podrobné zadání a akceptace](ROZVOJ_PREHLED_PLAN.md), [obrazový návrh](ui-navrhy/prehled-plan.svg). Data, ochrany, audit a učení zachovat. Zatím žádná implementace ani vydání.

## Novější korekce vlastníka — Přehled a plán (2026-12-09)
| ID | Závazná aktualizace | Stav |
|---|---|---|
| FIX-140-07 | Dynamické živé měření podle konfigurace, zahrnout B1/B2, skrýt nenakonfigurované moduly. | OTEVŘENO |
| FIX-140-08 | Statistika energie: řádky období, sloupce NT/VT, spotřeba, nákup pro automatizaci/rezervu, export, celkový náklad/tržba/rozdíl. | OTEVŘENO |
| FIX-140-09 | Dva grafy Dnes/Zítra v jedné sekci; jen aktuální plán, také auto, výběr časového úseku, průměr/max a preference nabíjení. | OTEVŘENO |
| FIX-140-10 | Kandidát plánovače odstranit z běžného UI, žádný fallback; explicitní výběr variant a interní audit zachovat. | OTEVŘENO |
| FIX-140-11 | Historie skutečného průběhu, výběr dne/minuty/úseku, začátek/konec/průměry, výchozí poslední karta. | OTEVŘENO |
**[Novější závazné doplnění](ROZVOJ_PREHLED_DOPLNENI.md)** má přednost před předchozími návrhy. [Nový obrazový návrh](ui-navrhy/prehled-plan-v2.svg). Chybějící historická data nevymýšlet; soft preference baterie je návrhová interpretace, nikoli nové povolení fyzického řízení. Žádná implementace ani vydání.

## UZAVŘENÍ ZADÁNÍ — 2026-12-09
Vlastník výslovně schválil finální grafický dashboard po doplnění NT a požaduje uložit vše a pokračovat v novém chatu. Závazná nejnovější specifikace: [UI_SCHVALENO_2026_12_09.md](UI_SCHVALENO_2026_12_09.md); [SVG rekonstrukce](ui-navrhy/prehled-schvaleno-nt.svg); [realizační plán 10 bloků](PLAN_OPRAV_PO_1_4_0.md). FIX-140-01 až 11 otevřeny, 0/10 bloků implementace. FIX-140-07 kruhové animované toky + B1/B2/pumpa/EQV a skutečné denní kWh; FIX-140-08 jedna tabulka se všemi sloupci a jedním řádkem/období; FIX-140-09 dva grafy, přímý výběr bez posuvníků, NT stínování i pás, pouze aktuální plán; FIX-140-11 jediný skutečný graf a mini tabulka nad výběrem, aktivity modulů bez dalších grafů. Předchozí konfliktní návrhy překonány. Originální PNG zachován v osobní knihovně, v Git zatím rekonstrukce a popis, omezení v dokumentu vzhledu. TUV-NEXT-01 zůstává odložen. Další krok po pokynu: blok 01. Žádné vydání.

## AKTUÁLNÍ TECHNICKÝ STAV — blok 10 uzavřen 2026-12-09
Všech 11 FIX technicky implementováno a ověřeno s výhradami na vývojové větvi; tabulky OTEVŘENO výše jsou historický záznam stavu vydaného v1.4.0, ne aktuálního kandidáta. Finální funkční SHA 36f89360586de9988d5c320d51fb09879727a76c; full 48409523412 515 testů / 479 OK / 36 skipped / 0 chyb (74.200 s); Core 48409523629 oba skutečné HA 2026.11.0 a 2026.12.0 PASS včetně čisté instalace, 1.3.0 / 1.3.10 / 1.4.0 přímého upgrade a restartu; storage 48409523466 success, load 48409523420 success, Hassfest 48409523716 success, katalog failure (historická licence/topics). [Akceptační matice, výsledky a vizuály](FIX_140_BLOK_10_FINAL.md). Fyzická akceptace, soukromé regresní podklady a reálná Marketplace instalace nezjištěny; 15min prodej fyzicky nepovolován, TUV-NEXT-01 odložen. Žádné automatické vydání; vlastník stanoví verzi a povolí release.

## Hloubková kontrola po uzavření bloků — 2026-12-09
Na žádost vlastníka proveden [hloubkový audit A01–A06](HLUBKOVY_AUDIT_PO_BLOKU_10.md). Nejde o nové schválené funkce ani souhlas s vydáním. Závazky STOP, zachování evidence, ochrany, nezávislé režimy a skutečné UI vyžadují navazující cílené ověření; doporučené opravy předloženy vlastníkovi. Stav a důkaz v auditu a nejnovějším PREDANI.

## Nové požadavky po 1.4.1 — 2026-12-10
[FIX-141-01/02 a REQ-141-03](POZADAVKY_PO_1_4_1.md): nesoulad nasazeného dashboardu se schváleným návrhem, nedostatečný počet variant, požadavek meteorologické a solární předpovědi v AI. Čeká na logy a konkrétní implementační pokyn; dosud neprovedeno.

## FIX-141-05 — korekce statistiky (2026-12-10)
Vlastník odmítá nadbytečné údaje. Závazný přesný seznam sloupců a čtyř období dle originálního schváleného obrázku v [POZADAVKY_PO_1_4_1.md](POZADAVKY_PO_1_4_1.md), sekce FIX-141-05. Má přednost před staršími rozšířenými prezentačními návrhy. Backend a historické záznamy nemazat. Evidováno, bez implementace.

## Konsolidace dalšího vydání — 2026-12-10
[PLAN_DALSIHO_RELEASE.md](PLAN_DALSIHO_RELEASE.md) slučuje FIX-141-01/02/04/05/06/07 a REQ-141-03/08 do sedmi oblastí. Novější rozhodnutí mají přednost. Výslovná vizuální priorita: miniatura MB EQV v uzlu auta podle schválené předlohy, obecnou variantu ponechat ostatním. Pouze evidence, bez implementace a vydání, čeká na diagnostiku a pokyn.

## REQ-141-08 — dokončení vlastního plánu (2026-12-10)
Vlastník: „Tak ho udělej jednoduše ale funkčně.“ Použít stávající SIM/LIVE, schválení varianty a bezpečnostní brány; žádné nové režimy či nastavení. [Záznam implementace a rozhodnutí](REQ_141_BLOK_05_VLASTNI_PLAN.md). CI a fyzická akceptace čekají.

Aktualizace REQ-141-08: výslovné potvrzení bezpečného vlastního plánu SIM/LIVE, výjimka pouze ekonomická pro zvolený interval, pevné časy a živé ochrany. Full 538/502/36/0 na 40b10dc7fec414deed257fa3c22e51a6765ba267; fyzické ověření chybí.

## REQ-141-03 — blok 07, počasí a FVE (2026-12-10)
Výslovný pokyn vlastníka pokračovat dalším blokem. [Implementace, rozhodnutí a důkaz](REQ_141_BLOK_07_POCASI_FVE.md). Stávající solver používá volitelnou nativní Forecast.Solar časovou řadu, kalibraci a historický fallback, bez nových dashboard karet nebo povinných integrací. Jedna rovina, česká adresa s potvrzením nebo HA poloha, povinná skutečná kWp; Open-Meteo jen odpovídající HA zóna. Full 546/510/36/0 před posledním okrajovým doplněním; fyzická a síťová akceptace otevřené. Bez release.

## AUDIT-SPOT-20261218 — automatické přeplánování při dalších spotových cenách (2026-12-18)
Vlastník žádá hloubkový audit podezření na nefunkční automatické přeplánování. [Audit, reprodukce a návrh akceptace](AUDIT_SPOT_20261218.md); SP01–SP09 OTEVŘENO, potvrzeny závady retry a cenové baseline. Nová očekávaná reakce na publikované ceny má být sladěna s dříve schváleným OFF/HH:MM, vlastními plány a trvalými ochranami. Implementace/release zatím neschváleny. Aktuální provozní export chybí.

Upřesnění AUDIT-SPOT-20261218: Vlastník upřesnil 2026-12-18: denní doplnění je zapnuté a nastavené na 14:30, přesto se neprovede a na dnešek chybí doplněný plán, ačkoli spotové ceny jsou známé. Primární incident je selhání existujícího časovaného mechanismu, nikoli požadavek na dřívější spouštění. Zachovat nastavení OFF/HH:MM a 14:30 dle konfigurace. Akceptace: nastane-li 14:30 a jsou platné souvislé ceny/HDO a bezpečné podmínky, provést a potvrdit plán nejpozději při následujícím povoleném cyklu; jinak evidovat důvod, trvale čekat a opakovat (včetně půlnoci), nepřerušovat fyzické transakce ani neobcházet STOP/vlastnictví/schválení. Při vypršení dříve schváleného plánu bezpečně doplnit zbytek dne ze skutečného SOC, pokud to existující autorizace dovoluje. Nevydávat, neměnit runtime bez výslovného pokynu. Pro individuální příčinu vyžádán diagnostický ZIP za 7 dní (zahrne včerejší 14:30 a dnešní půlnoc).
