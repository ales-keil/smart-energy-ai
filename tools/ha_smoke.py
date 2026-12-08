"""Real HA container acceptance without any physical devices or network access.

Seed a config entry to exercise HA's loader/setup and direct schema 1 -> current
upgrade. This is not a Marketplace UI/download or physical-device test.
"""
from contextlib import closing
import hashlib
import json
import zipfile
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zlib

ROOT=Path(__file__).resolve().parents[1]
DOMAIN='energie_ai_sim'
VERSION=json.loads((ROOT/'custom_components'/DOMAIN/'manifest.json').read_text())['version']
ENTRY='0123456789abcdef0123456789abcdef'
NAME='energie-ai-core-smoke'
IMAGE='ghcr.io/home-assistant/home-assistant:'+sys.argv[1]

def run(*args,**kw):
    return subprocess.run(args,check=True,text=True,**kw)

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj),encoding='utf-8')

def boot(config):
    run('docker','run','-d','--name',NAME,'--network','none','-v',str(config)+':/config',IMAGE)

def stop():
    run('docker','stop','-t','30',NAME)
    run('docker','rm',NAME)

def wait_ready(config,previous,version=VERSION,legacy=False):
    db=config/'energie_ai_sim_data/comparison.sqlite'
    deadline=time.monotonic()+240
    while time.monotonic()<deadline:
        running=run('docker','inspect','--format','{{.State.Running}}',NAME,capture_output=True).stdout.strip()
        if running!='true':raise RuntimeError('Home Assistant container exited before confirmed startup')
        if db.exists() or legacy:
            records=[]
            try:
                if legacy:
                    for path in sorted(db.parent.glob('runtime.jsonl*'),key=lambda p:int(p.name.rsplit('.',1)[-1]) if p.name.rsplit('.',1)[-1].isdigit() else float('inf')):
                        if path.is_file():records.extend(json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip())
                else:
                    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as conn:
                        for codec,data,key in conn.execute("SELECT p.codec,p.data,e.import_key FROM runtime_events e JOIN payloads p ON p.digest=e.payload_hash WHERE e.stream='runtime.jsonl' ORDER BY e.seq"):
                            value=json.loads(zlib.decompress(data) if codec=='zlib' else data)
                            records.append(value['record'] if key is not None else value)
            except (sqlite3.Error,FileNotFoundError,json.JSONDecodeError):pass
            starts=[x for x in records if x.get('event')=='startup_complete' and x.get('version')==version]
            if len(starts)>previous:
                last=starts[-1];boot_id=last['boot_id']
                stages={x['stage']:x['status'] for x in records if x.get('boot_id')==boot_id and x.get('event')=='startup_stage'}
                assert any(x.get('stage')=='API a statické soubory' and x.get('status')=='OK' for x in records)
                for name in ('Datový žurnál','Řadič','Frontend','Platformy entit','Serializace API po načtení platforem'):
                    assert stages.get(name)=='OK',(name,stages)
                if not legacy:assert stages.get('SQLite revize')=='OK',stages
                assert last['version']==version and last['mode']=='SIM' and not last.get('recovery_pending'),last
                assert any(x.get('event')=='self_check_complete' and x.get('boot_id')==boot_id for x in records)
                assert not any(x.get('event')=='startup_error' and x.get('boot_id')==boot_id for x in records)
                registry=config/'.storage/core.entity_registry'
                # Registry persistence is delayed by HA; allow its normal save interval.
                for _ in range(40):
                    if registry.exists():
                        entities=[e for e in read(registry)['data']['entities'] if e.get('platform')==DOMAIN]
                        domains={e['entity_id'].split('.')[0] for e in entities}
                        if {'sensor','button','number','select','switch','datetime'}<=domains:break
                    time.sleep(1)
                else:raise AssertionError('Missing actual HA entity platforms')
                print('HA',sys.argv[1],'integration',version,'startup',boot_id,'entities',len(entities),'stages',stages,flush=True)
                return boot_id
        time.sleep(2)
    raise RuntimeError('No confirmed startup_complete within 240 s')

