"""FIX-140-03/04: real layout UI, read-only mapping and compatibility."""
import copy
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from energie_ai_sim.mapping_status import mapping_status
from energie_ai_sim.layout import clean_layout
from energie_ai_sim.planning_history import TZ
from energie_ai_sim.live import DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.journal import Journal
from energie_ai_sim.storage_runtime import activate,save_layout

class MappingContract(unittest.TestCase):
    def test_summary_required_optional_derived_disabled_and_services(self):
        now=dt.datetime(2026,12,9,12,tzinfo=TZ).timestamp()
        def state(value,unit,age=0,**attrs):
            return SimpleNamespace(state=value,attributes={'unit_of_measurement':unit,**attrs},
                                   last_reported=dt.datetime.fromtimestamp(now-age,TZ))
        states={'sensor.battery_soc':state('50','%',**{'BMS Charging Current':30,'BMS Voltage':52}),
                'sensor.grid':state('unknown','W'),'sensor.pv':state('0','W',600),
                'sensor.house':state('25','kWh'),'sensor.water':state('50','°C')}
        opts={'paired':False,'entities':{'soc':'sensor.battery_soc','grid':'sensor.grid','pv':'sensor.pv','house':'sensor.house','water':'sensor.water'},
              'summer':False,'notify_service':'notify.test'}
        before=copy.deepcopy(opts);calls=[]
        def registered(domain,service):
            calls.append((domain,service));return (domain,service)!=('time','set_value')
        result=mapping_status(opts,states.get,now,registered)
        rows={r['key']:r for g in result['groups'] for r in g['rows']}
        self.assertEqual(rows['amps']['assignment'],'derived')
        self.assertEqual(rows['amps']['status'],'ODVOZENO')
        self.assertEqual(rows['price']['assignment'],'missing')
        self.assertTrue(rows['price']['required'])
        self.assertEqual(rows['grid']['status'],'ČEKÁ')
        self.assertEqual(rows['pv']['status'],'WARNING')
        self.assertEqual(rows['house']['status'],'WARNING')
        self.assertEqual(rows['water']['status'],'NEPOUŽITO')
        self.assertEqual(rows['carsoc']['assignment'],'disabled')
        self.assertEqual(rows['time.set_value']['status'],'WARNING')
        self.assertEqual(rows['notify_service']['status'],'OK')
        self.assertEqual(len(calls),6)
        self.assertEqual(opts,before)
        self.assertTrue(result['read_only'])
        s=result['summary']
        self.assertEqual(s['total'],s['ok']+s['missing']+s['faulty']+s['disabled'])
        self.assertGreater(s['required_missing'],0)

    def test_active_modules_and_manual_hdo(self):
        now=dt.datetime(2026,12,9,12,tzinfo=TZ).timestamp()
        opts={'paired':False,'summer':True,'tuv_enabled':True,'wallbox':True,'vehicle':True,
              'hdo_source':'manual','hdo_workdays':'22:00-06:00','hdo_weekend':'22:00-06:00','entities':{}}
        modes=copy.deepcopy(MODES);modes['enabled']['auto_nt']=True
        result=mapping_status(opts,lambda e:None,now,lambda d,s:True,modes)
        rows={r['key']:r for g in result['groups'] for r in g['rows']}
        for key in ('water','water2','heater_switch','pump_switch','car','carsoc','plug'):
            self.assertTrue(rows[key]['required'],key)
            self.assertEqual(rows[key]['assignment'],'missing')
        for key in ('heater','pump_power'):
            self.assertFalse(rows[key]['required'])
        self.assertEqual(rows['schedule']['assignment'],'derived')
        self.assertEqual(rows['hdo_workdays']['status'],'ODVOZENO')
        self.assertFalse(rows['schedule']['required'])

    def test_layout_old_pages_and_new_page_restart(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False});_,_,rev=activate(j,DEFAULT,MODES)
            old=dict(version=1,profiles={'desktop':{'3':[dict(id='baterie-ai',span=6,hidden=False)]},'mobile':{'2':[dict(id='storage',span=12,hidden=False)]}})
            self.assertEqual(clean_layout(old),old)
            r=save_layout(j,old,rev)
            new=copy.deepcopy(old);new['profiles']['desktop']['4']=[dict(id='napojeni',span=12,hidden=False)]
            new['vehicle_icon']='eqv'
            self.assertEqual(clean_layout(new),new)
            with self.assertRaises(ValueError):clean_layout(dict(new,vehicle_icon='invalid'))
            r=save_layout(j,new,r['layout_revision'])
            activate(j,DEFAULT,MODES)
            self.assertEqual(j.config_cache['layout'],new)
            bad=copy.deepcopy(new);bad['profiles']['desktop']['4']*=2
            with self.assertRaises(ValueError):clean_layout(bad)
            self.assertFalse((j.folder/'live_state.json').exists())

