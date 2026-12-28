"""Auto NT/FVE/Grid intent; physical interlock is the coordinator's job."""
from .common import *

# Known Zappi plug states; unknown/fault states never prove a safe STOP.
CONNECTED=frozenset(('EV Connected','Waiting for EV','Charging','Waiting for surplus','Charge complete','EV Full'))
STOPPED_PLUG=frozenset({'EV Disconnected'} | (CONNECTED-{'Charging'}))
FULL=frozenset(('Charge complete','EV Full'))


def can_wait_for_fast(raw,t,owner):
    plug=fresh_state(raw,PLUG,t)
    return plug in CONNECTED-{'Charging'} and (owner=='auto_preheat' or plug not in FULL)


def nt_deadline(h,t,margin):
    """Use the earliest published window, expiry and live countdown boundary."""
    if not nt_ok(h,margin):return None
    if h.get('live_nt_end') is not None:
        end=h['live_nt_end']
        cutoff=math.floor((end-60*margin)/60)*60
        return cutoff if cutoff>t else None
    end=h.get('current_end')
    if end is None:return None
    if 'windows' in h:
        ends=[w['end'] for w in h['windows'] if w['start']<=t<w['end']]
        if not ends:return None
        end=min(end,min(ends))
    cutoff=math.floor((end-60*margin)/60)*60
    return cutoff if cutoff>t else None

def evaluate(mode,s,t,h,cfg,mem):
    if mode=='auto_preheat':
        if not cfg['enabled'].get(mode):return Decision(mode,False,'Předehřev vypnutý')
        if fresh_state(s,PLUG,t) not in CONNECTED:return Decision(mode,False,'Čekám na připojení auta')
        return Decision(mode,True,'Předehřev auta',('zappi','low_soc'),{ZAPPI:'Fast',LOW:cfg['preheat_low']})
    if not cfg['enabled'][mode]:
        mem.pop(mode+'_target_reached',None)
        mem.pop(mode+'_full_soc',None)
        mem.pop(mode+'_disconnected_since',None)
        mem.pop(mode+'_disconnected_report',None)
        return Decision(mode,False,'Vypnuto')
    p=cfg['parameters'];target=p[mode+'_target'];car=value(s,CAR,t)
    plug=fresh_state(s,PLUG,t)
    if mode=='auto_nt':
        key=mode+'_disconnected_since';report_key=mode+'_disconnected_report'
        if plug=='EV Disconnected':
            report=s[PLUG]['reported']
            since=mem.get(key)
            if since is None or t<since:
                mem[key]=t;mem[report_key]=report
            elif t-since>=60 and report>mem.get(report_key,report):
                mem.pop(mode+'_target_reached',None)
                mem.pop(mode+'_full_soc',None)
        else:
            mem.pop(key,None);mem.pop(report_key,None)
    if plug not in CONNECTED or not within(car,0,100):
        return Decision(mode,False,'Čekám na připojené auto a platné SOC')
    # A car with its own limit can finish below our target. STOP may immediately
    # change the plug back to Connected. Use the existing NT restart hysteresis.
    if mode=='auto_nt' and plug in FULL:
        mem['auto_nt_target_reached']=True
        mem['auto_nt_full_soc']=min(car,target)
    if car>=target:
        mem.pop(mode+'_full_soc',None)
        mem[mode+'_target_reached']=True
        return Decision(mode,False,'Cíl SOC dosažen')
    if plug in FULL:return Decision(mode,False,'Zappi hlásí ukončené nabíjení / plné auto')
    if mode=='auto_nt':
        if not nt_ok(h,p['auto_nt_stop']) or ('windows' in h and nt_deadline(h,t,p['auto_nt_stop']) is None):return Decision(mode,False,'Čekám na platný NT / konec okna')
        if mem.get(mode+'_target_reached'):
            if 'auto_nt_full_soc' in mem:mem['auto_nt_full_soc']=max(car,mem['auto_nt_full_soc'])
            if car>min(target,mem.get('auto_nt_full_soc',target))-p['auto_nt_hysteresis']:return Decision(mode,False,'Cíl dosažen – hystereze')
            remaining=h['remaining']
            if 'windows' in h:
                deadline=nt_deadline(h,t,0)
                if deadline is None:return Decision(mode,False,'Konec NT okna')
                remaining=min(remaining,(deadline-t)/60)
            if remaining<p['auto_nt_restart']:return Decision(mode,False,'Málo času NT pro opakovaný start')
            mem[mode+'_target_reached']=False
            mem.pop(mode+'_full_soc',None)
    if mode=='auto_fve':
        soc=value(s,ref.SOC,t,300)
        minimum=p['auto_fve_min'];upper=minimum+p['auto_fve_hysteresis']
        if upper>100 or not within(soc,0,100):return Decision(mode,False,'Neplatná rezerva / SOC Deye')
        threshold=minimum if mem.get('previous_car')==mode else upper
        if soc<=minimum or (mem.get('previous_car')!=mode and soc<threshold):return Decision(mode,False,'Čekám na rezervu domácí baterie')
    # FVE reference uses FAST with the battery reserve, not a fictional surplus meter.
    cmds={ZAPPI:'Fast'}
    resources=('zappi','low_soc') if mode in ('auto_nt','auto_grid') else ('zappi',)
    if mode in ('auto_nt','auto_grid'):cmds[LOW]=99
    return Decision(mode,True,'Požadavek nabíjení auta',resources,cmds)
