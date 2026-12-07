# Smart Energy AI 1.1.0 – kontrolovaný SIM / LIVE

**Vývojové vydání pro tvoji konkrétní instalaci Deye / Home Assistant.** LIVE je nový, offline otestovaný řadič baterie; nejde o plnou náhradu všech funkcí 2.6.3. Před prvním skutečným nabíjením a prodejem je nutné ověřit čtení a zápis registrů na zařízení. Nepoužívej bez dozoru, dokud není ověřen celý cyklus včetně STOP a obnovy. Pro běžný provoz zatím ponech 2.6.3 a integraci v SIM.

## 1. Aktualizace integrace – nejprve SIM

1. Zálohuj Home Assistant, včetně konfigurace, původní integrace a provozních dat. Restart prováděj mimo nabíjení/prodej a po dokončené obnově Deye.
2. Nahraď kód `/config/custom_components/energie_ai_sim/` složkou stejného jména z tohoto ZIPu. **Nemaž `/config/energie_ai_sim_data/`**, původní `/config/energie/`, `/config/Logs/` ani entity. Stávající integraci neodebírej. U nové instalace přidej Smart Energy AI přes Zařízení a služby.
3. Restartuj HA. Obnov stránku Ctrl+F5, otevři **Smart Energy AI** v postranním menu, ověř verzi 1.1.0, režim SIM a měření. Pokud je přítomna nedokončená obnova z LIVE, integrace startuje v STOP.
4. Zatím nekopíruj přídavný balíček pro 2.6.3, pokud chceš pouze SIM. SIM nezasílá povely zařízení. Vlastní plán se může počítat i při CENTRÁLNÍM STOP 2.6.3.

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
- Prodej: omezený schváleným výkonem, dostupným BMS, rezervou SOC, platnými cenami a skutečnou spotřebou.
- Po restartu se LIVE nespustí automaticky. Vlastní STOP dokončuje obnovu, pokud zámek zůstává potvrzen. Při ztrátě zámku přestane zapisovat a vyžaduje kontrolu; nemůže bezpečně obnovovat souběžně s 2.6.3.

**Omezení při výpadku HA:** Deye časový program nabíjení se může opakovat další den, pokud nebyla dokončena obnova. Prodej nemá ověřenou nezávislou hardwarovou časovou pojistku a při výpadku HA může pokračovat do nastaveného SOC. Proto režim LIVE vyžaduje potvrzení rizik a dohled. Při nedostupnosti registrů či selhání úložiště může být nutná ruční obnova. STOP není fyzický odpojovač a nemůže garantovat obnovu bez dostupného měniče.

## 3. Návrat k 2.6.3

1. V integraci stiskni **STOP / obnovit**. Vyčkej na stav „Obnova potvrzena“ nebo bezpečný STOP bez aktivní zálohy, `recovery_pending=false` a zkontroluj hodnoty Deye i Zappi.
2. Při neúplné obnově, nečitelné záloze nebo chybě zámek NEVYPÍNEJ. Ověř a obnov zařízení ručně, podle potřeby s odbornou podporou; nikdy nemaž žurnál jen proto, aby zmizelo varování.
3. Teprve po ověřené obnově vypni `input_boolean.smart_energy_ai_legacy_lock` pomocí `input_boolean.turn_off`. Potom v 2.6.3 odblokuj CENTRÁLNÍ STOP, přepočítej plán a zapni požadované režimy. Integraci můžeš vrátit do SIM.

## 4. Data a diagnostika

Zachována stávající složka `/config/energie_ai_sim_data/` a databáze `comparison.sqlite`. Přibude `learned_model.json` (vlastní model, případně jednorázově inicializovaný z původního), `live_state.json` (schválený plán, nastavení, záloha, nedokončený příkaz) a `live_events.jsonl` (audit příkazů a obnovy). Finanční souhrny se ukládají do vlastní databáze, počítají jen pokryté vzorky od této verze; stará finanční data se nekopírují. Export tlačítkem Export porovnání do ZIP: `/config/energie_ai_sim_data/energie_ai_sim_export.zip`. Obsahuje i soukromé údaje; nezveřejňuj jej na GitHubu. Stavová data, model ani zámky nemaž při aktualizaci. Při zálohování živé SQLite použij konzistentní zálohu, ne samotný hlavní soubor bez WAL.

## 5. Co tato verze ještě nedělá

- Neřídí Zappi, auto, domácnost NT, manuální prodej/nabíjení ani bojler. Auto a bojler pozoruje; LIVE vyžaduje odpojené auto.
- Schválený LIVE plán se automaticky nepřepisuje, neprodlužuje a nepřepočítává během/po nabíjení. Další plán musí schválit správce; nové výpočty v SIM nejsou prováděné příkazy. Přenesené moduly adaptivního přepočtu zatím nejsou připojené k LIVE.
- Pasivní měření při nabíjení, nikoli aktivní test bez plánu. Učení pracuje s reálnými měřeními, nikoli s virtuální baterií. Telefonní notifikace zatím ne; místní hlášení HA.
- Nejde o univerzální integraci pro libovolný měnič. Zachováno interní jméno `energie_ai_sim` kvůli kompatibilitě konfigurace a dat. Tři původní pohledy panelu + Řízení a nastavení; neinstaluje další Lovelace pohledy.
- Ověřeno pouze offline, HA Core a fyzická zařízení zde nejsou instalována. Žádné skutečné příkazy nebyly odeslány. Podrobnosti viz AUDIT.md.
