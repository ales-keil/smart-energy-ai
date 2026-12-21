"""Synthetic panel and physical decision regressions, without HA writes."""
import unittest
from types import SimpleNamespace
import test_native_120
from test_tuv_simulation_140 import frame
from energie_ai_sim.connections import guard,proposed,thermal,apply_thermal,module_count
from energie_ai_sim.tuv_control import decide
from energie_ai_sim.tuv_forecast import observe
from energie_ai_sim.tuv_config import validate
from energie_ai_sim.fields import FIELDS,MAPPED
from energie_ai_sim.adapter import mapping
from energie_ai_sim.setup_sources import selectable
from energie_ai_sim.energy_history import chart,evidence
from energie_ai_sim.actual_energy import observation

class Connections(unittest.TestCase):
    def test_limit_and_restore(self):
        old={'modules':True,'entities':{'cell1':'sensor.a','cell15':'sensor.b'}}
        self.assertEqual(len(FIELDS['modules']),15)
        self.assertEqual(module_count(old),15)
        form=dict(revision='a',rows=[],solar='',thermal=thermal(old))
        for count in (0,16,1.5,False):
            with self.assertRaises(ValueError):proposed(old,form,dict(revision='a',count=count))
        with self.assertRaises(ValueError):proposed(old,form,dict(revision='b'))
        o,_=proposed(old,form,dict(revision='a',count=1))
        self.assertEqual(set(mapping(o).values()),{'sensor.a'})
        self.assertEqual(o['entities'],old['entities'])
        self.assertIn('sensor.b',mapping(dict(o,module_count=15)).values())

    def test_local_guard(self):
        live=SimpleNamespace(data=dict(mode='LIVE'),closing=False,corrupt=False,backup_busy=False,maintenance_fault=False,
            restart_pending=False,co=SimpleNamespace(configuration_pending=False),pending=None,
            mode_config=lambda:dict(enabled={'auto_nt':True,'house_nt':True}))
        guard(live,{'carrange','solar'})
        guard(live,{'summer','plug'})
        live.data['action']={'owners':['auto_nt']}
        with self.assertRaisesRegex(ValueError,'Auto NT') as e:guard(live,{'plug'})
        self.assertNotIn('Domácnost',str(e.exception))
        live.data['tuv_owned']={'b1':{}}
        with self.assertRaises(ValueError):guard(live,{'heater_switch'})

    def test_vehicle_info_is_not_physical_power(self):
        self.assertTrue(selectable('caractive','binary_sensor.active',{},'on'))
        self.assertFalse(selectable('carrange','sensor.w',{'unit_of_measurement':'W'}))
        states={MAPPED['carrange']:dict(reported=100,state='238',attributes={'unit_of_measurement':'km'})}
        obs=observation(states,100,dict(vehicle=True,entities={'carrange':'sensor.range'}),{},None,'STOP')
        self.assertEqual(obs['states']['carrange']['value'],238)
        self.assertIsNone(obs['meters']['car']['w'])

    def test_activity_evidence(self):
        rows=[dict(t=t,values={'spot':dict(scope='a',v=-.25,reported=t),'nt':dict(scope='a',v=1,reported=t)}) for t in (0,60)]
        cols=('spot','nt','car')
        self.assertEqual(chart({k:evidence(rows,k) for k in cols},0,180,cols)[0][1:4],[-.25,1,None])
        self.assertEqual(chart({k:evidence(rows,k) for k in cols},0,180,cols)[2][1:4],[None]*3)

    def test_small_exports_are_not_sales(self):
        from energie_ai_sim.energy_history import metric
        for watts in (0,1,99,100,101):
            rows=[dict(t=t,values={'grid':dict(scope='a',v=-watts/1000,reported=t)}) for t in (0,60)]
            points,segs=evidence(rows,'grid')
            self.assertEqual(points[0][1],0 if watts<100 else -watts/1000)
            self.assertAlmostEqual(metric(points,segs,0,60,True)['negative_kwh'],0 if watts<100 else watts/60000,places=6)

    def test_quick_water_independent_of_automation(self):
        s,t,o,cfg,_=frame(62,38)
        o.update(tuv_simple=True)
        q=validate(o);ob=observe(s,t,o,cfg)
        ctl=dict(b1_enabled=False,b2_mode='Vypnuto')
        def check(a,b,req='quick_b2',**changes):
            x=decide(q,dict(ob,**changes),ctl,{req:t+60},t)
            self.assertEqual((x['b1'],x['pump']),(a,b))
        check(True,False,'quick_b1',grid_kw=1)
        check(True,False)
        check(True,True,heater_on=True)
        check(False,False,heater_on=True,t2=q['tuv_b2_target'])
        check(False,False,available=False)
        check(False,False,battery_kw=1)
        q['tuv_b2_type']='element'
        check(False,True)
        self.assertFalse(decide(q,ob,ctl,{'quick_b2':t},t)['pump'])

    def test_element_sequence(self):
        s,t,o,cfg,_=frame(52,42)
        o.update(tuv_simple=True,tuv_b2_type='element',tuv_pump_w=2200)
        q=validate(o);ob=observe(s,t,o,cfg)
        ctl=dict(b1_enabled=True,b2_mode='Teploty')
        def check(a,b,**changes):
            x=decide(q,dict(ob,**changes),ctl,{},t)
            self.assertEqual((x['b1'],x['pump']),(a,b))
        check(True,False,available_kw=6)
        check(True,False,available_kw=3,heater_on=True)
        check(True,True,available_kw=6,heater_on=True)
        check(False,True,t1=70,available_kw=3)
        check(False,False,t1=70,t2=60)
        check(False,False,available_kw=6,battery_kw=1)
        check(False,False,available=False)
        check(False,False,grid_kw=1)

    def test_short_form_pump(self):
        s,t,old,cfg,_=frame(58,38)
        o=dict(entities=old['entities'],summer=True)
        apply_thermal(o,dict(thermal(o),tuv_enabled=True,tuv_hydraulic_confirmed=True,tuv_house_includes=True))
        q=validate(o);ob=observe(s,t,o,cfg)
        ctl=dict(b1_enabled=True,b2_mode='Teploty')
        def result(**change):return decide(q,dict(ob,**change),ctl,{'stable':{'b1':40,'both':40}},t)
        self.assertTrue(result()['b1'])
        self.assertFalse(result()['pump'])
        self.assertTrue(result(heater_on=True)['pump'])
        self.assertFalse(result(heater_on=True,pump_on=True,t1=50)['pump'])
        self.assertFalse(result(heater_on=True,pump_on=True,t2=55)['pump'])

    def test_solar_reservation(self):
        from energie_ai_sim.tuv_control import protected_soc
        config=dict(min_soc=30,kapacita=20,ucinnost_cyklu=80)
        q=dict(summer_soc=45)
        plan=dict(windows=[dict(start=0,end=3600,power=4,mode='sell')])
        self.assertEqual(protected_soc(config,q,plan,0),55)
        self.assertEqual(protected_soc(config,q,plan,3600),45)

    def test_independent_energy_balance(self):
        from test_tuv_simulation_140 import TuvSimulation
        s,t,o,cfg,p=frame(50,40,pv=6,grid=-5)
        o.update(tuv_simple=True,tuv_b2_type='element',tuv_pump_w=2000)
        result=TuvSimulation().run_thermal(s,t,o,cfg,p)
        self.assertTrue(result['complete'])
        self.assertAlmostEqual(result['heat_balance_error_kwh'],0)
        self.assertEqual(result['transfer_kwh'],0)
        self.assertTrue(any(x['pump_kwh'] and x['heater_kwh'] for x in result['slots']))

