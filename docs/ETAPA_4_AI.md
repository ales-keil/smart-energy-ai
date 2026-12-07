# Etapa 4/5 — AI, plánování a ekonomika (dev.9)

Referenční zdroj: Energie AI 2.6.4 FINAL OPRAVENO, `core/ai_engine.py`, `energy_plan_policy.py`, `energy_adaptive.py`, `energy_forecast.py`, `energy_accounts.py`, `energie_bilance_site.py`. Optimalizační algoritmus a ekonomické strategie nepřepisujeme; úpravy jsou v adaptaci vstupů a životním cyklu, ve sběru skutečných měření a v ochranných podmínkách.

| Oblast | Změna a kontrola | Omezení |
|---|---|---|
| Plánovač | Stejné vstupy, stejná okna, horizont a celý objekt ekonomiky ve 3 offline scénářích (NT SOC 21 %, VT SOC 70 %, NT SOC 40 % s prioritou auta) proti přímo spuštěnému referenčnímu Pythonu 2.6.4. | Není důkaz parity pro všechny tarify, strategie a měření. |
| SIM | Cena pouze z aktuálních zdrojů jako LIVE; samostatný plán respektuje vlastní nastavení režimů a rezervace. | Žádná fiktivní fyzická měření. |
| Adaptivní plán | Zachovat schválenou aktivní akci, fyzickou časovou pojistku a starý plán při neplatné nebo mezitím změněné ceně, tarifu, SOC, BMS, horizontu či časovém slotu. Při odmítnutí kandidáta zachovat možnost dalšího pokusu po nabíjení. | Během aktivního okna povolen pouze kompatibilní přepočet; ostatní čekají na ukončení. Fyzické časování neověřeno. |
| Učení | Nový read-only Recorder bootstrap dle mapování a historických jednotek W/kW, posledních 14 dnů, jednou denně, s časovým a velikostním limitem. Budoucí záznamy ignorovány. Bez nakonfigurovaného wallboxu je dům měřený celkový UPS odběr; pokud je wallbox nakonfigurovaný, ale data chybí, nelze jeho spotřebu považovat za nulu. Modelové charakteristiky nabíjení nadále vyžadují skutečné vhodné měření. | SQLite Recorder se standardním schématem a historií jednotek; při jiné DB nebo nekompatibilním schématu pokračuje živé učení. Starší naučené profily se při změně měřicí hranice nemažou automaticky; jejich dlouhodobá homogenita není zaručena. |
| Účtování | FIFO ignoruje duplicitní a zpětné časy; po mezeře nebo změně směru neznámou cenu zásoby odvodí konzervativně ze SOC, nikdy jako bezplatnou energii. Aktuální výkupní cena musí patřit do čtvrthodiny. Rozpor HDO a rozvrhu ponechává spotřebu neoceněnou. | Zisk je odhad ze skutečně pokrytých a oceněných úseků, ne faktura distributora. |
| Historie | Import uzavřených dnů 2.6.4 je opakovatelný bez překryvu. Cíleně ověřen rollback při chybě druhé evidence. | Nepřenáší otevřené FIFO loty, carry bez jistého období ani jednotlivá historická měření; původní 2.6.4 historie zůstává samostatně zachovaná. |
| Zálohy | Kontrolní součty i pro auditní soubory; starší zálohy jsou čitelné. Kontrola obnovovacího žurnálu před rollbackem, žádná aktivace historických povelů. Zobrazená FIFO zásoba po obnově čeká na nové měření. | Záloha není úplný backup HA; obnova vyžaduje bezpečný STOP a shodnou konfiguraci. |
| Telefon | Při adaptivní změně plán obsahuje původní/nová obchodní okna a ekonomický odhad. U průběžného nabíjení notifikace pouze při změně prodeje, nejvýše po 15 minutách jako v 2.6.4; neúspěšná služba je WARNING. | Skutečné doručení do mobilní aplikace nebylo ověřeno. |

## Testování

161 testů celkem, 125 úspěšných / 36 přeskočených bez historických archivů, 0 neúspěšných. 11 nových regresí v `test_stage4_129.py`; tři samostatné referenční porovnávací běhy. Testy používají syntetická měření, mock HA API a lokální kopii Recorderu. Python compileall a Node syntax check OK. Dřívější ResourceWarning v testech trvá. Žádné skutečné zařízení, plná shoda 1:1 ani bezobslužný LIVE nejsou prokázány. Etapa 5 zůstává otevřená.
