# Aktuální entity – samostatný provoz 1.4.10

Na vývojové větvi je volitelně dostupný také `number.deye_stridac_battery_max_charging_current`. Pokud má měnič jiný název, přiřaďte pouze jeho skutečný Max Charging Current v A. Tento registr omezuje maximální výkon a proud. Nezaměňujte ho s proudem Grid Charging Current ani se senzorem limitu BMS.

Registr `number.deye_stridac_battery_grid_charging_current` je vyžadován jen pro souběh. Ověřte jednotku A, minimum, maximum a krok. Při jiném názvu přiřaďte výhradně Battery Grid Charging Current. Celkový maximální proud baterie a limity BMS integrace nemění.

Zdrojová měření a registry se mapují v konfiguraci integrace. Povinné jsou zdroje potřebné pro povolené režimy; Zappi, auto a bojlery jsou volitelné. Živý NT, jeho odpočet a platnost umožňují již schválené NT okno i při nedostupném budoucím rozvrhu; nový plán vyžaduje platné plánovací vstupy. Vlastní entity a panel vytvoří integrace automaticky. Vystavuje stav řízení, skutečný výkon, SOC, BMS, stav režimů a návrh výkonu. Staré srovnávací senzory jsou při aktualizaci odstraněny výhradně z registru této integrace; identifikátor zachovaného senzoru návrhu a ostatní vlastní entity zůstávají. Ovládání: Zapnout / STOP. Konkrétní pole viz konfigurace a [zdrojový seznam](custom_components/energie_ai_sim/fields.py).

Starší postupy jsou dostupné v Git historii tohoto souboru; pro současnou verzi neplatí.
