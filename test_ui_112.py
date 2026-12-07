"""Browser contract tests against mocked HA API, not actual HA or devices."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright

class UI(unittest.TestCase):
    def test_mode_activation_export(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1600,'height':1000})
            errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('<energie-ai-sim-panel></energie-ai-sim-panel>')
            page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate('''() => {window.commands=[];window.ctrl={mode:'SIM',status:'Simulace',phase:'idle',version:'1.1.2',legacy_locked:true,recovery_pending:false,settings:{kapacita:50},settings_schema:{number:{kapacita:[50,1,100]},select:{},boolean:{}}};window.payload={row:{ts:Date.now()/1000,notes:[],status:'SIMULACE',stop:'off',summer:'Vypnuto',soc:21},windows:[],legacy:[],prices:{},nt:[],economics:[],days:[],timeline:[],recent:[],incidents:[],changes:[],missing:[]};let el=document.querySelector('energie-ai-sim-panel');el.hass={states:{},callApi:async(method,url,body)=>{if(method==='GET')return url.endsWith('control')?structuredClone(ctrl):structuredClone(payload);commands.push(body);if(body.command==='diagnostics_export')return {path:'/config/energie_ai_sim_data/energie_ai_sim_export.zip'};if(body.command==='preview')ctrl.preview={id:'p1',created:Date.now()/1000,plan:{windows:[]}};if(body.command==='arm'){if(body.confirm!=='OSTRY PROVOZ'||!body.ack_sale_risk)throw Error('rejected');ctrl.mode='LIVE';ctrl.plan=ctrl.preview.plan;}if(body.command==='stop'){ctrl.mode='STOP';ctrl.preview=null;}if(body.command==='sim')ctrl.mode='SIM';return structuredClone(ctrl)}};}''')
            page.locator('#sim.mode-sim').wait_for()
            self.assertEqual(page.locator('nav button').all_text_contents(),['Automatizace','Přehled a plán','Diagnostika','Nastavení automatizací'])
            self.assertEqual(page.locator('#livebar button[aria-pressed=true]').count(),1)
            page.locator('#settings').click();self.assertTrue(page.locator('#activation').is_visible());self.assertEqual(page.evaluate('commands.length'),0)
            page.locator('#preview').click();page.wait_for_function("ctrl.preview?.id==='p1'");self.assertTrue(page.locator('#arm').is_disabled())
            page.locator('#confirm').fill('OSTRY PROVOZ');self.assertTrue(page.locator('#arm').is_disabled());page.locator('#risk').check();self.assertTrue(page.locator('#arm').is_enabled())
            page.locator('#activation-cancel').click();self.assertFalse(page.locator('#activation').is_visible());self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('#settings').click();self.assertTrue(page.locator('#arm').is_disabled());page.locator('#confirm').fill('OSTRY PROVOZ');page.locator('#risk').check();page.locator('#arm').click();page.locator('#settings.mode-live').wait_for();self.assertFalse(page.locator('#activation').is_visible())
            page.locator('#stop').click();page.locator('#stop.mode-stop').wait_for();page.locator('#sim').click();page.locator('#sim.mode-sim').wait_for()
            page.locator('nav button').nth(1).click();self.assertIn('Spotové ceny a plán',page.locator('#body').inner_text())
            page.locator('nav button').nth(2).click();page.locator('#generate').click();page.get_by_text('Diagnostika vytvořena:',exact=False).wait_for();self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('nav button').nth(3).click();self.assertFalse(page.locator('#body #arm').count());self.assertIn('Auto – nízký tarif',page.locator('#body').inner_text());self.assertFalse(errors,errors)
            browser.close()
