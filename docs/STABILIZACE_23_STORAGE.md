# 23 — karta úložiště a růst
22 oprava fb09d6b, všechny CI 48063048701/48063048471/48063048584 success, 328/292 OK/36 skipped. První neúspěšný pokus zachován v deníku.
- storage_report.py: skutečné soubory DB/WAL/SHM, logy, ZIPy, podadresáře archivu, ostatní, celková a volná kapacita disku, počty tabulek a aktuálního modelu. Komprese pouze unikátních identických payloadů před/po, ne rozdíl velikostí DB. Quick + FK check; plná kontrola payloadů zůstává v zálohování/auditu. Denní snímek do existující storage_stats během self-checku, žádné promazávání, bez zásahu do zařízení. Chyba měření pouze diagnostická, bezpečnostní self-check zachován.
- Graf 7/30/365 dní skutečných snímků DB+WAL, raw a packed, prázdná historie není nula. Odhad přírůstku packed payloadů z posledních 30 dnů, >=3 body za >=2 dny, žádná extrapolace záporného růstu. Nejde o predikci celého disku ani WAL. Přesnost výhledu zatím neověřena dlouhodobým provozem.
- UI existující rozložení a nápověda; dostupné i bez status měření, z health. Testy StorageDiagnostics a DiagnosticStorageBrowser. CI čeká, 24 až po ověření.

23 d0bdd78 všechny CI success 48063854546/48063854484/48063854704, 332/296 OK/36 skipped, browser graf/layout OK. Technicky přijato; skutečný růst zatím neměřen dlouhodobě.
