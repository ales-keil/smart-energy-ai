"""Regression tests of versioned panel, backend failure display and additional commands."""
import asyncio, copy, json, pathlib, tempfile, unittest
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_live_110 import FakeCo, epoch, fixtures
from energie_ai_sim.live import Live, DEFAULT
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.journal import Journal
from energie_ai_sim.data_backup import maintenance

class StopTests(unittest.IsolatedAsyncioTestCase):
    async def test_unblock_no_start_and_stop_house(self):
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder)
            cfg=copy.deepcopy(MODES);cfg['enabled'].update(auto_nt=True,house_nt=True,manual_sale=True);l.data['mode_config']=cfg
            await l.command({'command':'stop_house_modes'})
            self.assertTrue(l.mode_config()['enabled']['auto_nt']);self.assertFalse(any(v for k,v in l.mode_config()['enabled'].items() if not k.startswith('auto_')))
            await l.command({'command':'stop_all_modes'});await l.command({'command':'unblock'})
            self.assertEqual(l.data['mode'],'SIM');self.assertFalse(any(l.mode_config()['enabled'].values()));self.assertFalse(co.hass.services.calls)
    async def test_unblock_rejects_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,epoch(2));l=Live(co,co.journal.folder);l.data.update(mode='STOP',snapshot={'x':1})
            with self.assertRaises(ValueError):await l.command({'command':'unblock'})
            self.assertEqual(l.data['mode'],'STOP')

class BackupSelection(unittest.TestCase):
    def test_select_specific_archive(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{});j.folder.mkdir();j.model_path.write_text('{"a":1}');old=maintenance(j,'backup',DEFAULT,MODES)['path'];j.model_path.write_text('{"a":2}');maintenance(j,'backup',DEFAULT,MODES);j.model_path.write_text('{"a":3}')
            with self.assertRaises(ValueError):maintenance(j,'restore',DEFAULT,MODES,'../bad.zip')
            r=maintenance(j,'restore',DEFAULT,MODES,Path(old).name);self.assertEqual(json.loads(j.model_path.read_text())['a'],1);Path(r['marker']).unlink()

class PanelFailure(unittest.TestCase):
    def test_old_element_registered_and_backend_recovers(self):
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=__import__('os').environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox']);page=b.new_page();errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('<energie-ai-sim-panel-v1400></energie-ai-sim-panel-v1400>');page.evaluate("customElements.define('energie-ai-sim-panel',class extends HTMLElement{})")
            page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate('''() => {window.ok=false;const el=document.querySelector('energie-ai-sim-panel-v1400');el.hass={callApi:async(m,url)=>{if(!ok)throw {body:{error:'SQLite je nedostupná'}};if(url.endsWith('control'))return {mode:'SIM',status:'Simulace',phase:'idle',version:'1.4.0',settings:{},settings_schema:{number:{},select:{},boolean:{}}};return {row:{ts:Date.now()/1000,notes:[],status:'SIMULACE',stop:'samostatný profil',summer:'Vypnuto'},prices:{},windows:[],legacy:[],nt:[],economics:[],days:[],timeline:[],recent:[],incidents:[],changes:[],missing:[]}}}}''')
            page.locator('#retry').wait_for();self.assertIn('SQLite je nedostupná',page.locator('#body').inner_text());self.assertNotIn('Načítám měření',page.locator('#body').inner_text());page.evaluate('ok=true');page.locator('#retry').click();page.locator('#sim.mode-sim').wait_for();page.locator('nav button').nth(1).click();self.assertEqual(page.locator('#chart h3').inner_text(),'Dnes');self.assertEqual(page.locator('#chart-tomorrow h3').inner_text(),'Zítra');self.assertIn('Kalendářní data nedostupná',page.locator('#chart-tomorrow').inner_text());self.assertFalse(errors,errors);b.close()
