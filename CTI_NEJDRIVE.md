# Aktuální instalační postup – 1.4.11

Používejte nativní Marketplace Home Assistant a [aktuální README](README.md). Před aktualizací proveďte STOP a ověřte dokončení případné obnovy. Konfiguraci ani data integrace nemažte. Po restartu se zachová předchozí stav Zapnuto/STOP. Zapnuté řízení samo naváže po případné obnově a dostupnosti měření; tlačítko **Zapnout** přímo zapne samostatnou integraci po kontrole aktuálních vstupů. STOP ukončí řízení a obnoví uložené původní hodnoty. Náhled plánu nepíše do zařízení. Žádné jiné automatizace ani pomocníky není třeba instalovat. Jiný aktivní řadič stejných zařízení musí být vypnutý. Fyzické chování je třeba ověřit na konkrétní instalaci.

Při přechodu na 1.4.11 si před aktualizací udělejte zálohu Home Assistantu. Po restartu ověřte v nastavení limit odběru ze sítě a limit nabíjení domácí baterie při souběhu. Nové výchozí hodnoty jsou 18 000 W a 5 000 W. Zkontrolujte [napojení registrů a měření](ENTITY.md). Předehřev auta zůstane po restartu vypnutý.

Starší postupy jsou dostupné v Git historii tohoto souboru; pro současnou verzi neplatí.
