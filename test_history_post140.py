"""FIX-140-11: real SQLite, bounded read-only history, actual browser rendering."""
import copy
import datetime as dt
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse,parse_qs
from test_live_110 import DEFAULT,epoch
from test_actual_energy_post140 import obs
from energie_ai_sim.journal import Journal,pack
from energie_ai_sim.mode_coordinator import DEFAULT as MODES
from energie_ai_sim.storage_runtime import activate
from energie_ai_sim.diagnostic_policy import LEVELS,sample_record
from energie_ai_sim.energy_history import query,limits
from energie_ai_sim.engine import site_stats as site
from playwright.sync_api import sync_playwright

def sample(t,*,soc=50,grid=3000,battery=-1000,car=0,heater=1000,pump=None,price=2,scope='p',relay='on'):
    a=obs(t,grid=grid,battery=battery,house=1000,pv=500,car=car,heater=heater,pump=pump)
    a.update(version=1,spot_kc_kwh=price,states={k:dict(value=v,reported=t,configured=True) for k,v in (
        ('soc',soc),('water',58),('water2',48),('heater_switch','on'),('pump_switch',relay))})
    # Deliberately put a false candidate/legacy action and top-level power in
    # every row. History is exclusively actual_energy when present.
    return dict(ts=t,profile_id=scope,actual_energy=a,grid=-999,battery=99,price=99,
                sim='Prodej',sim_kw=4.6,live_action='sell',automation_sim={'commands':[{'value':'on'}]})

def add(j,rows):
    with j.storage.transaction(write=True) as db:
        db.executemany('INSERT INTO samples(ts,data,matched) VALUES(?,?,NULL)',[(r['ts'],pack(r)) for r in rows])

def new_journal(folder):
    j=Journal(folder,{'paired':False})
    activate(j,DEFAULT,MODES)
    return j

def day(t):return site.local_day(t).isoformat()

