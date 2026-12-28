"""Read-only evidence for the existing controller and its two diagnostic exports."""
import sys
import traceback
from pathlib import Path

# Only constants from the integration can be used as public codes.
CONDITIONS = {
    'Předehřev auta':'auto_preheat','Předehřev porušuje':'preheat_discharge',
    'Předehřev vypnutý':'mode_disabled','Čekám na připojení auta':'ev_disconnected',
    'Auto čeká na potvrzené vypnutí Grid':'wait_grid_disable',
    'Auto čeká na potvrzený STOP':'wait_stop','Čekám na 30 s':'ev_start_stabilizing',
    'SOC vozidla nemá':'ev_soc_unit','FAST potvrzen – čekám':'wait_draw',
    'FAST potvrzen – odběr':'ev_draw_unconfirmed','Zappi: čekám na Fast':'wait_fast',
    'Zappi: čekám na STOP':'wait_stop','HDO není známé':'wait_hdo',
    'STOP – Self-check':'self_check_stop','Čekám na souvislé':'ev_start_stabilizing',
    'Mimo časové okno prodeje':'sale_outside','Prodej ukončen':'sale_end',
    'Chybí platné SOC/BMS':'bms_missing','Chybí platné SOC':'soc_missing',
    'Dosaženo minimální SOC':'sale_soc','Prodej: cena pod limitem':'sale_price_below',
    'Uplynula doba prodeje':'sale_duration','Požadavek ručního prodeje':'manual_sale',
    'Chybí původní Low SOC':'low_soc','Ochrana baterie v NT':'house_nt',
    'Čekám podle schváleného plánu':'outside_plan','Vlastní plán není':'plan_unapproved',
    'Akce mimo schválené':'outside_plan','HDO: čekám':'wait_hdo',
    'Neaktuální nebo neplatný registr':'deye_register','Neplatné ovládací registry':'deye_register',
    'Chybí aktuální ověřená cena':'missing_price','Záporná aktuální':'negative_price',
    'Mimo schválené nabíjecí':'outside_nt','Čekám na potvrzený NT':'wait_nt',
    'Čekám na NT':'wait_nt','Konec nabíjení před koncem NT':'nt_end',
    'Cíl nabíjení je pod':'low_soc','Neplatný schválený':'charge_ceiling',
    'Schválený nabíjecí výkon':'charge_minimum','Nastavený nabíjecí výkon':'charge_minimum',
    'Na zahájení nabíjení':'timer_margin','Nelze vytvořit bezpečné':'invalid_tou',
    'Chybí měření spotřeby':'house_missing','Prodej: nedostatek':'sale_insufficient',
    'Alarm nebo nedostupná':'deye_alarm','Neplatná rezerva':'battery_reserve',
    'Neplatný rozsah exportního':'register_range','Nelze bezpečně':'safety_check',
    'Konec ochrany domácnosti':'nt_end','Příprava auta ztratila':'ev_start_invalid',
    'Skončilo časové okno Deye':'window_ended','Skončil požadavek baterie':'release_battery',
    'Zappi: rozpor režimu':'fast_mode_conflict','Zappi nepotvrdilo Fast':'fast_mode_timeout',
    'Zappi nepotvrdilo STOP':'stop_unconfirmed','Chybí platný rozvrh HDO':'wait_hdo',
    'Čekám na platné údaje':'wait_hdo','Zkrátil se čas':'deadline_reduced',
    'Zappi: nepotvrzený Fast':'fast_mode_timeout','Příprava nepotvrzena':'prepare_timeout',
    'Chybí platný BMS':'bms_missing','Skutečný tok baterie':'battery_flow_timeout',
    'Auto je odpojené':'ev_disconnected', 'Cíl SOC dosažen':'target_reached',
    'Cíl nabíjení dosažen':'battery_target', 'Cíl dosažen – hystereze':'ev_hysteresis',
    'Zappi hlásí ukončené':'vehicle_full', 'Čekám na připojené auto':'ev_data',
    'Čekám na platný NT':'wait_nt', 'Konec NT okna':'nt_end',
    'Málo času NT':'nt_restart_margin', 'Čekám na rezervu':'battery_reserve',
    'Požadavek nabíjení auta':'fast_requested', 'Vypnuto':'mode_disabled',
    'Souběh auta':'combined_charge', 'Ukončuji nabíjení baterie':'release_battery',
    'Nabíjení baterie a ochrana':'charge_house', 'Domácnost NT':'house_nt',
    'Čekám podle nastavení':'wait_request', 'Ruční nabíjení':'manual_charge',
    'Chybí ověřený BMS':'bms_missing', 'BMS nepovoluje':'bms_limit',
    'Neplatný rozsah nebo krok':'register_range', 'Cíl je pod Low':'low_soc',
    'Deye – neplatný rozvrh':'invalid_tou', 'Deye – neověřený':'current_unverified',
    'Deye – do konce':'timer_margin', 'Deye – nelze ověřit proud':'current_unverified',
    'Grid – čekám':'missing_meter', 'Grid – nabíjení baterie pozastaveno':'grid_pause',
    'Grid – výkon baterie omezen':'grid_limited', 'Prodej: chybí':'sale_price',
    'Prodej čeká na ukončení':'wait_battery', 'Skončilo časové okno':'window_ended',
    'Čekám na potvrzený STOP':'wait_stop', 'Konec platného NT':'nt_end',
    'Zappi: nedostupná':'zappi_data', 'Podmínky se změnily':'changed_inputs',
    'Přepočet odmítnut':'plan_rejected', 'Přepočet po změně':'changed_inputs',
    'Přepočet po nabíjení':'after_charge', 'Ruční přepočet':'manual_request',
    'Přepočet odložen':'plan_deferred', 'Denní přepočet':'daily',
    'Nesoulad ovládání':'deye_register',
    'Nesoulad registrů Deye během změny limitů Grid':'register_conflict',
    'Deye nepotvrdil změnu limitů Grid do 180 s':'register_timeout',
}

