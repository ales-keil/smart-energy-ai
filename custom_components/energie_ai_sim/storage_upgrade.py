"""One-time import of this integration's 1.3.0 data only.

The caller must hold the existing journal/export/log writer locks, before
starting observation or control. The original files remain untouched. Import
completion is transactional; it is NOT permission to activate a controller.
Physical recovery journals are archived for evidence only, never replayed.
"""
from contextlib import closing
from pathlib import Path
import base64
import hashlib
import json
import math
import os
import re
import sqlite3
import tempfile
import time
import uuid
import zipfile

from .storage import Storage, canonical, MAX_PAYLOAD, REQUIRED
from .migration import DDL as LEGACY_DDL, DB_SCHEMA, validate_tables
from .revisions import Revisions, checked

IMPORT = 'own-1.3.0'
ACTIVE = 'runtime-storage-131'
LOG_NAME = re.compile(r'(?:runtime|live_events)\.jsonl(?:\.\d+)?\Z')
LEGACY_TABLES = frozenset(('monitor','samples','snapshots','forecasts','reference_soc','changes','incidents'))


def source_files(folder):
    """Only our own known files; reject ambiguous symbolic links."""
    result = []
    for path in sorted(folder.iterdir()):
        if path.name not in ('learned_model.json','live_state.json') and not LOG_NAME.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe legacy source: '+path.name)
        result.append(path)
    return result


def checksum(path):
    h = hashlib.sha256()
    size = 0
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
            size += len(chunk)
    return dict(sha256=h.hexdigest(),size=size)


