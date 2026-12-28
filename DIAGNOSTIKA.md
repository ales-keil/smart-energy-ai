# Aktuální diagnostika samostatného provozu

Měření a diagnostika běží také při STOP. Návrh výkonu, skutečný výkon, potvrzení povelů, průběh obnovy, stav zařízení, přepočty a alarmy jsou aktuální data. Staré soukromé záznamy zůstávají čitelné; nejsou zdrojem rozhodnutí ani nových notifikací. V panelu Diagnostika je k dispozici vývoz ZIP a kontrola stavu. **Odeslat na GitHub (24 hodin)** exportuje všechny dostupné záznamy přesného klouzavého okna, nikoli celý soukromý ZIP. Už není omezeno 2 MB na typ dat ani počtem řádků. Panel zobrazí počty, velikost, případnou neúplnost a odkaz. Manifest report.json v2 obsahuje počet záznamů, první/poslední čas (UTC epoch), soupis částí s SHA-256 a kódy případných problémů. Identifikátory zařízení, tokeny, soukromý text a nepovolená data se nezveřejňují. Zachovává se úroveň logování LOW/MED/HIGH/DEBUG; skutečně neuložené záznamy nelze zpětně získat. Podrobnosti a používání: [blok 05](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md), [požadavek](docs/vyvoj/REQ_GITHUB_DIAGNOSTIKA_20261218.md).

## Jak dohledat událost

V panelu **Diagnostika** otevřete logy, vyberte období a stiskněte **Historie upozornění**. Textové hledání platí pro oba kanály. Uvidíte čas, zdroj, důvod, obsah a stav předání telefonu nebo Home Assistantu. Zavřením upozornění se historie nesmaže. Ruční smazání diagnostických dat smaže i tuto historii. Původní záznamy bez textu nelze zpětně doplnit. Stránka má až 200 položek. Pokud se při hledání uplatní limit 10 000 řádků nebo 3 s, zkraťte období nebo použijte ZIP.

| Co vyšetřujete | Co hledat v logu |
| --- | --- |
| Zappi nepotvrdilo FAST | Po vyčerpání tří pokusů hledejte `fast_mode_timeout` v historii oznámení, u STOP a v exportu. Při selhání mobilní služby lze rozlišit neúspěšné odeslání a náhradní oznámení HA. |
| Deye přerušil změnu limitů Grid | `register_conflict` označuje nesoulad registrů během zápisu. `register_timeout` znamená, že do 180 s chybělo potvrzení. Kód `ev_continues` označuje zachovaný požadavek auta. |
| Auto nezahájilo nabíjení | Porovnejte command_id u povelu Fast a potvrzení. Událost zappi_flow_timeout s mode_confirmed=true a flow_confirmed=false znamená, že Zappi režim přijalo a měření zatím nepotvrdilo odběr. |
| Auto přestalo nabíjet | U zappi_stop_requested je důvod, režim, kabel, SOC, cíl a výkon. U potvrzení STOP zůstává stop_reason_code a doba od povelu. Pro předání hledejte také ev_reason_code a battery_reason_code. |
| Nabíjení baterie zpomalilo | U grid_control porovnejte naměřený Grid, rezervu, fáze, Load UPS, auto, baterii a výrobu. Události grid_limits_requested a grid_limits_confirmed obsahují snapshot, values, register_actual a mismatches. Porovnejte všech šest programů i oba proudy a následnou obnovu. |
| Přepočet změnil plán | Spojte plan_calculation a adaptive_plan podle calculation_id. V plan_change je původní a navržené okno, počet oken, přijetí a dopad na aktivní úkon. |
| Neočekávaná chyba | V soukromém ZIP hledejte exception_type, location, exception_detail a traceback. Před sdílením ZIP vždy zkontrolujte. Veřejný report vynechává volné texty upozornění, cesty a traceback. |

## Historické popisy dřívějších verzí – pouze archiv

