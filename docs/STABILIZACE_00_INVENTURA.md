# Úsek 00 — inventura stávajícího úložiště a předání
Zdroj: tag v1.3.0, ba81d2fe3e5c54a2506aab90b275247cc54b7a68. Kontrola statická; bez nové runtime zkoušky.

| Současné úložiště | Zdroj | Požadavek při přechodu |
|---|---|---|
| /config/energie_ai_sim_data/comparison.sqlite | journal.py, migration.py | zachovat monitor, changes, incidents, reference_soc, samples, snapshots, forecasts a jejich ID; záznamy samples/snapshots jsou BLOB; WAL; kopie SQLite Backup API |
| monitor (site_ledger, live_ledger aj.) | journal.py | zachovat účetnictví, kalendářní historii a neznámý cost basis |
| learned_model.json | journal.py, model_store.py | validovaný verzovaný model, deduplikovaný payload, bezpečná samostatná obnova |
| live_state.json | live.py | settings, mode_config, plán a bezpečnostní žurnál; aktivní/pending/snapshot nesmí být přepsán obnovou konfigurace; auditní kopie staré transakce se nesmí vykonat |
| runtime.jsonl a číslované archivy | runtime_audit.py | všechny původní logy, pořadí, čas, zdroj, offset; odolný import bez duplicit, nečitelný řádek zachovat jako důkaz |
| live_events.jsonl a archivy | live.py, runtime_audit.py | stejně jako runtime, vazba na run_id/plan_id a fyzické povely |
| backup/, modelové a datové ZIPy, ukazatele | data_backup.py, model_store.py | zachovat dostupnost archivů a ověřit kompatibilitu; nemazat |
| restore_pending.json | data_backup.py | před převodem vyřešit nedokončenou obnovu; blokovat nové zápisy při nejasném stavu |
| HA config entry | __init__.py, config_flow.py, migration.py | zachovat registraci, vlastní schema upgrade, mapování; žádný import YAML 2.6.4 |

## Návrh pro úsek 01 (schéma a testy, ne změna runtime)
Nové tabulky: config_revisions (immutable, parent_id, created, source, payload_hash), config_current (singleton ukazatel, compare-and-swap), config_changes (rev_id, group, key, stará/nová hodnota), payloads (sha256 kanonických nekomprimovaných bytes, codec, raw_size, packed_size, blob, schema), plan_runs (request_id, attempt_id, mode, reason, timestamps, revision, inputs/model/old/new plan payload refs, result), plan_variants (run_id, label, evaluated/accepted/reason, payload ref), runtime_events (sequence, timestamp, severity, stream, event, payload ref, run/plan/correlation), migration_state a storage_stats, model_revisions. Znovu použít stávající tabulky měření, snapshots, forecasts, účetnictví a incidentů, nikoli duplicitní kopie bez důvodu. Název souboru a fyzické přepnutí rozhodnout po kontrole současného API; preferovat rozšíření jedné vlastní comparison.sqlite. Databázové indexy pouze užitečné, foreign_keys ON pro nové vztahy, transakce a rollback; WAL a busy_timeout, omezené dávky na executor thread mimo HA event loop; test zámků i nízkého místa. Neprovádět nevratnou migraci před ověřenou zálohou. Nouzový log při nedostupné DB, samostatný atomický recovery journal možný, vlastnictví polí explicitní. Odhad komprese porovnávat na identických payloadech.

## Otevřené nálezy
- journal.tick ukládá SIM snapshot s inputs/settings/model/plánem, ale při chybách plan={} a historie není v UI. LIVE replan event obsahuje nový plán a důvod, nikoliv úplný vstupní snapshot. preview má jinou cestu. journal export zahrnuje všechny snapshots a logy bez ohledu na období (dokumentováno).
- mode_coordinator.py a native_runtime.py mají rozdílné rozhodovací cesty; adaptive_runtime.update pouze LIVE. Nativní SIM preview sdílí část desired, ale nelze tvrdit úplnou paritu.
- panel.js filtruje uplynulé intervaly; graf při chybě cen zmizí, cena /1000, měřítka samostatná. journal vrací timeline.build(s,h,p,t), nikoliv planning s injektovanou konfigurací; SIM economics a LIVE plán nejsou jednoznačně oddělené.
- sale_after povolen 0–24000 W v UI/schema, ruční prodej odmítá >20 W. Domácnost NT vs samostatné AI nabíjení a souběhy vyžadují referenční scénáře.
- Audit předchozího vydání uvádí úspěšné technické CI, reálný Core 2026.11/12 a Hassfest na tagu; žádné nové ověření fyzického zařízení. Public catalog licence/topics mimo rozsah dosavadního vydání, neměnit bez rozhodnutí.
- Přesnou paritu obsahu s 2.6.4 doložit v úseku 13/28 skutečným referenčním ZIPem a testovací maticí; v úseku 00 ZIP znovu neotevírán.
