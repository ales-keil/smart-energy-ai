"""Consistent archive of operation data. Never replay a physical recovery journal.
Backup is read-only and available in any mode; legacy capture holds journal.lock.
Restore requires inactive physical control. A pre-restore archive enables rollback.
"""
import copy,hashlib,json,os,shutil,sqlite3,tempfile,time,uuid,zipfile
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from .live import atomic
from .model_store import read_model
from .runtime_audit import write_log_archive, is_log_name, log_paths, EXPORT_LOCK, _LOCK

SCHEMA=1
DATA={'comparison.sqlite','learned_model.json','live_events.jsonl','live_events.jsonl.1'}
MAX_TOTAL=20*1024**3
RESERVE=512*1024**2
COPY_TIMEOUT=120

def names(folder):
    return sorted(p.name for p in folder.iterdir() if p.is_file() and not p.is_symlink() and (p.name in DATA or (p.name.startswith('archive_') and p.suffix=='.zip')))
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def validate_db(path):
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True)) as c:
        if c.execute('PRAGMA integrity_check').fetchone()!=('ok',):raise ValueError('Poškozená SQLite')
        required={'monitor','samples','snapshots','forecasts','reference_soc','changes','incidents'}
        if not required<= {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}:raise ValueError('Neznámé schéma SQLite')
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)
def check_space(folder,required=0):
    if shutil.disk_usage(folder).free < RESERVE+required:
        raise OSError('Nedostatek místa pro bezpečnou zálohu (rezerva 512 MiB)')

def copy_database(journal,target,active):
    """WAL read transaction pins one committed view while other writers continue."""
    if active and (journal.path.is_symlink() or not journal.path.is_file()):
        raise ValueError('Aktivní SQLite není dostupná')
    source=sqlite3.connect(journal.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=2) if active else journal.connect()
    with closing(source) as src:
        src.execute('BEGIN')
        src.execute('SELECT count(*) FROM sqlite_master').fetchone()
        pages=src.execute('PRAGMA page_count').fetchone()[0]
        page_size=src.execute('PRAGMA page_size').fetchone()[0]
        check_space(target.parent,2*pages*page_size)
        deadline=time.monotonic()+COPY_TIMEOUT
        def progress(status,remaining,total):
            if time.monotonic()>deadline:raise TimeoutError('SQLite snapshot překročil časový limit')
            check_space(target.parent,remaining*page_size)
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst,pages=128,progress=progress,sleep=.05)
    return target

def pack_space(folder,sources,active):
    # Conservative disk estimate; source files can grow, so this is not a reservation.
    size=sum(p.stat().st_size for p in sources.values())
    with _LOCK:size+=sum(p.stat().st_size for p in log_paths(folder))
    if active:
        from .storage import Storage
        with Storage(sources['comparison.sqlite'],min_free=0).transaction() as db:
            raw,count=db.execute('SELECT coalesce(sum(p.raw_size),0),count(*) FROM runtime_events e JOIN payloads p ON p.digest=e.payload_hash').fetchone()
        size+=6*raw+128*count
    return size+size//100+1024**2

def capture(journal,tmp,settings,mode_config):
    """Active storage uses a pinned WAL snapshot; legacy callers hold journal.lock."""
    folder=journal.folder;db=tmp/'comparison.sqlite'
    if (folder/'restore_pending.json').exists():raise ValueError('Nedokončená obnova dat')
    if getattr(journal,'storage_fault',None):raise ValueError('Aktivní úložiště má chybu')
    active=getattr(journal,'storage',None) is not None
    if not active and (folder/'storage_active_131.json').exists():
        raise ValueError('Aktivní úložiště není dostupné')
    copy_database(journal,db,active)
    sources={db.name:db}
    options=copy.deepcopy(journal.options)
    config_revision=model_revision=None
    if active:
        from .storage import Storage,canonical
        from .storage_runtime import load_model,decode_config,validate_config
        from .revisions import Revisions
        snapshot=Storage(db,min_free=0)
        model=load_model(snapshot)
        if model is not None:
            target=tmp/'learned_model.json';target.write_bytes(canonical(model));sources[target.name]=target
        current=Revisions(snapshot,validate_config).current()
        if current is None:raise ValueError('Chybí revize konfigurace v záloze')
        settings,mode_config,options,_=decode_config(current['config'])
        config_revision=current['id']
        with snapshot.transaction() as connection:
            row=connection.execute('SELECT id FROM model_revisions ORDER BY id DESC LIMIT 1').fetchone()
            model_revision=row[0] if row else None
    for k in names(folder):
        if active and k=='learned_model.json':continue
        # Logs are append-only evidence and are streamed separately below.
        if k not in ('learned_model.json',) and not k.startswith('archive_'):continue
        origin=folder/k;target=tmp/k
        if k.startswith('archive_'):
            try:os.link(origin,target)
            except OSError:
                check_space(tmp,origin.stat().st_size)
                shutil.copyfile(origin,target)
        else:
            check_space(tmp,origin.stat().st_size)
            shutil.copyfile(origin,target)
        sources[k]=target
    live=folder/'live_state.json'
    evidence=live.read_bytes() if live.is_file() and not live.is_symlink() else None
    meta={'schema':SCHEMA,'created':datetime.now(timezone.utc).isoformat(),'settings':copy.deepcopy(settings),
          'mode_config':copy.deepcopy(mode_config),'options':options,
          'config_revision':config_revision,'model_revision':model_revision,
          'audit_scope':'SQLite snapshot; external logs and recovery evidence captured separately'}
    return sources,meta,evidence

