"""Diagnostic verbosity, separate from severity and operational evidence.

Only explicitly named optional events can be compacted/suppressed. The LIVE
journal, revision/plan audit, model, ledger and actual measurement cadence
are not controlled by this policy.
"""
from copy import deepcopy

LEVELS=('LOW','MED','HIGH','DEBUG')
DEFAULT_LEVEL='MED'

def normalize(value):
    if value=='NORMAL':return 'MED'
    if value not in LEVELS:raise ValueError('Neplatná úroveň logování')
    return value

def event_detail(verbosity,event,severity,detail):
    """Return None only for optional records. Retain every warning/error."""
    level=normalize(verbosity)
    if severity in ('WARNING','ERROR','CRITICAL'):return detail
    if event=='controller_cycle':
        if detail.get('error') or detail.get('recovery_pending') or detail.get('pending'):
            return detail  # safety evidence is never filtered
        return detail if level in ('HIGH','DEBUG') else None
    if event=='measurement_inputs':
        return detail if level=='DEBUG' else None
    if event=='measurement_cycle':
        if level=='LOW':return None
        if level=='MED':
            return {k:v for k,v in detail.items() if k in ('elapsed_s','status','guard','soc','tariff','mode','phase','candidate_action','plan_id','live_plan_id')}
        if level=='HIGH':
            result=dict(detail)
            if isinstance(result.get('automation_sim'),dict):
                result['automation_sim']=compact_sim(result['automation_sim'])
            return result
        return detail
    if event=='self_check_start' and detail.get('trigger')=='periodic' and level=='LOW':
        return None
    # Unknown INFO events and all command/transition/startup/recovery records
    # remain unchanged; unknown DEBUG events keep historical opt-in semantics.
    if severity=='DEBUG' and level!='DEBUG':return None
    return detail

def compact_sim(value):
    # Only hypothetical commands/snapshots omitted. Actual quality, source
    # ages, power, energy, decisions and reasons stay in every stored sample.
    return {k:v for k,v in value.items() if k in ('mode','owner','decisions','blocked','error','reason')}

def sample_record(row,raw,physical,verbosity):
    from .runtime_audit import redact
    level=normalize(verbosity)
    stored=deepcopy(row)
    if level=='DEBUG':stored['debug_inputs']=redact({**(physical or {}),**raw})
    else:
        stored.pop('debug_inputs',None)
        if level in ('LOW','MED') and isinstance(stored.get('automation_sim'),dict):
            stored['automation_sim']=compact_sim(stored['automation_sim'])
    return stored
