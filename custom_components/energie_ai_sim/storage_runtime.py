"""Runtime adapter for the new storage schema. All calls are executor-only.

The HA config entry remains authoritative for entity mapping; SQLite owns
current operational configuration and immutable revisions. live_state.json
is a safety checkpoint, not a second editable configuration. Its recovery
snapshot and pending commands are never restored from a configuration revision.
"""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import math
import sqlite3
import time

from .storage import Storage, canonical, validate_schema
from .revisions import GROUPS, Revisions
from .storage_upgrade import ACTIVE, prepare, existing_database
from .migration import TABLES, validate_tables
from .engine.adaptive_policy import NEW_DEFAULTS

GRID_FIELDS = frozenset(('grid_limit_w','grid_overlap_w'))

GUARD = 'storage_active_131.json'

STRATEGY = frozenset(('ekonomika','vykon_rezim','strategie_nabijeni','strategie_prodeje',
    'rezerva_rezim','spotreba_rezim','rezerva_dum','bms_plan','nt_do99','nocni_dve_faze','tyden95','test_nabijeni'))
ECONOMY = frozenset(('nakup_cena','cena_vt','min_cena','min_vysledek_kc'))
ADAPTIVE = frozenset(('prepocet_interval','odchylka_soc','auto_doplnit_minuta','odchylka_rezim',
    'prepocet_behem','prepocet_po','prepocet_vstupy','auto_doplnit')) | frozenset(NEW_DEFAULTS)
DIAGNOSTICS = frozenset(('logovani','export_obdobi'))


def setting_group(key):
    if key in STRATEGY: return 'decision'
    if key in ECONOMY: return 'economy'
    if key in ADAPTIVE: return 'adaptive'
    if key in DIAGNOSTICS: return 'diagnostics'
    if key.startswith('notify_'): return 'notifications'
    return 'battery'


def mode_group(key):
    if key.startswith('auto_'): return 'car'
    if key.startswith(('sale_','charge_','manual_')): return 'manual'
    if key=='house_nt': return 'house'
    if key in ('battery_ai','battery_ai_policy'): return 'decision'
    raise ValueError('Unknown mode configuration key: '+key)


def encode_config(settings,modes,options,layout=None):
    from .live import clean_settings
    from .mode_coordinator import clean
    settings=clean_settings(settings)
    modes=clean(modes)
    result={group:{} for group in GROUPS}
    for key,value in settings.items():
        result[setting_group(key)]['setting:'+key]=value
    for kind in ('enabled','parameters'):
        for key,value in modes[kind].items():
            if kind=='parameters' and type(value) in (int,float): value=float(value)
            result[mode_group(key)][kind+':'+key]=value
    result['mapping']['options']=deepcopy(options)
    from .layout import clean_layout
    result['layout']=clean_layout(layout)
    return result


def decode_config(config):
    from .live import clean_settings, DEFAULT
    from .mode_coordinator import clean, DEFAULT as MODE_DEFAULT
    from .migration import migrate_options
    if not isinstance(config,dict) or set(config)!=GROUPS or any(not isinstance(v,dict) for v in config.values()):
        raise ValueError('Invalid configuration groups')
    settings={}
    modes={'enabled':{},'parameters':{}}
    options=config['mapping'].get('options')
    if not isinstance(options,dict) or set(config['mapping'])!={'options'}:
        raise ValueError('Invalid HA mapping')
    migrate_options({},options)  # schema validation only; actual HA mapping belongs to OptionsFlow
    for group,values in config.items():
        if group in ('mapping','layout'): continue
        for key,value in values.items():
            kind,sep,name=key.partition(':')
            if not sep: raise ValueError('Unknown configuration field')
            if kind=='setting' and name in DEFAULT and group==setting_group(name):
                settings[name]=value
            elif kind in modes and name in MODE_DEFAULT[kind] and group==mode_group(name):
                modes[kind][name]=value
            else: raise ValueError('Unknown or misplaced configuration field: '+key)
    # Older revisions lack both Grid limits. Reject a partially lost pair.
    missing=set(DEFAULT)-set(settings)-set(NEW_DEFAULTS)
    if (missing and missing!=GRID_FIELDS) or any((set(MODE_DEFAULT[k])-set(modes[k]))-({'battery_ai_policy'} if k=='parameters' else set()) for k in modes):
        raise ValueError('Incomplete runtime configuration')
    from .layout import clean_layout
    return clean_settings(settings),clean(modes),deepcopy(options),clean_layout(config['layout'])


