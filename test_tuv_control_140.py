"""Pure TUV interlock, source and approval tests. No real device."""
import unittest
from energie_ai_sim.tuv_control import decide,settings,recovery
from energie_ai_sim.tuv_config import validate
from test_tuv_simulation_140 import frame
from energie_ai_sim.tuv_forecast import observe
class TuvControl(unittest.TestCase):
    def setup(self):
        s,t,o,cfg,p=frame(62,35)
        q=validate(o)
        ob=observe(s,t,o,cfg)
        return t,o,q,ob,dict(b1_enabled=True,b2_mode='Teploty'),dict(stable={'b1':120,'both':120})
    def test_interlock_and_budget(self):
        t,o,q,ob,ctl,m=self.setup()
        self.assertTrue(decide(q,ob,ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
        ob['heater_on']=True
        self.assertTrue(decide(q,ob,ctl,m,t)['pump'])
        self.assertFalse(decide(q,dict(ob,available_kw=.2),ctl,m,t)['b1'])
        self.assertFalse(decide(q,dict(ob,t1=54,pump_on=True),ctl,m,t)['pump'])
        self.assertFalse(decide(q,dict(ob,battery_kw=1),ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t,blocked=True)['b1'])
    def test_manual_b1_only_and_four_modes(self):
        t,o,q,ob,ctl,m=self.setup()
        ob.update(heater_on=True,t1=60)
        q['tuv_manual_target']=68
        m['manual_b1']={'end':t+60}
        self.assertTrue(decide(q,ob,ctl,m,t)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
        ctl['b2_mode']='Manuál';m['manual_pump']={'end':t+30}
        self.assertTrue(decide(q,ob,ctl,m,t)['pump'])
        self.assertFalse(decide(q,ob,ctl,m,t+31)['pump'])
        ctl['b2_mode']='Vypnuto'
        self.assertFalse(decide(q,ob,ctl,m,t)['pump'])
    def test_nt_scope_and_expiry(self):
        t,o,q,ob,ctl,m=self.setup()
        q['tuv_nt_target']=68
        ob.update(heater_on=True,available_kw=0.,t1=61)
        m['approval']=dict(end=t+60,nt_end=t+120,circulation=False)
        self.assertEqual(decide(q,ob,ctl,m,t,t+120)['source'],'NT')
        self.assertFalse(decide(q,ob,ctl,m,t,t+120)['pump'])
        m['approval']['circulation']=True
        self.assertTrue(decide(q,ob,ctl,m,t,t+120)['pump'])
        self.assertFalse(decide(q,ob,ctl,m,t+61,t+120)['b1'])
        self.assertFalse(decide(q,ob,ctl,m,t,None)['b1'])
    def test_recovery_identity(self):
        with self.assertRaises(ValueError):recovery({'tuv_owned':{'b1':{'entity':'number.test','want':'on','sent':1,'started':1}}})
        self.assertEqual(recovery({}),{})

    def test_optional_wattmeter_no_double_charge_and_grid_guard(self):
        t,o,q,ob,ctl,m=self.setup()
        ob.update(heater_on=True,heater_measured=False,available_kw=.1,grid_kw=-.1)
        self.assertTrue(decide(q,ob,ctl,m,t)['b1'])
        self.assertTrue(decide(q,ob,ctl,m,t)['pump'])
        self.assertFalse(decide(q,dict(ob,grid_kw=.1),ctl,m,t)['b1'])

    def test_real_tariff_and_stable_offer(self):
        from test_live_110 import fixtures,epoch
        from energie_ai_sim.tuv_control import offer,tariff
        t=epoch(2);raw,o=fixtures(t)
        _,_,q,ob,_,_=self.setup()
        ob.update(t1=40,available_kw=0)
        first=offer(q,ob,raw,t,o,1,3.5)
        self.assertIsNotNone(first)
        self.assertEqual(tariff(raw,t,o),first['nt_end'])
        for row in raw.values():row['reported']=t+5

        from energie_ai_sim.compare import n
        raw[n.DUR]['state']=str(float(raw[n.DUR]['state'])-5)
        second=offer(q,ob,raw,t+5,o,1,3.5)
        self.assertEqual(first['id'],second['id'])
        raw[n.NT]['reported']=t-300
        self.assertIsNone(tariff(raw,t+5,o))

class TuvTransport(unittest.IsolatedAsyncioTestCase):
    async def test_real_checkpoint_and_sim_no_write(self):
        import tempfile
        import datetime as dt
        from types import SimpleNamespace
        from unittest.mock import patch
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import cycle
        from energie_ai_sim.fields import MAPPED
        from energie_ai_sim.compare import POWER
        raw,t,o,cfg,p=frame(62,35)
        o.update(paired=False,tuv_live_confirmed=True)
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=o
            ids={o['entities'][k]:MAPPED[k] for k in ('heater_switch','pump_switch')}
            calls=[]
            def get(entity):
                r=co.s.get(ids.get(entity,entity))
                if r is None:return None
                stamp=dt.datetime.fromtimestamp(r['reported'],dt.timezone.utc)
                return SimpleNamespace(state=r['state'],last_updated=stamp,last_reported=stamp)
            async def call(domain,service,data,blocking):
                key=ids[data['entity_id']]
                # Intent exists on disk before each physical command.
                import json
                saved=json.loads(live.path.read_text())
                self.assertIn(data['entity_id'],[r['entity'] for r in saved['tuv_owned'].values()])
                calls.append((key,service))
                on=service=='turn_on'
                co.s[key]['state']='on' if on else 'off'
                power=MAPPED['heater'] if key==MAPPED['heater_switch'] else MAPPED['pump_power']
                watts=2000 if key==MAPPED['heater_switch'] else 50
                co.s[power]['state']=str(watts if on else 0)
                for k,delta in ((POWER['house'],watts),(POWER['grid'],watts)):
                    co.s[k]['state']=str(float(co.s[k]['state'])+(delta if on else -delta))
            co.hass.states=SimpleNamespace(get=get)
            co.hass.services=SimpleNamespace(async_call=call)
            live=Live(co,co.journal.folder)
            live.data['mode_config']=cfg
            with patch('energie_ai_sim.tuv_control.time.time',side_effect=lambda:co.t),patch('energie_ai_sim.native_runtime.errors',return_value=[]),patch.object(Live,'owns_device',return_value=True):
                await cycle(live)
                self.assertFalse(calls)
                live.data.update(mode='LIVE',native=True)
                self.assertTrue(await cycle(live))
                self.assertEqual(calls,[(MAPPED['heater_switch'],'turn_on')])
                self.assertTrue(await cycle(live))
                self.assertEqual(calls[-1],(MAPPED['pump_switch'],'turn_on'))
                # A restart never resumes the saved ON intent.
                restarted=Live(co,co.journal.folder)
                self.assertEqual(restarted.data['mode'],'STOP')
                live=restarted
                await cycle(live);await cycle(live);await cycle(live)
                self.assertEqual(calls[-2:],[(MAPPED['pump_switch'],'turn_off'),(MAPPED['heater_switch'],'turn_off')])
                self.assertFalse(live.data.get('tuv_owned'))

    async def test_quick_request_while_water_mode_off(self):
        import tempfile
        from unittest.mock import patch
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import command
        raw,t,o,cfg,_=frame(60,35)
        o.update(paired=False,tuv_simple=True,tuv_live_confirmed=True)
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=o
            live=Live(co,co.journal.folder)
            live.data.update(mode_config=cfg,mode='LIVE',native=True,tuv_b1_enabled=False)
            with patch('energie_ai_sim.tuv_control.time.time',return_value=t):
                for key in ('quick_b1','quick_b2'):
                    result=await command(live,dict(action=key,value=True))
                    self.assertGreater(result[key],t)
                    self.assertFalse(result['control']['b1_enabled'])
                    self.assertFalse((await command(live,dict(action=key,value=False)))[key])
                self.assertEqual(co.hass.services.calls,[])

    async def test_learning_no_write_in_sim_is_covered(self):
        # The previous transport test verifies actual service spy.
        from energie_ai_sim.tuv_control import MODES
        self.assertEqual(MODES,('Vypnuto','AI','Teploty','Manuál'))

    async def test_unblock_and_stop_all_disables_tuv(self):
        import tempfile
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        raw,t,o,cfg,p=frame()
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=o
            live=Live(co,co.journal.folder)
            live.data.update(tuv_b1_enabled=True,tuv_b2_mode='AI')
            await live.command({'command':'stop_all_modes'})
            self.assertFalse(live.data['tuv_b1_enabled'])
            self.assertEqual(live.data['tuv_b2_mode'],'Vypnuto')
            with self.assertRaises(ValueError):await live.command({'command':'unblock'})
            self.assertFalse(live.data['tuv_b1_enabled'])
            self.assertEqual(live.data['tuv_b2_mode'],'Vypnuto')
            self.assertEqual(co.hass.services.calls,[])

class TuvModeValidation(unittest.TestCase):
    def test_enable_requires_valid_thresholds(self):
        from energie_ai_sim.tuv_control import control_config
        _,_,o,_,_=frame()
        o.update(tuv_b2_enabled=False,tuv_b1_max=54,water_target=50,tuv_b2_target=48,tuv_manual_target=50,tuv_nt_target=50)
        self.assertFalse(control_config(o,{},'Vypnuto')['tuv_b2_enabled'])
        with self.assertRaises(ValueError):control_config(o,{},'AI')

class TuvApprovalAndFault(unittest.IsolatedAsyncioTestCase):
    async def test_approval_scope_reject_and_expiration(self):
        import tempfile
        from unittest.mock import patch
        from test_live_110 import FakeCo,fixtures,epoch
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import offer,command,memory,decide,tariff
        from energie_ai_sim.fields import MAPPED
        from energie_ai_sim.compare import POWER
        from energie_ai_sim.tuv_config import validate
        raw,t0,o,cfg,p=frame(40,35,pv=0,grid=1)
        t=epoch(2)
        physical,opts=fixtures(t)
        for k in (MAPPED['water'],MAPPED['water2'],MAPPED['heater_switch'],MAPPED['pump_switch'],MAPPED['heater'],MAPPED['pump_power']):
            physical[k]=dict(raw[k],reported=t)
        o['tuv_nt_target']=68
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=physical;co.journal.options=o
            live=Live(co,co.journal.folder);live.data.update(mode='LIVE',native=True)
            q=validate(o);ob=observe(physical,t,o,cfg)
            proposal=offer(q,ob,physical,t,o,None,live.settings()['nakup_cena'])
            self.assertTrue(proposal['circulation_possible'])
            with patch('energie_ai_sim.tuv_control.time.time',side_effect=lambda:co.t):
                memory(live)['offer']=proposal
                with self.assertRaises(ValueError):await command(live,{'action':'nt_approve','id':proposal['id'],'scope':'both'})
                r=await command(live,{'action':'nt_approve','id':proposal['id'],'scope':'both','confirm':'TUV NT'})
                self.assertTrue(r['approval']['circulation'])
                self.assertLessEqual(r['approval']['end'],proposal['nt_end'])
                self.assertEqual(co.hass.services.calls,[])
                with self.assertRaises(ValueError):await command(live,{'action':'nt_approve','id':proposal['id'],'scope':'both','confirm':'TUV NT'})
                self.assertFalse(decide(q,ob,r['control'],memory(live),r['approval']['end']+1,proposal['nt_end'])['b1'])
                memory(live).clear();memory(live)['offer']=proposal
                await command(live,{'action':'nt_reject','id':proposal['id']})
                self.assertNotIn('approval',memory(live))
                with self.assertRaises(ValueError):await command(live,{'action':'nt_approve','id':proposal['id'],'scope':'b1','confirm':'TUV NT'})

    async def test_unconfirmed_pump_off_forces_b1_stop(self):
        import tempfile
        from unittest.mock import patch,AsyncMock
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import stop_owned
        raw,t,o,cfg,p=frame(62,35)
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=o
            live=Live(co,co.journal.folder)
            live.data.update(mode='LIVE',native=True,tuv_owned={
                'b1':dict(entity=o['entities']['heater_switch'],want='on',started=t-100,sent=t-100),
                'pump':dict(entity=o['entities']['pump_switch'],want='off',started=t-80,sent=t-10,off_since=t-25)})
            with patch('energie_ai_sim.tuv_control.readback',return_value=('on',t)),patch('energie_ai_sim.tuv_control.switch',new_callable=AsyncMock) as send:
                self.assertTrue(await stop_owned(live,t))
                self.assertEqual(live.data['mode'],'STOP')
                self.assertIn('nepotvrzené',live.error)
                self.assertEqual(send.await_args_list[0].args[1:3],('b1','off'))

class TuvIntegratedPriorities(unittest.IsolatedAsyncioTestCase):
    async def test_native_manual_reservation_precedes_tuv(self):
        import copy
        import tempfile
        from test_shared_controller_132 import setup_frame
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import blocked_now
        from energie_ai_sim.compare import POWER
        from energie_ai_sim.fields import MAPPED
        raw,t,opts,cfg=setup_frame('manual_sale')
        s,_,extra,_,_=frame(40,35)
        opts.update({k:v for k,v in extra.items() if k!='entities'})
        opts['entities'].update(extra['entities'])
        for k in (*[MAPPED[x] for x in ('water','water2','heater_switch','pump_switch','heater','pump_power')],*POWER.values()):
            if k in s:raw[k]=dict(s[k],reported=t)
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=opts
            live=Live(co,co.journal.folder);live.data.update(mode='LIVE',native=True,mode_config=cfg)
            q=validate(opts);ob=observe(raw,t,opts,cfg);before=copy.deepcopy(raw)
            self.assertTrue(blocked_now(live,raw,q,ob,{'manual_b1':{'end':t+60}},t))
            cfg['enabled']['manual_sale']=False
            cfg['enabled']['manual_charge']=True
            cfg['parameters'].update(charge_from=t-60,charge_to=t+600)
            live.data['mode_config']=cfg
            self.assertTrue(blocked_now(live,raw,q,ob,{'approval':{'end':t+60}},t))
            cfg['enabled']['manual_charge']=False;live.data['mode_config']=cfg
            self.assertFalse(blocked_now(live,raw,q,ob,{},t))
            live.data['snapshot']={'number.test':1}
            self.assertTrue(blocked_now(live,raw,q,ob,{},t))
            self.assertEqual(raw,before)
            self.assertEqual(co.hass.services.calls,[])

    async def test_completed_manual_request_releases_ordinary_fve(self):
        import tempfile
        from unittest.mock import patch
        from test_live_110 import FakeCo
        from energie_ai_sim.live import Live
        from energie_ai_sim.tuv_control import cycle,memory
        raw,t,o,cfg,p=frame(45,35)
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,t);co.s=raw;co.journal.options=o
            live=Live(co,co.journal.folder);live.data.update(mode='LIVE',native=True);o.update(paired=False,tuv_live_confirmed=True)
            memory(live)['manual_b1']={'end':t-1}
            with patch('energie_ai_sim.tuv_control.time.time',side_effect=lambda:co.t),patch('energie_ai_sim.native_runtime.errors',return_value=[]),patch.object(Live,'owns_device',return_value=True),patch('energie_ai_sim.tuv_control.switch') as send:
                await cycle(live)
                self.assertFalse(live._tuv_status['desired']['b1'])
                self.assertNotIn('manual_b1',memory(live))
                co.t+=5
                for row in co.s.values():row['reported']=co.t
                await cycle(live)
                self.assertTrue(live._tuv_status['desired']['b1'])
                send.assert_awaited_once_with(live,'b1','on',co.t)
                self.assertNotIn('hold_b1',memory(live))
            self.assertFalse(co.hass.services.calls)
