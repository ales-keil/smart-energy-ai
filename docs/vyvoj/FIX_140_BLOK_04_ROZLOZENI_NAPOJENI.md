# Blok 04 — FIX-140-03/04
2026-12-09, základ 70aeba0cd8aa8d289672a6d391d39d08d1fd74d8; 03 technicky uzavřen. Stav implementace předaná do CI, bez vydání.

## Rozložení
Pořadí je jediný seznam existujících ID karet. V editaci každé přemístitelné karty vstup 1..N, celé číslo, změna přesune položku a přečísluje všechny. Neplatný vstup vrací potvrzenou pozici a vysvětlení. Zachovány šipky, drag&drop, šířka, skrytí, samostatný PC/mobil profil, CAS, reset i zrušení. Počet N je počet aktuálně přemístitelných karet, nikoli pevně chráněných. Pevná první karta Nastavení diagnostiky před chráněnými kontrolami, nelze ji skrýt/přesunout; ostatní existující ochrany beze změny. Dříve uložené pořadí zůstává, neexistující karty zachovány jako dříve. Layout schema 1 doplněno o klíč stránky 4, identita 0–3 a tvar záznamů neměněny. Nová karta napojení je jediná chráněná karta této stránky, není co přeřazovat; layout toolbar zůstává konzistentní.

## Konfigurace napojení
Pátá záložka vedle Nastavení automatizací (bez duplicity ve staré kartě). Tlačítko Test napojení vyžádá čerstvé existující admin-only GET /api/energie_ai_sim/health, nikoli self_check nebo řídicí příkaz. Čtení stavu entit a atributů, registrace služeb přes has_service, žádný transport, notifikace nebo zápis konfigurace. Výsledek čas, souhrn OK/odvozeno, nenastavené (povinné), chybné/nedostupné, vypnuté. Filtry Vše, Nenastavené, Povinné nenastavené, Volitelné nenastavené, Chybné a nedostupné. Povinné podle existujícího profilu a povolených režimů, odvozené BMS/HDO oddělené, TUV vychází z REQUIRED_MAP. Pouze informace, nikoli změna validace ani LIVE povolení. Nula se zobrazuje jako nula, neznámé jako —. Volitelné vypnuté skupiny nejsou nenastavené chyby. Po neúspěšném testu poslední známý výsledek výslovně neaktuální. Nastavení mapování zůstává v existujícím OptionsFlow a bezpečnostní podmínky beze změny. Stav OK pouze registrovaná služba/platné čtení; ne doklad fyzické funkce.

## Testy
test_mapping_layout_post140.py: kontextová povinnost, volitelnost, BMS, ruční HDO, vypnuté moduly, neplatná jednotka/stáří, registrace služeb, SQLite layout původních stránek a 4, browser číselná pozice a reindex, neplatné, cancel a PC/mobil, nové záložky/filtry/Test a chyba GET. Upraven test_ui_135.py pro nové umístění napojení. CI dosud neověřeno. Před uzavřením ověřit úplné CI, Core/storage/load; případné chyby opravit v 04. Fyzické ověření a screenshot akceptace oddělené. Nezahajovat 05 bez pokynu, žádný release.

## První CI
SHA 05bdc33abf25124f1c285cb2dc0f7f0a73dfe119: full 48342050883, 485 testů / 448 OK / 36 skipped / 1 failure (historický browser kontrakt čtyř záložek). Nové testy 04 prošly. Opravena očekávaná pátá záložka ve starém testu, žádná změna runtime. Core 48342050975 oba OK, storage 48342050790/load 48342050805 OK, katalog 48342050813 failure. Druhé CI nutno ověřit před uzavřením.

## Druhé CI — technicky uzavřeno
SHA 89bab5865285301c03ea1c5d9cd2cba775919bb7: [full](https://github.com/ales-keil/smart-energy-ai/actions/runs/48347945730) 485 / 449 OK / 36 skipped / 0 chyb (48,645 s), všech pět nových testů OK. Storage 48347945525, load 48347945534 OK, katalog 48347946469 failure. Core původního identického runtime 05bdc33 obě verze OK; opakovaný Core běh 48347945491 v době zápisu ještě běžel. Fyzické napojení vlastníka a screenshot akceptace chybí. Vlastník povolil 05.