def validate_config(config):
    return encode_config(*decode_config(config))


def active_storage(folder):
    """Read-only probe; a corrupt database is not treated as an inactive DB."""
    storage=Storage(Path(folder)/'comparison.sqlite',timeout=2)
    guard=Path(folder)/GUARD
    if guard.is_symlink():raise ValueError('Unsafe activation guard')
    if not storage.path.exists():
        if guard.exists():raise ValueError('Previously activated database missing; restore required')
        return None
    with closing(storage._open()) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='storage_schema'").fetchone():
            if guard.exists():raise ValueError('Previously activated schema missing')
            return None
        validate_schema(db)
        row=db.execute('SELECT manifest_hash FROM migration_state WHERE name=?',(ACTIVE,)).fetchone()
        if not row:
            if guard.exists():raise ValueError('Previously activated database lacks activation marker')
            return None
        manifest=storage.get(db,row[0])
        if manifest.get('activation')!='active': raise ValueError('Invalid activation marker')
    return storage


def activate(journal,settings,modes):
    """At startup, under existing writer/export locks, after physical recovery."""
    from .runtime_audit import EXPORT_LOCK,_LOCK
    with journal.lock,EXPORT_LOCK,_LOCK:
        if (journal.folder/'restore_pending.json').exists() or getattr(journal,'restore_fault',None):
            raise ValueError('Nedokončená obnova dat; aktivace odmítnuta')
        storage=active_storage(journal.folder)
        if storage is None:
            storage=Storage(journal.path)
            candidate=encode_config(settings,modes,journal.options)
            fresh=not existing_database(journal.path) and not any(
                (journal.folder/name).exists() for name in ('live_state.json','learned_model.json'))
            prepare(storage,candidate,validate_config,fresh=fresh,activate=True)
        revisions=Revisions(storage,validate_config)
        current=revisions.current()
        if current is None: raise ValueError('Active database has no configuration revision')
        stored=deepcopy(current['config'])
        safety_migration=False  # Preserve configured values; the export cap is enforced at actual writes.
        settings,modes,_,layout=decode_config(stored)
        # The HA entry, including a newly saved OptionsFlow, is authoritative for mapping.
        candidate=encode_config(settings,modes,journal.options,layout)
        missing_new=any('setting:'+key not in stored['adaptive'] for key in NEW_DEFAULTS)
        missing_grid=all('setting:'+key not in stored['battery'] for key in GRID_FIELDS)
        old_verbosity=stored.get('diagnostics',{}).get('setting:logovani')
        source='safety_sale_after_upgrade' if safety_migration else 'settings_140_upgrade' if missing_new else 'diagnostic_verbosity_upgrade' if old_verbosity=='NORMAL' else 'grid_limits_upgrade' if missing_grid else 'ha_mapping_or_startup'
        ident=revisions.save(candidate,expected=current['id'],source=source)
        journal.safety_migration=safety_migration
        from .live import atomic
        atomic(journal.folder/GUARD,{'schema':1,'active':True})
        journal.storage=storage
        journal.storage_fault=None
        journal.revisions=revisions
        journal.config_revision=ident
        journal.config_cache=candidate
        # A previous boot cannot prove a pending plan was ever adopted.
        # Keep the evidence but do not resume any old request automatically.
        with storage.transaction(write=True) as db:
            db.execute("UPDATE plan_runs SET status='cancelled',completed=?,reason=? WHERE status IN ('requested','proposed')",(time.time(),'Restart/reload – předchozí požadavek bez potvrzeného dokončení'))
        return settings,modes,ident


