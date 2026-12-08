# Úsek 25 — konzistentní online záloha (blok 09)

Základ 8910168 (1.3.8, všechny CI success); implementace [49f548a](https://github.com/ales-keil/smart-energy-ai/commit/49f548afaf93c2b0facc2ce996e36f743c59180d), revize [68b25e9](https://github.com/ales-keil/smart-energy-ai/commit/68b25e929d4e87d9544984918d4b9cc733429a86). Bez release. Stav: technicky přijato.

## Návrh a skutečné chování

- Aktivní SQLite se otevře pouze pro čtení, explicitní read transaction ustaví konzistentní WAL snapshot; Backup API po 128 stránkách mimo journal.lock a mimo Live.gate. Konfigurace včetně mapování, aktuální AI model, ID jejich revizí a databázové auditní logy jsou ze stejného snapshotu. Běžné zápisy do WAL mohou pokračovat. Legacy cesta při neaktivní storage zachovává dosavadní journal.lock a inicializaci DB; chyba již aktivované storage se nesmí změnit na legacy fallback.
- Externí soubory logů a live_state.json jsou důkazní materiál s odděleným okamžikem zachycení; fyzický stav se nepřehrává a není součástí transakční garance SQLite. Staré archive_*.zip zůstávají dostupné. Záloha nemění režim, schválený plán, fyzický recovery journal ani uložený model.
- Odhad volného místa před kopírováním a balením, rezerva 512 MiB (stávající minimální hranice storage); kontrola během kopie a po ověření ZIPu. Limit kopie 120 s zvolen pro omezení délky pinování WAL, nikoli odhad doby celé operace. Limit rozbaleného archivu 20 GiB zachován. Rezerva a velikost jsou konzervativní odhad, ne skutečná rezervace místa; souběžný cizí proces může prostor spotřebovat.
- Kontrola SQLite integrity, schématu, foreign keys a každého content-addressed payloadu; model čitelný a validní JSON. Před publikací ZIP se ověřují manifest, seznam a velikosti všech členů a SHA256 každého členu. Staging na stejném filesystemu; fsync, atomický rename, následně aktualizace latest_data.json. Chybný snapshot nebo ZIP nemá přepsat předchozí ukazatel. Při chybě zápisu ukazatele po úspěšném rename může existovat nový platný ZIP vedle starého latest.
- Úplná záloha i modelová záloha používají stejný journal.export_lock jako úplný export. Log snapshot používá EXPORT_LOCK, krátký _LOCK chrání seznam a velikost rotovaných logů. Samostatná modelová záloha zachytí autoritativní model pod journal.lock a zápisy/validaci obou staging souborů provede mimo tento zámek; teprve poté samostatné atomické rename. Při chybě druhého rename může zůstat nový platný archiv a staré latest. Backend Live.backup_busy a původní bezpečnostní brány zůstávají.
- 26 bude řešit vlastní restore, reset, rollback a pády; žádný nový restore protokol v tomto úseku. Neprovádět automatické mazání.

## Akceptační matice

| Požadavek | Zdroj | Důkaz |
|---|---|---|
| DB snapshot, souběžný zápis, config/model/audit stejného okamžiku | data_backup.copy_database/capture/pack_archive, runtime_audit.write_log_archive | OnlineSnapshotTests.test_wal_writer_and_snapshot_revision_consistency: reálná SQLite WAL, nový commit konfigurace, modelu a logu během otevřeného snapshotu; archiv má předchozí revize, živá DB nové hodnoty |
| Nízké místo, vadný payload, neporušení latest | data_backup.check_space/pack_archive, Storage.check | test_low_space_and_corrupt_payload_do_not_publish |
| Export lock a timeout | data_backup.backup/copy_database | test_export_serialization_and_snapshot_timeout: skutečné druhé vlákno, čekání na zámek; fault injection času |
| Samostatný model, integrita a souběh | model_store.backup_model | test_model_only_backup_uses_export_lock_and_validates_before_publish: skutečná DB, zápis během balení, simulované nízké místo a poškození staging, předchozí soubory nezměněny |
| LIVE/STOP bez zápisu, původní restore a audit hash | live.backup_command, data_backup.maintenance | test_native_120.OnlineBackup, BackupSnapshot, Backup; test_stage4_129.Recorder.test_backup_audit_checksum; původní testy zachovány |

## CI

- 49f548a: [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48069471538) 119/119, [full](https://github.com/ales-keil/smart-energy-ai/actions/runs/48069471431) 342 celkem / 306 OK / 36 skipped / 0 failed, [Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48069471427) obě verze success.
- 68b25e9: [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48070219260) 121/121 OK, [full](https://github.com/ales-keil/smart-energy-ai/actions/runs/48070219243), [Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48070219281). Stav 48070219260 success, 48070219243 success, 48070219281 success (344 celkem / 308 OK / 36 skipped / 0 failed). Oba Core 2026.11.0 a 2026.12.0 success.
- Lokální git clone nebyl možný kvůli DNS; samostatný lokální SQLite experiment ověřil čtecí WAL snapshot, regresní testy provedeny v GitHub Actions. Fyzické Deye/Zappi, dlouhodobý WAL růst při zátěži, výkon zálohy mnoha GB, skutečný plný disk a pád mezi dvěma rename nebyly ověřeny v reálném HA; nízké místo, timeout a poškození testovány řízenou injekcí. Smoke Core je izolovaný, nikoli fyzický provoz.

Další krok: na pokyn uživatele úsek 26 po ověření CI případného dokumentačního HEAD.
