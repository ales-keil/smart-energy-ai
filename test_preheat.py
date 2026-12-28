"""Manual preheat through the native gateway and an isolated Zappi/Deye."""
import unittest
import test_zappi_transitions as z
import test_grid_control as grid
from energie_ai_sim.live import Live, ZAPPI, PLUG, LOW, WALL, DEFAULT, n, state
from energie_ai_sim.compare import POWER
from energie_ai_sim.automation_modes.common import CAR
from energie_ai_sim.preheat import OWNER


class Manual(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = z.ZappiTransitions.asyncSetUp
    setmode = z.ZappiTransitions.setmode
    arm = z.ZappiTransitions.arm
    tick = z.ZappiTransitions.tick
    until = z.ZappiTransitions.until
    calls = z.ZappiTransitions.calls
    events = z.ZappiTransitions.events

    async def change(self, **args):
        return (await self.l.command(dict(command='preheat', **args)))['preheat']

    async def start(self, season='winter', plug='EV Full', soc=100, mode='auto_nt'):
        self.setmode(mode)
        self.co.s[PLUG]['state'] = plug
        self.co.s[CAR]['state'] = str(soc)
        await self.arm()
        await self.change(enabled=True, season=season)

    async def test_full_zero_draw_and_central_stop(self):
        await self.start()
        await self.until('run')
        await self.tick(45)
        self.assertEqual(self.calls(), ['Fast'])
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.assertEqual(self.l.data['action']['owners'], [OWNER])
        await self.l.command({'command':'stop'})
        await self.until('idle')
        self.assertEqual(self.calls(), ['Fast','Stopped'])
        self.assertFalse(self.l.public()['preheat']['enabled'])
        self.assertEqual(float(state(self.co.s, LOW)), 25)
        self.assertEqual(self.events('preheat_changed')[-1]['reason_code'], 'central_stop')

    async def test_vt_summer_without_vehicle_soc_and_restart(self):
        self.co.t = z.fixture.epoch(10)
        self.co.advance()
        self.l.data['settings'] = dict(DEFAULT, min_soc=34)
        await self.start('summer', 'Charge complete')
        self.co.s.pop(CAR)
        self.co.journal.options['entities'].pop('carsoc')
        await self.until('run')
        self.assertEqual(float(state(self.co.s, LOW)), 34)
        self.assertEqual(self.calls(), ['Fast'])
        self.l = Live(self.co, self.co.journal.folder)
        status = self.l.public()['preheat']
        self.assertFalse(status['enabled'])
        self.assertEqual(status['season'], 'summer')
        await self.until('idle')
        await self.tick(12)
        self.assertEqual(self.calls(), ['Fast','Stopped'])
        self.assertEqual(float(state(self.co.s, LOW)), 25)

    async def test_audit_and_no_car_modes(self):
        from energie_ai_sim.github_diagnostics import project
        await self.start('summer')
        await self.l.command(dict(command='set_mode_enabled',key='auto_nt',value=False))
        await self.until('run')
        self.assertFalse(any(self.l.mode_config()['enabled'].values()))
        self.assertEqual(self.calls(),['Fast'])
        self.assertEqual(project(self.events('preheat_changed')[0])['season'],'summer')
        self.assertEqual(project(self.events('command')[-1])['owner'],OWNER)
        self.assertFalse('season' in project({'season':'private input'}))

    async def test_disconnect_and_reconnect(self):
        await self.start(plug='EV Disconnected')
        await self.tick(12)
        self.assertFalse(self.calls())
        self.co.s[PLUG]['state'] = 'EV Connected'
        await self.until('run')
        self.co.s[PLUG]['state'] = 'EV Disconnected'
        await self.until('idle')
        self.co.s[PLUG]['state'] = 'EV Full'
        await self.until('run')
        self.assertEqual(self.calls(), ['Fast','Stopped','Fast'])
        await self.change(enabled=False)
        await self.until('idle')
        self.assertEqual(self.calls()[-1], 'Stopped')

    async def test_running_car_keeps_fast_in_both_directions(self):
        self.setmode('auto_nt')
        self.co.s[PLUG]['state'] = 'EV Connected'
        await self.arm()
        await self.until('run')
        await self.change(enabled=True, season='summer')
        await self.tick(6)
        self.assertEqual(float(state(self.co.s, LOW)), 25)
        self.assertEqual(self.l.data['action']['owners'], [OWNER])
        await self.change(enabled=False)
        await self.tick(6)
        self.assertEqual(self.l.data['action']['owners'], ['auto_nt'])
        self.assertEqual(float(state(self.co.s, LOW)), 99)
        self.assertFalse(self.l.pending)
        self.assertEqual(self.calls(), ['Fast'])

    async def test_pending_fast_goes_to_plan_without_second_command(self):
        await self.start(plug='EV Connected', soc=30)
        await self.until('enable')
        self.co.hass.services.confirm = False
        await self.tick()
        self.assertEqual(self.calls(), ['Fast'])
        await self.change(enabled=False)
        await self.tick()
        self.co.hass.services.confirm = True
        self.co.s[ZAPPI]['state'] = 'Fast'
        await self.tick(4)
        self.assertEqual(self.l.data['action']['owners'], ['auto_nt'])
        self.assertEqual(self.l.data['phase'], 'run')
        self.assertEqual(self.calls(), ['Fast'])

    async def test_winter_protection_in_vt_and_rearm(self):
        self.co.t = z.fixture.epoch(10)
        self.co.advance()
        await self.start()
        await self.until('run')
        for k, v in ((WALL,3000),(POWER['grid'],0),(n.BP,3000),(POWER['pv'],0)):
            self.co.s[k]['state'] = str(v)
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        self.assertTrue(self.l.public()['preheat']['fault'])
        for k in (WALL,n.BP):
            self.co.s[k]['state']='0'
        await self.until('idle')
        await self.change(enabled=False)
        await self.change(enabled=True)
        await self.until('run')
        await self.l.command({'command':'stop_car_modes'})
        await self.until('idle')
        self.assertFalse(self.l.public()['preheat']['enabled'])
        self.assertEqual(self.calls(), ['Fast','Stopped','Fast','Stopped'])

    async def test_change_season_and_keep_original_snapshot(self):
        await self.start()
        await self.until('run')
        for season, reserve in (('summer',25),('winter',99)):
            await self.change(season=season)
            await self.tick(4)
            self.assertEqual(float(state(self.co.s, LOW)), reserve)
            self.assertEqual(float(self.l.data['snapshot'][LOW]), 25)
            self.assertFalse(self.l.pending)
        self.assertEqual(self.calls(),['Fast'])

    async def test_stop_and_bad_request(self):
        self.assertEqual(self.l.public()['preheat']['season'], 'winter')
        for args in ({}, {'enabled':1}, {'season':'other'}, {'enabled':True}):
            with self.assertRaises(ValueError):
                await self.change(**args)
        await self.change(season='summer')
        self.assertFalse(self.calls())

    async def test_nt_summer_floor_and_discharge(self):
        await self.start('summer')
        await self.until('run')
        self.assertEqual(float(state(self.co.s, LOW)), 25)
        for k, v in ((WALL,3000),(POWER['grid'],0),(n.BP,3000),(POWER['pv'],0)):
            self.co.s[k]['state'] = str(v)
        await self.tick(4)
        self.assertEqual(self.l.data['phase'], 'run')
        self.co.s[n.SOC]['state'] = '25'
        await self.tick()
        self.assertEqual(self.l.data['phase'], 'restore')
        self.assertEqual(self.events('native_action_fault')[-1]['reason_code'],'preheat_discharge')


class Overlap(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = grid.ImportControl.asyncSetUp
    setmode = grid.ImportControl.setmode
    arm = grid.ImportControl.arm
    tick = grid.ImportControl.tick
    wait = grid.ImportControl.wait
    start = grid.ImportControl.start
    plan = grid.ImportControl.plan
    calls = grid.ImportControl.calls
    verify = grid.ImportControl.verify
    change = Manual.change

    def physical(self):
        grid.ImportControl.physical(self)
        if state(self.co.s,CAR)=='100':self.co.s[PLUG]['state'] = 'EV Full'

    async def test_handoff_during_active_overlap_keeps_both_devices(self):
        await self.start()
        await self.change(enabled=True,season='summer')
        await self.tick(5)
        self.assertIn(OWNER,self.l.data['action']['owners'])
        await self.change(enabled=False)
        await self.tick(5)
        self.assertIn('auto_nt',self.l.data['action']['owners'])
        self.assertEqual(self.l.data['phase'],'run')
        self.assertFalse(self.calls())

    async def test_summer_returns_to_reserve_after_battery_finishes(self):
        self.co.s[CAR]['state'] = '100'
        await self.start(car=False)
        await self.change(enabled=True,season='summer')
        await self.wait('charge_car')
        self.co.s[n.SOC]['state'] = '80'
        await self.wait('car')
        await self.tick(6)
        self.assertEqual(float(state(self.co.s,LOW)),25)
        self.assertEqual([v for k,v in self.calls() if k==ZAPPI],['Fast'])
        self.assertFalse(self.l.pending)

    async def test_full_car_joins_battery_and_only_limits_on_excess(self):
        self.co.s[CAR]['state'] = '100'
        await self.start(car=False)
        await self.change(enabled=True)
        await self.wait('charge_car')
        self.other = 3400
        await self.tick(8)
        self.verify(4500,120,140)
        self.other = 3900
        await self.tick(12)
        self.verify(2400,46,46)
        self.assertEqual(state(self.co.s,ZAPPI),'Fast')
        await self.change(enabled=False)
        await self.wait('charge')
        self.assertEqual(state(self.co.s,ZAPPI),'Stopped')


class Panel(unittest.TestCase):
    def test_mobile_and_desktop(self):
        import os
        from pathlib import Path
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'), args=['--no-sandbox'])
            for width in (390,1450):
                page = browser.new_page(viewport={'width':width,'height':900})
                page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{
                    const el=document.querySelector('smart-energy-ai-panel-v1411');
                    window.commands=[];
                    el.live={car_configured:true,mode:'LIVE',preheat:{mode:'Stopped',plug:'EV Full',season:'winter',enabled:false}};
                    el.control=(cmd,payload)=>commands.push([cmd,payload]);
                    window.paint=()=>{el.q('#body').innerHTML=el.preheatCard(el.live);el.bindModeToggles()};
                    paint()
                }""")
                toggle=page.locator('[data-preheat]')
                self.assertIn('Auto je plné',page.locator('#body').inner_text())
                self.assertEqual(page.locator('[data-season]').input_value(),'winter')
                page.locator('[data-season]').select_option('summer')
                toggle.click()
                self.assertEqual(page.evaluate('commands'),[['preheat',{'season':'summer'}],['preheat',{'enabled':True}]])
                page.evaluate("document.querySelector('smart-energy-ai-panel-v1411').live.mode='STOP';paint()")
                self.assertTrue(toggle.is_disabled())
                page.close()
            browser.close()