def save_checkpoint(journal,path,data,settings,modes):
    """Commit revision and physical checkpoint under the existing journal lock.

    If the DB commit fails after the file replace, the DB's old revision remains
    authoritative on restart. The file still contains the recovery snapshot.
    The caller must fail closed on any error; no device call follows a failure.
    """
    from .live import atomic
    if journal.revisions is None:
        atomic(path,data)
        return
    old=journal.config_cache
    config=encode_config(settings,modes,journal.options,old['layout'])
    if canonical(old)==canonical(config):
        data['config_revision']=journal.config_revision
        atomic(path,data)
        return
    with journal.storage.transaction(write=True) as db:
        ident=journal.revisions._commit(db,config,journal.config_revision,'runtime_settings')
        data['config_revision']=ident
        atomic(path,data)
    journal.config_revision=ident
    journal.config_cache=config


def save_layout(journal,layout,expected):
    """CAS presentation revision, with no change to physical or plan state."""
    from .layout import clean_layout
    if type(expected) is not int:raise ValueError('Chybí revize rozložení')
    layout=clean_layout(layout)
    with journal.lock:
        if journal.revisions is None or journal.storage_fault:raise ValueError('Úložiště rozložení nedostupné')
        config=deepcopy(journal.config_cache)
        config['layout']=layout
        ident=journal.revisions.save(config,expected=expected,source='ui_layout')
        journal.config_cache=config;journal.config_revision=ident
        return dict(layout=layout,layout_revision=ident)

def load_model(storage,db=None):
    if db is None:
        with storage.transaction() as connection:
            return load_model(storage,connection)
    row=db.execute('SELECT payload_hash FROM model_revisions ORDER BY id DESC LIMIT 1').fetchone()
    if not row: return None
    value=storage.get(db,row[0])
    if not isinstance(value,dict): raise ValueError('Invalid stored AI model')
    return value


def store_model(storage,model,db=None,source='learning'):
    if not isinstance(model,dict): raise ValueError('Invalid AI model')
    if db is None:
        with storage.transaction(write=True) as connection:
            return store_model(storage,model,connection,source)
    digest=storage.put(db,model)
    row=db.execute('SELECT id,payload_hash FROM model_revisions ORDER BY id DESC LIMIT 1').fetchone()
    if row and row[1]==digest: return row[0]
    return db.execute('INSERT INTO model_revisions(created,source,payload_hash) VALUES(?,?,?)',
                      (time.time(),source,digest)).lastrowid


def archive_configuration(stage,manifest):
    """Validate the archived configuration/model against the archived DB, not live files."""
    from .model_store import read_model
    model=read_model(stage/'learned_model.json') if 'learned_model.json' in manifest['files'] else {}
    path=stage/'comparison.sqlite'
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as src:
        validate_tables(src)
        has_storage=src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='storage_schema'").fetchone()
    if not has_storage:
        if manifest.get('config_revision') is not None or manifest.get('model_revision') is not None:
            raise ValueError('Chybí schéma revizí zálohy')
        return None,model
    snapshot=Storage(path,min_free=0)
    snapshot.check(full=True)
    with snapshot.transaction() as db:
        current=Revisions(snapshot,validate_config)._current(db)
        if current is None:raise ValueError('Chybí konfigurace zálohy')
        settings,modes,options,_=decode_config(current['config'])
        manifest_settings=deepcopy(manifest['settings'])
        if not isinstance(manifest_settings,dict):raise ValueError('Neplatná konfigurace manifestu')
        for key,value in NEW_DEFAULTS.items():
            if key not in manifest_settings and 'setting:'+key not in current['config']['adaptive']:
                manifest_settings[key]=value
        if all(key not in manifest_settings and 'setting:'+key not in current['config']['battery'] for key in GRID_FIELDS):
            manifest_settings.update({key:settings[key] for key in GRID_FIELDS})
        if manifest_settings.get('logovani')=='NORMAL':manifest_settings['logovani']='MED'
        manifest_modes=deepcopy(manifest['mode_config'])
        if isinstance(manifest_modes,dict) and isinstance(manifest_modes.get('parameters'),dict):
            manifest_modes['parameters'].setdefault('battery_ai_policy','manual')
        if canonical(settings)!=canonical(manifest_settings) or canonical(modes)!=canonical(manifest_modes) or canonical(options)!=canonical(manifest['options']):
            raise ValueError('Manifest neodpovídá konfiguraci SQLite')
        if manifest.get('config_revision') is not None and current['id']!=manifest['config_revision']:
            raise ValueError('Nesouhlasí revize konfigurace')
        row=db.execute('SELECT id FROM model_revisions ORDER BY id DESC LIMIT 1').fetchone()
        if 'model_revision' in manifest and (row[0] if row else None)!=manifest['model_revision']:
            raise ValueError('Nesouhlasí revize modelu')
        stored=load_model(snapshot,db)
        if canonical(stored or {})!=canonical(model) or (stored is not None and 'learned_model.json' not in manifest['files']):
            raise ValueError('Model neodpovídá SQLite')
        return current['config'],model