def pack_archive(folder,tmp,final,sources,meta,evidence):
    validate_db(sources['comparison.sqlite'])
    active=meta.get('config_revision') is not None
    snapshot=None
    if active:
        from .storage import Storage
        snapshot=Storage(sources['comparison.sqlite'],min_free=0)
        snapshot.check(full=True)
    if 'learned_model.json' in sources:read_model(sources['learned_model.json'])
    check_space(tmp,pack_space(folder,sources,active))
    meta['files']={k:{'size':p.stat().st_size,'sha256':sha(p)} for k,p in sources.items()}
    zpath=tmp/'archive.zip'
    with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
        for k,p in sources.items():
            check_space(tmp,p.stat().st_size)
            z.write(p,k)
        meta['audit_files']=write_log_archive(z,folder,prefix='audit/',storage_snapshot=snapshot)
        if evidence is not None:
            z.writestr('audit/live_state.json',evidence)
            meta['audit_files']['audit/live_state.json']={'size':len(evidence),'sha256':hashlib.sha256(evidence).hexdigest()}
        manifest=json.dumps(meta,ensure_ascii=False,allow_nan=False).encode('utf-8')
        if len(manifest)>1024*1024:raise ValueError('Manifest příliš velký')
        z.writestr('manifest.json',manifest)
    os.chmod(zpath,0o600)
    with zpath.open('rb') as f:os.fsync(f.fileno())
    with zipfile.ZipFile(zpath) as z:
        if sum(x.file_size for x in z.infolist())>MAX_TOTAL:raise ValueError('Záloha přesahuje limit obnovy 20 GiB')
        expected={**meta['files'],**meta['audit_files']}
        if len(set(z.namelist()))!=len(z.namelist()) or set(z.namelist())!={*expected,'manifest.json'}:
            raise ValueError('Neúplný archiv')
        if json.loads(z.read('manifest.json'))!=meta:raise ValueError('Poškozený manifest')
        for name,info in expected.items():
            if z.getinfo(name).file_size!=info['size']:raise ValueError('Neplatná velikost '+name)
            digest=hashlib.sha256()
            with z.open(name) as source:
                for chunk in iter(lambda:source.read(1024*1024),b''):digest.update(chunk)
            if digest.hexdigest()!=info['sha256']:raise ValueError('Kontrolní součet nesouhlasí '+name)
    check_space(tmp)
    os.replace(zpath,final);fsync_dir(final.parent)
    return final

def archive_locked(journal,settings,mode_config,kind='data'):
    """Rollback archive, called while restore already owns the locks."""
    directory=journal.folder/'backup';directory.mkdir(parents=True,exist_ok=True)
    final=directory/(kind+'_'+stamp()+'_'+uuid.uuid4().hex[:8]+'.zip')
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp=Path(tmp);sources,meta,evidence=capture(journal,tmp,settings,mode_config)
        return pack_archive(journal.folder,tmp,final,sources,meta,evidence)

def backup(journal,settings,mode_config):
    """Do not hold journal.lock or live.gate during compression/integrity checks."""
    with journal.export_lock:
        directory=journal.folder/'backup';directory.mkdir(parents=True,exist_ok=True)
        final=directory/('data_'+stamp()+'_'+uuid.uuid4().hex[:8]+'.zip')
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            tmp=Path(tmp)
            if getattr(journal,'storage',None) is not None:
                # The SQLite read transaction, not the monitoring lock, defines consistency.
                sources,meta,evidence=capture(journal,tmp,settings,mode_config)
            else:
                with journal.lock:sources,meta,evidence=capture(journal,tmp,settings,mode_config)
            path=pack_archive(journal.folder,tmp,final,sources,meta,evidence)
        atomic(directory/'latest_data.json',{'archive':path.name})
        return {'path':str(path)}

