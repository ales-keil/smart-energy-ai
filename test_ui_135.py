"""Section 13: real browser against calendar/history API contract, no devices."""
import datetime as dt
import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from energie_ai_sim.planning_history import calendar_days,TZ

class FullDayCharts(unittest.TestCase):
 def test_dst_shared_axis_missing_price_and_history(self):
  t=dt.datetime(2026,10,25,0,tzinfo=TZ).timestamp()
  prices={dt.datetime.fromtimestamp(t,TZ).isoformat():0,dt.datetime.fromtimestamp(t+1800,TZ).isoformat():-1500,dt.datetime.fromtimestamp(t+90000,TZ).isoformat():4500}
  days=calendar_days(t,prices,{'calendar_intervals':[dict(start=t,end=t+450,tariff='NT'),dict(start=t+450,end=t+900,tariff='VT')]})
  history=[dict(date=days[0]['date'],sources={'LIVE':dict(stale=True,original={'windows':[dict(start=t,end=t+900,mode='charge',power=2,end_soc=60)]},display_windows=[dict(start=t,end=t+900,mode='sell',power=1,end_soc=55)])},observations=[dict(at=t+30,battery=-1,soc=40),dict(at=t+930,battery=None,soc=None)])]
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""args=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.d={row:{ts:args.t},calendar_days:args.days,plan_history:args.history};el.live={mode:'LIVE'};el.q('#body').innerHTML='<div id="chart"></div><div id="chart-tomorrow"></div>';el.chart(0,'#chart');el.chart(1,'#chart-tomorrow')}""",dict(t=t,days=days,history=history))
   today=page.locator('#chart');tomorrow=page.locator('#chart-tomorrow')
   self.assertEqual(today.locator('input').count(),0);self.assertEqual(tomorrow.locator('input').count(),0);self.assertEqual(today.locator('svg').get_attribute('data-slot-count'),'100');self.assertEqual(tomorrow.locator('svg').get_attribute('data-slot-count'),'96')
   self.assertEqual(today.locator('svg').get_attribute('data-price-min'),'-1500');self.assertEqual(tomorrow.locator('svg').get_attribute('data-price-min'),'-1500')
   self.assertEqual(today.locator('svg').get_attribute('data-price-max'),'4500');self.assertEqual(tomorrow.locator('svg').get_attribute('data-price-max'),'4500')
   self.assertEqual(today.locator('[data-series=price]').get_attribute('d').count('M'),2)
   self.assertIn('Bez aktuálního plánu',today.inner_text());self.assertEqual(today.locator('[data-measured=battery]').count(),0)
   self.assertEqual(today.locator('[data-band=Aktuální]').count(),0);today.locator('svg').press('Home')
   self.assertIn('NT 7,5 min',today.locator('output').inner_text());self.assertIn('VT 7,5 min',today.locator('output').inner_text());self.assertIn('0 Kč/kWh',today.locator('output').inner_text())
   today.locator('svg').press('ArrowRight');self.assertIn('Pokrytí cen 0 %',today.locator('output').inner_text());self.assertIn('neznámý 15 min',today.locator('output').inner_text())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(today.locator('svg').is_visible());self.assertFalse(errors,errors);browser.close()

class LayoutBrowser(unittest.TestCase):
 def test_save_reload_and_critical_stop(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{window.saved={version:1,profiles:{desktop:{},mobile:{}}};window.rev=3;let el=document.querySelector('smart-energy-ai-panel-v1411');el.live={mode:'STOP',layout:saved,layout_revision:rev};el.h={callApi:async(m,url,body)=>{if(body.expected!==rev)throw Error('conflict');saved=structuredClone(body.layout);return {layout:saved,layout_revision:++rev}}};el.draw=()=>{el.q('#body').innerHTML='<article><h2>Společné ovládání</h2><button id="stop-test">STOP</button></article><article><h2>První</h2></article><article><h2>Druhá</h2></article>';el.applyLayout()};el.draw()}""")
   page.locator('#layout-edit').click()
   page.locator('[data-layout-id=prvni] [data-width]').select_option('6')
   page.locator('[data-layout-id=prvni] [data-move="1"]').click()
   page.locator('[data-layout-id=druha] [data-visible]').click()
   page.locator('#layout-save').click();page.get_by_text('Rozložení uloženo.').wait_for()
   self.assertEqual(page.locator('.layout-grid > article').first.get_attribute('data-layout-id'),'druha')
   self.assertFalse(page.locator('[data-layout-id=druha]').is_visible());self.assertEqual(page.locator('[data-layout-id=prvni]').get_attribute('data-span'),'6')
   self.assertTrue(page.locator('#stop-test').is_visible())
   page.evaluate("()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.live={mode:'STOP',layout:structuredClone(saved),layout_revision:rev};el.draw()}")
   self.assertFalse(page.locator('[data-layout-id=druha]').is_visible())
   page.locator('#layout-edit').click();page.locator('#layout-reset').click();page.locator('#layout-save').click();page.get_by_text('Rozložení uloženo.').wait_for()
   self.assertTrue(page.locator('[data-layout-id=druha]').is_visible());self.assertTrue(page.locator('#stop-test').is_visible())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(page.locator('[data-layout-id=prvni]').is_visible());self.assertFalse(errors,errors);browser.close()

