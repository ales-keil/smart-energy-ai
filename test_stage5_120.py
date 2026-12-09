"""Final desktop candidate: presentation, no-write preview, selective STOP and UI contracts."""
import copy, os, tempfile, unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_live_110 import fixtures, epoch, FakeCo
from energie_ai_sim.journal import Journal
from energie_ai_sim.live import DEFAULT, Live, PRICE
from energie_ai_sim.mode_coordinator import DEFAULT as MODES, NUM, BOOL, NAMES, LABELS

class Preview(unittest.TestCase):
    def test_preview_has_no_storage_or_plan_side_effects(self):
        with tempfile.TemporaryDirectory() as d:
            t=epoch(2);raw,opts=fixtures(t);opts['paired']=False
            j=Journal(d,opts);j.local_settings=copy.deepcopy(DEFAULT)
            result=j.tick(copy.deepcopy(raw),t);self.assertTrue(result['windows'])
            previous=copy.deepcopy(j.plan);old_model=j.model_path.read_bytes();old_db=j.path.read_bytes()
            config=copy.deepcopy(j.mode_config);snapshot=copy.deepcopy(raw)
            preview=j.preview_plan(raw,t,DEFAULT,config)
            self.assertEqual(preview['plan']['windows'],previous['windows'])
            self.assertEqual(j.plan,previous);self.assertEqual(j.model_path.read_bytes(),old_model);self.assertEqual(j.path.read_bytes(),old_db)
            self.assertEqual(raw,snapshot);self.assertEqual(j.mode_config,config)
            bms=result['presentation']['bms'];self.assertAlmostEqual(bms['voltage_v'],52.1);self.assertGreater(bms['bms_kw'],0)
    def test_preview_rejects_stale_price(self):
        with tempfile.TemporaryDirectory() as d:
            t=epoch(2);raw,opts=fixtures(t);opts['paired']=False;raw[PRICE]['reported']=t-90000
            j=Journal(d,opts)
            with self.assertRaises(ValueError):j.preview_plan(raw,t,DEFAULT,MODES)
            self.assertFalse(j.path.exists());self.assertFalse(j.model_path.exists());self.assertEqual(j.plan,{})

class SelectiveStop(unittest.IsolatedAsyncioTestCase):
    async def test_only_battery_ai_and_manual_charge_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder)
            cfg=copy.deepcopy(MODES);cfg['enabled'].update(auto_nt=True,house_nt=True,manual_sale=True,manual_charge=True);cfg['parameters'].update(charge_from=co.t,charge_to=co.t+3600)
            l.data['mode_config']=cfg;await l.command({'command':'stop_battery_modes'})
            enabled=l.mode_config()['enabled'];self.assertFalse(enabled['battery_ai']);self.assertFalse(enabled['manual_charge']);self.assertTrue(enabled['auto_nt']);self.assertTrue(enabled['house_nt']);self.assertTrue(enabled['manual_sale']);self.assertFalse(co.hass.services.calls)

