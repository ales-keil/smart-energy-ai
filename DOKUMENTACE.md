# Aktuální architektura provozu

Jeden samostatný řadič fyzických zařízení. STOP neprovádí nové akce a dokončuje případnou obnovu vlastních dřívějších zápisů. Zapnout ověří vstupy a jde přímo do produkce. Restart zachová volbu Zapnuto/STOP, nastavení, platný vlastní plán i obnovovací žurnál. Zapnutý řadič vyčká na dokončení obnovy a dostupnost aktuálních vstupů a pokračuje bez ručního zapnutí. Výpočty, náhledy a historická měření jsou pouze čtecí, dokud není řízení zapnuto. Aktuální změny a otevřené testy: [plán NT](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md), [předání](docs/vyvoj/PREDANI.md).

## Historické popisy dřívějších verzí – pouze archiv

> **1.3.0 – blok 11:** Stabilizační opravy, bez rozšiřování režimů. Vadný pending bez obnovovacího snapshotu se zachovává a blokuje nové povely. Selhání předběžného auditu blokuje nový zápis, ne bezpečnou obnovu. Unload a změna mapování nejsou dostupné během zálohy. Nové Core a Marketplace validační workflow; jejich skutečné výsledky viz CI. Akceptační hranice v AUDIT.md.

> **1.2.9 – blok 10:** Úplnou zálohu ZIP i zálohu AI lze vytvářet v STOP, SIM a LIVE, i během aktivní transakce. Záloha nemění režim ani schválený plán a nepoužívá zámek fyzického řízení při kompresi. SQLite snapshot a kopie modelu jsou pořízeny pod zámkem dat; komprese a validace proběhnou po jeho uvolnění. Nastavení odpovídá okamžiku požadavku, provozní logy jsou zachyceny v samostatném auditním snapshotu. Zálohy zůstávají v `/config/energie_ai_sim_data/backup/`, jsou soukromé, úplný ZIP má unikátní název a kontrolní součty. Úplná obnova jen v SIM nebo STOP bez aktivní transakce, se shodnou konfigurací HA. Model lze obnovit/resetovat i bez centrálního STOP, pouze bez aktivní transakce, povelu, obnovy nebo souběžné zálohy. Schválený LIVE plán se tím přímo nepřepisuje. Před obnovou se vytvoří rollback záloha a trvalý marker; po přerušení se obnoví předchozí data při načtení integrace. Neúspěšné potvrzení obnovy blokuje další ovládání do kontroly a nového načtení. Diagnostické logy, staré archivy a recovery žurnál se při obnově nikdy nepřepisují; v záloze slouží jako důkazní materiál. Záloha nepřehrává fyzické povely. Úplná obnova obnoví SQLite, model a vlastní nastavení, nikoli konfiguraci HA nebo hardware. Limit extrahovaných dat 20 GiB; při nedostatku disku může záloha selhat. Skutečné HA, velký provozní archiv a výkon disku zatím neověřeny.

> **1.2.8 – blok 09:** Adaptivní LIVE přepočet kontroluje vstupy každých 30 s; při neaktivní transakci může přepočítat zbývající schválený horizont po změně cen/HDO, SOC o nastavenou odchylku, spotřeby/FVE o 500 W nebo BMS o 0,5 kW. Nový přepínač `prepocet_vstupy` je výchozí zapnutý; odstup automatických pokusů řídí existující interval 5–60 min. Ruční přepočet LIVE v panelu/tlačítkem je pouze pro schválený samostatný LIVE s povolenou AI. Požadavek je uložen, čeká na volnou transakci, opakovaný pokus nejdříve za 5 min, expirace 1 h při zpracování; STOP/převzetí nového plánu nebo vypnutí AI požadavek ruší. Nemění aktivní časovou pojistku ani výkon, automaticky neaktivuje LIVE. Rozšíření horizontu je samostatná dosavadní volba. Kandidát znovu ověřuje fyzická měření, BMS, ceny, HDO a Self-check po výpočtu; neplatný nebo neuložený kandidát nesmí být přijat. Původní přepočty během/po nabíjení zachovány. Učení kapacity vyžaduje čerstvé reporty výkonu ve W a SOC v %, skutečný čas reportu a nepoužívá opakované či budoucí vzorky. Bilance obchodování vychází pouze z potvrzeného LIVE běhu a měřeného toku; dnešek průběžně, 7 uzavřených dní a celkem bez dneška; neznámý FIFO náklad není zisk. Telefonní notifikace pro ruční prodej po potvrzené obnově (výchozí zapnuto, jen s namapovaným mobile_app); dosavadní notifikace plánu/odchylek zachovány. Žádné skutečné měření úspory proti neexistujícímu kontrafaktuálnímu scénáři. Reálné ověření HA/HW a notifikací čeká.