def seed(config,source,options=None):
    config.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source,config/'custom_components'/DOMAIN)
    (config/'configuration.yaml').write_text('homeassistant:\n  name: CI Energy\n  time_zone: Europe/Prague\nhttp:\nfrontend:\nconfig:\n')
    entry=dict(entry_id=ENTRY,version=2,minor_version=1,domain=DOMAIN,title='Smart Energy AI',
               data={},options=options or {'paired':False,'entities':{}},source='user',unique_id=DOMAIN,
               disabled_by=None,pref_disable_new_entities=False,pref_disable_polling=False,
               subentries=[],discovery_keys={},created_at='2026-01-01T00:00:00+00:00',modified_at='2026-01-01T00:00:00+00:00')
    storage=config/'.storage/core.config_entries'
    write(storage,dict(version=1,minor_version=5,key='core.config_entries',data={'entries':[entry]}))
    return storage

def migration(conn):
    rows=dict(conn.execute("SELECT name,manifest_hash FROM migration_state WHERE name IN ('own-1.3.0','runtime-storage-131')"))
    assert set(rows)=={'own-1.3.0','runtime-storage-131'} and len(set(rows.values()))==1,rows
    digest=rows['own-1.3.0']
    manifest=payload(conn,digest)
    assert manifest['activation']=='active'
    return digest,manifest

def payload(conn,digest):
    codec,size,packed,data=conn.execute('SELECT codec,raw_size,packed_size,data FROM payloads WHERE digest=?',(digest,)).fetchone()
    raw=zlib.decompress(data) if codec=='zlib' else data
    assert codec in ('zlib','json') and len(raw)==size and len(data)==packed
    assert hashlib.sha256(raw).hexdigest()==digest
    return json.loads(raw)

def main(config):
    storage=seed(config,ROOT/'custom_components'/DOMAIN)
    boot(config);first=wait_ready(config,0);stop()
    with closing(sqlite3.connect(config/'energie_ai_sim_data/comparison.sqlite')) as c:
        _,m=migration(c)
        assert m['fresh'] is True and m['backup'] is None,m
    # Direct upgrade from supported schema 1 / SQLite schema 0; preserve an own history row.
    saved=read(storage);entry=saved['data']['entries'][0]
    entry['version']=1;entry['minor_version']=1;entry['options']['min_soc']=33;write(storage,saved)
    db=config/'energie_ai_sim_data/comparison.sqlite'
    with closing(sqlite3.connect(db)) as c,c:
        c.execute('PRAGMA user_version=0')
        c.execute("INSERT OR REPLACE INTO monitor(key,value) VALUES('ci_upgrade_marker','preserve')")
    boot(config);second=wait_ready(config,1);stop()
    assert first!=second
    entry=read(storage)['data']['entries'][0]
    assert entry['version']==2 and entry['options']['min_soc']==33,entry
    with closing(sqlite3.connect(db)) as c,c:
        assert c.execute('PRAGMA user_version').fetchone()==(1,)
        assert c.execute("SELECT value FROM monitor WHERE key='ci_upgrade_marker'").fetchone()==('preserve',)
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
    print('PASS: real HA clean config-entry setup, restart and direct schema upgrade; no physical devices',flush=True)

