# Energie AI 1.0.1 · paralelní simulace pro Deye

**Pouze simulace.** Integrace čte skutečné hodnoty a počítá vlastní návrh. Neobsahuje režim LIVE, neposílá povely měniči, wallboxu ani bojleru. Nemění původní plán, model, entity, dashboardy ani soubory 2.x. Vlastní senzory přidává do HA pod samostatným zařízením. Provozní čas je Europe/Prague.

## Aktualizace z 1.0.0

1. Zálohuj konfiguraci HA a dosavadní složku integrace. Pokud chceš samostatnou kopii deníku, použij zálohu HA nebo konzistentní zálohu SQLite. Při běžící databázi nekopíruj samotný hlavní soubor bez WAL.
2. Ze ZIPu nahraď pouze obsah `/config/custom_components/energie_ai_sim/`. Složku `/config/energie_ai_sim_data/` ponech. Žádné soubory 2.x nepatří do této aktualizace.
3. Restartuj HA mimo aktivní nabíjení, prodej nebo obnovu Deye. Existující integraci neodebírej a nepřidávej znovu. Při prvním spuštění doplní vlastní tabulky. Předchozí záznamy a nastavení zůstávají. U nových polí starších záznamů budou prázdné hodnoty.
4. Obnov prohlížeč Ctrl+F5. V panelu **Energie AI · SIM** ověř verzi 1.0.1, čas měření, fázi a plán 2.x. V Diagnostice po změně tarifu zkontroluj čas změny. Jestli SIM ještě nemáš, použij rovnou postup první instalace níže.
5. Upozornění jsou výchozím nastavením zapnutá. Změníš je přes **Konfigurovat**. Jsou místní v HA. Není nastaven žádný mobilní příjemce.

## Co je nové v 1.0.1

- Panel zvlášť ukazuje shodu plánů, pozorovaný tok a omezení návrhu. Plány se mohou shodovat i při vypnutém řízení. U provedení se vypnutá AI zobrazí samostatně. Proudění se posuzuje podle hranice 100 W. Naměřený směr sám nedokazuje původ energie, uskutečněný obchod ani potvrzení povelu.
- Změny tarifu, odpočtu, rozvrhu, plánu, fáze, vlastníka a STOP se zachycují při událostech HA. Zapisují se při následujícím zpracování. Čas události je v exportu samostatně. Při náhlém výpadku před zápisem mohou poslední události chybět.
- Zrušení, zkrácení nebo přesun dosud budoucí části okna 2.x se zaznamená. Běžně dokončené okno upozornění nevyvolá. Nová místní výstraha se při zapnutém hlášení vytvoří také po 120 s bez potvrzení očekávaného toku nebo při trvající nedostupnosti vybraného plánu. První zjištění může mít zpoždění dané vzorkováním. Při STOP se provozní výstrahy potlačí. Přehled incidentů v panelu zůstává historický.
- Při konfliktu HDO, živém tarifu bez hlášení přes 300 s, nedostatečném pokrytí rozvrhu nebo mezeře v cenách SIM pozastaví návrh. Po návratu dat jej spočítá znovu. Kontroluj last_reported, pokud tvůj zdroj hlásí tarif jen při změně. Bez samostatné entity NT lze v průvodci zvolit odvození z rozvrhu. Odvozený údaj nemůže potvrdit fyzické sepnutí.
- Změna SOC vyvolá přepočet při zpracování nového měření. Historie odlišuje první zachycený plán 2.x pro daný konec okna, první odhad SIM a poslední odhad SIM. První zachycený plán může být pozdější než původní večerní plán. Staré nezachycené předpovědi se nevymýšlejí.
- Energie ve směru plánu je odhad z výkonu baterie mezi vzorky vzdálenými nejvýše 100 sekund v témže okně. Časové pokrytí je uvedeno zvlášť. První pozorovaný tok se počítá od začátku okna, i když pozorování začalo později.
- Export pracuje s konzistentním pohledem na vlastní databázi. Na první spuštění po aktualizaci počkej do načtení senzorů. Při návratu ke starší verzi nejprve ulož nový export. Starý exportér neumí smíšené sloupce. Pro práci s historií používej 1.0.1.

**Důležité pro noc ze 6. na 7. prosince:** tato verze umí upozornit na zmizení nabíjení. Nemůže vrátit schválený plán do 2.x ani spustit měnič. Dočasné nastavení reakce na odchylku v 2.x se touto instalací nemění.

