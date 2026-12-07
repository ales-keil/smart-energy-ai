# Kontrola 1.2.0-dev.3

> Dev.4: souběh 3 kW, adaptivní plán, mapování, mobilní notifikace, import a diagnostika implementovány s omezeními dle DEV_1_2_0.md. HA Core ani fyzický hardware neověřeny.


Opravný kandidát: 78 úspěšných offline testů, 36 přeskočených. Testováno znovunačtení panelu i při existující staré webové komponentě, chybová odpověď API a následná obnova dostupnosti, STOP domácnosti, odblokování bez startu a výběr archivu. Nejde o ověřený skutečný HA Core ani o důkaz příčiny výpadku na konkrétní instalaci. Žádné oslabení bezpečnostních limitů LIVE. Rozdíly a nedokončené funkce zůstávají v DEV_1_2_0.md.

# Pracovní audit 1.2.0-dev.1

> Vývojová větev dev.2: 110 testů, 74 úspěšných / 36 přeskočených. Dva browserové testy s mock HA API. Test skutečného HA a Deye/Zappi ani plná 1:1 shoda s 2.6.4 neprovedeny. Konzervativní odlišnosti, rizika a předpoklady jsou v DEV_1_2_0.md. Dev.2 byl zpřístupněn na main pro SIM.


Výsledek a otevřené podmínky vydání viz [DEV_1_2_0.md](DEV_1_2_0.md). Není ověřený samostatný řadič a nesmí být vydán jako hotová náhrada 2.6.4.

# Doplnění auditu 1.1.2 — 7. 12. 2026

Rozsah: desktopové UI, bezpečné potvrzení LIVE, soustředění stávající diagnostiky, přímé generování ZIP, oprava průvodce a cesta importu modelu. Bez změny algoritmu a bezpečnostního backendu LIVE. Konfigurace a datová složka zachovány. Testy v TESTY.txt. Částečný přenos rozhraní 2.6.4: Auto, domácnost NT, manuální režimy pouze sledování 2.x; nepředstírají řízení. Ruční HDO, výběr senzorů a samostatný LIVE bez 2.x nejsou součástí tohoto vydání. Reálný HA a zařízení nebyly k dispozici. Zámkový YAML je pouze pro 2.6.3.

# Smart Energy AI 1.1.1 — technická kontrola

## Rozsah

Výchozí 1.1.0 z dodaného ZIPu, jeho audit a následný nezávislý audit. Změny pouze v integraci a dokumentaci; původní optimalizační moduly a přídavný YAML 2.6.3 zůstávají obsahově beze změny. Doména, konfigurace, historie, model a datová složka zachovány.

| Nález | Oprava / důkaz |
|---|---|
| LIVE-01 | Oddělená částečná obnova, čekání na potvrzení nebo timeout; regresní test nedostupného programu a nepotvrzeného zápisu. |
| LIVE-02 | Kontrola HDO pokrytí při startu i pokračování, ukončení podle rozvrhu; test mezery před startem a za běhu. |
| LIVE-03 | Průběžná kontrola všech ovládacích registrů i před povely; test zastaralého registru. |
| LIVE-04 | Stáří denního zdroje <24 h, zítřejšího <36 h; test zastaralé ceny. |
| LIVE-05 | Záporná aktuální cena blokuje LIVE prodej; test kladného průměru a záporné čtvrthodiny. |
| Lifecycle | Obnova před diagnostikou, odmítnutí příkazů při ukončování, kontrola dokončení options. Test příkazů při closing, skutečný HA lifecycle neověřen. |
| Diagnostika | ID plánů/běhu/povelu, readback a latence, změny důvodů, LIVE plan snapshot, kvalita vstupů; test logu a exportu. |
| Retence | Ruční export s datovaným ověřeným archivem před úklidem 90 dní; test zachování smíšené historie a modelu. |
| Release | Kumulativní CHANGELOG, dokumentace, manifest, verze, SHA256; zachovány historické podklady. |

## Stav ověření

40 z 40 dostupných offline testů úspěšných (28 původních + 12 nových). Dalších 36 regresních testů přeskočeno bez `ENERGIE_HANDOFF` a `ENERGIE_NIGHT`; žádný výsledek se nevydává za skutečné měření. Předchozí audit a původní výsledky jsou v `docs/historie_1_1_0/`. Testy používají mocky služeb, nikoli zařízení. Podporovanou verzi HA Core nelze z tohoto prostředí potvrdit. Podrobný výstup je v TESTY.txt.

## Zbytková rizika a další postup

1. Nainstalovat 1.1.1 v SIM vedle 2.6.3; nepoužívat přídavný YAML pro sběr dat.
2. Ověřit HA načtení, senzory, panel, aktualizaci a restart; zachytit reálné diagnostické ZIPy 24–72 h včetně nočního NT a denního VT. Ověřit skutečnou kadenci hlášení senzorů a jednotky. Připojit i původní replay vstupy.
3. LIVE jen pod dohledem: ověřit dostupnost a readback všech registrů, postup STOP, náběh, BMS, reakci na ztrátu komunikace/zámku a restart. Před bezobslužným LIVE ověřit nezávislé časové omezení prodeje a opakování TOU. Kooperativní zámek nebrání cizím zapisovačům.
4. Až po datech řešit samostatné řízení EV a domácnosti NT; později automatický přepočet a bojler. Žádné další režimy v 1.1.1.

Retence a časové limity jsou konzervativní vývojová rozhodnutí pro stabilizaci, nikoliv změřený limit zařízení. Nezávislá fyzická pojistka není doplněna. Není garantováno, že přerušení komunikace zastaví měnič. Doporučený provoz této verze je SIM; instalace v reálném HA zatím neověřena.