class HistorySQLite(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.j=new_journal(self.tmp.name);self.t=int(epoch(2))
    def read(self,a=None,b=None,d=None):return query(self.j,d or day(self.t),a,b,self.t+7*86400)

    def test_actual_energy_soc_spot_and_three_states_no_writes(self):
        t=self.t;j=self.j
        add(j,[sample_record(sample(t+i*30,soc=40+i*10,battery=-1000+i*1000),{},None,LEVELS[i]) for i in range(3)])
        def snapshot():
            with j.storage.transaction() as db:
                return list(db.iterdump())
        before=snapshot();plan=copy.deepcopy(j.plan);force=j.force
        r=self.read(t,t+60);s=r['summary'];m=s['metrics'];a=s['activities']
        self.assertAlmostEqual(m['grid']['positive_kwh'],.05)
        self.assertAlmostEqual(m['battery']['negative_kwh'],1/240,places=5)
        self.assertAlmostEqual(m['battery']['positive_kwh'],1/240,places=5)
        self.assertEqual(m['battery']['avg'],0)
        self.assertEqual(m['soc']['first']['value'],40)
        self.assertEqual(m['soc']['last']['value'],50)
        self.assertEqual(m['soc']['avg'],50)
        self.assertEqual(m['spot']['avg'],2)
        self.assertEqual(m['spot']['coverage'],100)
        self.assertEqual(a['grid_import']['state'],'yes')
        self.assertEqual(a['grid_export']['state'],'no')
        self.assertEqual(a['battery_charge']['state'],'yes')
        self.assertEqual(a['car']['state'],'no')
        self.assertEqual(a['heater']['state'],'yes')
        self.assertEqual(a['pump_power']['state'],'unknown')
        self.assertTrue(a['pump_power']['relay']['on_seen'])
        self.assertIsNone(a['pump_power']['kwh'])
        self.assertEqual(a['water2']['state'],'unknown')
        self.assertEqual(m['water2']['last']['value'],48)
        self.assertEqual(before,snapshot());self.assertEqual(j.plan,plan);self.assertEqual(j.force,force)
        d=self.read();i=(t-d['day_start'])//60
        self.assertEqual(d['fields'],['pv','house','battery','grid','soc'])
        self.assertEqual(d['series'][i],[t,.5,1.,0.,3.,50.,31])
        self.assertTrue(d['read_only'])
        self.assertEqual(d['sample_count'],3)

    def test_gaps_duplicates_mapping_and_no_fictitious_activity(self):
        t=self.t;j=self.j
        r=[sample(t),sample(t+30),sample(t+60),sample(t+120),sample(t+150),sample(t+300)]
        # Missing actual meter is not filled by the deliberately false legacy.
        r[1]['actual_energy']['meters']['grid']['w']=None
        # Duplicate and nonadvancing reports cannot integrate twice.
        r[2]['actual_energy']['meters']['battery']['reported']=t+30
        r[2]['actual_energy']['meters']['grid']['scope']='changed'
        r[3]['actual_energy']['meters']['grid']['scope']='another'
        r[4]['actual_energy']['meters']['grid']['scope']='another'
        add(j,r+[copy.deepcopy(r[4])])
        s=self.read(t,t+360)['summary'];m=s['metrics'];a=s['activities']
        self.assertEqual(m['grid']['seconds'],30)
        self.assertAlmostEqual(m['grid']['positive_kwh'],.025)
        self.assertEqual(a['grid_export']['state'],'unknown')
        self.assertEqual(m['battery']['seconds'],150)
        self.assertAlmostEqual(m['battery']['negative_kwh'],150/3600,places=5)
        # 150-second outage and explicit missing value break graph lines.
        d=self.read();i=(t-d['day_start'])//60
        self.assertIsNone(d['series'][i+4][4])
        self.assertFalse(d['series'][i][6]&(1<<3))
        self.assertEqual(self.read(t+600,t+660)['summary']['activities']['grid_import']['state'],'unknown')
        with j.storage.transaction(write=True) as db:
            db.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,NULL)',(t+330,b'broken'))
        self.assertEqual(self.read()['corrupt_samples'],1)

    def test_legacy_price_boundary_empty_dst_and_bounds(self):
        t=self.t;j=self.j
        rows=[dict(ts=t+i*30,profile_id='old',grid=1.5,battery=0,house=.6,pv=0,
                   measured_ages={'grid':0,'battery':0,'house':0,'pv':0},soc=42+i,soc_age=0,
                   price=-.2,price_reported=t+i*30,sim='Nabíjení') for i in range(3)]
        add(j,rows)
        s=self.read(t,t+60)['summary'];self.assertEqual(s['metrics']['grid']['avg'],1.5)
        self.assertEqual(s['metrics']['spot']['avg'],-.2)
        self.assertEqual(s['activities']['battery_charge']['state'],'no')
        self.assertNotIn('heater',s['activities'])
        self.assertEqual(self.read()['legacy_samples'],3)
        a=t+840
        add(j,[sample(a,price=0),sample(a+30,price=0),sample(a+60,price=6),sample(a+90,price=6),sample(a+120,price=6)])
        self.assertEqual(self.read(a,a+120)['summary']['metrics']['spot']['avg'],3)
        for date,count in (('2026-03-29',1380),('2026-10-25',1500)):
            d=self.read(d=date);self.assertEqual(len(d['series']),count);self.assertEqual(d['sample_count'],0);self.assertIsNone(d['latest'])
            self.assertTrue(all(x[1:6]==[None]*5 for x in d['series']))
        for a,b in ((t+1,t+60),(t,t),(t,t+86400),(None,t+60)):
            with self.assertRaises(ValueError):self.read(a,b)
        with self.assertRaises(ValueError):self.read(d='2099-12-01')
        # Missing mapping can still preserve observed value, not integrate.
        r=dict(rows[0],ts=t+600,profile_id=None,price_reported=t+600)
        add(j,[r,dict(r,ts=t+630,price_reported=t+630)])
        self.assertIsNone(self.read(t+600,t+660)['summary']['metrics']['grid']['positive_kwh'])

    def test_history_from_real_journal_tick_all_levels(self):
        from test_live_110 import fixtures
        from energie_ai_sim.compare import POWER
        from energie_ai_sim.fields import MAPPED
        t=self.t;j=self.j
        states,options=fixtures(t);options['paired']=False
        j.options=options;j.local_settings,j.mode_config,_=activate(j,DEFAULT,MODES)
        j.runtime_mode='STOP'
        for i,level in enumerate(LEVELS):
            at=t+i*30
            j.local_settings['logovani']=level
            for value in states.values():value['reported']=at
            states[POWER['grid']]=dict(state='3000',reported=at,attributes={'unit_of_measurement':'W'})
            states[POWER['battery']]=dict(state='-1000',reported=at,attributes={'unit_of_measurement':'W'})
            j.tick(copy.deepcopy(states),at)
        with j.storage.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM samples').fetchone()[0],4)
        d=self.read();self.assertEqual(d['sample_count'],4)
        s=self.read(t,t+60)['summary'];self.assertAlmostEqual(s['metrics']['grid']['positive_kwh'],.05)
        self.assertEqual(s['activities']['battery_charge']['state'],'yes')
        self.assertTrue(d['read_only'])

    def test_bounded_index_large_db_and_restore_guard(self):
        t=self.t;j=self.j
        with j.storage.transaction(write=True) as db:
            old=t-30*86400;blob=pack(sample(old))
            db.executemany('INSERT INTO samples(ts,data,matched) VALUES(?,?,NULL)',((old+i,blob) for i in range(100000)))
            plan=db.execute('EXPLAIN QUERY PLAN SELECT ts,data FROM samples WHERE ts>=? AND ts<=? ORDER BY ts,id LIMIT ?', (t,t+3600,6001)).fetchall()
            self.assertTrue(any('sample_time' in row[-1] for row in plan),plan)
        add(j,[sample(t),sample(t+30),sample(t+60)])
        self.assertEqual(self.read()['sample_count'],3)
        self.assertEqual(self.read(t,t+60)['summary']['metrics']['grid']['coverage'],100)
        with patch('energie_ai_sim.energy_history.MAX_ROWS',2):
            with self.assertRaisesRegex(ValueError,'Příliš mnoho'):self.read()
        # Duplicated timestamps must still count against query row limit.
        add(j,[sample(t)]*5)
        with patch('energie_ai_sim.energy_history.MAX_ROWS',4):
            with self.assertRaisesRegex(ValueError,'Příliš mnoho'):self.read()
        with j.export_lock:
            with self.assertRaises(OSError):self.read()
        marker=j.folder/'restore_pending.json';marker.write_text('{}')
        with self.assertRaises(OSError):self.read()
        marker.unlink()

