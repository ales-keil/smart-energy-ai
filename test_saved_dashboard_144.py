"""Saved controller revisions are distinct from live actions and candidates."""
import copy
import os
from pathlib import Path
import unittest
import test_daily_144 as base
from energie_ai_sim.dashboard_view import saved_view,archived_plan
from energie_ai_sim.live import Live


class Revision(unittest.IsolatedAsyncioTestCase):
    setUp=base.Daily.setUp
    prices=base.Daily.prices
    run_update=base.Daily.run_update

    async def test_saved_sim_after_stop_restart_and_blocked_inputs(self):
        await self.parent.persist()
        self.prices()
        await self.run_update()
        new=Live(self.co,self.co.journal.folder)
        for mode in ('STOP',):
            new.data['mode']=mode
            before=copy.deepcopy(new.data)
            saved=await saved_view(new)
            self.assertEqual(saved['mode'],'LIVE')
            self.assertEqual(saved['id'],self.parent.data['plan_id'])
            self.assertEqual(saved['plan'],self.parent.data['plan'])
            self.assertEqual(before,new.data)
            self.assertFalse(hasattr(new,'simulator'))
        self.assertFalse(self.co.hass.services.calls)

    async def test_only_confirmed_sources(self):
        self.parent.data.update(mode='STOP',plan_id='live',plan=self.old)
        self.assertEqual((await saved_view(self.parent))['id'],'live')
        async with self.parent.gate:
            self.assertEqual(await saved_view(self.parent),{'updating':True})
        self.parent.data.update(mode='SIM')
        self.assertIsNone(await saved_view(self.parent))
        history={'sources':{'candidate':{'latest':dict(self.old,id='draft',adopted_at=123)}}}
        self.assertIsNone(archived_plan(history))
        history['sources']['LIVE']={'latest':dict(self.old,id='saved',adopted_at=10)}
        self.assertEqual(archived_plan(history)['id'],'saved')


class SavedBrowser(unittest.TestCase):
    def test_confirmed_save_refresh_and_stop(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (390,1600):
                page=browser.new_page(viewport={'width':width,'height':920})
                page.set_content('<smart-energy-ai-panel-v1407></smart-energy-ai-panel-v1407>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{
                  const e=window.e=document.querySelector('smart-energy-ai-panel-v1407'),t=Date.now()/1000;
                  clearInterval(e.timer);
                  const plan=window.plan={created:t,horizon_end:t+900,windows:[{start:t,end:t+900,mode:'charge',power:3,end_soc:68}]};
                  const day={start:t-900,end:t+900,date:'2026-12-18',slots:[{start:t-900,end:t,price:null},{start:t,end:t+900,price:null}]};
                  e.d={row:{ts:t},calendar_days:[day],dashboard:{active_plan:{mode:'LIVE',id:'old',plan:{},available:false}},
                    plan_history:[{date:day.date,observations:[{at:t,soc:47}],sources:{candidate:{}}}]};
                  e.historyData={date:day.date,day_start:day.start,day_end:day.end,series:[[t,null,null,null,null,47,16]]};
                  e.historyDate=day.date;e.historySelection={start:t,end:t+60};
                  e.draw=()=>{e.q('#body').innerHTML='<div id="chart"></div><div id="history-chart"></div>'+e.compactPlan();e.chart(0,'#chart');e.renderHistory()};
                  e.live={mode:'LIVE'};e.draw();
                  e.updateVariantControls=()=>{};
                  const modal=e.q('#variants');
                  modal.innerHTML='<button id="variant-save"></button><input id="variant-reason"><div id="variant-reference"></div>';modal.showModal();
                  e.h={callApi:async(m,url,body)=>({...body,accepted:true,applied_now:true,plan_id:body.candidate_id,
                    live:{mode:'LIVE',plan,plan_id:body.candidate_id}})};
                }""")
                self.assertEqual(page.locator('[data-action=charge]').count(),0)
                for ident in ('ai','own'):
                    page.evaluate("""async id=>{
                      if(id==='own')plan.own_plan={approved:true};
                      e.variantState={mode:'LIVE',method:id,batch:{run_id:'r',snapshot_id:'s'},selected:id};
                      await e.saveVariant();
                    }""",ident)
                    self.assertTrue(page.evaluate("e.variantState.saved"))
                    for selector in ('#chart svg','#history-graph','details[data-plan-id]'):
                        self.assertEqual(page.locator(selector).get_attribute('data-plan-id'),ident)
                    self.assertEqual(page.locator('#chart [data-band=Uložený]').get_attribute('data-power'),'3')
                    self.assertEqual(page.locator('#history-graph [data-history-plan=charge]').get_attribute('data-power'),'3')
                    self.assertEqual(page.locator('#chart [data-projected=soc], #chart [data-measured=soc]').count(),0)
                    self.assertEqual(page.locator('.soc-detail [data-projected=soc]').count(),1)
                    self.assertEqual(page.locator('.soc-detail [data-measured=soc]').count(),1)
                    page.evaluate("()=>{e.d.dashboard.active_plan={available:true,id:e.live.plan_id,mode:'LIVE',plan};e.draw()}")
                    self.assertEqual(page.locator('#chart [data-band=Aktuální]').count(),1)
                page.evaluate("()=>{e.live.mode='STOP';e.draw()}")
                self.assertEqual(page.locator('#chart [data-band=Aktuální]').count(),0)
                self.assertIn('neaktivní (STOP)',page.locator('#chart').text_content())
                page.close()
            browser.close()

    def test_daily_panel_and_public_confirmation(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (390,1500):
                page=browser.new_page(viewport={'width':width,'height':920})
                page.set_content('<smart-energy-ai-panel-v1407></smart-energy-ai-panel-v1407>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                page.evaluate("""()=>{
                  const e=window.e=document.querySelector('smart-energy-ai-panel-v1407'),t=1796640600;
                  clearInterval(e.timer);e.page=2;window.calls=[];
                  e.live={mode:'LIVE',daily_status:{mode:'LIVE',enabled:true,pending:true,next_at:t+300,
                    detail:'Čekám na HDO <img>',plan_id:'a'.repeat(64),plan_mode:'LIVE',start:t,end:t+900,
                    protected_interval:{start:t,end:t+600}}};
                  e.h={callApi:async(m,url,body)=>{calls.push(body);return {ok:true,bytes:1024,token_saved:true,
                    url:'https://github.com/ales-keil/smart-energy-ai/tree/diagnostics/2026-12-18_143000Z_abcdef'}}};
                  e.draw=()=>{e.q('#body').innerHTML=e.dailyDiagnostics()+e.diagnosticActions();e.bindDiagnosticActions()};
                  e.draw()
                }""")
                status=page.locator('#daily-status')
                for text in ('Další pokus','Čekám na HDO <img>','Chráněné období','a'*64):
                    self.assertIn(text,status.text_content())
                self.assertEqual(status.locator('img').count(),0)
                page.locator('#github-diagnostics').click()
                page.locator('#github-token').fill('dummy')
                page.locator('#github-cancel').click()
                self.assertEqual(page.evaluate('calls'),[])
                self.assertEqual(page.locator('#github-token').input_value(),'')
                page.locator('#github-diagnostics').click()
                page.locator('#github-confirm').click()
                self.assertEqual(page.evaluate('calls'),[dict(command='github_diagnostics_send',confirm='public_24h',token='')])
                self.assertIn('Report odeslán',page.locator('#body').text_content())
                page.close()
            browser.close()