def restore_operational(journal,stage,manifest,reset_session):
    """Restore configuration/model as new revisions, never rewind the cumulative DB.

    Existing historical samples, ledgers, plans, revisions and audits are retained;
    the archive remains available for offline disaster recovery. Session endpoints
    are detached on restore AND rollback so gaps are never billed as measured.
    """
    storage=active_storage(journal.folder)
    if storage is None:raise ValueError('Active storage missing during restore')
    archived,model=archive_configuration(stage,manifest)
    if manifest['options']!=journal.options:raise ValueError('Mapování zálohy se liší')
    from .model_store import detach_sessions
    model=detach_sessions(model)
    revisions=Revisions(storage,validate_config)
    source='data_restore' if reset_session else 'restore_rollback'
    with storage.transaction(write=True) as db:
        current=revisions._current(db)
        if current is None:raise ValueError('Missing configuration for recovery')
        _,_,_,layout=decode_config(current['config'])
        config=validate_config(archived) if archived is not None else encode_config(manifest['settings'],manifest['mode_config'],journal.options,layout)
        ident=revisions._commit(db,config,current['id'],source)
        # Keep cumulative days and FIFO evidence; unknown gaps must not inherit cost basis.
        for key in ('site_ledger','live_ledger'):
            row=db.execute('SELECT value FROM monitor WHERE key=?',(key,)).fetchone()
            if row:
                ledger=json.loads(row[0]);last=ledger.pop('sample',None)
                if key=='site_ledger':ledger.pop('flow_samples',None)
                if key=='live_ledger' and (last is not None or ledger.get('lots') or ledger.get('inventory_initialized')):
                    evidence={k:ledger.get(k) for k in ('lots','inventory_dc_kwh','inventory_known_cost','inventory_unknown_dc_kwh','inventory_initialized')}
                    evidence.update(sample=last,reason=source,at=time.time())
                    ledger.setdefault('restore_inventory_history',[]).append(evidence)
                    ledger.update(lots=[],inventory_initialized=False,inventory_dc_kwh=None,inventory_known_cost=None,inventory_unknown_dc_kwh=None)
                db.execute('UPDATE monitor SET value=? WHERE key=?',(json.dumps(ledger,ensure_ascii=False,allow_nan=False),key))
        # Preserve cumulative preference and TUV evidence; never join old
        # thermal session endpoints across restore/rollback.
        from .monitoring import get,put
        from .tuv_learning import KEY as TUV_KEY
        thermal=get(db,TUV_KEY)
        if isinstance(thermal,dict) and thermal.get('previous') is not None:
            thermal['previous']=None;put(db,TUV_KEY,thermal)
        store_model(storage,model,db,source)
    journal.storage=storage
    journal.config_cache=config
    journal.config_revision=ident
    if getattr(journal,'revisions',None) is not None:journal.revisions=revisions
    journal.local_settings,journal.mode_config,_,_=decode_config(config)
