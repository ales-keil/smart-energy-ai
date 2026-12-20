# Aktuální architektura provozu – 1.4.6

Ve vývojové větvi po 1.4.6 je k dispozici [návod k napojení senzorů, předpovědi, grafům a bojlerům](docs/vyvoj/NAVOD_NAPOJENI.md).

Jeden samostatný řadič fyzických zařízení. STOP neprovádí nové akce a dokončuje případnou obnovu vlastních dřívějších zápisů. Zapnout ověří vstupy a jde přímo do produkce. Restart zachová volbu Zapnuto/STOP, nastavení, platný vlastní plán i obnovovací žurnál. Zapnutý řadič vyčká na dokončení obnovy a dostupnost aktuálních vstupů a pokračuje bez ručního zapnutí. Výpočty, náhledy a historická měření jsou pouze čtecí, dokud není řízení zapnuto. Aktuální změny a otevřené testy: [plán NT](docs/vyvoj/PLAN_STABILIZACE_NT_20261219.md), [předání](docs/vyvoj/PREDANI.md).

Starší postupy jsou dostupné v Git historii tohoto souboru; pro současnou verzi neplatí.
