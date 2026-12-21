"""FIX-140-08: evidence, calendar, legacy partitions and one actual table."""
import copy
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from test_live_110 import DEFAULT,fixtures,epoch
from energie_ai_sim.actual_energy import observation,update_flows,statistics,allocations,period
from energie_ai_sim.engine import site_stats as site,energy_accounts
from energie_ai_sim.compare import POWER
from energie_ai_sim.fields import MAPPED
from energie_ai_sim.journal import Journal,unpack
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.mode_coordinator import DEFAULT as MODES

def meter(w,t,scope='x'):
    return dict(w=w,reported=t,scope=scope,configured=True)

def obs(t,grid=3000,battery=-1800,house=1000,pv=0,car=500,heater=700,pump=20,purpose=None):
    values=dict(grid=grid,battery=battery,house=house,pv=pv,car=car,heater=heater,pump_power=pump)
    return dict(ts=t,meters={k:meter(v,t,k) for k,v in values.items()},roles={k:True for k in values},purpose=purpose,tariff_source='measured')

def raw(t,e,tariff='on',changed=None,price=-500):
    return dict(time=t,grid_w=e['meters']['grid']['w'],grid_unit='W',grid_reported=t,
                tariff=tariff,tariff_reported=t,tariff_changed=changed,nt=3.5,vt=6.,
                sell=price,sell_reported=t,sell_unit='Kč/MWh',energy_evidence=e)

def feed(l,t,e,**kw):
    update_flows(l,e);site.update(l,raw(t,e,**kw))

