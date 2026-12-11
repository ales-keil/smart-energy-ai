"""FIX-140-09: exact HDO intervals, shared spot scales and direct range selection."""
import datetime as dt
import os
import unittest
from pathlib import Path
from energie_ai_sim.planning_history import calendar_days,TZ
from playwright.sync_api import sync_playwright

class SpotCalendar(unittest.TestCase):
    def test_partial_and_unknown_hdo_dst_and_missing_price(self):
        for day,hours in ((dt.date(2026,3,29),23),(dt.date(2026,10,25),25)):
            t=dt.datetime.combine(day,dt.time(),TZ).timestamp()
            prices={dt.datetime.fromtimestamp(t,TZ).isoformat():-1200,dt.datetime.fromtimestamp(t+900,TZ).isoformat():0}
            a=dict(start=t+300,end=t+1200,tariff='NT')
            b=dict(start=t+1200,end=t+1500,tariff='VT')
            days=calendar_days(t,prices,{'calendar_intervals':[a,b]})
            d=days[0]
            self.assertEqual(len(d['slots']),hours*4)
            self.assertEqual(d['end']-d['start'],hours*3600)
            self.assertEqual(d['tariff_segments'][:3],[dict(start=t,end=t+300,tariff=None),a,b])
            self.assertEqual(d['slots'][0]['known_nt_seconds'],600)
            self.assertEqual(d['slots'][0]['known_seconds'],600)
            self.assertIsNone(d['slots'][0]['tariff'])
            self.assertEqual(d['slots'][1]['known_nt_seconds'],300)
            self.assertEqual(d['slots'][1]['price'],0)
            self.assertFalse(days[1]['complete'])
            self.assertEqual(days[1]['tariff_segments'],[dict(start=days[1]['start'],end=days[1]['end'],tariff=None)])
            for intervals in ([a,dict(start=t+600,end=t+900,tariff='VT')],[dict(start=t,end=t-1,tariff='NT')]):
                self.assertEqual(calendar_days(t,prices,{'calendar_intervals':intervals})[0]['tariff_segments'],[dict(start=t,end=d['end'],tariff=None)])
            self.assertIsNone(calendar_days(t,{}, {'conflict':True,'calendar_intervals':[a]})[0]['slots'][0]['tariff'])

