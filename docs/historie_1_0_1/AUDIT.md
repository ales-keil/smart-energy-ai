# Energie AI SIM 1.0.1 • ověření 7. 12. 2026

Aktualizace pouze integrace. Výpočet obchodního kandidáta a zdroje produkční automatizace 2.x zůstaly beze změn. SIM sleduje živé vstupy, eviduje vlastní diagnostiku a umí vytvořit místní oznámení HA. Nemá adaptér pro ovládání zařízení ani povel k přepisu schváleného plánu.

## Výsledky

- 36 z 36 lokálních testů prošlo, žádný přeskočený. Původních 22 a dalších 14 pokrývá mimo jiné přechod NT z ranního exportu, změnu SOC, nedostupný plán, přerušení měření, zrušení a rozdělení oken, opakovaná oznámení po restartu, pozorovaný tok, neaktuální NT a jeho návrat, stabilitu přebytku, první odhad 2.x, smíšené staré a nové sloupce exportu a zápis při aktivní čtecí transakci WAL.
- Samostatná rekonstrukce 596 vzorků od 01:30 do 06:27:30 dne 7. 12. 2026. Při konfliktu byl návrh pozastaven. V 01:30:30 SIM navrhla 2,096 kW a zaznamenala zrušení obchodních oken původního plánu. Celkem 569 rozdílných a 26 shodných návrhů, jeden vzorek bez porovnání. V exportu jedna výstraha ke změně plánu, 596 měření a hlavička. ZIP prošel kontrolou integrity. Odeslání oznámení v HA nebylo živě testováno.
- Rekonstrukce používá reálné vzorky a uložené plány 2.x. Chybějící atributy, cenu a model doplňuje ze záznamu rozhodnutí 01:30:01. Nepředpovídá alternativně dosažené SOC ani výdělek. Skutečný běh SIM v tuto noc není doložen.
- Syntaxe Pythonu, JSON a JavaScriptu ověřena. Při opakování testů nastav ENERGIE_HANDOFF na původní předávací ZIP z 6. 12. a ENERGIE_NIGHT na ranní provozní export z 7. 12. Ve složce s testy spusť python -m unittest test_offline test_101. Python potřebuje časové pásmo Europe/Prague. Provozní data nejsou přibalena.

## Zbývající provozní ověření

Na cílovém HA ověř načtení, otevření průvodce, panel a čas posledního vzorku. Po změně NT zkontroluj událost a skutečný tok. První místní oznámení ověř ve zvonku HA. Nelze z něj odvodit doručení na telefon. Poté zkontroluj export původní historie i nových řádků. Testy neobsahovaly běžící HA, prohlížeč, skutečný hardware ani dlouhodobý zátěžový test.

Události v paměti čekají na zpracování a při náhlém vypnutí se poslední změny mohou ztratit. Okno změněné dříve, než je integrace uviděla, nelze spolehlivě rekonstruovat. První zachycený plán se páruje podle času konce okna. Dostupnost a stáří nepovinných údajů ovlivňují výklad. Ochrana volného místa zůstává 512 MiB, bez automatického mazání. První profil nadále obsahuje místní názvy entit a je určen pro soukromou instalaci.

---

## Historický audit původního vydání

# Energie AI SIM 1.0.0 · rozsah a ověření

První samostatná verze pro místní instalaci. Číslování integrace začíná 1.0.0. Základem výpočtu je diagnostický kandidát z distribučního balíčku Energie AI 2.6.2.1 (plánovač 2.6.2). Přeneseny jsou výpočty, preference, prognóza, čtení HDO a cen, plánovací priorita auta a sestavení časové osy. Importy jsou místní. Produkční příkazová smyčka, zápisy do zařízení a správa provozních souborů se nespouštějí. Nové jsou adaptér vstupů, průvodce, panel, deník a odhad letního využití přebytků.

## Místní ověření

22 testů v test_offline.py prošlo. Pro opakování nastav proměnnou prostředí ENERGIE_HANDOFF na cestu k původnímu předávacímu ZIPu z 6. 12. 2026 a spusť python test_offline.py s dostupnou časovou zónou Europe/Prague. Soukromá testovací data nejsou přibalena.

- Oba skutečné diagnostické exporty 2.6.2 ze dne 6. 12. 2026 prošly porovnáním celého objektu candidate s novým výpočtem. Pozdější export obsahuje prodej 7. 12. od 07:45 do 08:45 při 4,6 kW. Odhad obchodního cyklu je +26,38 Kč. Nejde o potvrzenou realizaci.
- Ověřeny shoda a rozdíl plánů, chybějící nebo neplatný plán, ignorování pouhého náhledu, STOP, zastaralé SOC, chybějící a nulová BMS, rozpor HDO, chybějící cena a model, přepočty jednotek, samostatný profil, oddělená BMS, nepovinné vstupy, odhad bojleru, časové přiřazení SOC, opětovné otevření deníku, export a přítomnost popisů. Statická kontrola hledá volání HA služeb a zápisů. Výpočty proběhly odděleně od HA.
- Kontrola syntaxe Pythonu, JSON, JavaScriptu a integrity instalačního ZIPu. Původních 415 testů celé produkční distribuce nebylo znovu spouštěno. Dva shodné výpočty nedokládají shodu za všech podmínek.

## Co zbývá ověřit na cílovém HA

Průvodce a jeho opětovné otevření, načtení po restartu HA, panel na telefonu i počítači, skutečné názvy, dostupnost a znaménka senzorů, latenci výpočtu, velikost deníku a export za delší období. Instalace, služby HA, skutečný hardware ani vizuální chování panelu zde nebyly živě testovány.

První verze se soustředí na souběžné pozorování. Samostatný panel má vlastní karty, společný interaktivní graf a dvě tabulky plánů. Původní tři pohledy nemění. Plný přenos všech produkčních pohledů, statistiky 7/30/60 dní, nezávislé učení, profily LOW/MED/HIGH, řízení zařízení, migrace a GitHub zůstávají na další verze. Samostatný profil bez 2.x používá omezenou sadu parametrů. Letní režim neoptimalizuje spotřebu dopředu. Není zde automatické mazání historie.

Profil v profile.py a některé konstanty původního plánovače obsahují místní identifikátory entit pro předvyplnění. Balíček je určen k soukromému použití.