class ActualEnergy(unittest.TestCase):
    def test_import_purpose_tariff_and_no_double_count(self):
        t=epoch(2);l={}
        p=dict(category='automation',run_id='r',plan_id='p',start=t,end=t+3600)
        feed(l,t,obs(t,purpose=p))
        feed(l,t+60,obs(t+60,purpose=p))
        feed(l,t+90,obs(t+90,purpose=p),tariff='off',changed=t+60)
        day=l['days'][site.local_day(t).isoformat()]
        self.assertAlmostEqual(day['import_kwh'],.075)
        self.assertAlmostEqual(day['import_nt_kwh'],.05)
        self.assertAlmostEqual(day['import_vt_kwh'],.025)
        self.assertAlmostEqual(day['import_purpose']['automation'],.05)
        self.assertAlmostEqual(day['import_purpose']['other'],.025)
        self.assertAlmostEqual(sum(day['import_purpose'].values()),day['import_kwh'])
        self.assertAlmostEqual(day['cost'],.05*3.5+.025*6)
        self.assertAlmostEqual(day['tariff_costs']['nt'],.175)
        self.assertAlmostEqual(day['tariff_costs']['vt'],.15)
        self.assertAlmostEqual(sum(x['cost'] for k,x in day['purpose_costs'].items() if k!='legacy'),day['cost'])
        self.assertAlmostEqual(day['purpose_costs']['automation']['cost'],(.05*3.5+.025*6)*2/3)
        self.assertAlmostEqual(day['tariff_sources']['measured'],.075)
        self.assertAlmostEqual(day['flows']['house_kwh']['kwh'],.025)
        self.assertAlmostEqual(day['flows']['car_kwh']['kwh'],.0125)
        self.assertAlmostEqual(day['flows']['battery_charge_dc_kwh']['kwh'],.045)
        self.assertAlmostEqual(day['flows']['battery_discharge_dc_kwh']['kwh'],0.)
        summary=statistics(l,{},t+90)
        self.assertEqual([x['id'] for x in summary['periods']],['dnes','1','7','30','60','celkem'])
        self.assertIsNone(summary['periods'][-1]['import_kwh'])

    def test_reserve_and_ambiguous_intervals(self):
        t=epoch(2);p=dict(category='reserve',run_id='r',plan_id='p',start=t,end=t+3600)
        a=obs(t,purpose=p);b=obs(t+60,purpose=p)
        self.assertAlmostEqual(allocations(dict(t=t,evidence=a),dict(t=t+60,evidence=b),t,t+60,.05)['reserve'],1/30)
        for changed in (obs(t+60,pv=500,purpose=p),obs(t+60,purpose=None),obs(t+60,purpose=dict(p,run_id='new')),obs(t+60,battery=0,purpose=p)):
            r=allocations(dict(t=t,evidence=a),dict(t=t+60,evidence=changed),t,t+60,.05)
            self.assertEqual(r['unknown'],.05)
        b['meters']['battery']['reported']=t
        self.assertEqual(allocations(dict(t=t,evidence=a),dict(t=t+60,evidence=b),t,t+60,.05)['unknown'],.05)

    def test_signed_flow_dst_duplicate_gap_mapping_and_missing(self):
        tz=site.TZ;t=dt.datetime(2026,10,24,23,59,30,tzinfo=tz).timestamp();l={}
        a=obs(t,grid=-1000,battery=-1000,house=600)
        feed(l,t,a)
        b=obs(t+60,grid=-1000,battery=1000,house=600)
        b['meters']['car']['w']=None
        feed(l,t+60,b)
        before=copy.deepcopy(l)
        feed(l,t+60,b);self.assertEqual(l,before)
        day1,day2=sorted(l['days'])
        self.assertAlmostEqual(l['days'][day1]['flows']['battery_charge_dc_kwh']['kwh'],1/240)
        self.assertAlmostEqual(l['days'][day2]['flows']['battery_discharge_dc_kwh']['kwh'],1/240)
        self.assertLess(l['days'][day2]['revenue'],0)
        self.assertNotIn('car_kwh',l['days'][day2]['flows'])
        c=obs(t+200,grid=-1000,battery=1000)
        feed(l,t+200,c)
        self.assertEqual(l['days'][day2]['flows']['battery_discharge_dc_kwh']['seconds'],30)
        d=obs(t+230,grid=-1000,battery=1000)
        d['meters']['battery']['scope']='new'
        feed(l,t+230,d)
        self.assertEqual(l['days'][day2]['flows']['battery_discharge_dc_kwh']['seconds'],30)
        end=dt.datetime(2026,10,26,0,0,tzinfo=tz).timestamp()
        s=statistics(l,{},end)
        self.assertEqual(s['periods'][1]['span_seconds'],25*3600)
        self.assertEqual(s['periods'][1]['flows']['battery_discharge_dc_kwh']['coverage'],.03)

    def test_legacy_and_missing_price(self):
        old=dict(site.blank(),seconds=3600,import_kwh=10,import_nt_kwh=10,cost=35,export_kwh=2,revenue=4)
        q=period([old],3600)
        self.assertEqual(q['purpose']['unknown'],10)
        self.assertIsNone(q['tariff_cost']['nt']['known'])
        self.assertEqual(q['tariff_cost']['legacy_unallocated'],35)
        self.assertEqual(q['purpose_cost']['legacy_unallocated'],35)
        self.assertIsNone(q['purpose_cost']['unknown']['known'])
        self.assertEqual(q['tariff_sources']['legacy'],10)
        self.assertIsNone(q['flows']['house_kwh']['kwh'])
        self.assertEqual(q['net'],-31)
        self.assertNotIn('import_purpose',old)
        self.assertIsNone(period([],3600)['cost'])
        self.assertIsNone(period([dict(old,unpriced_import_kwh=1)],3600)['net'])
        self.assertEqual(period([dict(old,unpriced_import_kwh=1)],3600)['known_net'],-31)

    def test_no_sim_attribution_and_optional_measurements(self):
        t=epoch(2);states,opts=fixtures(t);opts['paired']=False;opts['wallbox']=True
        opts['summer']=True;opts['tuv_enabled']=True
        opts['entities'].update(heater='sensor.heater',pump_switch='switch.pump',water2='sensor.water2')
        states[MAPPED['heater']]=dict(state='1.5',reported=t,attributes={'unit_of_measurement':'kW'})
        states[MAPPED['pump_switch']]=dict(state='on',reported=t,attributes={})
        approved={'id':'p','plan':{'windows':[{'mode':'charge','start':t-60,'end':t+60,'reserve_charge':True}]}}
        live=dict(mode='LIVE',phase='run',action='charge',run_id='r',plan_id='p',owners=['battery_ai'],recovery_pending=True)
        a=observation(states,t,opts,live,approved,'SIM')
        self.assertIsNone(a['purpose'])
        self.assertEqual(a['meters']['heater']['w'],1500)
        self.assertIsNone(a['meters']['pump_power']['w'])
        self.assertEqual(a['states']['pump_switch']['value'],'on')
        b=observation(states,t,opts,live,approved,'LIVE')
        self.assertEqual(b['purpose']['category'],'reserve')
        self.assertIsNone(observation(states,t,opts,dict(live,phase='restore'),approved,'LIVE')['purpose'])
        self.assertIsNone(observation(states,t,opts,dict(live,error='fault'),approved,'LIVE')['purpose'])
        live['owners'].append('auto_nt')
        self.assertIsNone(observation(states,t,opts,live,approved,'LIVE')['purpose'])

    def test_actual_live_run_with_recovery_snapshot(self):
        from energie_ai_sim.monitoring import get
        with tempfile.TemporaryDirectory() as d:
            t=epoch(2);states,opts=fixtures(t);opts['paired']=False
            j=Journal(d,opts);j.local_settings,j.mode_config,_=activate(j,DEFAULT,MODES)
            j.runtime_mode='LIVE'
            j.live_context=dict(mode='LIVE',phase='run',action='charge',run_id='r',plan_id='p',
                                owners=['battery_ai'],recovery_pending=True)
            j.live_plan=dict(id='p',plan=dict(windows=[dict(start=t-30,end=t+900,mode='charge',reserve_charge=True)]))
            for key,w in (('grid',3000),('battery',-1800),('house',1000),('pv',0)):
                self.assertIn(key,opts['entities'])
                states[POWER[key]]=dict(state=str(w),reported=t,attributes={'unit_of_measurement':'W'})
            j.tick(copy.deepcopy(states),t)
            for x in states.values():x['reported']=t+30
            result=j.tick(copy.deepcopy(states),t+30)
            self.assertEqual(result['row']['actual_energy']['purpose']['category'],'reserve')
            with j.storage.transaction() as db:
                row=get(db,'site_ledger',{})['days'][site.local_day(t).isoformat()]
                self.assertAlmostEqual(row['import_purpose']['reserve'],1/60)
                self.assertAlmostEqual(row['import_purpose']['other'],1/120)
                self.assertAlmostEqual(sum(row['import_purpose'].values()),row['import_kwh'])
            # Same stale LIVE context in STOP must not classify a new interval.
            j.runtime_mode='STOP'
            for x in states.values():x['reported']=t+60
            result=j.tick(copy.deepcopy(states),t+60)
            self.assertIsNone(result['row']['actual_energy']['purpose'])
            with j.storage.transaction() as db:
                row=get(db,'site_ledger',{})['days'][site.local_day(t).isoformat()]
                self.assertAlmostEqual(row['import_purpose']['unknown'],.025)

    def test_tariff_source_manual_and_physical(self):
        from energie_ai_sim.actual_energy import tariff_source
        from energie_ai_sim.engine import nt_baterie as n
        t=epoch(2)
        raw_state={n.NT:dict(state='on',reported=t)}
        confirmed=dict(t=t,tariff='on')
        self.assertEqual(tariff_source(raw_state,confirmed,{'entities':{'nt':'binary_sensor.test'}}),'measured')
        self.assertEqual(tariff_source(raw_state,confirmed,{'hdo_source':'manual'}),'manual_schedule')
        self.assertEqual(tariff_source(raw_state,confirmed,{}),'schedule')
        self.assertEqual(tariff_source(raw_state,dict(confirmed,tariff=None),{}),'unknown')
        l={};a=obs(t);b=obs(t+30)
        a['tariff_source']=b['tariff_source']='manual_schedule'
        feed(l,t,a);feed(l,t+30,b)
        q=statistics(l,{},t+30)['periods'][0]
        self.assertEqual(q['tariff_sources']['manual_schedule'],.025)
        self.assertEqual(q['tariff_sources']['measured'],0.)

    def test_journal_stop_low_restart_and_export(self):
        from energie_ai_sim.monitoring import get
        from energie_ai_sim.data_backup import maintenance
        with tempfile.TemporaryDirectory() as d:
            t=epoch(2);states,opts=fixtures(t);opts['paired']=False
            j=Journal(d,opts);j.local_settings,j.mode_config,_=activate(j,dict(DEFAULT,logovani='LOW'),MODES)
            j.runtime_mode='STOP'
            j.tick(copy.deepcopy(states),t)
            for x in states.values():x['reported']=t+30
            result=j.tick(copy.deepcopy(states),t+30)
            self.assertIn('energy_statistics',result)
            with j.storage.transaction() as db:
                row=unpack(db.execute('SELECT data FROM samples ORDER BY ts DESC LIMIT 1').fetchone()[0])
                self.assertIn('actual_energy',row);self.assertNotIn('debug_inputs',row)
                before=copy.deepcopy(get(db,'site_ledger',{}))
            j2=Journal(d,opts);j2.local_settings,j2.mode_config,_=activate(j2,DEFAULT,MODES)
            with j2.storage.transaction() as db:self.assertEqual(get(db,'site_ledger',{}),before)
            backup=maintenance(j2,'backup',j2.local_settings,j2.mode_config)
            self.assertTrue(Path(backup['path']).exists())
            result=maintenance(j2,'restore',j2.local_settings,j2.mode_config,Path(backup['path']).name)
            with j2.storage.transaction() as db:
                after=get(db,'site_ledger',{})
                self.assertEqual(after['days'],before['days']);self.assertNotIn('flow_samples',after)
            Path(result['marker']).unlink()

    def test_trade_30_days_preserves_carry_only_total(self):
        now=epoch(12);today=site.local_day(now)
        def row(v):return dict(energy_accounts.blank(),buy_kwh=v,confirmed_seconds=60)
        l={'days':{today.isoformat():row(1),(today-dt.timedelta(days=10)).isoformat():row(2),(today-dt.timedelta(days=31)).isoformat():row(4)},'carry':row(8)}
        q=energy_accounts.summary(l,now)
        self.assertEqual(q['dnes_buy_kwh'],1)
        self.assertEqual(q['30dni_buy_kwh'],2)
        self.assertEqual(q['celkem_buy_kwh'],14)
        self.assertIsNone(q['1den_buy_kwh'])
        self.assertEqual(q['60dni_buy_kwh'],6)

