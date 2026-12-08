# Úsek 07 — matice priorit a jedno vlastnictví (1.3.3)

## Rozsah
Vývojová větev `stabilization-1.3.x`. Závazné je `PLAN_STABILIZACE_1_3_X.md`.
V tomto úseku se mění pouze deterministický výběr priorit. Fyzické ochrany,
obnovovací žurnál a měřené omezení 3 kW zůstávají v `native_runtime.py`.
Úsek 08 řeší samostatně detailní testy obousměrného přebírání a readbacku;
úsek 09 výpadky, časové pojistky a fault injection.

## Autorita a pořadí
| Pořadí | Režim | Vztah k ostatním |
| --- | --- | --- |
| 1 | Ruční prodej | Výhradní Deye, Low SOC, export a STOP Zappi. Ostatní režimy čekají. |
| 2 | Auto Grid / FVE / NT (právě jeden) | Vlastní Zappi; v NT/Grid také Low SOC 99. Ochrana domácnosti může přistoupit; nabíjení baterie jen při samostatně potvrzeném bezpečném souběhu. |
| 3 | Domácnost NT | Drží Low SOC 99 s obnovením původní hodnoty. Samostatné nabíjení baterie blokuje. |
| 4 | Ruční nabíjení baterie | Má přednost před baterií AI uvnitř platného okna. |
| 5 | Baterie AI | Běží, pokud není blokována vyšší prioritou a existuje platný schválený plán. |

Jedno **vlastnictví** znamená jedinou trvalou transakci/snapshot.
Více názvů v `owners` znamená výslovně slučitelné spoluvlastníky
téže transakce, nikoli dvě nezávislé sady fyzických příkazů.

### Co matice NEDĚLÁ
- Nevydává příkazy, nepotvrzuje Deye/Zappi a nepovoluje přímé LIVE.
- Kandidát souběhu auta a baterie není schválením: nutný readback všech
  šesti programů, nové měření toku baterie, 30 s stabilita a nejvýše
  3000 W nastaveného výkonu; bez spolehlivého měření se výstup blokuje.
- Při STOP, konkurenčním řadiči, BMS/alarmu, stale datech nebo při aktivní
  obnově se priorita nesmí použít k obcházení brány.
- SIM a LIVE čtou stejnou matici, ale SIM nikdy neprovádí fyzický zápis.

## Implementace a akceptace
- `priority_matrix.py`: jedna deterministická deklarace pořadí,
  prostředků, kompatibilit a odložených požadavků.
- `native_runtime.desired`: vybírá primární režim a auto přes tuto matici;
  fyzická bezpečnost i původní pořadí zůstávají zachovány.
- `mode_coordinator`: starší referenční simulace používá stejné
  pořadí ruční prodej / auto / domácnost; skutečné povely SIM již
  vykonává společný nativní řadič 1.3.2.
- `test_priority_133.py`: všechny booleovské kombinace režimů včetně
  odmítnutí více režimů auta a regresní rámce pro Deye/Zappi.

## Rozdíly a omezení porovnání 2.6.4
Interní `engine/controller264.py` a historické YAML 2.6.3 v repozitáři
jsou sekundární reference. **Přesný archiv 2.6.4 FINAL OPRAVENO nebyl
v tomto chatu přímo k dispozici**. Proto nelze poctivě potvrdit
úplnou paritu priority s posledním nasazeným YAML 2.6.4.
Tento bod zůstává akceptační výhradou úseku 07 a nesmí být
označen jako fyzické nebo produkční ověření.

## Výsledky CI (8. 12. 2026)
- Commit `1474c2d`: cílená sada 44/44 OK včetně hash/syntax kontrol, GitHub Actions 48027205772.
- Úplná CI: 242 testů (206 OK, 36 skipped), bez selhání, GitHub Actions 48027205720.
- Izolovaný HA Core smoke: 2026.11.0 a 2026.12.0, oba úspěšně, GitHub Actions 48027205716.
- Fyzické zařízení Deye/Zappi nebylo těmito CI testy připojeno. Přesná shoda se zdrojovým ZIP 2.6.4 není doložena.

## Revize úseku 07 (2026-12-08)
- Ověřen skutečný native.desired, společná matice, jednotlivé režimy, starší interní controller264 a energy_coordination. Přesný ZIP opět nenalezen v Project/Library ani v dostupných souborech. Historické zdroje nenahrazují přesnou paritu.
- Zjištěno: při čekání auta na bezpečný start se ochrana domácnosti nepovolila z idle, ač je samostatně požadována. Nyní lze bezpečně zřídit house snapshot při potvrzeném STOP/no_grid; existující house snapshot se zachovává, cizí FAST/Grid ani jiná transakce se nepřebírá. Přednost prodeje beze změny. Změněno očekávání příslušného testu z žádné akce na house (záměrná změna funkce, nikoli odstranění testu).
- Přidány přímé testy výhradního prodeje se všemi dalšími požadavky a nepřevzetí cizího FAST/Grid. Čeká CI. 07 zdrojová výhrada trvá.

- CI 48038542827 neprošlo: test_house_off_does_not_stop_grid čekal pouze na fázi run, která nově nejprve znamená house. Test rozšířen: nejprve explicitně ověřit house a originální snapshot, poté počkat na car/run a skutečný FAST, zkontrolovat zachování snapshotu, teprve poté vypnout house. Původní závěrečné aserce zachovány. Opakované CI čeká.

- Opravný commit d0e833c: 48038989047/48038989087/48038989036 success, 267 testů celkem, 231 OK, 36 skipped. Závěrečná kumulativní CI e6283cc rovněž success. Přesný ZIP stále chybí, 07 NEUZAVŘEN.

## Nový referenční podklad 2026-12-08
Uživatel poskytl 2.6.4 FINAL OPRAVENO (4). Integrita archivu ověřena, [REFERENCE_264](vyvoj/REFERENCE_264.md). První srovnání bezpečnostních invariant a UI zaznamenáno. Dokončit úplnou matici priorit a výjimek; nezavádět zpět slabší ochrany ani starou architekturu. Akceptace 07 zatím otevřena.
