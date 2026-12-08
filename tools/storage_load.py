"""Synthetic bounded load acceptance. No HA/device or private input data."""
import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_live_110 import DEFAULT,MODE_DEFAULT
from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate,encode_config,store_model,load_model
from energie_ai_sim.planning_history import write_run
from energie_ai_sim.storage import Storage
from energie_ai_sim.storage_report import report
from energie_ai_sim.diagnostic_logs import search,export_logs
from energie_ai_sim import data_backup

EVENTS=32000
MODELS=64
RUNS=1000
WRITES=50
NOW=1800000000

def main(folder):
    metrics={}
    rng=random.Random(139)
    j=Journal(folder,{'paired':False})
    settings,modes,revision=activate(j,DEFAULT,MODE_DEFAULT)
    def timed(name,fn):
        t=time.perf_counter()
        result=fn()
        metrics[name+'_seconds']=round(time.perf_counter()-t,3)
        return result

    def seed():
        nonlocal revision,settings
        for i in range(MODELS):
            settings=dict(DEFAULT,min_soc=20+i%30)
            config=encode_config(settings,modes,j.options)
            revision=j.revisions.save(config,expected=revision,source='synthetic_load')
            j.config_revision=revision;j.config_cache=config
            store_model(j.storage,{'synthetic_profile':rng.randbytes(16384).hex(),'sequence':i})
        model=load_model(j.storage)
        with j.storage.transaction(write=True) as db:
            for i in range(EVENTS):
                ts=NOW-EVENTS+i
                rec={'ts':ts,'event':'needle' if i==EVENTS-1 else 'synthetic_tick',
                     'level':'ERROR' if i==EVENTS-1 else 'DEBUG','data':rng.randbytes(2048).hex()}
                digest=Storage.put(db,rec)
                db.execute('INSERT INTO runtime_events(ts,stream,level,event,payload_hash) VALUES(?,?,?,?,?)',
                           (ts,'runtime.jsonl',rec['level'],rec['event'],digest))
            for i in range(RUNS):
                write_run(db,dict(calculation_id='load-'+str(i),now=NOW-RUNS+i,mode='SIM',
                    trigger='synthetic_load',config_revision=revision,model=model,
                    inputs={'soc':40+i%20,'price':i},status='rejected',reason='synthetic',
                    variants=[{'variant':'synthetic','accepted':False,'reason':'not a physical plan'}]))
    timed('seed',seed)
    before=timed('stats',j.storage.stats)
    metrics['before']=before
    assert before['counts']['runtime_events']==EVENTS
    assert before['counts']['model_revisions']==MODELS
    assert before['counts']['plan_runs']==RUNS
    assert before['raw_bytes']>120*1024**2
    assert before['db_bytes']>64*1024**2
    assert timed('integrity',lambda:j.storage.check(full=True))
    status=timed('report',lambda:report(j.folder,NOW,storage=j.storage))
    assert status['available'] and not status['issues'] and status['counts']['runtime_events']==EVENTS
    metrics['report_bytes']={k:status[k] for k in ('total_bytes','raw_bytes','packed_bytes','model_raw_bytes','model_packed_bytes')}
    hit=timed('filtered_search',lambda:search(j.folder,'Vše','ERROR',query='needle',now=NOW))
    assert not hit['partial'] and [x['event'] for x in hit['rows']]==['needle']
    scan=timed('bounded_search',lambda:search(j.folder,'Vše',query='no-such-event-value',now=NOW))
    assert scan['scan_incomplete'] and scan['scanned']<=10000 and not scan['rows']
    metrics['search_scanned']=scan['scanned']
    out=timed('log_export',lambda:export_logs(j.folder,'Vše',NOW))
    assert out['records']==EVENTS and not out['partial']
    metrics['log_zip_bytes']=Path(out['path']).stat().st_size
    with zipfile.ZipFile(out['path']) as z:
        for name,meta in out['files'].items():
            h=hashlib.sha256();n=0
            with z.open(name) as src:
                for chunk in iter(lambda:src.read(1024*1024),b''):
                    h.update(chunk);n+=len(chunk)
            assert h.hexdigest()==meta['sha256'] and n==meta['bytes']
    inserted=[]
    original=data_backup.check_space
    def write_more():
        for i in range(WRITES):
            inserted.append(j.storage.append_event('runtime.jsonl',{'ts':NOW+i,'event':'concurrent_writer','i':i}))
    with ThreadPoolExecutor(max_workers=1) as pool:
        def probe(path,required=0):
            if not inserted:
                assert not j.lock.locked()
                timed('concurrent_writer',lambda:pool.submit(write_more).result(timeout=30))
            return original(path,required)
        with patch.object(data_backup,'check_space',side_effect=probe):
            archive=timed('online_backup',lambda:data_backup.backup(j,settings,modes))
    assert len(inserted)==WRITES
    metrics['backup_zip_bytes']=Path(archive['path']).stat().st_size
    stage=j.folder/'verified'
    manifest=timed('extract_validate',lambda:data_backup.extract(Path(archive['path']),stage))
    assert manifest['config_revision']==revision
    snap=Storage(stage/'comparison.sqlite',min_free=0)
    assert snap.stats()['counts']==before['counts']
    assert load_model(snap)==load_model(j.storage)
    assert snap.check(full=True)
    after=j.storage.stats()
    assert after['counts']['runtime_events']==EVENTS+WRITES
    assert after['counts']['config_revisions']==before['counts']['config_revisions']
    assert after['counts']['model_revisions']==MODELS
    assert after['counts']['plan_runs']==RUNS
    reopened=Journal(folder,j.options)
    _,_,again=timed('restart',lambda:activate(reopened,DEFAULT,MODE_DEFAULT))
    assert again==revision
    assert reopened.storage.stats()['counts']==after['counts']
    assert reopened.storage.check(full=True)
    metrics['after']=after
    metrics['workload']={'events':EVENTS,'model_revisions':MODELS,'plan_runs':RUNS,'concurrent_writes':WRITES}
    print('SEA_LOAD_RESULT '+json.dumps(metrics,sort_keys=True),flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='sea-load-') as tmp:
        main(Path(tmp))
