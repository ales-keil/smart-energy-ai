# 22 — logy, diagnostika a nouzový export
Výchozí 124fccb, CI 48059008083/48059007467/48059007516 success (324/288 OK/36 skipped). Rozsah: samostatný ZIP logů, filtr zdroje/úrovně/textu, 24 h/7/30 dní/vše od aktuálního času, dostupnost i bez monitoru. Kompletní diagnostický ZIP i dosavadní self-check zachovány. 
- diagnostic_logs.py čte SQLite a původní/nouzové soubory pod EXPORT_LOCK, přesnou duplicitu importu potlačuje jen na shodě offsetu a hash. Záznamy bez času oddělené; žádné předstírání jejich příslušnosti k období. Při chybě SQLite vrací explicitně partial a dostupné soubory. Prohlížeč limit 200 výsledků, 10000 kandidátů/3 s (měkký limit po záznamu); ZIP bez tohoto limitu. Nečitelné historické opaque bytes zachovány v původním úplném exportu, nikoli interaktivním náhledu. ZIP atomicky publikován s manifestem SHA256.
- Admin-only control API nezávislé na stavu monitoru, executor, žádné povely. UI oddělené logy/úplná diagnostika. Mazání výslovně potvrzené pouze runtime_events a log/export soubory včetně nových ZIPů; nezměněné ostatní DB tabulky.
- Testy LogDiagnostics: hranice období, budoucnost, redakce, manifest, SQLite+nouzový soubor, porucha DB, mazání a validace filtrů. CI čeká. 23 až po kontrole. Bez release.

- 2026-12-08 — 22 první CI 48062800216 selhala (108 testů, 3 chyby): zipfile nepovoluje současné zapisovací handly. Oprava: oddělený dočasný stream pro unknown_time, po uzavření logs přidán do ZIPu, bez změny testů. Další CI nutná; 23 zatím nezahájen.

Oprava fb09d6b všechny CI success: 48063048701/48063048471/48063048584 (328/292 OK/36 skipped). 22 technicky přijato; dlouhodobý objem logů a výkon prohlížeče na skutečných datech neověřen.