def sync_dir(path):
    fd = os.open(path,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def existing_database(path):
    if not path.exists():
        return False
    if path.is_symlink() or not path.is_file():
        raise ValueError('Unsafe database')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
            raise ValueError('Invalid SQLite source')
        tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not LEGACY_TABLES<=tables:
            if tables <= set(REQUIRED) and 'storage_schema' in tables:
                return False  # clean-install schema creation interrupted before base tables
            raise ValueError('Unknown or incomplete 1.3.0 database')
        validate_tables(db)
        if db.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
            raise ValueError('Unknown legacy database schema')
    return True


def completed(storage):
    if not storage.path.exists():
        return None
    with closing(storage._open()) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='storage_schema'").fetchone():
            return None
    with storage.transaction() as db:
        row=db.execute('SELECT manifest_hash FROM migration_state WHERE name=?',(IMPORT,)).fetchone()
        return storage.get(db,row[0]) if row else None


def archive(folder, path, files, config):
    """Online SQLite backup + original file bytes, verified before import."""
    directory=folder/'backup'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if directory.is_symlink():
        raise ValueError('Unsafe backup folder')
    name='before_storage_131_'+uuid.uuid4().hex+'.zip'
    final=directory/name
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp=Path(tmp)
        sources={p.name:p for p in files}
        if path.exists():
            copy=tmp/'comparison.sqlite'
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as src, closing(sqlite3.connect(copy)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    raise ValueError('Backup integrity failed')
            sources[copy.name]=copy
        snapshot=tmp/'configuration.json'
        snapshot.write_bytes(canonical(config))
        sources[snapshot.name]=snapshot
        manifest={k:checksum(p) for k,p in sources.items()}
        out=tmp/'archive.zip'
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as z:
            for k,p in sources.items():
                z.write(p,k)
            z.writestr('manifest.json',canonical(dict(kind=IMPORT,files=manifest,physical_journal='audit only')))
        os.chmod(out,0o600)
        with zipfile.ZipFile(out) as z:
            if z.testzip() is not None:
                raise ValueError('Backup CRC failed')
            for k,meta in manifest.items():
                h=hashlib.sha256()
                count=0
                with z.open(k) as f:
                    for part in iter(lambda:f.read(1024*1024),b''):
                        h.update(part);count+=len(part)
                if dict(sha256=h.hexdigest(),size=count)!=meta:
                    raise ValueError('Backup hash mismatch: '+k)
        with out.open('rb') as f:
            os.fsync(f.fileno())
        os.replace(out,final)
        sync_dir(directory)
    return name,manifest


def model_from(folder):
    path=folder/'learned_model.json'
    if not path.exists():
        return None
    if path.stat().st_size>16*1024*1024:
        raise ValueError('Legacy model too large')
    value=json.loads(path.read_bytes())
    if not isinstance(value,dict):
        raise ValueError('Invalid legacy model')
    canonical(value)
    return value


def log_order(path):
    # Numbered rotations increase over time; the active file is last.
    base=path.name.split('.jsonl',1)[0]
    suffix=path.name.split('.jsonl',1)[1]
    return (base, int(suffix[1:]) if suffix else float('inf'))


def import_events(db,storage,files):
    count=0
    bad=0
    for p in sorted((p for p in files if LOG_NAME.fullmatch(p.name)),key=log_order):
        stream=p.name.split('.jsonl',1)[0]+'.jsonl'
        with p.open('rb') as f:
            while True:
                offset=f.tell()
                raw=f.readline(MAX_PAYLOAD//2)
                if not raw:
                    break
                if len(raw)==MAX_PAYLOAD//2 and not raw.endswith(b'\n'):
                    raise ValueError('Legacy log record exceeds import limit; archive retained')
                try:
                    record=json.loads(raw)
                    if not isinstance(record,dict):
                        raise ValueError('Not an object')
                    canonical(record)
                except (ValueError,TypeError,UnicodeError):
                    record={'event':'legacy_unparsed','level':'WARNING','raw_base64':base64.b64encode(raw).decode('ascii')}
                    bad+=1
                ts=record.get('ts',0)
                if type(ts) not in (int,float) or not math.isfinite(ts):
                    ts=0
                # Preserve raw-line checksum and location in the immutable record.
                payload=dict(record=record,legacy_file=p.name,legacy_offset=offset,
                             raw_sha256=hashlib.sha256(raw).hexdigest())
                digest=storage.put(db,payload)
                db.execute('INSERT INTO runtime_events(ts,stream,level,event,correlation,payload_hash,import_key) VALUES(?,?,?,?,?,?,?)',
                    (ts,stream,str(record.get('level','INFO')),str(record.get('event','unknown')),
                     None,digest,p.name+':'+str(offset)))
                count+=1
    return count,bad


def prepare(storage,config,validate,*,fresh=False,activate=False):
    """Stage old data in the same DB. Caller must quiesce all writers.

    If an import is complete, never read/import old files again. Fresh installs
    use the same schema and initial configuration, without a legacy archive.
    A failed import never sets the completion marker; original data is retained.
    """
    folder=storage.path.parent
    folder.mkdir(parents=True,exist_ok=True)
    prior=completed(storage)
    if prior is not None:
        if activate and prior.get('activation')!='active':
            raise ValueError('Staged import cannot be activated without a verified new conversion')
        return prior
    if (folder/'restore_pending.json').exists():
        raise ValueError('Incomplete data restore; import refused')
    config=checked(config,validate)
    files=source_files(folder)
    has_db=existing_database(storage.path)
    if fresh and (has_db or any(p.name in ('learned_model.json','live_state.json') for p in files)):
        raise ValueError('Fresh install cannot contain legacy data')
    model=model_from(folder)
    live=folder/'live_state.json'
    if live.exists():
        state=json.loads(live.read_bytes())
        if not isinstance(state,dict) or state.get('mode') not in ('SIM','STOP') or state.get('snapshot') or state.get('pending') or state.get('native_cancelled_writes') or state.get('phase')=='restore':
            raise ValueError('Physical recovery must finish before conversion')
    backup,manifest=(None,{p.name:checksum(p) for p in files}) if fresh else archive(folder,storage.path,files,config)
    storage.initialize()
    revisions=Revisions(storage,validate)
    with storage.transaction(write=True) as db:
        # A clean installation initializes the existing operational schema in the same commit.
        if not has_db:
            for sql in LEGACY_DDL:
                db.execute(sql)
            db.execute('PRAGMA user_version='+str(DB_SCHEMA))
        validate_tables(db)
        # Never overwrite previously staged or conflicting configuration.
        if db.execute('SELECT 1 FROM migration_state WHERE name=?',(IMPORT,)).fetchone():
            raise ValueError('Concurrent conversion')
        if revisions._current(db) is not None or db.execute('SELECT 1 FROM runtime_events LIMIT 1').fetchone() or db.execute('SELECT 1 FROM model_revisions LIMIT 1').fetchone():
            raise ValueError('Unexpected staged records; refusing overwrite')
        if any(checksum(p)!=manifest.get(p.name) for p in files):
            raise ValueError('Source changed during backup')
        revision=revisions._commit(db,config,None,'fresh' if fresh else IMPORT)
        if model is not None:
            db.execute('INSERT INTO model_revisions(created,source,payload_hash) VALUES(?,?,?)',
                       (time.time(),IMPORT,storage.put(db,model)))
        count,bad=import_events(db,storage,files)
        if any(checksum(p)!=manifest.get(p.name) for p in files):
            raise ValueError('Source changed during import')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('Invalid imported foreign keys')
        result=dict(kind=IMPORT,fresh=fresh,backup=backup,files=manifest,
                    config_revision=revision,model_imported=model is not None,
                    events=count,unparsed_events=bad,activation='active' if activate else 'staged')
        digest=storage.put(db,result)
        db.execute('INSERT INTO migration_state VALUES(?,?,?)',(IMPORT,time.time(),digest))
        if activate:
            db.execute('INSERT INTO migration_state VALUES(?,?,?)',(ACTIVE,time.time(),digest))
    return result
