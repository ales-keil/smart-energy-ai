# Úsek 30 — závěrečná akceptace 1.3.10

## Rozsah a stav

30/30 pracovních úseků implementováno a technicky přijato s výhradami. Finální technické CI ověřeny na 3aca2d3; katalog 8/10, viz níže. Vývojová větev stabilization-1.3.x, vydaný tag v1.3.0 zůstává ba81d2fe3e5c54a2506aab90b275247cc54b7a68. Žádné sloučení do main ani publikace. Verze je kandidát pro SIM, ne potvrzené produkční řízení.

## Důkazy před finální CI

29 d827c81: storage 48080195850 (131/131), full 48080196375 (353/317 OK/36 skipped/0 chyb, bez SQLite ResourceWarning), oba skutečné HA Core 48080195868, load 48080195858 success; Hassfest success v 48080196108, katalog failure pouze license/topics. Opakovaná zátěž: DB 141922304 B, raw 135641856 B, packed 78947294 B, 32000 logů, 64+64 revizí, 1000 plánů, 50 souběžných zápisů, backup 18.472 s, export 24.135 s, extract 2.56 s, integrity 1.345 s, filtered 0.009 s, bounded 3.001 s/4433 řádků, report 0.106 s, 50 zápisů 0.040 s, restart 0.007 s. Úsek technicky přijat s fyzickými a katalogovými výhradami.

28: 947f2f0, storage 48077573321 130/130, full 48077573344 317/353 OK, 36 skipped, Core 48077573367 oba success. Matice [28](STABILIZACE_28_AUDIT.md); zátěž a fyzické scénáře [29](STABILIZACE_29_VALIDATION.md). První 29 full 48079004689 selhal na importu closing v testu, opraveno a opakováno d827c81. 36 přeskočených testů vyžaduje soukromé diagnostické podklady, nepočítat jako úspěch.

## Finální změny

30: verze 1.3.10 sjednocena manifest/const/frontend/testy/CHANGELOG. Poškozený zlib payload převeden na ValueError; regresní test částečného log exportu zachová dobrý záznam i vadná data. Odstraněny automatické publikační cesty; ruční workflow vyžaduje main SHA, verzi, výslovný souhlas a offline/Core/Hassfest/load. Finální CI tohoto commitu ještě ověřit, žádný merge/release/tag.

## Brány k potvrzení

| Brána | Stav před finální CI |
|---|---|
| Integrita a cílené | 48081570520 success, 132/132; plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning) |
| Skutečný Core 2026.11.0 a 2026.12.0, v1.3.0 -> 1.3.10 | 48081570393 oba success |
| Zátěž, integrita záloh a SQLite warning gate | 48081570506 success |
| Hassfest a veřejný katalog | 48081570382: Hassfest success; katalog failure pouze license/topics |
| Publikace | nepovolena, bez tagu a merge |

## Zbylé výhrady a postup před LIVE

- V této relaci nedostupný původní soukromý ZIP 2.6.4; zachovány dřívější doložené zdrojové komparace, nikoli nový úplný diff nebo replay.
- Izolovaný HA Core není skutečný Marketplace UI ani instalace s reálným Deye/Zappi. Bezpečné STOP/recovery, fyzické limity, výpadky, výhradní vlastnictví, notifikace telefonu, fakturační bilance a dlouhodobá predikce ověřit s uživatelem podle 29. Žádný automatický LIVE.
- Zátěž syntetická, nikoli mnohagiB DB či dlouhodobý růst. Limit kanonického modelu 64 MiB, fyzického JSON 128 MiB. Obnova zcela zničené DB v kopii prostředí neověřena; guard správně odmítá tiché vytvoření nové DB. 36 přeskočených nejsou prošlé testy.
- Veřejný katalog zůstává plně kontrolován; dřívější rozhodnutí vlastníka neměnit licenci/topics a nepožadovat zařazení do veřejného katalogu. Přidání přes vlastní odkaz je odlišné, skutečné klikací stažení dosud neověřeno.
- Ruční SIM release až po schválení uživatele a opakované kontrole přesného main SHA. Publikační workflow vyžaduje potvrzení, numerickou verzi a úspěšné technické brány; existující tag se nemění. Před nasazením záloha HA, bezpečný STOP a potvrzená původní recovery. Po instalaci nejprve SIM.


- 2026-12-08 — Finální funkční SHA 3aca2d3e30d6352578f416a9e50635eaf9558346: storage 48081570520 success (132/132, test_damaged_compressed_log_still_exports_valid_evidence OK, SHA256 OK); Core 48081570393 oba success (2026.11.0/2026.12.0, skutečný v1.3.0 -> 1.3.10, 117 entit, 41 importovaných událostí, ověřená záloha, model/mapování/historie zachovány, restart bez duplicit); load 48081570506 success (141922304 B DB, 32000 -> 32050 logů, 64+64 revizí, 1000 plánů, raw 135641856 B, packed 78947294 B, backup 14.248 s, ZIP logů 15.393 s, extract 1.853 s, integrity 1.057 s, filtered 0.008 s, bounded 3.001 s/7146 řádků, report 0.105 s, writer 0.045 s, restart 0.008 s); Hassfest success v 48081570382, katalog 8/10 (failure pouze license/topics), plná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). 30/30 implementováno a technicky přijato s výhradami. Žádné vydání ani merge.


## Konečný stav

2026-12-08 — finální funkční commit 3aca2d3e30d6352578f416a9e50635eaf9558346, úplná CI 48081570944 success (354 celkem, 318 OK, 36 skipped, 0 chyb, bez SQLite ResourceWarning). Storage 48081570520 132/132, Core 48081570393 oba success, load 48081570506 success, Hassfest 48081570382 success, veřejný katalog 8/10 (failure pouze licence/topics; rozhodnutí vlastníka zachováno). Všechny technické brány kandidáta pro SIM splněny; 30/30 implementováno a technicky přijato s výhradami. Fyzické LIVE, skutečný Marketplace UI, soukromé regresní podklady a výhrady v dokladu 30 zůstávají. Žádné vydání ani merge; samostatný souhlas a kontrola přesného main SHA před SIM release. Tento následný commit mění pouze dokumentaci a její SHA256, jeho vlastní CI ještě není doložena.