class LayoutStorage(unittest.TestCase):
 def test_revision_and_validation(self):
  import tempfile
  from energie_ai_sim.journal import Journal
  from energie_ai_sim.storage_runtime import activate,save_layout,decode_config
  from energie_ai_sim.live import DEFAULT
  from energie_ai_sim.mode_coordinator import DEFAULT as MODES
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{'paired':False});_,_,rev=activate(j,DEFAULT,MODES)
   # Existing empty layout is migrated to version 1 without physical effects.
   value={'version':1,'profiles':{'desktop':{'1':[{'id':'plan','span':6,'hidden':True}]},'mobile':{}}}
   result=save_layout(j,value,rev);self.assertEqual(result['layout'],value)
   self.assertNotEqual(rev,result['layout_revision'])
   self.assertEqual(decode_config(j.revisions.current()['config'])[3],value)
   self.assertEqual(save_layout(j,value,result['layout_revision'])['layout_revision'],result['layout_revision'])
   with self.assertRaises(ValueError):save_layout(j,value,rev)
   bad={'version':1,'profiles':{'desktop':{'1':[{'id':'x','span':0,'hidden':True}]},'mobile':{}}}
   with self.assertRaises(ValueError):save_layout(j,bad,result['layout_revision'])
   self.assertFalse((j.folder/'live_state.json').exists())
   activate(j,DEFAULT,MODES);self.assertEqual(j.config_cache['layout'],value)


