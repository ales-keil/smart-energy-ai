# Aktuální instalační postup – vývoj po 1.4.4

Používejte nativní Marketplace Home Assistant a [aktuální README](README.md). Před aktualizací proveďte STOP a ověřte dokončení případné obnovy. Konfiguraci ani data integrace nemažte. Po restartu se zachová předchozí stav Zapnuto/STOP. Zapnuté řízení samo naváže po případné obnově a dostupnosti měření; tlačítko **Zapnout** přímo zapne samostatnou integraci po kontrole aktuálních vstupů. STOP ukončí řízení a obnoví uložené původní hodnoty. Náhled plánu nepíše do zařízení. Žádné jiné automatizace ani pomocníky není třeba instalovat. Jiný aktivní řadič stejných zařízení musí být vypnutý. Větev je před vydáním, fyzická zkouška dosud chybí.

## Archiv starších instalačních návodů – nepoužívat pro současnou verzi

Následující postupy jsou zachované pouze jako historie. Neplatí pro aktuální ovládání, konfiguraci ani instalaci.

> **1.3.0:** Kandidát, zatím nevydán. Postup a brány v [AUDIT.md](AUDIT.md). Po schváleném testovacím prerelease použij výhradně vestavěný HA Marketplace od 2026.11, povol prerelease u repozitáře. Aktualizaci lze provést přímo; vlastní schémata se validují/aktualizují bez meziverzí. Neimportovat nic z 2.6.4. Začni SIM a exportuj diagnostiku. LIVE pouze po fyzické akceptaci a výhradním řízení.

> **1.2.2 (blok 03):** Konfigurovat → doplnit chybějící údaje lze postupně. Prázdné pole zachovává dosavadní vazbu; volitelné měření odstraní výslovný přepínač. Provozní parametry po instalaci upravuj v panelu Smart Energy AI. Automatické návrhy jsou konzervativní, obecně pojmenovaná měření lze vybrat ručně. Výhradně SIM do skutečné akceptace.

# 1.2.1 – blok 02, samostatná instalace (vývoj)

Nativní Home Assistant Marketplace → přidat z odkazu `https://github.com/ales-keil/smart-energy-ai`, instalace nebo přímá aktualizace a restart. Před aktualizací proveď zálohu HA; pokud integrace aktivně řídila zařízení, dokonči bezpečnou obnovu. Přidat integraci v Nastavení → Zařízení a služby. Vlastní entity a panel se vytvářejí automaticky; chybějící externí senzory nemají blokovat vytvoření integrace, ale blokují příslušné výpočty a produkční akce. V průvodci namapuj skutečné zdroje.

Není potřeba žádný balík 2.6.4, HACS ani YAML. Vlastní konfigurační a databázové upgrady Smart Energy AI zůstávají. Import parametrů, modelu a finanční historie 2.x se nepoužívá. Existující vlastní data se nemažou. Pokud je nutná obnova starého fyzického povelu, obnovovací žurnál se zachová a starý řídicí profil není možné znovu aktivovat přes API. Po dokončení obnovy integraci znovu načti.

**Pouze SIM do skutečného ověření HA a zařízení.** Následující kapitoly popisují historická vydání; při rozporu platí aktuální [plán](PLAN_11_BLOKU.md).

# Aktualizace 1.2.0-rc.2 – etapa 5/5

1. Zálohujte celý HA; případný LIVE ukončete a ověřte obnovu. Aktualizujte přímo z Marketplace na aktuální main (nebo číslovaný prerelease, pokud jej GitHub Actions úspěšně publikovala). Meziverze nejsou nutné; známé migrace z dev.7 jsou součástí balíku.
2. Restartujte HA, obnovte web Ctrl+F5, ověřte 1.2.0-rc.2 a SIM. Nemažte konfiguraci ani `/config/energie_ai_sim_data/`. 2.6.4 ponechte v ostrém provozu.
3. V Diagnostice zkontrolujte Self-Check, pravidelná měření, DEBUG; lze spustit kontrolu znovu a vytvořit ZIP. Záznam startu a ručních kontrol je v `runtime.jsonl`.
4. V Nastavení automatizací nebo Přehled a plán vyzkoušejte přepočet SIM a oddělený nezávazný náhled. Náhled není schválení LIVE a neukládá se. Při chybě pošlete diagnostický ZIP a systémový log.

