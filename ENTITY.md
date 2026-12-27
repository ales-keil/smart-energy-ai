# Aktuální entity – samostatný provoz 1.4.10

Na vývojové větvi je volitelně dostupný také `number.deye_stridac_battery_max_charging_current`. Pokud má měnič jiný název, přiřaďte pouze jeho skutečný Max Charging Current v A. Tento registr omezuje maximální výkon a proud. Během regulace odběru ze sítě může integrace hodnotu dočasně snížit. Nezaměňujte ho s proudem Grid Charging Current ani se senzorem limitu BMS.

Registr `number.deye_stridac_battery_grid_charging_current` je potřeba pro souběh i pro řízené snížení proudu při překročení limitu Grid. Ověřte jednotku A, minimum, maximum a krok. Při jiném názvu přiřaďte výhradně Battery Grid Charging Current. Při aktivní regulaci integrace dočasně sníží proudy a šest výkonů TOU. Původní hodnoty proudů předem uloží. Limity BMS pouze čte.

V části Výkony lze přiřadit všechny tři volitelné senzory Grid L1, L2, L3 ve W či kW. Odběr má kladné znaménko. Pokud přiřadíte některou fázi, regulace potřebuje čerstvé údaje všech tří. Load UPS má obsahovat wallbox. Samotné překročení na jedné fázi regulaci nespouští. Zkontrolujte limit podle skutečné přípojky, regulace nechrání před přetížením jističe.

Zdrojová měření a registry se mapují v konfiguraci integrace. Povinné jsou zdroje potřebné pro povolené režimy; Zappi, auto a bojlery jsou volitelné. Živý NT, jeho odpočet a platnost umožňují již schválené NT okno i při nedostupném budoucím rozvrhu; nový plán vyžaduje platné plánovací vstupy. Vlastní entity a panel vytvoří integrace automaticky. Vystavuje stav řízení, skutečný výkon, SOC, BMS, stav režimů a návrh výkonu. Staré srovnávací senzory jsou při aktualizaci odstraněny výhradně z registru této integrace; identifikátor zachovaného senzoru návrhu a ostatní vlastní entity zůstávají. Ovládání: Zapnout / STOP. Konkrétní pole viz konfigurace a [zdrojový seznam](custom_components/energie_ai_sim/fields.py).

Starší postupy jsou dostupné v Git historii tohoto souboru; pro současnou verzi neplatí.
