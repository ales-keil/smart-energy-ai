"""Browser contract for preference learning controls; no hardware."""
import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright

class PreferenceBrowser(unittest.TestCase):
 def test_toggle_reset_and_history(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');window.calls=[];window.v={available:true,enabled:true,revision:1,learned:'throughput',samples:5,total:7,scores:{throughput:5},strength:'dostatek důkazů'};el.live={mode:'LIVE',settings:{strategie_prodeje:'AI preference'},preference_learning:v};el.draw=()=>{el.q('#body').innerHTML=el.preferenceBlock();el.bindPreferences()};el.h={callApi:async(m,u,b)=>{calls.push(b);if(b.command==='preferences_status')return {...v,history:[{at:1,mode:'LIVE',informative:true,reason:'Srovnatelný kompromis',user_reason:'Test',offered:[{},{}],selected_id:'b',recommended_id:'a'}]};if(b.action==='enabled')v.enabled=b.enabled;else{v.samples=0;v.learned=null}v.revision++;return {...v}}};el.draw()}""")
   self.assertIn('Menší průtok',page.locator('#body').inner_text())
   page.locator('#preferences-toggle').click()
   page.get_by_text('Preference potvrzeny.',exact=False).wait_for()
   self.assertEqual(page.evaluate('calls[0]'),dict(command='preferences_config',action='enabled',enabled=False,expected=1))
   page.locator('#preferences-history').click()
   page.get_by_text('Historie načtena.',exact=True).wait_for()
   self.assertIn('Srovnatelný kompromis',page.locator('#body').inner_text())
   page.on('dialog',lambda dialog:dialog.accept())
   page.locator('#preferences-reset').click()
   page.get_by_text('Preference potvrzeny.',exact=False).wait_for()
   self.assertEqual(page.evaluate('calls[2]'),dict(command='preferences_config',action='reset',confirm='reset_preferences',expected=2))
   self.assertIn('Zatím neurčena',page.locator('#body').inner_text())
   self.assertIn('Srovnatelný kompromis',page.locator('#body').inner_text())
   self.assertFalse(errors,errors);browser.close()
