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
                page.route('https://sea.test/**',lambda route:route.fulfill(status=200,content_type='text/html',body='<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>'))
                page.goto('https://sea.test/')
                page.evaluate("()=>localStorage.clear()")
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405'),t=Date.now()/1000,m=w=>({w,reported:t}),s=value=>({value,reported:t});window.el=el;window.payload={row:{ts:t,status:'SIMULACE',notes:[],stop:'samostatný profil',actual_energy:{ts:t,roles:{pv:true,car:true,heater:true,pump_power:true},meters:{pv:m(3000),grid:m(-1000),house:m(700),battery:m(-1800),car:m(0),heater:m(1500),pump_power:m(null)},states:{soc:s(72),water:s(56),water2:s(49),heater_switch:s('on'),pump_switch:s('on'),carsoc:s(58)}}},energy_statistics:{periods:[{id:'dnes',flows:{pv_kwh:{kwh:3},battery_charge_dc_kwh:{kwh:2}}}],roles:{}},dashboard:{active_plan:{available:false,mode:'STOP',plan:{}},timeline:[],bms:{charge_kw:5,discharge_kw:10,reported:t},high_soc:{target:99,enabled:true,next_due:t+900}},windows:[{mode:'sell',start:t,end:t+900}],calendar_days:[]};el.d=payload;window.saved={version:1,profiles:{desktop:{},mobile:{}}};window.rev=3;window.posts=[];el.live={mode:'STOP',layout:saved,layout_revision:rev};el.h={callApi:async(m,u,b)=>{if(m==='POST'){posts.push(b);if(b.expected!==rev)throw Error('conflict');saved=structuredClone(b.layout);return {layout:saved,layout_revision:++rev}}return u.endsWith('health')?{stages:{}}:u.endsWith('control')?{mode:'STOP',settings:{},layout:saved,layout_revision:rev}:payload}};el.page=1;el.draw()}""")
                visible=page.locator('.flow-map svg:visible')
                self.assertEqual(visible.count(),1)
                self.assertEqual(visible.locator('[data-flow-node]').count(),8)
                self.assertEqual(visible.locator('[data-flow-node=battery] [data-soc-bar]').count(),1)
                self.assertAlmostEqual(float(visible.locator('[data-soc-bar] rect').nth(1).get_attribute('width')),76.32)
                self.assertEqual(visible.locator('[data-flow-node=pump_power] .flow-label').count(),2)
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
                self.assertEqual(visible.locator('[data-vehicle-art=eqv]').count(),0)
                page.locator('#vehicle-icon').click()
                page.get_by_text('Uloženo pro PC i mobil.').wait_for()
                self.assertIn('Auto EQV',visible.locator('[data-flow-node=car]').text_content())
                self.assertEqual(visible.locator('[data-vehicle-art=eqv] image[data-photo=black-eqv]').count(),1)
                self.assertEqual(page.evaluate("saved.vehicle_icon"),'eqv')
                self.assertEqual(page.evaluate("posts[0].command"),'layout_save')
                self.assertEqual(page.evaluate("()=>localStorage.getItem('smart-energy-ai.vehicle-icon')"),None)
                page.evaluate("()=>{el.vehicleIcon=null;localStorage.setItem('smart-energy-ai.vehicle-icon','generic');el.draw()}")
                self.assertEqual(visible.locator('[data-vehicle-art=eqv]').count(),1)
                self.assertGreater(len(visible.locator('[data-photo=black-eqv]').get_attribute('href')),19000)
                self.assertTrue(page.locator('.flow-layout').evaluate("e=>e.scrollWidth<=e.clientWidth+2"))
                self.assertTrue(page.locator('.flow-side').evaluate("e=>e.getBoundingClientRect().right<=e.closest('.flow-dashboard').getBoundingClientRect().right+1"))
                self.assertTrue(visible.locator('[data-flow-node=car]').evaluate("""n=>{const ring=n.querySelector('.flow-ring').getBBox(),art=n.querySelector('.flow-icon').getBBox(),y=Number(n.querySelector('.flow-icon').getAttribute('transform').match(/translate\\(0 (-?\\d+)\\)/)[1]);return art.x>=ring.x&&art.x+art.width<=ring.x+ring.width&&art.y+y>=ring.y&&art.y+art.height+y<=ring.y+ring.height}"""))
                self.assertTrue(visible.locator('[data-flow-node=car]').evaluate("""n=>{const art=n.querySelector('.flow-icon').getBoundingClientRect(),label=n.querySelector('.flow-label').getBoundingClientRect();return art.bottom<=label.top+1}"""))
                # Render the actual component with synthetic data, not a reconstruction.
                import base64
                # Keep the 390px mobile width; extend only the evidence viewport
                # so the screenshot includes the full BMS panel instead of blank clipping.
                if width==390:
                    page.set_viewport_size({'width':390,'height':1800})
                jpg=page.locator('.flow-dashboard').screenshot(type='jpeg',quality=60,animations='disabled')
                if width==390:
                    page.set_viewport_size({'width':390,'height':1000})
                encoded=base64.b64encode(jpg).decode('ascii')
                # Playwright/tee may leave the output pipe nonblocking. Write each
                # complete chunk with retry instead of failing the functional test on EAGAIN.
                import select
                import sys
                for i in range(0,len(encoded),1500):
                    pending=f'FIX140_DASHBOARD_JPEG {width} {i//1500} {encoded[i:i+1500]}\n'.encode('ascii')
                    while pending:
                        try:
                            pending=pending[os.write(sys.stdout.fileno(),pending):]
                        except BlockingIOError:
                            if not select.select([], [sys.stdout.fileno()], [], 10)[1]:
                                raise TimeoutError('Screenshot log pipe unavailable')
                page.locator('#vehicle-icon').click()
                page.wait_for_function("saved.vehicle_icon==='generic' && !el.vehicleIconBusy")
                self.assertEqual(visible.locator('[data-vehicle-art=eqv]').count(),0)
                page.evaluate("()=>{el.vehicleIcon=null;localStorage.setItem('smart-energy-ai.vehicle-icon','eqv');el.draw()}")
                self.assertEqual(visible.locator('[data-vehicle-art=eqv]').count(),0)
                # A pre-upgrade browser preference is migrated once only when
                # no central choice exists; central always wins thereafter.
                page.evaluate("()=>{delete saved.vehicle_icon;el.live.layout=structuredClone(saved);el.vehicleMigrationAttempted=false;el.draw()}")
                page.wait_for_function("saved.vehicle_icon==='eqv' && !el.vehicleIconBusy")
                self.assertIsNone(page.evaluate("()=>localStorage.getItem('smart-energy-ai.vehicle-icon')"))
                self.assertEqual(visible.locator('[data-photo=black-eqv]').count(),1)
                page.evaluate("()=>{payload.row.actual_energy.roles={pv:true,heater:true};el.draw()}")
                self.assertEqual(visible.locator('[data-flow-node=heater]').count(),1)
                self.assertEqual(visible.locator('[data-flow-node=pump_power], [data-flow-node=water2]').count(),0)
                self.assertNotIn('Cirkulace:',page.locator('article').filter(has_text='Stav automatizací').inner_text())
                page.evaluate("""()=>{payload.row.actual_energy.meters.grid.w=500;payload.row.actual_energy.meters.battery.w=1000;payload.row.actual_energy.roles={pv:true};el.draw()}""")
                self.assertEqual(visible.locator('[data-flow-node]').count(),4)
                self.assertEqual(visible.locator('[data-flow-role=grid]').get_attribute('data-flow-direction'),'to-bus')
                self.assertEqual(visible.locator('[data-flow-role=battery]').get_attribute('data-flow-direction'),'to-bus')
                page.emulate_media(reduced_motion='reduce')
                self.assertEqual(visible.locator('.flow-motion:visible').count(),0)
                # Actual refresh failure, without calling draw manually.
                page.evaluate("""async()=>{el.h={callApi:async(m,u)=>{if(u.endsWith('health'))return {stages:{}};if(u.endsWith('control'))return {mode:'STOP',settings:{}};throw Error('offline')}};await el.refresh()}""")
                self.assertEqual(visible.locator('[data-flow-state=active]').count(),0)
                self.assertEqual(visible.locator('[data-soc-bar]').count(),0)
                page.evaluate("""async()=>{const t=Date.now()/1000;payload.row.ts=t;payload.row.actual_energy.ts=t;payload.row.actual_energy.meters.grid.reported=t-181;payload.row.actual_energy.meters.battery.reported=t;el.h={callApi:async(m,u)=>u.endsWith('health')?{stages:{}}:u.endsWith('control')?{mode:'STOP',settings:{}}:payload};await el.refresh()}""")
                self.assertEqual(visible.locator('[data-flow-role=grid]').get_attribute('data-flow-state'),'unknown')
                self.assertEqual(visible.locator('[data-flow-role=battery]').get_attribute('data-flow-state'),'active')
                self.assertFalse(errors,errors);page.close()
            browser.close()

    def test_active_plan_identity_and_chart_no_fallback(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1450,'height':1000})
            page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
            page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405'),t=Date.now()/1000,plan={created:t-60,horizon_end:t+900,windows:[{start:t,end:t+900,mode:'charge',power:2,end_soc:99}]};window.el=el;window.plan=plan;el.live={mode:'LIVE',plan_id:'p',plan:structuredClone(plan),mode_config:{enabled:{battery_ai:true}}};el.d={row:{ts:t},dashboard:{active_plan:{available:true,id:'p',mode:'LIVE',plan},high_soc:{target:99,enabled:true},timeline:[]},calendar_days:[{date:'2026-12-09',start:t-900,end:t+1800,slots:[{start:t-900,end:t,price:2000,tariff:'NT'},{start:t,end:t+900,price:4000,tariff:'VT'},{start:t+900,end:t+1800,price:null,tariff:null}]}],plan_history:[{date:'2026-12-09',sources:{candidate:{display_windows:[{start:t,end:t+900,mode:'sell',power:4}]}}}]};el.q('#body').innerHTML='<div id="chart"></div>';el.chart(0,'#chart')}""")
            chart=page.locator('#chart')
            self.assertEqual(chart.locator('[data-band=Aktuální]').count(),1)
            self.assertIn('Zapnuto – aktivní plán',chart.inner_text())
            page.evaluate("""()=>{el.live.plan.windows=[{end_soc:99,power:2,mode:'charge',end:plan.windows[0].end,start:plan.windows[0].start}];el.chart(0,'#chart')}""")
            self.assertEqual(chart.locator('[data-band=Aktuální]').count(),1)
            for js in ("el.live.plan_id='other'","el.live.mode='STOP'","el.live.mode='LIVE';el.live.plan_id='p';el.d.row.ts-=181"):
                page.evaluate("()=>{"+js+";el.chart(0,'#chart')}")
                self.assertEqual(chart.locator('[data-band=Aktuální]').count(),0)
                self.assertIn('Bez aktuálního plánu',chart.inner_text())
            browser.close()