class MappingAndSettings(unittest.TestCase):
 def test_mapping_live_readback(self):
  from types import SimpleNamespace
  from energie_ai_sim.mapping_status import mapping_status
  now=dt.datetime(2026,12,8,12,tzinfo=TZ).timestamp()
  def state(v,u,age=0,**attrs):
   return SimpleNamespace(state=v,attributes={'unit_of_measurement':u,**attrs},last_reported=dt.datetime.fromtimestamp(now-age,TZ))
  states={'sensor.battery_soc':state('50','%',**{'BMS Charging Current':30,'BMS Voltage':52}),'sensor.grid_meter':state('abc','W'),'sensor.pv':state('400','W',600)}
  opts={'paired':False,'entities':{'soc':'sensor.battery_soc','grid':'sensor.grid_meter','pv':'sensor.pv'}}
  report=mapping_status(opts,states.get,now)
  rows={r['key']:r for g in report['groups'] for r in g['rows']}
  self.assertEqual(rows['soc']['status'],'OK')
  self.assertEqual(rows['price']['status'],'ERROR')
  self.assertEqual(rows['amps']['status'],'ODVOZENO')
  self.assertEqual(rows['grid']['status'],'WARNING')
  self.assertEqual(rows['pv']['status'],'WARNING')
  self.assertEqual(rows['carsoc']['status'],'NEPOUŽITO')
  self.assertTrue(report['read_only'])
 def test_slider_exact_number_mapping_and_help(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=3;el.live={mode:'STOP',settings:{kapacita:50},settings_schema:{number:{kapacita:[50,1,1000]},select:{},boolean:{}},layout_revision:1};el.health={mapping_status:{checked_at:1,groups:[{label:'Základní zdroje',rows:[{label:'SOC baterie',entity:'sensor.battery_soc',status:'WARNING',required:true,detail:'Stará hodnota'}]}],read_only:true}};el.control=(command,args)=>{window.saved={command,args}};el.livePage()}""")
   self.assertEqual(page.locator('#body').get_by_text('Konfigurace napojení',exact=True).count(),0)
   page.locator('nav button').nth(4).click()
   self.assertTrue(page.locator('#body').get_by_text('Konfigurace napojení',exact=True).is_visible())
   self.assertTrue(page.get_by_text('sensor.battery_soc',exact=True).is_visible())
   page.locator('nav button').nth(3).click()
   slider=page.locator('[data-slider=kapacita]');number=page.locator('[data-k=kapacita]')
   slider.fill('60');self.assertEqual(number.input_value(),'60')
   number.fill('51.25');page.locator('#ai-settings button[type=submit]').click()
   self.assertEqual(page.evaluate('window.saved.args.settings.kapacita'),51.25)
   self.assertGreater(page.locator('.card-help').count(),0)
   self.assertIn('kapacita',page.locator('.field-help').first.inner_text())
   self.assertFalse(errors,errors);browser.close()

 def test_help_completeness_against_backend_schema(self):
  import json,re
  from energie_ai_sim.live import NUM,BOOL,SELECT
  from energie_ai_sim.mode_coordinator import NUM as MODE_NUM,BOOL as MODE_BOOL
  text=(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js').read_text(encoding='utf-8')
  help_map=json.loads(re.search(r'^const parameterHelp=(.*);$',text,re.M).group(1))
  keys=set(NUM)|set(BOOL)|set(SELECT)|set(MODE_NUM)|set(MODE_BOOL)
  self.assertEqual(set(help_map),keys)
  self.assertTrue(all(isinstance(v,str) and len(v)>12 for v in help_map.values()))
  self.assertEqual(len([v for v in MODE_NUM.values() if v[3]=='epoch']),4)


class FinancialBrowser(unittest.TestCase):
 def test_finance_separates_actual_hypothetical_and_unknown(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.q('#body').innerHTML=el.financialBlocks({actual_days:[{date:'2026-12-08',available:true,hours:1,coverage:50,import_nt_kwh:2,cost:null,known_net:6.5},{date:'2026-12-09',future:true}],trade_today:{cashflow:32,profit:null,unpriced_sell_kwh:17},estimates:[{date:'2026-12-09',source:'LIVE',revision:'latest',detail:{available:true,buy_kwh:20,sell_kwh:17,cost:70,revenue:102,net:32,conditional:true,windows:[{start:1796774400,end:1796775300,mode:'charge',power:4,kwh:1,upper:true,amount:-3.5}]}}],gates:[]},{inventory_unknown_dc_kwh:10})}""")
   self.assertTrue(page.get_by_text('Skutečná bilance přípojky – dnes a zítra',exact=True).is_visible())
   self.assertTrue(page.get_by_text('2026-12-09 – budoucnost',exact=True).is_visible())
   self.assertTrue(page.get_by_text('LIVE – schválený · poslední · aktuální',exact=True).is_visible())
   self.assertTrue(page.get_by_text('Bez plánu',exact=True).is_visible())
   self.assertTrue(page.get_by_text('FIFO marže pouze známé části',exact=True).is_visible())
   self.assertIn('—',page.get_by_text('FIFO marže pouze známé části',exact=True).locator('..').inner_text())
   page.get_by_text('2026-12-09 · LIVE – schválený',exact=False).click()
   self.assertTrue(page.get_by_text('Změna zásoby DC kWh',exact=True).is_visible())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(page.get_by_text('Předpokládaný denní výsledek – dnes a zítra',exact=True).is_visible())
   self.assertFalse(errors,errors);browser.close()