PHONE = {
    'Odchylka výkonu':'power_deviation','Návrat výkonu k plánu':'power_return',
    'Změna plánu':'adaptive_plan','Nutnost prověřit / přepočítat plán':'soc_boundary_review',
    'Návrat k plánu':'soc_return','Plán schválen':'plan_approved','HDO':'hdo',
    'Ruční prodej ukončen':'sale_end','TUV – porucha cirkulace':'tuv_fault',
    'Kritická teplota B1':'tuv_temperature',
}

CODES = set(CONDITIONS.values()) | set(PHONE.values()) | set("""
restart central_stop safety_stop restore request_ended retry_blocked program_rollback
readback_recovered already_fast fast_confirmed fast_mode_conflict fast_mode_timeout
fast_retry ev_drawing ev_draw_unconfirmed stop_unconfirmed stop_confirmed mode_already_set
action_fault safety_check nt_discharge overlap_limit join_charge join_car release_ev
cancel_join grid_excess stabilizing ramping restored within_limit grid_current_limit
grid_current_restore program_write program_restore register_conflict no_action window_changed
deadline_reduced power_reduced limit_reduced power_increased battery_continues ev_continues
request_charge request_charge_car request_car request_sell request_house wait_condition
plan_adopted plan_proposed plan_unchanged grid_alarm manual_tariff zappi_stop deye
ai_model sale_after_cap config_missing storage_low health_blocked export_excess export_config
weather_setup measurement_alert recovery_alert controller_error notification_failed
alert unexpected_error write_failed wait_fast wait_draw wait_stop_flow
""".split())


def code(text, fallback):
    if not isinstance(text,str):
        return fallback
    if text in CODES:
        return text
    if 'čeká na STOP Zappi' in text or 'čeká na fyzický STOP Zappi' in text:
        return 'wait_stop'
    return next((v for prefix,v in CONDITIONS.items() if text.startswith(prefix)),fallback)


def notice_code(data, scope, message):
    """Keep the original fault reason across the controller and both delivery channels."""
    if not scope.startswith('fault:'):
        return scope
    stop = (data.get('action') or {}).get('zappi_stop') or {}
    if stop.get('reason') == message:
        reason = stop.get('reason_code')
        if isinstance(reason, str) and reason in CODES and reason != 'action_fault':
            return reason
    return code(message, 'action_fault')


