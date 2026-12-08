# Povinný pracovní postup vývoje a oprav

Závazný na stabilizační větvi, i při přechodu mezi chaty. Uživatel požaduje skutečnou implementaci a kontrolu po jednotlivých úsecích; pouhá analýza, počet commitů nebo rychlost nejsou dokončení.

## A. Start každého chatu / úseku
- [ ] Přečíst AGENTS, PREDANI, celý aktuální plán včetně deníku, ZNALOSTI a relevantní technické zdroje.
- [ ] Ověřit repo, větev, HEAD, manifest/const/frontend, vydaný tag, Actions konkrétního SHA (ne starý zelený běh).
- [ ] Zkontrolovat otevřené chyby, požadavky a akceptační kritéria. Nežádat znovu informace, které jsou doložené. Chybějící přesný podklad nezaměňovat s podobným.
- [ ] Zapsat rozsah, kroky, očekávané chování, rizika, závislosti a testovací matici. Nové požadavky zaznamenat i když uživatel zakáže implementaci.
- [ ] Při změně rozsahu aktualizovat závazný plán s důvodem; žádné tiché změny akceptace.

## B. Implementace jednoho úseku
- [ ] Nejprve číst skutečný kód a existující testy. Dohledat všechny dotčené cesty (SIM/LIVE/STOP, start, změny nastavení, restart, recovery, export).
- [ ] Provést nejmenší úplnou změnu s ohledem na architekturu; žádné paralelní zdroje pravdy, kopie rozhodovací logiky ani bypass bezpečnosti.
- [ ] Přidat testy pozitivních, negativních a hraničních scénářů a regresí. Mock/spy ověřuje pouze mock/spy, ne fyzickou skutečnost.
- [ ] Zkontrolovat diff, konfiguraci, verze, dokumentaci, kontrolní součty. Zachovat stávající testy a data; testy neměnit jen kvůli zelenému CI.
- [ ] Commitovat uceleně na vývojovou větev, s aktuálním parent SHA a bez force push. Změny a kontrolní součty v témže commitu. Žádné soukromé diagnostiky, data, tokeny ani skutečné identifikátory.

## C. Ověření a akceptace
- [ ] Cílené testy úseku; kompletní regrese včetně browser testů; integrita a syntaxe; oba skutečné HA Core smoke podle workflow. Specifické další testy podle plánu (fault, restart, upgrade, zátěž).
- [ ] Načíst výsledek každého CI běhu pro přesný SHA; uvést URL/ID, počet OK/failed/skipped. In progress, skipped a failure nejsou úspěch.
- [ ] Při chybě zastavit další úsek, zjistit příčinu, opravit, přidat reprodukci, opakovat kontroly. Zapsat i neúspěšný pokus. Neodstraňovat důkaz neúspěchu.
- [ ] Porovnat každý požadavek s konkrétním souborem, testem a výsledkem. Kde není důkaz, ponechat výhradu; žádný falešný 3/3 uzavřený blok. Nevyžadovat fyzickou zkoušku jako důkaz pouhé čisté funkce, ale označit fyzickou akceptaci samostatně.
- [ ] Zapsat stav do plánu, PREDANI, ZNALOSTI a relevantní dokumentace. Číslování 1.3.x až po akceptaci bloku, konzistentní manifest/const/frontend/CHANGELOG. Žádný nový tag, release nebo merge do main bez autorizace.

## D. Povinný zápis do kumulativního deníku
Datum | úsek | původní problém/požadavek | důvod a rozhodnutí | změněné soubory | commit SHA | testy (konkrétní příkaz nebo Actions ID + výsledek) | výhrady a nezodpovězené otázky | přesný další krok. Zapiš i nedokončené práce, nezdařené pokusy, případné rollbacky a změny bez výslovného zadání. Nepřepisuj historii deníku; oprav chybný starý údaj novým záznamem.

## E. Informování uživatele
Průběžně uvádět, co bylo ověřeno, co bylo změněno a co skutečně prošlo. Po dokončení přehled všech 10 bloků, implementováno X/30 a akceptováno Y/30, odkazy na commit/CI, blokery a další krok. Nehlásit práci na pozadí ani odhad doby. Pokud testy ještě běží a nelze je ověřit v tomto chatu, zapsat jejich ID, stav a další kontrolu do PREDANI. Neukazovat nezměněný počet jako důkaz nově provedené práce.

## F. Pravidla pro trvalou znalostní bázi
GitHub = zdroj pravdy projektu, nikoli soukromé úložiště uživatele. Udržovat poznatky, rozhodnutí, známé chyby, testovací scénáře a mapu kódu. Nové požadavky přidávat do plánu a zapsat datum a původ (uživatel / audit / technické rozhodnutí). Chybí-li přístup k repozitáři, neslibovat zápis: říci, co se nepodařilo. Nový chat musí repozitář opravdu načíst.