> **1.2.7 – blok 08:** Priority: ruční prodej (výhradní), auto s případnou ochranou domácnosti a povoleným souběhem nabíjení, ochrana domácnosti, samostatné ruční nabíjení, baterie AI. Souběh má všech šest Deye výkonových registrů nejvýše 3000 W a nejvýše schválený nižší výkon/BMS. Zařízení musí potvrdit nastavení před povolením Grid a následně skutečný DC výkon baterie v limitu po 30 s s novým reportem před FAST. Ztráta čerstvosti, překročení limitu nebo nesoulad znamenají bezpečné ukončení či obnovu. Nejde o garantovaný okamžitý AC limit ani hardwarovou ochranu. Oba směry přechodu (nejprve auto / nejprve baterie) používají potvrzenou obnovu původní transakce a nový snapshot; mohou dočasně přerušit nabíjení auta. Žádné nezávislé fyzické zápisy mimo společnou bránu. Domácnost NT končí 5 min před nejbližším potvrzeným koncem okna; Low SOC 99 % a původní záloha se při předávání mezi domácností a autem zachovají. Výhradní prodej má nadále přednost; při aktivním cenovém limitu je nutný report ceny z aktuální čtvrthodiny. Po ukončení normálního ručního prodeje v LIVE se nastaví nakonfigurovaný bezpečný export 0–20 W, při nouzové obnově původní hodnota. Po dosažení bezpečnostní rezervy nebo aktivním cenovém ukončení se prodej sám znovu nespustí; vyžaduje nové povolení režimu. Časové limity a fyzické readbacky vyžadují reálnou akceptaci.

> **1.2.6 – blok 07 (Auto NT/FVE/Grid):** NT se řídí nejbližším koncem potvrzeného tarifního okna, odpočtem a platností rozvrhu, se zadaným předstihem STOP. Restart po dosažení cíle vyžaduje hysterezi a minimum zbývajícího NT nebo potvrzené odpojení. FVE zachovává původní princip FAST podle rezervy SOC domácí baterie; nejde o garanci nabíjení výhradně z okamžitého FV přebytku. NT/Grid zálohují Low SOC a nastaví 99 % před FAST; brána ověřuje aktuální stav před zápisem, čerstvá fyzická měření a samostatný potvrzený readback. FAST samotný nepotvrzuje tok: vyžaduje nové měření výkonu nad 100 W (implementační hranice 101 W); po 300 s bez potvrzeného toku následuje STOP s obnovou. Před obnovením původního Low SOC vyžaduje STOP, výkon nejvýše 100 W, známý stav konektoru a nejméně 180 s průběžného ověřování s novějšími reporty. Přerušení pozorování delší než 30 s začíná nové ověřování. STOP nesmí povolit automatický návrat do LIVE. Loguje se důvod, potvrzený tok, timeout, příkazy a readback. Souběh 3 kW a předávání ochrany domácnosti podrobně řeší blok 08. Fyzické zpoždění Zappi/Deye a dostupné stavy konektoru ověřit na skutečném zařízení; čas 300 s je konzervativní vývojová volba, nikoli garantovaná doba naběhnutí konkrétního auta.