> **Stabilizace 26:** Úplná obnova aktivní SQLite vrací konfiguraci a model novými revizemi v jedné transakci, zachovává aktuální kumulativní měření, plány, účetnictví, FIFO evidenci, logy a revize. Při oddělení nepozorované mezery se staré FIFO loty archivují do ledgeru a aktivní nákladový základ je neznámý až do nového měření. Historická data zálohy zůstávají v ZIPu; nejde o přepsání živé databáze starým obrazem ani náhradu chybějící DB. Oddělí se staré měřicí/modelové konce, nikdy fyzický journal. Před obnovou je ověřena konzistence modelu a konfigurace v ZIPu proti SQLite, shoda mapování a bezpečný stav. Marker zůstává až do potvrzeného checkpointu a auditu; rollback obnoví předchozí konfiguraci/model bez ztráty novější historie. Úsek technicky přijat podle CI cd2a94b.

> **Stabilizace 25 (vývoj 1.3.8):** Úplná záloha aktivní SQLite používá čtecí WAL transakci a SQLite Backup API po dávkách. Konfigurace, model a DB logy jsou ze stejného snímku; manifest uvádí ID revizí. Nouzové soubory a recovery žurnál jsou samostatná auditní evidence, nikoli atomický fyzický snímek. Před kopírováním a balením se kontroluje odhad místa s rezervou 512 MiB; odhad není rezervace prostoru. Kopie DB má časový limit 120 s. Kontrola celé DB včetně payloadů a SHA256 každé položky ZIP probíhá před zveřejněním souboru a ukazatele. Samostatná záloha modelu používá společný exportní zámek, uvolní zámek monitoringu po čtení a validuje oba staging soubory před publikací; při vadné aktivní DB neukládá prázdný fallback. Historické zálohy se nemažou. Úsek technicky přijat podle CI 68b25e9; fyzický provoz a výkon velkých DB neověřeny.

> **1.2.9 – blok 10:** Úplnou zálohu ZIP i zálohu AI lze vytvářet v STOP, SIM a LIVE, i během aktivní transakce. Záloha nemění režim ani schválený plán a nepoužívá zámek fyzického řízení při kompresi. SQLite snapshot a kopie modelu jsou pořízeny pod zámkem dat; komprese a validace proběhnou po jeho uvolnění. Nastavení odpovídá okamžiku požadavku, provozní logy jsou zachyceny v samostatném auditním snapshotu. Zálohy zůstávají v `/config/energie_ai_sim_data/backup/`, jsou soukromé, úplný ZIP má unikátní název a kontrolní součty. Úplná obnova jen v SIM nebo STOP bez aktivní transakce, se shodnou konfigurací HA. Model lze obnovit/resetovat i bez centrálního STOP, pouze bez aktivní transakce, povelu, obnovy nebo souběžné zálohy. Schválený LIVE plán se tím přímo nepřepisuje. Před obnovou se vytvoří rollback záloha a trvalý marker; po přerušení se obnoví předchozí data při načtení integrace. Neúspěšné potvrzení obnovy blokuje další ovládání do kontroly a nového načtení. Diagnostické logy, staré archivy a recovery žurnál se při obnově nikdy nepřepisují; v záloze slouží jako důkazní materiál. Záloha nepřehrává fyzické povely. Úplná obnova obnoví SQLite, model a vlastní nastavení, nikoli konfiguraci HA nebo hardware. Limit extrahovaných dat 20 GiB; při nedostatku disku může záloha selhat. Skutečné HA, velký provozní archiv a výkon disku zatím neověřeny.

> **1.2.4 – kumulace:** `/config/energie_ai_sim_data/` zůstává jediným úložištěm. runtime.jsonl a live_events.jsonl se po 10 MiB archivují do rostoucího číselného suffixu; nic se nepřepisuje. Každý diagnostický i nouzový ZIP má unikátní název, export nikdy nepromazává SQLite. Úplný export obsahuje všechny logy, plány, model, účetnictví, zvolený rozsah měření a manifest konfigurace (nová instalace Vše). Ruční mazání s potvrzením odstraní pouze diagnostické streamy a vytvořené diagnostické ZIPy, nikoli SQLite (ani diagnostické vzorky v ní), model, nastavení, recovery, zálohy a staré archive_*.zip obsahující historická data. Nové logování ihned pokračuje. Redakce běžných tajných klíčů a řetězců v nových diagnostických kopiích; historická data mohou obsahovat soukromé informace. Varování pod 2 GiB, kritická kontrola pod 512 MiB. DEBUG výchozí; NORMAL omezuje detail, nikoli zásadní události.