class ConnectionBrowser(unittest.TestCase):
    def test_panel_mapping_and_drag(self):
        import os
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1400,'height':1000})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content('<smart-energy-ai-panel-v1410></smart-energy-ai-panel-v1410>')
            page.add_script_tag(path='custom_components/energie_ai_sim/frontend/panel.js')
            page.evaluate("""q=>{
            const e=window.e=document.querySelector('smart-energy-ai-panel-v1410');
            const fields=Array.from({length:15},(_,i)=>({key:'cell'+(i+1),group:'modules',choices:[],chosen:'',suggested:[]}));
            fields.push({key:'pump_switch',group:'summer',chosen:'',choices:[],suggested:[]},
                        {key:'carrange',group:'vehicle',chosen:'',choices:['sensor.test_range'],suggested:['sensor.test_range']});
            e.page=4;e.live={mode:'LIVE'};e.h={callApi:async(m,url,body)=>{
              if(body.command==='connection_save')window.saved=body;
              return {rows:fields,thermal:q,groups:{vehicle:true,modules:true,summer:false},count:1,sources:{},revision:'a'}
            }};e.refresh=async()=>{};e.mappingPage()}""",thermal({}))
            page.locator('#edit-connections').click()
            page.locator('summary').filter(has_text='Bateriové moduly').first.click()
            self.assertEqual(page.locator('[data-source^=cell]:visible').count(),1)
            page.locator('#module-count').select_option('15')
            self.assertEqual(page.locator('[data-source^=cell]:visible').count(),15)
            page.locator('summary').filter(has_text='Údaje z auta').first.click()
            page.locator('.proposal').click()
            page.locator('#edit-links [type=submit]').click()
            page.wait_for_function('window.saved?.count===15')
            self.assertEqual(page.evaluate('window.saved.changes'),{'carrange':'sensor.test_range'})
            page.evaluate("""()=>{
             const t=Date.now()/1000;
             e.page=1;e.d={row:{ts:t,actual_energy:{ts:t,roles:{car:true},states:{
             plug:{value:'EV Connected',reported:t},carrange:{value:212,reported:t,unit:'km'}}}}};
             e.q('#body').innerHTML=e.energyFlowBlock();e.bindFlowDrag()
            }""")
            node=page.locator('.flow-desktop [data-flow-node=car]')
            edge=page.locator('.flow-desktop [data-flow-role=car]')
            self.assertIn('Připojeno',node.text_content())
            self.assertIn('212 km',node.text_content().replace('\xa0',' '))
            d=edge.get_attribute('d');xy=node.get_attribute('transform')
            box=node.bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
            page.mouse.move(x,y);page.mouse.down();page.mouse.move(x-35,y-30,steps=4);page.mouse.up()
            self.assertNotEqual(node.get_attribute('transform'),xy)
            self.assertNotEqual(edge.get_attribute('d'),d)
            self.assertNotIn('NaN',edge.get_attribute('d'))
            page.evaluate("""()=>{
             const start=1700000000,at=start+43200;
             e.d={calendar_days:[{date:'D',start,end:start+86400,tariff_segments:[{start,end:at+600,tariff:'NT'}]}],
             plan_history:[{date:'D',observations:[{at,soc:42}]}]};
             e.q('#body').innerHTML=e.socDetail({plan:{windows:[{end:at,end_soc:55}]}});e.bindSoc()
            }""")
            graph=page.locator('[data-soc-chart]')
            box=graph.bounding_box()
            page.mouse.move(box['x']+box['width']*292/565,box['y']+box['height']/2)
            for label in ('NT','42','55'):self.assertIn(label,page.locator('[data-soc-readout]').text_content())
            self.assertTrue(page.locator('[data-cursor]').get_attribute('d'))
            page.evaluate("""()=>{
             window.calls=[];
             e.live={mode:'LIVE',register_issues:[{entity:'number.test',was:33,at:1,expected:99,actual:25,operation:'retry',token:'abc'}],
             tuv:{enabled:true,hardware_confirmed:true,config:{tuv_b2_type:'pump'}}};
             e.q('#body').innerHTML=e.registerWarnings()+e.quickWater(e.live);
             e.tuvAction=e.control=(cmd,args)=>calls.push([cmd,args]);
             e.bindModeToggles();e.bindRepairs()
            }""")
            page.locator('[data-quick-water=quick_b1]').click()
            page.locator('[data-quick-water=quick_b2]').click()
            page.locator('[data-repair]').click()
            self.assertEqual(page.evaluate('window.calls'),[['quick_b1',{'value':True}],['quick_b2',{'value':True}],['repair_register',{'token':'abc'}]])
            self.assertFalse(errors,errors)
            browser.close()