class LearningBrowser(unittest.TestCase):
 def test_model_quality_visible_unknown_and_measured(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.d={presentation:{learning:{capacity:{configured:50,used:49,samples:3,source:'medián DC/SOC'},efficiency:{configured:85,used:81,source:'fyzicky měřené LIVE přírůstky'},forecast:{pv_kw:0,pv_source:'bez historie – konzervativní odhad 0',house_kw:2},backtest:{through:'2026-12-07',days:14,errors:{pv:{n:4,mae:0.5}}}}}};el.q('#body').innerHTML=el.learningBlock()}""")
   self.assertTrue(page.get_by_text('medián DC/SOC',exact=True).is_visible())
   self.assertTrue(page.get_by_text('fyzicky měřené LIVE přírůstky',exact=True).is_visible())
   self.assertTrue(page.get_by_text('Historický backtest bez budoucích dat',exact=True).is_visible())
   self.assertIn('—',page.get_by_text('AC vstup nabití / DC přírůstek',exact=True).locator('..').inner_text())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(page.get_by_text('Učení a předpověď',exact=True).is_visible())
   self.assertFalse(errors,errors);browser.close()


class DiagnosticStorageBrowser(unittest.TestCase):
 def test_graph_range_layout_and_unknown(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>');page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{let el=document.querySelector('smart-energy-ai-panel-v1411');el.page=2;el.live={mode:'STOP',layout_revision:1};el.health={storage_report:{at:1800000000,files:{db:1048576},history:[{ts:1799000000,db_bytes:100,wal_bytes:50,raw_bytes:120,packed_bytes:90},{ts:1800000000,db_bytes:200,wal_bytes:0,raw_bytes:150,packed_bytes:100}],growth:{bytes_per_day:null},counts:{runtime_events:5}}};el.draw=()=>{el.q('#body').innerHTML=el.storageBlock();el.bindDiagnosticActions();el.applyLayout()};el.draw()}""")
   self.assertEqual(page.locator('[data-storage-series]').count(),3)
   self.assertEqual(page.locator('[data-storage-series="DB + WAL"] circle').count(),2)
   page.locator('#storage-days').select_option('7');self.assertEqual(page.locator('[data-storage-series="DB + WAL"] circle').count(),1)
   page.locator('#layout-edit').click();self.assertTrue(page.locator('[data-width]').first.is_visible())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(page.get_by_text('Úložiště – velikost a růst',exact=True).is_visible())
   self.assertFalse(errors,errors);browser.close()


