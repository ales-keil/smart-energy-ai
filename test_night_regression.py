"""Block 07. Exercise one real controller against a stateful, isolated HA bus.

Only the clock, sensor readings and device responses are synthetic. Drive the
public commands, journal, arbiter and gateway together. No live HA connection.
"""
import copy
import datetime as dt
import json
import sys
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch

import test_decision_evidence as evidence
import test_deye_program as deye
import test_grid_control as grid
import test_zappi_transitions as zappi
from test_live_110 import epoch
from energie_ai_sim import deye_program
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.compare import POWER
from energie_ai_sim.diagnostic_logs import export_logs, search
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.live import (ALARMS, CHARGING, DEFAULT, GRID_AMPS, LOW, MAX_AMPS,
                                  PLUG, POWERS, SOCS, TIMES, WALL, ZAPPI, Live,
                                  equal, n, state)

AMPS = [GRID_AMPS, MAX_AMPS]


class Night(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = grid.ImportControl.asyncSetUp
    setmode = grid.ImportControl.setmode
    plan = grid.ImportControl.plan
    arm = grid.ImportControl.arm
    wait = grid.ImportControl.wait
    tick = grid.ImportControl.tick
    verify = grid.ImportControl.verify
    calls = grid.ImportControl.calls
    clocks = deye.DeyeProgram.clocks
    snapshot = deye.DeyeProgram.snapshot
    events = zappi.ZappiTransitions.events

    def physical(self):
        # Load UPS already includes EV. Use the actual slot for each new reading,
        # not the controller's desired power or the smallest of the six limits.
        raw = self.co.s
        now = dt.datetime.fromtimestamp(self.co.t, n.TZ).strftime('%H:%M:%S')
        active = [i for i, k in enumerate(CHARGING) if state(raw,k) == 'Grid']
        dc = 0
        if active:
            times = [state(raw,k) for k in TIMES]
            self.assertEqual(times, sorted(set(times)))
            slots = [i for i in active if times[i] <= now and (i == 5 or now < times[i+1])]
            if slots:
                dc = float(state(raw, POWERS[slots[0]]))
        wall = self.ev if state(raw,ZAPPI) == 'Fast' else 0
        ups = self.other + wall
        for key, watts in ((WALL,wall), (n.BP,-dc), (POWER['house'],ups),
                           (POWER['grid'],ups+dc-self.pv), (POWER['pv'],self.pv)):
            raw[key]['state'] = str(watts)

    async def begin(self, soc=79, plug='EV Connected', preheat=None, end=None):
        self.ev, self.other, self.pv = 320, 1200, 0
        raw = self.co.s
        raw[CAR]['state'] = str(soc)
        raw[PLUG]['state'] = plug
        raw[n.SOC]['attributes'].update({'BMS Voltage':52, 'BMS Charging Current':190,
                                         'BMS Max Charging Current':210})
        raw[GRID_AMPS]['state'] = '180'
        raw[MAX_AMPS] = copy.deepcopy(raw[GRID_AMPS])
        raw[MAX_AMPS]['state'] = '200'
        self.clocks('00:00','04:00','04:00','03:00','15:00','19:00')
        self.original = self.snapshot()
        self.original.update({k:state(raw,k) for k in AMPS})
        self.setmode('auto_nt','battery_ai',auto_nt_target=80)
        plan = self.plan(7200 if end is None else end-self.co.t)
        plan['windows'][0]['power'] = 8
        self.at = 0
        self.assertEqual((DEFAULT['grid_limit_w'],DEFAULT['grid_overlap_w']), (18000,5000))
        await self.arm(plan)
        if preheat:
            await self.l.command(dict(command='preheat',enabled=True,season=preheat))
        overlap = plug != 'EV Disconnected' and (soc < 80 or preheat)
        await self.wait('charge_car' if overlap else 'charge')
        await self.tick(3)
        self.verify(8000,180,200)
        self.assertFalse(self.writes(AMPS))
        self.assertEqual(self.writes([ZAPPI]), ['Fast'] if overlap else [])
        self.at = len(self.co.hass.services.calls)

    def writes(self, keys):
        return [v for k,v in self.calls() if k in keys]

    def original_restored(self):
        self.assertFalse(self.l.pending)
        self.assertFalse(self.l.data['snapshot'])
        for key, saved in self.original.items():
            self.assertTrue(equal(state(self.co.s,key),saved), key)

    async def test_default_boundary_and_gradual_return_on_all_six_slots(self):
        await self.begin()
        self.other = 10000-self.ev
        await self.tick(10)
        self.assertEqual(float(state(self.co.s,POWER['grid'])),18000)
        self.assertFalse(self.calls())
        self.other += 1
        await self.tick(12)
        self.verify(5000,96,96)
        control = self.l.public()['grid_control']
        self.assertEqual((control['load_w'],control['ev_w']),(10001,320))
        excess = next(r for r in self.events('grid_control') if r['reason_code']=='grid_excess')
        self.assertEqual((excess['grid_w'],excess['cap_w']),(18001,5000))
        self.assertEqual(set(k for k,v in self.calls() if v==5000),set(POWERS))
        self.other = 800
        await self.tick(95)
        self.verify(8000,180,200)
        for key in POWERS:
            changes = self.writes([key])
            self.assertEqual(changes[0],5000)
            self.assertEqual(changes[-1],8000)
            self.assertTrue(all(0 < b-a <= 500 for a,b in zip(changes,changes[1:])),changes)
        self.assertFalse(self.writes([ZAPPI,*TIMES,*CHARGING,*SOCS]))
        await self.l.command(dict(command='stop'))
        await self.wait(None,'idle')
        self.original_restored()

    async def test_exact_target_has_no_ev_cap(self):
        await self.battery_alone(80,'EV Connected')

    async def test_above_target_has_no_ev_cap(self):
        await self.battery_alone(81,'EV Connected')

    async def test_unplugged_below_target_has_no_ev_cap(self):
        await self.battery_alone(79,'EV Disconnected')

    async def battery_alone(self, soc, plug):
        await self.begin(soc,plug)
        self.other = 10001
        await self.tick(12)
        self.assertFalse(self.l.public()['grid_control']['ev_requested'])
        self.assertTrue(5000 < float(state(self.co.s,POWERS[0])) < 8000)
        self.assertFalse(self.writes([ZAPPI]))
        self.assertEqual(self.l.data['action']['kind'],'charge')

    async def test_repeated_and_reversed_night_clocks_then_two_restarts(self):
        await self.begin()
        action = self.l.data['action']
        self.assertTrue(deye_program.valid_window(action,self.co.t))
        programmed = {k:state(self.co.s,k) for k in TIMES+SOCS+CHARGING}
        self.assertNotEqual([programmed[k] for k in TIMES],[self.original[k] for k in TIMES])
        for k in programmed:
            self.assertTrue(equal(programmed[k],action['values'][k]))
            self.assertEqual(self.l.data['snapshot'][k],self.original[k])
        await self.tick(24)
        self.assertFalse(self.calls())
        self.assertFalse(self.events('native_action_fault'))
        self.other = 10000
        await self.tick(12)
        self.verify(5000,96,96)
        self.l = Live(self.co,self.co.journal.folder)
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertTrue(self.l.data['snapshot'])
        self.l = Live(self.co,self.co.journal.folder)
        await self.wait(None,'idle')
        self.original_restored()
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])
        await self.wait('charge_car')
        self.assertEqual(self.writes([ZAPPI]),['Stopped','Fast'])
        self.assertFalse(self.events('native_action_fault'))

    async def test_recalculation_while_charging_then_ev_reaches_target(self):
        await self.begin()
        original = copy.deepcopy(self.l.data['plan'])
        plan_id = self.l.data['plan_id']
        result = await self.l.command({'command':'live_recalculate'})
        self.assertTrue(result['replan_pending'])
        await self.tick(8)
        self.assertFalse(self.calls())
        self.co.s[CAR]['state'] = '80'
        await self.wait('charge')
        self.assertEqual(self.l.data['plan'],original)
        self.assertEqual(self.l.data['plan_id'],plan_id)
        self.assertTrue(self.l.public()['replan_pending'])
        self.assertEqual(self.calls(),[(ZAPPI,'Stopped')])
        self.assertEqual(float(state(self.co.s,n.BP)),-8000)
        self.assertFalse(self.l.data.get('native_memory',{}).get('faulted_modes'))
        self.co.s[n.SOC]['state'] = '80'
        await self.wait(None,'idle')
        self.original_restored()
        self.assertTrue(self.l.public()['replan_pending'])
        await self.tick()
        self.assertFalse(self.l.public()['replan_pending'])
        self.assertNotEqual(self.l.data['plan_id'],plan_id)
        adopted, = self.events('adaptive_plan')
        self.assertEqual(adopted['reason_code'],'plan_adopted')
        self.assertEqual(adopted['previous_plan_id'],plan_id)
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])

    async def test_foreign_clock_during_current_write_releases_only_battery(self):
        await self.begin()
        self.other = 10000
        await self.tick()
        self.assertIn(self.l.pending['entity'],AMPS)
        self.co.s[TIMES[-1]]['state'] = '19:42:00'
        await self.wait('car')
        self.assertFalse(self.writes([ZAPPI]))
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        self.assertEqual(set(self.l.data['native_memory']['faulted_modes']),{'battery_ai'})
        for k in AMPS+TIMES+POWERS:
            self.assertTrue(equal(state(self.co.s,k),self.original[k]),k)
        for rows in exports(self):
            fault, = [r['record'] for r in rows if r['event']=='native_action_fault']
            self.assertEqual(fault['reason_code'],'register_conflict')
            self.assertEqual(fault['ev_reason_code'],'ev_continues')
            self.assertEqual(fault['battery_reason_code'],'register_conflict')

    async def test_no_fresh_readback_is_timeout_not_foreign_write(self):
        await self.begin()
        self.other = 10000
        for _ in range(15):
            await self.tick()
            change = self.l.data['action'].get('grid_change') or {}
            if 'written' in change:
                break
        self.assertIn('written',change)
        # One cached match cannot serve as confirmation of the six new limits.
        while self.co.t <= change['at']+180:
            self.co.s[POWERS[-1]]['reported'] = change['written']
            await self.tick()
            self.assertEqual(self.l.data['phase'],'run')
        self.co.s[POWERS[-1]]['reported'] = change['written']
        await self.tick()
        self.assertEqual(self.l.data['phase'],'restore')
        await self.wait('car')
        self.assertFalse(self.writes([ZAPPI]))
        for rows in exports(self):
            fault, = [r['record'] for r in rows if r['event']=='native_action_fault']
            self.assertEqual(fault['reason_code'],'register_timeout')
            self.assertEqual(fault['battery_reason_code'],'register_timeout')
            self.assertEqual(fault['ev_reason_code'],'ev_continues')

    async def test_preheat_full_with_pv_then_one_watt_over_and_back(self):
        await self.begin(100,'EV Full','winter')
        self.pv = 3000
        self.other = 12680
        await self.tick(40)
        self.assertFalse(self.calls())
        self.assertEqual(float(state(self.co.s,POWER['grid'])),18000)
        self.assertTrue(self.l.data['car_flow_confirmed'])
        self.pv -= 1
        await self.tick(12)
        self.verify(5000,96,96)
        self.assertTrue(self.l.public()['grid_control']['ev_requested'])
        self.assertFalse(self.writes([ZAPPI]))
        self.other = 700
        await self.tick(95)
        self.verify(8000,180,200)
        await self.l.command(dict(command='preheat',enabled=False))
        await self.wait('charge')
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])
        self.assertFalse(self.writes(CHARGING))

    async def test_phases_and_stale_meter_suspend_only_battery(self):
        await self.begin()
        for i, watts in enumerate((7000,5500,5501),1):
            self.co.s[MAPPED[f'grid_l{i}']] = dict(state=str(watts),reported=self.co.t,
                                                    attributes={'unit_of_measurement':'W'})
        self.other = 10001-self.ev
        await self.tick()
        self.assertEqual(self.l.public()['grid_control']['cap_w'],4700)
        for _ in range(12):
            self.co.s[MAPPED['grid_l1']]['reported'] = self.co.t-100
            await self.tick()
        self.assertFalse(self.l.public()['grid_control']['valid'])
        self.assertFalse(self.writes([ZAPPI]))
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))

    async def run_until(self, deadline):
        # A jump would exercise the clock watchdog instead of the NT boundary.
        while self.co.t < deadline:
            await self.tick()
            self.assertEqual(self.l.data['mode'],'LIVE')
        self.assertEqual(self.co.t,deadline)
        self.assertFalse(self.events('clock_guard_stop'))

    async def test_nt_end_during_regulation_does_not_restart_wrong_slot(self):
        self.co.advance(epoch(6,15)-self.co.t)
        cutoff = epoch(6,25)
        await self.begin(end=epoch(7))
        action = self.l.data['action']
        self.assertEqual((action['ev_end'],action['end']),(cutoff,cutoff))
        self.other = 10000
        await self.tick(12)
        self.verify(5000,96,96)
        await self.run_until(cutoff-5)
        await self.tick()
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        await self.wait(None,'idle')
        self.original_restored()
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])
        self.assertNotIn('Grid',self.writes(CHARGING))
        await self.run_until(epoch(6,31))
        await self.tick(8)
        self.assertEqual(self.l.data['phase'],'idle')
        self.assertNotIn('Grid',self.writes(CHARGING))
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])

    async def test_preheat_remains_fast_after_tariff_and_plan_end(self):
        self.co.advance(epoch(6,15)-self.co.t)
        await self.begin(100,'EV Full','summer',end=epoch(7))
        await self.run_until(epoch(6,25))
        await self.wait('car')
        await self.run_until(epoch(6,31))
        await self.tick(8)
        self.assertFalse(self.writes([ZAPPI]))
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertTrue(equal(state(self.co.s,LOW),self.original[LOW]))
        self.assertFalse(self.writes(AMPS))
        self.assertTrue(all(state(self.co.s,k)=='Disabled' for k in CHARGING))
        await self.l.command(dict(command='stop_all_modes'))
        await self.wait(None,'idle')
        self.original_restored()
        self.assertEqual(self.writes([ZAPPI]),['Stopped'])

    async def test_alarm_over_zero_battery_is_logged_once_and_never_throttles_ev(self):
        await self.begin(100,'EV Full','winter')
        notices = capture_phone(self)
        self.other = 18001-self.ev
        await self.wait('car')
        await self.tick(8)
        self.assertEqual(float(state(self.co.s,n.BP)),0)
        self.assertEqual(float(state(self.co.s,POWER['grid'])),18001)
        self.assertEqual(self.writes([ZAPPI]),[])
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        self.assertEqual(len(notices),1)
        self.assertIn('18001',notices[0]['message'])
        notice, = search(self.l.folder,notices=True,now=self.co.t)['rows']
        self.assertEqual(notice['notice']['reason_code'],'grid_alarm')
        self.assertEqual(notice['notice']['message'],notices[0]['message'])
        self.assertTrue(notice['notice']['delivered'])
        for rows in exports(self):
            phone, = [r['record'] for r in rows if r['event']=='phone_notification']
            self.assertEqual(phone['reason_code'],'grid_alarm')
            self.assertFalse(any(r['event']=='zappi_stop_requested' for r in rows))
        self.other = 800
        await self.wait('charge_car')
        self.assertEqual(self.writes([ZAPPI]),[])
        self.assertEqual(len(notices),1)

    async def test_bms_tighter_than_overlap_and_no_write_before_excess(self):
        await self.begin()
        self.co.s[n.SOC]['attributes']['BMS Charging Current'] = 70
        await self.wait('charge_car')
        await self.tick(3)
        self.assertFalse(self.writes(AMPS))
        self.assertFalse(self.writes([ZAPPI]))
        self.verify(3640,180,200)
        self.other = 15000
        await self.tick(12)
        self.assertEqual(self.l.data['phase'],'run')
        self.assertFalse(self.l.pending)
        self.assertTrue(all(0 < float(state(self.co.s,k)) <= 70 for k in AMPS))
        self.assertTrue(all(float(state(self.co.s,k)) < 3640 for k in POWERS))
        self.assertFalse(self.writes([ZAPPI]))


