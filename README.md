# Smart Energy AI

Energetická integrace pro Home Assistant: Deye, HDO, spotové ceny, baterie, skutečná měření a samostatný adaptivní model.

**Aktuální vydání 1.1.1 — stabilizace pro instalaci v SIM.**

## Instalace z GitHubu přes vestavěný Marketplace (HA 2026.11+)

1. Zálohuj HA. Pokud běží LIVE, nejprve STOP a ověř dokončení obnovy Deye.
2. Otevři Nastavení → Marketplace → Přidat z odkazu (Add from link).
3. Připoj GitHub, pokud tě k tomu HA vyzve, a vlož `https://github.com/ales-keil/smart-energy-ai`. Pokud se zobrazí výběr typu, vyber Integrace.
4. Otevři Smart Energy AI a zvol Instalovat. Pokud HA vyžaduje restart, proveď jej. Poté přidej integraci v Nastavení → Zařízení a služby, pokud se průvodce neotevřel automaticky a integrace dosud není nastavena.
5. Ponech SIMULACI a původní 2.6.3 beze změny. Nekopíruj přídavný YAML. Data v `/config/energie_ai_sim_data/` nemaž. Ověř měření a exportuj diagnostiku po 24–72 h.

Marketplace je vestavěná součást HA, samostatný HACS není nutný. Soubor `hacs.json` je požadované metadata repozitáře, nikoli závislost. Bez GitHub Release Marketplace instaluje poslední commit větve main; manifest integrace má verzi 1.1.1. Instalace v živém HA zatím nebyla ověřena.

## Ruční instalace (alternativa)

1. Zálohujte HA a původní integraci; pokud byl aktivní LIVE, nejdříve STOP a úplná obnova registrů.
2. Zkopírujte `custom_components/energie_ai_sim/` do `/config/custom_components/energie_ai_sim/`. Při aktualizaci nahraďte jen kód. Nemažte `/config/energie_ai_sim_data/`.
3. Restartujte HA. Při nové instalaci Nastavení → Zařízení a služby → Přidat integraci → Smart Energy AI. Při aktualizaci ji znovu nepřidávejte.
4. Nechte SIMULACI a stávající automatizaci 2.6.3 beze změny. Ověřte měření, po 24–72 h exportujte diagnostiku. Pro SIM nepřidávejte `legacy_2_6_3/` do HA.

Nejde o ověřenou bezobslužnou náhradu původního řadiče. LIVE vyžaduje konkrétní profil Deye, zámek a dozor. HA Core a fyzická zařízení nebyly v offline prostředí k dispozici. Podrobnosti viz instalační návod.

- [Instalace, aktualizace, návrat](CTI_NEJDRIVE.md)
- [Architektura a funkce](DOKUMENTACE.md)
- [Povinné a volitelné entity](ENTITY.md)
- [Diagnostika a export](DIAGNOSTIKA.md)
- [Kumulativní historie](CHANGELOG.md)
- [Audit](AUDIT.md) a [výsledky testů](TESTY.txt)

Repozitář je veřejný. Obsahuje identifikátory konkrétního referenčního profilu HA; neukládejte do něj osobní provozní data, přístupové údaje, zálohy ani exporty. Integrace není oficiální součást Home Assistant Core.