class SpotBrowser(unittest.TestCase):
    def test_drag_touch_keyboard_preference_and_refresh(self):
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
            for width in (1600,390):
                page=browser.new_page(viewport={'width':width,'height':1000},has_touch=width==390,is_mobile=width==390)
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<meta name="viewport" content="width=device-width, initial-scale=1"><energie-ai-sim-panel-v1402></energie-ai-sim-panel-v1402>')
                page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                now=dt.datetime.now(dt.timezone.utc).timestamp()
                tomorrow=dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date()+dt.timedelta(days=1),dt.time(),TZ).timestamp()
                first=int(now//900)*900
                prices={dt.datetime.fromtimestamp(x,TZ).isoformat():v for x,v in ((first,6530),(tomorrow,-1000),(tomorrow+900,3000),(tomorrow+2700,9000))}
                days=calendar_days(now,prices,{'calendar_intervals':[dict(start=tomorrow+300,end=tomorrow+1200,tariff='NT'),dict(start=tomorrow+1200,end=tomorrow+1800,tariff='VT')]})
                page.evaluate("""args=>{const el=document.querySelector('energie-ai-sim-panel-v1402');window.el=el;window.commands=[];let t=Date.now()/1000;const plan={created:t-60,horizon_end:args.tomorrow+3600,windows:[{start:args.tomorrow,end:args.tomorrow+900,mode:'charge',power:2,end_soc:99},{start:args.tomorrow+2700,end:args.tomorrow+3600,mode:'sell',power:3}]};window.payload={row:{ts:t,status:'SIMULACE',notes:[],stop:'samostatný profil',actual_energy:{ts:t,roles:{car:true},tariff:'VT',tariff_source:'measured'}},calendar_days:args.days,dashboard:{active_plan:{available:true,mode:'SIM',id:'p',plan},timeline:[{mode:'auto_nt',start:args.tomorrow+300,end:args.tomorrow+1200,status:'povolené okno'},{mode:'auto_grid',start:t,end:null}]}};window.ctrl={mode:'SIM',settings:{},mode_config:{enabled:{battery_ai:true,auto_nt:true,auto_grid:true}},simulation:{plan,plan_id:'p'},charge_preference:{revision:0,preference:null,status:'none',reason:'Preference není nastavena'}};el.d=payload;el.live=ctrl;el.page=1;el.h={callApi:async(m,u,b)=>{if(m==='GET')return u.endsWith('health')?{stages:{}}:u.endsWith('control')?structuredClone(ctrl):structuredClone(payload);commands.push(b);if(b.command==='charge_preference_set'){ctrl.charge_preference={revision:b.expected+1,status:'active',preference:{id:'saved',status:'saved',start_ts:b.start_ts,end_ts:b.end_ts}};return structuredClone(ctrl.charge_preference)}if(b.command==='charge_preference_cancel'){ctrl.charge_preference={...ctrl.charge_preference,revision:b.expected+1,status:'cancelled',preference:{...ctrl.charge_preference.preference,status:'cancelled'}};return structuredClone(ctrl.charge_preference)}throw Error('unexpected command')}};el.draw()}""",dict(days=days,tomorrow=tomorrow))
                spot=page.locator('.spot-dashboard');today=page.locator('#chart');chart=page.locator('#chart-tomorrow');svg=chart.locator('svg')
                self.assertEqual(spot.locator('input[type=range]').count(),0)
                self.assertEqual(spot.locator('[data-current-spot]').inner_text(),'6,53 Kč/kWh')
                self.assertEqual(chart.locator('[data-band=Aktuální]').count(),2)
                self.assertEqual(chart.locator('[data-band=Auto]').count(),1)
                self.assertEqual(chart.locator('[data-band=NT]').count(),1)
                self.assertEqual(today.locator('svg').get_attribute('data-price-max'),svg.get_attribute('data-price-max'))
                # Exercise a real fixed-height HA host below the viewport top.
                page.set_viewport_size({'width':width,'height':840})
                page.evaluate("""()=>{document.body.style.margin='0';el.style.height='840px';el.style.overflow='auto';el.q('#body').insertAdjacentHTML('beforebegin','<div id="scroll-fixture" style="height:1000px"></div>')}""")
                today.locator('svg').scroll_into_view_if_needed()
                day_y=today.locator('svg').bounding_box()['y']
                today.locator('svg').press('Home')
                today.locator('svg').press('Shift+ArrowRight')
                self.assertAlmostEqual(today.locator('svg').bounding_box()['y'],day_y,delta=2)
                today_end=today.locator('[data-selected]').get_attribute('data-end')
                svg.scroll_into_view_if_needed()
                # Keyboard is accessible without a slider. Select four slots.
                svg.press('Home')
                for _ in range(3):svg.press('Shift+ArrowRight')
                self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-start')),tomorrow)
                self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-end')),tomorrow+3600)
                self.assertIn('75 %',chart.locator('output').inner_text())
                self.assertIn('3,67 Kč/kWh',chart.locator('output').inner_text())
                self.assertIn('9 Kč/kWh',chart.locator('output').inner_text())
                self.assertIn('NT 15 min',chart.locator('output').inner_text())
                self.assertIn('VT 10 min',chart.locator('output').inner_text())
                self.assertIn('neznámý 35 min',chart.locator('output').inner_text())
                before=svg.bounding_box()['y']
                page.evaluate("async()=>{const t=Date.now()/1000;payload.row.ts=t;payload.row.actual_energy.ts=t;await el.refresh()}")
                self.assertAlmostEqual(svg.bounding_box()['y'],before,delta=2)
                self.assertEqual(today.locator('[data-selected]').get_attribute('data-end'),today_end)
                self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-end')),tomorrow+3600)
                # Select backwards via genuine pointer interaction. On mobile,
                # tap selects one slot, then keyboard extends the range.
                svg.scroll_into_view_if_needed()
                box=svg.bounding_box();vb=svg.get_attribute('viewBox').split();W=float(vb[2]);left=55 if width==390 else 65;right=W-12
                def x(i):return box['x']+(left+(right-left)*(i+.5)/len(days[1]['slots']))/W*box['width']
                y=box['y']+box['height']*.33
                before=box['y']
                # Refresh starts BEFORE the pointer gesture. Hold its status
                # response until pointer capture is active; redraw must defer.
                page.evaluate("""()=>{window.originalApi=el.h.callApi;el.h.callApi=async(m,u,b)=>{if(m==='GET'&&u.endsWith('/status'))return await new Promise(resolve=>window.finishStatus=()=>resolve(structuredClone(payload)));return originalApi(m,u,b)};window.refreshRun=el.refresh()}""")
                page.wait_for_function("typeof window.finishStatus==='function'")
                page.evaluate("()=>window.originalGraph=el.q('#chart-tomorrow svg')")
                if width==390:
                    cdp=page.context.new_cdp_session(page)
                    cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=x(3),y=y)]))
                    page.evaluate("async()=>{finishStatus();await refreshRun}")
                    self.assertTrue(page.evaluate("()=>el.spotRedraw&&window.originalGraph===el.q('#chart-tomorrow svg')"))
                    for i in (2,1,0):cdp.send('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[dict(x=x(i),y=y)]))
                    cdp.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
                    self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-start')),tomorrow)
                    self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-end')),tomorrow+3600)
                    cdp.detach()
                    page.touchscreen.tap(x(0),y)
                    self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-end')),tomorrow+900)
                    svg.press('Shift+ArrowRight')
                else:
                    page.mouse.move(x(1),y);page.mouse.down()
                    page.evaluate("async()=>{finishStatus();await refreshRun}")
                    self.assertTrue(page.evaluate("()=>el.spotRedraw&&window.originalGraph===el.q('#chart-tomorrow svg')"))
                    page.mouse.move(x(0),y,steps=4);page.mouse.up()
                page.evaluate("()=>{el.h.callApi=originalApi}")
                self.assertAlmostEqual(svg.bounding_box()['y'],before,delta=2)
                self.assertEqual(page.evaluate('commands'),[])
                self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-start')),tomorrow)
                self.assertEqual(float(chart.locator('[data-selected]').get_attribute('data-end')),tomorrow+1800)
                chart.locator('[data-charge-pref-set]').click()
                page.wait_for_function("commands.length===1 && el.live.charge_preference.status==='active'")
                self.assertEqual(page.evaluate('commands[0]'),dict(command='charge_preference_set',expected=0,start_ts=tomorrow,end_ts=tomorrow+1800))
                self.assertEqual(chart.locator('[data-saved-preference]').count(),1)
                self.assertEqual(spot.locator('[data-current-spot]').inner_text(),'6,53 Kč/kWh')
                page.locator('#charge-pref-cancel').click()
                page.wait_for_function("commands.length===2 && el.live.charge_preference.status==='cancelled'")
                self.assertEqual(page.evaluate('commands[1]'),dict(command='charge_preference_cancel',expected=1,id='saved'))
                self.assertEqual(chart.locator('[data-saved-preference]').count(),0)
                page.evaluate("()=>{ctrl.mode='STOP';el.live=ctrl;el.draw()}")
                self.assertEqual(chart.locator('[data-band=Aktuální]').count(),0)
                self.assertEqual(chart.locator('[data-band=Auto]').count(),0)
                self.assertTrue(chart.locator('[data-charge-pref-set]').is_disabled())
                self.assertFalse(errors,errors)
                # Screenshot the actual frontend component, isolated from the
                # tall live-flow card; synthetic prices, HDO, and plan only.
                import math,base64
                today_start=days[0]['start'];tomorrow_end=days[1]['end']
                display_prices={dt.datetime.fromtimestamp(x,TZ).isoformat():round(3200+2600*math.sin((x-today_start)/86400*4*math.pi)+650*math.sin((x-today_start)/3600*2)) for x in range(today_start,tomorrow_end,900)}
                display_prices[dt.datetime.fromtimestamp(first,TZ).isoformat()]=6530
                tariffs=[]
                for day_start,day_end in ((today_start,tomorrow),(tomorrow,tomorrow_end)):
                    cuts=[day_start,day_start+6*3600,day_start+10*3600,day_start+13*3600,day_start+22*3600,day_end]
                    tariffs.extend(dict(start=a,end=b,tariff='NT' if i%2==0 else 'VT') for i,(a,b) in enumerate(zip(cuts,cuts[1:])))
                display=calendar_days(now,display_prices,{'calendar_intervals':tariffs})
                page.set_viewport_size({'width':width,'height':2200})
                page.evaluate("()=>{el.q('#scroll-fixture')?.remove();el.style.height='auto';el.style.overflow='visible'}")
                page.evaluate("""async args=>{const el=window.el,t=Date.now()/1000,day=args.days[1],plan={created:t-60,horizon_end:day.end,windows:[{start:day.start,end:day.start+6*3600,mode:'charge',power:5,end_soc:99},{start:day.start+7*3600,end:day.start+9*3600,mode:'sell',power:4.6},{start:day.start+17*3600,end:day.start+19*3600,mode:'sell',power:4.6}]};ctrl.mode='SIM';ctrl.simulation={plan,plan_id:'p2'};ctrl.charge_preference={revision:3,status:'active',reason:'Čeká na další povolený výpočet plánu',preference:{id:'saved2',status:'saved',start_ts:day.start,end_ts:day.start+6*3600}};el.live=ctrl;payload.row.ts=t;payload.row.actual_energy.ts=t;payload.calendar_days=args.days;payload.dashboard={active_plan:{available:true,mode:'SIM',id:'p2',plan},timeline:[{mode:'auto_nt',start:day.start,end:day.start+5*3600,status:'povolené okno'}]};el.d=payload;el.spotSelections={[day.date]:{anchor:day.start,head:day.start+6*3600-900}};await el.refresh();el.q('#body').innerHTML=el.spotBlock();el.chart(0,'#chart');el.chart(1,'#chart-tomorrow');el.scrollTop=0;window.scrollTo(0,0)}""",dict(days=display))
                self.assertNotIn('Preference zrušena.',page.locator('.spot-dashboard').inner_text())
                self.assertIn('Preference nabíjení: Uložena',page.locator('.spot-dashboard').inner_text())
                a,b=page.locator('#chart').bounding_box(),page.locator('#chart-tomorrow').bounding_box()
                if width==1600:self.assertAlmostEqual(a['y'],b['y'],delta=2)
                else:self.assertGreater(b['y'],a['y']+a['height']-1)
                jpg=page.locator('.spot-dashboard').screenshot(type='jpeg',quality=65,animations='disabled')
                encoded=base64.b64encode(jpg).decode('ascii')
                # CI stdout can be a nonblocking pipe. Write each complete
                # line with retry on backpressure instead of losing the evidence.
                import sys,time
                sys.stdout.flush()
                for i in range(0,len(encoded),1500):
                    data=f'FIX140_SPOT_JPEG {width} {i//1500} {encoded[i:i+1500]}\n'.encode('ascii')
                    deadline=time.monotonic()+15
                    while data:
                        try:count=os.write(sys.stdout.fileno(),data);data=data[count:]
                        except BlockingIOError:
                            if time.monotonic()>deadline:raise
                            time.sleep(.02)
                self.assertFalse(errors,errors);page.close()
            browser.close()
