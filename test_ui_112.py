"""Browser contract tests against mocked HA API, not actual HA or devices."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright

class UI(unittest.TestCase):
    def test_mode_activation_export(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=__import__('os').environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1600,'height':1000})
            errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('<energie-ai-sim-panel></energie-ai-sim-panel>')
            page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate('''() => {window.commands=[];window.ctrl={mode:'SIM',status:'Simulace',phase:'idle',version:'1.1.2',legacy_locked:true,recovery_pending:false,settings:{kapacita:50},settings_schema:{number:{kapacita:[50,1,100]},select:{},boolean:{}}};window.payload={row:{ts:Date.now()/1000,notes:[],status:'SIMULACE',stop:'off',summer:'Vypnuto',soc:21},windows:[],legacy:[],prices:{},nt:[],economics:[],days:[],timeline:[],recent:[],incidents:[],changes:[],missing:[]};let el=document.querySelector('energie-ai-sim-panel');el.hass={states:{},callApi:async(method,url,body)=>{if(method==='GET')return url.endsWith('control')?structuredClone(ctrl):structuredClone(payload);commands.push(body);if(body.command==='diagnostics_export')return {path:'/config/energie_ai_sim_data/energie_ai_sim_export.zip'};if(body.command==='preview')ctrl.preview={id:'p1',created:Date.now()/1000,plan:{windows:[]}};if(body.command==='arm'){if(body.confirm!=='OSTRY PROVOZ'||!body.ack_sale_risk)throw Error('rejected');ctrl.mode='LIVE';ctrl.plan=ctrl.preview.plan;}if(body.command==='stop'){ctrl.mode='STOP';ctrl.preview=null;}if(body.command==='sim')ctrl.mode='SIM';return structuredClone(ctrl)}};}''')
            page.locator('#sim.mode-sim').wait_for()
            self.assertEqual(page.locator('nav button').all_text_contents(),['Automatizace','Přehled a plán','Diagnostika','Nastavení automatizací','Konfigurace napojení'])
            self.assertEqual(page.locator('#livebar button[aria-pressed=true]').count(),1)
            page.locator('#settings').click();self.assertTrue(page.locator('#activation').is_visible());self.assertEqual(page.evaluate('commands.length'),0)
            page.locator('#preview').click();page.wait_for_function("ctrl.preview?.id==='p1'");self.assertTrue(page.locator('#arm').is_disabled())
            page.locator('#confirm').fill('OSTRY PROVOZ');self.assertTrue(page.locator('#arm').is_disabled());page.locator('#risk').check();self.assertTrue(page.locator('#arm').is_enabled())
            page.locator('#activation-cancel').click();self.assertFalse(page.locator('#activation').is_visible());self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('#settings').click();self.assertTrue(page.locator('#arm').is_disabled());page.locator('#confirm').fill('OSTRY PROVOZ');page.locator('#risk').check();page.locator('#arm').click();page.locator('#settings.mode-live').wait_for();self.assertFalse(page.locator('#activation').is_visible())
            page.locator('#stop').click();page.locator('#stop.mode-stop').wait_for();page.locator('#sim').click();page.locator('#sim.mode-sim').wait_for()
            page.locator('nav button').nth(1).click();self.assertIn('Spotové ceny a plán',page.locator('#body').inner_text())
            page.locator('nav button').nth(2).click();page.locator('[data-diag-group=export] summary').click();page.locator('#generate').click();page.get_by_text('Diagnostika vytvořena:',exact=False).wait_for();self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('nav button').nth(3).click();self.assertFalse(page.locator('#body #arm').count());self.assertIn('Auto – nízký tarif',page.locator('#body').inner_text());self.assertFalse(errors,errors)
            browser.close()

    def test_native_mode_settings_and_exclusive_ack(self):
        import json
        from test_live_110 import DEFAULT
        from energie_ai_sim.mode_coordinator import DEFAULT as cfg,NUM,BOOL,NAMES,LABELS
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=__import__('os').environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('<energie-ai-sim-panel></energie-ai-sim-panel>');page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            initial=dict(mode='SIM',status='Simulace',phase='idle',version='1.2.0-dev.2',native_profile=True,native_ready=True,legacy_locked=False,recovery_pending=False,settings={'kapacita':50},settings_schema={'number':{'kapacita':[50,1,100]},'select':{},'boolean':{}},mode_config=cfg,mode_schema={'number':NUM,'boolean':BOOL,'labels':LABELS,'names':NAMES})
            page.evaluate("""initial=>{window.ctrl=initial;window.commands=[];let el=document.querySelector('energie-ai-sim-panel');el.hass={states:{},callApi:async(method,url,body)=>{if(method==='GET')return url.endsWith('control')?structuredClone(ctrl):{row:{ts:Date.now()/1000,notes:[],status:'SIMULACE',stop:'samostatný profil',summer:'Vypnuto',soc:40},windows:[],legacy:[],prices:{},nt:[],economics:[],days:[],timeline:[],recent:[],incidents:[],changes:[],missing:[]};commands.push(body);if(body.command==='set_mode_enabled')ctrl.mode_config.enabled[body.key]=body.value;if(body.command==='set_battery_mode'){ctrl.mode_config.enabled.battery_ai=body.value!=='off';if(body.value!=='off')ctrl.mode_config.parameters.battery_ai_policy=body.value;}if(body.command==='mode_settings'){if(window.rejectSettings)throw {body:{error:'Test odmítnutí nastavení'}};Object.assign(ctrl.mode_config.parameters,body.parameters)};if(body.command==='preview')ctrl.preview={id:'p1',created:Date.now()/1000,plan:{windows:[]},mode_config:ctrl.mode_config};if(body.command==='arm'){if(!body.ack_exclusive)throw Error('rejected');ctrl.mode='LIVE';ctrl.native_active=true;ctrl.plan=ctrl.preview.plan;}if(body.command==='stop_all_modes'){ctrl.mode='STOP';for(const k in ctrl.mode_config.enabled)ctrl.mode_config.enabled[k]=false;}if(body.command==='data_backup')ctrl.maintenance_result={command:body.command,path:'/config/backup/data.zip'};return structuredClone(ctrl)}};}""",initial)
            page.locator('[data-mode=auto_nt]').wait_for();self.assertEqual(page.locator('[data-mode]').count(),6);self.assertEqual(page.locator('[data-battery-mode]').count(),1);page.locator('[data-mode=auto_nt]').click();page.wait_for_function('ctrl.mode_config.enabled.auto_nt===true');page.locator('[data-battery-mode]').press('End');page.wait_for_function("ctrl.mode_config.parameters.battery_ai_policy==='ai'");self.assertEqual(page.locator('[data-battery-mode]').input_value(),'2')
            page.locator('[data-configure=auto_nt]').click()
            self.assertTrue(page.locator('[data-mode-form=auto_nt]').is_visible())
            self.assertFalse(page.locator('[data-mode-form=auto_fve]').is_visible())
            for key in ('auto_fve','auto_grid'):
                page.locator('[data-fold='+key+'] > summary').click()
            page.locator('[data-mk=auto_nt_target]').fill('83');page.locator('[data-mode-form=auto_fve] [data-mk=auto_fve_target]').fill('87');page.locator('[data-mode-form=auto_nt] button[type=submit]').click();page.wait_for_function('ctrl.mode_config.parameters.auto_nt_target===83');self.assertEqual(page.evaluate('commands.at(-1).parameters'),{'auto_nt_target':83});self.assertEqual(page.locator('[data-mk=auto_fve_target]').input_value(),'87');page.locator('[data-mode-form=auto_fve] button[type=submit]').click();page.wait_for_function('ctrl.mode_config.parameters.auto_fve_target===87');self.assertEqual(page.evaluate('commands.at(-1).parameters'),{'auto_fve_target':87});self.assertEqual(page.evaluate('ctrl.mode_config.parameters.auto_grid_target'),80)
            page.locator('[data-mk=auto_grid_target]').fill('90');page.evaluate('window.rejectSettings=true');page.locator('[data-mode-form=auto_grid] button[type=submit]').click();page.get_by_text('Test odmítnutí nastavení',exact=True).wait_for();self.assertEqual(page.locator('[data-mk=auto_grid_target]').input_value(),'90');self.assertEqual(page.evaluate('ctrl.mode_config.parameters.auto_grid_target'),80)
            page.evaluate('window.rejectSettings=false');page.locator('[data-mode-form=auto_grid] [data-reset]').click();self.assertEqual(page.locator('[data-mk=auto_grid_target]').input_value(),'80');self.assertTrue(page.locator('[data-mode-form=auto_grid] button[type=submit]').is_disabled())
            page.set_viewport_size({'width':390,'height':844});self.assertTrue(page.locator('[data-mode-form=auto_nt]').is_visible());self.assertEqual(page.locator('[data-mode-form]').count(),5);self.assertEqual(page.locator('[data-mode]').count(),0);self.assertEqual(page.locator('[data-battery-mode]').count(),0);self.assertEqual(page.locator('[data-mode-status]').count(),7)
            page.set_viewport_size({'width':1600,'height':1000})
            page.locator('#settings').click();page.locator('#preview').click();page.wait_for_function("ctrl.preview?.id==='p1'");page.locator('#confirm').fill('OSTRY PROVOZ');page.locator('#risk').check();self.assertTrue(page.locator('#arm').is_disabled());page.locator('#exclusive').check();page.locator('#arm').click();page.locator('#settings.mode-live').wait_for()
            page.locator('nav button').nth(0).click();page.locator('#stop-all').click();page.locator('#stop.mode-stop').wait_for();self.assertFalse(page.evaluate('Object.values(ctrl.mode_config.enabled).some(Boolean)'))
            page.locator('nav button').nth(2).click();page.on('dialog',lambda dialog:dialog.accept());page.locator('[data-diag-group=backup] summary').click();page.locator('[data-data=backup]').click();page.get_by_text('Záloha vytvořena: /config/backup/data.zip',exact=True).wait_for();self.assertFalse(errors,errors);browser.close()