> **1.2.5 – blok 06:** Automatizace mají sedm samostatných karet (Auto NT/FVE/Grid, domácnost NT, ruční prodej, ruční nabíjení, baterie AI). První řádek má přepínač a stav, informace o skutečných měřeních jsou pouze čtení, chybějící údaje mají pomlčku. V Nastavení automatizací se každá sada parametrů ukládá samostatně, odesílají se jen změněné hodnoty a UI potvrzuje odpověď backendu; odmítnuté a ostatní rozpracované změny zůstávají. Zahodit změny obnoví poslední potvrzené hodnoty dané karty. Nastavení je dostupné i bez prvního vzorku měření, pokud běží řadič. Datum a čas jsou místní čas prohlížeče, API ukládá epoch. Desktopové dvě kolony, mobil jedna. Bez změny algoritmů a stávajících bezpečnostních podmínek LIVE; parametry mimo LIVE a nedokončenou obnovu. Domácnost NT dosud nemá samostatné nastavitelné parametry; funkční úpravy patří do bloku 08. Zálohy bez STOP až blok 10.

> **Aktualizace 1.2.1 – blok 02:** Samostatný profil bez importu parametrů, modelu a historie Energie AI 2.x. Starší popisy importu a párového profilu níže jsou historické; původní obnovovací žurnál zůstává chráněn. Vlastní entity a data Smart Energy AI se zachovávají. Aktuální požadavky viz [plán](PLAN_11_BLOKU.md).

# Doplnění 1.2.0-rc.1

Náhled plánovače je oddělený read-only výpočet nad snímkem zdrojů a kopiemi parametrů/modelu; nedotýká se schválení LIVE, modelu ani SQLite. Ruční přepočet ukládá pouze SIM plán prostřednictvím existujícího cyklu měření. LIVE plán se mění pouze existující schvalovací a adaptivní logikou. STOP baterie vypíná AI a ruční nabíjení; ostatní samostatné režimy nepřepíná. Při konfliktu se provede bezpečná obnova a nová transakce. Viz docs/ETAPA_5_AKCEPTACE.md.

# Dokumentace — Smart Energy AI 1.1.1

> Dev.4: společná obnovovací transakce pro nabíjení auta a baterie, 3 kW s měřeným ověřením. Adaptivní výpočet v adaptive_runtime.py, mapování device_profile.py. Viz DEV_1_2_0.md.


> Dev.2: `automation_modes/` odděluje rozhodování režimů od dopravy povelů. `mode_coordinator.py` sdílí nastavení, arbitráž a SIM; `native_runtime.py` je společná stavová mašina LIVE. `Live.send` je jediná brána zápisu s žurnálem před povely. `data_backup.py` spravuje úplnou provozní zálohu a rollback. Nepoužívají se externí pomocníci v samostatném profilu. Viz DEV_1_2_0.md.


## Princip

Integrace používá existující HA senzory. SIM počítá návrh plánu a sleduje skutečné toky; neřídí zařízení. LIVE je opt-in experimentální řadič pouze baterie Deye. Po restartu se LIVE automaticky neobnovuje, nedokončené zápisy se rekonstruují ze žurnálu.

| Modul | Odpovědnost |
|---|---|
| `__init__.py` | HA lifecycle, polling 30 s, REST API s ověřením správce, panel, koordinátor |
| `config_flow.py`, `fields.py`, `translations/` | Průvodce konfigurací a povinné/volitelné vstupy |
| `adapter.py`, `compare.py` | Normalizace kopie dat, plán a porovnání; bez ovládání |
| `engine/` | Přenesený produkční optimalizátor, HDO, ceny, BMS, učení a finanční model |
| `live.py` | Bezpečnostní kontroly, schválený plán, řízení a obnova; jediná cesta nativního zápisu |
| `journal.py`, `monitoring.py` | SQLite, incidenty, porovnání, diagnostický export |
| `const.py`, `manifest.json` | Verze, časové limity, metadata HA |
| `frontend/panel.js`, `sensor.py`, `button.py` | Stávající panel a entity, ovládání prostřednictvím autorizovaného API |

