from dataclasses import dataclass, asdict, field
import math
from ..engine import controller264 as ref
from ..compare import state

MODES=('auto_nt','auto_fve','auto_grid','house_nt','manual_charge','manual_sale','battery_ai')
LABELS=dict(zip(MODES,('Auto NT','Auto FVE','Auto Grid','Domácnost NT','Baterie – nabití manuál','Baterie – prodej manuál','Baterie AI')))
LOW='number.deye_stridac_battery_low_soc'
EXPORT='number.deye_stridac_export_surplus_power'
ZAPPI='select.myenergi_zappi_24038085_charge_mode'
PLUG='sensor.myenergi_zappi_24038085_plug_status'
CAR='sensor.el999hb_state_of_charge'
PRICE='sensor.current_sell_electricity_price_15min'
@dataclass(frozen=True)
class Decision:
    mode: str
    requested: bool
    reason: str
    resources: tuple=()
    commands: dict=field(default_factory=dict)
    def public(self):return asdict(self)

def value(s,k,t,max_age=180):
    report=ref.number(s.get(k,{}).get('reported'))
    if report is None or not 0<=t-report<=max_age:return None
    return ref.number(state(s,k))

def fresh_state(s,k,t,age=180):
    report=ref.number(s.get(k,{}).get('reported'))
    return state(s,k) if report is not None and 0<=t-report<=age else None

def nt_ok(h,margin):
    if h.get('live_nt_end') is not None:
        return h.get('live_fresh') and h.get('nt') and h['remaining']>margin
    return h.get('valid') and not h.get('conflict') and h.get('live_fresh') and h.get('nt') and h.get('remaining') is not None and h['remaining']>margin

def within(v,lo,hi):return v is not None and lo<=v<=hi

def epoch(value):
    try:
        x=float(value)
        return x if math.isfinite(x) and x>=0 else 0
    except (TypeError,ValueError):return 0

def make(mode,owners,vals,end,key,target=None,kw=None):
    return {'mode':'native','kind':mode,'owners':list(owners),'values':vals,'end':end,'key':key,'target':target,'kw':kw}