def direct_release_upgrade(config,source):
    assert read(source/'manifest.json')['version']=='1.3.0'
    storage=seed(config,source,{'paired':False,'entities':{'soc':'sensor.ci_missing_soc'}})
    boot(config);old_boot=wait_ready(config,0,'1.3.0',legacy=True);stop()
    folder=config/'energie_ai_sim_data';db=folder/'comparison.sqlite';mark='ci_130_direct_upgrade'
    live=read(folder/'live_state.json')
    assert live['mode']=='SIM' and not live.get('snapshot') and not live.get('pending'),live
    live['settings']=dict(live.get('settings') or {},min_soc=33)
    write(folder/'live_state.json',live)
    model_path=folder/'learned_model.json'
    model=read(model_path) if model_path.exists() else {}
    model[mark]={'capacity_kwh':48}
    write(model_path,model)
    model_bytes=model_path.read_bytes();live_bytes=(folder/'live_state.json').read_bytes()
    log_path=folder/'runtime.jsonl'
    with log_path.open('a',encoding='utf-8') as out:
        out.write(json.dumps({'ts':1,'event':mark,'level':'INFO','version':'1.3.0'})+'\n')
    log_bytes=log_path.read_bytes()
    with (folder/'live_events.jsonl').open('a',encoding='utf-8') as out:
        out.write(json.dumps({'ts':2,'event':mark+'_live','level':'INFO','version':'1.3.0'})+'\n')
    packed=zlib.compress(json.dumps({mark:True}).encode())
    with closing(sqlite3.connect(db)) as c,c:
        assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='storage_schema'").fetchone()
        c.execute('INSERT INTO monitor(key,value) VALUES(?,?)',(mark,json.dumps({'preserve':True})))
        c.execute('INSERT INTO snapshots(id,ts,data) VALUES(?,?,?)',(mark,1,packed))
    entry_before=read(storage)['data']['entries'][0]
    target=config/'custom_components'/DOMAIN
    shutil.rmtree(target)
    shutil.copytree(ROOT/'custom_components'/DOMAIN,target)
    boot(config);first=wait_ready(config,0);stop()
    assert first!=old_boot
    def verify():
        with closing(sqlite3.connect(db)) as c:
            assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
            assert not c.execute('PRAGMA foreign_key_check').fetchone()
            digest,m=migration(c)
            assert m['fresh'] is False and m['model_imported'] is True and m['backup'],m
            assert c.execute('SELECT value FROM monitor WHERE key=?',(mark,)).fetchone()==(json.dumps({'preserve':True}),)
            assert c.execute('SELECT data FROM snapshots WHERE id=?',(mark,)).fetchone()==(packed,)
            revision,config_hash=c.execute('SELECT r.id,r.payload_hash FROM config_revisions r JOIN config_current cur ON r.id=cur.revision_id').fetchone()
            current=payload(c,config_hash)
            assert current['battery']['setting:min_soc']==33,current['battery']
            assert current['mapping']['options']['entities']['soc']=='sensor.ci_missing_soc'
            imported=c.execute("SELECT payload_hash FROM model_revisions WHERE source='own-1.3.0'").fetchall()
            assert len(imported)==1 and payload(c,imported[0][0])[mark]=={'capacity_kwh':48}
            for event in (mark,mark+'_live'):
                rows=c.execute('SELECT payload_hash,import_key FROM runtime_events WHERE event=?',(event,)).fetchall()
                assert len(rows)==1 and rows[0][1] and payload(c,rows[0][0])['record']['event']==event,(event,rows)
            assert c.execute('SELECT count(*) FROM runtime_events WHERE import_key IS NOT NULL').fetchone()[0]==m['events']
        archive=folder/'backup'/m['backup']
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            archived=json.loads(z.read('manifest.json'))
            assert archived['kind']=='own-1.3.0'
            for name,info in archived['files'].items():
                data=z.read(name)
                assert len(data)==info['size'] and hashlib.sha256(data).hexdigest()==info['sha256'],name
            assert z.read('learned_model.json')==model_bytes
            assert z.read('live_state.json')==live_bytes
            assert z.read('runtime.jsonl').startswith(log_bytes)
        assert sorted(p.name for p in (folder/'backup').glob('before_storage_131_*.zip'))==[m['backup']]
        entry=read(storage)['data']['entries'][0]
        assert entry['entry_id']==entry_before['entry_id'] and entry['unique_id']==entry_before['unique_id']
        assert entry['options']['entities']['soc']=='sensor.ci_missing_soc'
        current_live=read(folder/'live_state.json')
        assert current_live['mode']=='SIM' and not current_live.get('snapshot') and not current_live.get('pending')
        return digest,revision,m['backup'],m['events']
    before=verify()
    boot(config);second=wait_ready(config,1);stop()
    assert first!=second and before==verify()
    print('PASS: actual release 1.3.0 ->',VERSION,'direct own-data conversion, verified backup, history/model/mapping preserved, no duplicate import after restart',before,flush=True)

if __name__=='__main__':
    source=Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory(prefix='energy-ha-') as tmp:
        try:
            main(Path(tmp)/'clean')
            direct_release_upgrade(Path(tmp)/'release',source)
        except BaseException:
            subprocess.run(['docker','logs',NAME],check=False)
            raise
        finally:subprocess.run(['docker','rm','-f',NAME],check=False)