> **1.2.3 – Self-check:** úplná kontrola po načtení integrace, po události HA started, každých 5 minut nezávisle na úspěchu měření a ručně v Diagnostice nebo tlačítkem Spustit Self-check. Dostupnost zdrojů navíc při každém 30s cyklu. Výsledek zahrnuje čas, spouštěč, stav, konkrétní chyby, doporučenou nápravu a blokace produkce. Ověřuje úložiště, SQLite včetně verze schématu, model, konfiguraci, mapování, řadič a obnovovací žurnál, registraci API/panelu/platforem, všech sedm modulů, plánovač, služby HA a podmínky produkce. Pouze čtení, žádné zkušební fyzické zápisy. Kritická interní chyba nebo zastaralý úplný Self-check blokuje nové LIVE; aktivní LIVE přechází do STOP s uchováním snapshotu a možností obnovy. SIM a diagnostika nejsou tímto zakázány. Částečný Self-check je dostupný i po selhání inicializace, pokud je registrováno API. Stávající rotace souborů zůstává do bloku 05.

> **Aktualizace 1.2.1 – blok 02:** Samostatný profil bez importu parametrů, modelu a historie Energie AI 2.x. Starší popisy importu a párového profilu níže jsou historické; původní obnovovací žurnál zůstává chráněn. Vlastní entity a data Smart Energy AI se zachovávají. Aktuální požadavky viz [plán](PLAN_11_BLOKU.md).

# Oprava startu RC.2

Pokud HA zastaví integraci už při validaci konfigurace, `async_setup` ještě neběží a vlastní `runtime.jsonl` nemusí vzniknout. Rozhodující je systémový log HA. RC.2 opravuje kolizi `CONFIG_SCHEMA`. Po restartu ověřte nový záznam `integration_start` a `entry_start` v `/config/energie_ai_sim_data/runtime.jsonl`.

# Doplnění 1.2.0-rc.1

Diagnostika zůstává samostatný panel. Tlačítko Spustit kontrolu znovu ověřuje úložiště, SQLite, model a zdroje bez povelů zařízení. Událost `manual_self_check_complete` v runtime.jsonl. Export, úrovně logování, nouzový ZIP a zálohy beze změny. Operativní přepočet a náhled SIM patří do nastavení a přehledu plánu, nikoli do diagnostiky; `simulation_preview_complete` a `simulation_recalculate_complete` jsou auditní události.

# Etapa 4/5 – dev.9

V diagnostickém exportu je v řádcích měření `learning_history`, ve vlastním modelu `history_status`, `mapped_history_checked`, `mapped_history_cursor`, `mapped_history_sources`. `live_events.jsonl` uchovává `adaptive_plan`, `soc_deviation`, `soc_return`, `phone_notification` nebo WARNING `phone_notification_error`. Při změně vstupů se původní LIVE plán zachová; důvod je v `adaptive_status`. Záloha obsahuje SHA256 auditních souborů; staré formáty bez těchto hashů zůstávají čitelné.

# Etapa 3/5 – dev.8

`live_events.jsonl`: `native_owners_changed`, `native_house_handoff`, stávající `command`, `confirmed`, `restore_retry` a `transition`. Při nepotvrzeném zápisu v okamžiku STOP se kompenzační záměr zachová v `live_state.json` (`native_cancelled_writes`) až do nového potvrzení. STOP má přednost před další akcí; není to garance proti libovolně zpožděnému cloudovému povelu. Diagnostické soubory zůstávají na stejném místě.

# Etapa 2/5 – dev.7

`runtime.jsonl`: `config_migration_start`, `config_migration_complete` / `config_migration_error`, `database_migration_complete` / `database_migration_error` (původní/cílové schéma, cesta/název zálohy, výsledek; při chybě důvod a HA traceback). Čistá instalace je samostatně rozpoznána. Zálohy migrací v existujícím adresáři `backup/`. Nekopírovat soukromé zálohy na GitHub. Veškerá ostatní logování zachována.

