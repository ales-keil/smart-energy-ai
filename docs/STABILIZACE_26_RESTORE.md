# Úsek 26 — obnova a rollback

Základ a5a7354; implementace 067be78, revize cd2a94b. Akceptace technická, nikoli fyzická.

- Aktivní SQLite obnovuje konfiguraci (včetně layoutu, mapování musí souhlasit) a model novými revizemi v jediné transakci. Nemění kumulativní měření, historické plány, revize, logy ani účetní dny. Starší historie zůstává v ZIPu; automatické slučování či náhrada chybějící DB není součástí tohoto online restore.
- Archive manifest, model, revize a mapping ověřeny proti archivní SQLite; plná kontrola payloadů, velikost a volný prostor před extrakcí. Legacy zálohy bez aktivní storage zachovávají historickou cestu.
- Stará session končí i při rollbacku. FIFO loty a jejich poslední stav se ukládají do restore_inventory_history, aktivní nákladový základ je po nepozorované mezeře neznámý.
- Před mutací ověřený rollback ZIP a trvalý marker, fyzický journal oddělený. Marker se odstraní až po potvrzeném checkpointu a auditu. Při chybě se konfigurace/model vrátí novými revizemi, STOP bez starého plánu; při neúspěšném rollbacku marker zůstává. Vadný marker nebrání vytvoření fyzického řadiče: STOP, snapshot zachován, aktivace a nové povely blokovány.
- Model restore/reset používá exportní zámek, kontrolu prostoru, ověřený rollback soubor, novou DB revizi; vadná záloha nebo aktivní fyzická transakce se odmítá.

| Kritérium | Zdroj | Test |
|---|---|---|
| Historie, revize, restart, FIFO evidence | storage_runtime.restore_operational, data_backup.recover_interrupted | RestoreSafetyTests.test_restore_and_restart_rollback_keep_new_history |
| Poškozený model, fyzický journal | data_backup.physical_idle, model_store.maintenance | test_physical_recovery_and_bad_model_refuse_without_mutation |
| Model reset chyba zápisu | model_store.maintenance | test_model_reset_fault_retains_previous_revision |
| Vadný marker, fyzická recovery | Journal, Live, activate | test_bad_rollback_marker_does_not_hide_physical_recovery |
| Audit failure rollback, STOP, nulové povely | Live.command | RestoreControllerTests.test_unconfirmed_audit_rolls_back_without_live_or_device_calls |
| Původní kompatibilita | data_backup a model_store API | původní Backup, OnlineBackup, ostatní regrese beze změny |

067be78: [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48071805141) 124/124, [full](https://github.com/ales-keil/smart-energy-ai/actions/runs/48071805082), [Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48071805138), vše success.
cd2a94b: [storage](https://github.com/ales-keil/smart-energy-ai/actions/runs/48072380835) 126/126, [full](https://github.com/ales-keil/smart-energy-ai/actions/runs/48072380862) 349 celkem / 313 OK / 36 skipped / 0 failed, [Core](https://github.com/ales-keil/smart-energy-ai/actions/runs/48072380864) 2026.11.0 i 2026.12.0 success.

Výhrady: izolované SQLite a řízené chyby, nikoli skutečný výpadek napájení či vadný disk; žádné fyzické zařízení. ResourceWarning neuzavřených SQLite spojení zaznamenán v CI, audit O05/28. Online restore není náhrada zničené DB. Přímý upgrade je úsek 27.
