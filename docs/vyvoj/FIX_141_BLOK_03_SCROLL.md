# 1.4.2 — blok 03: grafy, výběr a scroll (FIX-141-04)
2026-12-10, výchozí SHA ba026d77d7dd5d20c68ecfb9cd5e0d575e7b624d; výslovný pokyn vlastníka. Blok 02 CI technicky uzavřen s výhradami, manifest 1.4.1.
## Analýza a implementace
Příčina z kódu: historySummary při změně výběru odstraní téměř všechny buňky, výška nad grafem se zmenší; po GET detailu historyPump znovu vykreslí SVG i souhrn, refresh nahrazuje #body. Spotový output se mění výškou podle textu. Dialog variant dosud má vlastní slider. Chování skutečné instalace vlastníka nebylo reprodukováno přímo bez jejího screenshotu/diagnostiky.
- Zachování scrollu v celém složeném řetězci scroll kontejnerů (shadow DOM, HA host, document, dialog); synchronní zachycení aktuální polohy před DOM změnou, obnoví vertikální i horizontální offset a viditelný graf ukotví při nezbytném redraw. Neodkládat obnovu na později, nevracet uživatele po jeho vlastním scrollu; nevnucovat starý scroll při změně stránky.
- Stabilní velikost souhrnu nad spot grafem a historických buněk; historie během GET zachová kostru, ukáže neznámé/načítání, nepředstírá starý detail. Po detailu stejného dne pouze synchronizace výběru a souhrnu/stavu, původní SVG zachováno; plné vykreslení jen při změně denní série či obnově celého přehledu. Refresh probíhající při pointer capture odloží destruktivní redraw i při chybě; dokončení zachová výběr.
- Varianty: odstraněn pouze časový slider grafu (posuvník počtu variant zachován). Přímý klik/drag/dotyk/klávesnice, epocha a datum jako klíč výběru, pruh rozsahu, NT/VT a cenové pokrytí v existujícím souhrnu. Zachován původní renderer reference/SOC a aktuální možnost Dnes/Zítra; změny generování, souběžné grafy a nové ekonomické souhrny náleží bloku 04. Bez POST při výběru.
- Ochrany, plánovač, backend, statistika, zdroje ceny a skutečné historie beze změny. Vizuální úprava pouze stabilní výška výběrových souhrnů s posunem dlouhého obsahu. Nová CI čeká. Akceptace skutečného HA a iOS Safari chybí.
## Testy
Rozšířen skutečný Playwright test historie (PC/mobil, pevný HA-like scroll host, pozice SVG i scrollTop po tažení a GET, zachování identity SVG, refresh) a dialog variant (DST 100/96 slotů, výběr rozsahu klávesnicí, A→B a změny dne bez POST). Ještě ověřit úplnou CI, screenshoty a cílený test spot grafu v scroll hostu. Bez release.

## Druhá revize
Doplněno ukotvení při změně výšky stavového panelu i chybového textu během refresh, ne pouze při přestavbě #body. Variantový výběr respektuje známé části NT/VT a neznámý tarif u částečných slotů. Rozšířen existující browser test spot grafu na reálný 840px scroll host s obsahem nad grafem, Dnes/Zítra, přesný výběr po refreshi a záměrný souběh již probíhajícího GET status s pointer capture na PC i dotyku. Test vyžaduje identitu SVG v průběhu tažení, stabilní polohu po dokončení, nulové POST před explicitní volbou preference. CI druhé revize čeká.

## První CI a oprava syntaxe
První full 48584531380 na 8a4e9560ea543dc3d1f3d2638eb735f989f79339: integrita souborů OK, Node syntax check selhal na dvojité deklaraci band v calendarChart; regrese neběžela. Storage 48584531152 a load 48584531175 success. Opraveno v 5d00e406b192c6ac9d8e78c81dc7ebf448f273ac, následně znovu zahrnuta druhá revize s testem refresh/drag po dočasné chybě konektoru při zápisu reference. Nová CI čeká; nepovažovat za technicky uzavřené bez potvrzení.

## Finální technická akceptace
SHA 548e1fca2722f9a511569991c6ee1e6600da1910: full 48585255658, 521 testů / 485 OK / 36 skipped / 0 chyb (73.493 s); Core 48585255409, storage 48585256145, load 48585255717 success; katalog 48585255483 failure. Skutečné prohlížečové testy scrollu a souběhu refresh/pointer capture prošly. Fyzický HA a iOS Safari zůstávají otevřené. Další výslovný pokyn blok 04.
