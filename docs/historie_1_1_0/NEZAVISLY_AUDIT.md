# Smart Energy AI 1.1.0 – nezávislý technický audit

Datum: 7. 12. 2026 | Rozsah: dodaný ZIP 1.1.0 a přiložený audit. Bez zásahu do zdrojové verze.

## 1. Ověření

- 38/38 položek SHA256SUMS.txt souhlasí.
- `python -m unittest -q test_live_110`: 28 testů, OK.
- `python -m compileall -q custom_components`, `node --check custom_components/energie_ai_sim/frontend/panel.js`, načtení všech JSON a přibaleného YAML: OK.
- `test_offline` a `test_101` nelze spustit: chybí vstupy ENERGIE_HANDOFF a ENERGIE_NIGHT. Původní tvrzení o 64 testech tedy není nezávisle ověřené.
- HA Core ani fyzický Deye nejsou dostupné. Mock FakeCo.advance obnovuje čas hlášení všech entit, FakeServices v základním scénáři okamžitě potvrzuje změny. To nezastupuje reálný polling a readback.

## 2. Reprodukované nálezy a akceptační kritéria

Cesty níže jsou relativní k `custom_components/energie_ai_sim/` v původním ZIP. P0 = blokátor bezobslužného LIVE, P1 = opravit před stabilním vydáním.

| ID | Priorita | Zdroj | Reprodukovaný výsledek | Akceptační kritérium |
|---|---|---|---|---|
| LIVE-01 | P0 | live.py:318–345 | Při běžícím nabíjení změna nesouvisejícího CHARGING[0] na unavailable; STOP vyvolá ValueError, 0 nových zápisů, CHARGING[1] zůstane Grid. | STOP deaktivuje všechny dostupné aktivní programy prioritně, nedostupné ponechá jako nevyřešené, zálohu nesmaže a vydá konkrétní varování. Při ztrátě vlastnictví nesmí zapisovat. |
| LIVE-02 | P0 | live.py:146–165, 307–312, 360–361; monitoring.py:25–45; engine/nt_baterie.py:hdo_info | Odstranění NT intervalů z rozvrhu při živém NT: valid=True, conflict=False, action_for povoluje nabíjení, zatímco validity vrátí chybějící pokrytí. | Každá aktivace i pokračování ověří pokrytí aktuálního času, platnost HDO a soulad tarifu; plán se při přechodné chybě nemaže. |
| LIVE-03 | P0 | live.py:374–384 | Ve fázi run změna reported u POWERS[0] na t−301 s beze změny hodnoty. Řadič zůstane LIVE/run. | Pro průběžnou kontrolu a před povolením akce znovu ověřit čerstvost, dostupnost, rozsahy a podmínky, nikoli jen hodnoty. Práh odvodit z reálného pollingu. |
| LIVE-04 | P1 | engine/nt_baterie.py:price_data; live.py:action_for | Cenový senzor s platnými časovými položkami a reported t−86400 je stále přijat pro prodej. | Rozlišit platnost cenového horizontu a stáří zdroje, odmítnout neověřenou cenovou informaci podle smluveného zdroje; nedoporučuje se jeden krátký timeout pro všechny senzory. |
| LIVE-05 | P1, rozhodnutí strategie | engine/energy_plan_policy.py:runtime_block | Prodej při −1 Kč/kWh a následující ceně 20 Kč/kWh je povolen (průměr 9,5 Kč/kWh, minimum 7 Kč/kWh). | Doporučené pravidlo: nevykonávat řízený prodej při záporné aktuální výkupní ceně. Neměnit optimalizátor bez schválení ekonomického pravidla. |

### Reprodukce

Z kořene rozbaleného archivu lze využít existující `test_live_110.fixtures`, `make_plan`, `FakeCo`, `Live`, `own_states` a `action_for`. LIVE-01/03: spustit mock řadič v platném nabíjecím okně až do run, změnit jediný uvedený registr a zavolat tick (pro LIVE-01 nejdříve command stop). LIVE-02: odebrat NT intervaly z atributu schedule ve fixture pro 02:00, ponechat živé NT a odpočet a ověřit action_for i validity. LIVE-04/05: fixture 08:15, SOC 50 %, prodej 08:15–08:45, nastavit ceny −1000 a 20000 Kč/MWh v jednotlivých čtvrthodinách, případně reported snížit o 86400 s. Výše uvedené scénáře byly provedeny offline, bez příkazů skutečnému zařízení.

## 3. Další nálezy ze statické kontroly

