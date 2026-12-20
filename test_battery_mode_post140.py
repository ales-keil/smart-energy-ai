"""FIX-140-02: compatibility, effective planning, controller and UI contracts."""
import copy
import os
import tempfile
import unittest
from pathlib import Path
from test_live_110 import FakeCo, make_plan
from test_shared_controller_132 import setup_frame
from energie_ai_sim.live import DEFAULT, Live, own_states
from energie_ai_sim.mode_coordinator import (DEFAULT as MODES, clean, battery_mode,
    change_battery_mode, battery_settings)
from energie_ai_sim.engine import energy_preferences as pref
from energie_ai_sim.storage_runtime import encode_config, decode_config
from energie_ai_sim.native_runtime import decision_frame
from energie_ai_sim.planning_runtime import candidate

class BatteryPolicy(unittest.TestCase):
    def test_legacy_and_revision_roundtrip(self):
        old=copy.deepcopy(MODES)
        old['parameters'].pop('battery_ai_policy')
        self.assertEqual(battery_mode(clean(old)),'manual')
        old['enabled']['battery_ai']=False
        self.assertEqual(battery_mode(clean(old)),'off')
        settings=dict(DEFAULT,strategie_prodeje=pref.CONT,strategie_nabijeni=pref.NEEDED)
        modes=change_battery_mode(old,'ai')
        cfg=encode_config(settings,modes,{'paired':False})
        saved,restored,_,_=decode_config(cfg)
        self.assertEqual(battery_mode(restored),'ai')
        self.assertEqual(saved,settings)
        self.assertEqual(battery_settings(saved,restored)['strategie_prodeje'],pref.AI)
        self.assertEqual(battery_settings(saved,restored)['strategie_nabijeni'],pref.SMART)
        self.assertEqual(battery_settings(saved,change_battery_mode(restored,'manual')),settings)
        cfg['decision'].pop('parameters:battery_ai_policy')
        self.assertEqual(battery_mode(decode_config(cfg)[1]),'manual')
        with self.assertRaises(ValueError):change_battery_mode(old,'invalid')

    def test_effective_strategy_and_hard_limits(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        settings=dict(DEFAULT,strategie_prodeje=pref.CONT,strategie_nabijeni=pref.NEEDED)
        before=copy.deepcopy(settings)
        modes=change_battery_mode(cfg,'ai')
        effective=battery_settings(settings,modes)
        self.assertEqual({k:v for k,v in effective.items() if k not in ('strategie_prodeje','strategie_nabijeni')},
                         {k:v for k,v in settings.items() if k not in ('strategie_prodeje','strategie_nabijeni')})
        self.assertEqual(pref.state(own_states(raw,t,opts,settings,modes),pref.SALE),pref.AI)
        self.assertEqual(pref.state(own_states(raw,t,opts,settings,cfg),pref.SALE),pref.CONT)
        self.assertEqual(settings,before)

    def test_off_does_not_disable_house(self):
        raw,t,opts,cfg=setup_frame('house_nt')
        cfg=change_battery_mode(cfg,'ai')
        off=change_battery_mode(cfg,'off')
        self.assertTrue(off['enabled']['house_nt'])
        frame=decision_frame(raw,t,opts,off,DEFAULT,make_plan('charge',t-60,t+3600),{})
        self.assertEqual(frame['action']['owners'],['house_nt'])

    def test_real_candidate_uses_strategy(self):
        from energie_ai_sim.engine import nt_baterie as n
        raw,t,opts,cfg=setup_frame('battery_ai')
        raw[n.SOC]['state']='95'
        settings=dict(DEFAULT,kapacita=50,nt_do99=False,rezerva_dum=False,strategie_prodeje=pref.CONT)
        plan,_=candidate(raw,t,opts,change_battery_mode(cfg,'ai'),settings,{})
        self.assertIn(plan.get('ai_sale_preference'),(pref.LEGACY,pref.CONT,pref.PEAK,pref.MIX))
        self.assertTrue(plan.get('sale_comparison'))
        self.assertEqual(settings['strategie_prodeje'],pref.CONT)

class BatteryCommand(unittest.IsolatedAsyncioTestCase):
    async def test_saved_switch_and_live_gate(self):
        from test_native_120 import Service
        with tempfile.TemporaryDirectory() as folder:
            raw,t,opts,cfg=setup_frame('house_nt')
            co=FakeCo(folder,t);co.s=raw;co.journal.options=opts
            co.hass.services=Service(co)
            live=Live(co,co.journal.folder)
            live.data['mode_config']=cfg
            await live.command({'command':'set_battery_mode','value':'ai'})
            self.assertEqual(battery_mode(live.mode_config()),'ai')
            self.assertEqual(live.data['mode'],'STOP')
            self.assertEqual(co.hass.services.calls,[])
            restored=Live(co,co.journal.folder)
            self.assertEqual(battery_mode(restored.mode_config()),'ai')
            await live.command({'command':'set_battery_mode','value':'manual'})
            self.assertEqual(battery_mode(live.mode_config()),'manual')
            live.data.update(mode='LIVE',native=True)
            with self.assertRaises(ValueError):
                await live.command({'command':'set_battery_mode','value':'ai'})
            await live.command({'command':'set_battery_mode','value':'off'})
            self.assertEqual(battery_mode(live.mode_config()),'off')
            self.assertTrue(live.mode_config()['enabled']['house_nt'])
            self.assertEqual(co.hass.services.calls,[])

class BatteryBrowser(unittest.TestCase):
    def test_slider_keyboard_and_live_guard(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (390,1200):
                page=browser.new_page(viewport={'width':width,'height':844})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<smart-energy-ai-panel-v1405></smart-energy-ai-panel-v1405>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');window.calls=[];el.live={mode:'STOP',mode_config:{enabled:{battery_ai:true},parameters:{battery_ai_policy:'manual'}},battery_ai:{mode:'manual',effective:{},reason:'Vlastní parametry'}};el.control=(command,args)=>calls.push({command,...args});el.q('#body').innerHTML=el.modeToggle('battery_ai');el.bindModeToggles()}""")
                slider=page.locator('[data-battery-mode]')
                self.assertEqual(slider.count(),1)
                self.assertEqual(page.locator('[data-mode="battery_ai"]').count(),0)
                slider.focus();slider.press('End')
                self.assertEqual(page.evaluate('calls[0]'),{'command':'set_battery_mode','value':'ai'})
                self.assertIn('Manuál',page.locator('#body').inner_text())
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1405');el.live.mode='LIVE';el.q('#body').innerHTML=el.modeToggle('battery_ai');el.bindModeToggles()}""")
                slider.press('End')
                self.assertEqual(page.evaluate('calls.length'),1)
                self.assertEqual(slider.input_value(),'1')
                slider.press('Home')
                self.assertEqual(page.evaluate('calls[1]'),{'command':'set_battery_mode','value':'off'})
                self.assertFalse(errors,errors)
                page.close()
            browser.close()