Ověření na fyzickém HA, plná shoda původního rozhraní a bezpečný LIVE dosud neprokázány. Záloha HA je nutná pro návrat před migrací schématu. Podrobnosti viz docs/ETAPA_5_AKCEPTACE.md.

# Aktualizace dev.9 – etapa 4/5

Zálohujte HA, případný LIVE ukončete a ověřte obnovu. Aktualizujte přímo na dev.9, restartujte HA, nemažte konfiguraci/data a ponechte SIM. Zkontrolujte pravidelná měření, plán a Diagnostiku. Historie Recorderu se načítá pouze pro čtení; při nedostupnosti běží živé učení. Pro finanční import použijte stávající funkci Diagnostika v bezpečném STOP.

# Aktualizace dev.8 – etapa 3/5

Před aktualizací zálohujte HA, v LIVE proveďte STOP a ověřte dokončenou obnovu. Aktualizujte přímo na dev.8, restartujte HA. Nemažte config entry ani datovou složku. Používejte SIM s původní 2.6.4 jako řadičem. Self-Check, pravidelná měření a diagnostiku ověřte po restartu. Nedokončený obnovovací žurnál se nesmí mazat. Schémata z dev.7 zachována.

# Aktualizace dev.7 – etapa 2/5

1. Zálohujte celý Home Assistant. Pokud byl LIVE, nejprve STOP a potvrzená obnova všech registrů.
2. Aktualizujte přímo z Marketplace na dev.7 (meziverze nejsou nutné) a restartujte HA. Stávající config entry neodstraňujte.
3. HA převede známé config-entry schéma 1.1 na 2.1, SQLite schéma 0 na 1 při prvním přístupu. Zálohy vzniknou v `/config/energie_ai_sim_data/backup/`: `config_before_schema_2_*.json`, `migration_before_db_*.zip`. Nové instalace zakládají aktuální schémata přímo. Chybějící údaje doplňte přes Konfigurovat → Doplnit pouze chybějící nastavení.
4. Zkontrolujte Self-Check, pravidelná měření, DEBUG a export. Ponechte SIM a starou 2.6.4 jako řadič. Při chybě pošlete runtime.jsonl a systémový log; data nemažte.

**Návrat:** změna hlavní verze config entry záměrně brání prostému downgrade kódu. Pro návrat použijte konzistentní úplnou zálohu HA před aktualizací; před obnovou ověřte, že žádný řadič nedrží fyzický povel nebo nedokončenou obnovu. Nikdy automaticky neobnovujte archivovaný `live_state.json` jako aktivní fyzický povel. Neplatné/neznámé schéma se odmítá bez přepisování dat. Zálohy migrace jsou lokální diagnostický podklad, nikoli náhrada zálohy celého HA.

Testované jsou známé formáty 1.1.x–dev.6, syntetické historické konfigurace a skutečná kopie dodané databáze. Úplná historická matice a skutečný HA nejsou potvrzeny. Ruční HDO zůstává pouze SIM.

# Aktualizace dev.6 – etapa 1/5

Záloha HA, bezpečný STOP a potvrzená obnova, pokud byl LIVE, aktualizace z Marketplace a restart. Pokud byl explicitně STOP, zvol SIMULACE ručně; běžný restart ze SIM již režim nezastavuje. Ponechat 2.6.4 jako řadič. Ověřit první dostupné SOC/BMS/HDO/ceny a cykly po 30 s; odeslat diagnostický ZIP. Nemazat konfiguraci ani provozní data.

# Aktualizace dev.5

STOP a potvrzená obnova, záloha HA, aktualizace z Marketplace a restart. Ponechat SIM, stávající 2.6.4 řídí. Nevytvářet znovu config entry ani mazat data. Zkontrolovat Diagnostiku a případné upozornění HA → Konfigurovat → Doplnit pouze chybějící nastavení. Při chybě poslat runtime.jsonl + systémový log HA, případně nouzový ZIP. Úplná historická migrační matice není ověřena.

# Aktualizace 1.2.0-dev.4 přes GitHub

> Pozor: main obsahuje opravný kandidát 1.2.0-dev.4 pouze pro SIM. Historické postupy 1.1.x níže nejsou návodem k samostatnému LIVE. Při testu nechte starou 2.6.4 v řízení zařízení a integraci v SIM. Nekopírujte zámek 2.6.3 na 2.6.4. Před samostatným LIVE je nutné ověření skutečného HA, Deye/Zappi a všech souběhů. Viz DEV_1_2_0.md.