class ActualEnergyBrowser(unittest.TestCase):
    def test_single_table_and_configured_optional_columns(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (1600,390):
                page=browser.new_page(viewport={'width':width,'height':900})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<smart-energy-ai-panel-v1409></smart-energy-ai-panel-v1409>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                t=epoch(2);l={};feed(l,t,obs(t));feed(l,t+30,obs(t+30));data=statistics(l,{},t+30)
                page.evaluate("""s=>{const el=document.querySelector('smart-energy-ai-panel-v1409');el.q('#body').innerHTML=el.energyStatistics(s)}""",data)
                self.assertEqual(page.locator('.energy-stats-table').count(),1)
                # Integrated financial rendering must not append the old actual cards.
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1409');el.q('#body').insertAdjacentHTML('beforeend',el.financialBlocks({actual_days:[],periods:{},total:{},trade_today:{},estimates:[],gates:[]},{},true))}""")
                self.assertEqual(page.get_by_text('Skutečná bilance přípojky – dnes a zítra',exact=True).count(),0)
                self.assertEqual(page.get_by_text('Skutečné obchodování baterie – dnes',exact=True).count(),0)
                self.assertEqual(page.locator('.energy-stats-table').count(),1)
                self.assertEqual(page.locator('.energy-stats-table tbody tr').count(),4)
                self.assertEqual(page.locator('.energy-stats-table thead th').count(),15)
                self.assertEqual(page.locator('.energy-stats-table thead th[data-energy-column]').evaluate_all('xs=>xs.map(x=>x.dataset.energyColumn)'),["nt","vt","house_nt","house_vt","house_bat","house_grid_cost","house_bat_cost","house_saving","car","tuv","export","buy","sell","net"])
                self.assertTrue(page.locator('th[data-energy-column=tuv]').is_visible())
                self.assertTrue(page.locator('th[data-energy-column=car]').is_visible())
                self.assertEqual(page.locator('.energy-stats-table tbody tr').first.locator('th').inner_text(),'Dnes')
                if width==390:
                    self.assertGreater(page.locator('.energy-stats-scroll').evaluate('e=>e.scrollWidth'),page.locator('.energy-stats-scroll').evaluate('e=>e.clientWidth'))
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1409');window.saved={version:1,profiles:{desktop:{},mobile:{}}};window.rev=3;el.live={mode:'STOP',layout:saved,layout_revision:rev};el.h={callApi:async(m,u,b)=>{if(m!=='POST'||b.command!=='layout_save'||b.expected!==rev)throw Error('unexpected');saved=structuredClone(b.layout);return {layout:saved,layout_revision:++rev}}};el.bindEnergyStatistics()}""")
                page.locator('#energy-stats-info').click()
                self.assertEqual(page.locator('#energy-stats-help dt').count(),14)
                page.locator('#energy-stats-help-close').click()
                self.assertFalse(page.locator('#energy-stats-help').is_visible())
                page.locator('th[data-energy-column=nt]').drag_to(page.locator('th[data-energy-column=vt]'))
                page.wait_for_function("()=>window.saved.energy_stats_columns?.[0]==='vt'")
                self.assertEqual(page.locator('.energy-stats-table tbody tr').first.locator('td').first.get_attribute('data-energy-column'),'vt')
                page.evaluate("""s=>{const el=document.querySelector('smart-energy-ai-panel-v1409');el.q('#body').innerHTML=el.energyStatistics(s)}""",data)
                self.assertEqual(page.locator('.energy-stats-table thead th[data-energy-column]').first.get_attribute('data-energy-column'),'vt')
                self.assertEqual(page.locator('.energy-stats-table tbody th').first.evaluate('e=>getComputedStyle(e).position'),'sticky')
                data['roles']={}
                page.evaluate("""s=>{const el=document.querySelector('smart-energy-ai-panel-v1409');el.q('#body').innerHTML=el.energyStatistics(s)}""",data)
                self.assertEqual(page.locator('th[data-energy-column=car]').count(),0)
                self.assertEqual(page.locator('th[data-energy-column=tuv]').count(),0)
                self.assertEqual(page.locator('.energy-stats-table thead th').count(),13)
                self.assertFalse(errors,errors);page.close()
            browser.close()
