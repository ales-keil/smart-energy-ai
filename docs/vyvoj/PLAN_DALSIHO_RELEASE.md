# Smart Energy AI — konsolidovaný plán dalšího vydání

## REQ-LIVE-20261220 a REQ-ZAPPI-STOP-20261220

Na vývojové větvi. [Zadání](ZAVAZNE_POZADAVKY.md) a [ověření](PREDANI.md). Vlastník zatím na měniči neověřil přechody 99 %, obnovu při zastavení auta ani ruční dohřev. Bez nového pokynu nevydávat.

Datum: 2026-12-10. Pracovní označení 1.4.2 (návrh, nikoli schválené číslo ani vydání).
Výchozí release v1.4.1, main/tag 492c4adccc97507c75f5daba2e94b7d9c6927740; vývojová větev stabilization-1.3.x, základ před dokumentačním zápisem 09b5f6b886cc19af975e58f480ccd3feea7ce384, manifest 1.4.1.
Stav: 01–03 technicky uzavřeny s výhradou akceptace vlastníka; 04 backend, UI a cílené testy zapsány, full CI prošla; runtime akceptace samostatného zítřka otevřená; 05 aktivace a zamčení vlastního plánu implementovány na výslovný pokyn, full 538/502/36/0, fyzická akceptace otevřená, 06 očekávaný nákup z DP a ochranný horní odhad odděleny, první full 532/496/36/0; cílené testy v poslední revizi, stav v záznamu FIX_141_BLOK_06_EKONOMIKA.md; replay vlastníka otevřený; 07 nativní Forecast.Solar, volitelný Open-Meteo, konfigurace lokality, kalibrace a fallback implementovány na výslovný pokyn, full 546/510/36/0 před posledním okrajovým doplněním; viz REQ_141_BLOK_07_POCASI_FVE.md. Vlastník postupně schválil implementaci bloků 01–07, nikoli vydání. Čeká se na diagnostiku očekávanou 2026-12-11 a následný pokyn. Číslování 01–07 je organizační návrh; pořadí samotné implementace určit podle diagnostiky a závislostí, pouze na pokyn.
Tento dokument slučuje poslední platná rozhodnutí z [POZADAVKY_PO_1_4_1.md](POZADAVKY_PO_1_4_1.md); novější výslovná rozhodnutí vlastníka mají přednost. Nejde o nové funkce mimo zadání. Starší rozporné návrhy jsou překonány. [AGENTS](../../AGENTS.md), [PREDANI](PREDANI.md), [ZAVAZNE_POZADAVKY](ZAVAZNE_POZADAVKY.md).

## 01 — Živá měření a vzhled (FIX-141-01)
Přesně se vrátit k [schválené předloze z 9.12.](UI_SCHVALENO_2026_12_09.md) a [SVG rekonstrukci](ui-navrhy/prehled-schvaleno-nt.svg), s novějšími změnami statistiky/dialogu. Originální PNG „Neonový dashboard s tarify VT a NT.png“, 941 × 1672, SHA256 a7c757668ee8fac59635a4cf2688d2b1240f92630d6200bc042927aecd240169, znovu vizuálně zkontrolován 10.12.; originál v soukromé knihovně, v Git rekonstrukce a popis, nikoli originální PNG. Předloha není screenshot skutečné instalace; ilustrační hodnoty nekopírovat.
- Tmavé neonové energetické schéma, kruhové uzly, centrální rozvod, šipky nebo jemně animované skutečné toky; FVE, síť, baterie, dům/UPS, auto, B1, B2, pumpa podle konfigurace. Tepelná trasa B1→B2 odlišena od elektrického toku.
- Skutečné kW, denní kWh, SOC, teploty, dostupné údaje auta, nabíjecí/vybíjecí BMS limity, poslední skutečné vysoké SOC a další skutečně plánované okno/cíl. Žádné smyšlené hodnoty, žádné dvojí sčítání podružných měření ani nová povinná měření. Nenakonfigurované moduly skrýt, nakonfigurované nedostupné označit.
- **Výslovná priorita vlastníka 10.12.: v kruhovém uzlu auta skutečně viditelná miniatura Mercedes-Benz EQV, ve stylu modré elektrické dodávky ze schváleného obrázku, ne pouhý obecný piktogram.** Pro vlastníkovu instalaci zachovat zvolenou EQV variantu, pro ostatní ponechat existující obecnou volbu. Stávající panel.js L621–622, L675–677 má generic/EQV a localStorage; prověřit, proč se skutečné zobrazení liší, nepřidávat další nevyžádaný konfigurátor. Miniatura je vizuální prvek, nikoli nová integrace vozidla; použít vlastní grafiku nebo oprávněně použitelný podklad, bez nové externí runtime závislosti.
- Akceptace: skutečný screenshot nasazeného přehledu od vlastníka, porovnání s předlohou, PC/mobil browser test a screenshoty, dynamické moduly, výpadky měření, zvolený EQV po refresh/restartu; vizuální potvrzení vlastníka. Nezaměnit testovací screenshot za fyzickou akceptaci.