# Etapa 1/5 – dev.6

`runtime.jsonl`: `ha_started_refresh` a `measurement_readiness` (INFO/WARNING při změně), fáze `Dostupnost měření`. V DEBUG je vidět každý 30s cyklus. Záznam o prvním vzorku bez SOC již není OK. Soubory zůstávají v `/config/energie_ai_sim_data/`, nikoli v instalační složce, aby aktualizace nemazala historii.

# Provozní log a startovací audit (dev.5)

Data `/config/energie_ai_sim_data/`; `runtime.jsonl`, `.1`, `.2` – aktuální a dvě předchozí generace, přibližně 30 MiB dohromady. V DEBUG se zaznamenává každý cyklus měření; NORMAL ponechá životní cyklus, stavy a chyby. Změny vstupů, plány, rozhodování a potvrzené povely zůstávají v dosavadní databázi a `live_events.jsonl`.

Při chybě poslat standardní export `energie_ai_sim_export.zip` a systémový log HA (Nastavení → Systém → Protokoly, filtr `energie_ai_sim`). Pokud měření nenaběhne, v Diagnostice je stav startu a tlačítko nouzového exportu `energie_ai_sim_startup_export.zip`; pokud ani API nenaběhne, ručně přiložit `runtime.jsonl` a rotované soubory. Logy mohou obsahovat neveřejné provozní údaje, nezveřejňovat.

Pro HA systémový log lze přidat do existující sekce logger:

```yaml
logger:
  default: warning
  logs:
    custom_components.energie_ai_sim: debug
```

Restart vytvoří nový boot_id, log se nemaže. Kontroly jsou pouze čtecí, stav ČEKÁ při nedostupnosti zdroje, ERROR při chybě mapování/úložiště. `OK` neprokazuje funkčnost fyzického zařízení. Chyba ještě před importem integračního balíčku může být pouze v systémovém logu HA.

# Doplnění 1.1.2

> Dev.4: NORMAL/DEBUG, export 24 h/7/30 dní nebo vše; omezený export neprovádí retenci. Import uzavřených finančních dnů 2.6.4 se zálohou, bez překryvů. Audit adaptivních přepočtů, notifikací a limitu souběhu.


> Dev.2: `automation_sim` v SQLite a exportu obsahuje záměry sedmi režimů, reference, návrh společné brány, bezpečnostní blokace a hypotetickou obnovu. `live_owners` identifikuje potvrzené vlastnictví; `native_decision`, `reference_decision`, `native_snapshot`, `native_running` doplňují trvalý LIVE žurnál. Diagnostika obsahuje úplnou zálohu ZIP (SQLite, model, logy, nastavení, retenční archivy) a obnovu pouze v bezpečném STOP. Podrobnosti a omezení viz DEV_1_2_0.md.


Panel Diagnostika soustředí poslední měření, změny vstupů, upozornění a chybějící entity. Tlačítko **Vygenerovat diagnostická data / ZIP** volá autentizovaný administrátorský endpoint, který vytvoří stávající export. Nemění režim ani schválený plán a neposílá příkazy zařízení. Zobrazí cestu k souboru nebo chybu. Export je soukromý a neukládá se na GitHub. Stávající formát a postup archivace zachovány.

# Diagnostika — Smart Energy AI 1.1.1

## Sběr dat a export

Data jsou v `/config/energie_ai_sim_data/`. Tlačítko **Export porovnání do ZIP** vytvoří `energie_ai_sim_export.zip`. Pošli ho celý při kontrole nočního nabíjení, odchylek nebo chyb. Při běžném testu stačí 24–72 h reálných dat. Neodesílej diagnostiku do veřejného repozitáře.

