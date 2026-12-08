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
  history=[dict(date=days[0]['date'],sources={'SIM':dict(stale=True,original={'windows':[dict(start=t,end=t+900,mode='charge',power=2,end_soc=60)]},display_windows=[dict(start=t,end=t+900,mode='sell',power=1,end_soc=55)])},observations=[dict(at=t+30,battery=-1,soc=40),dict(at=t+930,battery=None,soc=None)])]
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':1450,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<energie-ai-sim-panel-v132></energie-ai-sim-panel-v132>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""args=>{const el=document.querySelector('energie-ai-sim-panel-v132');el.d={row:{ts:args.t},calendar_days:args.days,plan_history:args.history};el.live={mode:'SIM'};el.q('#body').innerHTML='<div id="chart"></div><div id="chart-tomorrow"></div>';el.chart(0,'#chart');el.chart(1,'#chart-tomorrow')}""",dict(t=t,days=days,history=history))
   today=page.locator('#chart');tomorrow=page.locator('#chart-tomorrow')
   self.assertEqual(today.locator('input').get_attribute('max'),'99');self.assertEqual(tomorrow.locator('input').get_attribute('max'),'95')
   self.assertEqual(today.locator('svg').get_attribute('data-price-min'),'-1500');self.assertEqual(tomorrow.locator('svg').get_attribute('data-price-min'),'-1500')
   self.assertEqual(today.locator('svg').get_attribute('data-price-max'),'4500');self.assertEqual(tomorrow.locator('svg').get_attribute('data-price-max'),'4500')
   self.assertEqual(today.locator('[data-series=price]').get_attribute('d').count('M'),2)
   self.assertIn('neaktuální',today.inner_text());self.assertEqual(today.locator('[data-measured=battery]').count(),1)
   self.assertEqual(today.locator('[data-band]').count(),2);self.assertIn('SOC 40 %',today.locator('output').inner_text())
   self.assertIn('smíšený',today.locator('output').inner_text());self.assertIn('0 Kč/MWh',today.locator('output').inner_text())
   today.locator('input').fill('1');self.assertIn('Spot: —',today.locator('output').inner_text());self.assertIn('SOC —',today.locator('output').inner_text())
   page.set_viewport_size({'width':390,'height':844});self.assertTrue(today.locator('svg').is_visible());self.assertFalse(errors,errors);browser.close()