def exception_fields(exc=None):
    """No locals, source lines or absolute filenames in the private traceback."""
    from .runtime_audit import redact
    exc = exc if exc is not None else sys.exc_info()[1]
    if exc is None:
        return {}
    frames = [f'{Path(frame.f_code.co_filename).name}:{line} in {frame.f_code.co_name}'
              for frame,line in traceback.walk_tb(exc.__traceback__)]
    kind = type(exc).__name__
    try:
        detail = redact(str(exc))
    except Exception:
        detail = kind
    return dict(exception_type=kind, exception_detail=detail,
                location=frames[-1] if frames else None,
                traceback='\n'.join(frames+[kind+': '+detail]))


def plan_change(previous, candidate, active, t, adopted):
    def window(plan):
        for w in (plan or {}).get('windows',[]):
            if (isinstance(w,dict) and isinstance(w.get('start'),(int,float)) and
                    isinstance(w.get('end'),(int,float)) and w['start']<=t<w['end']):
                return {k:w.get(k) for k in ('mode','start','end','power','end_soc')}
    before, after = window(previous), window(candidate)
    old = (previous or {}).get('windows',[])
    new = (candidate or {}).get('windows',[])
    changed = candidate is not None and old!=new
    impact = 'no_active_action'
    if active:
        if not adopted:
            impact = 'retained'
        elif 'battery_ai' not in active.get('owners',[]):
            impact = 'independent'
        elif before==after:
            impact = 'retained'
        else:
            impact = 'reevaluate' if after else 'window_removed'
    return dict(previous_window=before, proposed_window=after, previous_count=len(old),
                proposed_count=len(new) if candidate is not None else None, changed=changed,
                adopted=adopted, impact=impact, active_action={k:active.get(k) for k in
                ('kind','owners','end','kw','target')} if active else None)


def readings(live, raw, t, action=None):
    from . import native_runtime as rt
    from .compare import POWER, measured, n
    ev = rt.zappi_inputs(live,raw,t)
    if not ev['owner']:
        cfg=rt.preheat.config(live)
        owner=next((k for k in (action or {}).get('owners',[]) if k.startswith('auto_')),None)
        owner=owner or next((k for k in (rt.preheat.OWNER,'auto_nt','auto_grid','auto_fve') if cfg['enabled'].get(k)),None)
        if owner:
            ev.update(owner=owner,target_soc=cfg['parameters'].get(owner+'_target'),enabled=cfg['enabled'][owner])
    ev.update(soc=measured(raw,n.SOC,t),battery_w=measured(raw,n.BP,t),
              grid_w=measured(raw,POWER['grid'],t),ups_w=measured(raw,POWER['house'],t),
              pv_w=measured(raw,POWER['pv'],t))
    return ev


def decision(live,raw,t,action,why,blocked,choices):
    kind=(action or {}).get('kind')
    default='safety_check' if blocked else 'request_'+kind if kind else 'wait_condition'
    return dict(reason_code=code(why,default),reason=why,condition=why,
                owners=(action or {}).get('owners',[]),outcome=kind or ('blocked' if blocked else 'idle'),
                proposed_kw=(action or {}).get('kw'),proposed_end=(action or {}).get('end'),
                target=(action or {}).get('target'),choices=choices,
                measurements=readings(live,raw,t,action),
                grid_control=live.data.get('native_memory',{}).get('grid_control'))


def registers(live,raw,t,requested):
    from .live import CHARGING, TIMES, POWERS, SOCS, GRID_AMPS, MAX_AMPS, equal, state
    keys=CHARGING+TIMES+POWERS+SOCS+[GRID_AMPS,MAX_AMPS]
    actual={k:state(raw,k) for k in keys if k in raw}
    before=live.data.get('snapshot',{})
    return dict(register_actual=actual, snapshot=before, values=requested,
                mismatches={k:actual.get(k) for k in keys if k in requested and
                            not equal(actual.get(k),requested[k])},
                measurements=readings(live,raw,t))