## 02 — Statistika energie (FIX-141-05)
Přesný výchozí seznam, 14 datových sloupců + Období, žádné další:
| Období | NT nákup kWh | VT nákup kWh | Dům NT kWh | Dům VT kWh | Dům BAT kWh | Dům NT+VT Kč | Dům BAT Kč | Dům úspora Kč | Auto kWh | B1/B2 kWh | Export kWh | Nákup Kč | Prodej Kč | Rozdíl Kč |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Dnes | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| 7 dní | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| 30 dní | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Celkem | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

- Jedna kompaktní tabulka, přesně čtyři období, dosavadní definice období zachovat; auto/B1/B2 dynamicky podle konfigurace/evidence. Sloupce přesouvat myší za hlavičku, návrh zapamatovat pořadí stabilními ID i po restartu; malé ⓘ u názvu otevře detailní nápovědu ke každému sloupci. PC kompaktní, mobil posun.
- Dům NT/VT = přímá spotřeba ze sítě, BAT = AC energie dodaná domu z baterie. NT+VT Kč = náklady přímé spotřeby. BAT Kč = odpovídající pořizovací náklad včetně ztrát, doložený původ NT/VT/FVE; příklad NT 3,50/0,85 = 4,12 Kč/kWh dodané AC. Účinnost aplikovat jen jednou, FVE má nulový přímý nákupní náklad, nikoli nutně nulové ušlé tržby. Neznámý původ není zdarma. Dům úspora = součet po úsecích dodané BAT kWh × tehdejší tarif NT/VT minus příslušný pořizovací náklad; záporná úspora možná. Přímá FVE není součástí bateriové úspory. Ověřit topologii a alokaci, nesčítat UPS s jeho podružnými měřiči. Nevyvozovat přesnou historii bez doložených dat.
- Nákup Kč = veškerý skutečný import oceněný sazbami, Prodej Kč = výnos veškerého exportu, Rozdíl = Prodej−Nákup. Odhad vyúčtování energie, nikoli čistý zisk či úplná faktura s nespecifikovanými poplatky. Úsporu domácnosti nepřičítat znovu. AI obchod/Rezerva odstranit z tabulky; FIFO, diagnostické údaje a dřívější období ponechat interně, nic nemazat.
- Akceptace: přesné hlavičky/řádky, drag-drop/restart, nápověda, známé a neznámé alokace, NT→VT, NT→NT, FVE→BAT→dům, smíšený původ, souběhy, restart, korektní finanční bilance. Rozšíření backendu jen nezbytné k požadovaným domácím metrikám; zachovat původní evidence.

## 03 — Grafy, výběr a scroll (FIX-141-04)
Při výběru v plánu graf skáče nahoru; historický graf odskakuje na Statistiku energie. Příčina zatím nereprodukována; podezření na nahrazení #body při redraw/refresh a změnu výšky souhrnu. Zachovat scroll a výběr při kliknutí, tažení a automatické aktualizaci v reálném HA scroll kontejneru. Grafy Dnes/Zítra, historie i dialog variant; přímý výběr v grafu bez posuvníků, aktualizovat jen potřebný souhrn a označení. Stávající historie poslední karta, jeden skutečný graf, mini tabulka nad výběrem, skutečné aktivity modulů bez dalších grafů; zachovat skutečné NT stínování/pás a ostatní schválené chování přehledu.
Akceptace: PC/mobil, graf mimo horní část viewportu, klik/drag/dotyk/klávesnice, refresh během výběru, poloha grafu a scroll zachovány, žádné nežádoucí povely.

