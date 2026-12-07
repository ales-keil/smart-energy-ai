# Smart Energy AI 1.1.0 – technická kontrola

## Vstupy
- Energie_AI_integrace_1.0.1_SIM(1).zip (základ integrace)
- Energie_AI_v2_6_3_komplet.zip (produkční plánovač a přesný základ volitelné úpravy původního YAML)
- Předávací balík a noční diagnostický export (regresní testovací vstupy, nejsou součástí tohoto ZIPu)

## Výsledky skutečně provedených kontrol
- 64/64 offline testů: 36 aktualizovaných regresních testů 1.0.1 a 28 nových testů. Pět původních testů vyžadovalo změnu očekávání: samostatný SIM při legacy STOP, nová verze v exportu, jediná povolená nativní cesta zápisu, oddělené počáteční modely při replay. Nezávislé replay testy nad dvěma skutečnými diagnostickými vstupy nadále porovnávají celý kandidátní plán s původním výsledkem.
- Syntaxe Python ověřena AST, JSON načtením, JS `node --check`, přídavný YAML parserem a kontrolou umístění ochranných podmínek.
- Produkční ai_engine.py: změněny pouze importy vlastních modulů na relativní; optimalizační logika beze změny. Vybrané čisté produkční moduly přeneseny, nikoliv původní shell controller.
- Nové testy: zámek 2.6.3, STOP a SIM bez zápisu, potvrzení rizik, platnost HDO a přechod tarifu, alarmy, BMS 0, připojené auto, izolované nastavení/model, časové okno nabíjení, uložení zálohy před příkazem, čekání na readback, obnovy nabíjení a prodeje, restart a ztráta zámku, nečitelný žurnál.

Spuštění testů s vlastními původními přílohami:
```
ENERGIE_HANDOFF=/cesta/Energie_AI_predani_Work_2026-12-06.zip ENERGIE_NIGHT=/cesta/energie_ai_export.zip python -m unittest -q test_offline test_101 test_live_110
```
Testy nového řadiče samostatně: `python -m unittest -q test_live_110`. Testovací zařízení jsou mocky, nikoli HA nebo Modbus. Výstup posledního běhu v TESTY.txt.

## Rizika a nedokončené funkce
- HA není nainstalovaný v testovacím prostředí, neověřeno skutečné načtení, API, registrace panelu a polling/readback skutečných zařízení. Modelované úspěšné zápisy nejsou důkaz kompatibility s měničem.
- Při výpadku HA prodej nemá nezávislou hardwarovou časovou pojistku, nabíjecí TOU se může opakovat další den. Vyžadován dozor a výslovný souhlas. Při selhání zámku se neprovádí nové zápisy ani obnova, která by mohla kolidovat s jiným vlastníkem. Při nedostupnosti registrů či disku může být nutný ruční zásah. Kooperativní zámek negarantuje blokaci cizích automatizací nebo externích klientů.
- LIVE je experimentální, pouze známý Deye profil, auto odpojené. EV, bojler, manuální režimy a domácnost NT nejsou ovládané. Automatická změna schváleného LIVE plánu vypnuta; bezpečnostní podmínky kontrolovány průběžně. Rozšíření až po ověření nativní základní smyčky.
- Vlastní učení ze skutečných dat, ne virtuální baterie. Nová finanční historie nezačíná s historickou bilancí 2.x; vykazuje pokrytí. Pasivní měření, ne samostatné aktivní spuštění. Místní notifikace, ne telefonní.
- Záměrně neprováděna změna domény, přejmenování existujících dat ani reorganizace všech adresářů. Zdrojový kód v custom_components, data v již používané vlastní složce. Žádný zásah do GitHubu ani živého HA.