Před aktualizací STOP a potvrzená obnova, záloha HA. V Marketplace vyberte aktualizaci Smart Energy AI, nebo přidejte odkaz `https://github.com/ales-keil/smart-energy-ai`. Restartujte HA, ověřte 1.2.0-dev.4 a režim SIM. Konfiguraci ani data nemažte. Původní 2.6.4 ponechte jako řadič.

Po aktualizaci otevřete konfiguraci integrace: v samostatném profilu jsou dostupné volitelné registrace fyzických ovládacích entit; ve všech profilech výběr existující služby `notify.mobile_app_*`. V nastavení automatizací lze zvolit přepočet během/po nabíjení, odchylku SOC a doplnění plánu. Diagnostika obsahuje úroveň NORMAL/DEBUG, rozsah ZIP a import uzavřených dnů 2.6.4 (pouze STOP bez nedokončené obnovy). Výchozí režim přepočtů a notifikací je vypnutý.


Po restartu otevřete panel v novém prohlížečovém okně nebo Ctrl+F5. Pokud se měření nenačítají, zkontrolujte stav integrace v Nastavení → Zařízení a služby, použijte Znovu načíst a v Nastavení → Systém → Protokoly vyhledejte energie_ai_sim. Nemažte konfiguraci ani provozní data.

Čtyři panely: Automatizace, Přehled a plán, Diagnostika, Nastavení automatizací. Generování ZIP přímo v Diagnostice. LIVE aktivace je od 1.1.2 pod horním tlačítkem Ostrý provoz / nastavení; parametry a převzetí nastavení jsou v posledním panelu. Po změně parametrů přepočítejte LIVE náhled. Následující původní postup bezpečnostních podmínek 1.1.1 zůstává v platnosti s touto změnou UI. **Zámkový YAML 2.6.3 není určen pro 2.6.4, proto u 2.6.4 zatím pouze SIM.**

# Smart Energy AI 1.1.1 – stabilizační release (SIM / experimentální LIVE)

**Stabilizační vydání určené nejprve pro instalaci a sběr dat v SIM.** LIVE je nový, offline otestovaný řadič baterie; nejde o plnou náhradu všech funkcí 2.6.3. Před prvním skutečným nabíjením a prodejem je nutné ověřit čtení a zápis registrů na zařízení. Nepoužívej bez dozoru, dokud není ověřen celý cyklus včetně STOP a obnovy. Pro běžný provoz zatím ponech 2.6.3 a integraci v SIM.

## 1. Aktualizace integrace – nejprve SIM

1. Zálohuj Home Assistant, včetně konfigurace, původní integrace a provozních dat. Restart prováděj mimo nabíjení/prodej a po dokončené obnově Deye.
2. Nahraď kód `/config/custom_components/energie_ai_sim/` složkou stejného jména z tohoto ZIPu. **Nemaž `/config/energie_ai_sim_data/`**, původní `/config/energie/`, `/config/Logs/` ani entity. Stávající integraci neodebírej. U nové instalace přidej Smart Energy AI přes Zařízení a služby.
3. Restartuj HA. Obnov stránku Ctrl+F5, otevři **Smart Energy AI** v postranním menu, ověř verzi 1.1.1, režim SIM a měření. Pokud je bezpečně dokončena obnova a režim je STOP, přepni na SIMULACE. Při chybě nejdřív ověř obnovu, nemaž žurnál. Pokud je přítomna nedokončená obnova z LIVE, integrace startuje v STOP.
4. Pro první sběr dat **nekopíruj** přídavný balíček pro 2.6.3, neměň zámek ani dosavadní řízení. SIM nezasílá povely zařízení. Vlastní plán se může počítat i při CENTRÁLNÍM STOP 2.6.3.
5. Ověř v panelu skutečné SOC, aktuální NT/VT, cenu, BMS, výkon baterie, sítě a domu. Kontroluj Nastavení → Systém → Protokoly. Nech běžet alespoň 24–72 h, včetně nočního NT a denního VT. Tlačítkem Export porovnání do ZIP ulož diagnostiku; pošli kompletní ZIP, ne jen screenshot.

## 2. Příprava LIVE – povinný mezikrok pro souběh

