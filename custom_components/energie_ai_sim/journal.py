"""Private SQLite journal and independent learned model."""
from .const import VERSION
import csv, io, json, logging, os, shutil, sqlite3, threading, zipfile, zlib
from contextlib import closing
from pathlib import Path
from .compare import *
from .monitoring import validity,record_events,evaluate,get,put
from .adapter import prepare,summer,MAPPED
from .engine import ai_engine,energy_forecast,energy_charge,site_stats,energy_accounts
from .live import atomic,own_states,trusted_prices
from .mode_coordinator import Coordinator, inject, DEFAULT as MODE_DEFAULT
from .data_backup import recover_interrupted
from .runtime_audit import write_log_archive,export_path,EXPORT_LOCK,redact
LOG=logging.getLogger(__name__)
def pack(x):return zlib.compress(encode(x),3)
def unpack(x):return json.loads(zlib.decompress(x))
class Journal:
    def __init__(self,base,options):
        self.base=Path(base)
        self.folder=self.base/'energie_ai_sim_data'
        self.path=self.folder/'comparison.sqlite'
        self.options=options
        self.lock=threading.Lock()
        self.export_lock=threading.Lock()
        self.soc_at_plan=None
        self.force=True
        self.plan={}
        self.key=None
        self.source='—'
        self.last_export=''
        self.runtime_mode='SIM'
        self.local_settings=None
        self.live_action='idle'
        self.live_context={}
        self.simulation_context={}
        self.live_plan=None
        self.export_alert_state=None
        self.model_path=self.folder/'learned_model.json'
        self.mode_config=copy.deepcopy(MODE_DEFAULT)
        self.mode_coordinator=Coordinator()
        self.storage=None
        self.revisions=None
        self.config_revision=None
        self.config_cache=None
        self.storage_fault=None
        self.restore_fault=None
        try:recover_interrupted(self)
        except Exception as exc:
            # A broken data-restore marker must not hide an independent physical recovery.
            self.restore_fault='Nedokončená obnova dat: '+str(exc)
            self.storage_fault=self.restore_fault
            LOG.exception('Datový rollback nedokončen; fyzická obnova zůstává dostupná')
        try:
            from .storage_runtime import active_storage
            self.storage=active_storage(self.folder)
        except (OSError,ValueError,sqlite3.Error) as exc:self.storage_fault=self.restore_fault or str(exc)
    def mode_settings_fallback(self):
        from .live import DEFAULT
        if not self.options.get('paired',True):return {**DEFAULT,**{k:v for k,v in self.options.items() if k in DEFAULT}}
        return DEFAULT
    def connect(self):
        self.folder.mkdir(exist_ok=True)
        if shutil.disk_usage(self.folder).free<512*1024**2:raise OSError('Méně než 512 MiB volného místa')
        from .migration import migrate_database
        from .runtime_audit import RuntimeAudit
        from .storage_runtime import GUARD,ACTIVE
        from .storage import Storage,validate_schema
        active=self.storage is not None or (self.folder/GUARD).exists()
        # A failed activation/restore must never turn monitoring into legacy initialization.
        if self.storage_fault or self.restore_fault:
            raise OSError(self.storage_fault or self.restore_fault)
        if self.path.is_symlink() or (self.folder/GUARD).is_symlink():
            self.storage_fault='Neplatná cesta SQLite nebo aktivačního markeru'
            raise OSError(self.storage_fault)
        try:
            c=sqlite3.connect(self.path.resolve().as_uri()+'?mode=rw',uri=True,timeout=10) if active else sqlite3.connect(self.path,timeout=10)
        except (OSError,sqlite3.Error) as exc:
            if active:self.storage_fault='Aktivní SQLite nelze otevřít: '+str(exc)
            raise
        try:
            if active:
                validate_schema(c)
                row=c.execute('SELECT manifest_hash FROM migration_state WHERE name=?',(ACTIVE,)).fetchone()
                if not row or Storage.get(c,row[0]).get('activation')!='active':
                    raise ValueError('Aktivní SQLite nemá platný aktivační marker')
                if self.storage is None:
                    raise ValueError('Aktivní SQLite není připojena; znovu načti integraci')
            result=migrate_database(c,self.folder)
            if result:
                (getattr(self,'audit',None) or RuntimeAudit(self.base)).write('database_migration_complete',**result)
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('PRAGMA foreign_keys=ON')
            if self.storage is not None:c.execute('PRAGMA synchronous=FULL')
        except Exception as exc:
            c.close()
            if active:self.storage_fault='Aktivní SQLite: '+str(exc)
            LOG.exception('Migrace SQLite selhala')
            (getattr(self,'audit',None) or RuntimeAudit(self.base)).write('database_migration_error','ERROR',error=str(exc))
            raise
        return c
    def model(self,db=None):
        if self.storage is not None:
            from .storage_runtime import load_model
            try:
                value=load_model(self.storage,db)
                return (value,'Vlastní naučený model SQLite') if value is not None else ({},'Vlastní model – výchozí')
            except (OSError,ValueError,sqlite3.Error,KeyError):return {},'Vlastní model nedostupný – bez přepsání'
        if self.model_path.exists():
            try:
                from .model_store import read_model
                m=read_model(self.model_path)
                return m,'Vlastní naučený model 1.1'
            except (OSError,ValueError):return {},'Vlastní model nedostupný – bez přepsání'
        return {},'Vlastní model – výchozí'
    def planning_model(self,settings,cfg,t,opts=None):
        """One coherent physical/preference read; calculation copy, never learned physically."""
        if self.storage is None:return self.model()
        from .preference_runtime import safe_evidence,attach
        with self.storage.transaction() as db:
            physical,source=self.model(db)
            evidence=safe_evidence(db,settings,self.options if opts is None else opts,cfg,t)
            from .charge_preference import snapshot,attach as attach_interval
            return attach_interval(attach(physical,evidence),snapshot(db,self.options if opts is None else opts,cfg,t)),source

    def record_calculation(self,record):
        """Independent transaction; not called by read-only preview."""
        from .planning_history import new_id,write_run
        record=redact(dict(record,calculation_id=record.get('calculation_id') or new_id(),config_revision=record.get('config_revision',self.config_revision),version=VERSION))
        if self.storage is not None:
            with self.storage.transaction(write=True) as db:write_run(db,record)
        else:
            with closing(self.connect()) as c,c:
                c.execute('INSERT INTO snapshots VALUES(?,?,?)',(record['calculation_id'],record['now'],pack(record)))

    def finish_calculation(self,ident,status,at,reason,result=None,request_id=None,daily=None):
        if self.storage is not None:
            from .planning_history import finish_run,finish_manual_requests
            with self.storage.transaction(write=True) as db:
                finish_run(db,ident,status,at,reason,result)
                if daily and status=='accepted':
                    from .daily_plan import write_record
                    write_record(db,*daily)
                if request_id and status=='accepted':
                    finish_manual_requests(db,request_id,'completed',at,reason,dict(calculation_id=ident,plan_id=(result or {}).get('plan_id')))

    def finish_manual_request(self,request_id,status,at,reason):
        if self.storage is not None and request_id:
            from .planning_history import finish_manual_requests
            with self.storage.transaction(write=True) as db:finish_manual_requests(db,request_id,status,at,reason)

    def request_candidate(self,raw,t,settings,modes,request_id,status='requested',reason=None):
        """Persist the explicit click before scheduling any calculation."""
        with self.lock:
            self.record_calculation(dict(calculation_id=request_id,request_id=request_id,trigger='manual_candidate_request',now=t,mode=self.runtime_mode,inputs=raw,settings=settings,mode_config=modes,options=self.options,model=self.model()[0],status=status,reason=reason))
            if status!='requested':return
            self.candidate_requests=[*getattr(self,'candidate_requests',[]),request_id]
            self.force=True

    def cancel_candidate(self,request_id,at,reason):
        with self.lock:
            self.finish_calculation(request_id,'failed',at,reason)
            self.candidate_requests=[x for x in getattr(self,'candidate_requests',[]) if x!=request_id]

    def audited_preview_plan(self,raw,t,settings,mode_config):
        """Explicit UI request; pure preview_plan remains without side effects."""
        with self.lock:
            if (self.folder/'restore_pending.json').exists():raise RuntimeError('Probíhá obnova dat')
            from .planning_runtime import candidate
            model,source=self.planning_model(settings,mode_config,t)
            record=dict(trigger='ui_preview',now=t,mode=self.runtime_mode,inputs=raw,options=self.options,settings=settings,mode_config=mode_config,model=model)
            trace=[]
            try:plan,_=candidate(raw,t,self.options,mode_config,settings,model,trace)
            except Exception as exc:
                self.record_calculation(dict(record,variants=trace,status='rejected',error=str(exc)));raise
            self.record_calculation(dict(record,plan=plan,variants=trace,status='candidate',accepted=True))
            return {'created':t,'source':source,'plan':plan}

    def preview_plan(self, raw, t, settings, mode_config):
        """Independent read-only snapshot for UI. Never an activation preview."""
        with self.lock:
            if (self.folder/'restore_pending.json').exists():raise RuntimeError('Probíhá obnova dat')
            from .planning_runtime import candidate
            model,source=self.planning_model(settings,mode_config,t)
            plan,_=candidate(raw,t,self.options,mode_config,settings,model)
            return {'created':t,'source':source,'plan':plan}

    def activation_preview(self,raw,t,opts,settings,mode_config):
        """One shared initial plan, under the same model-read lock."""
        with self.lock:
            if (self.folder/'restore_pending.json').exists():raise RuntimeError('Probíhá obnova dat')
            from .planning_runtime import initial_plan
            model=self.planning_model(settings,mode_config,t,opts)[0]
            record=dict(trigger='activation_preview',now=t,mode=self.runtime_mode,inputs=raw,options=opts,settings=settings,mode_config=mode_config,model=model)
            trace=[]
            try:result=initial_plan(raw,t,opts,mode_config,settings,model,trace)
            except Exception as exc:
                self.record_calculation(dict(record,variants=trace,error=str(exc),accepted=False));raise
            self.record_calculation(dict(record,result=result,variants=trace,status='candidate',accepted=True))
            return result

    def observe_export_limit(self,raw,t):
        from .export_guard import observe
        with self.lock,closing(self.connect()) as c,c:
            prior=get(c,'contract_export_limit',self.export_alert_state)
            result=observe(raw,t,self.options,prior)
            saved=dict(result,transition=None)
            if saved!=prior:put(c,'contract_export_limit',saved)
        self.export_alert_state=saved
        return result

    def tick(self,s,t,events=(),physical=None):
        with self.lock,closing(self.connect()) as c,c:
            if (self.folder/'restore_pending.json').exists():raise RuntimeError('Probíhá obnova dat')
            requests=list(getattr(self,'candidate_requests',[]))
            calculation_id=None
            raw=copy.deepcopy(s)
            notes=prepare(s,t,self.options)
            s=normalize(s)
            planning=own_states(raw,t,self.options,self.local_settings,self.mode_config) if self.local_settings else dict(s,**{STOP:{'state':'off'}})
            if not self.options.get('paired',True):planning=inject(planning,t,self.mode_config)
            b,h,prices,spot,errors=inputs(planning,t)
            prices=trusted_prices(planning,t)
            spot=prices.get(dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat())
            if spot is None and not any('čtvrthodinová cena' in e for e in errors):errors.append('Chybí aktuální ověřená čtvrthodinová cena')
            model,source=self.model(c)
            planning_model=copy.deepcopy(model)
            if self.storage is not None:
                from .preference_runtime import safe_evidence,attach
                planning_model=attach(model,safe_evidence(c,self.local_settings,self.options,self.mode_config,t))
                from .charge_preference import snapshot as interval_snapshot,attach as attach_interval
                planning_model=attach_interval(planning_model,interval_snapshot(c,self.options,self.mode_config,t))
            # Observe real inputs in both SIM and LIVE; never learn from a fictitious simulation action.
            if self.runtime_mode!='STOP' and not self.options.get('paused') and 'bez přepsání' not in source:
                try:
                    from .recorder_learning import update_history
                    update_history(self.base,model,t,self.options)
                    # Only physical meter values and local configuration. Extra
                    # register readings must not resurrect rejected mapped sensors.
                    learning={**{k:v for k,v in (physical or {}).items() if k.startswith(('number.','select.','switch.'))},**planning}
                    from .engine import price_statistics
                    price_statistics.observe(model,prices,t)
                    ai_engine.learning(model,learning,t);energy_forecast.update(model,learning,t);ai_engine.capacity_sample(model,learning,t)
                    # Passive charging observations must come from real measured power, never SIM commands.
                    from .engine.learning_quality import physical as reading
                    bp=reading(s,n.BP,t,('W',),-100000,-100)
                    tariff=raw.get(n.NT,{})
                    confirmed=(tariff.get('state')=='on' and 0<=t-n.number(tariff.get('reported'),-1e20)<=180 and state(s,n.NT)=='on' and bp is not None)
                    # Real charge observations in SIM are permitted only when
                    # actual physical reports and registers independently prove the flow.
                    confirmed=confirmed and energy_charge.physical_grid_charge(learning,t)
                    energy_charge.observe(model,learning,t,confirmed,hdo=h if self.options.get('hdo_source')!='manual' else None)
                    energy_charge.test_observe(model,learning,t,confirmed)
                    if self.storage is not None:
                        from .storage_runtime import store_model
                        store_model(self.storage,model,c)
                    else:atomic(self.model_path,model)
                except (OSError,ValueError,TypeError,KeyError):LOG.exception('Samostatné učení selhalo; původní 2.x beze změny')
            errors.extend(validity(s,t,h,prices))
            record_events(c,events,self.options.get('paired',True) and not self.options.get('paused'))
            if self.options.get('paired',True) and state(s,n.ENABLE)!='on':notes.append('Automatika baterie 2.x není potvrzena jako zapnutá. Porovnání se týká pouze plánů.')
            if self.options.get('paused') or self.runtime_mode=='STOP':errors.insert(0,'STOP simulace')
            ref=reference(s,t)
            period=60*self.options.get('minutes',5)
            from .solar_forecast import signature as solar_signature
            key=digest([int(t//period),int(t//900),state(s,n.NT),prices,solar_signature(planning,t),[(max(int(t//900)*900,w['start']) if w['start']>t else 0,w['end']) for w in h.get('windows',[])],round(b['bms_kw'] or 0,2),bool(b['bms_kw']),b['soc'],car.planning_priority({},s,t),
                        {k:state(planning,k) for k in planning if k.startswith(('input_number.','input_select.','input_boolean.','input_datetime.'))}])
            if errors:
                if self.storage is not None and (requests or ((self.force or key!=self.key) and getattr(self,'last_rejected_key',None)!=key)):
                    from .planning_history import write_run,new_id
                    calculation_id=new_id()
                    write_run(c,redact(dict(calculation_id=calculation_id,request_id=requests[0] if requests else None,related_request_ids=requests,trigger='manual_candidate' if requests else 'candidate_tick',attempted=False,now=t,mode=self.runtime_mode,config_revision=self.config_revision,settings=self.local_settings,mode_config=self.mode_config,options=self.options,states=planning,model=planning_model,previous_plan=self.plan,accepted=False,reason=' · '.join(errors),errors=errors)))
                    self.last_rejected_key=key
                self.source='Výpočet pozastaven'
                # Retain the last candidate for presentation; never authorize it.
                self.plan={}
                self.force=True
            elif requests or self.force or key!=self.key or action(self.plan,t)!=action(self.plan,getattr(self,'last_tick',t)) or t-self.plan.get('created',0)>=period:
                from .planning_history import new_id
                calculation_id=new_id()
                previous_plan=copy.deepcopy(self.plan)
                self.soc_at_plan=b['soc']
                self.source=source
                trace=[]
                try:
                    self.plan=calculate(planning,t,planning_model,h,prices,trace)
                    if not self.plan.get('windows'):errors.append(self.plan.get('reason') or 'Plán bez oken')
                except Exception as exc:
                    LOG.exception('Výpočet simulace selhal')
                    self.plan={}
                    errors.append('Chyba výpočtu '+type(exc).__name__)
                self.key=key
                self.last_rejected_key=None
                self.force=True
                snap=redact(dict(calculation_id=calculation_id,request_id=requests[0] if requests else None,related_request_ids=requests,trigger='manual_candidate' if requests else 'candidate_tick',attempted=True,variants=trace,mode=self.runtime_mode,config_revision=self.config_revision,settings=self.local_settings,mode_config=self.mode_config,previous_plan=previous_plan,options=self.options,states=planning,model=planning_model,plan=self.plan,now=t,version=VERSION,errors=errors))
                self.sid=digest(snap)
                c.execute('INSERT OR IGNORE INTO snapshots VALUES(?,?,?)',(self.sid,t,pack(snap)))
                if self.storage is not None:
                    from .planning_history import write_run
                    write_run(c,dict(snap,accepted=not bool(errors),reason=' · '.join(errors) or 'Kandidát vypočten'))
                for w in self.plan.get('windows',[]):
                    if n.number(w.get('end_soc')) is not None and w['end']>t:
                        c.execute('INSERT OR IGNORE INTO forecasts VALUES(?,?,?,?,NULL,NULL)',(self.sid+':'+str(w['end']),t,w['end'],w['end_soc']))
                self.force=bool(errors)
            self.last_tick=t
            p=self.plan
            if not p and not errors:errors.append('Čekám na výpočet')
            rid=digest(ref) if ref else None
            if rid:c.execute('INSERT OR IGNORE INTO snapshots VALUES(?,?,?)',(rid,t,pack(dict(legacy=ref))))
            r=row(s,t,b,h,spot,p,ref,' · '.join(errors),self.source)
            if not self.options.get('paired',True):r['stop']='samostatný profil'
            r.update(learning_history=model.get('history_status'),notes=notes,vehicle_soc=measured(s,MAPPED['carsoc'],t),wallbox=state(s,MAPPED['wallstatus']),plug=state(s,MAPPED['plug']),water=None,heater_kw=None,surplus_kw=None)
            r.update(plan_id=getattr(self,'sid',None) if p else None,legacy_id=rid,
                     reason=p.get('reason'),guard=policy.runtime_block(p,planning,prices,t) if p else '',
                     soc_reported=s.get(n.SOC,{}).get('reported'))
            r['profile_id']=digest([self.options,self.local_settings,self.mode_config])
            # The async shared controller is the sole source of SIM actions.
            # No second arbitration, hypothetical state or synthetic measurement in Journal.
            r['automation_sim']=copy.deepcopy(self.simulation_context) if self.runtime_mode=='SIM' else {'mode':self.runtime_mode,'commands':[],'decisions':[],'blocked':[]}
            r['input_quality']={k:{'state':raw.get(k,{}).get('state'),'reported':raw.get(k,{}).get('reported'),'unit':raw.get(k,{}).get('attributes',{}).get('unit_of_measurement')} for k in (n.SOC,n.NT,n.DUR,n.HDO_VALID,n.HDO_SCHEDULE,PRICE,*POWER.values(),MAPPED['plug'],MAPPED['wallstatus'])}
            live=copy.deepcopy(self.live_context)
            approved=self.live_plan
            if approved and approved['id']==live.get('plan_id'):
                c.execute('INSERT OR IGNORE INTO snapshots VALUES(?,?,?)',(approved['id'],t,pack(dict(approved_live=approved))))
                if self.runtime_mode=='LIVE' and live.get('mode')=='LIVE' and not self.options.get('paused') and 'bez přepsání' not in source:
                    from .engine.energy_adaptive import soc_observe
                    from .engine.adaptive_policy import evidence_context
                    if soc_observe(model,planning,approved.get('plan',{}),t,evidence_key=evidence_context(self.options,self.local_settings)) is not None:
                        if self.storage is not None:
                            from .storage_runtime import store_model
                            store_model(self.storage,model,c)
                        else:atomic(self.model_path,model)
                for w in approved.get('plan',{}).get('windows',[]):
                    if n.number(w.get('end_soc')) is not None and w['end']>t:
                        c.execute('INSERT OR IGNORE INTO forecasts VALUES(?,?,?,?,NULL,NULL)',(approved['id']+':'+str(w['end']),t,w['end'],w['end_soc']))
            r.update(live_plan_id=live.get('plan_id'),live_run_id=live.get('run_id'),
                     live_phase=live.get('phase'),live_status=live.get('status'),
                     live_error=live.get('error'),live_target=live.get('target'),
                     live_kw=live.get('kw'),live_action=live.get('action'),live_owners=live.get('owners',[]),
                     live_recovery_pending=live.get('recovery_pending'),
                     price_reported=raw.get(PRICE,{}).get('reported'),
                     hdo_reported=raw.get(n.HDO_SCHEDULE,{}).get('reported'))
            r['live_owner']=state(raw,'sensor.energie_vlastnik_deye')
            if live.get('phase')=='run' and live.get('mode')=='LIVE' and live.get('kw') is not None:
                actual_kw=(-r['battery'] if r['battery'] is not None else None) if live.get('action') in ('charge','charge_car') else (-r['grid'] if r['grid'] is not None else None)
                r['live_measured_kw']=actual_kw
                r['live_delta_kw']=round(actual_kw-live['kw'],4) if actual_kw is not None else None
            # Actual site meter accounting is independent of the controller's hypothetical plan.
            # Never attribute SIM observations to the native LIVE trading ledger.
            def info(e):return s.get(e,{})
            site=get(c,'site_ledger',{})
            energy=get(c,'live_ledger',{})
            from .actual_energy import observation,update_flows,tariff_source,meter_scope,statistics as energy_statistics
            observed=observation(s,t,self.options,live,approved,self.runtime_mode)
            observed['house_capacity_kwh']=ai_engine.cfg(planning,'kapacita',50)
            r['actual_energy']=observed
            try:
                sample=dict(time=t,energy_evidence=observed,grid_w=state(s,POWER['grid']),grid_unit=info(POWER['grid']).get('attributes',{}).get('unit_of_measurement'),grid_reported=info(POWER['grid']).get('reported'),tariff=state(s,n.NT),tariff_reported=info(n.NT).get('reported'),tariff_changed=info(n.NT).get('changed'),schedule=info(n.HDO_SCHEDULE).get('attributes',{}).get('schedule'),schedule_expiry=state(s,n.HDO_VALID),nt=state(planning,'input_number.nt_baterie_nakup_cena'),vt=state(planning,'input_number.energie_bilance_cena_vt'),sell=state(s,PRICE),sell_unit=info(PRICE).get('attributes',{}).get('unit_of_measurement'),sell_reported=info(PRICE).get('reported'),sell_attrs=dict(prices,unit_of_measurement='Kč/MWh'))
                tariff_evidence=site_stats.sample(sample)
                observed['tariff']={'on':'NT','off':'VT'}.get(tariff_evidence['tariff'])
                observed['tariff_source']=tariff_source(raw,tariff_evidence,self.options)
                observed['spot_kc_kwh']=tariff_evidence['sell']
                update_flows(site,observed)
                site_stats.update(site,sample)
                put(c,'site_ledger',site)
                mode=live.get('action') if self.runtime_mode=='LIVE' and live.get('mode')=='LIVE' and live.get('phase')=='run' and live.get('run_id') and not live.get('error') else 'idle'
                if mode=='charge_car':mode='charge'
                if mode not in ('charge','sell'):mode='idle'
                # During non-LIVE periods track inventory as unknown cost basis, not trade revenue.
                previous_eff=copy.deepcopy(energy.get('physical_efficiency',{}))
                scope=meter_scope(observed)
                energy_accounts.update(energy,planning,t,mode,cap=observed['house_capacity_kwh'],scope=scope,mapping_valid=scope is not None and scope[-1] is not None);put(c,'live_ledger',energy)
                if mode in ('charge','sell') and self.runtime_mode=='LIVE' and not self.options.get('paused') and 'bez přepsání' not in source:
                    from .engine.learning_quality import efficiency_update
                    if efficiency_update(model,previous_eff,energy.get('physical_efficiency',{}),t):
                        if self.storage is not None:
                            from .storage_runtime import store_model
                            store_model(self.storage,model,c)
                        else:atomic(self.model_path,model)
            except (ValueError,TypeError,KeyError,OverflowError):LOG.exception('Výpočet samostatné bilance selhal')
            r['mode']=self.runtime_mode
            r['site_stats']=site_stats.summary(site,t)
            r['trade_stats']=energy_accounts.summary(energy,t)
            # Summary is returned separately rather than duplicating years of
            # cumulative statistics in every compressed physical sample.
            energy_summary=energy_statistics(site,r['trade_stats'],t,observed)
            r['soc_at_plan']=self.soc_at_plan if p else None
            enabled=evaluate(c,s,t,r,p,ref,self.options,errors)
            from .tuv_config import active as tuv_active
            if tuv_active(self.options):
                from .tuv_simulation import refresh as tuv_refresh
                from .tuv_learning import sample as tuv_sample
                try:
                    self.tuv_learning_cache=tuv_sample(c,raw,t,self.options,self.mode_config,self.runtime_mode,getattr(self,'tuv_control_context',{}) or {})
                except (ValueError,TypeError,KeyError):
                    LOG.exception('Učení TUV nedostupné');self.tuv_learning_cache={'available':False}
                try:tuv=tuv_refresh(self,c,planning,t,self.options,self.mode_config,planning_model,h,prices,p if not errors else {})
                except (ValueError,TypeError,KeyError,TimeoutError) as exc:
                    LOG.exception('TUV simulace selhala');self.tuv_cache=None;self.tuv_stability=None
                    tuv=dict(enabled=True,available=False,reason=str(exc))
                r.update(summer='Dvoubojlerový modul – společné řízení a simulace',water=None,heater_kw=None,surplus_kw=None)
                r['tuv']=dict(enabled=True,available=tuv.get('available'),reason=tuv.get('reason'),observation=tuv.get('observation'),created=tuv.get('created'),fve_kwh=tuv.get('fve_kwh'),joint_complete=tuv.get('joint_complete'),run_id=tuv.get('run_id'))
            else:
                self.tuv_cache=None;self.tuv_stability=None;tuv=None
                r.update(summer(s,t,self.options,r))
            if r['summer'].startswith('Možný'):
                start=get(c,'surplus_start',t)
                if start is None or t-get(c,'surplus_last',0)>100 or t<start:start=t
                put(c,'surplus_start',start)
                put(c,'surplus_last',t)
                if t-start<180:r['summer']='Čekám na 3 minuty stabilního přebytku'
            else:put(c,'surplus_start',None)
            if self.options.get('paused') or self.runtime_mode=='STOP':r['sim']=None
            if r['sim']=='Nabíjení' and (r['sim_kw'] or 0)>(b['bms_kw'] or 0)+0.001:
                notes.append('Plánovaný výkon překračuje aktuální BMS. Jde pouze o návrh plánovače.')
            if p and t-p.get('created',t)>0 and not policy.active(p,t):
                self.force=True
            if r['soc'] is not None and 0<=r['soc']<=100:
                stamp=r['soc_reported']
                c.execute('UPDATE forecasts SET observed=?,actual=? WHERE observed IS NULL AND until BETWEEN ? AND ? AND created<?',
                          (stamp,r['soc'],stamp-90,stamp,stamp))
            # Operational evidence is independent of verbosity; only optional trace differs.
            from .diagnostic_policy import sample_record,DEFAULT_LEVEL
            stored=sample_record(r,raw,physical,(self.local_settings or {}).get('logovani',DEFAULT_LEVEL))
            c.execute('INSERT INTO samples(ts,data,matched) VALUES(?,?,?)',(t,pack(redact(stored)),r['match']))
            recent=[unpack(x[0]) for x in c.execute('SELECT data FROM samples WHERE ts>=? ORDER BY ts DESC LIMIT 60',(t-86400,))]
            f=c.execute('SELECT created,until,soc,observed,actual FROM forecasts WHERE observed IS NOT NULL AND observed>=? ORDER BY observed DESC,created DESC LIMIT 1',(t-86400,)).fetchone()
            count,paired,agreement=c.execute('SELECT count(*),count(matched),round(avg(matched)*100,1) FROM samples WHERE ts>=?',(t-86400,)).fetchone()
            r.update(count=count,paired=paired,agreement=agreement,
                     forecast=f,error=round(f[4]-f[2],2) if f else None,export=self.last_export,
                     next_action=next((LABEL.get(w['mode'],w['mode'])+' '+dt.datetime.fromtimestamp(w['start'],n.TZ).strftime('%d.%m. %H:%M') for w in p.get('windows',[]) if w['end']>t and w['mode'] in ('charge','sell')),None))
            earliest=c.execute('SELECT created,until,soc,observed,actual FROM forecasts WHERE until=? AND observed IS NOT NULL ORDER BY created LIMIT 1',(f[1],)).fetchone() if f else None
            r['first_sim_error']=round(earliest[4]-earliest[2],2) if earliest else None
            incidents=[dict(id=i,ts=ts,kind=k,message=m) for i,ts,k,m in c.execute('SELECT id,ts,kind,message FROM incidents ORDER BY ts DESC LIMIT 30')]
            pending=list(c.execute('SELECT id,ts,message FROM incidents WHERE delivered=0 AND ts>=? ORDER BY ts',(t-900,))) if enabled and self.options.get('alerts',True) else []
            r['last_alert']=incidents[0]['message'] if incidents else None
            # Read-only health details collected in the executor, not the HA event loop.
            try:
                files=[x for x in self.folder.rglob('*') if x.is_file() and not x.is_symlink()]
                r['diagnostic_stats']={'size_mb':round(sum(x.stat().st_size for x in files)/1024**2,2),'free_mb':round(shutil.disk_usage(self.folder).free/1024**2,1),'model_kb':round(self.model_path.stat().st_size/1024,2) if self.model_path.exists() else None,'charge_samples':sum(n.number(v.get('n'),0) for v in model.get('charge_characteristic',{}).values() if isinstance(v,dict)),'load_samples':sum(n.number(v.get('n'),0) for v in model.get('load',{}).values() if isinstance(v,dict)),'forecast_samples':model.get('forecast_error',{}).get('n',0),'stored_samples':c.execute('SELECT count(*) FROM samples').fetchone()[0],'backups':sorted((x.name for x in (self.folder/'backup').glob('data_*.zip') if x.is_file() and not x.is_symlink()),reverse=True)}
            except (OSError,ValueError,TypeError,AttributeError):
                LOG.exception('Nepodařilo se načíst technické statistiky');r['diagnostic_stats']={}
            changes=[json.loads(x[0]) for x in c.execute('SELECT data FROM changes ORDER BY ts DESC LIMIT 60')]
            # These are presentation-only fields derived from the same observation.
            presentation={}
            try:
                from .live import POWERS,LOW,EXPORT
                from .device_profile import aliases
                readings={**(physical or {}),**raw}
                mapped=aliases(self.options) if not self.options.get('paired',True) else {}
                registers=[]
                for label,key in [('Výkon programu 1',POWERS[0]),('Nabíjecí proud ze sítě','number.deye_stridac_battery_grid_charging_current'),('Low SOC',LOW),('Exportní výkon',EXPORT)]:
                    st=readings.get(key,{})
                    registers.append({'label':label,'entity':mapped.get(key,key) if st else None,'value':st.get('state'),'unit':st.get('attributes',{}).get('unit_of_measurement'),'reported':st.get('reported')})
                limits=energy_charge.estimate(planning,model,t,n.number(state(planning,'input_number.nt_baterie_nabijeni_kw'),0),hdo=h if self.options.get('hdo_source')!='manual' else None)
                from .learning_view import summary as learning_summary
                from .engine.adaptive_policy import evidence_context
                from .engine import price_statistics
                presentation={'price_statistics':price_statistics.summary(model,t,n.number(state(planning,'input_number.nt_baterie_min_cena'),7)),'bms':limits,'forecast':copy.deepcopy(model.get('forecast_status',{})),'registers':registers,'history':model.get('history_status'),'learning':learning_summary(model,planning,t,limits,evidence_key=evidence_context(self.options,self.local_settings))}
            except (ValueError,TypeError,KeyError,AttributeError):
                LOG.exception('Doplňující údaje přehledu nedostupné')
            from .planning_history import calendar_days,own_timeline,day_history
            from .live import valid_plan
            calendar=calendar_days(t,prices,h)
            if p:
                self.last_candidate=copy.deepcopy(p)
                if get(c,'last_candidate_id')!=getattr(self,'sid',None):
                    put(c,'last_candidate_plan',self.last_candidate)
                    put(c,'last_candidate_id',getattr(self,'sid',None))
            elif not hasattr(self,'last_candidate'):
                self.last_candidate=get(c,'last_candidate_plan',{})
            sim=self.simulation_context if self.runtime_mode=='SIM' else {}
            sim_plan=sim.get('plan') or {};live_plan=(approved or {}).get('plan') or {}
            sim_ok=bool(sim.get('hypothetical_mode')=='LIVE' and not sim.get('error') and valid_plan(sim_plan,t))
            live_ok=bool(live.get('mode')=='LIVE' and not live.get('error') and approved and approved['id']==live.get('plan_id') and valid_plan(live_plan,t))
            sources={'candidate':{'id':get(c,'last_candidate_id') or (digest(self.last_candidate) if self.last_candidate else None),'plan':self.last_candidate,'available':bool(p)},
                     'SIM':{'id':sim.get('plan_id'),'plan':sim_plan,'available':sim_ok},
                     'LIVE':{'id':(approved or {}).get('id'),'plan':live_plan,'available':live_ok}}
            history=[day_history(c,day,t,sources,r) for day in calendar]
            from .financial_view import view as finance_view
            finance=finance_view(calendar,history,sources,site,r['trade_stats'],t)
            active={'mode':self.runtime_mode,'owners':sim.get('selected',[]) if self.runtime_mode=='SIM' else live.get('owners',[]),'phase':sim.get('phase') if self.runtime_mode=='SIM' else live.get('phase'),'approved':sim_ok or live_ok}
            from .dashboard_view import active_view,bms as dashboard_bms
            dashboard=active_view(self.runtime_mode,sources,self.mode_config,h,t,active,self.options.get('paired',True),presentation.get('bms',{}).get('weekly'),observed)
            dashboard['bms']=dashboard_bms(s,t,observed)
            timeline_plan=sim_plan if sim_ok else live_plan if live_ok else p
            if requests:
                if self.storage is not None:
                    from .planning_history import finish_run
                    for request in requests:
                        finish_run(c,request,'completed' if p and not errors else 'rejected',t,'Kandidát vypočten' if p and not errors else ' · '.join(errors),dict(calculation_id=calculation_id,plan_id=r.get('plan_id')))
                # Remove pending clicks only after durable commit.
                c.commit()
                self.candidate_requests=[x for x in getattr(self,'candidate_requests',[]) if x not in requests]
            return dict(tuv_simulation=tuv,tuv_learning=getattr(self,'tuv_learning_cache',None) if tuv_active(self.options) else None,weekly95=p.get('weekly95'),battery_saving=p.get('battery_saving'),night_readiness=p.get('night_readiness'),economic_projection=p.get('economic_projection'),peak_summary=p.get('peak_summary'),sale_comparison=p.get('sale_comparison'),sale_comparison_complete=p.get('sale_comparison_complete'),sale_duration_comparison=p.get('sale_duration_comparison'),calendar_days=calendar,plan_history=history,financial=finance,energy_statistics=energy_summary,dashboard=dashboard,previous_candidate=copy.deepcopy(getattr(self,'last_candidate',{})) if not p else {},candidate_stale=not bool(p),presentation=presentation,incidents=incidents,changes=changes,pending=pending,row=r,days=h.get('days',[]),windows=p.get('windows',[]),legacy=ref.get('windows',[]),economics=p.get('economics',{}).get('groups',[]),
                        timeline=own_timeline(self.mode_config,h,timeline_plan,t,active) if not self.options.get('paired',True) else timeline.build(s,h,p,t) if p else [],prices=prices,nt=h.get('windows',[]),
                        recent=[{k:x.get(k) for k in ('ts','soc','battery','grid','sim','legacy','match','status','execution','phase')} for x in recent[:60]],
                        series=[[x['ts'],x['soc']] for x in reversed(recent[::6])])
    def delivered(self,ids):
        with self.lock,closing(self.connect()) as c,c:
            c.executemany('UPDATE incidents SET delivered=1 WHERE id=?',[(i,) for i in ids])
    def export(self,period=None):
        # Serialize export with observation writes. Exports never delete any history.
        with self.export_lock,self.lock,EXPORT_LOCK,closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as c:
            if (self.folder/'restore_pending.json').exists():raise RuntimeError('Probíhá obnova dat')
            c.execute('PRAGMA query_only=ON')
            c.execute('BEGIN')
            period=period or (self.local_settings or {}).get('export_obdobi','Vše')
            from .diagnostic_logs import PERIODS
            if period not in PERIODS:raise ValueError('Neplatné období diagnostického exportu')
            seconds=PERIODS[period]
            latest=c.execute('SELECT max(ts) FROM samples').fetchone()[0] or time.time()
            since=0 if seconds is None else latest-seconds
            path=export_path(self.folder)
            tmp=path.with_suffix('.tmp')
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
            try:
                with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                    with z.open('porovnani.csv','w',force_zip64=True) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
                        fields=list(dict.fromkeys(k for data, in c.execute('SELECT data FROM samples WHERE ts>=? ORDER BY ts',(since,)) for k in unpack(data)))
                        writer=csv.DictWriter(f,fieldnames=fields,delimiter=';')
                        writer.writeheader()
                        for data, in c.execute('SELECT data FROM samples WHERE ts>=? ORDER BY ts',(since,)):
                            r=unpack(data)
                            writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in r.items()})
                    with z.open('plany.jsonl','w',force_zip64=True) as f:
                        for ident,ts,data in c.execute('SELECT * FROM snapshots ORDER BY ts'):
                            f.write(encode(dict(id=ident,ts=ts,data=unpack(data)))+b'\n')
                    with z.open('predpoved_soc.csv','w',force_zip64=True) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
                        writer=csv.writer(f,delimiter=';')
                        writer.writerow(['plan_end_id','created_epoch','end_epoch','forecast_pct','measured_epoch','actual_pct','actual_minus_forecast_pp'])
                        writer.writerows(c.execute('SELECT *,round(actual-soc,3) FROM forecasts WHERE until>=? ORDER BY until,created',(since,)))
                    with z.open('udalosti.jsonl','w',force_zip64=True) as f:
                        for data, in c.execute('SELECT data FROM changes WHERE ts>=? ORDER BY ts',(since,)):f.write((data+chr(10)).encode())
                    with z.open('upozorneni.jsonl','w',force_zip64=True) as f:
                        for i,t,k,m,sent in c.execute('SELECT * FROM incidents WHERE ts>=? ORDER BY ts',(since,)):
                            f.write(encode(dict(id=i,ts=t,kind=k,message=m,ha_notification_created=bool(sent)))+bytes([10]))
                    with z.open('puvodni_plan_soc.csv','w',force_zip64=True) as raw,io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
                        w=csv.writer(f,delimiter=';')
                        w.writerow(['end_epoch','created_epoch','forecast_pct','measured_epoch','actual_pct','actual_minus_forecast_pp'])
                        w.writerows(c.execute('SELECT *,round(actual-soc,3) FROM reference_soc WHERE until>=? ORDER BY until',(since,)))
                    z.writestr('site_ledger.json',encode(get(c,'site_ledger',{})))
                    z.writestr('live_ledger.json',encode(get(c,'live_ledger',{})))
                    if self.storage is not None:
                        from .storage_runtime import load_model
                        from .storage import Storage
                        model=load_model(self.storage,c)
                        if model is not None:z.writestr('learned_model.json',encode(redact(model)))
                        from .planning_history import read_runs
                        with z.open('plan_runs.jsonl','w',force_zip64=True) as f:
                            for record in read_runs(c):f.write(encode(record)+b'\n')
                        with z.open('config_revisions.jsonl','w',force_zip64=True) as f:
                            for ident,parent,created,source,digest in c.execute('SELECT id,parent_id,created,source,payload_hash FROM config_revisions ORDER BY id'):
                                f.write(encode(redact(dict(id=ident,parent_id=parent,created=created,source=source,config=Storage.get(c,digest))))+b'\n')
                    for name in (('live_state.json',) if self.storage is not None else ('learned_model.json','live_state.json')):
                        f=self.folder/name
                        if f.is_file() and not f.is_symlink():
                            try:z.writestr(name,encode(redact(json.loads(f.read_text(encoding='utf-8')))))
                            except (ValueError,TypeError,UnicodeError) as exc:z.writestr(name+'.error.txt','Nečitelný JSON: '+type(exc).__name__+'; originál zachován na disku.')
                    write_log_archive(z,self.folder,storage_snapshot=self.storage,db_connection=c if self.storage is not None else None)
                    from .storage_report import export_breakdown
                    # Keep all compatibility members; report actual ZIP member sizes,
                    # separately from DB reference estimates and on-disk page size.
                    sizes=export_breakdown(c,self.storage is not None)
                    sizes['archive_members']={item.filename:dict(raw_bytes=item.file_size,compressed_bytes=item.compress_size) for item in z.infolist()}
                    sizes['archive_members_note']='Data members before manifest/info; compressed byte counts exclude ZIP headers. Reference totals overlap; not disk usage or predicted ZIP savings.'
                    z.writestr('diagnostic_manifest.json',encode(dict(version=VERSION,exported_at=time.time(),since=since,period=period,logs='all',retention='manual only',settings=redact(self.local_settings or self.mode_settings_fallback()),mode_config=redact(self.mode_config),options=redact(self.options),size_breakdown=sizes,sqlite_snapshot='shared read transaction; external files captured separately')))
                    z.writestr('info.txt',f'Období: {period}; od epoch {since}; snímky plánů, logy, model a finanční evidence zůstávají úplné. Export nic nemaže.\nEnergie AI {VERSION} | UTC epoch v sekundách | výkony kW, ceny Kč/kWh, SOC % | battery + vybíjení, grid + odběr | prázdné = bez dat | match = shoda plánované akce a výkonu | export obsahuje soukromá data.')
                os.replace(tmp,path)
            finally:tmp.unlink(missing_ok=True)
            c.rollback()
            self.last_export=dt.datetime.now(n.TZ).strftime('%d.%m. %H:%M:%S')
            return str(path)
