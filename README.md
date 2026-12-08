# Smart Energy AI

**Publikovaný základ 1.3.0 — pouze SIM do reálné akceptace.** Vývojová větev stabilizace má 1.3.10 (30/30 implementováno a technicky přijato s výhradami; finální funkční CI úspěšná), nevydáno. Aktuální vývoj: [předání](docs/vyvoj/PREDANI.md) a [plán](PLAN_STABILIZACE_1_3_X.md). Kód ve větvi, vydání až po kontrole CI a schválení. Viz [závěrečný audit](AUDIT.md). Viz [rozsah, bezpečnost a rozdíly](DEV_1_2_0.md). Není to stabilní náhrada řízení 2.6.4.

Energetická integrace pro Home Assistant: Deye, HDO, spotové ceny, baterie, skutečná měření a samostatný adaptivní model.

Předchozí stabilizační základ 1.1.2 je dostupný v commitu `8114ee3d6fe10742e84bfb44f5a67e92857059c2`.

## Instalace / aktualizace z GitHubu (vestavěný Marketplace, HA 2026.11+)

1. Zálohujte HA; před aktualizací ukončete LIVE přes STOP a ověřte obnovu Deye.
2. Nastavení → Marketplace → Přidat z odkazu: `https://github.com/ales-keil/smart-energy-ai` (u nainstalované integrace použijte aktualizaci).
3. Nainstalujte / aktualizujte Smart Energy AI a restartujte HA. Při první instalaci přidejte integraci přes Nastavení → Zařízení a služby. Při aktualizaci ji neodebírejte.
4. Zkontrolujte nainstalovanou verzi a režim SIM. Pro kandidáta 1.3.10 povolte zobrazení prerelease v Marketplace, je-li vyžadováno. Na čistém HA se vlastní entity a panel vytvářejí automaticky. Namapujte skutečné externí zdroje, pokud jsou dostupné; při chybějících zdrojích pokračuje diagnostika. Nepotřebujete 2.6.4, HACS ani YAML. Pokud 2.6.4 již běží, ponechte ji beze změny a nepovolujte souběžné produkční řízení.

Nejde o ověřenou bezobslužnou náhradu původního řadiče. LIVE vyžaduje konkrétní profil Deye, zámek a dozor. Skutečné izolované HA Core 2026.11.0/2026.12.0 ověřeny v CI; fyzická zařízení a Marketplace UI neověřeny. Podrobnosti viz instalační návod.

- **Aktivní vývoj 1.3.x:** [Předání a další krok](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/docs/vyvoj/PREDANI.md) · [Závazný plán 30 úseků](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/PLAN_STABILIZACE_1_3_X.md) · [Pravidla vývoje](AGENTS.md)
- [Historický plán původních 11 bloků](PLAN_11_BLOKU.md)
- [Instalace, aktualizace, návrat](CTI_NEJDRIVE.md)
- [Architektura a funkce](DOKUMENTACE.md)
- [Povinné a volitelné entity](ENTITY.md)
- [Diagnostika a export](DIAGNOSTIKA.md)
- [Kumulativní historie](CHANGELOG.md)
- [Audit](AUDIT.md) a [výsledky testů](TESTY.txt)

Repozitář je veřejný, obsahuje identifikátory referenčního profilu. Neukládejte provozní data, zálohy ani exporty. Jde o vlastní integraci, nikoliv součást HA Core. Vydaný základ je 1.3.0; vývojový kandidát 1.3.10 není release. Číselné označení neznamená ověřený produkční provoz. Skutečné izolované HA Core starty a direct upgrade ověřeny, Marketplace UI a fyzická instalace ne.

## Rozsah 1.2.0-dev.6
Čtyři desktopové panely, potvrzení LIVE v horní liště, diagnostický export přímo z panelu. Dev.2 přidal vlastní režimy Auto NT/FVE/Grid, domácnost NT, ruční nabití/prodej, SIM všech režimů, experimentální samostatný řadič a úplnou zálohu provozních dat. Plnou shodu s 2.6.4 a provoz na HA/Deye/Zappi zatím neprokazuje.

Dev.3 opravuje kolizi verzí webové komponenty, zpřístupňuje chyby API, přidává STOP domácnosti, odblokování bez startu, grafy dnes/zítra, detailní FIFO a výběr zálohy. Pokud panel po restartu neodpovídá, zkontrolujte stav integrace a systémový protokol Home Assistant; nemažte data.

Dev.4 doplňuje samostatný souběh do 3 kW, volitelné adaptivní přepočty LIVE, konfigurovatelné registry kompatibilního Deye/Zappi, mobilní notifikace, migraci uzavřených finančních dnů a nastavení diagnostiky. Plná funkční ani vizuální shoda s 2.6.4 není doložena. Podrobnosti viz DEV_1_2_0.md.

Dev.5 opravuje HTTP 500 způsobené kolizí `datetime` a přidává startovací self-check, provozní log `runtime.jsonl`, nouzový export a doplnění chybějících vstupů. Podrobnosti viz DIAGNOSTIKA.md a AUDIT.md.

- [Pět etap stabilizace a akceptační kritéria](docs/PLAN_5_ETAP.md)

Přímá aktualizace: HA config-entry schéma 1 → 2, SQLite schéma 0 → 1. Záloha před změnou, žádné přepsání historie ani obnovovacího žurnálu. Viz [instalační návod](CTI_NEJDRIVE.md).

- [Etapa 4/5: AI, ekonomika a testy](docs/ETAPA_4_AI.md)

## Kandidát a vydání

[Závěrečná akceptační matice](docs/ETAPA_5_AKCEPTACE.md). CI nepublikuje automaticky. Vydání pouze ručně po výslovném souhlasu, kontrole přesného main SHA a úspěchu offline/Core/Hassfest/load; dosavadní tag v1.3.0 neměnit. Aktuální audit: [30](docs/STABILIZACE_30_FINAL.md). Produkční označení FINAL vyžaduje reálné HA a kontrolované zařízení.
