"""FIX-140-07/10: source-only live dashboard and actual measurement paths."""
import copy
import os
import unittest
from pathlib import Path
from test_live_110 import fixtures,epoch,DEFAULT
from energie_ai_sim.actual_energy import observation
from energie_ai_sim.dashboard_view import active_view,bms
from energie_ai_sim.mode_coordinator import DEFAULT as MODES

class DashboardContract(unittest.TestCase):
    def test_only_approved_active_plan_and_weekly_evidence(self):
        t=epoch(2);cfg=copy.deepcopy(MODES)
        plan=dict(created=t-60,horizon_end=t+900,windows=[dict(mode='charge',start=t,end=t+900,power=2,end_soc=99,weekly_charge=True)])
        sources={'candidate':dict(id='c',available=True,plan=plan),'SIM':dict(id='s',available=False,plan=plan),'LIVE':dict(id='l',available=True,plan=plan)}
        high=dict(target=99,enabled=True,last_reached=None,next_due=t+300)
        for mode in ('STOP','SIM'):
            d=active_view(mode,sources,cfg,{},t,{'mode':mode},weekly=high)
            self.assertFalse(d['active_plan']['available'])
            self.assertFalse(any(r['mode']=='battery_ai' for r in d['timeline']))
            self.assertIsNone(d['high_soc']['planned_window'])
        d=active_view('LIVE',sources,cfg,{},t,{'mode':'LIVE'},weekly=high)
        self.assertEqual(d['active_plan']['id'],'l')
        self.assertEqual(d['high_soc']['planned_window']['end'],t+900)
        self.assertIsNone(d['high_soc']['last_reached'])
        cfg['enabled']['battery_ai']=False
        self.assertFalse(active_view('LIVE',sources,cfg,{},t,{'mode':'LIVE'},weekly=high)['active_plan']['available'])

    def test_real_bms_limits_and_missing(self):
        t=epoch(2);s,o=fixtures(t);a=observation(s,t,o,{},None,'STOP')
        r=bms(s,t,a)
        self.assertAlmostEqual(r['charge_kw'],51*52.1/1000)
        self.assertAlmostEqual(r['discharge_kw'],800*52.1/1000)
        self.assertEqual(bms(s,t+181,a),{})
        s['sensor.deye_stridac_battery']['attributes'].pop('BMS Max Discharging Current')
        self.assertIsNone(bms(s,t,a)['discharge_kw'])

class DashboardBrowser(unittest.TestCase):
    def test_actual_directions_dynamic_modules_and_no_candidate(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (1600,390):
                page=browser.new_page(viewport={'width':width,'height':1000})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<energie-ai-sim-panel-v1400></energie-ai-sim-panel-v1400>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{const el=document.querySelector('energie-ai-sim-panel-v1400'),t=Date.now()/1000,m=w=>({w,reported:t}),s=value=>({value,reported:t});window.el=el;window.payload={row:{ts:t,status:'SIMULACE',notes:[],stop:'samostatný profil',actual_energy:{ts:t,roles:{pv:true,car:true,heater:true,pump_power:true},meters:{pv:m(3000),grid:m(-1000),house:m(700),battery:m(-1800),car:m(0),heater:m(1500),pump_power:m(null)},states:{soc:s(72),water:s(56),water2:s(49),heater_switch:s('on'),pump_switch:s('on'),carsoc:s(58)}}},energy_statistics:{periods:[{id:'dnes',flows:{pv_kwh:{kwh:3},battery_charge_dc_kwh:{kwh:2}}}],roles:{}},dashboard:{active_plan:{available:false,mode:'STOP',plan:{}},timeline:[],bms:{charge_kw:5,discharge_kw:10},high_soc:{target:99,enabled:true,next_due:t+900}},windows:[{mode:'sell',start:t,end:t+900}],calendar_days:[]};el.d=payload;el.live={mode:'STOP'};el.page=1;el.draw()}""")
                visible=page.locator('.flow-map svg:visible')
                self.assertEqual(visible.count(),1)
                self.assertEqual(visible.locator('[data-flow-node]').count(),8)
                for k,direction in (('pv','to-bus'),('grid','from-bus'),('battery','from-bus'),('heater','from-bus')):
                    self.assertEqual(visible.locator('[data-flow-role='+k+']').get_attribute('data-flow-direction'),direction)
                self.assertEqual(visible.locator('[data-flow-role=car]').get_attribute('data-flow-state'),'idle')
                self.assertEqual(visible.locator('[data-flow-role=pump_power]').get_attribute('data-flow-state'),'unknown')
                self.assertEqual(visible.locator('[data-flow-role=thermal]').get_attribute('data-flow-state'),'active')
                self.assertIn('Nenaplánováno',page.locator('.flow-side').inner_text())
                self.assertNotIn('Kandidát plánovače',page.locator('#body').inner_text())
                self.assertNotIn('kandidát z měření',page.locator('#body').inner_text())
                self.assertEqual(page.locator('.energy-stats-table').count(),1)
                self.assertNotIn('Ekonomická hodnota a cenové špičky',page.locator('#body').inner_text())
                page.locator('#vehicle-icon').click()
                self.assertIn('Auto EQV',visible.locator('[data-flow-node=car]').text_content())
                page.evaluate("""()=>{payload.row.actual_energy.meters.grid.w=500;payload.row.actual_energy.meters.battery.w=1000;payload.row.actual_energy.roles={pv:true};el.draw()}""")
                self.assertEqual(visible.locator('[data-flow-node]').count(),4)
                self.assertEqual(visible.locator('[data-flow-role=grid]').get_attribute('data-flow-direction'),'to-bus')
                self.assertEqual(visible.locator('[data-flow-role=battery]').get_attribute('data-flow-direction'),'to-bus')
                page.emulate_media(reduced_motion='reduce')
                self.assertEqual(visible.locator('.flow-motion:visible').count(),0)
                page.evaluate("""()=>{el.measurementError='offline';el.draw()}""")
                self.assertEqual(visible.locator('[data-flow-state=active]').count(),0)
                self.assertFalse(errors,errors);page.close()
            browser.close()
