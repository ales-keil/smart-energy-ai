"""Browser acceptance for the explicitly requested shared variant dialog."""
import datetime as dt
import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from energie_ai_sim.planning_history import calendar_days,TZ

class VariantDialog(unittest.TestCase):
 def test_selection_regenerate_dst_and_mobile(self):
  t=dt.datetime(2026,10,25,0,tzinfo=TZ).timestamp()
  days=calendar_days(t,{dt.datetime.fromtimestamp(t,TZ).isoformat():5000})
  def item(ident,mode,value):
   w=dict(start=t,end=t+1800,mode=mode,power=2,end_soc=70)
   return dict(id=ident,variant=ident,recommended=ident=='a',reason='Model',
               plan=dict(created=t,windows=[w],calendar_days=days),
               metrics=dict(complete=True,total_value_kc=value,sale_blocks=1,battery_throughput_dc_kwh=3))
  args=dict(created=t,candidates=[item('a','charge',12),item('b','sell',10)],reference={'created':t-3600,'windows':[]})
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<energie-ai-sim-panel-v1310></energie-ai-sim-panel-v1310>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""args=>{const el=document.querySelector('energie-ai-sim-panel-v1310');el.live={mode:'SIM',plan:{marker:'unchanged'}};el.d={marker:'unchanged'};window.calls=[];el.h={callApi:async(m,url,body)=>{calls.push(body);if(body.command==='variant_generate')return {...structuredClone(args),mode:body.mode,job_id:body.job_id,run_id:'run-'+calls.length,reason:'Pouze dvě přípustné',recommended_id:'a'};return {cancel_requested:true}}};el.openVariants('SIM')}""",args)
   self.assertEqual(page.locator('#variant-count').input_value(),'5')
   page.locator('#variant-count-range').fill('2')
   self.assertEqual(page.locator('#variant-count').input_value(),'2')
   page.locator('#variant-generate').click()
   page.locator('[data-variant-id=a]').wait_for()
   graph=page.locator('#variant-graph')
   self.assertEqual(graph.get_attribute('data-selected-id'),'a')
   self.assertEqual(graph.locator('input').get_attribute('max'),'99')
   self.assertEqual(graph.locator('[data-band=Varianta]').get_attribute('fill'),'#328ce5')
   self.assertEqual(graph.locator('[data-projected=soc]').count(),1)
   self.assertEqual(graph.locator('[data-measured]').count(),0)
   page.locator('[data-variant-id=b]').click()
   self.assertEqual(graph.get_attribute('data-selected-id'),'b')
   self.assertEqual(page.locator('[data-variant-id=b]').get_attribute('aria-pressed'),'true')
   self.assertEqual(graph.locator('[data-band=Varianta]').get_attribute('fill'),'#27ae78')
   self.assertEqual(page.evaluate('calls.length'),1)
   page.locator('[data-variant-day="1"]').click()
   self.assertEqual(graph.locator('input').get_attribute('max'),'95')
   self.assertIn('chybějící ceny 96/96',graph.inner_text())
   self.assertEqual(graph.locator('svg').get_attribute('data-price-max'),'5000')
   self.assertEqual(graph.locator('[data-band=Varianta]').count(),0)
   page.locator('#variant-count').fill('10')
   self.assertEqual(page.locator('#variant-count-range').input_value(),'10')
   page.locator('#variant-generate').click()
   page.wait_for_function('calls.length===2')
   page.locator('[data-variant-id=a]').wait_for()
   self.assertEqual(page.evaluate('calls[1].previous_run_id'),'run-1')
   self.assertEqual(page.evaluate('calls[1].count'),10)
   self.assertIn('2 z 10 variant',page.locator('#variant-status').inner_text())
   page.set_viewport_size({'width':390,'height':844})
   self.assertTrue(page.locator('#variant-stop').is_enabled())
   self.assertTrue(page.locator('#variant-save').is_disabled())
   page.locator('#variant-close').click()
   self.assertFalse(page.locator('#variants').is_visible())
   self.assertEqual(page.evaluate('document.querySelector("energie-ai-sim-panel-v1310").d'),{'marker':'unchanged'})
   self.assertEqual(page.evaluate('document.querySelector("energie-ai-sim-panel-v1310").live.plan'),{'marker':'unchanged'})
   self.assertEqual(page.evaluate('calls.map(x=>x.command)'),['variant_generate','variant_generate'])
   self.assertFalse(errors,errors);browser.close()
 def test_cancel_pending_and_live_mode(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<energie-ai-sim-panel-v1310></energie-ai-sim-panel-v1310>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('energie-ai-sim-panel-v1310');el.live={mode:'LIVE'};window.calls=[];el.h={callApi:(m,u,b)=>{calls.push(b);if(b.command==='variant_generate')return new Promise(resolve=>window.finish=()=>resolve({job_id:b.job_id,mode:'LIVE',run_id:'late',candidates:[]}));return Promise.resolve({cancel_requested:true})}};el.openVariants('LIVE')}""")
   page.locator('#variant-generate').click()
   page.wait_for_function('calls.length===1')
   self.assertEqual(page.evaluate('calls[0].mode'),'LIVE')
   page.locator('#variant-close').click()
   page.wait_for_function('calls.length===2')
   self.assertEqual(page.evaluate('calls[1].command'),'variant_cancel')
   self.assertEqual(page.evaluate('calls[1].job_id'),page.evaluate('calls[0].job_id'))
   page.evaluate('finish()')
   self.assertFalse(page.locator('#variants').is_visible())
   self.assertIsNone(page.evaluate('document.querySelector("energie-ai-sim-panel-v1310").variantState'))
   self.assertFalse(errors,errors);browser.close()

 def test_save_selected_id_only(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<energie-ai-sim-panel-v1310></energie-ai-sim-panel-v1310>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('energie-ai-sim-panel-v1310');el.live={mode:'SIM',mode_config:{enabled:{battery_ai:true}}};el.draw=()=>{};window.calls=[];el.h={callApi:async(m,u,b)=>{calls.push(b);if(b.command==='variant_generate')return {job_id:b.job_id,mode:'SIM',status:'completed',run_id:'r',snapshot_id:'s',candidates:[{id:'a',recommended:true,plan:{}},{id:'b',plan:{}}]};return {accepted:true,applied_now:true,run_id:b.run_id,snapshot_id:b.snapshot_id,candidate_id:b.candidate_id}}};el.openVariants('SIM')}""")
   page.locator('#variant-generate').click()
   page.locator('[data-variant-id=b]').click()
   page.locator('#variant-reason').fill('Menší průtok baterie')
   page.locator('#variant-save').click()
   page.wait_for_function("document.querySelector('energie-ai-sim-panel-v1310').variantState.saved===true")
   self.assertEqual(page.evaluate('calls[1]'),dict(command='variant_save',mode='SIM',run_id='r',snapshot_id='s',candidate_id='b',preference_reason='Menší průtok baterie'))
   self.assertTrue(page.locator('#variant-save').is_disabled())
   self.assertIn('hypotetického plánu SIM',page.locator('#variant-status').inner_text())
   self.assertFalse(errors,errors);browser.close()
