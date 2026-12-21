"""Actual dialog editor, no POST until explicit evaluation."""
import datetime as dt
import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from energie_ai_sim.planning_history import calendar_days,TZ
class OwnPlanBrowser(unittest.TestCase):
 def test_edit_and_evaluate_draft(self):
  t=dt.datetime(2026,12,10,2,tzinfo=TZ).timestamp()
  days=calendar_days(t,{dt.datetime.fromtimestamp(t,TZ).isoformat():5000})
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1410></smart-energy-ai-panel-v1410>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""a=>{const el=document.querySelector('smart-energy-ai-panel-v1410');el.live={mode:'LIVE',mode_config:{enabled:{battery_ai:true}}};el.d={row:{ts:a.t},calendar_days:a.days};window.calls=[];el.h={callApi:async(m,u,b)=>{calls.push(b);return {job_id:b.job_id,mode:'LIVE',status:'rejected',run_id:'r',candidates:[],reason:'Test odmítnutí'}}};el.openVariants('LIVE')}""",dict(t=t,days=days))
   page.locator('#variant-method').select_option('own')
   page.locator('[data-variant-day="1"]').uncheck()
   day=page.locator('[data-variant-chart="0"]')
   self.assertEqual(day.locator('svg').count(),1)
   day.locator('svg').press('Shift+ArrowRight')
   day.locator('[data-own-action=charge]').click()
   self.assertEqual(day.locator('[data-band=Varianta]').count(),1)
   self.assertEqual(page.evaluate('calls.length'),0)
   day.locator('[data-own-action=hold]').click()
   self.assertEqual(day.locator('[data-band=Varianta]').count(),0)
   day.locator('[data-own-action=sell]').click()
   self.assertTrue(page.locator('#variant-save').is_disabled())
   page.locator('#variant-generate').click()
   page.wait_for_function('calls.length===1')
   self.assertEqual(page.evaluate('calls[0].method'),'own')
   self.assertEqual(page.evaluate('calls[0].days'),[0])
   self.assertEqual(page.evaluate('calls[0].blocks'),[dict(start=t,end=t+1800,mode='sell')])
   self.assertTrue(page.locator('#variant-save').is_disabled())
   self.assertEqual(day.locator('[data-band=Varianta]').count(),1)
   # A successful server candidate enables one explicit approval.
   page.evaluate("""a=>{const el=document.querySelector('smart-energy-ai-panel-v1410');el.draw=()=>{};el.h.callApi=async(m,u,b)=>{calls.push(b);if(b.command==='variant_save')return {accepted:true,applied_now:true,run_id:b.run_id,snapshot_id:b.snapshot_id,candidate_id:b.candidate_id};return {job_id:b.job_id,mode:'LIVE',status:'completed',run_id:'r2',snapshot_id:'snapshot',variant_days:[0],recommended_id:'own',created:a.t,reason:'Vyhodnoceno',candidates:[{id:'own',variant:'Vlastní plán',plan:{created:a.t,calendar_days:a.days,own_plan:{can_confirm:true,economics_ok:false},windows:[{start:a.t,end:a.t+1800,mode:'sell',power:2,end_soc:30}],economics:{ok:false}},metrics:{}}]}}}""",dict(t=t,days=days))
   page.locator('#variant-generate').click()
   from playwright.sync_api import expect
   expect(page.locator('#variant-save')).to_be_enabled()
   self.assertIn('Ekonomická podmínka nesplněna',page.locator('#variant-detail').inner_text())
   page.locator('#variant-save').click()
   page.wait_for_function('calls.length===3')
   self.assertEqual(page.evaluate('calls[2].command'),'variant_save')
   self.assertTrue(page.evaluate('calls[2].confirm_own'))
   self.assertEqual(page.evaluate('calls[2].candidate_id'),'own')
   self.assertFalse(errors,errors);browser.close()