class Desktop(unittest.TestCase):
    def test_final_panels_preview_recalc_and_isolated_diagnostics(self):
        initial=dict(mode='SIM',status='Simulace',phase='idle',version='1.4.0',native_profile=True,native_ready=True,recovery_pending=False,settings={'kapacita':50},settings_schema={'number':{'kapacita':[50,1,100]},'select':{},'boolean':{'notify_plan':False}},mode_config=copy.deepcopy(MODES),mode_schema={'number':NUM,'boolean':BOOL,'labels':LABELS,'names':NAMES})
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1600,'height':1000});errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('<energie-ai-sim-panel-v1400></energie-ai-sim-panel-v1400>');page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate("""ctrl=>{window.ctrl=ctrl;window.commands=[];window.health={version:ctrl.version,stages:{},checks:[{name:'SQLite',status:'OK',detail:'quick_check OK',action:'Ověř databázi'}],log_writable:true,self_check:{status:'OK',checked_at:Date.now()/1000,trigger:'manual',interval_s:300,blockers:[],counts:{OK:1}}};window.payload={row:{ts:Date.now()/1000,notes:[],status:'SIMULACE',stop:'samostatný profil',summer:'Vypnuto',soc:40,trade_stats:{quality:'Čekám na uzavřený den'},site_stats:{periods:{}}},presentation:{bms:{voltage_v:52.1},forecast:{confidence:'málo dat'},registers:[{label:'Low SOC',value:'25',unit:'%'}]},windows:[],legacy:[],prices:{},nt:[],economics:[],days:[],timeline:[],recent:[],incidents:[],changes:[],missing:[]};let el=document.querySelector('energie-ai-sim-panel-v1400');el.hass={callApi:async(method,url,body)=>{if(method==='GET')return url.endsWith('control')?structuredClone(ctrl):url.endsWith('health')?structuredClone(window.health):structuredClone(payload);commands.push(body);if(body.command==='self_check')return structuredClone(window.health);if(body.command==='diagnostics_clear')return {removed:2,bytes:1024,failures:[]};if(body.command==='model_backup'||body.command==='data_backup')return {...structuredClone(ctrl),maintenance_result:{command:body.command,path:'/config/energie_ai_sim_data/backup/test.zip'}};if(body.command==='simulation_preview')return {created:Date.now()/1000,plan:{reason:'Nezávazný návrh',windows:[]}};if(body.command==='variant_generate')return {job_id:body.job_id,run_id:'test-empty',mode:body.mode,created:Date.now()/1000,candidates:[],reference:{},reason:'Žádná přípustná varianta'};if(body.command==='simulation_recalculate')return {...structuredClone(payload),live:ctrl};if(body.command==='stop_battery_modes')ctrl.mode_config.enabled.battery_ai=false;return structuredClone(ctrl)}};}""",initial)
            page.locator('#stop-battery').wait_for();self.assertIn('Úplné stavové zprávy',page.locator('#body').inner_text());self.assertIn('Potvrzené statistiky – celkem bez dneška',page.locator('#body').inner_text());page.locator('#stop-battery').click();page.wait_for_function('!ctrl.mode_config.enabled.battery_ai');self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('nav button').nth(3).click();self.assertIn('Nabíjecí limity BMS',page.locator('#body').inner_text());self.assertIn('Přímo ze střídače',page.locator('#body').inner_text());self.assertFalse(page.locator('#generate').count());self.assertEqual(page.locator('#import').count(),0)
            page.locator('#preview-sim').click();page.get_by_text('Nezávazný návrh',exact=False).wait_for();self.assertEqual(page.evaluate('commands.at(-1).command'),'simulation_preview');self.assertEqual(page.evaluate('ctrl.mode'),'SIM')
            page.locator('#recalculate-sim').click();self.assertTrue(page.locator('#variants').is_visible());self.assertEqual(page.evaluate('commands.at(-1).command'),'simulation_preview');page.locator('#variant-generate').click();page.wait_for_function("commands.at(-1).command==='variant_generate'");page.get_by_text('Žádná přípustná varianta',exact=False).wait_for();page.locator('#variant-close').click()
            page.locator('nav button').nth(1).click();self.assertNotIn('Učení a předpověď',page.locator('#body').inner_text());self.assertEqual(page.locator('#chart').count(),1);self.assertEqual(page.locator('#chart-tomorrow').count(),1);self.assertIn('Bez aktuálního schváleného plánu',page.locator('#body').inner_text());self.assertNotIn('Baterie AI – kandidát z měření',page.locator('#body').inner_text());self.assertEqual(page.locator('#preview-sim').count(),0)
            page.locator('nav button').nth(2).click();page.locator('[data-diag-group=extra-detail] > summary').click();page.locator('[data-diag-group=plan-technical] > summary').click();self.assertIn('Učení a předpověď',page.locator('#body').inner_text());self.assertEqual(page.locator('#generate').count(),1);self.assertEqual(page.locator('#preview-sim').count(),0);page.locator('#self-check').click();page.get_by_text('Kontrola dokončena: OK',exact=True).wait_for();self.assertEqual(page.evaluate('commands.at(-1).command'),'self_check')
            self.assertEqual(page.locator('#self-check-summary').inner_text(),'Self-check: OK')
            self.assertFalse(page.get_by_text('Ověř databázi',exact=True).is_visible())
            page.locator('[data-diag-group=health-detail] > summary').click()
            self.assertTrue(page.get_by_text('Ověř databázi',exact=True).is_visible())
            page.locator('[data-diag-group=health-detail] > summary').click()
            page.evaluate("window.health.self_check.status='ERROR';window.health.self_check.blockers=['SQLite: test fault'];window.health.checks[0].status='ERROR';window.health.checks[0].detail='test fault'")
            page.locator('#self-check').click();page.get_by_text('Kontrola dokončena: ERROR',exact=True).wait_for()
            self.assertEqual(page.locator('#self-check-summary').inner_text(),'Self-check: ERROR')
            self.assertIn('Produkce blokována: SQLite: test fault',page.locator('#body').inner_text())
            self.assertTrue(page.get_by_text('SQLite: test fault',exact=True).is_visible())
            page.locator('#settings').click();self.assertTrue(page.locator('#preview').is_disabled());self.assertTrue(page.locator('#arm').is_disabled());self.assertTrue(page.locator('#activation-stop').is_enabled())
            self.assertIn('Self-check: SQLite: test fault',page.locator('#activation-state').inner_text())
            page.locator('#activation-cancel').click()
            page.evaluate("window.health.self_check.status='OK';window.health.self_check.blockers=[];window.health.checks[0].status='OK';window.health.checks[0].detail='quick_check OK'")
            page.locator('#self-check').click();page.get_by_text('Kontrola dokončena: OK',exact=True).wait_for()
            page.locator('#settings').click();self.assertTrue(page.locator('#preview').is_enabled());self.assertTrue(page.locator('#arm').is_disabled())
            page.locator('#activation-cancel').click()
            page.on('dialog',lambda dialog:dialog.accept())
            page.locator('[data-diag-group=export] > summary').click()
            page.locator('#clear-diagnostics').click();page.get_by_text('Smazáno 2 souborů',exact=False).wait_for()
            self.assertEqual(page.evaluate('commands.at(-1)'),{'command':'diagnostics_clear','confirm':'diagnostics_clear'})
            page.locator('[data-diag-group=model] > summary').click();page.locator('[data-diag-group=backup] > summary').click()
            self.assertTrue(page.locator('[data-model=backup]').is_enabled());self.assertTrue(page.locator('[data-data=backup]').is_enabled());self.assertTrue(page.locator('[data-data=restore]').is_enabled())
            page.locator('[data-data=backup]').click();page.get_by_text('Záloha vytvořena:',exact=False).wait_for();self.assertEqual(page.evaluate('commands.at(-1)'),{'command':'data_backup','confirm':'data_backup'})
            self.assertFalse(any(c['command'] in ('preview','arm') for c in page.evaluate('commands')))
            self.assertEqual(page.evaluate('ctrl.mode'),'SIM');self.assertFalse(errors,errors);browser.close()
