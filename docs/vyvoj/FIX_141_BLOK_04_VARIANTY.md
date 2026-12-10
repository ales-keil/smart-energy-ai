# 1.4.2 — blok 04: varianty (FIX-141-02/06)
2026-12-10, výchozí SHA 548e1fca2722f9a511569991c6ee1e6600da1910. Výslovný pokyn vlastníka. Manifest 1.4.1.
## Backend — první etapa
- Explicitní days [0], [1], [0,1] a method ai/combinations, přísná validace, audit ve frozen snapshotu; kompatibilita starého API.
- AI: základní naučené preference + změna váhy obchodního průtoku, bez prodeje; kombinace: všechny čtyři nabíjecí a čtyři prodejní měkké preference samostatně i křížem, váhy, bez prodeje. 45 s a hard guards zachovány, žádné globální změny, duplicitní skutečná okna odmítnuta. Bez podkladů vlastníka nelze slíbit N ani reprodukovat jeho konkrétní vstupy.
- Skutečný omezený civilní horizont přímo ve stávajícím solveru; reálný snapshot času a čerstvosti zůstává. Zítřejší start z doloženého očekávaného SOC na konci dnešního plánu. Nové explicitní varianty rozdělují sloučení oken na půlnoci. Nezvolený den se kopíruje přesně a kontroluje i při uložení; konzervativní odmítnutí starého okna přes půlnoc bez mezilehlého SOC, neznámého SOC, chybějících cen nebo nesouhlasící návaznosti/ekonomiky. Zítřek je podmíněný, jako stávající extend_plan; neobejde revalidaci. V přísné ekonomice odmítnout neprokazatelné využití rezervy jako bezplatné zásoby. Segmentové a celkové odhady oddělené. Žádné oslabení stávajících runtime kontrol.
- UI a testy budou následovat v rámci stejného bloku. Tato etapa není samostatně akceptována, nevydávat.

## UI — druhá etapa
Dnes/Zítra checkboxy, AI/kombinace v requestu, změna volby invaliduje dřívější sadu; oba grafy vedle sebe/na mobilu pod sebou. Výběr po datu, ukotvení scrollu, společná cenová křivka. Pod grafem očekávaný nákup/prodej/rozdíl (výkon plánu × čas, schválené čtvrthodiny), nikoli konzervativní horní odhad; neúplný horizont/ruční okno neznámo, podmíněnost viditelná. Nad výběrem kWh a průměr kW za celý interval. Stávající SOC body zachovány. Browser test dvou grafů, 2 kWh/4 kW v 30 min, A→B→A, obě metody, volba dnů a nulové POST při samotném výběru. CI a nové backendové testy čekají. Bez release.

## Třetí etapa — cílená akceptace
AI explicitně volí AI preferenci v prvním pokusu; další váhy vycházejí z vybrané měkké preference. Při neúspěchu prvního explicitního pokusu lze pokračovat, první přípustná je baseline. Dnes při zachování zítřka solver přímo vyžaduje půlnoční SOC jako terminální podmínku, nejen dodatečný filtr. Neproveditelná trajektorie se odmítne. Přidány cílené testy N=1/2/5/10, obě metody, skutečný solver pro tři horizonty, přesné zachování, DST, neznámý počátek a překročení půlnoci. Výsledky čekají.
Výhrada: zítřek odvozený ze zachovaného dne používá existující podmíněná okna, jejich fyzické uvolnění vyžaduje stávající adaptivní revalidaci (auto_doplnit); bez ní zůstane plán podmíněný. Revalidace může změnit budoucí plán podle skutečných vstupů. Neprohlašovat shodu s očekávaným reálným chováním bez diagnostiky a cílené runtime akceptace. Starý plán přes půlnoc bez checkpointu se bezpečně odmítá. Bez release.

## Výsledky technického ověření
Funkční SHA 7a1eaae05e119b386f481c505813760425e0fa3a: full 48611866801, 526 testů / 490 OK / 36 skipped / 0 chyb (66.114 s). Všech pět Scope141 testů i variantový Playwright test PC/mobil prošlo. Storage 48611866905, load 48611866843 success; Core 48611866689: in_progress; katalog 48611866903 failure (dosavadní výhrada). Předchozí UI SHA 27713ab75b601f6eacd188db642d751dfe08d87e full 48611470003: 521/485/36/0. Cílené UI testy nejsou vizuální screenshot; soukromá diagnostika/replay, skutečný počet přípustných plánů, revalidace samostatného zítřka a fyzická akceptace stále otevřené. Žádný release. Před blokem 05 ověřit výhrady a poslední stav Core.

## Doplňující ověření před blokem 05
Core 48611866689 dokončen success; fyzická revalidace samostatného zítřka a diagnostika vlastníka stále otevřené.
