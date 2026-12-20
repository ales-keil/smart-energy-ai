import datetime as dt, json, tempfile, unittest, sys
from pathlib import Path
from zoneinfo import ZoneInfo
import test_offline # exposes the package for isolated pure tests
from energie_ai_sim.setup_sources import manual_schedule,weekly_schedule,compatible
from energie_ai_sim.adapter import prepare
from energie_ai_sim.compare import n
from energie_ai_sim.journal import Journal
from energie_ai_sim.model_store import maintenance

TZ=ZoneInfo('Europe/Prague')
def ts(v):return dt.datetime.fromisoformat(v).replace(tzinfo=TZ).timestamp()
def tariff(rows,t):return next(r['tariff'] for r in rows if dt.datetime.fromisoformat(r['start']).timestamp()<=t<dt.datetime.fromisoformat(r['end']).timestamp())
class Sources(unittest.TestCase):
 def test_two_intervals(self):
  rows=manual_schedule('00:00-06:00,13:00-15:00','01:00-03:00,18:00-20:00',ts('2026-12-07T10:00'))
  for v,want in [('2026-12-07T05:30','NT'),('2026-12-07T06:00','VT'),('2026-12-07T14:00','NT'),('2026-12-12T02:00','NT'),('2026-12-12T14:00','VT')]:self.assertEqual(tariff(rows,ts(v)),want)
 def test_midnight_and_overlap(self):
  r=manual_schedule('22:00-02:00','23:00-03:00',ts('2026-12-07T01:00'))
  self.assertEqual(tariff(r,ts('2026-12-07T01:00')),'NT');self.assertEqual(tariff(r,ts('2026-12-12T01:00')),'NT')
  with self.assertRaises(ValueError):weekly_schedule('22:00-02:00,01:00-03:00','')
  with self.assertRaises(ValueError):weekly_schedule('00:00-02:00','23:00-01:00')
  with self.assertRaises(ValueError):weekly_schedule('25:00-03:00','')
 def test_dst(self):
  for day,hours in [('2026-03-29',23),('2026-10-25',25)]:
   t=ts(day+'T00:00');end=ts((dt.date.fromisoformat(day)+dt.timedelta(days=1)).isoformat()+'T00:00')
   rows=manual_schedule('00:00-24:00','00:00-24:00',t)
   self.assertEqual(tariff(rows,end-1),'NT');self.assertEqual((end-t)/3600,hours)
   self.assertTrue(all(dt.datetime.fromisoformat(a['end'])==dt.datetime.fromisoformat(b['start']) for a,b in zip(rows,rows[1:])))
 def test_manual_conflict_blocks(self):
  t=ts('2026-12-07T14:00');opts={'hdo_source':'manual','hdo_workdays':'13:00-15:00','hdo_weekend':'','entities':{},'paired':False}
  s={};prepare(s,t,opts);h=n.hdo_info(s,t);self.assertTrue(h['valid']);self.assertTrue(h['nt']);self.assertEqual(h['remaining'],60)
  s={n.NT:{'state':'off','reported':t,'attributes':{}}};opts['entities']['nt']='binary_sensor.actual';prepare(s,t,opts);self.assertTrue(n.hdo_info(s,t)['conflict']);
  from energie_ai_sim.native_runtime import errors
  from energie_ai_sim.mode_coordinator import DEFAULT as cfg
  self.assertTrue(any('ruční HDO' in x for x in errors(s,t,opts,cfg)))
 def test_filters(self):
  self.assertTrue(compatible('amps','sensor.bms_charging_current',{'unit_of_measurement':'A'}));self.assertFalse(compatible('amps','sensor.battery_current',{'unit_of_measurement':'A'}));self.assertFalse(compatible('amps','sensor.bms_max_discharging_current',{'unit_of_measurement':'A'}))
  self.assertTrue(compatible('volts','sensor.deye_battery_voltage',{'unit_of_measurement':'V'}));self.assertFalse(compatible('volts','sensor.grid_voltage',{'unit_of_measurement':'V'}));self.assertFalse(compatible('pv','sensor.pv_energy',{'unit_of_measurement':'kWh'}));self.assertFalse(compatible('price','sensor.price',{'unit_of_measurement':'Kč/kWh'}));self.assertTrue(compatible('price','sensor.price',{'unit_of_measurement':'Kč/kWh','2026-12-07T12:15:00+01:00':2}));self.assertFalse(compatible('price','sensor.price',{'unit_of_measurement':'Kč/kWh','2026-12-07T12:16:00+01:00':2}))