- `__init__.py:148–174`: před spuštěním LIVE/recovery loop probíhá první výpočet monitoringu a registrace panelu a entit. Obnova po restartu tak závisí na úspěchu této inicializace; vhodné zahájit ji nezávisle na nepovinné diagnostice a UI. Ověřit HA integračním testem.
- `live.py:239–283` a `__init__.py:176–196`: unload nastavuje closing, ale command ho nekontroluje. Ošetřit souběh REST příkazu s reload/unload a otestovat paralelní STOP/ARM/options. Reálný závod v HA nebyl reprodukován.
- `live.py:91–104, 326–345`: zámek je pouze kooperativní, nelze bezpečně zapisovat bez vlastnictví. Při výpadku HA není potvrzena nezávislá pojistka pro export ani jednorázovost nabíjecího TOU. Tento limit je zdokumentován, nikoli odstraněn.
- `live.py:120–133`: přísná závislost LIVE na konkrétním wallboxu a všech 22 alarmech. Zachovat pro tento profil; později výslovně odlišit instalaci bez EV od ztráty dat existujícího EV. Neobcházet blokaci odpojením senzorů.
- `journal.py:69–82, 94–108, 121–137`: monitor počítá samostatný návrh i v LIVE. `plan_id` v tabulce vzorků identifikuje návrh monitoru, ne nutně skutečně vykonávaný plán; evidovat oba identifikátory a skutečnou fázi, aby porovnání nebylo zavádějící.
- `journal.py:29–49, 108–111, 155–168`: bez retenční politiky pro SQLite. Snapshot zahrnuje kompletní vstupy, model a plán; databáze roste s počtem výpočtů. Nastavit jednoduchou dokumentovanou retenci, export před úklidem a omezenou údržbu WAL. Zálohu LIVE nikdy automaticky nemažte.
- `live.py:203–210, 353–384`: JSONL rotuje 10 MiB + jedna předchozí generace. Některé důvody blokace/ukončení existují pouze jako proměnná status, nikoli událost. Při ztrátě zámku a jiných guard větvích je třeba explicitní událost. Logovat změny důvodů, nikoli každých 5 sekund stejný stav.
- `manifest.json`: verze uvedena, odkaz documentation vede na obecnou dokumentaci HA, nikoliv vlastní integraci. Historické dokumenty 1.0.1 existují, ale kumulativní CHANGELOG, schéma diagnostiky a podporované verze HA chybí. Verze se opakuje v několika modulech; kontrolovat shodu při sestavení balíku.
- `live.py` a více engine modulů: krátké názvy, jednopísmenné proměnné a zhuštěné příkazy zhoršují údržbu. Formátování a typy postupně v dotčených částech, nikoli hromadný refaktor zároveň s opravami LIVE.

## 4. Minimální diagnostika pro další verzi

Stávající SQLite, JSONL a ZIP export zachovat. V jedné časové ose propojit:
- verzi integrace, ID běhu, ID schváleného LIVE plánu a ID paralelního SIM návrhu;
- vstupy (stav, jednotka, stáří a kvalita): SOC, BMS, HDO, ceny, výkon baterie, FVE, dům, síť, auto;
- rozhodnutí: akce, plánovaný/omezený výkon, cílový SOC, důvod blokace, vlastník Deye;
- provedení: původní hodnota, požadovaná hodnota, ID příkazu, readback, odezva, timeout, obnova;
- výsledek: skutečný tok, odchylka od schváleného plánu, bilance, kvalita pokrytí, vstupy/verze modelu pro replay.

Logy: INFO změny fází a plánů, WARNING blokace/timeouty, ERROR chyby zápisů a obnovy. Rotace a retence dle objemu dat. Diagnostický export musí obsahovat i skutečný LIVE plán a navázané události, ne jen SIM. Žádné tokeny ani hesla.

## 5. Doporučený release postup

1. 1.1.1 – hotfix: reprodukované blokátory, kontrola cen, bezpečný lifecycle, diagnostika důvodů. Bez nových uživatelských funkcí a bez přejmenování domény nebo dat.
2. Ověření instalace/reload/STOP v HA Core v podporované verzi, offline testy všech nálezů i původních replay archivů. Fyzicky sledovaný test nabíjení, ukončení, prodeje a obnovy, chování při výpadku komunikace. Ověřit nouzové ukončení a nezávislé časové omezení prodeje před bezobslužným LIVE.
3. 1.2.0 až po stabilizaci: jednoduchá koordinace wallboxu, domácnosti NT a baterie, následně automatický přepočet schváleného plánu podle jasných pravidel. Bojler ponechat až jako pozdější volitelnou funkci.

Každý release: manifest, kumulativní CHANGELOG (Added/Changed/Fixed/Known issues), instalační a aktualizační postup, rollback, popisy entit včetně Required/Optional/Conditional, diagnostické schéma, výsledky testů (oddělit offline a skutečný provoz), SHA256. Aktualizaci dělat bez ztráty konfigurace, modelu a historie.

**Závěr:** SIM je vhodný pro další sledování s výhradou reálného ověření HA. LIVE není připraven na bezobslužný provoz; přednost má oprava ukončení, obnovy a konzistentních bezpečnostních podmínek. Audit neobsahuje upravenou integraci a nebyly provedeny žádné povely zařízení.
