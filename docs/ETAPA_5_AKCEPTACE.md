# Etapa 5 – závěrečná akceptace 1.2.0-rc.1

Referenční zdroje: tři dodané YAML pohledy 2.6.4 FINAL (Automatizace, Nastavení automatizací, Přehled a plán), stávající Diagnostika a schválený plán pěti etap. Zachována maximální desktopová šířka 1160 px a pořadí Automatizace / Přehled a plán / Diagnostika / Nastavení automatizací. Mobilní samostatný pohled je mimo rozsah.

| Referenční celek | Výsledek kandidáta | Zbývající ověření/rozdíl |
|---|---|---|
| Automatizace | Auto a domácnost, sedm přepínačů, samostatné STOP, odblokování, stavové zprávy, dvě karty uzavřených statistik, vysvětlení FIFO | Skutečné HA entity a fyzické povely nebyly ověřeny; stavy SIM jsou návrhy, ne fyzické potvrzení. STOP baterie vypíná AI a ruční nabíjení jako batt_stop. |
| Nastavení | Karty režimů, vlastní parametry AI a notifikace, stav a konec prodeje, nezávazný náhled, BMS, read-only registry, diagnostika přesunuta | Přímé registry nejsou ovládací prvky; časová pojistka v LIVE není vypnutelná. Chybějící registry jsou zobrazeny jako nedostupné. Ruční délka prodeje zůstává v minutách, nikoli HH:MM; čas doplnění plánu je minuta dne. Nastavení při LIVE je omezeno bezpečnostními podmínkami. |
| Přehled a plán | Skutečná měření, SIM a případně 2.x, dnešní/zítřejší graf, časová a cenová osa, detail plánu, ekonomika, stavové zprávy, učení a předpověď, BMS, FIFO a pokrytí finanční bilance | Nativní SVG není ApexCharts; původní grafy a všechny detailní markdownové atributy nejsou doloženy pixelově nebo významově 1:1. Časové řady a původní detail plánovače nelze označit za kompletní repliku. |
| Diagnostika | Startup audit, Self-Check na vyžádání, logy, export včetně nouzového ZIP, zálohy a model, import uzavřených dnů | Vše v jednom panelu; fyzické ověření závisí na HA. |
| Instalace | Kumulativní strom, schémata 2/1 a migrace podle dev.7; stejné unique_id, adresář dat, konfigurace | Úplná matice všech historických instalací a reálný průvodce neověřeny. |
| Řízení a AI | Sedm oddělených režimů, společná brána a ochrany, adaptivní plán a souběh do 3 kW, účtování skutečných dat | Podrobná omezení v ETAPA_3_RIZENI.md a ETAPA_4_AI.md; samostatný LIVE fyzicky netestován. Ruční HDO jen SIM. Otevřená historická FIFO zásoba a jednotlivé vzorky se nepřenášejí. |
| Distribuce | Číselná verze v manifestu/const/UI/CHANGELOG. CI workflow pro syntaxe, integritu, regresi a tagovaný prerelease. | Vzdálený běh, oprávnění Actions a vznik releasu musí být potvrzeny na GitHubu. Stabilní tag se nevytváří automaticky. |

## Ověření a podmínky FINAL

- 165 offline testů celkem: 129 prošlo, 36 přeskočeno kvůli nedostupným historickým archivům, 0 neúspěšných. Čtyři nové testy plus rozšířený skutečný Python package lifecycle s mock HA API. Python compileall a Node syntax check OK.
- Náhled nad stejným snímkem má shodná plánovací okna a nezmění SQLite, model, původní vstupy ani uložený plán. API a ruční Self-Check nevysílají fyzické povely v testovaném SIM. STOP baterie nezruší jiné nezávislé režimy v testovaném scénáři. Browser testuje čtyři panely, tlačítka a oddělení diagnostiky.
- Na skutečné instalaci nejprve potvrdit opakovaný start, doplnění konfigurace, pravidelné vzorky SOC/BMS/HDO/cen, grafy, náhled, export, Recorder a mobilní notifikaci. Pak kontrolované fyzické testy každého režimu, souběhu, STOP, výpadku, obnovení registrů a restartu. Doložit chybějící historické scénáře a vizuální shodu. Bez těchto výsledků zůstává označení RC a doporučený režim SIM s 2.6.4 jako řadičem.
