"""Cumulative schema migration. No device I/O; no historical command replay."""
from collections.abc import Mapping
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import hashlib, json, os, sqlite3, tempfile, zipfile
from .const import CONFIG_SCHEMA_VERSION, DB_SCHEMA, VERSION

DEFAULT_OPTIONS = dict(alerts=True, paired=False, read_model=False, paused=False,
                       wallbox=False, vehicle=False, modules=False, summer=False,
                       minutes=5, hdo_source='entity', invert_grid=False,
                       invert_battery=False, device_registers={}, notify_service='')


def migrate_options(data, options):
    """All distributed 1.x/early 1.2 config entries used schema 1; keep every saved key.
    Old options take precedence over data, including explicit empty mappings.
    Never infer a different physical device or enable a previously disabled mode.
    """
    if not isinstance(data, Mapping) or not isinstance(options, Mapping):
        raise ValueError('Neplatný formát konfigurace')
    result=deepcopy(dict(data)); result.update(deepcopy(dict(options)))
    for key,value in DEFAULT_OPTIONS.items():
        result.setdefault(key,deepcopy(value))
    entities=result.setdefault('entities',{})
    if not isinstance(entities,dict):raise ValueError('Neplatná mapa entit')
    if not isinstance(result['device_registers'],dict):raise ValueError('Neplatná mapa registrů')
    if result['hdo_source'] not in ('entity','manual'):raise ValueError('Neznámý zdroj HDO')
    # No automatic substitution of missing entities. Configuration repair asks the user.
    return result


def standalone_options(data, options):
    """Normalize our own config entry; never load another controller's files."""
    result=migrate_options(data, options)
    result['paired']=False
    result['read_model']=False
    # Preserve historical settings verbatim for revision/backup compatibility.
    # Neither key is surfaced in the configuration UI or consulted at runtime.
    for key in ('stop','ref','owner','controller','auto','home','cartarget'):
        result['entities'].pop(key,None)
    return result


def config_backup(folder, data, options, major, minor):
    """Private, deterministic and atomic. Repeated migration keeps original backup."""
    from .live import atomic
    payload=dict(version=major, minor_version=minor, data=dict(data), options=dict(options))
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()[:16]
    path=Path(folder)/'backup'/('config_before_schema_'+str(CONFIG_SCHEMA_VERSION)+'_'+digest+'.json')
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8'))!=payload:raise ValueError('Záloha konfigurace nesouhlasí')
    else:atomic(path,payload)
    return path.name


TABLES={
 'monitor':('key','value'), 'changes':('id','ts','data'),
 'incidents':('id','ts','kind','message','delivered'),
 'reference_soc':('until','created','soc','observed','actual'),
 'samples':('id','ts','data','matched'), 'snapshots':('id','ts','data'),
 'forecasts':('id','created','until','soc','observed','actual'),
}
DDL=(
 'CREATE TABLE IF NOT EXISTS monitor(key TEXT PRIMARY KEY,value TEXT)',
 'CREATE TABLE IF NOT EXISTS changes(id TEXT PRIMARY KEY,ts REAL,data TEXT)',
 'CREATE INDEX IF NOT EXISTS changes_time ON changes(ts)',
 'CREATE TABLE IF NOT EXISTS incidents(id TEXT PRIMARY KEY,ts REAL,kind TEXT,message TEXT,delivered INTEGER)',
 'CREATE TABLE IF NOT EXISTS reference_soc(until REAL PRIMARY KEY,created REAL,soc REAL,observed REAL,actual REAL)',
 'CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY,ts REAL,data BLOB,matched INTEGER)',
 'CREATE INDEX IF NOT EXISTS sample_time ON samples(ts)',
 'CREATE TABLE IF NOT EXISTS snapshots(id TEXT PRIMARY KEY,ts REAL,data BLOB)',
 'CREATE TABLE IF NOT EXISTS forecasts(id TEXT PRIMARY KEY,created REAL,until REAL,soc REAL,observed REAL,actual REAL)',
 'CREATE INDEX IF NOT EXISTS forecast_end ON forecasts(until)',
)


def validate_tables(db, allow_empty=False):
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if not tables and allow_empty:return False
    if not set(TABLES)<=tables:raise ValueError('Neznámé nebo neúplné schéma SQLite: '+', '.join(sorted(set(TABLES)-tables)))
    for table,columns in TABLES.items():
        actual={r[1] for r in db.execute('PRAGMA table_info('+table+')')}
        if not set(columns)<=actual:raise ValueError('Neplatné sloupce SQLite: '+table)
    return True


def database_backup(db,folder):
    """SQLite online backup includes committed WAL; also preserve model and recovery journal verbatim.
    Archive is private forensic backup, not an automatic restore of a physical command.
    """
    from datetime import datetime,timezone
    directory=folder/'backup';directory.mkdir(parents=True,exist_ok=True)
    name='migration_before_db_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.zip'
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp=Path(tmp);snapshot=tmp/'comparison.sqlite'
        with closing(sqlite3.connect(snapshot)) as out:db.backup(out)
        with closing(sqlite3.connect(snapshot)) as check:
            if check.execute('PRAGMA integrity_check').fetchone()!=('ok',):raise ValueError('Záloha SQLite neprošla kontrolou')
        paths={'comparison.sqlite':snapshot}
        for name2 in ('learned_model.json','live_state.json','live_events.jsonl','live_events.jsonl.1'):
            p=folder/name2
            if p.is_file():paths[name2]=p
        archive=tmp/'archive.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for k,p in paths.items():z.write(p,k)
            z.writestr('migration.json',json.dumps({'from':0,'to':DB_SCHEMA,'release':VERSION,'physical_journal':'audit only'}))
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:raise ValueError('Záloha migrace poškozena')
        with archive.open('rb') as f:os.fsync(f.fileno())
        os.replace(archive,directory/name)
        fd=os.open(directory,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return name


def migrate_database(db,folder):
    """Legacy schema 0 is identical in available 1.1.0/1.1.1/1.2 sources.
    Schema 1 stamps and validates it; all existing rows and blobs remain unchanged.
    Transaction rolls back on error; backup precedes any schema write.
    """
    current=db.execute('PRAGMA user_version').fetchone()[0]
    if current>DB_SCHEMA or current<0:raise ValueError('Nepodporovaná verze SQLite '+str(current))
    if current==DB_SCHEMA:
        validate_tables(db);return None
    if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('SQLite quick_check selhal')
    existing=validate_tables(db,allow_empty=True)
    backup=database_backup(db,folder) if existing else None
    with db:
        db.execute('BEGIN IMMEDIATE')
        for stmt in DDL:db.execute(stmt)
        validate_tables(db)
        db.execute('PRAGMA user_version='+str(DB_SCHEMA))
    return {'from_schema':current,'to_schema':DB_SCHEMA,'backup':backup,'clean_install':not existing}