## Provozní režimy

- **SIM:** žádný zápis do Deye/Zappi. Průběžné měření, vlastní učení, plán, srovnání s 2.x. Při CENTRÁLNÍM STOP původního řadiče může vlastní SIM plán stále běžet.
- **STOP:** žádná nová akce. Je-li aktivní záloha LIVE, STOP nejprve dokončí bezpečnou obnovu dostupných registrů. Nejde o fyzický odpojovač.
- **LIVE:** explicitní potvrzení správce a platný náhled (5 min). Nativní zápisy pouze při potvrzeném zámku, bezpečném stavu původního řadiče, odpojeném autu a kompletním známém profilu Deye. Při restartu nebo ztrátě zámku STOP; při ztrátě zámku žádný zápis ani obnova, dokud není vlastnictví potvrzeno.

Stavový automat: idle → prepare → enable → run → restore → idle. Před prvním zápisem se uloží původní hodnoty. Potvrzení služby nestačí: čeká se na následnou hodnotu registru s časem hlášení. Jeden nový povel na cyklus (5 s), timeout readback 60 s; příprava max. 240 s. Poté kontrola reálného toku; bez potvrzeného toku 300 s ukončení. Obnova nabíjení nejprve zakáže dostupné programy, poté vrací čas, výkon, SOC, TOU a GRID. Prodej nejprve obnoví exportní limit, poté Low SOC. Neúplná obnova zachovává zálohu a signalizuje chybu; další dostupné programy se zkusí i při nedostupnosti jednoho. Po ztrátě zámku žádné nové zápisy. Nelze zaručit zastavení fyzického zařízení při výpadku HA nebo komunikace.

## Bezpečnost a plán

Řadič nikdy nezvyšuje BMS limit. HDO musí pokrýt aktuální čas a souhlasit s živým tarifem; pro nabíjení se konec omezí podle plánu, odpočtu, rozvrhu a jeho platnosti. Aktuální výkupní cena nesmí být záporná pro řízený prodej. Před každým příkazem se znovu zkontroluje vlastnictví, vstupy, rozsahy a schválené okno. Limity stáří: registry, SOC, BMS, výkony a živé HDO obvykle 300 s, Zappi 180 s; dnešní cenový zdroj <24 h a zítřejší <36 h. Tato nastavení nejsou zatím potvrzena skutečným pollingem a nepřepisují fyzické limity měniče. Kooperativní zámek nezabraňuje cizím automatizacím v přímém zápisu.

Optimalizační algoritmus není měněn. LIVE plán se automaticky nepřepisuje, SIM návrh se počítá periodicky (výchozí 5 min, při změně klíčových vstupů i dříve). Čtení a vzorkování 30 s; události vybraných vstupů mohou vyvolat dřívější aktualizaci. Vlastní učení pracuje s reálnými hodnotami, ne virtuální baterií. Při prvním běhu může převzít jednorázovou kopii modelu 2.x; dále zapisuje jen do své složky. Finanční výsledky jsou odhady jen za pokryté vzorky.

## Údržba a release

Při změně verze aktualizovat konstantu, manifest, frontend a očekávání testů. Přidat změny do CHANGELOG, zachovat předchozí kapitoly, dokumentaci, ověřit offline testy, syntax a SHA256. Nezaměňovat offline mock s reálným testem HA. Nemazat nastavení, model, historii nebo obnovovací žurnál. Bez změny domény `energie_ai_sim`. Dlouhodobě refaktorovat pouze izolované moduly s regresními testy; žádný plošný přepis produkčního plánovače.