class RevisionBrowser(unittest.TestCase):
 def test_selective_preview_and_confirmation(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>');page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=2;el.live={mode:'STOP'};window.calls=[];el.h={callApi:async(m,url,b)=>{calls.push(b);if(b.command==='revision_history')return {current:2,groups:['battery','economy'],revisions:[{id:1,label:'Původní',created:1,source:'test'}],runs:[]};if(b.command==='revision_preview')return {from_revision:1,expected:2,groups:b.groups,token:'abc',changes:[{group:'battery',field:'setting:kapacita',old_present:true,new_present:true,old:80,new:50}]};if(b.command==='revision_restore')return {revision:3,recalculation:{status:'candidate'}}}};el.draw=()=>{el.q('#body').innerHTML=el.revisionBlock();el.bindRevisions()};el.draw()}""")
   page.locator('#revision-load').click();page.get_by_text('Původní',exact=True).wait_for()
   page.locator('#revision-id').fill('1');page.locator('[data-restore-group=battery]').check();page.locator('#revision-preview').click()
   page.get_by_text('Náhled obnovy revize 1').wait_for()
   self.assertTrue(page.locator('#revision-restore').is_disabled())
   page.locator('#revision-recalc').check();page.locator('#revision-confirm').check();page.locator('#revision-restore').click()
   page.get_by_text('Obnovena revize 3 · přepočet candidate').wait_for()
   call=page.evaluate('calls.at(-1)');self.assertEqual(call['groups'],['battery']);self.assertEqual(call['expected'],2);self.assertTrue(call['recalculate'])
   self.assertFalse(errors,errors);browser.close()


class DiagnosticLogBrowser(unittest.TestCase):
 def test_filters_and_independent_zip_without_measurements(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>');page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=2;window.calls=[];el.h={callApi:async(m,url,b)=>{calls.push(b);return b.command==='logs_search'?{rows:[{ts:1,source:'db_runtime.jsonl',level:'ERROR',event:'fault',record:'detail'}],period:b.period,matches:1,scanned:1,unknown_time:0,issues:[]}: {partial:true,path:'test.zip',records:1}}};el.draw=()=>{el.q('#body').innerHTML=el.logBrowser();el.bindDiagnosticActions()};el.draw()}""")
   page.locator('[data-log-filter=period]').select_option('7 dní');page.locator('[data-log-filter=level]').select_option('ERROR');page.locator('[data-log-filter=query]').fill('fault')
   page.locator('#log-search').click();page.get_by_text('fault',exact=True).wait_for()
   self.assertEqual(page.evaluate('calls[0].period'),'7 dní');self.assertEqual(page.evaluate('calls[0].level'),'ERROR')
   page.locator('#log-zip').click();page.get_by_text('Částečný ZIP: test.zip · 1 záznamů').wait_for()
   self.assertFalse(errors,errors);browser.close()


class SettingsGroups140(unittest.TestCase):
 def test_original_choices_combined_time_draft_and_mobile(self):
  from energie_ai_sim.live import NUM, SELECT, BOOL, DEFAULT
  from energie_ai_sim.settings_presentation import presentation_schema
  payload={'settings':DEFAULT,'schema':{'number':NUM,'select':SELECT,'boolean':BOOL,'presentation':presentation_schema()}}
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""p=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=3;el.live={mode:'STOP',settings:p.settings,settings_schema:p.schema,layout_revision:1};el.control=(command,args)=>{window.saved={command,args}};el.livePage()}""",payload)
   self.assertEqual(page.locator('#ai-settings [data-k]').count(),51)
   self.assertEqual(page.locator('[data-settings-group=advanced] [data-choice=battery_saving]').count(),1)
   self.assertEqual(page.locator('[data-settings-group=advanced] [data-choice=sale_duration]').count(),1)
   self.assertEqual(page.locator('[data-settings-group=basic] [data-k=ekonomika]').count(),1)
   self.assertEqual(page.locator('[data-settings-group=advanced] [data-k=ekonomika]').count(),0)
   self.assertEqual(page.locator('[data-settings-group=ai] [data-k=odchylka_soc]').count(),1)
   self.assertEqual(page.locator('#ai-settings select').count(),0)
   self.assertEqual(page.locator('[data-settings-group] .card-help').count(),7)
   self.assertEqual(page.locator('#ai-settings details[data-fold][open]').count(),0)
   self.assertTrue(page.locator('[data-extension-clock]').is_visible())
   for section in ('manual','advanced','night','weekly','model','ai'):
    page.locator('[data-fold='+section+'] > summary').click()
   for key, choices in SELECT.items():
    if key in ('logovani','export_obdobi'):continue
    slider=page.locator('[data-choice='+key+']')
    hidden=page.locator('[data-k='+key+']')
    for idx, value in enumerate(choices):
     slider.fill(str(idx));self.assertEqual(hidden.input_value(),value)
     self.assertEqual(slider.get_attribute('aria-valuetext'),value)
    slider.fill(str(choices.index(DEFAULT[key])))
   daily=page.locator('[data-extension-slider]');clock=page.locator('[data-extension-clock]')
   self.assertEqual(clock.input_value(),'14:30')
   daily.fill('0')
   self.assertEqual(daily.get_attribute('aria-valuetext'),'Vypnuto')
   self.assertEqual(clock.input_value(),'14:30')
   self.assertEqual(page.evaluate("document.querySelector('smart-energy-ai-panel-v1411').edit"),{'auto_doplnit':False})
   self.assertFalse(page.evaluate("Boolean(window.saved)"))
   clock.fill('00:00');self.assertEqual(daily.input_value(),'1')
   self.assertEqual(daily.get_attribute('aria-valuetext'),'00:00')
   daily.fill('1440');self.assertEqual(clock.input_value(),'23:59')
   daily.press('ArrowLeft');self.assertEqual(clock.input_value(),'23:58')
   clock.fill('07:17')
   page.locator('#ai-settings button[type=submit]').click()
   self.assertEqual(page.evaluate('window.saved.args.settings'),{'auto_doplnit_minuta':437})
   for key,value in (('grid_limit_w','18300'),('grid_overlap_w','1700')):
    slider=page.locator('[data-slider='+key+']')
    self.assertTrue(slider.is_visible())
    slider.fill(value)
    self.assertEqual(page.locator('[data-k='+key+']').input_value(),value)
   page.set_viewport_size({'width':390,'height':844})
   self.assertTrue(page.locator('[data-settings-group=ai]').is_visible())
   self.assertFalse(errors,errors);browser.close()

 def test_disabled_extension_restores_exact_last_time_and_cancel(self):
  from energie_ai_sim.live import NUM, SELECT, BOOL, DEFAULT
  from energie_ai_sim.settings_presentation import presentation_schema
  payload={'settings':dict(DEFAULT,auto_doplnit=False,auto_doplnit_minuta=937),'schema':{'number':NUM,'select':SELECT,'boolean':BOOL,'presentation':presentation_schema()}}
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""p=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=3;el.live={mode:'STOP',settings:p.settings,settings_schema:p.schema,layout_revision:1};el.control=(command,args)=>{window.saved={command,args}};el.livePage()}""",payload)
   daily=page.locator('[data-extension-slider]');clock=page.locator('[data-extension-clock]')
   self.assertEqual(daily.input_value(),'0')
   self.assertEqual(clock.input_value(),'15:37')
   self.assertTrue(page.locator('#ai-settings button[type=submit]').is_disabled())
   clock.fill('00:00');self.assertEqual(daily.input_value(),'1')
   self.assertEqual(page.evaluate("document.querySelector('smart-energy-ai-panel-v1411').edit"),{'auto_doplnit':True,'auto_doplnit_minuta':0})
   page.locator('#ai-settings [data-reset=ai]').click()
   self.assertEqual(daily.input_value(),'0')
   self.assertEqual(clock.input_value(),'15:37')
   self.assertFalse(page.evaluate("Boolean(window.saved)"))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.live.mode='LIVE';el.livePage()}""")
   self.assertTrue(daily.is_enabled());self.assertTrue(clock.is_enabled())
   clock.fill('17:00')
   page.locator('#ai-settings button[type=submit]').click()
   self.assertEqual(page.evaluate('window.saved.args.settings'),{'auto_doplnit':True,'auto_doplnit_minuta':1020})
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.live.configuration_pending=true;el.livePage()}""")
   self.assertTrue(daily.is_disabled());self.assertTrue(clock.is_disabled())
   self.assertFalse(errors,errors);browser.close()


 def test_autonomy_and_tolerance_presets_keep_custom_exact_value(self):
  from energie_ai_sim.live import NUM, SELECT, BOOL, DEFAULT
  from energie_ai_sim.settings_presentation import presentation_schema
  payload={'settings':dict(DEFAULT,odchylka_soc=7.25),'schema':{'number':NUM,'select':SELECT,'boolean':BOOL,'presentation':presentation_schema()}}
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""p=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.page=3;el.live={mode:'STOP',settings:p.settings,settings_schema:p.schema,layout_revision:1};el.control=(command,args)=>{window.saved={command,args}};el.livePage()}""",payload)
   self.assertEqual(page.locator('[data-tolerance-preset]').count(),0)
   self.assertEqual(page.locator('[data-k=odchylka_auto]').count(),0)
   page.locator('[data-fold=ai] > summary').click()
   exact=page.locator('[data-settings-group=ai] [data-k=odchylka_soc]')
   self.assertEqual(exact.input_value(),'7.25')
   exact.fill('6.75');exact.fill('7.25')
   self.assertEqual(page.evaluate("document.querySelector('smart-energy-ai-panel-v1411').edit"),{})
   page.locator('[data-settings-group=ai] [data-choice=ai_autonomy]').fill('4')
   self.assertEqual(page.locator('[data-k=ai_autonomy]').input_value(),'EXTRA HIGH')
   self.assertFalse(page.evaluate("Boolean(window.saved)"))
   page.locator('#ai-settings button[type=submit]').click()
   self.assertEqual(page.evaluate('window.saved.args.settings'),{'ai_autonomy':'EXTRA HIGH'})
   self.assertFalse(errors,errors);browser.close()

 def test_economic_preview_does_not_mix_measurement_plan(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.d={economic_projection:{complete:true,total_value_kc:123.45},peak_summary:{unselected_high_price_slots:[{start:1,price_kwh:12,reason:'no_eligible_30min_pair',variant_local_reasons:['insufficient_energy']} ]}};el.planPreview={created:1,plan:{windows:[],reason:'Náhled bez metriky'}};el.q('#body').innerHTML=el.planTools()}""")
   self.assertEqual(page.get_by_text('Ekonomická hodnota a cenové špičky',exact=True).count(),0)
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1411');el.planPreview=null;el.q('#body').innerHTML=el.planTools()}""")
   self.assertTrue(page.get_by_text('Ekonomická hodnota a cenové špičky',exact=True).is_visible())
   self.assertTrue(page.get_by_text('Bez přípustné dvojice 30 min · insufficient_energy',exact=True).is_visible())
   self.assertFalse(errors,errors);browser.close()