class LayoutMappingBrowser(unittest.TestCase):
    def browser(self,pw):
        return pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
    def panel(self,browser,width):
        page=browser.new_page(viewport={'width':width,'height':900})
        page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
        page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
        return page
    def test_numeric_order_reindex_cancel_and_profiles(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=self.browser(pw)
            page=self.panel(browser,1450);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');el.page=2;window.saved={version:1,profiles:{desktop:{},mobile:{}}};window.rev=3;el.live={mode:'STOP',layout:saved,layout_revision:rev};el.h={callApi:async(m,u,b)=>{if(b.expected!==rev)throw Error('conflict');saved=structuredClone(b.layout);return {layout:saved,layout_revision:++rev}}};el.draw=()=>{el.q('#body').innerHTML='<article><h2>Startovací kontrola</h2></article><article><h2>První</h2></article><article><h2>Druhá</h2></article><article><h2>Třetí</h2></article><article><h2>Nastavení diagnostiky</h2></article>';el.applyLayout()};el.draw()}""")
            self.assertEqual(page.locator('#body > article h2').first.inner_text(),'Nastavení diagnostiky')
            page.locator('#layout-edit').click()
            def order(ident,value):
                x=page.locator('[data-layout-id='+ident+'] [data-order]')
                x.fill(str(value));x.press('Enter')
            def ids():
                return page.locator('.layout-grid > article').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.layoutId)')
            order('prvni',3)
            self.assertEqual(ids(),['druha','treti','prvni'])
            order('prvni',2)
            self.assertEqual(ids(),['druha','prvni','treti'])
            order('treti',1)
            self.assertEqual(ids(),['treti','druha','prvni'])
            self.assertEqual(page.locator('[data-order]').evaluate_all('(nodes)=>nodes.map(n=>n.value)'),['1','2','3'])
            for bad in (0,4,1.5,''):
                order('treti',bad)
                self.assertEqual(ids(),['treti','druha','prvni'])
                self.assertEqual(page.locator('[data-layout-id=treti] [data-order]').input_value(),'1')
            page.locator('#layout-cancel').click()
            self.assertEqual(ids(),['prvni','druha','treti'])
            page.locator('#layout-edit').click();order('treti',1)
            page.locator('#layout-profile').select_option('mobile')
            self.assertEqual(ids(),['prvni','druha','treti'])
            page.set_viewport_size({'width':390,'height':844});order('druha',1)
            page.locator('#layout-save').click()
            page.get_by_text('Rozložení uloženo.').wait_for()
            self.assertEqual(page.evaluate('saved.profiles.desktop["2"].map(x=>x.id)'),['treti','prvni','druha'])
            self.assertEqual(page.evaluate('saved.profiles.mobile["2"].map(x=>x.id)'),['druha','prvni','treti'])
            self.assertFalse(errors,errors);browser.close()

    def test_mapping_tab_filters_test_refresh_and_error(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=self.browser(pw)
            for width in (1450,390):
                page=self.panel(browser,width);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');el.live={mode:'LIVE',layout_revision:1};window.calls=[];window.report={read_only:true,checked_at:1,groups:[{key:'core',label:'Základní zdroje',rows:[{label:'SOC chybí',assignment:'missing',required:true,status:'ERROR'},{label:'Volitelný zdroj',assignment:'missing',required:false,status:'NEPŘIŘAZENO'},{label:'Odvozené BMS',assignment:'derived',required:true,status:'ODVOZENO',value:0},{label:'Síť nedostupná',assignment:'assigned',entity:'sensor.grid',required:true,status:'ČEKÁ'},{label:'Vypnuté auto',assignment:'disabled',status:'NEPOUŽITO'}]}]};el.health={mapping_status:structuredClone(report)};el.h={callApi:async(m,u)=>{calls.push([m,u]);if(window.fail)throw Error('nedostupné API');report.checked_at=2;report.groups[0].rows[0]={label:'SOC načten',assignment:'assigned',required:true,status:'OK',entity:'sensor.soc',value:42};return {mapping_status:structuredClone(report)}}};el.page=4;el.draw()}""")
                self.assertEqual(page.locator('nav button').count(),5)
                self.assertEqual(page.locator('nav button').nth(4).inner_text(),'Konfigurace napojení')
                f=page.locator('#mapping-filter');content=page.locator('#mapping-content')
                f.select_option('required');self.assertIn('SOC chybí',content.inner_text());self.assertNotIn('Volitelný zdroj',content.inner_text())
                f.select_option('optional');self.assertIn('Volitelný zdroj',content.inner_text());self.assertNotIn('SOC chybí',content.inner_text())
                f.select_option('missing');self.assertIn('SOC chybí',content.inner_text());self.assertNotIn('Odvozené BMS',content.inner_text())
                f.select_option('faulty');self.assertIn('Síť nedostupná',content.inner_text());self.assertNotIn('Vypnuté auto',content.inner_text())
                f.select_option('required');page.locator('#mapping-test').click()
                page.get_by_text('Test dokončen:',exact=False).wait_for()
                self.assertIn('Žádné položky',content.inner_text())
                self.assertEqual(f.input_value(),'required')
                self.assertEqual(page.evaluate('calls'),[['GET','energie_ai_sim/health']])
                f.select_option('all');self.assertIn('SOC načten',content.inner_text())
                page.evaluate('window.fail=true');page.locator('#mapping-test').click()
                page.get_by_text('Test selhal:',exact=False).wait_for()
                self.assertIn('kontrola není aktuální',content.inner_text())
                self.assertIn('SOC načten',content.inner_text())
                self.assertFalse(errors,errors);page.close()
            browser.close()
