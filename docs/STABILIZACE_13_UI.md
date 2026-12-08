# Úsek 13 — inventura zdroje a celodenní grafy
Základ: dodaný archiv (4), SHA256 viz vyvoj/REFERENCE_264.md, skutečné soubory pohledy/01_Automatizace.yaml, 02_Nastaveni_automatizaci.yaml, 03_Prehled_a_plan.yaml. Původní osobní entity se nekopírují. Uvedené názvy a účely slouží jako sanitizovaná inventura pro další chat.
| Původní karta | Aktuální náhrada / další úsek |
|---|---|
| 01 Auto | modeCards: tři režimy, stav/SOC/výkon, STOP auta |
| 01 Domácnost | modeCards: prodej, nabití, AI, NT; centrální a samostatné STOP, odblokování |
| 01 Úplné stavové zprávy | statusBlock, vlastníci, fáze, recovery |
| 01 Potvrzené statistiky 7 dokončených dní / celkem bez dneška | tradeBlocks, FIFO a cashflow, ekonomická úplnost 16–18 |
| 01 Jak číst výsledky | vysvětlení na stránce, individuální nápovědy 15 |
| 02 Auto NT / FVE / Grid | modeSettings, samostatné parametry a read-only data |
| 02 Prodej manuál | saleStatus, čas/SOC/cena/podmínky/limit, skutečný exportní registr |
| 02 Baterie AI | ai-settings, strategie, BMS, replan, vlastní parametry |
| 02 Diagnostika AI / pouze náhled / notifikace na telefon | diagnostika, planTools, notify parametry; 15 nápověda, 22–24 detail |
| 02 Nabití manuál / Záloha AI / Obnova AI / Reset učení | modeSettings, backupBlocks v diagnostice |
| 02 Přímo ze střídače / Domácnost NT / Jak číst výsledky / BMS | read-only registry, modeSettings, bmsBlock; 15 úplnost nápověd a mapování |
| 03 Společný průběh a plán | statusBlock, živá měření, plán/časová osa, nová planEvidence, stav adaptivity |
| 03 Dům UPS/FVE/auto/síť/baterie/SOC | živé hodnoty v kW, SOC %, nepřičítat auto podruhé |
| 03 Celková finanční a energetická bilance 7/30/60 | site_stats, úplnost a kvalita; přesná ekonomická parita 16–18 |
| 03 Baterie AI – detail plánu | planEvidence, windows (od/do, akce, výkon, energie, průměrná cena, koncové SOC), plánovaná ekonomika, NT poznámky, HDO, rezerva a noční cíl; další detail ekonomiky 18 |
| 03 Plán baterie AI dnes / zítra | calendarChart, 92/96/100 slotů, jedna osa Kč/MWh, nula není mezera, NT/VT/mixed/unknown, původní a revidovaný plán, skutečné vzorky výkonu a SOC v detailu |
| 03 Učení a předpověď / Aktuální hodnoty | forecast a měření/BMS/odchylky, širší učení 19–21 |
| 03 Obchodování s baterií 7 dní / celkem bez dneška | tradeBlocks, ekonomická akceptace 16–18 |
| 03 Diagnostika / Jak číst výsledky | vlastní záložka a planTools; parametry ceny VT v nastavení, další diagnostika 22–24, nápověda 15 |
Implementace 13 používá autoritativní calendar_days a plan_history z bloku 04, nikoli odhad dne v browseru. Zachována fallback cesta pro starší API bez kalendáře, se stejnou cenovou jednotkou. Zdroj zvolen podle režimu, fallback kandidát výslovně nezávazný. Skutečné vzorky nejsou interpolace, neaktuální stav jen pro prezentaci. Zatím žádná nová finanční logika, layout nebo konfigurace mapování. Browser test test_ui_135.py ověřuje DST, společnou osu, nulovou a zápornou cenu, mezery, historické a měřené údaje, mobilní render. CI zatím neověřeno. Zbývající podrobnosti údajů (např. úplný detail obchodních cyklů) spadají do 18 a závěrečné matice 28.
