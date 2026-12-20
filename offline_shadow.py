"""The same native state machine with a strictly non-physical effect adapter.

Only register readback can be hypothetical; source timestamps, SOC, BMS,
HDO, power, alarms, plug and prices always come from HA. The shadow has no
service transport, no physical recovery file and no learning/ledger writes.
Its internal LIVE flag selects the shared state machine, never HA execution.
"""
import copy
import time
import sqlite3
from energie_ai_sim.live import Live, CONTROLS, ZAPPI, valid_plan, digest, VERSION
from energie_ai_sim import native_runtime as native
from energie_ai_sim.device_profile import aliases
from energie_ai_sim.automation_modes.common import MODES


from tools import historical_battery_decision as historical_ref
from energie_ai_sim.automation_modes.common import Decision, LOW, EXPORT, ZAPPI, within, value

def historical_battery_evaluate(s,t,h,cfg,mem,plan,model,blocked):
    p=cfg['parameters']; manual=cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to'];mode='manual_charge' if manual else 'battery_ai'
    if not manual and not cfg['enabled']['battery_ai']:
        return Decision(mode,False,'Vypnuto'),{}
    if blocked:
        return Decision(mode,False,blocked),{}
    if manual and (not within(value(s,historical_ref.SOC,t,300),0,100) or value(s,historical_ref.SOC,t,300)>=p['charge_target']):
        return Decision(mode,False,'Cíl dosažen nebo nedostupné SOC'),{}
    # Reference calculates the actual register intent, not just economic windows.
    # Do not mutate physical state or reuse its live recovery journal during calculation.
    db=copy.deepcopy(mem.get('battery_ref',{}))
    result=historical_ref.plan({'states':s,'now':t,'command':'tick','ai':plan or None,'charge_model':model},db)
    mem['battery_ref']=db
    actions={a['entity']:a['value'] for a in result.get('actions',[]) if a['entity'] in historical_ref.CONTROLS+historical_ref.TIMES or a['entity']==EXPORT}
    if result.get('command')=='sale_start' and db.get('sale'):
        owned=db['sale'];actions.update({LOW:owned['min'],EXPORT:owned['power'],ZAPPI:'Stopped'})
    requested=bool(actions or result.get('phase') not in ('idle',None) or result.get('sale_owned'))
    return Decision(mode,requested,result.get('status','Bez požadavku'),('deye',) if requested else (),actions),result


class ReadExecutor:
    __slots__=('async_add_executor_job',)
    def __init__(self,parent):
        self.async_add_executor_job=parent.hass.async_add_executor_job

class SimulatedLive(Live):
    hypothetical=True

    def __init__(self,parent,plan,t):
        self.parent=parent
        self.co=parent.co
        self.hass=ReadExecutor(parent)  # intentionally no HA services
        self.error=''
        self.status='Hypotetický běh'
        self.corrupt=False
        self.pending=None
        self.preview=None
        self.generation=0
        self._restore_retry={}
        self._native_decision=None
        self.overlay={}
        self.cycle_commands=[]
        self.settings_snapshot=copy.deepcopy(parent.settings())
        self.mapping_snapshot=copy.deepcopy(parent.co.journal.options)
        self.data=dict(version=VERSION,mode='LIVE',native=True,settings=self.settings_snapshot,
                       mode_config=parent.mode_config(),phase='idle',snapshot={},done=[],
                       plan=copy.deepcopy(plan),plan_id=digest([plan,self.settings_snapshot,parent.mode_config()]),
                       run_id=digest(['hypothetical',t,plan]),device_registers=aliases(parent.co.journal.options),
                       native_memory={},adaptive_runtime={})

    def raw(self):
        raw=copy.deepcopy(self.parent.raw())
        # A hypothetical register command is visible only after a NEW genuine
        # report of that register. Never advance reported times or synthesize sensors.
        for entity,(value,sent) in self.overlay.items():
            row=raw.get(entity)
            if row is not None and type(row.get('reported')) in (int,float) and row['reported']>sent:
                row['state']=str(value)
                row['hypothetical_register']=True
        return raw

    async def persist(self):
        self.data['pending']=copy.deepcopy(self.pending)  # memory only

    async def event(self,kind,**data):
        # Record actual proposal/decision, never claim a physical confirmation.
        if kind=='command':
            self.cycle_commands.append(dict(entity=data.get('entity'),value=data.get('value'),restore=bool(data.get('restore'))))
        return await self.parent.event(kind,**dict(data,mode='SIM',phase=self.data['phase'],
                 plan_id=self.data.get('plan_id'),run_id=self.data.get('run_id'),
                 hypothetical=True,physical_confirmed=False))

    async def notify_phone(self,title,message):
        return await self.event('hypothetical_notification',title=title,message=message)

    async def deliver(self,entity,value,restoring=False):
        if entity not in set(CONTROLS)|{ZAPPI}:raise ValueError('Unknown hypothetical register')
        # No HA call and no physical checkpoint. Shared send() still runs every
        # safety/ownership/last-minute check before reaching this transport.
        self.overlay[entity]=(value,time.time())

    def report(self):
        action=self.data.get('action') or {}
        owners=action.get('owners',[])
        cfg=self.mode_config()
        return dict(mode='SIM',hypothetical=True,physical_confirmed=False,
                    hypothetical_mode=self.data['mode'],phase=self.data['phase'],
                    owner=owners[0] if owners else None,selected=list(owners),
                    decisions=[dict(mode=k,requested=k in owners,reason=self.status if cfg['enabled'][k] else 'Vypnuto') for k in MODES],
                    commands=copy.deepcopy(self.cycle_commands),blocked=[],
                    native_preview=dict(owners=list(owners),reason=self.status,commands=[dict(entity=k,value=v) for k,v in action.get('values',{}).items()],safety_errors=[]),
                    restore_intent=copy.deepcopy(self.data.get('snapshot',{})),
                    hypothetical_pending=copy.deepcopy(self.pending),
                    hypothetical_registers={k:v[0] for k,v in self.overlay.items()},
                    plan=copy.deepcopy(self.data.get('plan',{})),plan_id=self.data.get('plan_id'),
                    adaptive_status=self.data.get('adaptive_status'),deviation=self.deviation_status(),
                    replan_pending=self.data.get('adaptive_runtime',{}).get('manual_request') is not None,
                    replan_result=self.data.get('adaptive_runtime',{}).get('manual_result'),error=self.error)