Pouhý CENTRÁLNÍ STOP 2.6.3 nezajišťuje výhradní vlastnictví řízení; starý řadič může například znovu posílat STOP na Zappi. Přibalený soubor `legacy_2_6_3/config/packages/automatizace_fve.yaml` je náhrada přesného souboru z vydání Energie AI 2.6.3, s přidaným zámkem. Nepoužívej na jinou verzi ani bez porovnání vlastních změn.

1. V 2.6.3 proveď CENTRÁLNÍ STOP. Vyčkej na dokončenou obnovu původních hodnot a stav Volno. Zálohuj dosavadní `/config/packages/automatizace_fve.yaml`.
2. Nahraď **jen tento jediný soubor** přibalenou náhradou. Nevytvářej druhý YAML v packages. Ověř konfiguraci HA a restartuj. Zámek má při první instalaci stav off (po dalších restartech se obnovuje). Ověř `sensor.smart_energy_ai_legacy_interlock` = `2.6.3-interlock-1`.
3. Znovu ověř CENTRÁLNÍ STOP 2.6.3, všechny režimy off, stav Volno, žádný běžící řídicí skript, obnovu hodnot a Zappi Stopped s odpojeným autem. Teprve poté zapni zámek: Vývojářské nástroje → Akce, YAML:

```yaml
action: input_boolean.turn_on
target:
  entity_id: input_boolean.smart_energy_ai_legacy_lock
```

4. Zámek nech zapnutý po celou dobu LIVE **i při obnově**. Ostatní automatizace, které zapisují stejné registry Deye, musíš zastavit zvlášť. Zámek je kooperativní – není univerzální ochrana před ručními změnami, Modbus klienty ani jinými integracemi. Během LIVE neměň ručně stejné hodnoty.
5. V Smart Energy AI otevři **Řízení a nastavení**, stiskni Převzít parametry 2.6.3 (kopie, nikoliv změna starého nastavení), zkontroluj vlastní limity a zvol Vypočítat LIVE náhled. Náhled platí 5 minut. Zkontroluj čas a akce, napiš `OSTRY PROVOZ`, potvrď rizika výpadku HA a stiskni Schválit plán a zapnout LIVE. Pokud některá kontrola neprojde, LIVE se neaktivuje. Neobcházej kontrolu senzorů.
6. První cyklus sleduj fyzicky: SOC, HDO, skutečný výkon, registry Program 1–6, exportní limit a Low SOC. Nejprve ověř STOP / obnovit. Poté zkontroluj návrat všech registrů. Nepoužívej jako bezobslužný noční režim před úspěšným provozním ověřením.

### Podmínky LIVE

- Pouze dosavadní párový profil nízkonapěťového Deye: živý HDO, odpočet a platnost rozvrhu, SOC/BMS, výkony ve W, 22 známých alarmů/poruch sestavy a modulů, odpojené auto a Zappi Stopped. Neaktuální nebo chybějící údaje blokují start. Ostatní profily zůstávají SIM.
- Výchozí TOU = Week, Program 1–6 Charging = Disabled, Export Surplus zapnutý, exportní limit 0–20 W, Low SOC >=20 %. Pokud podmínka nesedí, ověř skutečné nastavení. Nezměň hodnotu pouze pro obejití kontroly.
- Nabíjení: pouze v potvrzeném NT, výkon omezený skutečným BMS, záloha registrů, programové okno a potvrzení všech zápisů. Při dočasném konfliktu HDO se schválený plán nemaže.
- Prodej: omezený schváleným výkonem, dostupným BMS, rezervou SOC, platnými cenami a skutečnou spotřebou. Záporná aktuální výkupní cena blokuje řízený prodej i při kladném průměru.
- Registry a živé HDO musí být hlášené nejvýše před 5 minutami, aktuální ceny méně než 24 hodin, zítřejší zdroj méně než 36 hodin. Jde o konzervativní limity pro tento profil, nutno ověřit na skutečném pollingu. Mezery v aktuálním HDO blokují akci.
- Po restartu se LIVE nespustí automaticky. Vlastní STOP dokončuje obnovu, pokud zámek zůstává potvrzen. Při ztrátě zámku přestane zapisovat a vyžaduje kontrolu; nemůže bezpečně obnovovat souběžně s 2.6.3.

