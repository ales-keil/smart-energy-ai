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