class HistoryBrowser(unittest.TestCase):
    def test_actual_chart_sqlite_selection_refresh_and_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            j=new_journal(folder);t=int(epoch(0));d=day(t);now=t+7*86400
            rows=[]
            for i in range(2880):
                if 500<=i<550:continue
                h=i/120
                r=sample(t+i*30,soc=50+18*math.sin(h/24*2*math.pi),grid=round(1800*math.cos(h/24*4*math.pi)),
                         battery=round(-2000*math.cos(h/24*4*math.pi)),car=1600 if 2<=h<5 else 0,
                         heater=1400 if 12<=h<14 else 0,pump=None,price=2+int(h//3),relay='on' if 12<=h<14 else 'off')
                r['actual_energy']['meters']['pv']['w']=max(0,round(5500*math.sin((h-6)/12*math.pi))) if 6<=h<18 else 0
                r['actual_energy']['meters']['house']['w']=round(800+300*math.sin(h*2))
                rows.append(r)
            add(j,rows)
            requests=[]
            def read(url):
                params=parse_qs(urlparse(url).query)
                a=int(params['start'][0]) if 'start' in params else None
                b=int(params['end'][0]) if 'end' in params else None
                date=params['date'][0];requests.append((date,a,b))
                return query(j,date,a,b,now)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
                for width in (1600,390):
                    page=browser.new_page(viewport={'width':width,'height':1700},has_touch=width==390,is_mobile=width==390)
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    page.set_content('<meta name="viewport" content="width=device-width, initial-scale=1"><energie-ai-sim-panel-v1402></energie-ai-sim-panel-v1402>')
                    page.expose_function('readHistory',read)
                    page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                    page.evaluate("""d=>{const el=document.querySelector('energie-ai-sim-panel-v1402');window.el=el;const t=Date.now()/1000;window.ctrl={mode:'STOP',settings:{}};window.payload={row:{ts:t,status:'SIMULACE',notes:[],stop:'samostatný profil',actual_energy:{ts:t,roles:{}}}};window.posts=[];el.live=ctrl;el.d=payload;el.page=1;el.historyDate=d;el.h={callApi:async(m,u,b)=>{if(m==='POST'){posts.push(b);throw Error('History must not write')}if(u.startsWith('energie_ai_sim/history?'))return await window.readHistory(u);return u.endsWith('health')?{stages:{}}:u.endsWith('control')?ctrl:payload}};el.draw()}""",d)
                    graph=page.locator('#history-graph');graph.wait_for()
                    self.assertEqual(graph.get_attribute('data-minute-count'),'1440')
                    self.assertEqual(page.locator('.history-dashboard svg').count(),1)
                    self.assertEqual(page.locator('.history-dashboard input[type=range]').count(),0)
                    self.assertEqual(page.locator('.layout-grid > article').last.locator('h2').inner_text(),'Historie energie – skutečný průběh')
                    self.assertEqual(graph.locator('[data-history-series]').count(),5)
                    # Direct click/drag on actual graph and exact keyboard fallback.
                    # Real scrollable HA-like host, not a document expanded to fit.
                    page.set_viewport_size({'width':width,'height':840})
                    page.evaluate("""()=>{document.body.style.margin='0';el.style.height='840px';el.style.overflow='auto';el.q('#body').insertAdjacentHTML('beforebegin','<div id="scroll-fixture" style="height:1000px"></div>')}""")
                    graph.scroll_into_view_if_needed();box=graph.bounding_box();W=390 if width==390 else 1000;left=40 if width==390 else 56;right=W-(35 if width==390 else 50)
                    before=page.evaluate("()=>({top:el.scrollTop,y:el.q('#history-graph').getBoundingClientRect().top})")
                    page.evaluate("()=>window.originalGraph=el.q('#history-graph')")
                    def x(minute):return box['x']+(left+(right-left)*(minute+.5)/1440)/W*box['width']
                    y=box['y']+box['height']*.4
                    if width==390:
                        cdp=page.context.new_cdp_session(page)
                        cdp.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=x(180),y=y)]))
                        for m in (240,300,360):cdp.send('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[dict(x=x(m),y=y)]))
                        cdp.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]));cdp.detach()
                    else:
                        page.mouse.move(x(360),y);page.mouse.down();page.mouse.move(x(180),y,steps=6);page.mouse.up()
                    page.wait_for_function("el.historyDetail && !el.historyLoading && el.historySelection.end-el.historySelection.start>10000")
                    sel=page.evaluate('el.historySelection');self.assertAlmostEqual(sel['start'],t+180*60,delta=360);self.assertAlmostEqual(sel['end'],t+361*60,delta=360)
                    self.assertTrue(page.evaluate("()=>window.originalGraph===el.q('#history-graph')"))
                    self.assertAlmostEqual(graph.bounding_box()['y'],before['y'],delta=2)
                    self.assertAlmostEqual(page.evaluate('el.scrollTop'),before['top'],delta=2)
                    self.assertIn('Auto',page.locator('#history-summary').inner_text())
                    self.assertIn('Probíhalo',page.locator('#history-summary').inner_text())
                    graph.press('Home');page.wait_for_function("el.historyDetail && !el.historyLoading && el.historySelection.end-el.historySelection.start===60")
                    graph.press('Shift+ArrowRight');page.wait_for_function("el.historyDetail && !el.historyLoading && el.historySelection.end-el.historySelection.start===120")
                    self.assertEqual(requests[-1],(d,t,t+120))
                    # Refresh is not a new history query and selection stays put.
                    count=len(requests)
                    before=graph.bounding_box()['y']
                    page.evaluate("""async()=>{payload.row.ts=Date.now()/1000;payload.row.actual_energy.ts=payload.row.ts;await el.refresh()}""")
                    self.assertAlmostEqual(graph.bounding_box()['y'],before,delta=2)
                    self.assertEqual(len(requests),count)
                    self.assertEqual(float(graph.locator('[data-history-selected]').get_attribute('data-end')),t+120)
                    # Empty previous day, then back, no implicit writes.
                    page.locator('#history-prev').click();page.wait_for_function("el.historyData && el.historyData.sample_count===0 && !el.historyLoading")
                    self.assertIn('nejsou doložená měření',page.locator('#history-chart').inner_text())
                    page.locator('#history-next').click();page.wait_for_function("el.historyData && el.historyData.sample_count>0 && !el.historyLoading")
                    self.assertEqual(page.evaluate('posts'),[])
                    # Screenshot actual implementation with a meaningful 6-hour interval.
                    page.evaluate("""args=>{el.historySelection={start:args.a,end:args.b,anchor:args.a,head:args.b-60};el.historyDetail=null;el.historyRequest++;el.historyQueued={date:el.historyDate,start:args.a,end:args.b};el.historyPump()}""",dict(a=t+10*3600,b=t+16*3600))
                    page.wait_for_function("el.historyDetail && !el.historyLoading && el.historyDetail.end-el.historyDetail.start===21600")
                    page.set_viewport_size({'width':width,'height':2200})
                    page.evaluate("""()=>{el.q('#scroll-fixture')?.remove();el.style.height='auto';el.style.overflow='visible';el.q('#body').innerHTML=el.historyBlock();el.bindHistory();el.scrollTop=0;window.scrollTo(0,0)}""")
                    self.assertEqual(page.locator('.history-dashboard svg').count(),1)
                    self.assertIn('B2',page.locator('#history-summary').inner_text())
                    cols=page.locator('#history-summary').evaluate("el=>getComputedStyle(el).gridTemplateColumns.split(' ').length")
                    self.assertGreaterEqual(cols,2)
                    self.assertEqual(page.locator('#history-summary').evaluate("el=>getComputedStyle(el).display"),'grid')
                    if width==1600:self.assertGreaterEqual(cols,5)
                    self.assertIn('Relé ON zaznamenáno',page.locator('#history-summary').inner_text())
                    self.assertIn('Neznámo',page.locator('#history-summary').inner_text())
                    import base64,sys,time
                    encoded=base64.b64encode(page.locator('.history-dashboard').screenshot(type='jpeg',quality=60,animations='disabled')).decode('ascii')
                    sys.stdout.flush()
                    for i in range(0,len(encoded),1500):
                        data=f'FIX140_HISTORY_JPEG {width} {i//1500} {encoded[i:i+1500]}\n'.encode('ascii')
                        deadline=time.monotonic()+15
                        while data:
                            try:count=os.write(sys.stdout.fileno(),data);data=data[count:]
                            except BlockingIOError:
                                if time.monotonic()>deadline:raise
                                time.sleep(.02)
                    self.assertFalse(errors,errors);page.close()
                browser.close()

    def test_complete_dashboard_pc_mobile(self):
        """Full real draw, populated energy ledger and SQLite history, no write API."""
        from test_actual_energy_post140 import feed,statistics
        from energie_ai_sim.planning_history import calendar_days,TZ
        from energie_ai_sim.dashboard_view import active_view
        from energie_ai_sim.mode_coordinator import LABELS
        import base64,sys,time,hashlib
        with tempfile.TemporaryDirectory() as folder:
            j=new_journal(folder)
            now=int(time.time())
            start=int(dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date(),dt.time(),TZ).timestamp())
            tomorrow=int(dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date()+dt.timedelta(days=1),dt.time(),TZ).timestamp())
            end=int(dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date()+dt.timedelta(days=2),dt.time(),TZ).timestamp())
            past=start-86400
            rows=[sample(past+i*60,soc=50+12*math.sin(i/1440*2*math.pi),grid=round(1500*math.cos(i/1440*4*math.pi)),battery=round(-2000*math.cos(i/1440*4*math.pi))) for i in range(1440) if not 400<=i<430]
            add(j,rows)
            ledger={}
            for t in (now-60,now-30,now):
                feed(ledger,t,obs(t,grid=-1000,battery=-1800,house=700,pv=3500,car=0,heater=1500,pump=20))
            stats=statistics(ledger,{},now)
            prices={dt.datetime.fromtimestamp(t,TZ).isoformat():round(3200+2200*math.sin((t-start)/86400*4*math.pi)) for t in range(start,end,900)}
            intervals=[]
            for a,b in ((start,tomorrow),(tomorrow,end)):
                cuts=[a,a+6*3600,a+12*3600,a+14*3600,a+22*3600,b]
                intervals.extend(dict(start=x,end=y,tariff='NT' if i%2==0 else 'VT') for i,(x,y) in enumerate(zip(cuts,cuts[1:])))
            days=calendar_days(now,prices,{'calendar_intervals':intervals})
            a=sample(now,soc=72,grid=-1000,battery=-1800,heater=1500,pump=20)['actual_energy']
            a['meters']['pv']['w']=3500
            a['meters']['house']['w']=700
            a['states']['carsoc']={'value':58,'reported':now,'configured':True}
            a.update(tariff='VT',tariff_source='measured')
            plan={'created':now-60,'horizon_end':end,'windows':[dict(start=tomorrow,end=tomorrow+6*3600,mode='charge',power=5,end_soc=99),dict(start=tomorrow+7*3600,end=tomorrow+9*3600,mode='sell',power=4.6)]}
            cfg=copy.deepcopy(MODES)
            cfg['enabled']['auto_nt']=True
            plan['reason']='Testovací plán nabíjení a prodeje'
            dashboard=active_view('SIM',{'SIM':dict(available=True,id='p',plan=plan)},cfg,{'windows':[dict(start=tomorrow,end=tomorrow+5*3600)]},now,{'mode':'SIM'},weekly=dict(target=99,enabled=True,next_due=tomorrow),observation=a)
            dashboard['bms']=dict(charge_kw=5,discharge_kw=10,reported=now)
            payload=dict(row=dict(ts=now,status='SIMULACE',notes=[],stop='samostatný profil',tariff='VT',price=3.2,actual_energy=a),energy_statistics=stats,calendar_days=days,dashboard=dashboard)
            ctrl=dict(mode='SIM',status='Simulace – bez fyzických povelů',settings={},mode_config=cfg,mode_schema=dict(labels=LABELS),battery_ai=dict(mode='manual'),simulation=dict(plan=plan,plan_id='p',decisions=[]),charge_preference=dict(revision=0,preference=None,status='none',reason='Preference není nastavena'),layout=dict(version=1,profiles=dict(desktop={},mobile={}),vehicle_icon='eqv'),layout_revision=1)
            def read(url):
                params=parse_qs(urlparse(url).query)
                return query(j,params['date'][0],int(params['start'][0]) if 'start' in params else None,int(params['end'][0]) if 'end' in params else None,now)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get('ENERGIE_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
                for width in (1600,390):
                    page=browser.new_page(viewport={'width':width,'height':1000},has_touch=width==390,is_mobile=width==390)
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    page.set_content('<meta name="viewport" content="width=device-width, initial-scale=1"><energie-ai-sim-panel-v1402></energie-ai-sim-panel-v1402>')
                    page.expose_function('readHistory',read)
                    page.add_script_tag(path=str(Path(__file__).parent/'custom_components/energie_ai_sim/frontend/panel.js'))
                    page.evaluate("""args=>{const el=document.querySelector('energie-ai-sim-panel-v1402');window.el=el;window.posts=[];el.d=args.payload;el.live=args.ctrl;el.page=1;el.historyDate=args.date;el.h={callApi:async(m,u,b)=>{if(m==='POST'){posts.push(b);throw Error('unexpected write')}if(u.startsWith('energie_ai_sim/history?'))return await window.readHistory(u);return u.endsWith('health')?{stages:{}}:u.endsWith('control')?args.ctrl:args.payload}};el.draw()}""",dict(payload=payload,ctrl=ctrl,date=day(past)))
                    page.locator('#history-graph').wait_for()
                    self.assertEqual(page.locator('.flow-map svg:visible').count(),1)
                    self.assertEqual(page.locator('.flow-map svg:visible [data-flow-node]').count(),8)
                    self.assertEqual(page.locator('.flow-map svg:visible [data-photo=black-eqv]').count(),1)
                    self.assertTrue(page.locator('.flow-layout').evaluate("e=>e.scrollWidth<=e.clientWidth+2"))
                    self.assertEqual(page.locator('.energy-stats-table').count(),1)
                    self.assertEqual(page.locator('.energy-stats-table tbody tr').count(),4)
                    self.assertEqual(page.locator('.energy-stats-table thead th').count(),15)
                    self.assertEqual(page.locator('#chart-tomorrow [data-band=Aktuální]').count(),2)
                    self.assertGreater(page.locator('#chart-tomorrow [data-band=NT]').count(),0)
                    self.assertEqual(page.locator('#chart-tomorrow [data-band=Auto]').count(),1)
                    self.assertEqual(page.locator('.history-dashboard svg').count(),1)
                    self.assertEqual(page.locator('.layout-grid > article').last.locator('h2').inner_text(),'Historie energie – skutečný průběh')
                    self.assertEqual(page.locator('.spot-dashboard input[type=range], .history-dashboard input[type=range]').count(),0)
                    page.locator('#chart-tomorrow svg').press('Home')
                    page.locator('#chart-tomorrow svg').press('Shift+ArrowRight')
                    page.locator('#history-graph').press('Home')
                    page.wait_for_function("el.historyDetail && !el.historyLoading")
                    self.assertEqual(page.evaluate('posts'),[])
                    self.assertFalse(errors,errors)
                    self.assertNotRegex(page.locator('.energy-stats-table').inner_text(),r'(?<![\\d])[-−]0 (?:kWh|Kč)')
                    self.assertNotRegex(page.locator('.flow-dashboard').inner_text(),r'(?<![\\d])[-−]0 kWh')
                    # The normal HA host scrolls internally. Expand only the test
                    # host for screenshots so no off-screen cards are clipped.
                    # Supply HA-like dark theme variables; no production CSS changes.
                    page.evaluate("""()=>{const root=document.documentElement;for(const [k,v] of Object.entries({'--primary-background-color':'#081720','--primary-text-color':'#e4f6fb','--secondary-text-color':'#aac6ce','--secondary-background-color':'#173340','--card-background-color':'#0d202b','--divider-color':'#33505e'}))root.style.setProperty(k,v);document.body.style.margin='0';document.body.style.background='#081720';el.style.height='auto';el.style.overflow='visible';el.q('#body').style.overflow='visible';el.scrollTop=0;window.scrollTo(0,0)}""")
                    height=page.locator('#body').evaluate('e=>Math.ceil(e.getBoundingClientRect().bottom+window.scrollY+100)')
                    self.assertLess(height,16000)
                    page.set_viewport_size({'width':width,'height':max(1000,height)})
                    page.evaluate("()=>{el.scrollTop=0;window.scrollTo(0,0)}")
                    page.locator('#body').wait_for()
                    self.assertEqual(page.locator('.energy-stats-table tbody tr').first.locator('td[data-energy-column=nt]').evaluate('e=>getComputedStyle(e).color'),'rgb(230, 194, 120)')
                    self.assertNotIn('undefined',page.locator('#body').inner_text())
                    # Preserve full dashboard and separate evidence at native viewport.
                    # Emit chunks with hash; no synthetic image reconstruction.
                    for name,locator in (('full',page.locator('#body')),('stats',page.locator('.energy-stats-scroll')),('flow',page.locator('.flow-dashboard')),('spot',page.locator('.spot-dashboard'))):
                        jpg=locator.screenshot(type='jpeg',quality=45,animations='disabled')
                        encoded=base64.b64encode(jpg).decode('ascii')
                        print('FIX140_FINAL_META',width,name,len(encoded),hashlib.sha256(jpg).hexdigest(),flush=True)
                        for i in range(0,len(encoded),1200):
                            data=f'FIX140_FINAL_JPEG {width} {name} {i//1200} {encoded[i:i+1200]}\n'.encode('ascii')
                            deadline=time.monotonic()+15
                            while data:
                                try:count=os.write(sys.stdout.fileno(),data);data=data[count:]
                                except BlockingIOError:
                                    if time.monotonic()>deadline:raise
                                    time.sleep(.02)
                    self.assertFalse(errors,errors)
                    page.close()
                browser.close()
