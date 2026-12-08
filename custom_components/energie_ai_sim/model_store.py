"""Atomic, local AI model maintenance. Never restores actuator state or financial history."""
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib, os, shutil, tempfile
from .live import atomic

from .storage import MAX_PAYLOAD

# SQLite stores canonical models up to MAX_PAYLOAD; the JSON envelope uses
# whitespace, so its physical length can be larger. Keep a separate bounded
# file limit and enforce the canonical payload limit after parsing.
MAX_BYTES=2*MAX_PAYLOAD

def read_model(path):
    if path.stat().st_size>MAX_BYTES+(1024 if path.name.startswith(('ai_model','before_')) else 0):raise ValueError('Model nebo záloha je příliš velká')
    def reject(value):raise ValueError('Neplatné číslo v modelu: '+value)
    data=json.loads(path.read_text(encoding='utf-8'),parse_constant=reject)
    if not isinstance(data,dict):raise ValueError('Model musí být objekt JSON')
    if not path.name.startswith(('ai_model','before_')) and len(encoded(data))>MAX_PAYLOAD:
        raise ValueError('Model přesahuje limit SQLite')
    return data

def encoded(data):return json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')

def envelope(model):
    return {'schema':1,'created':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(encoded(model)).hexdigest(),'model':model}

def validate(data):
    if data.get('schema')!=1 or not isinstance(data.get('model'),dict):
        raise ValueError('Neplatná nebo poškozená záloha AI')
    raw=encoded(data['model'])
    if len(raw)>MAX_PAYLOAD or hashlib.sha256(raw).hexdigest()!=data.get('sha256'):
        raise ValueError('Neplatná nebo poškozená záloha AI')
    return data['model']

def backup_model(journal):
    """Serialize exports, but release monitoring lock before writing verified files."""
    with journal.export_lock:
        with journal.lock:
            folder=journal.folder
            if (folder/'restore_pending.json').exists():raise ValueError('Nedokončená obnova dat')
            storage=getattr(journal,'storage',None)
            if getattr(journal,'storage_fault',None) or (storage is None and (folder/'storage_active_131.json').exists()):
                raise ValueError('Aktivní úložiště není dostupné')
            if storage is not None:
                from .storage_runtime import load_model
                current=load_model(storage) or {}
            else:current=read_model(journal.model_path) if journal.model_path.exists() else {}
        directory=folder/'backup';directory.mkdir(parents=True,exist_ok=True)
        record=envelope(current)
        # Match atomic() serialization, including whitespace and UTF-8 bytes.
        size=len(json.dumps(record,ensure_ascii=False,allow_nan=False).encode('utf-8'))
        if size>MAX_BYTES+1024:raise ValueError('Záloha modelu je příliš velká')
        if shutil.disk_usage(directory).free < 512*1024**2+2*size+4096:
            raise OSError('Nedostatek místa pro zálohu modelu')
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        archived=directory/('ai_model_'+stamp+'.json');latest=directory/'ai_model.json'
        from .data_backup import fsync_dir
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            first=Path(tmp)/archived.name;second=Path(tmp)/latest.name
            for path in (first,second):
                atomic(path,record)
                if read_model(path)!=record:raise ValueError('Nesouhlasí obsah zálohy modelu')
                validate(read_model(path))
            os.replace(first,archived);fsync_dir(directory)
            os.replace(second,latest);fsync_dir(directory)
        return str(latest)

def detach_sessions(model):
    model=dict(model)
    for k in ('capacity_sample','capacity_segment','forecast_live','charge_test_session','charge_session','test_session'):
        model.pop(k,None)
    return model

def maintenance(journal,action):
    """Read-only backup in any mode; mutations require safe caller state."""
    if action=='backup':return backup_model(journal)
    with journal.export_lock,journal.lock:
        if (journal.folder/'restore_pending.json').exists():raise ValueError('Nedokončená obnova dat')
        directory=journal.folder/'backup';directory.mkdir(parents=True,exist_ok=True)
        latest=directory/'ai_model.json';model_path=journal.model_path
        storage=getattr(journal,'storage',None)
        if getattr(journal,'storage_fault',None) or (storage is None and (journal.folder/'storage_active_131.json').exists()):
            raise ValueError('Aktivní úložiště není dostupné')
        if storage is not None:
            from .storage_runtime import load_model,store_model
            current=load_model(storage) or {}
        else:current=read_model(model_path) if model_path.exists() else {}
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        if action=='restore':
            if not latest.is_file() or latest.is_symlink():raise ValueError('Záloha AI neexistuje nebo je neplatná')
            restored=detach_sessions(validate(read_model(latest)))
        elif action=='reset':restored={}
        else:raise ValueError('Neznámá operace AI')
        previous=directory/('before_'+action+'_'+stamp+'.json')
        record=envelope(current)
        size=len(json.dumps(record,ensure_ascii=False,allow_nan=False).encode('utf-8'))
        if size>MAX_BYTES+1024:raise ValueError('Rollback modelu je příliš velký')
        if shutil.disk_usage(directory).free < 512*1024**2+size:raise OSError('Nedostatek místa pro rollback modelu')
        atomic(previous,record)
        if validate(read_model(previous))!=current:raise ValueError('Rollback modelu nesouhlasí')
        if storage is not None:store_model(storage,restored,source='model_'+action)
        else:atomic(model_path,restored)
        journal.force=True;journal.plan={};journal.key=None
        return str(journal.path if storage is not None else model_path)
