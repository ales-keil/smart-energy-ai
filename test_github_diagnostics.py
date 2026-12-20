"""Public diagnostic report: offline and mocked Git data API regression tests."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_offline
from energie_ai_sim import github_diagnostics as gh
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.journal import Journal, pack
from energie_ai_sim.live import DEFAULT, GRID, CHARGING, TIMES
from energie_ai_sim.storage import Storage
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.planning_history import write_run
from energie_ai_sim.runtime_audit import append_log

TOKEN='github_pat_'+'x'*36
SECRET='private.local/secret-user-password'
NOW=1800000000

class MockGit:
    def __init__(self,existing=False,fail=False):
        self.existing,self.fail=existing,fail
        self.calls=[]
    def __call__(self,token,method,path,body=None,missing=False):
        assert token==TOKEN
        self.calls.append((method,path,body))
        if path=='/git/ref/heads/diagnostics':
            return {'object':{'sha':'a'*40}} if self.existing else None
        if path=='/git/commits/'+'a'*40:
            return {'tree':{'sha':'b'*40}}
        if path=='/git/trees':
            return {'sha':format(sum(p=='/git/trees' for _,p,_ in self.calls), '040x')}
        if path=='/git/commits':
            return {'sha':'d'*40}
        if self.fail:
            raise gh.UploadError('GitHub odmítl požadavek.')
        return {'object':{'sha':'d'*40}}

class GitHubDiagnostics(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.j=Journal(self.tmp.name,{'paired':False})
        activate(self.j,DEFAULT,MODES)
        self.raw={
            MAPPED['soc']:{'state':'72','reported':NOW-2,'attributes':{'BMS Voltage':52.1,'friendly_name':SECRET}},
            MAPPED['tomorrow']:{'state':'unknown','attributes':{'2027-01-15T00:00:00+01:00':[0, -120],'token':TOKEN,'unit_of_measurement':'Kč/MWh'}},
            MAPPED['schedule']:{'state':'ok','attributes':{'schedule':[{'start':'2027-01-14T14:30:00+01:00','end':'2027-01-14T15:00:00+01:00','tariff':'NT','id':SECRET}]}},
            SECRET:{'state':TOKEN}
        }
        with self.j.storage.transaction(write=True) as db:
            for t in (NOW-86401,NOW-86400,NOW-1,NOW+1):
                db.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(t,pack({'soc':72,'live_status':'Čekám na '+SECRET,'input_quality':self.raw,'options':{'token':TOKEN}}),None))
            for i,t in enumerate((NOW-86401,NOW-86400,NOW-1,NOW+1)):
                write_run(db,dict(calculation_id=str(i)*32,now=t,mode='SIM',trigger='adaptive',settings={'auto_doplnit':True,'auto_doplnit_minuta':870,'token':TOKEN},inputs=self.raw,options={'url':SECRET},reason='Přepočet odmítnut: '+SECRET,previous_plan={'horizon_end':NOW+600,'windows':[]},result={'horizon_end':NOW+86400,'windows':[{'start':NOW,'end':NOW+600,'mode':'charge','power':2}]}))
        for t in (NOW-86401,NOW-86400,NOW-1,NOW+1):
            append_log(self.j.folder,'runtime.jsonl',dict(ts=t,event='controller_cycle',level='INFO',mode='SIM',token=TOKEN,error=SECRET))
    def test_exact_rolling_window_and_sanitized_sources(self):
        files,partial,counts=gh.report(self.j.folder,NOW,{'settings':{'auto_doplnit':True,'auto_doplnit_minuta':870},'inputs':self.raw})
        self.assertFalse(partial,counts)
        self.assertEqual([counts[k]['records'] for k in ('plan-runs','samples','logs')],[2,2,2])
        all_text=''.join(files.values())
        self.assertNotIn(TOKEN,all_text);self.assertNotIn(SECRET,all_text)
        self.assertNotIn(MAPPED['tomorrow'],all_text)
        runs=[json.loads(line) for line in files['plan-runs-001.jsonl'].splitlines()]
        self.assertEqual(runs[0]['audit']['settings']['auto_doplnit_minuta'],870)
        self.assertEqual(runs[0]['audit']['inputs']['tomorrow']['attributes']['2027-01-15T00:00:00+01:00'],[0,-120])
        self.assertEqual(runs[0]['stored_result']['windows'][0]['power'],2)
        self.assertEqual(runs[0]['previous_plan']['horizon_end'],NOW+600)
        self.assertEqual(runs[0]['reason'],'Přepočet odmítnut')
        self.assertEqual(json.loads(files['current.json'])['inputs']['soc']['state'],72)
        self.assertEqual(json.loads(files['report.json'])['seconds'],86400)
    def test_initial_and_subsequent_atomic_commit(self):
        first=MockGit()
        res=gh.upload(self.j.folder,TOKEN,NOW,transport=first)
        self.assertTrue(res['ok'])
        self.assertFalse(res['partial'])
        self.assertEqual(first.calls[-1][2]['ref'],'refs/heads/diagnostics')
        self.assertEqual(first.calls[-2][2]['parents'],[])
        self.assertTrue(res['url'].endswith('/'+res['report']))
        self.assertEqual(gh.load_token(self.j.folder),TOKEN)
        self.assertEqual(gh.token_path(self.j.folder).stat().st_mode & 0o777,0o600)
        second=MockGit(existing=True)
        res=gh.upload(self.j.folder,'',NOW,transport=second)
        self.assertEqual(second.calls[-1],('PATCH','/git/refs/heads/diagnostics',{'sha':'d'*40,'force':False}))
        self.assertEqual(second.calls[-3][2]['base_tree'],'b'*40)
        self.assertEqual(second.calls[-2][2]['parents'],['a'*40])
        self.assertNotIn(TOKEN,str(second.calls))
    def test_failure_does_not_save_token_and_invalid_token(self):
        with self.assertRaises(gh.UploadError):
            gh.upload(self.j.folder,TOKEN,NOW,transport=MockGit(fail=True))
        self.assertFalse(gh.token_path(self.j.folder).exists())
        with self.assertRaises(gh.UploadError):
            gh.upload(self.j.folder,'not-a-token',NOW,transport=MockGit())
    def test_chunk_and_missing_database(self):
        files={}
        with patch.object(gh,'PART_BYTES',100):
            p=gh.Parts('x',files)
            for i in range(10):
                p.add({'soc':'1'*60}, NOW-i)
            p.add({'soc':'1'*120}, NOW-10)
            summary=p.summary()
            self.assertFalse(summary['partial'])
            self.assertEqual(summary['records'],11)
            self.assertEqual(summary['parts'],11)
            self.assertGreater(len(files['x-011.jsonl'].encode()),100)
            for part in summary['files']:
                data=files[part['name']].encode()
                self.assertEqual(part['sha256'],hashlib.sha256(data).hexdigest())
                self.assertEqual(part['bytes'],len(data))
        with tempfile.TemporaryDirectory() as d:
            _,partial,counts=gh.report(Path(d),NOW)
            self.assertTrue(partial)
            self.assertTrue(counts['samples']['partial'])
    def test_full_export_beyond_old_log_and_byte_limits(self):
        # The previous 10k log scan, 12k rows, and 2 MB caps all lost evidence.
        count=12500
        record=dict(ts=NOW,event='controller_cycle',level='DEBUG',mode='LIVE',
                    action={'owners':['battery_ai'],'values':{GRID:'on',CHARGING[0]:'Grid'},
                            'target':91,'kw':3.5,'kind':'charge','end':NOW+600},
                    status='Příprava nabíjení – '+SECRET,token=TOKEN)
        sample=dict(soc=61,grid=3.1,battery=-2.9,live_status='Příprava nabíjení – '+SECRET,
                    input_quality=self.raw,live_owners=['battery_ai'],live_plan_id='a'*64)
        with self.j.storage.transaction(write=True) as db:
            digest=Storage.put(db,record)
            db.executemany('INSERT INTO runtime_events(ts,stream,level,event,payload_hash) VALUES(?,?,?,?,?)',
                           ((NOW-20-i,'live_events.jsonl','DEBUG','controller_cycle',digest) for i in range(count)))
            packed=pack(sample)
            db.executemany('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',
                           ((NOW-20-i,packed,None) for i in range(count)))
            # Several large plan rows exceed the previous stream cap even without 12k runs.
            windows=[dict(start=NOW+i*900,end=NOW+(i+1)*900,mode='charge',power=3.5,
                          start_soc=60,end_soc=70,price=6.1,sell_price=7.8) for i in range(200)]
            for i in range(90):
                write_run(db,dict(calculation_id=format(i+100,'032x'),now=NOW-30-i,mode='LIVE',
                                  trigger='adaptive',inputs=self.raw,previous_plan={'windows':windows},
                                  result={'windows':windows}))
        files,partial,counts=gh.report(self.j.folder,NOW)
        self.assertFalse(partial,counts)
        self.assertEqual(counts['logs']['records'],count+2)
        self.assertEqual(counts['samples']['records'],count+2)
        self.assertEqual(counts['plan-runs']['records'],92)
        for name in ('logs','samples','plan-runs'):
            stream=counts[name]
            self.assertGreater(stream['bytes'],2_000_000)
            self.assertEqual(stream['source_records'],stream['records'])
            self.assertEqual(stream['first_ts'],NOW-86400)
            self.assertEqual(stream['last_ts'],NOW-1)
            self.assertEqual(sum(f['records'] for f in stream['files']),stream['records'])
            self.assertEqual(sum(f['bytes'] for f in stream['files']),stream['bytes'])
            for f in stream['files']:
                data=files[f['name']]
                self.assertEqual(hashlib.sha256(data.encode()).hexdigest(),f['sha256'])
                self.assertNotIn(TOKEN,data)
                self.assertNotIn(SECRET,data)
        log=json.loads(files['logs-001.jsonl'].splitlines()[1])
        self.assertEqual(log['record']['action']['values'],{'grid_charging':'on','program_1_charging':'Grid'})

    def test_partial_corrupt_rows_do_not_stop_export(self):
        with self.j.storage.transaction(write=True) as db:
            db.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(NOW,b'broken',None))
        files,partial,counts=gh.report(self.j.folder,NOW)
        self.assertTrue(partial)
        self.assertEqual(counts['samples']['records'],2)
        self.assertEqual(counts['samples']['source_records'],3)
        self.assertEqual(counts['samples']['issues'],{'unreadable_record':1})
        self.assertFalse(counts['logs']['partial'])
        self.assertNotIn('broken',''.join(files.values()))
        # Legacy undated data is private, not guessed into the 24h window.
        with (self.j.folder/'runtime.jsonl').open('w') as f:
            f.write(json.dumps({'event':'unknown','text':TOKEN})+'\n')
            f.write(json.dumps({'event':'controller_cycle','ts':NOW,'mode':'STOP'})+'\n')
        files,partial,counts=gh.report(self.j.folder,NOW)
        self.assertTrue(partial)
        self.assertEqual(counts['logs']['records'],3)
        self.assertEqual(counts['logs']['issues'],{'unknown_time':1})
        self.assertNotIn(TOKEN,''.join(files.values()))

    def test_register_evidence_and_current_sanitization(self):
        cmd='a'*64
        with self.j.storage.transaction(write=True) as db:
            write_run(db,dict(calculation_id='c'*32,now=NOW,mode='LIVE',trigger='adaptive',
                              variants=[dict(variant=SECRET,status='evaluated',reason='Čekám na '+TOKEN,kw=2)]))
        append_log(self.j.folder,'live_events.jsonl',dict(ts=NOW,event='command',level='INFO',
                  version='1.4.4',entity=GRID,value='on',previous='off',command_id=cmd,token=TOKEN))
        append_log(self.j.folder,'live_events.jsonl',dict(ts=NOW,event='confirmed',level='INFO',
                  entity=GRID,value='on',command_id=cmd,latency_s=.1))
        append_log(self.j.folder,'live_events.jsonl',dict(ts=NOW,event='native_snapshot',level='INFO',
                  snapshot={GRID:'off',TIMES[0]:'02:00:00',SECRET:TOKEN},
                  action={'values':{GRID:'on'},'owners':['battery_ai']}))
        files,partial,_=gh.report(self.j.folder,NOW,dict(mode='STOP',selected_mode='LIVE',restart_pending=True,
                    physical={GRID:{'state':'on'},SECRET:{'state':TOKEN}},
                    action={'values':{GRID:'on',SECRET:TOKEN}}))
        self.assertFalse(partial)
        text=''.join(files.values())
        for private in (SECRET,TOKEN,GRID,TIMES[0]):
            self.assertNotIn(private,text)
        logs=[json.loads(line) for line in files['logs-001.jsonl'].splitlines()]
        by_event={r['event']:r['record'] for r in logs}
        self.assertEqual(by_event['command']['entity'],'grid_charging')
        self.assertEqual(by_event['command']['previous'],'off')
        self.assertEqual(by_event['command']['command_id'],by_event['confirmed']['command_id'])
        self.assertEqual(by_event['native_snapshot']['snapshot'],{'grid_charging':'off','program_1_time':'02:00:00'})
        run=json.loads(files['plan-runs-001.jsonl'].splitlines()[0])
        self.assertEqual(run['stored_variants'][0]['result']['kw'],2)
        self.assertEqual(run['stored_variants'][0]['ordinal'],0)
        current=json.loads(files['current.json'])
        self.assertTrue(current['restart_pending'])
        self.assertEqual(current['physical']['grid_charging']['state'],'on')

    def test_tree_batches_publish_once_and_preserve_parent(self):
        git=MockGit(existing=True)
        with patch.object(gh,'TREE_BYTES',800):
            res=gh.upload(self.j.folder,TOKEN,NOW,transport=git)
        trees=[body for method,path,body in git.calls if path=='/git/trees']
        self.assertGreater(len(trees),1)
        self.assertEqual(trees[0]['base_tree'],'b'*40)
        for i,body in enumerate(trees[1:],1):
            self.assertEqual(body['base_tree'],format(i,'040x'))
        self.assertEqual(sum(path=='/git/commits' for _,path,_ in git.calls),1)
        self.assertEqual(git.calls[-2][2]['tree'],format(len(trees),'040x'))
        self.assertEqual(res['streams']['logs']['records'],2)
        files=[entry for body in trees for entry in body['tree']]
        self.assertEqual(len(files),len({entry['path'] for entry in files}))
        self.assertEqual(res['bytes'],sum(len(entry['content'].encode()) for entry in files))
        self.assertFalse(list(self.j.folder.glob('.public-report-*')))
        broken=MockGit(existing=True)
        def fail_second(token, method, path, body=None, missing=False):
            if path=='/git/trees' and any(p==path for _,p,_ in broken.calls):
                raise gh.UploadError('Mock failure')
            return broken(token,method,path,body,missing)
        with patch.object(gh,'TREE_BYTES',800),self.assertRaises(gh.UploadError):
            gh.upload(self.j.folder,TOKEN,NOW,transport=fail_second)
        self.assertFalse(any(m=='PATCH' or p=='/git/commits' for m,p,_ in broken.calls))
        self.assertFalse(list(self.j.folder.glob('.public-report-*')))

    def test_ui_and_endpoint_isolated_before_audit(self):
        base=Path(__file__).parent/'custom_components'/'energie_ai_sim'
        ui=(base/'frontend/panel.js').read_text()
        api=(base/'__init__.py').read_text()
        self.assertIn('Odeslat na GitHub (24 hodin)',ui)
        self.assertIn('type="password"',ui)
        self.assertIn("confirm:'public_24h'",ui)
        self.assertLess(api.index("body.get('command')=='github_diagnostics_send'"),api.index("command=cmd,request=body"))
        self.assertIn("if not request['hass_user'].is_admin",api)

    def test_public_daily_status_has_no_private_detail(self):
        status=dict(mode='SIM',plan_id='a'*64,reason='wait_prices',detail=SECRET+TOKEN,
                    protected_interval=dict(start=NOW,end=NOW+600),next_at=NOW+300,
                    last_success=NOW-100,extension_pending_day='2027-01-15')
        files,_,_=gh.report(self.j.folder,NOW,dict(daily_status=status))
        status.pop('detail')
        self.assertEqual(json.loads(files['current.json'])['daily_status'],status)
        self.assertNotIn(TOKEN,''.join(files.values()))
        self.assertNotIn(SECRET,''.join(files.values()))
