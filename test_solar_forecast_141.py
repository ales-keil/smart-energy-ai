"""REQ-141-03: energy conservation, freshness, privacy, real solver and flow contract."""
import copy
import datetime as dt
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock
from energie_ai_sim import solar_forecast as solar
from energie_ai_sim import solar_setup as setup
from energie_ai_sim.engine import energy_forecast as forecast
from energie_ai_sim.planning_runtime import candidate
from energie_ai_sim.live import DEFAULT
from test_shared_controller_132 import setup_frame

def iso(t):return dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
def payload(t,kw,duration=3600,count=2):
    points=[t+i*duration for i in range(count+1)]
    return dict(watts={iso(p):kw*1000 for p in points},
                wh_period={iso(p):kw*1000*duration/3600 for p in points[:-1]})

class Solar141(unittest.TestCase):
    def test_hourly_quarters_and_dst(self):
        for d in (dt.date(2026,3,29),dt.date(2026,10,25)):
            t=int(dt.datetime.combine(d,dt.time(),forecast.TZ).timestamp())
            end=int(dt.datetime.combine(d+dt.timedelta(days=1),dt.time(),forecast.TZ).timestamp())
            raw=payload(t,2,count=(end-t)//3600)
            q=solar.series(raw)
            self.assertEqual(len(q),(end-t)//900)
            self.assertAlmostEqual(sum(q.values())*.25,2*(end-t)/3600)
        t=36000
        q=solar.series(payload(t,4,duration=900,count=4))
        self.assertEqual(sum(q.values())*.25,4)

    def test_sunrise_and_missing_periods(self):
        raw=dict(watts={'2026-06-19T05:20:00+02:00':0,'2026-06-19T06:00:00+02:00':200,'2026-06-19T07:00:00+02:00':600,'2026-06-19T07:20:00+02:00':0},wh_period={'2026-06-19T05:20:00+02:00':67,'2026-06-19T06:00:00+02:00':400,'2026-06-19T07:00:00+02:00':100})
        q=solar.series(raw)
        t=solar.timestamp('2026-06-19T06:00:00+02:00')
        self.assertEqual(q[str(t)],.4)
        self.assertNotIn(str(t-2700),q)  # 05:15 not completely covered
        self.assertIn(str(t-1800),q)
        raw=payload(t,2,count=3)
        del raw['wh_period'][iso(t+3600)]
        q=solar.series(raw)
        self.assertNotIn(str(t+3600),q)
        raw['wh_period'][iso(t)]=-1
        with self.assertRaises(ValueError):solar.series(raw)

    def test_hourly_sunrise_exact_quarter_and_invalid_status(self):
        t=36000
        raw=payload(t,2,count=3)
        raw['watts'][iso(t-900)]=0
        raw['wh_period'][iso(t-900)]=100
        q=solar.series(raw)
        self.assertEqual(len(q),13)
        self.assertAlmostEqual(sum(q.values())*.25,6.1)
        s={solar.KEY:dict(state='unavailable',attributes=None)}
        self.assertIsNone(solar.raw_kw(s,t,t))
        self.assertTrue(solar.status(s,t).startswith('Historie'))

    def test_fallback_and_calibration_without_double_count(self):
        t=int(dt.datetime(2026,6,19,12,tzinfo=forecast.TZ).timestamp())
        m={};local=dt.datetime.fromtimestamp(t,forecast.TZ)
        for i in range(1,4):forecast.record(m,'pv',t-i*86400,1.)
        s={solar.KEY:solar.make_row(payload(t,5),t-60,'source')}
        self.assertEqual(forecast.predict(m,s,t,t)['pv_kw'],4.)
        for _ in range(5):solar.observe(m,'source',5.,2.)
        p=forecast.predict(m,s,t,t)
        self.assertEqual(p['pv_kw'],2.)
        self.assertEqual(p['external_factor'],.4)
        self.assertEqual(forecast.predict(m,s,t,t+7201)['pv_kw'],1.)
        self.assertEqual(forecast.predict(m,s,t+7200,t)['pv_kw'],forecast.predict(m,{},t+7200,t)['pv_kw'])
        self.assertEqual(forecast.predict(m,{solar.KEY:solar.make_row(payload(t,0),t-60,'source')},t,t)['pv_kw'],0.)
        self.assertNotIn('solar_calibration',{})

    def test_status_distinguishes_valid_future_series_from_missing_current_slot(self):
        t=36000
        s={solar.KEY:solar.make_row(payload(t+3600,2),t-60,'source')}
        f=forecast.predict({},s,t,t)
        self.assertIn('pro tento interval chybí data',f['external_status'])
        self.assertEqual(f['external_last_issued'],t-60)
        self.assertEqual(f['pv_kw'],0)
        self.assertEqual(forecast.predict({},s,t+3600,t)['pv_kw'],1.6)

    def test_actual_solver_consumes_forecast(self):
        raw,t,opts,cfg=setup_frame('battery_ai')
        t=int(t);sun=copy.deepcopy(raw);cloud=copy.deepcopy(raw)
        start=t+6*3600
        sun[solar.KEY]=solar.make_row(payload(start,5,count=6),t,'fixture')
        cloud[solar.KEY]=solar.make_row(payload(start,.5,count=6),t,'fixture')
        p,_=candidate(sun,t,opts,cfg,DEFAULT,{})
        q,_=candidate(cloud,t,opts,cfg,DEFAULT,{})
        self.assertGreater(p['pv_forecast_kwh'],q['pv_forecast_kwh'])
        self.assertAlmostEqual(p['pv_forecast_kwh'],24.,places=2)
        self.assertAlmostEqual(q['pv_forecast_kwh'],2.4,places=2)
        self.assertTrue(p['solar_forecast_days'])
        self.assertEqual(sun[solar.KEY]['attributes']['source'],'Forecast.Solar')

    def test_location_and_native_units(self):
        self.assertEqual(setup.plane(180,15,'percent',12.3),dict(azimuth=180,declination=9,modules_power=12300))
        self.assertEqual(setup.plane(180,15,'deg',12.3)['declination'],15)
        with self.assertRaises(ValueError):setup.plane(180,15,'percent',0)
        with self.assertRaises(ValueError):setup.candidates(dict(spatialReference={'wkid':5514},candidates=[]))
        rows=setup.candidates(dict(spatialReference={'wkid':4326},candidates=[dict(address='Syntetická adresa',score=99,location=dict(x=14.,y=50.))]))
        self.assertEqual(rows[0]['coordinates'],dict(latitude=50.,longitude=14.))
        with self.assertRaises(ValueError):setup.address_query(dict(street='x',city='y',postcode='1',country='US'))

class SolarNative141(unittest.IsolatedAsyncioTestCase):
    async def test_no_fake_age_and_no_private_payload(self):
        t=36000
        co=SimpleNamespace(data=object(),last_update_success=True)
        entry=SimpleNamespace(domain='forecast_solar',state=SimpleNamespace(value='loaded'),runtime_data=co,modified_at=None)
        hass=SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=lambda ident:entry),services=SimpleNamespace(has_service=lambda *x:True,async_call=AsyncMock(return_value=dict(payload(t,2),latitude=50.,longitude=14.,address='private'))))
        cache=solar.NativeSolar()
        await cache.refresh(hass,'entry',t)
        self.assertEqual(cache.row['state'],'unavailable')
        hass.services.async_call.assert_not_called()
        co.data=object()
        await cache.refresh(hass,'entry',t+30)
        self.assertEqual(cache.row['reported'],t+30)
        self.assertNotIn('private',str(cache.row))
        self.assertNotIn('latitude',str(cache.row))
        await cache.refresh(hass,'entry',t+7300)
        self.assertEqual(cache.row['reported'],t+30)
        self.assertIsNone(solar.valid_row({solar.KEY:cache.row},t+7300))
        co.last_update_success=False
        await cache.refresh(hass,'entry',t+7330)
        self.assertEqual(cache.row['state'],'unavailable')

    async def test_local_service_retry_keeps_observed_issue_time(self):
        t=36000
        co=SimpleNamespace(data=object(),last_update_success=True)
        entry=SimpleNamespace(domain='forecast_solar',state=SimpleNamespace(value='loaded'),runtime_data=co,modified_at=None)
        service=AsyncMock(side_effect=[TimeoutError(),payload(t,2),payload(t,2)])
        hass=SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=lambda ident:entry),services=SimpleNamespace(has_service=lambda *x:True,async_call=service))
        cache=solar.NativeSolar()
        await cache.refresh(hass,'entry',t)
        co.data=object()
        await cache.refresh(hass,'entry',t+30)
        self.assertEqual(cache.row['state'],'unavailable')
        self.assertEqual(cache.row['reported'],t+30)
        await cache.refresh(hass,'entry',t+45)
        self.assertEqual(service.await_count,1)
        await cache.refresh(hass,'entry',t+90)
        self.assertEqual(cache.row['state'],'ok')
        self.assertEqual(cache.row['reported'],t+30)
        co.last_update_success=False
        await cache.refresh(hass,'entry',t+120)
        self.assertIsNone(solar.valid_row({solar.KEY:cache.row},t+120))
        co.last_update_success=True
        await cache.refresh(hass,'entry',t+150)
        self.assertEqual(cache.row['state'],'ok')
        self.assertEqual(cache.row['reported'],t+30)
        await cache.refresh(hass,'entry',t+7231)
        self.assertIsNone(solar.valid_row({solar.KEY:cache.row},t+7231))
        self.assertEqual(service.await_count,3)
        self.assertEqual(cache.row['reported'],t+30)

    async def test_missing_service_then_recovery_and_revision_reset(self):
        t=36000
        co=SimpleNamespace(data=object(),last_update_success=True)
        entry=SimpleNamespace(domain='forecast_solar',state=SimpleNamespace(value='loaded'),runtime_data=co,modified_at=None)
        hass=SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=lambda ident:entry),services=SimpleNamespace(has_service=Mock(return_value=False),async_call=AsyncMock(return_value=payload(t,2))))
        cache=solar.NativeSolar()
        await cache.refresh(hass,'entry',t)
        co.data=object()
        await cache.refresh(hass,'entry',t+30)
        self.assertEqual(cache.row['state'],'unavailable')
        hass.services.has_service.return_value=True
        await cache.refresh(hass,'entry',t+90)
        self.assertEqual(cache.row['reported'],t+30)
        entry.modified_at=dt.datetime.fromtimestamp(t+100,dt.timezone.utc)
        await cache.refresh(hass,'entry',t+120)
        self.assertIsNone(solar.valid_row({solar.KEY:cache.row},t+120))
        self.assertIsNone(cache.row['reported'])
        co.data=object()
        await cache.refresh(hass,'entry',t+150)
        self.assertEqual(cache.row['reported'],t+150)
        self.assertIn(entry.modified_at.isoformat(),cache.row['attributes']['source_id'])
        await cache.refresh(hass,None,t+180)
        self.assertIsNone(cache.row)

    async def test_known_native_flow_only(self):
        result=SimpleNamespace(entry_id='new-id',domain='forecast_solar')
        flow=SimpleNamespace(async_init=AsyncMock(return_value=dict(type='form',step_id='user',flow_id='flow')),
            async_configure=AsyncMock(side_effect=[dict(type='form',step_id='plane',flow_id='flow'),dict(type='create_entry',result=result)]),async_abort=Mock())
        hass=SimpleNamespace(config_entries=SimpleNamespace(flow=flow))
        self.assertEqual(await setup.create_solar(hass,setup.plane(180,15,'percent',10),dict(latitude=50.,longitude=14.),False),'new-id')
        self.assertEqual(flow.async_configure.call_args_list[1].kwargs['user_input']['modules_power'],10000)
        self.assertEqual(flow.async_configure.call_args_list[1].kwargs['user_input']['declination'],9)
        flow.async_init.return_value=dict(type='form',step_id='unknown',flow_id='flow')
        with self.assertRaises(ValueError):await setup.create_solar(hass,{}, {},True)
        flow.async_abort.assert_called_with('flow')

    async def test_geocode_requires_consent_before_any_network(self):
        with self.assertRaises(ValueError):await setup.geocode(None,dict(consent=False))