class Backup(unittest.TestCase):
 def test_reset_restore_integrity(self):
  with tempfile.TemporaryDirectory() as d:
   j=Journal(d,{});j.folder.mkdir();j.model_path.write_text('{"load":{"x":1}}');path=Path(maintenance(j,'backup'));maintenance(j,'reset');self.assertEqual(json.loads(j.model_path.read_text()),{});maintenance(j,'restore');self.assertEqual(json.loads(j.model_path.read_text()),{'load':{'x':1}})
   data=json.loads(path.read_text());data['model']['load']['x']=3;path.write_text(json.dumps(data));before=j.model_path.read_bytes()
   with self.assertRaises(ValueError):maintenance(j,'restore')
   self.assertEqual(j.model_path.read_bytes(),before)

class ReferenceController(unittest.TestCase):
 def test_reference_stop(self):
  from test_live_110 import fixtures,epoch
  from tools import historical_battery_decision as c
  t=epoch(2);s,_=fixtures(t);r=c.plan({'states':s,'now':t,'command':'central_stop'},{});self.assertIn('STOP',r['status']);self.assertEqual(r['actions'],[])
 def test_reference_hdo_stale(self):
  from test_live_110 import fixtures,epoch
  from tools import historical_battery_decision as c
  t=epoch(2);s,_=fixtures(t);s[c.NT]['reported']=t-181;self.assertFalse(c.hdo_info(s,t)['live_fresh'])
 def test_reference_car_unknown_program(self):
  from test_live_110 import fixtures,epoch
  from energie_ai_sim.engine import energy_coordination as c
  t=epoch(2);s,_=fixtures(t);s['select.deye_stridac_program_3_charging']['state']='unknown';self.assertFalse(c.prepare({},s,t,'NT')['allowed'])


class MappingPersistence(unittest.TestCase):
 def test_generic_source_manual_only(self):
  from energie_ai_sim.setup_sources import selectable,compatible,source_domains
  attrs={'unit_of_measurement':'W'}
  self.assertTrue(selectable('grid','sensor.meter_42',attrs,'420'))
  self.assertFalse(compatible('grid','sensor.random_42',attrs,'420'))
  self.assertFalse(selectable('grid','sensor.energy',{'unit_of_measurement':'kWh'},'1'))
  self.assertFalse(selectable('soc','sensor.humidity',{'unit_of_measurement':'%','device_class':'humidity'},'50'))
  self.assertFalse(selectable('soc','sensor.battery',{'unit_of_measurement':'%'},'101'))
  self.assertFalse(selectable('volts','sensor.grid_voltage',{'unit_of_measurement':'V'},'48'))
  self.assertTrue(selectable('volts','sensor.channel_1',{'unit_of_measurement':'V'},'52'))
  self.assertFalse(selectable('amps','sensor.battery_current',{'unit_of_measurement':'A'},'20'))
  self.assertIn('input_datetime',source_domains('expiry'))
 def test_partial_mapping_preserves_omitted_and_clear_is_explicit(self):
  from energie_ai_sim.setup_sources import merge_selected,duplicate_measurements
  old={'soc':'sensor.battery','grid':'sensor.old_grid','pv':'sensor.pv','carsoc':'sensor.car'}
  updated=merge_selected(old,{'grid':'sensor.new_grid','pv':'','clear_pv':False},{'grid','pv'},{'grid','pv'})
  self.assertEqual(updated,dict(old,grid='sensor.new_grid'))
  cleared=merge_selected(updated,{'clear_pv':True},{'pv'},{'pv'})
  self.assertNotIn('pv',cleared);self.assertIn('pv',old);self.assertIn('carsoc',cleared)
  self.assertTrue(duplicate_measurements(dict(old,carsoc=old['soc'])))
  self.assertFalse(duplicate_measurements(old))
 def test_offline_saved_mapping_only(self):
  from types import SimpleNamespace
  from energie_ai_sim.setup_sources import selection_valid
  unavailable=lambda e:SimpleNamespace(state='unavailable',attributes={})
  self.assertTrue(selection_valid('grid','sensor.old','sensor.old',unavailable))
  self.assertFalse(selection_valid('grid','sensor.other','sensor.old',unavailable))
  wrong_unit=lambda e:SimpleNamespace(state='2',attributes={'unit_of_measurement':'kWh'})
  self.assertFalse(selection_valid('grid','sensor.old','sensor.old',wrong_unit))
