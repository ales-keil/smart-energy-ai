> **1.2.2:** Správný typ, jednotka a význam zdroje musí odpovídat fyzickému měření; jméno samo není podmínkou u ruční volby výkonu, SOC a napětí. BMS limity, ceny a HDO si zachovávají přísné kontroly. Produkční bezpečnostní podmínky se nemění. Existující nedostupná vazba se nemaže.

# Aktuální požadavky 1.2.1 (blok 02)

Vestavěný HA Marketplace z GitHubu, bez HACS, ručního YAML a balíku Energie AI 2.x. Vlastní entity, konfigurace, panel a úložiště vznikají v integraci. Fyzické měření Deye, HDO, spotové ceny a případně Zappi poskytují jejich skutečné integrace; žádné fiktivní hodnoty. Chybějící povinné zdroje se doplní později v konfiguraci a do té doby brání příslušnému plánování/řízení. Historické požadavky níže nejsou povinnými předpoklady nového samostatného profilu.

# Smart Energy AI — předpoklady instalace (PREREQUISITES)

## Aktuální verze 1.1.1
Instalace vlastní integrace z GitHubu, bez ručně vytvořených pomocníků pro její samostatný SIM profil. Při souběhu s Energie AI 2.x ponechte původní řadič a jeho pomocníky; párový profil je čte a nenahrazuje. LIVE je experimentální a vyžaduje konkrétní Deye profil, ověřený kooperativní zámek 2.6.3, dostupné ochranné registry a dozor. Samostatný LIVE bez 2.x zatím není podporovaný.

| Zdroj | Potřeba | Podmínka |
|---|---|---|
| Deye / měření baterie | Povinné | SOC celé baterie, 0–100 %; pro plánování platný povolený nabíjecí proud BMS (A) a napětí (V), samostatně nebo v atributech SOC |
| Rozvrh HDO | Povinný v průvodci 1.1.1 | Atribut schedule s časovými intervaly start/end včetně časové zóny a tariff NT/VT; aktuální tarif, platnost a odpočet lze odvodit z rozvrhu |
| Spotové ceny | Povinné v průvodci 1.1.1 | Dnešní čtvrthodinové výkupní ceny s časovými klíči, Kč/MWh nebo Kč/kWh; zítřejší ceny volitelné |
| Výkon baterie, sítě, FVE a domu | Doporučené pro SIM | W/kW, správná polarita, aktuální měření; pro LIVE další povinné kontroly dle CTI_NEJDRIVE.md |
| Wallbox, vozidlo, teploty modulů, bojler | Volitelné | Pouze při zapnuté odpovídající funkci |
| Energie AI 2.x | Volitelné v SIM | Povinný CENTRÁLNÍ STOP pouze v párovém profilu; LIVE 1.1.1 vyžaduje zámek |

### Doporučené zdroje dat
- ČEZ HDO: https://github.com/Cmajda/ha_cez_distribuce
- Spotové ceny energií v Česku: https://github.com/rnovacek/homeassistant_cz_energy_spot_prices — nakonfigurovat 15minutový zdroj a skutečnou výkupní cenu včetně smluvních korekcí.
- Jiné integrace jsou možné, pokud poskytují kompatibilní data. Samotná instalace poskytovatele nezaručuje kompatibilitu jeho atributů. Ověřit konkrétní senzory.
- Deye: stávající zdroj entit měniče; pro jiné měniče se ověřuje mapování a bezpečnostní profil.

## Zadání pro 1.1.2 — dosud neimplementováno
- Kontrola předpokladů v konfiguračním průvodci i při změně dostupnosti: nalezeno / nenalezeno / neplatné / volitelné; doporučení instalace a odkaz na zdroj. Bez automatické instalace cizího kódu.
- Rozpoznávání podporovaných poskytovatelů a nabídka entit podle zařízení, účelu, jednotky a formátu atributů. Zachovat ruční mapování kompatibilních entit jiných poskytovatelů.
- HDO: automaticky rozpoznaný poskytovatel, ruční výběr senzorů nebo místní týdenní rozvrh. Dva volitelné intervaly pro pracovní dny a dva pro víkend jako výchozí UI, možnost přidat/odebrat interval. Validovat překryvy, půlnoc, časovou zónu HA a DST. Z rozvrhu odvodit tarif, odpočet a platnost; odlišit od fyzicky potvrzeného HDO. Rozpor s živým signálem blokuje síťové nabíjení; manuální rozvrh sám nestačí jako potvrzení pro stávající LIVE bezpečnostní profil.
- Spotové ceny: kontrola jednotek, platnosti a pokrytí časových intervalů; zítřejší data volitelná. Bez platných cen zakázat cenově řízený obchod, zachovat měření; bez HDO neplánovat tarifní nabíjení.
- Vlastní konfigurační úložiště a potřebné entity (switch, number, select, time/datetime, sensor, button) vytvářet a spravovat přes HA entity platformy, nikoliv požadovat ruční input_* pomocníky. Vlastní logika bez YAML. Staré pomocníky pouze číst v párovém profilu; při migraci nic nepřepisovat ani nemazat.
- Nezavádět tvrdou manifestovou závislost na konkrétním volitelném poskytovateli. dependencies je pro nezbytné integrace, after_dependencies pro volitelné pořadí inicializace; ani jedno nenahrazuje kontrolu konfigurace a dat. Viz https://contributors.home-assistant.io/core/integrations/manifest/
- Opravit zastaralé popisky 1.0.1 v konfiguračním průvodci a doplnit regresní testy. Zachovat doménu, existující konfiguraci a data. Výpadky zdrojů zaznamenávat do diagnostiky; obnovu LIVE ověřit odděleně.

Tento dokument je doplnění zadání vývoje, nikoli nový runtime release. Nemění řídicí kód, manifest ani kontrolní součty vydaného balíku 1.1.1. Při vydání 1.1.2 zahrnout do kumulativního CHANGELOG a nových SHA256SUMS.