**Omezení při výpadku HA:** Deye časový program nabíjení se může opakovat další den, pokud nebyla dokončena obnova. Prodej nemá ověřenou nezávislou hardwarovou časovou pojistku a při výpadku HA může pokračovat do nastaveného SOC. Proto režim LIVE vyžaduje potvrzení rizik a dohled. Při nedostupnosti registrů či selhání úložiště může být nutná ruční obnova. STOP není fyzický odpojovač a nemůže garantovat obnovu bez dostupného měniče.

## 3. Návrat k 2.6.3

1. V integraci stiskni **STOP / obnovit**. Vyčkej na stav „Obnova potvrzena“ nebo bezpečný STOP bez aktivní zálohy, `recovery_pending=false` a zkontroluj hodnoty Deye i Zappi.
2. Při neúplné obnově, nečitelné záloze nebo chybě zámek NEVYPÍNEJ. Ověř a obnov zařízení ručně, podle potřeby s odbornou podporou; nikdy nemaž žurnál jen proto, aby zmizelo varování.
3. Teprve po ověřené obnově vypni `input_boolean.smart_energy_ai_legacy_lock` pomocí `input_boolean.turn_off`. Potom v 2.6.3 odblokuj CENTRÁLNÍ STOP, přepočítej plán a zapni požadované režimy. Integraci můžeš vrátit do SIM.

## 4. Data a diagnostika

Zachována stávající složka `/config/energie_ai_sim_data/` a databáze `comparison.sqlite`. Přibude `learned_model.json` (vlastní model, případně jednorázově inicializovaný z původního), `live_state.json` (schválený plán, nastavení, záloha, nedokončený příkaz) a `live_events.jsonl` (audit příkazů a obnovy). Finanční souhrny se ukládají do vlastní databáze, počítají jen pokryté vzorky od této verze; stará finanční data se nekopírují. Export tlačítkem Export porovnání do ZIP: `/config/energie_ai_sim_data/energie_ai_sim_export.zip`. Obsahuje i soukromé údaje; nezveřejňuj jej na GitHubu. Stavová data, model ani zámky nemaž při aktualizaci. Při zálohování živé SQLite použij konzistentní zálohu, ne samotný hlavní soubor bez WAL.

### Retence a ochrana dat

Ruční export uchovává kompletní dosavadní historii v ZIPu. Po úspěšném exportu, pokud jsou přítomny záznamy starší 90 dní od posledního vzorku, se navíc vytvoří ověřený `archive_*.zip` a teprve poté se staré záznamy z SQLite uklidí. Model, zálohy registrů, stav LIVE, finanční souhrny a aktuální plány se nemažou. Databáze znovu využívá uvolněné stránky, nemusí se fyzicky zmenšit. Archivy ukládej mimo HA podle potřeby; bez ručního exportu se historie automaticky nemaže.

## 5. Co tato verze ještě nedělá

- Neřídí Zappi, auto, domácnost NT, manuální prodej/nabíjení ani bojler. Auto a bojler pozoruje; LIVE vyžaduje odpojené auto.
- Schválený LIVE plán se automaticky nepřepisuje, neprodlužuje a nepřepočítává během/po nabíjení. Další plán musí schválit správce; nové výpočty v SIM nejsou prováděné příkazy. Přenesené moduly adaptivního přepočtu zatím nejsou připojené k LIVE.
- Pasivní měření při nabíjení, nikoli aktivní test bez plánu. Učení pracuje s reálnými měřeními, nikoli s virtuální baterií. Telefonní notifikace zatím ne; místní hlášení HA.
- Nejde o univerzální integraci pro libovolný měnič. Zachováno interní jméno `energie_ai_sim` kvůli kompatibilitě konfigurace a dat. Tři původní pohledy panelu + Řízení a nastavení; neinstaluje další Lovelace pohledy.
- Ověřeno pouze offline, HA Core a fyzická zařízení zde nejsou instalována. Žádné skutečné příkazy nebyly odeslány. Podrobnosti viz AUDIT.md.

## 6. Rollback

Při potížích ponech 2.6.3 jako vlastníka Deye. Pokud byl LIVE aktivní, nejdříve bezpečný STOP a potvrzená obnova všech registrů; bez toho nereloaduj ani nevracej zámek. Při SIM/bez aktivní zálohy nahraď pouze složku kódu zálohou původního vydání a restartuj HA. Datovou složku ponech. Obnovení dat ze zálohy pouze pokud je nutné, při vypnutém HA a konzistentní SQLite. Změny schématu v 1.1.1 jsou pouze přídavné položky ve stávajících záznamech.
