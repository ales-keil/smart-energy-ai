# Smart Energy AI

**Smart Energy AI 1.4.10** – po restartu se zachová poslední zvolený stav Zapnuto nebo STOP; zapnuté řízení naváže automaticky po případné obnově a dostupnosti vstupů. K dispozici jsou pouze Zapnout a STOP. Zapnout přímo povolí fyzické řízení po kontrole vstupů; samostatný potvrzovací krok není potřeba. STOP ukončí řízení a zahájí potřebnou obnovu. Zkontrolujte výhradní správu zařízení.

**Smart Energy AI 1.4.4** přidává pevný denní přepočet s opakováním po 5 minutách, ochranu ručního plánu, jeho zobrazení v grafech, jednodušší nastavení a [ruční diagnostiku za 24 hodin](docs/vyvoj/REQ_GITHUB_DIAGNOSTIKA_20261218.md). [GitHub Releases](https://github.com/ales-keil/smart-energy-ai/releases/latest) · [Výsledky testů](docs/vyvoj/PREDANI.md). Fyzický LIVE provoz zatím neověřen.

Energetická integrace pro Home Assistant: Deye, HDO, spotové ceny, baterie, skutečná měření a samostatný adaptivní model.

Předchozí stabilizační základ 1.1.2 je dostupný v commitu `8114ee3d6fe10742e84bfb44f5a67e92857059c2`.

## Instalace / aktualizace z GitHubu (vestavěný Marketplace, HA 2026.11+)

1. Zálohujte HA; před aktualizací ukončete LIVE přes STOP a ověřte obnovu Deye.
2. Nastavení → Marketplace → Přidat z odkazu: `https://github.com/ales-keil/smart-energy-ai` (u nainstalované integrace použijte aktualizaci).
3. Nainstalujte / aktualizujte Smart Energy AI a restartujte HA. Při první instalaci přidejte integraci přes Nastavení → Zařízení a služby. Při aktualizaci ji neodebírejte.
4. Zkontrolujte nainstalovanou verzi a režim STOP. Pro standardní vydání 1.4.10 nejsou prerelease ani meziverze potřeba. Na čistém HA se vlastní entity a panel vytvářejí automaticky. Namapujte skutečné externí zdroje, pokud jsou dostupné; při chybějících zdrojích pokračuje diagnostika. Nepotřebujete jiné automatizace, pomocníky, HACS ani YAML. Vypněte jiné automatizace ovládající stejné registry Deye nebo Zappi.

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

## Obnova nabíjení v 1.4.10

Při návratu časů Deye na původní hodnoty během nabíjení Baterií AI v NT integrace vypne nabíjení, obnoví zálohu a znovu vyhodnotí aktuální plán. Před opětovným povolením Grid ověří všech šest časů novým odečtem po 75 sekundách. Povolí nejvýše dvě automatická opakování během daného NT. Při dalším selhání zastaví Baterii AI a upozorní na konkrétní registry přes nastavenou službu telefonu.

Pokud jste po chybě přešli na ruční ovládání střídače, před zapnutím integrace vraťte ručně změněné registry do původního stavu. Programy 1 až 6 musí mít nabíjení Disabled. Při přechodu z dřívější chyby použijte STOP a po aktualizaci Zapnout, až ověříte správné hodnoty.

## Nabíjení auta a baterie v 1.4.9

Pro souběh zkontrolujte v napojení Deye nabíjecí proud ze sítě v ampérech. Výchozí registr je `number.deye_stridac_battery_grid_charging_current`. Bez platného registru poběží přednostně auto. Po ukončení auta se obnoví původní proud a řízení znovu posoudí aktuální plán, NT, SOC a BMS. Skutečné nabíjení potvrdí až nové měření baterie.

## Opravy v 1.4.8

- Potvrzený STOP Zappi se znovu neposílá; Deye může pokračovat v nezměněném nabíjecím plánu.
- Přijaté bezpečné zaokrouhlení časovače Deye nepřeruší noční nabíjení. Skutečné překročení limitu souběhu se nadále kontroluje.
- Úpravy napojení při Zapnuto, zobrazení registrů, diagnostika a jednorázový ohřev dle dokončených oprav.

## Změny v 1.4.7

Přiřazení senzorů lze měnit i za provozu v části **Konfigurace napojení → Upravit napojení**. Panel ukáže případný konflikt s aktivními režimy. Změny zahrnují přehled auta, přesouvání uzlů, společné ovládání, grafy a tři režimy bojlerů. Před spuštěním ohřevu ověřte typ druhého výstupu, teploty, jmenovité příkony a ochrany. [Postup nastavení](docs/vyvoj/NAVOD_NAPOJENI.md).

## Opravy v 1.4.6
- Výpadek HDO se hlásí na telefon i při STOP. V konfiguraci integrace vyberte službu telefonu `notify.mobile_app_…`. Pokud není dostupná, upozornění se zobrazí v Home Assistantu.
- Auto NT čeká na potvrzený tarif a zvládá zpoždění Zappi. Ruční časové nabíjení může pokračovat i při výpadku HDO. Prodej má oddělené Low SOC a volitelný limit pro ukončení.
- NT nabíjení Deye podle schváleného plánu; platný živý tarif a odpočet i při nedostupném budoucím rozvrhu.
- Koordinace baterie, ochrany domácnosti, EV a prodeje; potvrzení skutečných registrů a výkonu, zachování obnovy.
- Samostatný provoz bez závislosti na dalších automatizacích. Zapnout / STOP s uchováním volby při restartu.
- Kompletní dostupná historie za 24 hodin ve veřejné diagnostice, skutečné pokrytí v manifestu.
- [Plán a zaznamenané výsledky všech šesti bloků](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md).

Historické verze, návody a auditní důkazy zůstávají v Git historii a ve vývojovém archivu. Pro aktuální instalaci platí výhradně tento návod a CTI_NEJDRIVE.md.