from energie_ai_sim.mode_coordinator import *
class Coordinator:
    def __init__(self):self.memory={};self.last=None
    def evaluate(self,s,t,cfg,plan,model,mode,raw=None,opts=None,settings=None):
        cfg=clean(cfg);s=inject(s,t,cfg,mode=='STOP');h=historical_ref.hdo_info(s,t)
        if mode!='SIM':
            restore=self.memory.get('hypothetical_baseline',{});self.memory={}
            return {'restore_intent':restore if mode=='STOP' else {},'mode':mode,'owner':None,'decisions':[Decision(k,False,'STOP' if mode=='STOP' else 'SIM neaktivní v LIVE').public() for k in MODES],'commands':[],'reference':{},'blocked':[]}
        m=self.memory
        if m.get('config')!=cfg:
            prior=m.get('hypothetical_baseline',{});m.clear();m.update(config=copy.deepcopy(cfg),hypothetical_baseline=prior)
        if t<m.get('last_time',t) or t-m.get('last_time',t)>120:m.clear();m['config']=copy.deepcopy(cfg)
        m['last_time']=t
        dec=intents(s,t,h,cfg,m)
        # Sale requires exclusive device ownership; car can coexist with house protection, not grid charge above 3 kW.
        chosen=[];blocked=[];commands={};owner=None
        def take(d):
            nonlocal owner
            chosen.append(d.mode)
            if owner is None:owner=d.mode
            for e,v in d.commands.items():
                if e in commands and commands[e][0]!=v:raise ValueError('Konflikt '+e)
                commands[e]=(v,d.mode)
        priority=priority_matrix.resolve({k:dec[k].requested for k in ('manual_sale','auto_grid','auto_fve','auto_nt','house_nt')})
        if priority['primary']=='manual_sale':
            take(dec['manual_sale']);m.setdefault('sale_started',t)
        else:
            k=priority['car']
            if k:
                guard=energy_coordination.prepare(m.setdefault('coordination',{}),s,t,{'auto_grid':'Grid','auto_fve':'FVE','auto_nt':'NT'}[k])
                if guard.get('allowed'):
                    take(dec[k]);m['previous_car']=k
                else:blocked.append({'mode':k,'reason':guard['reason']})
            if not any(k.startswith('auto_') for k in chosen):m.pop('previous_car',None)
            if dec['house_nt'].requested:take(dec['house_nt'])
        auto_pending=any(dec[k].requested for k in ('auto_nt','auto_fve','auto_grid'))
        # Inject a reservation so the reference battery controller can limit its own intent.
        blocked_battery='Přednost ručního prodeje' if 'manual_sale' in chosen else 'Auto – čekám na bezpečné předání výkonu' if auto_pending else 'Přednost ochrany domácnosti NT' if 'house_nt' in chosen else ''
        bd,reference=historical_battery_evaluate(s,t,h,cfg,m,plan,model,blocked_battery)
        dec[bd.mode]=bd
        for k in ('manual_charge','battery_ai'):
            dec.setdefault(k,Decision(k,False,'Čekám na časové okno' if cfg['enabled'][k] else 'Vypnuto'))
        if bd.requested:take(bd)
        for d in dec.values():
            if d.requested and d.mode not in chosen and not any(b['mode']==d.mode for b in blocked):blocked.append({'mode':d.mode,'reason':'Přednost '+str(owner)})
        result={'mode':'SIM','owner':owner,'selected':chosen,'decisions':[dec[k].public() for k in MODES],'commands':[{'entity':e,'value':v,'owner':k} for e,(v,k) in commands.items()],'reference':reference,'blocked':blocked}
        # Exact native gateway proposal, evaluated on real registers, never on a fictitious readback.
        if raw is not None and opts is not None and settings is not None:
            from energie_ai_sim import native_runtime as native
            try:
                shadow=m.setdefault('native_preview',{})
                proposal,why=native.desired(raw,t,opts,cfg,settings,plan,shadow)
                prior=m.setdefault('hypothetical_baseline',{})
                now_values=(proposal or {}).get('values',{})
                result['restore_intent']={e:v for e,v in prior.items() if e not in now_values}
                m['hypothetical_baseline']={e:prior.get(e,state(raw,e)) for e in now_values if e in raw}
                result['native_preview']={'owners':(proposal or {}).get('owners',[]),'reason':why,'commands':[{'entity':e,'value':v} for e,v in now_values.items()], 'safety_errors':native.errors(raw,t,opts,cfg,True)}
            except (KeyError,ValueError,TypeError) as exc:result['native_preview']={'reason':'Chybí ověřený fyzický profil: '+str(exc),'commands':[],'owners':[],'safety_errors':['Nedostupné registry']}
        self.last=result;return result