## 04 — Generování variant a dialog (FIX-141-02/06)
- Checkbox Dnes / Zítra; alespoň jeden. Dnes = N plánů na zbývající část dne; Zítra = N plánů na zítřek s odhadem výchozího SOC z dneška; oba = N společných dvoudenních plánů, SOC navazuje přes půlnoc. N=1–10. Nezvolený den neměnit. Backend musí respektovat horizont, ne pouze ořez UI; validace návaznosti a aktuálnosti při uložení.
- Dva skutečně odlišné způsoby hledání: Podle AI / Kombinace pokročilého nastavení (povolené měkké strategie). Neměnit globální nastavení, neobcházet tvrdá omezení. Stávající jedna sada 19 pokusů, max 20 a 45s; z diagnostiky zjistit důvod nedostatku variant a zlepšit hledání reálně odlišných přípustných plánů. Nevymýšlet duplicity. Při nedosažení N zobrazit konkrétní důvod (duplicity, odmítnutí, chybějící vstup, časový limit) a cílené bezpečné doporučení, pouze pokud doložené.
- Oba zvolené grafy současně, PC vedle sebe, mobil pod sebou; při výběru varianty se změní bloky nabíjení/prodeje v obou, spotová křivka zůstane stejná. Vlastník upřesnil, že původní přepnutí již funguje; problém byl nutnost přepínání dnů, ne potvrzený nefunkční renderer. Žádný nový graf SOC/výkonu.
- Pod každým grafem stručně plánovaný nákup baterie kWh/Kč, prodej kWh/Kč, rozdíl Kč. Nad označeným úsekem plánované nákup/prodej kWh a průměrné kW za celý interval; průnik oken a času, včetně neaktivních částí. Např. 15 min při 8 kW v 30min intervalu = 2 kWh a 4 kW průměr. Neznámé/podmíněné údaje označit, nezaměňovat za skutečnou fakturu. Zachovat výběr a scroll při změně varianty. Výběr neaktivuje plán, až výslovné uložení.
- Akceptace: replay diagnostiky, všechny tři volby dnů, N=1/2/5/10, obě metody, SOC návaznost, ceny/HDO/DST, výběr A→B→A, bilance a intervaly, důvody a doporučení, přesné ID uložení, žádný POST při výběru.

## 05 — Vlastní plán (REQ-141-08)
Třetí volba Vlastní plán v dialogu, zvolit dny a označovat časové úseky nabíjení/prodeje/bez akce, upravovat či odstranit bloky. **Žádné ruční zadávání výkonů.** Nabíjení maximum v mezích konfigurace, předpokládaného BMS/SOC/teploty a souběhů (včetně auta); prodej podle konfigurace, u vlastníka 4,6 kW, případně nižší podle BMS a dostupnosti. Jednotka výkonu kW, energie kWh. Při plánování zohlednit očekávaný průběh BMS včetně dobíjení k 99 %, při realizaci rozhodují aktuální limity.
Vyhodnotit vlastní návrh (SOC, množství, kW, náklady, výnosy, denní bilance, proveditelnost). Ekonomicky nevýhodný, ale bezpečný plán lze výslovně potvrdit jako vlastní bez skryté změny globálních politik; AI ho nesmí svévolně nahradit výhodnějším. Nepřípustný/neověřitelný návrh lze ponechat jako návrh, ne aktivovat zakázané akce. Tvrdá validace, BMS, limity, tarify, priority, souběhy, STOP, recovery, SIM bez zápisů, aktuálnost při potvrzení; bezpečnost má přednost. Pravidla životnosti/adaptivity vlastního plánu ještě upřesnit před implementací, žádné další režimy.
Akceptace: editace grafu bez výkonového pole, vyhodnocení, ekonomické varování a potvrzení bezpečného plánu, fyzické zákazy, změna vstupů, přesná potvrzená verze, restart/STOP.

## 06 — Ekonomika plánů (FIX-141-07)
Vlastník hlásí podezřelou částku nákupu 400+ Kč. Při NT 3,50 Kč/kWh je 400 Kč cca 114,3 kWh. Samotná částka není důkaz chyby; více cyklů může překročit kapacitu baterie. Dosavadní economic_projection.evaluate počítá délku charge oken × charge_command_ceiling_kw (jinak power) × NT, včetně rezervy. Jde o konzervativní horní odhad, ne očekávanou fakturu.
Z reálné diagnostiky rozložit částku podle oken, sazeb, AC kWh, očekávaného a maximálního výkonu, SOC, kapacity, účinnosti, zátěže, FVE a exportu. Ověřit jednotky W/kW/kWh a Kč/MWh/Kč/kWh, dvojí započítání, DP změny SOC a odhad energie, půlnoc, součty dnů. Opravit případnou skutečnou příčinu, ne kosmetické přejmenování nebo ořez. Pro dialog stručný očekávaný nákup, horní odhad interně zachovat pro ekonomické rozhodování. Podklady dosud chybí, příčina neověřena.
Akceptace: replay konkrétní částky, konzistentní energetická bilance, správná účinnost, rozlišení odhadu a limitu, žádné oslabení ekonomické nebo fyzické ochrany.

