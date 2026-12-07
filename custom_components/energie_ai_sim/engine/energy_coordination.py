"""Persistent car/battery handoff. No device I/O; no optimistic register-only approval."""
import json,math
CAR_COMMANDS=('NT','Grid','FVE')
STOP_COMMANDS=('stop_car','stop_NT','stop_Grid','stop_FVE','stop_home','batt_stop','sale_stop')
BP='sensor.deye_stridac_battery_power'
WP='sensor.myenergi_wallbox1_power_charging'
MODE='select.myenergi_zappi_24038085_charge_mode'
PLUG='sensor.myenergi_zappi_24038085_plug_status'
NT='binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'
P='deye_stridac_'
LIMIT=3300 # DC confirmation tolerance; NOT a guaranteed AC service limit.
STABLE=30
TIMEOUT=90
RELEASE=180

def state(s,e):return s.get(e,{}).get('state','unknown')
def numeric(v):
 try:
  x=float(v);return x if math.isfinite(x) else None
 except (ValueError,TypeError):return None

def value(s,e):return numeric(state(s,e))
def fresh(s,e,now,age=90):
 t=numeric(s.get(e,{}).get('reported'))
 return t is not None and 0<=now-t<=age

def journal(s):
 try:
  x=state(s,'input_text.auto_rizeni_zurnal');r=json.loads(x[3:] if x.startswith('v1:') else x)
  return r if isinstance(r,dict) else {}
 except (ValueError,TypeError):return {}

def command(db,cmd):
 if cmd in STOP_COMMANDS or cmd=='sale_start':db.pop('pending_car_command',None)
 elif cmd in CAR_COMMANDS:db['pending_car_command']=cmd
 elif cmd=='tick' and db.get('pending_car_command') in CAR_COMMANDS:cmd=db['pending_car_command']
 return cmd

