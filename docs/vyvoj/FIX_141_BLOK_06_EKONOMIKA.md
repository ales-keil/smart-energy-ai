# 1.4.2 — blok 06: ekonomika (FIX-141-07)
2026-12-10; výchozí SHA 760749ba66cd711c45371513e49df8faa526505e; výslovný pokyn pokračovat dalším blokem. Manifest 1.4.1.
## Zjištění
Reálná diagnostika 400+ Kč dosud chybí (v dostupných podkladech pouze historické zadání); příčinu konkrétní hodnoty nelze potvrdit. 400/3,5=114,2857 kWh. Dosavadní evaluate používá charge_cost_power, tj. příkazový strop × délka; tento ochranný horní odhad není faktura. Druhý konkrétní nesoulad z kódu: DP při dosažení horního SOC omezuje DC gain na zbývající kapacitu, avšak emit u běžného plánu vykazuje celý nominální výkon za celý slot. Výsledný UI očekávaný nákup může převyšovat energii implikovanou zvolenou trajektorií. Není prokázáno, že toto způsobilo vlastníkových 400 Kč.
## Implementace
- Při rekonstrukci zvoleného DP uložit pro každou nabíjecí část skutečnou modelovou kvantovanou DC změnu a AC = DC / jednosměrná účinnost sqrt(cycle/100), omezenou nominálním výkonem. SOC před/po, čas, nominální kW. Ne měření; kvantizace může mírně podhodnotit energii. Připojit k existujícímu oknu bez změny jeho času, power, cíle, příkazového stropu či pravidel sloučení.
- Očekávaný nákup (včetně rezervy) a tržby z rozkladu oken, schválené čtvrthodinové ceny Kč/MWh dělené 1000, nákup v Kč/kWh, denní civilní hranice včetně DST. Součty zvlášť od ochranné ekonomiky, bez dvojí účinnosti. Staré plány s nominálním odhadem výslovně odlišit; chybějící či nekonzistentní nové podklady nesmí být nula. Podmíněné plány jsou odhad, ruční/gap neúplné.
- Zachovat původní all_purchase_cost_kc, cashflow_including_reserve_kc, total_value_kc, rank, economics, runtime a bezpečnostní brány. Žádné oslabení ochranného výpočtu nebo zvýšení výkonu. Očekávaná částka je nové oddělené pole expected_cash; tabulka variant i grafy a diagnostika ji používají. Rozklad očekávaných a horních nákladů na jednotlivá okna.
- Aktivace vlastního plánu z bloku 05 zůstává otevřená, žádná změna runtime. Bez release.
## Ověření
CI a cílené numerické testy doplnit. Replay skutečného případu stále čeká na podklady vlastníka.

## Druhá etapa — numerické a browser testy
Golden fixture 8 h × 15 kW × 3,50 = 420 Kč horní nákup versus 20 kWh × 3,50 = 70 Kč očekávaný nákup; rank a přísná ekonomika musí zachovat 420 Kč. Nejde o replay instalace. Test reálného DP u SOC 98,5 %, 50 kWh a cyklu 81 %: AC × 0,9 = přírůstek DC, očekávaná energie nižší než nominální, strop 15 kW beze změny. Test civilní půlnoci, 23/25h DST, čtvrthodinových cen, výpočtu vybraného úseku, starého nominálního odhadu, chybějících a překrývajících se dat, podmíněnosti. Browser test v existujícím dialogu: namísto 2 kWh nominálního výkonu zobrazit 0,5 kWh podle DP podkladů, průměr 1 kW za vybraných 30 min. UI navíc výslovně odlišuje metriku ranku s horním nákupem, očekávaný nákup a tok, historický nominální odhad a neúplný horizont. CI čeká.

## Ověření a předání
První funkční SHA 871fbf504920b9e2b702cbc86e12fc4fff7dfb39: full 48620547669, 532 testů / 496 OK / 36 skipped / 0 chyb (70.529 s), storage/load success. Poslední funkční SHA e76956a7d43a67231cf6e6f4c451a7e6174d40fb: Real Home Assistant Core smoke 48621238742: in_progress; CI and test release 48621238753: in_progress; Final storage load acceptance 48621238837: success; Stabilization storage tests 48621238801: success; Marketplace validation 48621238940: failure.
Poslední cílené testy ještě čekají na potvrzení.
Reálná diagnostika vlastníkovy částky 400+ Kč, kontrola skutečného AC měření a fyzická akceptace stále otevřené. Vlastní plán blok 05 má editor a vyhodnocení, nikoli aktivaci. Bez release. Další blok 07 jen po pokynu vlastníka.
