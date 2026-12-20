# Smart Energy AI · nastavení a přehled ve vývojové větvi

Tyto změny navazují na 1.4.6. V samotné vydané 1.4.6 je mapa senzorů v panelu pouze pro čtení.

## Senzory za provozu

1. V postranním panelu Home Assistantu otevři **Smart Energy AI → Konfigurace napojení → Upravit napojení**.
2. Rozbal skupinu. Pokud jde o volitelnou výbavu, zapni **Používat**. U baterie vyber 1 až 15 modulů. Zobrazuje se nejnižší teplota článku každého vybraného modulu.
3. Vyber návrh podle názvu nebo začni do pole psát ID kompatibilní entity. Ověř zařízení a u Deye také číslo programu, jednotku a funkci. Volitelné měření odpojíš vymazáním pole. Zappi najdeš u wallboxu.
4. Klikni na **Uložit napojení** a pak na **Test napojení**. Test čte stav a registraci služeb. Fyzicky zařízení nespíná.
5. Pokud panel vypíše například Auto NT, vypni ho ve Společném ovládání. Po dokončení obnovy změň přiřazení a režim znovu zapni. Společný registr může používat více režimů. Během obnovy se nesmí změnit cíl již odeslaného povelu.

### Auto

Pro **Údaje z auta** je povinné SOC trakční baterie. Další údaje lze vybrat podle koncovek názvu.

| Koncovka | Údaj |
| --- | --- |
| state_of_charge | Stav nabití v procentech |
| charging_active | Signál nabíjení z vozidla |
| charging_status | Textový stav |
| charging_power | Výkon hlášený autem |
| range_electric | Dojezd |
| end_of_charge | Očekávaný konec |
| selected_charge_program | Zvolený program |

O připojení kabelu rozhoduje stav zásuvky wallboxu. Vůz může být připojený i při nulovém odběru. Při chybějícím či starém hlášení zůstane stav neověřený. Pro řízení auta vyber i měření wallboxu, stav kabelu a režim Zappi. Výkon z vozidla se k wallboxu nepřičítá.

## Počasí a předpověď výroby

Pokud je v HA už Forecast.Solar, vyber ho v editoru napojení pod **Počasí a FVE** a ulož. Na vydané 1.4.6 otevři **Nastavení → Zařízení a služby → Smart Energy AI → Konfigurovat → Počasí a FVE**. Nativní průvodce této starší verze vyžaduje STOP. Pokud už průvodce zdroj uložil, není potřeba znovu zadávat parametry.

U nové instalace vyber **Nová konfigurace jedné roviny**, zadej orientaci, sklon s jednotkou, výkon panelů v kWp a polohu. Po potvrzení vznikne nativní konfigurace Forecast.Solar. Pro běžnou jednu rovinu stačí bezplatná služba. Smart Energy AI používá časovou řadu z akce forecast_solar.get_forecast. Nemusíš párovat jednotlivé senzory ani zapínat zakázané diagnostické entity. Platný zdroj poznáš podle hlášení **Forecast.Solar – platná časová řada**. Při výpadku nebo neplatných datech se použije historie.

Met.no zůstává samostatnou předpovědí počasí. V HA otevři **Nastavení → Zařízení a služby → Meteorologisk institutt (Met.no) → Entity** a zkontroluj entitu weather pro svou lokalitu. V kartě počasí ji můžeš použít přímo. Pro plánování výroby není potřeba přidávat Open-Meteo. Jeho volitelné vytvoření v průvodci vyžaduje odpovídající zónu HA. Slunce funguje samostatně.

## Jak číst plán

- Zelené tlačítko označuje povolený režim. Text pod ním říká, zda právě řídí. Baterie AI čeká, když nyní není vhodné okno nebo řídí jiná funkce. Původní „není vlastník“ znamenalo, že Baterie AI momentálně nemá řízení zařízení.
- **Spotové ceny a plán** obsahuje přepočet. Změna režimu obnoví časovou osu. Časové okno ukazuje záměr, skutečný odběr ověří historie. U požadavku bez pevného konce se zobrazí aktuální čtvrthodina. Uložený vlastní plán zůstane zachovaný.
- **Baterie AI – detail plánu a řízení** odděluje odhad nabití na konci okna od skutečných odečtů. **Historie energie** zobrazuje změřený odběr a dodávku na přípojce a výkon auta. Výběrem času uvidíš hodnoty za označený úsek. Prázdné místo může být výpadek měření.
- V živém měření přetáhni uzel myší. Poloha se ukládá pro daný prohlížeč, zvlášť pro mobil a PC. Tlačítko **Vrátit polohy** smaže vlastní rozložení uzlů.

## Bojlery

V editoru zapni skupinu Bojlery, vyber čidla teploty a spínače, zadej cílové teploty a příkony podle štítků. Příkon spirály B1 se zadává v kW, druhého výstupu ve W. Samostatné měřiče příkonu jsou volitelné. Zkontroluj, že výkon domu zahrnuje zapojené spotřebiče. Povol skutečné spínání pouze u ověřeného zapojení s nezávislou tepelnou ochranou. Po změně zapojení zvol režim v Automatizacích.

- **Vypnuto** ukončí vlastní ohřev a zkontroluje vypnutí.
- **Manuál** používá zvolené teploty a dostupný přebytek FVE. Při vybíjení baterie se ohřev z přebytků zastaví.
- **AI** vychází ze stejných mezí. Zohlední ochranu domácnosti a zbylý objem plánovaného prodeje. Použije vyšší z prahu přebytků (výchozí 80 % SOC) a minimálního SOC navýšeného o energii pro prodej včetně ztrát. Domácnost NT zůstává samostatnou volbou.

**Cirkulace** vyžaduje potvrzený ohřev B1, dostatečný rozdíl teplot a dosažení startovací teploty B1. Při ochlazení B1 na vypínací mez nebo dosažení cíle B2 skončí. **Druhá spirála** může po nahřátí B1 pracovat samostatně. Pokud výkon stačí na oba bojlery, nejprve se ověří zapnutí B1 a pak se přidá B2. Při poklesu výkonu má přednost B1.

Při prvním nastavení jsou teploty a parametry modelu výchozím návrhem. Zkontroluj zejména teploty a skutečné štítkové příkony. Bez vlastního dřívějšího nastavení počítá tepelný odhad se 150 l na každý zásobník. Přesnost není ověřená na konkrétní domácnosti.

## Ladění přímo v Home Assistantu

Pokud používaný editor podporuje rozšíření Codex, otevři jen adresář integrace a potřebnou část anonymizovaného protokolu. Porovnej verzi v manifest.json a konkrétní soubory s nasazeným tagem. Vynech přihlašovací údaje, obsah .storage a soubory s tajnými údaji. Opravy přenes do vývojové větve, aby je další aktualizace nepřepsala. Funkčnost rozšíření ve webovém editoru konkrétní instalace nebyla ověřena.

- [Předpověď výroby Forecast.Solar](https://www.home-assistant.io/integrations/forecast_solar/)
- [Meteorologisk institutt](https://www.home-assistant.io/integrations/met/)
- [Slunce](https://www.home-assistant.io/integrations/sun/)
- [Codex v editoru](https://developers.openai.com/codex/ide/)