def extract(path,target):
    target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as z:
        total=sum(x.file_size for x in z.infolist())
        if len(set(z.namelist()))!=len(z.namelist()) or total>MAX_TOTAL:raise ValueError('Neplatná velikost nebo duplicitní soubor')
        check_space(target,total)
        if z.getinfo('manifest.json').file_size>1024*1024:raise ValueError('Manifest příliš velký')
        m=json.loads(z.read('manifest.json'))
        if m.get('schema')!=SCHEMA or not isinstance(m.get('files'),dict) or 'comparison.sqlite' not in m['files']:raise ValueError('Neplatné schéma zálohy')
        allowed={'manifest.json','audit/live_state.json',*m['files'],*(name for name in z.namelist() if name.startswith('audit/') and is_log_name(name[6:]))}
        if set(z.namelist())-allowed:raise ValueError('Neznámé soubory v záloze')
        if 'audit_files' in m:
            audited=m['audit_files']
            if not isinstance(audited,dict) or set(audited)!={k for k in z.namelist() if k.startswith('audit/')}:raise ValueError('Neúplný audit zálohy')
            for name,info in audited.items():
                if z.getinfo(name).file_size!=info['size']:raise ValueError('Neplatný audit zálohy '+name)
                h=hashlib.sha256()
                with z.open(name) as source:
                    for chunk in iter(lambda:source.read(1024*1024),b''):h.update(chunk)
                if h.hexdigest()!=info['sha256']:raise ValueError('Poškozený audit zálohy '+name)
        for name,info in m['files'].items():
            if not isinstance(info,dict) or not isinstance(info.get('size'),int) or info['size']<0 or not isinstance(info.get('sha256'),str) or len(info['sha256'])!=64:raise ValueError('Neplatná metadata souboru')
            if Path(name).name!=name or (name not in DATA and not(name.startswith('archive_') and name.endswith('.zip'))):raise ValueError('Nepovolená cesta')
            if z.getinfo(name).file_size!=info['size']:raise ValueError('Neplatná velikost '+name)
            with z.open(name) as source,(target/name).open('wb') as out:shutil.copyfileobj(source,out,1024*1024)
            if sha(target/name)!=info['sha256']:raise ValueError('Kontrolní součet nesouhlasí '+name)
    validate_db(target/'comparison.sqlite')
    if (target/'learned_model.json').exists():read_model(target/'learned_model.json')
    from .storage_runtime import archive_configuration
    archive_configuration(target,m)
    return m

def apply_locked(journal,stage,manifest,reset_session=True):
    folder=journal.folder
    from .storage_runtime import active_storage,restore_operational
    if active_storage(folder) is not None:
        restore_operational(journal,stage,manifest,reset_session)
        journal.tuv_cache=None;journal.tuv_stability=None;journal.tuv_learning_cache={};journal.tuv_control_context={}
        journal.plan={};journal.key=None;journal.force=True;journal.soc_at_plan=None;journal.last_export='';journal.mode_coordinator.memory={};journal.mode_coordinator.last=None
        return
    # No open SQLite connections under journal.lock; WAL has to be checkpointed before replacement.
    if journal.path.exists():
        with closing(sqlite3.connect(journal.path,timeout=10)) as c:
            if c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]:raise OSError('SQLite je používána')
    for suffix in ('-wal','-shm'):
        Path(str(journal.path)+suffix).unlink(missing_ok=True)
    # Restore only operational data. Never erase cumulative diagnostic evidence.
    writable={'comparison.sqlite','learned_model.json'}
    for name in writable:
        if name not in manifest['files']:(folder/name).unlink(missing_ok=True)
    for name in writable.intersection(manifest['files']):
        with (stage/name).open('rb') as f:os.fsync(f.fileno())
        os.replace(stage/name,folder/name)
    # Restored historical endpoints must not be joined to new measurements.
    if reset_session:
        with closing(sqlite3.connect(journal.path,timeout=10)) as db,db:
            for key in ('site_ledger','live_ledger'):
                row=db.execute('SELECT value FROM monitor WHERE key=?',(key,)).fetchone()
                if row:
                    ledger=json.loads(row[0]);ledger.pop('sample',None)
                    if key=='live_ledger':ledger.update(lots=[],inventory_initialized=False,inventory_dc_kwh=None,inventory_known_cost=None)
                    db.execute('UPDATE monitor SET value=? WHERE key=?',(json.dumps(ledger,ensure_ascii=False,allow_nan=False),key))
    fsync_dir(folder)
    journal.plan={};journal.key=None;journal.force=True;journal.soc_at_plan=None;journal.last_export='';journal.mode_coordinator.memory={};journal.mode_coordinator.last=None
    # Stale session endpoints must not be used to calculate new measured energy or learning.
    if reset_session and journal.model_path.exists():
        m=read_model(journal.model_path)
        for k in ('capacity_sample','capacity_segment','forecast_live','charge_test_session','charge_session','test_session'):m.pop(k,None)
        atomic(journal.model_path,m)

