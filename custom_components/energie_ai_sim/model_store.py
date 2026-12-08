"""Atomic, local AI model maintenance. Never restores actuator state or financial history."""
from pathlib import Path
from datetime import datetime, timezone
import json, hashlib, shutil
from .live import atomic

MAX_BYTES=16*1024*1024

def read_model(path):
    if path.stat().st_size>MAX_BYTES+(1024 if path.name.startswith(('ai_model','before_')) else 0):raise ValueError('Model nebo záloha je příliš velká')
    def reject(value):raise ValueError('Neplatné číslo v modelu: '+value)
    data=json.loads(path.read_text(encoding='utf-8'),parse_constant=reject)
    if not isinstance(data,dict):raise ValueError('Model musí být objekt JSON')
    return data

def encoded(data):return json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')

def envelope(model):
    return {'schema':1,'created':datetime.now(timezone.utc).isoformat(),'sha256':hashlib.sha256(encoded(model)).hexdigest(),'model':model}

def validate(data):
    if data.get('schema')!=1 or not isinstance(data.get('model'),dict) or hashlib.sha256(encoded(data['model'])).hexdigest()!=data.get('sha256'):
        raise ValueError('Neplatná nebo poškozená záloha AI')
    return data['model']

def maintenance(journal,action):
    """Read-only backup in any mode; mutations require safe caller state."""
    with journal.lock:
        if (journal.folder/'restore_pending.json').exists():raise ValueError('Nedokončená obnova dat')
        directory=journal.folder/'backup';directory.mkdir(parents=True,exist_ok=True)
        latest=directory/'ai_model.json';model_path=journal.model_path
        storage=getattr(journal,'storage',None)
        if storage is not None:
            from .storage_runtime import load_model,store_model
            current=load_model(storage) or {}
        else:current=read_model(model_path) if model_path.exists() else {}
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        if action=='backup':
            record=envelope(current)
            required=2*len(encoded(record))+4096
            if shutil.disk_usage(directory).free < 512*1024**2+required:raise OSError('Nedostatek místa pro zálohu modelu')
            archived=directory/('ai_model_'+stamp+'.json')
            atomic(archived,record)
            validate(read_model(archived))
            atomic(latest,record)
            validate(read_model(latest))
            return str(latest)
        if action=='restore':
            if not latest.is_file():raise ValueError('Záloha AI neexistuje')
            restored=validate(read_model(latest))
            # Learning sessions contain old meter endpoints; never resume them after restore.
            for k in ('capacity_sample','capacity_segment','forecast_live','charge_test_session','charge_session','test_session'):restored.pop(k,None)
        elif action=='reset':restored={}
        else:raise ValueError('Neznámá operace AI')
        atomic(directory/('before_'+action+'_'+stamp+'.json'),envelope(current))
        if storage is not None:store_model(storage,restored,source='model_'+action)
        else:atomic(model_path,restored)
        journal.force=True;journal.plan={};journal.key=None
        return str(journal.path if storage is not None else model_path)