def enrich(live,rec):
    """No state changes or evaluation of actuator permissions."""
    from .live import ZAPPI, GRID_AMPS, MAX_AMPS, state
    from .native_runtime import ZAPPI_MODE_S, ZAPPI_FLOW_S
    d=live.data
    action=d.get('action') or {}
    pending=live.pending or {}
    kind=rec['event']
    rec.setdefault('owners',action.get('owners',[]))
    rec.setdefault('command_id',pending.get('id'))
    rec.setdefault('outcome',kind)
    reason=rec.get('reason') or rec.get('message') or live.status
    rec.setdefault('condition',reason)
    rec.setdefault('reason',reason)
    if kind=='stop':
        rec.setdefault('reason_code','central_stop')
    if kind=='shutdown_restart_intent':
        rec.setdefault('reason_code','restart')
    key=rec.get('entity')
    t=rec['ts']
    if key==ZAPPI or kind.startswith('zappi_') or kind in ('car_flow_confirmed','car_flow_timeout'):
        for k,v in readings(live,live.raw(),t).items():
            rec.setdefault(k,v)
        flow=kind in ('car_flow_confirmed','zappi_flow_timeout','car_flow_timeout')
        mode=rec.setdefault('requested_mode',rec.get('value') or ('Stopped' if rec.get('restore') else 'Fast'))
        cause=action.get('zappi_stop') if mode=='Stopped' else None
        if cause:
            rec['stop_reason_code']=cause['reason_code']
            rec['stop_reason']=cause.get('reason')
        rec.setdefault('timeout_s',ZAPPI_FLOW_S if flow else ZAPPI_MODE_S)
        rec.setdefault('elapsed_s',rec.get('latency_s',max(0,t-pending.get('first',t))))
        rec['confirmed']=kind in ('confirmed','car_flow_confirmed','zappi_write_skipped')
        if flow:
            rec['command_id']=d.get('native_memory',{}).get('fast_command_id')
            rec['mode_confirmed']=True
            rec['flow_confirmed']=kind=='car_flow_confirmed'
            rec['latency_s']=rec['elapsed_s'] if rec['flow_confirmed'] else None
        elif kind=='confirmed':
            rec['mode_confirmed']=True
        if kind=='confirmed':
            rec.setdefault('reason_code','stop_confirmed' if mode=='Stopped' else 'fast_confirmed')
    elif key and kind in ('command','confirmed','restore_retry','deye_write_error'):
        raw=live.raw()
        restore=rec.get('restore',pending.get('restore',False))
        rec.setdefault('original',d.get('snapshot',{}).get(key))
        rec.setdefault('actual',state(raw,key))
        rec['measurements']=readings(live,raw,t)
        if key in (GRID_AMPS,MAX_AMPS):
            rec['grid_control']=d.get('native_memory',{}).get('grid_control')
            restoring=restore or not action.get('grid_limited')
            rec.setdefault('reason_code','grid_current_restore' if restoring else 'grid_current_limit')
        else:
            rec.setdefault('reason_code','program_restore' if restore else 'program_write')
    if kind in ('native_snapshot','native_register_mismatch','native_register_repair','deye_timer_retry',
                'deye_timer_verified','deye_timer_readback','charge_register_fault','charge_registers',
                'charge_registers_restored','grid_current_restored','grid_limits_requested',
                'grid_limits_confirmed','native_owners_changed','restore_retry'):
        wanted=rec.get('values') or (d.get('snapshot') if rec.get('restore') else action.get('values')) or {}
        for k,v in registers(live,live.raw(),t,wanted).items():
            rec.setdefault(k,v)
        rec.setdefault('grid_control',d.get('native_memory',{}).get('grid_control'))
    if kind in ('stop','shutdown_restart_intent','self_check_stop','clock_guard_stop','safety_stop','error'):
        cause=rec.get('reason_code',kind)
        if any(k.startswith('auto_') for k in rec['owners']):
            rec['ev_reason_code']=cause
        if set(rec['owners']) & {'battery_ai','manual_charge','manual_sale'}:
            rec['battery_reason_code']=cause
        rec['measurements']=readings(live,live.raw(),t)
    if kind=='native_register_mismatch':
        rec.setdefault('reason_code','register_conflict')
    if kind in ('error','plan_error','deye_write_error'):
        rec.setdefault('reason_code','write_failed' if kind=='deye_write_error' else 'unexpected_error')
    rec.setdefault('reason_code',code(reason,kind))
    rec.setdefault('condition_code',code(rec.get('condition'),rec['reason_code']))