| Soubor | Obsah |
|---|---|
| `comparison.sqlite` | Měřené vzorky, plány, stav monitoru, přechody, incidenty a předpovědi |
| `learned_model.json` | Vlastní naučený model, oddělený od 2.x |
| `live_state.json` | Režim, fáze, schválený plán, záloha registrů, nepotvrzený příkaz; kritický pro obnovu |
| `live_events.jsonl` + `.1` | Chronologie schválení, záloh, povelů, potvrzení, změn stavu, chyb a obnovy. Rotace 10 MiB + jedna předchozí generace |
| `porovnani.csv` | Vzorky včetně SIM a LIVE plánů, skutečného SOC, BMS, výkonů, cen, zdrojů a kvality |
| `plany.jsonl` | Kompletní vstupy, model a výstup SIM, reference 2.x a schválené LIVE plány (`approved_live`) |
| `predpoved_soc.csv`, `puvodni_plan_soc.csv` | Předpovědi a jejich měřená odchylka v procentních bodech |
| `udalosti.jsonl`, `upozorneni.jsonl` | Přechody zdrojů, plánů a incidenty |
| `site_ledger.json`, `live_ledger.json` | Finanční a energetická bilance z pokrytých skutečných měření |

## Propojení a jednotky

- `ts` je Unix epoch v sekundách; `local` Europe/Prague. Výkony ve vzorcích kW, ceny Kč/kWh, SOC %. Surové jednotky a čas hlášení jsou v `input_quality`. Kladná baterie = vybíjení, kladná síť = odběr.
- `plan_id` je SIM návrh, `legacy_id` je plán 2.x, `live_plan_id` identifikuje schválený LIVE plán. V `plany.jsonl` se hledá podle `id`. `live_run_id` identifikuje jedno schválení plánu; při migraci starého stavu může chybět.
- `live_phase`, `live_status`, `live_error`, `live_recovery_pending` vysvětlují proč se provedla/neprovedla akce; `live_target`, `live_kw`, `live_measured_kw`, `live_delta_kw` ukazují cíl a odchylku v run. Pro nabíjení je měření příkon baterie, pro prodej čistý export do sítě; nejde o oddělený tok obchodované energie. `live_owner` popisuje původního vlastníka, zámek je samostatná kontrola.
- V LIVE událostech `command_id` spojuje `command` (entity, previous, value, restore) a `confirmed` (value, latency_s). `restore_retry` uvádí nepovedený návrat, `transition` důvody a fázi, `arm` úplný schválený plán a nastavení. Chybějící potvrzení není důkaz fyzického zápisu.
- Starší vzorky mohou postrádat nová pole, jsou nadále čitelné. CSV je sjednocené přes všechny dostupné sloupce; vnořené údaje jsou serializovány jako text. Nikdy nezaměňuj paralelní SIM návrh za vykonaný LIVE plán.

## Retence, chyba a obnova

Po ručním exportu se při existenci starších dat vytvoří samostatný datovaný ZIP, zkontroluje CRC a uloží na disk. Teprve poté se odstraní vzorky, změny, incidenty, ukončené předpovědi starší 90 dní od posledního vzorku a nepotřebné staré snapshoty. Zachovávají se snapshoty odkazované zbývajícími vzorky, finanční souhrny, naučený model a LIVE záloha. WAL checkpoint PASSIVE; SQLite nemusí fyzicky zmenšit soubor, uvolněné stránky využívá pro další data. Export drží zámek monitoringu, proto během velkého exportu může mít SIM zpoždění; LIVE běží odděleně. Bez exportu se historie nemaže. Datované archivy se samy nemažou; přesun na zálohovací úložiště je na správci.

Při nedostatku místa (<512 MiB) diagnostika odmítá další databázové zápisy. Kritická obnova je oddělená od SQLite; může však vyžadovat ruční zásah při poškozeném disku, nedostupnosti registru nebo ztrátě zámku. Stavový žurnál nikdy nemažte jen proto, aby zmizelo varování. Při aktualizaci zastavte LIVE, dokončete obnovu a zálohujte data konzistentně.

## Dev.3
Panel zobrazuje důvod neúspěšného načtení API, nabídne opakování a uvádí velikost provozních dat, volné místo, velikost modelu, počty vzorků a seznam vlastních úplných záloh. Při chybě backendu je rozhodující systémový log HA. Výběr zálohy není import libovolného ZIPu; pouze vlastní ověřený archiv data_*.zip se shodným mapováním.
