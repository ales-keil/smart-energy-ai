"""Block 05. Isolated HA gateway, real private storage and public export projection."""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

import test_zappi_transitions as car
import test_grid_control as grid
import test_github_diagnostics as gh_test
from energie_ai_sim import decision_evidence as ev, github_diagnostics as gh
from energie_ai_sim.diagnostic_logs import search, export_logs
from energie_ai_sim.runtime_audit import RuntimeAudit, append_log, persistent
from energie_ai_sim.live import GRID_AMPS, MAX_AMPS, ZAPPI
from energie_ai_sim.automation_modes.common import CAR


def report(folder, t):
    files,_,_=gh.report(folder,t)
    return [json.loads(line) for name,data in files.items() if name.startswith('logs-')
            for line in data.splitlines()]


class ChargerEvidence(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=car.ZappiTransitions.asyncSetUp
    setmode=car.ZappiTransitions.setmode
    arm=car.ZappiTransitions.arm
    tick=car.ZappiTransitions.tick
    until=car.ZappiTransitions.until
    confirm=car.ZappiTransitions.confirm
    request=car.ZappiTransitions.request
    calls=car.ZappiTransitions.calls
    events=car.ZappiTransitions.events

    async def test_real_request_stop_and_confirmations_survive_public_export(self):
        await self.confirm(45)
        self.co.s[CAR]['state']='80'
        await self.until('idle')
        public=report(self.l.folder,self.co.t)
        self.assertNotIn(ZAPPI,json.dumps(public))
        self.assertFalse(any('evidence_error' in row for row in map(json.loads,self.l.event_path.read_text().splitlines())))
        stop,=[r['record'] for r in public if r['event']=='zappi_stop_requested']
        self.assertEqual(stop['reason_code'],'target_reached')
        self.assertEqual(stop['requested_mode'],'Stopped')
        self.assertEqual(stop['actual_mode'],'Fast')
        self.assertTrue(stop['connected'])
        self.assertEqual(stop['ev_soc'],80)
        for mode in ('Fast','Stopped'):
            rows=[r['record'] for r in public if r['record'].get('requested_mode')==mode and r['event'] in ('command','confirmed')]
            command,confirmed=sorted(rows,key=lambda x:x['confirmed'])
            self.assertEqual(command['command_id'],confirmed['command_id'])
            self.assertEqual(confirmed['actual_mode'],mode)
            self.assertEqual(confirmed['timeout_s'],180)
            self.assertEqual(confirmed['owner'],'auto_nt')
            if mode=='Fast':
                self.assertEqual(confirmed['latency_s'],45)
            else:
                self.assertEqual(confirmed['stop_reason_code'],'target_reached')
        first=next(r['record'] for r in public if r['event']=='native_decision' and r['record']['outcome']=='car')
        self.assertTrue(first['choices']['auto_nt']['requested'])
        self.assertEqual(first['measurements']['ev_soc'],30)
        for k in ('phase','version','run_id','plan_id','owners','reason_code'):
            self.assertIn(k,first)

    async def test_mode_confirmed_without_draw_is_not_stop(self):
        await self.confirm(30)
        await self.tick(38)
        public=report(self.l.folder,self.co.t)
        no_flow,=[r['record'] for r in public if r['event']=='zappi_flow_timeout']
        self.assertEqual(no_flow['reason_code'],'ev_draw_unconfirmed')
        self.assertEqual(no_flow['actual_mode'],'Fast')
        self.assertEqual(no_flow['power_w'],0)
        self.assertTrue(no_flow['mode_confirmed'])
        self.assertFalse(no_flow['flow_confirmed'])
        self.assertEqual(no_flow['command_id'],next(r['record']['command_id'] for r in public
                         if r['event']=='command' and r['record'].get('requested_mode')=='Fast'))
        self.assertGreaterEqual(no_flow['elapsed_s'],180)
        self.assertEqual(self.calls(),['Fast'])

    async def test_central_stop_and_restart_have_distinct_codes(self):
        await self.confirm(15)
        await self.l.command({'command':'stop'})
        await self.until('idle')
        stop,=[r['record'] for r in report(self.l.folder,self.co.t) if r['event']=='zappi_stop_requested']
        self.assertEqual(stop['reason_code'],'central_stop')
        self.assertEqual(gh.project({'reason_code':'restart'})['reason_code'],'restart')

    async def test_failed_mobile_delivery_and_persistent_history_after_dismiss(self):
        self.co.journal.options['notify_service']='notify.mobile_app_test'
        self.co.hass.services.has_service=lambda *a:True
        self.co.hass.services.async_call=AsyncMock(side_effect=RuntimeError('token=unsafe_quoted'))
        self.assertFalse(await self.l.notify_phone('HDO','Výpadek soukromé lokality'))
        notices={}
        def post(hass,message,**kw):
            notices[kw['notification_id']]=message
        with patch.dict(sys.modules,{'homeassistant.components':SimpleNamespace(persistent_notification=SimpleNamespace(async_create=post))}):
            await persistent(self.co.hass,'hdo','Výpadek soukromé lokality',title='HDO',notification_id='test',live=self.l)
        notices.clear()
        history=search(self.l.folder,notices=True,query='soukromé',now=self.co.t)
        self.assertEqual(history['matches'],2)
        self.assertEqual({r['notice']['delivered'] for r in history['rows']},{True,False})
        private=json.dumps(history,ensure_ascii=False)
        self.assertNotIn('unsafe_quoted',private)
        self.assertIn('traceback',private)
        public=json.dumps(report(self.l.folder,self.co.t),ensure_ascii=False)
        self.assertNotIn('soukromé',public)
        self.assertIn('RuntimeError',public)
        self.assertNotIn('traceback',public)

    async def test_exception_private_zip_public_mock_upload(self):
        secret='sensitive_mobile_location'
        try:
            raise ValueError(secret+" Authorization: Bearer should_not_leak "+gh_test.TOKEN)
        except ValueError:
            await self.l.event('error',message='Chyba řadiče')
        archive=export_logs(self.l.folder,now=self.co.t)
        with zipfile.ZipFile(archive['path']) as z:
            local=z.read('logs.jsonl').decode()
        for key in ('ValueError',secret,'test_decision_evidence.py','location','traceback','exception_detail'):
            self.assertIn(key,local)
        for key in ('should_not_leak',gh_test.TOKEN):
            self.assertNotIn(key,local)
        api=gh_test.MockGit()
        result=gh.upload(self.l.folder,gh_test.TOKEN,self.co.t,transport=api)
        self.assertTrue(result['ok'])
        body=json.dumps(api.calls)
        self.assertIn('ValueError',body)
        self.assertIn('unexpected_error',body)
        for key in (secret,'test_decision_evidence.py','should_not_leak',gh_test.TOKEN,'traceback'):
            self.assertNotIn(key,body)


class GridEvidence(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=grid.ImportControl.asyncSetUp
    setmode=grid.ImportControl.setmode
    arm=grid.ImportControl.arm
    tick=grid.ImportControl.tick
    plan=grid.ImportControl.plan
    physical=grid.ImportControl.physical
    wait=grid.ImportControl.wait
    start=grid.ImportControl.start

    async def test_both_currents_all_programs_before_change_and_restore(self):
        await self.start()
        self.other=3900
        await self.tick(14)
        self.other=800
        await self.tick(96)
        public=report(self.l.folder,self.co.t)
        self.assertNotIn(GRID_AMPS,json.dumps(public))
        self.assertNotIn(MAX_AMPS,json.dumps(public))
        changes=[r['record'] for r in public if r['event']=='grid_limits_confirmed']
        self.assertTrue(changes)
        first,last=changes[0],changes[-1]
        for i in range(1,7):
            for prop in ('charging','time','power','soc'):
                key=f'program_{i}_{prop}'
                self.assertIn(key,first['register_actual'])
                self.assertIn(key,first['snapshot'])
                self.assertIn(key,first['values'])
            self.assertEqual(first['register_actual'][f'program_{i}_power'],2400)
            self.assertEqual(last['register_actual'][f'program_{i}_power'],4500)
        for key,original in [('grid_charging_current_a',120),('max_charging_current_a',140)]:
            first_cmd=next(r['record'] for r in public if r['event']=='command' and r['record'].get('entity')==key)
            self.assertEqual(first_cmd['reason_code'],'grid_current_limit')
            self.assertEqual(first_cmd['original'],original)
            self.assertEqual(first_cmd['value'],46)
            self.assertIn('grid_w',first_cmd['measurements'])
            self.assertEqual(last['register_actual'][key],original)
        excess=next(r['record'] for r in public if r['event']=='grid_control' and r['record']['over'])
        self.assertEqual(excess['reason_code'],'grid_excess')
        self.assertEqual(excess['margin_w'],300)
        self.assertEqual(excess['grid_w'],9500)
        self.assertEqual(excess['cap_w'],2400)
        self.assertEqual(excess['ups_w'],5000)
        self.assertEqual(excess['ev_w'],1100)


class DiagnosticHistory(unittest.IsolatedAsyncioTestCase):
    async def test_low_level_history_read_from_sqlite_after_restart(self):
        with tempfile.TemporaryDirectory() as root:
            journal=gh_test.Journal(root,{'paired':False})
            gh_test.activate(journal,gh_test.DEFAULT,gh_test.MODES)
            audit=RuntimeAudit(root)
            audit.level='LOW'
            for i in range(203):
                append_log(journal.folder,'runtime.jsonl',dict(event='notification',ts=1000+i,message=str(i),reason_code='health_blocked'))
            audit.write('measurement_error','ERROR',message='not a notice')
            page=search(RuntimeAudit(root).folder,'Vše',notices=True,now=2000)
            self.assertEqual(page['matches'],203)
            self.assertEqual(page['rows'][0]['notice']['message'],'202')
            older=search(journal.folder,'Vše',notices=True,offset=200,now=2000)
            self.assertEqual([r['notice']['message'] for r in older['rows']],['2','1','0'])
            with self.assertRaises(ValueError):
                search(journal.folder,notices=True,offset=-1)

    def test_plan_recalculation_impact_and_unknown_reason_redaction(self):
        old={'windows':[dict(start=0,end=30,mode='charge',power=12)]}
        new={'windows':[dict(start=0,end=25,mode='charge',power=5)]}
        active=dict(kind='charge',owners=['battery_ai'],kw=12)
        compare=ev.plan_change(old,new,active,20,True)
        safe=gh.project(dict(plan_change=compare,reason_code=gh_test.SECRET,reason=gh_test.SECRET))
        self.assertNotIn(gh_test.SECRET,str(safe))
        self.assertEqual(safe['plan_change']['impact'],'reevaluate')
        self.assertEqual(safe['plan_change']['proposed_window']['power'],5)
        self.assertEqual(ev.plan_change(old,new,active,20,False)['impact'],'retained')
        self.assertEqual(ev.plan_change(old,{},active,20,True)['impact'],'window_removed')
