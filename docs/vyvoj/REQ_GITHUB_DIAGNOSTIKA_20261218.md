# REQ-GITHUB-DIAG-20261218 — veřejná diagnostika jedním tlačítkem

**Zadání vlastníka 18. 12. 2026:** z telefonu bez dostupného diagnostického ZIPu; přímo v integraci odeslat diagnostiku za jeden den do stávajícího veřejného repozitáře. Povolení zveřejnění provozních technických dat neplatí pro přístupové údaje a soukromé soubory. Souvisí s [AUDIT-SPOT-20261218](AUDIT_SPOT_20261218.md); nemění plánovač ani jeho automatické přepočty.

## Implementace a používání

1. Diagnostika → Export pro rozbor → **Odeslat na GitHub (24 hodin)**.
2. Poprvé vytvořit fine-grained personal access token na https://github.com/settings/personal-access-tokens/new. Repository access: Only select repositories → ales-keil/smart-energy-ai; repository permission Contents: Read and write. Bez oprávnění k Actions/workflows. Nastavit dobu platnosti. Token zadat pouze do zaheslovaného pole v HA, nikoli do chatu nebo repozitáře.
3. Potvrdit veřejné odeslání. Každý report je samostatný adresář s UTC časem a náhodným suffixem ve větvi `diagnostics` stejného repozitáře. Větev vzniká až při prvním odeslání jako samostatná historie, pokud dosud neexistuje. Nezasahuje do hlavní/vývojové větve ani jejich CI. Staré reporty se automaticky nemažou.
4. Výsledek: odkaz, velikost, informace o případném částečném exportu. Při chybě není zobrazen úspěch. Opakované odeslání je samostatný report; souběh na jednom HA je odmítnut. Git ref se aktualizuje bez force, až když je celý commit vytvořen.
5. Token se až po úspěšném odeslání uloží do lokálního `.storage/energie_ai_sim_github_diagnostics.json` atomicky s právy 0600. Při příštím použití stačí prázdné pole. Pokud vyprší, zadat nový; odvolat lze na GitHubu. Nejde o šifrovaný trezor, přístup k HA zálohám/úložišti je nutné chránit. Token není v exportu ani generickém auditu API. Bez automatického uploadu.

## Rozsah a limity

- Skutečné klouzavé okno 86400 sekund od ručního stisku, nikoli datum posledního měření. Časy reportu v UTC; ceny a HDO si ponechávají původní časové pásmo a plánované časy.
- `report.json`: verze, období, počty, velikosti, příznak partial. `current.json`: aktuální bezpečně filtrované nastavení, stav, vstupy, plán a adaptivní kontext (pokud dostupné). `plan-runs-*.jsonl`: záznamy přepočtů, starý a navržený/uložený plán, rozhodnutí, ceny, HDO, BMS, plánovací čas 14:30. `samples-*.jsonl`: technická měření a kvalita vstupů. `logs-*.jsonl`: provozní čas, druh události, závažnost a vybrané technické hodnoty. Důvody jsou klasifikované, ne libovolný původní text.
- Pouze explicitně povolené struktury a hodnoty; žádné HA identifikátory vybrané uživatelem, názvy zařízení, uživatelská konfigurace mapování, IP, URL, tokeny, výjimky/stack trace, textové logy bez filtru, soukromé ZIPy/DB/zálohy. Jde o veřejnou projekci, nikoli ekvivalent úplného soukromého ZIP. Zobrazené hodnoty spotřeby a časů budou přesto veřejné, a odstranění větve nemusí odstranit kopie historie.
- NT blok 05 nahrazuje původní stropy 2 MB/12 000 řádků/časové omezení: všechny dostupné řádky požadovaného okna, části po cca 240 kB UTF-8 (větší jednotlivý řádek samostatně), žádný strop celkového objemu. Manifest v2 obsahuje počty, skutečné časové pokrytí, SHA-256 souborů a kódy chyb. Partial při nečitelnosti nebo neznámém čase; starší/nečasované řádky se nepublikují; v jednotlivých plánovacích záznamech mohou být plánované budoucí časy. Žádné automatické či periodické zálohování na GitHub.
- Pouze admin HA, samostatný příkaz před generickým auditem; funguje nezávisle na režimu STOP/LIVE, také s dostupnými nouzovými logy bez monitoru. Síť a SQLite čtení v executor jobu. Žádný povel Deye/Zappi ani změna rozhodování, původní ZIP i jeho filtr zůstávají.

## Akceptace
- [x] Lokální mock: přesné hranice 24 h, dnešní/zítřejší cena, HDO, 14:30, plánová historie a provozní vzorky; zamezení vložení testovacího tokenu a soukromého textu.
- [x] Mock Git: první orphan commit/ref, další commit s rodičem, žádné force, chyba bez uložení tokenu, shodná lokální práva 0600, dělení částí.
- [x] HA API shim: jen admin, povinné potvrzení, token mimo audit, chyba s citlivým textem se nevrací, žádná změna SIM režimu.
- [x] Cílené offline testy diagnostiky/startupu: 30/30 OK. Dalších šest existujících regresí verbosity a další testy podle CI; lokální Chromium chybí, browser scénář pro 1450/390 px doplněn do testu a čeká na CI. Syntaxe JS a Python OK.
- [ ] Skutečný GitHub upload z HA přes uživatelův token, restart a opakované odeslání, uživatelská akceptace. Bez skutečného tokenu či provozního HA nebylo provedeno reálné zveřejnění. Bez verze, release, merge. 
- Kód: `custom_components/energie_ai_sim/github_diagnostics.py`, `__init__.py`, `frontend/panel.js`; testy `test_github_diagnostics.py`, `test_startup_120.py`, `test_diagnostic_levels_post140.py`. Další krok: po autorizaci vydání standardního release ověřit v HA, pak získat provozní report pro audit 14:30.

## REQ-144-06 • 18. 12. 2026

V Diagnostice je stav denního přepočtu v pražském čase. Poslední pokus a poslední potvrzené uložení jsou samostatné hodnoty. U staršího záznamu bez přesného času se zobrazí pouze den. Při STOP se neuvádí termín dalšího pokusu. Zobrazený plán vychází ze stejného potvrzeného záznamu jako grafy.

V souboru `current.json` obsahuje `daily_status` časy v sekundách od epochy, zdroj, ID a meze dostupného plánu a případný interval ochrany. Při souběžném zápisu může vrátit jen `updating`. Podrobný text důvodu zůstává v HA. V historii `plan-runs-*.jsonl` hledej `audit.replay_context.daily_due` pro den požadavku. Kódy `wait_prices`, `wait_hdo` a `wait_action` označují čekání. Úspěch ověř podle `status=accepted` a výsledku uložení. Report má klouzavé okno 24 hodin, starší reporty zůstávají na GitHubu.

Výsledky technických zkoušek a hranice jejich platnosti jsou v [předání](PREDANI.md). Odeslání na skutečný GitHub z fyzické instalace nebylo provedeno.


## REQ-NT-05-20261220

Po stížnosti vlastníka na malý počet uploadovaných logů byly odstraněny limity celého exportu, zpřesněna veřejná projekce a doplněna kontrola úplnosti. Podklady, přesný rozsah, měření a testy: [blok 05](PLAN_STABILIZACE_NT_20261219.md#blok-05--úplná-diagnostika-24-hodin). Nenahrazuje soukromé úplné ZIP exporty. Zachovává nastavenou úroveň logování; záznamy, které nevznikly, nelze odeslat. Po uživatelském odeslání panel ukáže počty všech tří proudů. Bez automatického uploadu ani nové volby.
