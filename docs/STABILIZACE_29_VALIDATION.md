# Úsek 29 — závěrečná validační a zátěžová sada

Základ 947f2f0, 28 technická CI success s výhradou chybějícího nového úplného referenčního ZIP diffu. Rozsah: kompletní regrese, parity/fault/browser, přímý upgrade přes skutečný HA Core, Hassfest i katalogové kontroly, syntetická storage zátěž, kontrola nulového ResourceWarning SQLite v plné sadě. Bez publikace.

- 32 000 různých syntetických událostí s přibližně 4 KiB payloadem, 64 revizí modelu/konfigurace, 1000 auditovaných výpočtů, plná integrita a měřená skutečná velikost DB, search limit, log export SHA, online backup se skutečným paralelním zápisem 50 událostí, snapshot má původní počty, živá DB nové, validace rozbaleného archivu, restart bez změny historie. Cílem je více než 64 MiB DB, nikoli tvrzení o výkonu mnoha GB. Časy/velikosti získat z SEA_LOAD_RESULT logu.
- O05: explicitní closing ve dvou testovacích případech a v smoke scriptu; CI odmítne SQLite ResourceWarning z testů/load. Nejde o důkaz absolutně nulových leaků za všech okolností.
- Hassfest a plný katalog běží i na vývojové větvi; rozhodnutí vlastníka o nepřidávání do veřejného katalogu a nezměněné licenci z AUDIT.md zůstává. Katalogový neúspěch nesmí být vydáván za úspěch. Technické kontroly přímého repozitáře vyhodnotit zvlášť. Žádné skutečné UI stažení.
- Skutečné HA smoke zachovány na 2026.11.0 a 2026.12.0: 117 entit, přímý upgrade z tagu v1.3.0, model/konfig/historie, SHA/CRC a restart. Žádné připojené Deye/Zappi.

## Fyzická akceptace (neprovedeno v CI)
1. Záloha HA, bezpečný STOP a potvrzená původní recovery, výhradní vlastnictví Deye/Zappi. Testovací release pouze na výslovný souhlas. Instalace/přímá aktualizace z Marketplace bez meziverzí, zkontrolovat mapování a model, restart, žádný automatický LIVE.
2. SIM s reálnými daty přes NT a VT; graf dne/zítřka, tarify a BMS, ruční a automatické přepočty a diagnostika, nula fyzických povelů. Porovnat skutečné měření a čas reportů, exportovat soukromou diagnostiku.
3. Pouze za účasti uživatele a při splněných branách postupně zkusit samostatnou baterii, auto NT/FVE/Grid, domácnost NT, ruční nabití a prodej; potvrdit původní/nové registry a Low SOC, STOP a recovery. Souběh v obou pořadích: všech šest registrů a měřený DC tok <=3 kW, stabilita a časové limity, nový report před FAST, návrat původních hodnot.
4. Výpadek HDO/BMS/ceny/Zappi/Deye, zpožděný report, restart při aktivní transakci, souběžný řadič, audit/disk fault bezpečně simulovat pouze v kontrolovaných podmínkách. Žádné násilné přerušení živého systému bez bezpečné přípravy. Ověřit STOP bez nového povelu, obnovu po návratu komunikace, notifikaci telefonu; skutečná recovery nemůže garantovat fyzický povel při nedostupnosti zařízení.
5. Ověřit přípojkovou bilanci proti fakturačnímu měření, FIFO a neznámou cenu, zisk/účinnost a kvalitu dlouhodobé predikce. Zkouška obnovy úplně zničené DB pouze v kopii testovacího prostředí, nikoli živá historie.

Stav: implementované ověření, CI a měření čekají. 30 až po vyhodnocení.