class SimpleSettings144(unittest.TestCase):
 def test_ai_manual_preserve_hidden_values(self):
  from energie_ai_sim.live import NUM, SELECT, BOOL, DEFAULT
  from energie_ai_sim.settings_presentation import presentation_schema
  from energie_ai_sim.mode_coordinator import NUM as MN,BOOL as MB,DEFAULT as MD,NAMES,LABELS
  config=dict(mode='STOP',settings=dict(DEFAULT,strategie_nabijeni=SELECT['strategie_nabijeni'][-1]),
              settings_schema=dict(number=NUM,select=SELECT,boolean=BOOL,presentation=presentation_schema()),
              mode_config=MD,mode_schema=dict(number=MN,boolean=MB,names=NAMES,labels=LABELS),
              car_configured=False,battery_ai=dict(mode='ai'))
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   for width in (390,1500):
    page=browser.new_page(viewport={'width':width,'height':844})
    page.set_content('<smart-energy-ai-panel-v1411></smart-energy-ai-panel-v1411>')
    page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
    page.evaluate("""cfg=>{const el=window.el=document.querySelector('smart-energy-ai-panel-v1411');el.page=3;el.live=cfg;el.control=(cmd,p)=>window.patch=p.settings;el.draw()}""",config)
    self.assertEqual(page.locator('[data-fold=manual],[data-fold=auto_grid]').count(),0)
    self.assertEqual(page.locator('[data-extension-clock]').count(),1)
    self.assertEqual(page.locator('#ai-settings [data-k]').count(),49)
    self.assertFalse(page.locator('[data-k=kapacita]').is_visible())
    page.locator('[data-extension-clock]').fill('14:37')
    page.locator('#ai-settings button[type=submit]').click()
    self.assertEqual(page.evaluate('window.patch'),{'auto_doplnit_minuta':877})
    page.evaluate("""()=>{el.live.battery_ai.mode='manual';el.live.car_configured=true;el.draw()}""")
    page.locator('[data-fold=manual] > summary').click()
    self.assertEqual(page.locator('[data-k=strategie_nabijeni]').input_value(),config['settings']['strategie_nabijeni'])
    self.assertEqual(page.locator('[data-fold=auto_grid]').count(),1)
    self.assertEqual(page.locator('[data-extension-clock]').input_value(),'14:37')
    self.assertTrue(page.locator('#ai-settings').evaluate('f=>f.scrollWidth<=f.clientWidth+2'))
    page.close()
   browser.close()
