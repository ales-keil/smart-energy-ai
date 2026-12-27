"""FIX-140-05/06: actual persistence tiers, immutable upgrade and compact UI."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_live_110 import DEFAULT,FakeCo,epoch
from test_shared_controller_132 import setup_frame
from energie_ai_sim.diagnostic_policy import LEVELS,sample_record
from energie_ai_sim.runtime_audit import RuntimeAudit,append_log
from energie_ai_sim.journal import Journal
from energie_ai_sim.live import Live,clean_settings
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.storage_runtime import activate,encode_config,decode_config
from energie_ai_sim.revisions import Revisions

class DiagnosticLevels(unittest.TestCase):
    def test_real_persisted_events_and_safety_all_levels(self):
        counts=[]
        for level in LEVELS:
            with self.subTest(level=level),tempfile.TemporaryDirectory() as d:
                audit=RuntimeAudit(d);j=Journal(d,{'paired':False})
                activate(j,DEFAULT,MODES);audit.level=level
                for event,severity,detail in (
                    ('startup_complete','INFO',{}),
                    ('api_command','INFO',{'command':'stop'}),
                    ('self_check_complete','INFO',{}),
                    ('self_check_start','INFO',{'trigger':'periodic'}),
                    ('measurement_cycle','DEBUG',{'soc':55,'mode':'SIM','reason':'decision','battery':1,'automation_sim':{'decisions':[1],'commands':[2]}}),
                    ('controller_cycle','DEBUG',{'mode':'SIM','phase':'idle'}),
                    ('controller_cycle','DEBUG',{'mode':'STOP','recovery_pending':True,'pending':{'entity':'number.x'}}),
                    ('measurement_inputs','DEBUG',{'states':{'sensor.x':5}}),
                    ('critical_test','ERROR',{'error':'fault'}),
                    ('contract_export_limit','WARNING',{'active':True})):
                    audit.write(event,severity,**detail)
                append_log(j.folder,'live_events.jsonl',dict(event='restore_retry',level='WARNING',ts=epoch(2)))
                with j.storage.transaction() as db:
                    rows=[(event,j.storage.get(db,h)) for event,h in db.execute('SELECT event,payload_hash FROM runtime_events ORDER BY seq')]
                events=[name for name,_ in rows]
                counts.append(len(events))
                for name in ('startup_complete','api_command','self_check_complete','critical_test','contract_export_limit','restore_retry'):
                    self.assertIn(name,events)
                self.assertTrue(any(x.get('recovery_pending') for n,x in rows if n=='controller_cycle'))
                if level=='LOW':self.assertNotIn('measurement_cycle',events)
                else:
                    record=next(x for n,x in rows if n=='measurement_cycle')
                    self.assertEqual(record['soc'],55)
                    self.assertEqual('reason' in record,level in ('HIGH','DEBUG'))
                    if level=='HIGH':self.assertNotIn('commands',record['automation_sim'])
                self.assertEqual('measurement_inputs' in events,level=='DEBUG')
        self.assertEqual(counts,sorted(set(counts)),counts)
        print('FIX140_DIAGNOSTIC_EVENT_COUNTS',dict(zip(LEVELS,counts)))

    def test_measurement_payload_and_no_mutation(self):
        row=dict(soc=50,battery=0,grid=None,input_quality={'battery':'fresh'},measured_ages={'soc':3},price=0,
                 automation_sim={'mode':'SIM','decisions':[{'reason':'test'}],'commands':[{'entity':'number.x'}]})
        before=copy.deepcopy(row)
        for level in LEVELS:
            stored=sample_record(row,{'sensor.x':{'state':0}},None,level)
            for k in ('soc','battery','grid','input_quality','measured_ages','price'):
                self.assertEqual(stored[k],row[k])
            self.assertEqual(stored['automation_sim']['decisions'],row['automation_sim']['decisions'])
            self.assertEqual('debug_inputs' in stored,level=='DEBUG')
            self.assertEqual('commands' in stored['automation_sim'],level in ('HIGH','DEBUG'))
        self.assertEqual(row,before)

    def test_real_journal_samples_all_levels(self):
        from test_live_110 import fixtures
        from energie_ai_sim.journal import unpack
        results=[]
        for level in LEVELS:
            with self.subTest(level=level),tempfile.TemporaryDirectory() as d:
                t=epoch(2);raw,opts=fixtures(t);opts['paired']=False
                j=Journal(d,opts)
                j.local_settings,j.mode_config,_=activate(j,dict(DEFAULT,logovani=level),MODES)
                r=j.tick(copy.deepcopy(raw),t)
                with j.storage.transaction() as db:
                    rows=db.execute('SELECT data FROM samples ORDER BY ts').fetchall()
                    self.assertEqual(len(rows),1)
                    stored=unpack(rows[0][0])
                    self.assertEqual('debug_inputs' in stored,level=='DEBUG')
                    for key in ('soc','battery','grid','house','pv','price','tariff','measured_ages','input_quality'):
                        self.assertEqual(stored.get(key),r['row'].get(key),key)
                    results.append(tuple(stored.get(k) for k in ('soc','battery','grid','house','pv','price','tariff')))
        self.assertTrue(all(x==results[0] for x in results))

    def test_old_normal_archive_and_current_restore(self):
        from energie_ai_sim.data_backup import maintenance,extract
        from energie_ai_sim.storage_runtime import archive_configuration,save_checkpoint
        with tempfile.TemporaryDirectory() as d,tempfile.TemporaryDirectory() as tmp:
            j=Journal(d,{'paired':False});settings,modes,first=activate(j,DEFAULT,MODES)
            original=encode_config(settings,modes,j.options)
            original['diagnostics']['setting:logovani']='NORMAL'
            old=Revisions(j.storage,lambda c:c).save(original,expected=first,source='old_normal')
            j.config_cache=original;j.config_revision=old
            backup=maintenance(j,'backup',settings,modes)
            stage=Path(tmp);manifest=extract(Path(backup['path']),stage)
            old_manifest=copy.deepcopy(manifest)
            old_manifest['settings']['logovani']='NORMAL'
            archived,_=archive_configuration(stage,old_manifest)
            self.assertEqual(archived['diagnostics']['setting:logovani'],'NORMAL')
            self.assertEqual(decode_config(archived)[0]['logovani'],'MED')
            data={'mode':'STOP','snapshot':{},'pending':None,'settings':dict(settings,logovani='HIGH'),'mode_config':modes}
            save_checkpoint(j,j.folder/'live_state.json',data,data['settings'],modes)
            append_log(j.folder,'runtime.jsonl',dict(event='retained_after_backup',level='INFO',ts=epoch(2)))
            restored=maintenance(j,'restore',data['settings'],modes,Path(backup['path']).name)
            self.assertEqual(j.local_settings['logovani'],'MED')
            with j.storage.transaction() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM runtime_events WHERE event='retained_after_backup'").fetchone()[0],1)
            Path(restored['marker']).unlink()

    def test_old_normal_revision_immutable_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            j=Journal(d,{'paired':False});_,_,first=activate(j,DEFAULT,MODES)
            original=encode_config(DEFAULT,MODES,j.options)
            original['diagnostics']['setting:logovani']='NORMAL'
            # Represent a genuine old revision without normalizing its payload.
            old=Revisions(j.storage,lambda c:c).save(original,expected=first,source='old_normal')
            self.assertEqual(decode_config(original)[0]['logovani'],'MED')
            self.assertEqual(original['diagnostics']['setting:logovani'],'NORMAL')
            j2=Journal(d,{'paired':False});settings,_,rev=activate(j2,DEFAULT,MODES)
            self.assertEqual(settings['logovani'],'MED')
            self.assertNotEqual(rev,old)
            self.assertEqual(j2.revisions.get(old)['config']['diagnostics']['setting:logovani'],'NORMAL')
            self.assertEqual(activate(j2,DEFAULT,MODES)[2],rev)
            self.assertEqual(clean_settings(dict(DEFAULT,logovani='DEBUG'))['logovani'],'DEBUG')
            with self.assertRaises(ValueError):clean_settings(dict(DEFAULT,logovani='INVALID'))

class DiagnosticCommand(unittest.IsolatedAsyncioTestCase):
    async def test_level_in_stop_persists_without_transport_and_keeps_history(self):
        with tempfile.TemporaryDirectory() as d:
            co=FakeCo(d,epoch(2));j=co.journal;activate(j,DEFAULT,MODES)
            co.audit=RuntimeAudit(d)
            live=Live(co,j.folder);live.data['mode']='STOP'
            for level in LEVELS:
                await live.command({'command':'diagnostic_settings','settings':{'logovani':level}})
                self.assertEqual(live.settings()['logovani'],level)
                self.assertEqual(co.audit.level,level)
                self.assertEqual(live.data['mode'],'STOP')
            with j.storage.transaction() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM runtime_events WHERE event='diagnostic_settings'").fetchone()[0],4)
            self.assertFalse(co.hass.services.calls)
            self.assertEqual(Live(co,j.folder).settings()['logovani'],'DEBUG')

class DiagnosticBrowser(unittest.TestCase):
    def test_groups_and_actions_without_measurements(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (1450,390):
                page=browser.new_page(viewport={'width':width,'height':900})
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<smart-energy-ai-panel-v1410></smart-energy-ai-panel-v1410>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{const el=document.querySelector('smart-energy-ai-panel-v1410');el.page=2;el.live={mode:'STOP',settings:{logovani:'MED',export_obdobi:'Vše'},mode_config:{enabled:{},parameters:{}},layout_revision:1};el.health={version:'1.4.4',stages:{startup:{status:'OK',detail:'loaded'}},self_check:{status:'ERROR',blockers:['Test ochrany'],checked_at:1},checks:[{name:'BMS',status:'ERROR',detail:'Nedostupné'}],log_writable:true,storage_report:{integrity:'OK',total_bytes:1048576,growth:{bytes_per_day:100}}};window.calls=[];el.h={callApi:async(m,u,b)=>{calls.push(b);if(b.notices)return {notices:true,rows:[{ts:1,event:'notification',notice:{channel:'persistent',delivered:true,reason_code:'grid_alarm',title:'Smart Energy AI',message:'Odběr <b>Grid</b>'}}],matches:1,period:b.period};if(b.command==='logs_search')return {rows:[{ts:1,source:'runtime',level:'ERROR',event:'fault',record:'DETAIL'}],matches:1,scanned:1,period:'Vše',unknown_time:0,issues:[]};if(b.command==='diagnostics_export')return {path:'diagnostics.zip'};if(b.command==='github_diagnostics_send')return {ok:true,partial:false,token_saved:true,bytes:1024,url:'https://github.com/ales-keil/smart-energy-ai/tree/diagnostics/2027-01-15_120000Z_123456abcdef'};if(b.command==='data_backup')return {...el.live,maintenance_result:{command:'data_backup',path:'backup.zip'}};if(b.command==='diagnostic_settings'){Object.assign(el.live.settings,b.settings);return el.live}return el.live}};el.draw()}""")
                self.assertEqual(page.locator('#body > article h2').first.inner_text(),'Nastavení diagnostiky')
                for group in ('logs','export','model','backup','health-detail','storage-detail'):
                    self.assertIsNone(page.locator('[data-diag-group='+group+']').get_attribute('open'))
                self.assertTrue(page.get_by_text('BMS: Nedostupné',exact=True).is_visible())
                slider=page.locator('[data-choice=logovani]')
                self.assertEqual(slider.get_attribute('max'),'3')
                slider.press('End')
                page.wait_for_function("calls.some(x=>x.command==='diagnostic_settings'&&x.settings.logovani==='DEBUG')")
                page.locator('[data-diag-group=logs] > summary').click()
                page.locator('#log-search').click()
                page.get_by_text('fault',exact=True).wait_for()
                self.assertIsNotNone(page.locator('[data-diag-group=logs]').get_attribute('open'))
                self.assertFalse(page.get_by_text('DETAIL',exact=True).is_visible())
                page.locator('.diagnostic-log-row summary').click()
                self.assertTrue(page.get_by_text('DETAIL',exact=True).is_visible())
                page.locator('#notice-history').click()
                page.get_by_text('Odběr <b>Grid</b>',exact=True).wait_for()
                self.assertIn('grid_alarm',page.locator('.diagnostic-log-row').inner_text())
                self.assertTrue(page.evaluate("calls.some(x=>x.command==='logs_search'&&x.notices)"))
                page.locator('[data-diag-group=export] > summary').click()
                export_slider=page.locator('[data-choice=export_obdobi]')
                self.assertEqual(json.loads(export_slider.get_attribute('data-choice-options')),['1 hodina','2 hodiny','24 hodin','7 dní','30 dní','Vše'])
                self.assertEqual(page.locator('[data-log-filter=period] option').all_text_contents(),['1 hodina','2 hodiny','24 hodin','7 dní','30 dní','Vše'])
                export_slider.press('Home')
                page.wait_for_function("calls.some(x=>x.command==='diagnostic_settings'&&x.settings.export_obdobi==='1 hodina')")
                page.locator('#generate').click()
                page.get_by_text('Diagnostika vytvořena:',exact=False).wait_for()
                self.assertEqual(page.evaluate("calls.filter(x=>x.command==='diagnostics_export').length"),1)
                page.locator('#github-diagnostics').click()
                self.assertTrue(page.locator('#github-diagnostics-dialog').is_visible())
                self.assertEqual(page.locator('#github-token').get_attribute('type'),'password')
                page.locator('#github-cancel').click()
                self.assertEqual(page.evaluate("calls.filter(x=>x.command==='github_diagnostics_send').length"),0)
                page.locator('#github-diagnostics').click()
                page.locator('#github-token').fill('github_pat_'+'x'*36)
                page.locator('#github-confirm').click()
                page.get_by_text('Report odeslán.',exact=False).wait_for()
                self.assertEqual(page.locator('#github-token').input_value(),'')
                self.assertEqual(page.evaluate("calls.filter(x=>x.command==='github_diagnostics_send')[0].confirm"),'public_24h')
                self.assertTrue(page.get_by_text('Otevřít report na GitHubu').is_visible())
                self.assertFalse(errors,errors);page.close()
            browser.close()
