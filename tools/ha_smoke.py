"""Real HA container acceptance without any physical devices or network access.

Seed a config entry to exercise HA's loader/setup and direct schema 1 -> current
upgrade. This is not a Marketplace UI/download or physical-device test.
"""
import json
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

def wait_ready(config,previous):
    db=config/'energie_ai_sim_data/comparison.sqlite'
    deadline=time.monotonic()+240
    while time.monotonic()<deadline:
        running=run('docker','inspect','--format','{{.State.Running}}',NAME,capture_output=True).stdout.strip()
        if running!='true':raise RuntimeError('Home Assistant container exited before confirmed startup')
        if db.exists():
            records=[]
            try:
                with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=1) as conn:
                    for codec,data,key in conn.execute("SELECT p.codec,p.data,e.import_key FROM runtime_events e JOIN payloads p ON p.digest=e.payload_hash WHERE e.stream='runtime.jsonl' ORDER BY e.seq"):
                        value=json.loads(zlib.decompress(data) if codec=='zlib' else data)
                        records.append(value['record'] if key is not None else value)
            except sqlite3.Error:pass
            starts=[x for x in records if x.get('event')=='startup_complete']
            if len(starts)>previous:
                last=starts[-1];boot_id=last['boot_id']
                stages={x['stage']:x['status'] for x in records if x.get('boot_id')==boot_id and x.get('event')=='startup_stage'}
                assert any(x.get('stage')=='API a statické soubory' and x.get('status')=='OK' for x in records)
                for name in ('Datový žurnál','Řadič','Frontend','Platformy entit','Serializace API po načtení platforem'):
                    assert stages.get(name)=='OK',(name,stages)
                assert last['version']==VERSION and last['mode']=='SIM',last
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
                print('HA',sys.argv[1],'startup',boot_id,'entities',len(entities),'stages',stages,flush=True)
                return
        time.sleep(2)
    raise RuntimeError('No confirmed startup_complete within 240 s')

def main(config):
    shutil.copytree(ROOT/'custom_components'/DOMAIN,config/'custom_components'/DOMAIN)
    (config/'configuration.yaml').write_text('homeassistant:\n  name: CI Energy\n  time_zone: Europe/Prague\nhttp:\nfrontend:\nconfig:\n')
    entry=dict(entry_id=ENTRY,version=2,minor_version=1,domain=DOMAIN,title='Smart Energy AI',
               data={},options={'paired':False,'entities':{}},source='user',unique_id=DOMAIN,
               disabled_by=None,pref_disable_new_entities=False,pref_disable_polling=False,
               subentries=[],discovery_keys={},created_at='2026-01-01T00:00:00+00:00',modified_at='2026-01-01T00:00:00+00:00')
    storage=config/'.storage/core.config_entries'
    write(storage,dict(version=1,minor_version=5,key='core.config_entries',data={'entries':[entry]}))
    boot(config);wait_ready(config,0);stop()
    # Direct upgrade from supported schema 1 / SQLite schema 0; preserve an own history row.
    saved=read(storage);entry=saved['data']['entries'][0]
    entry['version']=1;entry['minor_version']=1;entry['options']['min_soc']=33;write(storage,saved)
    db=config/'energie_ai_sim_data/comparison.sqlite'
    with sqlite3.connect(db) as c:
        c.execute('PRAGMA user_version=0')
        c.execute("INSERT OR REPLACE INTO monitor(key,value) VALUES('ci_upgrade_marker','preserve')")
    boot(config);wait_ready(config,1);stop()
    entry=read(storage)['data']['entries'][0]
    assert entry['version']==2 and entry['options']['min_soc']==33,entry
    with sqlite3.connect(db) as c:
        assert c.execute('PRAGMA user_version').fetchone()==(1,)
        assert c.execute("SELECT value FROM monitor WHERE key='ci_upgrade_marker'").fetchone()==('preserve',)
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
    print('PASS: real HA clean config-entry setup, restart and direct schema upgrade; no physical devices',flush=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='energy-ha-') as tmp:
        try:main(Path(tmp))
        except BaseException:
            subprocess.run(['docker','logs',NAME],check=False)
            raise
        finally:subprocess.run(['docker','rm','-f',NAME],check=False)