## Instalace vedle 2.x

1. Rozbal ZIP v počítači. Do HA zkopíruj pouze složku `custom_components/energie_ai_sim` včetně celého obsahu. Výsledná cesta musí být `/config/custom_components/energie_ai_sim/manifest.json`. Ostatní integrace ponech. Nic nepřidávej do configuration.yaml.
2. Naplánuj běžný restart Home Assistantu mimo aktivní nabíjení, prodej a obnovu Deye. Restart dočasně přeruší i stávající automatizace. Samotná simulace jejich vypínání nevyžaduje.
3. Otevři **Nastavení → Zařízení a služby → Přidat integraci**. Vyhledej **Energie AI • Simulace**. Pokud chybí, obnov stránku Ctrl+F5 a zkontroluj cestu i protokol HA.
4. Pro současnou instalaci zapni **Porovnávat se stávající Energie AI 2.x** a **Použít naučený model**. STOP simulace ponech vypnutý. Doporučený přepočet je 5 minut. Zkontroluj předvyplněné entity. Nevyužité části vypni. Později lze průvodce zopakovat přes **Konfigurovat**.
5. Jako správce otevři v postranním menu **Energie AI · SIM**. Najdeš Porovnání, Přehled a plán a Diagnostiku. Po minutě ověř aktuální SOC, znaménka výkonu, cenu, čas záznamu a plán 2.x. Původní dashboardy zůstávají samostatné.
6. Na zařízení **Energie AI SIM** jsou tlačítka **Přepočítat simulaci** a **Export porovnání do ZIP**. Přepočet nic neukládá do 2.x. Export vytvoří nebo obnoví soubor `/config/energie_ai_sim_data/energie_ai_sim_export.zip`. Po prvním celém cyklu a potom přibližně za týden jej zkopíruj pro rozbor. Dalším exportem se přepíše pouze tento odvozený ZIP.

## Jak vybrat senzory

| Vstup | Potřeba | Význam a chování bez vstupu |
|---|---|---|
| SOC baterie | Povinný | Celá baterie v %, maximální stáří 5 minut. Chybějící nebo neplatné SOC pozastaví návrh. |
| Rozvrh HDO | Povinný | Atribut schedule se seznamem úseků start, end (ISO s pásmem), tariff NT/VT. |
| Výkupní ceny | Povinné | Atributy s časy začátků čtvrthodin včetně pásma a cenami Kč/MWh nebo Kč/kWh, případně CZK. Aktuální cena samotná nestačí. |
| Proud a napětí BMS | Nutné pro výpočet | Deye je často poskytuje v atributech SOC jako BMS Charging Current a BMS Voltage. Pak samostatné senzory nech prázdné. Jinak zvol povolený proud v A a napětí v V. Podpora 30–70 V. Bez nich se dále loguje stav. |
| CENTRÁLNÍ STOP | Povinný v profilu 2.x | Aktivní nebo neznámý stav pozastaví návrhy. STOP simulace v jejím nastavení ovlivňuje jen simulaci. |
| Plán 2.x | Pro porovnání | Obvykle sensor.nt_baterie_plan s atributem ai.windows. Bez něj funguje vlastní návrh, shoda je neznámá. |
| Aktuální NT, odpočet, platnost | Volitelné | Bez výběru se odvodí z rozvrhu. Vybraný nedostupný signál NT nebo konflikt s rozvrhem blokuje plán. |
| Zítřejší ceny | Volitelné | Bez dat je plán kratší. Podpora čísla nebo dvojice pořadí a cena. |
| Baterie, síť, dům, FVE | Volitelné | Okamžitý výkon W nebo kW. Baterie kladně vybíjí, síť kladně odebírá. Opačné znaménko lze převést. Bez měření se výsledek neodhaduje jako nula. |
| Teploty a moduly | Volitelné | °C, včetně až 10 minim článků a odlišného modulu 5. U starého exportu známých entit Deye bez jednotky se předpokládají °C. |
| Wallbox a auto | Samostatně volitelné | Příkon, připojení, stav, SOC auta a cíl. Plánovač používá původní pravidla priority. Bez údajů je rozpoznání omezené. |
| Bojler | Volitelný, výchozí vypnuto | Pro přebytek vyber síť, FVE a baterii. Pro návrh ohřevu také teplotu vody. Skutečný příkon bojleru pomůže poznat probíhající ohřev. |