## 07 — Počasí a FVE (REQ-141-03)
Rozšířit existující predikci, ne paralelní solver. Jedna rovina panelů, hlavní volba adresa (ulice/číslo, obec, PSČ, země), alternativně lokalita HA. Geokódovat po informování a potvrzení, ověřit nalezenou polohu, neukládat neověřenou; soukromé adresy/GPS nepublikovat. Orientace, sklon s jednotkou %/°, instalované kWp (nezaměnit za výkon měniče); vlastník uvedl jih a 15 %, jednotku potvrdit, výkon panelů zatím neznámý. Více rovin odloženo.
Prověřit nativní Forecast.Solar/Open-Meteo a podporované config flows na reálném HA Core, po souhlasu administrátora automaticky nakonfigurovat, pokud to podporované API dovolí; existující konfigurace nepřepisovat, fallback oficiální průvodce. Předpověď FVE zapojit do současného pv_kw plánovače, kalibrace podle měření, zdroj, čerstvost, čas, jednotky, nejistota, fallback historický model; žádné dvojí započítání a žádné vymyšlené hodnoty. Zachovat ochrany, využít predikci pro nabíjení, prodej, zásobu, spotřebu a existující moduly.
Akceptace: reálný Core, chybějící/stará/chybná předpověď, FVE slunečno/zataženo, kalibrace, DST, plánování a bezpečný fallback, žádné nevyžádané nové dashboard karty.

## Před zahájením implementace a vydáním
- Další krok: převzít diagnostický ZIP (soukromě), skutečný screenshot přehledu a případně variant; reprodukovat hlášené výpočty a scroll; určit potřebné vstupy, poté pracovat po vyžádaných blocích. Pořadí 01–07 výše je souhrn oblastí, nikoli pokyn zahájit práci bez souhlasu.
- Stávající A01–A06, dlouhodobý replay, TUV-NEXT-01 a více rovin FVE zůstávají odloženy. Zachovat existující funkce, SIM/STOP/LIVE, bezpečnost, data a distribuční postup; žádné další samovolné úpravy.
- Po každém bloku skutečné testy, commit/CI a dokumentace, PC/mobil screenshoty a přesné výhrady; na závěr regrese, skutečné HA Core, přímá aktualizace, zachování dat a vizuální porovnání. Vydání pouze po výslovném souhlasu, standardní Latest, nativní Marketplace, bez změny trvalého mechanismu.
- Stav k 10.12.: pouze dokumentační zápis. Diagnostika nedodána, přesný původ částky a scrollu nepotvrzen, zdroje FVE a rozdělení spotřeby neověřeny na instalaci. Žádný runtime kód, testy nové implementace, změna manifestu, merge, tag ani release.

## Průběh 2026-12-10 — blok 01
Výslovný pokyn vlastníka k implementaci. [Záznam bloku 01](FIX_141_BLOK_01_ZIVA_MERENI.md): EQV miniatura, živé kruhové schéma, browser testy; originální PNG vizuálně zkontrolován, čeká ověření CI a nových skutečných PC/mobil screenshotů a akceptace vlastníka. Manifest/release beze změny. Další krok: ověřit výsledky bloku 01 před zahájením 02.

## Průběh 2026-12-10 — blok 02
[Záznam FIX-141-05](FIX_141_BLOK_02_STATISTIKA.md): přesně schválená tabulka, samostatná konzervativní domácí evidence, uložení pořadí v layoutu, nápověda. Čeká ověření nové CI a vizuální akceptace; diagnostika skutečné topologie chybí. Další krok ověřit blok 02. Bez release.

## Průběh 2026-12-10 — blok 03
[Záznam FIX-141-04](FIX_141_BLOK_03_SCROLL.md): stabilní souhrny, scroll skutečného kontejneru, detail historie bez destruktivního překreslení, přímý výběr variant. CI a fyzická akceptace čekají. Bez release.

## Průběh 2026-12-10 — blok 04
[Záznam FIX-141-02/06](FIX_141_BLOK_04_VARIANTY.md): skutečné rozsahy solveru, oba způsoby hledání, dva grafy a bilance; čeká CI a replay vlastníka. Jednodenní spojení vyžaduje doložený půlnoční SOC, zítřejší podmíněný plán vyžaduje stávající revalidaci. Bez release.

## Průběh 2026-12-10 — blok 07
Výslovný pokyn vlastníka. [Záznam REQ-141-03](REQ_141_BLOK_07_POCASI_FVE.md): jednotná predikce, nativní časová řada, kalibrace, konfigurace jedné roviny a souhlas s polohou. Full 546/510/36/0 na 3673293, následný SHA 5f933d6 s dodatečnou regresí, finální CI čeká. Reálné externí služby a fyzické zařízení neověřeny. Bez release; další krok souhrnný audit a dokončení otevřených akceptací.
