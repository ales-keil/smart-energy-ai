"""TUV mobile UI contract, no physical calls."""
import os
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
class TuvBrowser(unittest.TestCase):
 def test_four_modes_manual_and_nt_and_learning(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');window.calls=[];window.v={enabled:true,available:true,mode:'LIVE',control:{b1_enabled:true,b2_mode:'AI'},config:{tuv_b1_max:70,tuv_b1_min:43,tuv_pump_start_below_max:10,tuv_pump_stop_below_max:15,tuv_transfer_reserve:3},observation:{t1:61,t2:35,heater_on:false,pump_on:false},learning:{available:true,enabled:true,revision:1,qualified:5,history:[]},offer:{id:'test',nt_start:1,nt_end:3600,max_seconds:60,target:68,circulation_possible:true,max_b1_kwh:.1,max_with_pump_kwh:.12,buy_kc:3.5}};el.live={mode:'LIVE',tuv:v};el.draw=()=>{el.q('#body').innerHTML=el.tuvCards();el.bindTuv()};el.h={callApi:async(m,u,b)=>{calls.push(b);if(b.action==='b2_mode')v.control.b2_mode=b.value;if(b.action==='manual_pump')v.manual_pump={end:3600};if(b.action==='nt_approve')v.approval={end:3600,circulation:b.scope==='both'};if(b.action==='learning_reset'){v.learning.qualified=0;v.learning.revision++}return structuredClone(v)}};el.draw()}""")
   self.assertEqual(page.locator('#tuv-mode-slider').get_attribute('max'),'3')
   page.locator('#tuv-mode-slider').evaluate("(e)=>{e.value='3';e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}")
   page.wait_for_function("calls.length===1")
   page.locator('#tuv-pump-manual').click()
   page.wait_for_function("calls.length===2")
   page.on('dialog',lambda dialog:dialog.accept())
   page.locator('#tuv-nt-both').click()
   page.wait_for_function("calls.length===3")
   page.locator('#tuv-learning-reset').click()
   page.wait_for_function("calls.length===4")
   self.assertEqual(page.evaluate('calls[0]'),dict(command='tuv_control',action='b2_mode',value='Manuál'))
   self.assertEqual(page.evaluate('calls[1]'),dict(command='tuv_control',action='manual_pump'))
   self.assertEqual(page.evaluate('calls[2]'),dict(command='tuv_control',action='nt_approve',id='test',scope='both',confirm='TUV NT'))
   self.assertEqual(page.evaluate('calls[3]'),dict(command='tuv_control',action='learning_reset',confirm='reset_tuv_learning',expected=1))
   self.assertFalse(errors,errors);browser.close()

 def test_parameter_slider_and_exact_value_in_stop(self):
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
   page=browser.new_page(viewport={'width':390,'height':844})
   page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
   page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
   page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');window.calls=[];el.live={mode:'STOP',tuv:{enabled:true,revision:7,config:{tuv_b1_max:70},schema:{tuv_b1_max:[null,1,95]}}};el.tuvSettingsExpanded=true;el.draw=()=>{el.q('#body').innerHTML=el.tuvSettingsBlock();el.bindTuv()};el.h={callApi:async(m,u,b)=>{calls.push(b);return {reload_pending:true,message:'Reload'}}};el.draw()}""")
   page.locator('[data-tuv-value="tuv_b1_max"]').fill('72')
   self.assertEqual(page.locator('[data-tuv-slider="tuv_b1_max"]').input_value(),'72')
   page.locator('#tuv-save-parameters').click()
   page.wait_for_function('calls.length===1')
   self.assertEqual(page.evaluate('calls[0]'),dict(command='tuv_parameters',expected=7,values={'tuv_b1_max':72}))
   browser.close()
