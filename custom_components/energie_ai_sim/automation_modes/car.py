"""Auto NT/FVE/Grid intent; physical interlock is the coordinator's job."""
from .common import *

def evaluate(mode,s,t,h,cfg,mem):
    if not cfg['enabled'][mode]:
        mem.pop(mode+'_target_reached',None)
        mem.pop(mode+'_disconnected_since',None)
        return Decision(mode,False,'Vypnuto')
    p=cfg['parameters'];target=p[mode+'_target'];car=value(s,CAR,t)
    plug=fresh_state(s,PLUG,t)
    if mode=='auto_nt':
        key=mode+'_disconnected_since'
        if plug=='EV Disconnected':
            since=mem.setdefault(key,t)
            if t<since:mem[key]=t
            elif t-since>=60:mem.pop(mode+'_target_reached',None)
        else:mem.pop(key,None)
    if plug not in ('EV Connected','Waiting for EV','Charging','Waiting for surplus','Charge complete','EV Full') or not within(car,0,100):
        return Decision(mode,False,'Čekám na připojené auto a platné SOC')
    if car>=target:
        mem[mode+'_target_reached']=True
        return Decision(mode,False,'Cíl SOC dosažen')
    if mode=='auto_nt':
        if not nt_ok(h,p['auto_nt_stop']):return Decision(mode,False,'Čekám na platný NT / konec okna')
        if mem.get(mode+'_target_reached'):
            if car>target-p['auto_nt_hysteresis']:return Decision(mode,False,'Cíl dosažen – hystereze')
            if h['remaining']<p['auto_nt_restart']:return Decision(mode,False,'Málo času NT pro opakovaný start')
            mem[mode+'_target_reached']=False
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
