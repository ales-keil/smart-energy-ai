# REQ-PANEL-20261220 · zadání vlastníka 20. 12. 2026

Výchozí 37ef349, verze 1.4.6. Společný úsek panelu, konfigurace a řízení. Bez vydání. Nové zadání nahrazuje plošný zákaz změn při zapnutí a odklad druhé spirály. Zachovat obnovu, STOP, ruční plán, HDO a ochrany měniče.

- Napojení přímo v panelu. Test změny nezávislého senzoru za provozu, blokace jen uživatele měněného výstupu, zachování map po restartu, nabídky podle názvů a jednotek, volitelné registry, Zappi u wallboxu. Počet modulů 1 až 15. Vozidlo vyžaduje SOC, volitelně aktivita, stav, výkon, dojezd, konec, program.
- Živé měření má ukázat připojení a dojezd, přetahování uzlů se spojnicemi. Společné ovládání sedmi stavovými tlačítky a posuvníkem AI. Ověřit zapnutí i vypnutí.
- Historie se spotem, NT a pásy nákupu, prodeje a auta. Přepočet v grafu cen, změny činností bez čekání, SOC s hodnotami v detailu.
- Bojlery vypnuto / manuál / AI. Priority B1, ochrana rezervy a prodeje, teplotní prahy čerpadla a závislost na ohřevu B1, alternativa samostatné spirály B2 i souběh při přebytku. Ověřit mezní teploty, nedostupná data a vypnutí.
- Vysvětlit vlastníka, počasí, FVE, Slunce a lokální ladění. Historická faktura je soukromá, nepřepisovat platné ceny.

Stav při zápisu: evidováno. Akceptace vyžaduje samostatné doložení testů a fyzické ověření.

## První implementace

- Panel a API connections.py používají konfiguraci HA, existující zámky, soukromou zálohu, validaci typů, kontrolu souběhu a uložení revize. Při změně výstupu se ověřuje vlastnictví. Detaily auta nezasahují do měření wallboxu.
- Graf historie používá zaznamenané ceny, tarif, znaménko výkonu přípojky a výkon auta. Detail SOC odděluje měření a odhad. Poloha uzlů se ukládá v konkrétním prohlížeči zvlášť pro mobil a PC.
- TUV používá pro obě spirály aktuální fyzické přebytky. Tepelný model přenosu čerpadlem se pro dvě spirály nepoužije. Nová konfigurace vyžaduje zadání správných štítkových příkonů a ověření měřicí hranice i nezávislých ochran. Start čerpadla až po ověření relé B1.
- První offline sada 620 OK, 36 přeskočeno bez archivu. Šest cílených testů test_connections_panel OK. Samostatný běh test_tuv bez inicializace offline balíku selhal při importu, společná sada importuje správně. Chromium lokálně nedostupné (stažení HTTP 403). Následuje CI, bez fyzického ověření.

## Kontrola 4695107 a opravy

První CI 50644087524 mělo dvě regresní chyby. Historie bez bodů nově hlásí chybějící měření i při viditelné legendě. Neomezené požadavky auta nebo prodeje se ukážou jen v právě zahájené čtvrthodině, ne jako fiktivní celodenní plán. 50644087523 a 50644087507 prošly. Hassfest prošel, katalog nadále hlásí licenci a témata.

Za běhu sdílí také nativní průvodce stejnou kontrolu změn jako panel. Přidán výběr telefonu a ověření zápisu napojení přes skutečný správce konfigurace HA se zkušebním řadičem. Druhá spirála má vlastní elektrickou a tepelnou bilanci. AI chrání vyšší z prahu přebytků a rezervy domu včetně energie potřebné ke zbývajícím plánovaným prodejům. První lokální test přejmenovaného prohlížečového scénáře selhal při spuštění chybějícího Chromia. Osm lokálních testů napojení a bilance prošlo, nové testy UI ověří CI.

## Technické ověření c5270c8

[Regresní sada](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644629938) zahrnula 702 testů. Prošlo 666, přeskočeno 36 bez dostupných archivních dat. V prohlížeči prošly změna počtu modulů, volba a odeslání návrhu entity, zobrazení připojeného auta s dojezdem a přetažení uzlu se spojnicí. V [protokolu prohlížečových testů](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644629938/job/156272319118) jsou pod FIX140_DASHBOARD_JPEG snímky panelu s umělými daty. Nejde o záznam domácnosti. [Testy ukládání](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644629924) a [zátěž úložiště](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644629978) prošly. [Kontrola integrace](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644630033) prošla v Hassfest, katalog HACS stále vyžaduje licenci a témata repozitáře.

[HA Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/50644629963) prošel na 2026.11.0, 2026.12.0 i 2026.12.2 včetně čistého startu a testovaných aktualizací až z 1.4.5. Přímá aktualizace z 1.4.6 zatím v matici není. Samostatný scénář na 2026.12.2 potvrdil nativní průvodce se zkušebním zdrojem předpovědi a uložení napojení při zapnutém zkušebním řadiči.

Stav je implementováno a technicky ověřeno v uvedeném rozsahu. [Postup pro uživatele](NAVOD_NAPOJENI.md). Skutečná zařízení, tepelné nastavení a dostupnost předpovědi na místě zůstávají k ověření. Bez vydání.
