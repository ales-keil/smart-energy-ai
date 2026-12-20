"""STOP regression: deterministic gate/transport races, no physical device."""
import asyncio, tempfile, unittest
from unittest.mock import patch
from test_live_110 import FakeCo, epoch, native_fixture
from energie_ai_sim.live import Live, LOW, stop_aware_executor

class StopTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.co=native_fixture(FakeCo(self.tmp.name,epoch(2)))
        self.live=Live(self.co,self.co.journal.folder)

    async def test_stop_abandons_calculation_and_blocks_transport(self):
        live=self.live
        live.data.update(mode='LIVE',native=True)
        started=asyncio.Event()
        async def executor(fn,*args):
            if fn is slow:
                started.set()
                await asyncio.Event().wait()
            return fn(*args)
        def slow():raise AssertionError('mock must not run')
        self.co.hass.async_add_executor_job=executor
        async def cycle():
            async with live.gate:
                ok,result=await stop_aware_executor(live,slow)
                self.assertFalse(ok)
                self.assertIsNone(result)
                await live.deliver(LOW,99)
        running=asyncio.create_task(cycle())
        await asyncio.wait_for(started.wait(),1)
        stopped=asyncio.create_task(live.command({'command':'stop'}))
        await asyncio.wait_for(running,2)
        result=await asyncio.wait_for(stopped,2)
        self.assertEqual(result['mode'],'STOP')
        self.assertFalse(live.stop_requested)
        self.assertEqual(self.co.hass.services.calls,[])

    async def test_cancelled_http_does_not_cancel_stop(self):
        live=self.live
        live.data.update(mode='LIVE',native=True)
        async with live.gate:
            requested=asyncio.create_task(live.command({'command':'stop'}))
            await asyncio.sleep(0)
            self.assertTrue(live.stop_requested)
            await live.deliver(LOW,99)
            self.assertEqual(self.co.hass.services.calls,[])
            requested.cancel()
            with self.assertRaises(asyncio.CancelledError):await requested
            self.assertTrue(live.stop_requested)
        for _ in range(100):
            if not live.stop_requested:break
            await asyncio.sleep(.01)
        self.assertFalse(live.stop_requested)
        self.assertEqual(live.data['mode'],'STOP')
        self.assertEqual(self.co.hass.services.calls,[])

    async def test_inflight_write_finishes_before_stop_and_restore_allowed(self):
        live=self.live
        live.data.update(mode='LIVE',native=True)
        entered=asyncio.Event();release=asyncio.Event();calls=[]
        async def transport(*args,**kwargs):
            calls.append(args[2]['value'])
            if len(calls)==1:
                entered.set()
                await release.wait()
        self.co.hass.services.async_call=transport
        async def cycle():
            async with live.gate:
                await live.deliver(LOW,99)
                await live.deliver(LOW,98)
        running=asyncio.create_task(cycle())
        await asyncio.wait_for(entered.wait(),1)
        stopped=asyncio.create_task(live.command({'command':'stop'}))
        await asyncio.sleep(0)
        self.assertTrue(live.stop_requested)
        self.assertFalse(stopped.done())
        release.set()
        await asyncio.wait_for(running,2)
        await asyncio.wait_for(stopped,2)
        await live.deliver(LOW,25,restoring=True)
        self.assertEqual(calls,[99.,25.])

    async def test_duplicate_stop_requests_do_not_unlatch_early(self):
        live=self.live
        async with live.gate:
            a=asyncio.create_task(live.command({'command':'stop'}))
            b=asyncio.create_task(live.command({'command':'stop_all_modes'}))
            await asyncio.sleep(0)
            self.assertTrue(live.stop_requested)
            with self.assertRaises(ValueError):await live.command({'command':'sim'})
        await asyncio.wait_for(asyncio.gather(a,b),2)
        self.assertFalse(live.stop_requested)
        self.assertEqual(live.data['mode'],'STOP')
        self.assertFalse(any(live.mode_config()['enabled'].values()))

class StopUI(unittest.TestCase):
    def test_stop_available_when_get_and_post_fail(self):
        from pathlib import Path
        from playwright.sync_api import sync_playwright
        import os
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page()
            page.set_content('<smart-energy-ai-panel></smart-energy-ai-panel>')
            page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
            page.evaluate("""() => {window.posts=[];window.fail=true;const el=document.querySelector('smart-energy-ai-panel');el.hass={states:{},callApi:async(method,url,body)=>{if(method==='GET')throw Error('GET 503');posts.push(body.command);if(fail)throw Error('POST 503');return {mode:'STOP',status:'Obnova',phase:'restore',version:'1.4.4',recovery_pending:true,settings:{kapacita:50},settings_schema:{number:{},select:{},boolean:{}}};}};}""")
            page.get_by_text('Řadič není dostupný:',exact=False).first.wait_for()
            page.locator('#stop').click()
            page.get_by_text('STOP nepotvrzen',exact=False).first.wait_for()
            self.assertTrue(page.locator('#stop').is_enabled())
            page.evaluate('fail=false')
            page.locator('#stop').click()
            page.get_by_text('STOP přijat – obnova',exact=False).wait_for()
            self.assertEqual(page.evaluate('posts'),['stop','stop'])
            browser.close()