def physical_idle(folder):
    """Never allow archived evidence to replace a live physical recovery journal."""
    live=folder/'live_state.json'
    if live.is_symlink():raise ValueError('Neplatný fyzický žurnál')
    if not live.exists():return None
    data=json.loads(live.read_text())
    if not isinstance(data,dict) or data.get('mode') not in ('STOP','SIM') or not isinstance(data.get('snapshot'),dict) or data.get('snapshot') or data.get('tuv_owned') or data.get('pending') or data.get('native_cancelled_writes') or data.get('phase')=='restore':
        raise ValueError('Nelze obnovit data při aktivní fyzické obnově')
    return data

def recover_interrupted(journal):
    """Called before startup observation. Roll back interrupted restore; fail closed if invalid."""
    marker=journal.folder/'restore_pending.json'
    if not marker.exists():return
    if marker.is_symlink():raise ValueError('Neplatný žurnál obnovy')
    info=json.loads(marker.read_text());name=info['archive']
    if not isinstance(name,str) or Path(name).name!=name or not name.startswith('before_restore_') or not name.endswith('.zip') or (journal.folder/'backup'/name).is_symlink():raise ValueError('Neplatný žurnál obnovy')
    with journal.export_lock,journal.lock,EXPORT_LOCK,tempfile.TemporaryDirectory(dir=journal.folder) as tmp:
        data=physical_idle(journal.folder)
        stage=Path(tmp);m=extract(journal.folder/'backup'/name,stage)
        if m['options']!=journal.options:raise ValueError('Mapování rollback zálohy se liší')
        apply_locked(journal,stage,m,False)
        if data is not None:
            # Only operational settings change; never copy archived physical state.
            data.update(settings=m['settings'],mode_config=m['mode_config'],plan={},plan_id=None,run_id=None,done=[],native_memory={},adaptive_runtime={})
            if getattr(journal,'config_revision',None) is not None:data['config_revision']=journal.config_revision
            atomic(journal.folder/'live_state.json',data)
        from .runtime_audit import append_log
        append_log(journal.folder,'runtime.jsonl',{'ts':time.time(),'event':'data_restore_rollback','level':'WARNING','archive':name})
        marker.unlink();fsync_dir(journal.folder)

def maintenance(journal,action,settings,mode_config,archive=None):
    from .live import clean_settings
    from .mode_coordinator import clean
    if action=='backup':return backup(journal,settings,mode_config)
    with journal.export_lock,journal.lock,EXPORT_LOCK:
        directory=journal.folder/'backup';directory.mkdir(parents=True,exist_ok=True)
        if (journal.folder/'restore_pending.json').exists():raise ValueError('Nedokončená obnova dat')
        if action!='restore':raise ValueError('Neznámá operace zálohy')
        physical_idle(journal.folder)
        latest=directory/'latest_data.json'
        if archive is None:
            if not latest.is_file():raise ValueError('Úplná záloha neexistuje')
            name=json.loads(latest.read_text())['archive']
        else:name=archive
        if not isinstance(name,str) or Path(name).name!=name or not name.startswith('data_') or not name.endswith('.zip') or not (directory/name).is_file() or (directory/name).is_symlink():raise ValueError('Neplatný odkaz na zálohu')
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            stage=Path(tmp)/'new';m=extract(directory/name,stage)
            new_settings=clean_settings(m['settings']);new_modes=clean(m['mode_config'])
            # HA's config-entry store is not owned by this archive. Never silently map a different device.
            if m['options']!=journal.options:raise ValueError('Mapování entit se liší; nejprve obnov odpovídající konfiguraci HA')
            previous=archive_locked(journal,settings,mode_config,'before_restore')
            marker=journal.folder/'restore_pending.json';atomic(marker,{'archive':previous.name})
            try:apply_locked(journal,stage,m)
            except BaseException:
                rollback=Path(tmp)/'rollback';old=extract(previous,rollback);apply_locked(journal,rollback,old,False)
                from .runtime_audit import append_log
                append_log(journal.folder,'runtime.jsonl',{'ts':time.time(),'event':'data_restore_rollback','level':'WARNING','archive':previous.name})
                marker.unlink();fsync_dir(journal.folder);raise
            # The live gate will persist new settings and remove marker only after success.
            return {'path':str(directory/name),'settings':new_settings,'mode_config':new_modes,'marker':str(marker)}