def prepare(db,s,now,cmd):
 g=db.setdefault('car_guard',{})
 # A clock jump/restart must not count an old approval as a new stable observation.
 if now-g.get('checked_at',now)>90 or now<g.get('checked_at',now):
  for k in ('safe_since','safe_report','release_since'):g.pop(k,None)
 wp=value(s,WP);j=journal(s)
 stopped=(fresh(s,WP,now,180) and wp is not None and wp<=100 and fresh(s,MODE,now,180) and
          state(s,MODE)=='Stopped' and not (fresh(s,PLUG,now,180) and state(s,PLUG)=='Charging'))
 physical=(fresh(s,WP,now,180) and wp is not None and wp>100) or (fresh(s,PLUG,now,180) and state(s,PLUG)=='Charging')
 car_soc=value(s,'sensor.el999hb_state_of_charge');target=value(s,'input_number.auto_cilove_soc')
 nt_requested=(state(s,'input_boolean.nabijeni_auta_nizky_tarif')=='on' and state(s,NT)=='on' and
               not (car_soc is not None and target is not None and car_soc>=target))
 requested=cmd in CAR_COMMANDS or db.get('pending_car_command') in CAR_COMMANDS or nt_requested or j.get('m') in CAR_COMMANDS or j.get('n') in CAR_COMMANDS
 present=bool(requested or physical)
 if present:
  g['car_seen']=True;g.pop('release_since',None)
 elif g.get('car_seen'):
  if stopped:g.setdefault('release_since',now)
  else:g.pop('release_since',None)
  if stopped and now-g.get('release_since',now)>=RELEASE:
   g.clear()
  else:present=True # cloud delay / finish verification; keep reserve
 pause=bool(g.get('pause_battery'))
 phase=db.get('phase','idle')
 controlled=bool(db.get('snapshot_active')) or phase!='idle'
 programs=[state(s,f'select.{P}program_{i}_charging') for i in range(1,7)]
 grid=any(x in ('Grid','Both') for x in programs)
 # Unknown registers or unconfirmed physical power are not proof of no grid charge.
 unknown=any(x not in ('Disabled','Grid','Both') for x in programs)
 bp=value(s,BP)
 power_safe=bp is not None and fresh(s,BP,now) and bp>=-LIMIT
 if physical and controlled and (not fresh(s,BP,now) or value(s,BP) is None or value(s,BP)<-LIMIT):
  g['pause_battery']=True;pause=True
 required=bool(present and (controlled or grid or unknown or not power_safe or pause or g.get('required')))
 safe=False;reason='Bez souběhu s nabíjením baterie'
 if required:
  g.setdefault('started',now)
  bp=value(s,BP)
  restoring=pause or phase.startswith('restore') or (not controlled and not grid)
  threshold=100 if restoring else LIMIT
  # Power setting confirmation precedes physical stability timer.
  settings_ok=(all(x=='Disabled' for x in programs) if restoring else
      phase=='charge' and all((value(s,f'number.{P}program_{i}_power') is not None and value(s,f'number.{P}program_{i}_power')<=3000) for i in range(1,7)))
  measured_ok=not unknown and bp is not None and fresh(s,BP,now) and bp>=-threshold and settings_ok
  if measured_ok:
   report=numeric(s[BP].get('reported'))
   if 'safe_since' not in g:g['safe_since']=now;g['safe_report']=report
   safe=now-g['safe_since']>=STABLE and report>g['safe_report']
  else:
   g.pop('safe_since',None);g.pop('safe_report',None)
  reason='Čekám na potvrzené zastavení nabíjení baterie' if restoring else 'Čekám na 30 s potvrzeného omezení baterie před startem auta'
  if safe:
   reason='Omezení / zastavení baterie potvrzeno';g['started']=now
  elif now-g['started']>=TIMEOUT and controlled:
   g['pause_battery']=True;pause=True;reason='Omezení nepotvrzeno – odstavuji nabíjení baterie pro auto'
  if not safe and now-g.get('alert_at',0)>=3600 and (pause or now-g['started']>=TIMEOUT):
   g['notify']=True;g['alert_at']=now
 else:
  for k in ('started','safe_since','safe_report'):g.pop(k,None)
 g.update(required=required,allowed=(safe if required else not grid and not controlled and not unknown and power_safe),checked_at=now,
          car_present=present,pause_battery=pause,reason=reason)
 return dict(g)

def finish(db,s,now,cmd,r,g):
 current=db['car_guard']
 if current.pop('notify',False):r['alerts'].append('Souběh auta: '+g['reason']+'. Start auta čeká na skutečné potvrzení; limit 280 A se nemění.')
 # Actual phase can change during this tick; never approve a new start using old phase.
 if db.get('phase') in ('prepare','adjust','restore_disable','restore_values') and g['required']:
  g['allowed']=False;current['allowed']=False
 r['car_guard']={k:g[k] for k in ('required','allowed','checked_at','car_present','pause_battery','reason')}
 if g['required'] and not g['allowed'] and cmd not in STOP_COMMANDS and cmd!='sale_start':
  r['hold']=True;r['status']=g['reason']+'; '+r['status']
 elif cmd in CAR_COMMANDS and not r.get('hold',False):db.pop('pending_car_command',None)


def planning_priority(db,s,now,cmd='tick'):
    """Same conservative car reservation for forecasting; never modifies runtime state."""
    j=journal(s);wp=value(s,WP)
    soc=value(s,'sensor.el999hb_state_of_charge');target=value(s,'input_number.auto_cilove_soc')
    nt_intent=state(s,'input_boolean.nabijeni_auta_nizky_tarif')=='on' and not (soc is not None and target is not None and soc>=target)
    return bool(cmd in CAR_COMMANDS or db.get('pending_car_command') in CAR_COMMANDS or db.get('car_guard',{}).get('car_present') or nt_intent or
                j.get('m') in CAR_COMMANDS or j.get('n') in CAR_COMMANDS or
                (fresh(s,WP,now,180) and wp is not None and wp>100) or (fresh(s,PLUG,now,180) and state(s,PLUG)=='Charging'))
