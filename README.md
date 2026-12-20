# Smart Energy AI

**Vývojová větev po 1.4.4** – po restartu se zachová poslední zvolený stav Zapnuto nebo STOP; zapnuté řízení naváže automaticky po případné obnově a dostupnosti vstupů. K dispozici jsou pouze Zapnout a STOP. Zapnout přímo povolí fyzické řízení po kontrole vstupů; samostatný potvrzovací krok není potřeba. STOP ukončí řízení a zahájí potřebnou obnovu. Zkontrolujte výhradní správu zařízení.

**Smart Energy AI 1.4.4** přidává pevný denní přepočet s opakováním po 5 minutách, ochranu ručního plánu, jeho zobrazení v grafech, jednodušší nastavení a [ruční diagnostiku za 24 hodin](docs/vyvoj/REQ_GITHUB_DIAGNOSTIKA_20261218.md). [GitHub Releases](https://github.com/ales-keil/smart-energy-ai/releases/latest) · [Výsledky testů](docs/vyvoj/PREDANI.md). Fyzický LIVE provoz zatím neověřen.

Energetická integrace pro Home Assistant: Deye, HDO, spotové ceny, baterie, skutečná měření a samostatný adaptivní model.

Předchozí stabilizační základ 1.1.2 je dostupný v commitu `8114ee3d6fe10742e84bfb44f5a67e92857059c2`.

## Instalace / aktualizace z GitHubu (vestavěný Marketplace, HA 2026.11+)

1. Zálohujte HA; před aktualizací ukončete LIVE přes STOP a ověřte obnovu Deye.
2. Nastavení → Marketplace → Přidat z odkazu: `https://github.com/ales-keil/smart-energy-ai` (u nainstalované integrace použijte aktualizaci).
3. Nainstalujte / aktualizujte Smart Energy AI a restartujte HA. Při první instalaci přidejte integraci přes Nastavení → Zařízení a služby. Při aktualizaci ji neodebírejte.
4. Zkontrolujte nainstalovanou verzi a režim STOP. Pro standardní vydání 1.4.4 nejsou prerelease ani meziverze potřeba. Na čistém HA se vlastní entity a panel vytvářejí automaticky. Namapujte skutečné externí zdroje, pokud jsou dostupné; při chybějících zdrojích pokračuje diagnostika. Nepotřebujete jiné automatizace, pomocníky, HACS ani YAML. Vypněte jiné automatizace ovládající stejné registry Deye nebo Zappi.

Fyzické chování zařízení dosud nebylo ověřeno. Zapnutí vyžaduje odpovídající mapování Deye/Zappi a platné vstupy. Skutečné izolované HA Core 2026.11.0/2026.12.0 ověřeny v CI; fyzická zařízení a Marketplace UI neověřeny. Podrobnosti viz instalační návod.

- **Aktivní vývoj 1.3.x:** [Předání a další krok](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/docs/vyvoj/PREDANI.md) · [Závazný plán 30 úseků](https://github.com/ales-keil/smart-energy-ai/blob/stabilization-1.3.x/PLAN_STABILIZACE_1_3_X.md) · [Pravidla vývoje](AGENTS.md)
- [Historický plán původních 11 bloků](PLAN_11_BLOKU.md)
- [Instalace, aktualizace, návrat](CTI_NEJDRIVE.md)
- [Architektura a funkce](DOKUMENTACE.md)
- [Povinné a volitelné entity](ENTITY.md)
- [Diagnostika a export](DIAGNOSTIKA.md)
- [Kumulativní historie](CHANGELOG.md)
- [Audit](AUDIT.md) a [výsledky testů](TESTY.txt)

Repozitář je veřejný, obsahuje identifikátory referenčního profilu. Neukládejte provozní data, zálohy ani exporty. Jde o vlastní integraci, nikoliv součást HA Core. Přímá aktualizace z 1.3.10 i 1.3.0 byla ověřena na izolovaném HA Core. Číselné označení neznamená ověřený produkční provoz. Skutečné izolované HA Core starty a direct upgrade ověřeny, Marketplace UI a fyzická instalace ne.

## Rozsah 1.2.0-dev.6
Čtyři desktopové panely, Zapnout a STOP v horní liště, diagnostický export přímo z panelu. Dev.2 přidal vlastní režimy Auto NT/FVE/Grid, domácnost NT, ruční nabití/prodej, SIM všech režimů, experimentální samostatný řadič a úplnou zálohu provozních dat. Plnou shodu s 2.6.4 a provoz na HA/Deye/Zappi zatím neprokazuje.

Dev.3 opravuje kolizi verzí webové komponenty, zpřístupňuje chyby API, přidává STOP domácnosti, odblokování bez startu, grafy dnes/zítra, detailní FIFO a výběr zálohy. Pokud panel po restartu neodpovídá, zkontrolujte stav integrace a systémový protokol Home Assistant; nemažte data.

Dev.4 doplňuje samostatný souběh do 3 kW, volitelné adaptivní přepočty LIVE, konfigurovatelné registry kompatibilního Deye/Zappi, mobilní notifikace, migraci uzavřených finančních dnů a nastavení diagnostiky. Plná funkční ani vizuální shoda s 2.6.4 není doložena. Podrobnosti viz DEV_1_2_0.md.

Dev.5 opravuje HTTP 500 způsobené kolizí `datetime` a přidává startovací self-check, provozní log `runtime.jsonl`, nouzový export a doplnění chybějících vstupů. Podrobnosti viz DIAGNOSTIKA.md a AUDIT.md.

- [Pět etap stabilizace a akceptační kritéria](docs/PLAN_5_ETAP.md)

Přímá aktualizace: HA config-entry schéma 1 → 2, SQLite schéma 0 → 1. Záloha před změnou, žádné přepsání historie ani obnovovacího žurnálu. Viz [instalační návod](CTI_NEJDRIVE.md).

- [Etapa 4/5: AI, ekonomika a testy](docs/ETAPA_4_AI.md)

## Kandidát a vydání

[Závěrečná akceptační matice](docs/ETAPA_5_AKCEPTACE.md). CI nepublikuje automaticky. Vydání pouze ručně po výslovném souhlasu, kontrole přesného main SHA a úspěchu offline/Core/Hassfest/load; dosavadní tag v1.3.0 neměnit. Aktuální audit: [30](docs/STABILIZACE_30_FINAL.md). Produkční označení FINAL vyžaduje reálné HA a kontrolované zařízení.