V profilu 2.x musí existovat původní pomocníky pro kapacitu, nabíjecí a prodejní výkon, minimální SOC, cenu NT, účinnost cyklu a ekonomický režim. Ostatní původní preference integrace čte podle známých názvů. Pokud 2.x nemáš, vypni porovnání. Průvodce nabídne vlastní základní limity a ceny. Samostatný profil používá optimalizaci včetně hodnoty zásoby a aktuální BMS. Zatím jde o profil nízkonapěťového Deye s kompatibilními daty HDO a cen. Libovolný měnič, formát cen nebo vysokonapěťová baterie nejsou ověřeny.

## Co porovnání znamená

- Přibližně po 30 s a při vybraných změnách se čtou stavy z HA. Četnost fyzického měření závisí na zdroji. Neaktuální měřené výkony se nezapočítají jako nula. Při restartu se mezera nedopočítává.
- Nový návrh vychází ze skutečného SOC při výpočtu. Přepočítává se v nastaveném intervalu, při změnách části vstupů, na hranici čtvrthodiny nebo ručně. Nepoužívá virtuální baterii. Volitelně čte /config/energie/baterie_ai_model.json. Při nedostupném modelu použije výchozí odhad a oznámí to. Vlastní učení dosud nezapisuje.
- Výpočet odpovídá diagnostickému kandidátovi 2.6.2.1. Uložený plán 2.x může být starší, ručně potvrzený nebo omezený provozním řadičem. Rozdíl sám o sobě neznamená závadu. Auto, domácnost a manuální režimy jsou pozorované vstupy. Integrace neemuluje povely, zámky a potvrzování zařízení.
- Shoda za posledních 24 hodin porovnává druh plánované akce a výkon s tolerancí pod 0,01 kW u dostupných dvojic. Bez platného okna nebo při pouhém náhledu 2.x je shoda neznámá. Jde o podíl vzorků, nikoli procento úspory. Tok baterie a sítě se zaznamenává samostatně. Přetok může pocházet z FVE.
- Ke každému odhadu koncového SOC se hledá první zachycené měření s časem hlášení od konce okna do 90 sekund po něm. Chyba v procentních bodech je skutečnost minus předpověď. Při více přepočtech export zachová i starší předpovědi. Panel ukáže poslední dostupnou odchylku za 24 h.
- Letní režim čeká na tři minuty vyhovujících vzorků. Jde o odhad pro pevný příkon. Od přetoku odečte vybíjení baterie, omezí jej výrobou FVE a odečte rezervu. Zohlední SOC, teplotu, prodej a měřený ohřev. Nespíná relé, neplánuje dobu ohřevu ani neřídí termostat.

## Deník a návrat

Vlastní SQLite je v /config/energie_ai_sim_data/comparison.sqlite. Obsahuje vzorky, komprimované vstupy a plány a vyhodnocení SOC. ZIP obsahuje porovnani.csv, plany.jsonl, predpoved_soc.csv, puvodni_plan_soc.csv, udalosti.jsonl, upozorneni.jsonl a vysvětlivky. CSV používá středník, desetinnou tečku a UTF-8. Plány se spojují přes plan_id a legacy_id. Časy epoch jsou v sekundách. Export může obsahovat identifikátory zařízení a soukromé údaje. Nepublikuj jej. Export používá samostatnou čtecí transakci SQLite WAL. Při velkém exportu sleduj volné místo a zatížení hostitele. S produkčním řízením nesdílí zámek.

Historie se automaticky nemaže. Sleduj volné místo. Pod 512 MiB se zápis i nový export pozastaví. Po uvolnění místa obnov integraci. Při změně mapování se stará historie zachová. Pro spravedlivé porovnání odděl období podle času změny.

Pro odinstalaci odeber pouze **Energie AI • Simulace** v Zařízení a služby, případně následně její složku energie_ai_sim a restartuj HA. Deník zůstává v energie_ai_sim_data. Původní 2.x nevyžaduje obnovu.

Verze 1.0.1 je určena k prvnímu provoznímu ověření. Výsledky místních kontrol a omezení uvádí AUDIT.md. Profil obsahuje místní názvy entit. Před případným zveřejněním na GitHubu je bude nutné zobecnit.