def capture_phone(case):
    """Route only the phone service to an inbox. Keep the durable device gateway."""
    bus = case.co.hass.services
    call = bus.async_call
    messages = []
    case.co.journal.options['notify_service'] = 'notify.mobile_app_offline'
    bus.has_service = lambda domain,service: (domain,service)==('notify','mobile_app_offline')

    async def send(domain,service,data,blocking):
        if domain=='notify':
            case.assertEqual(service,'mobile_app_offline')
            messages.append(data)
        else:
            await call(domain,service,data,blocking)

    bus.async_call = send
    return messages


def exports(case):
    archive = export_logs(case.l.folder,now=case.co.t)
    with zipfile.ZipFile(archive['path']) as bundle:
        private = [json.loads(row) for row in bundle.read('logs.jsonl').splitlines()]
    public = evidence.report(case.l.folder,case.co.t)
    case.assertNotIn(ZAPPI,json.dumps(public))
    case.assertNotIn('mobile_app_offline',json.dumps(public))
    return private, public


class DelayedFast(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = zappi.ZappiTransitions.asyncSetUp
    arm = zappi.ZappiTransitions.arm
    setmode = zappi.ZappiTransitions.setmode
    until = zappi.ZappiTransitions.until
    tick = zappi.ZappiTransitions.tick
    events = zappi.ZappiTransitions.events
    request = zappi.ZappiTransitions.request
    calls = zappi.ZappiTransitions.calls

    async def test_ack_after_retry_gets_full_draw_interval_and_alarm_overrides(self):
        start = await self.request()
        while self.co.t < start+185:
            await self.tick()
        self.assertEqual(self.calls(),['Fast','Fast'])
        self.co.hass.services.confirm = True
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.tick(36)
        self.assertEqual(self.co.t,start+365)
        self.assertFalse(self.events('zappi_flow_timeout'))
        await self.tick(2)
        timeout, = self.events('zappi_flow_timeout')
        self.assertEqual((timeout['elapsed_s'],timeout['power_w']),(180,0))
        self.assertEqual(self.calls(),['Fast','Fast'])
        self.co.s[WALL]['state'] = '320'
        await self.tick(3)
        self.assertTrue(self.l.data['car_flow_confirmed'])
        self.co.s[ALARMS[0]]['state'] = 'on'
        self.co.s[WALL]['state'] = '0'
        await self.until('idle')
        self.assertEqual(self.calls(),['Fast','Fast','Stopped'])
        for rows in exports(self):
            stop, = [r['record'] for r in rows if r['event']=='zappi_stop_requested']
            self.assertEqual(stop['reason_code'],'safety_check')
            self.assertEqual(stop['actual_mode'],'Fast')

    async def test_failed_phone_fallback_retains_timeout_after_restart(self):
        capture_phone(self)
        self.co.hass.services.has_service = lambda *args: False
        inbox = {}
        def deliver(hass,message,**kwargs):
            inbox[kwargs['notification_id']] = message
        component = SimpleNamespace(persistent_notification=SimpleNamespace(async_create=deliver))
        with patch.dict(sys.modules,{'homeassistant.components':component}):
            await self.request()
            await self.tick(108)
        self.assertEqual(len(inbox),1)
        message, = inbox.values()
        self.assertIn('540',message)
        inbox.clear()
        self.co.hass.services.confirm = True
        await self.until('idle')
        self.l = Live(self.co,self.co.journal.folder)
        history = search(self.l.folder,notices=True,now=self.co.t)
        self.assertEqual(history['matches'],2)
        self.assertEqual({row['notice']['delivered'] for row in history['rows']},{True,False})
        for row in history['rows']:
            self.assertEqual(row['notice']['message'],message)
            self.assertEqual(row['notice']['reason_code'],'fast_mode_timeout')
        for rows in exports(self):
            for event in ('phone_notification_error','notification'):
                record, = [r['record'] for r in rows if r['event']==event]
                self.assertEqual(record['reason_code'],'fast_mode_timeout')

    async def test_timeout_and_late_physical_fast_are_compensated_once(self):
        messages = capture_phone(self)
        start = await self.request()
        await self.tick(108)
        self.assertEqual(self.l.data['phase'],'restore')
        self.assertEqual(self.calls(),['Fast']*3)
        self.assertEqual(self.co.t,start+545)
        self.co.hass.services.confirm = True
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.until('idle')
        await self.tick(40)
        self.assertEqual(self.calls(),['Fast']*3+['Stopped'])
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')
        self.assertEqual(len(messages),1)
        self.assertIn('540',messages[0]['message'])
        history = search(self.l.folder,notices=True,now=self.co.t)
        self.assertEqual(history['rows'][0]['notice']['message'],messages[0]['message'])
        self.assertEqual(history['rows'][0]['notice']['reason_code'],'fast_mode_timeout')
        for rows in exports(self):
            for event in ('zappi_mode_timeout','native_action_fault','zappi_stop_requested','native_notice','phone_notification'):
                record, = [r['record'] for r in rows if r['event']==event]
                self.assertEqual(record['reason_code'],'fast_mode_timeout')
            timeout, = [r['record'] for r in rows if r['event']=='zappi_mode_timeout']
            self.assertEqual(timeout['elapsed_s'],540)
