"""Public diagnostic report: offline and mocked Git data API regression tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_offline
from energie_ai_sim import github_diagnostics as gh
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.journal import Journal, pack
from energie_ai_sim.live import DEFAULT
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
            return {'sha':'c'*40}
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
        with patch.object(gh,'PART_BYTES',100),patch.object(gh,'STREAM_BYTES',250):
            p=gh.Parts('x',files)
            self.assertTrue(p.add({'soc':'1'*60}))
            self.assertTrue(p.add({'soc':'1'*60}))
            self.assertTrue(p.add({'soc':'1'*60}))
            self.assertFalse(p.add({'soc':'1'*60}))
            self.assertTrue(p.summary()['partial'])
            self.assertTrue(all(len(v.encode())<=100 for v in files.values()))
        with tempfile.TemporaryDirectory() as d:
            _,partial,counts=gh.report(Path(d),NOW)
            self.assertTrue(partial)
            self.assertTrue(counts['samples']['partial'])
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
