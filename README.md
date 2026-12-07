# Smart Energy AI

Energetická integrace pro Home Assistant: Deye, HDO, spotové ceny, baterie, skutečná měření a samostatný adaptivní model.

**Aktuální vydání 1.1.1 — stabilizace pro instalaci v SIM.**

## Instalace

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

Repozitář je soukromý a obsahuje identifikátory konkrétního profilu HA; nezveřejňujte bez anonymizace. Provozní data, zálohy a exporty se do GitHubu neukládají. Instalace je manuální; funkčnost HACS ani konkrétní verze HA není zatím ověřena.
