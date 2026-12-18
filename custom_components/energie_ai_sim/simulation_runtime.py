"""The same native state machine with a strictly non-physical effect adapter.

Only register readback can be hypothetical; source timestamps, SOC, BMS,
HDO, power, alarms, plug and prices always come from HA. The shadow has no
service transport, no physical recovery file and no learning/ledger writes.
Its internal LIVE flag selects the shared state machine, never HA execution.
"""
import copy
import time
import sqlite3
from .live import Live, CONTROLS, ZAPPI, valid_plan, digest, VERSION
from . import native_runtime as native
from .device_profile import aliases
from .automation_modes.common import MODES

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


def waiting(parent,reason,blockers=()):
    cfg=parent.mode_config()
    return dict(mode='SIM',hypothetical=True,physical_confirmed=False,phase='idle',
                owner=None,selected=[],decisions=[dict(mode=k,requested=False,reason=reason if cfg['enabled'][k] else 'Vypnuto') for k in MODES],
                commands=[],blocked=[dict(mode='controller',reason=x) for x in blockers],
                native_preview=dict(owners=[],reason=reason,commands=[],safety_errors=list(blockers)),restore_intent={})


async def simulation_step(parent):
    journal=parent.co.journal
    t=time.time()
    cfg=parent.mode_config()
    shadow=parent.simulator
    if shadow is not None and (shadow.settings_snapshot!=parent.settings() or shadow.mapping_snapshot!=journal.options or shadow.mode_config()['parameters'].get('battery_ai_policy','manual')!=cfg['parameters'].get('battery_ai_policy','manual')):
        await parent.event('simulation_reset',reason='Změna konfigurace; hypotetická transakce zahozena',hypothetical=True)
        parent.simulator=shadow=None
    if shadow is None:
        raw=parent.raw()
        blockers=parent.health_errors()
        if not parent.native_profile():blockers=[*blockers,'Samostatný profil není aktivní']
        if getattr(parent.co,'configuration_pending',False):blockers=[*blockers,'Konfigurace se mění']
        blockers=[*blockers,*native.errors(raw,t,journal.options,cfg,True)]
        if blockers:
            journal.simulation_context=waiting(parent,'; '.join(dict.fromkeys(blockers)),blockers)
            parent.status='SIM – '+journal.simulation_context['native_preview']['reason']
            return
        # Use the same initial-plan factory as LIVE approval, not the independently
        # refreshed monitoring candidate. Throttle failed attempts without inventing inputs.
        last=getattr(parent,'_simulation_plan_attempt',None)
        if last is not None and 0<=t-last<30:return
        parent._simulation_plan_attempt=t
        try:
            from .daily_plan import restored, confirmed
            saved=await restored(parent,t)
            preview={'plan':saved[0]} if saved else await parent.hass.async_add_executor_job(journal.activation_preview,raw,t,copy.deepcopy(journal.options),parent.settings(),cfg)
        except (ValueError,TypeError,KeyError,TimeoutError,OverflowError,OSError,sqlite3.Error) as exc:
            journal.simulation_context=waiting(parent,str(exc),[str(exc)])
            parent.status='SIM – '+str(exc)
            return
        shadow=SimulatedLive(parent,preview['plan'],t)
        if saved:
            shadow.data['plan_id']=saved[1]
        elif cfg['enabled']['battery_ai']:
            await confirmed(shadow)
        parent.simulator=shadow
        parent._simulation_plan_attempt=None
        await shadow.event('simulation_started',plan=preview['plan'])
    previous=shadow.mode_config()
    if cfg['enabled']['battery_ai'] and not previous['enabled']['battery_ai'] and not valid_plan(shadow.data.get('plan',{}),t):
        # Do not silently authorize AI in the middle of a hypothetical transaction.
        if shadow.data.get('snapshot') or shadow.pending:
            cfg=copy.deepcopy(cfg);cfg['enabled']['battery_ai']=False
        else:
            parent.simulator=None;parent._simulation_plan_attempt=None
            await parent.event('simulation_reset',reason='Nově povolená AI vyžaduje počáteční plán',hypothetical=True)
            journal.simulation_context=waiting(parent,'Čekám na nový plán AI')
            return
    shadow.data['mode_config']=copy.deepcopy(cfg)
    if previous['enabled']['manual_sale']!=cfg['enabled']['manual_sale']:
        for k in ('sale_started','sale_done'):shadow.data['native_memory'].pop(k,None)
    shadow.cycle_commands=[]
    try:
        # Exact same phases, decisions, restore paths, gates and adaptive runtime.
        await shadow.tick()
        if not shadow.data.get('snapshot') and shadow.data.get('phase')=='idle' and not shadow.pending:
            shadow.overlay.clear()
    except Exception as exc:
        shadow.error=str(exc)
        shadow.status='Hypotetický STOP: '+str(exc)
        shadow.data['mode']='STOP'
        shadow.data['phase']='restore' if shadow.data.get('snapshot') else 'idle'
        await shadow.event('error',reason=shadow.error)
    journal.simulation_context=shadow.report()
    parent.status='SIM – '+shadow.status

async def request_recalculation(parent,t,request_id=None):
    """Queue the same adaptive request; a blocked SIM still permits a read-only candidate."""
    if parent.data['mode']!='SIM' or parent.data.get('snapshot') or parent.pending or parent.corrupt or parent.error:
        raise ValueError('Ruční přepočet SIM pouze bez fyzické obnovy')
    shadow=parent.simulator
    if shadow is not None and shadow.data['mode']=='LIVE' and shadow.mode_config()['enabled']['battery_ai']:
        from .adaptive_runtime import request_manual
        await request_manual(shadow,t,request_id)
        parent.co.journal.simulation_context=shadow.report()
        return True
    if shadow is not None and not shadow.data.get('snapshot') and not shadow.pending:
        parent.simulator=None
    parent._simulation_plan_attempt=None
    return False
