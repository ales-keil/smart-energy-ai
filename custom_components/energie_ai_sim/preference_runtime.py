"""Durable, bounded preference evidence in existing SQLite monitor and plan_runs."""
import copy
import datetime as dt
import math
from .compare import digest
from .monitoring import get,put
from .planning_history import TZ
from .engine import user_preferences as model
from .runtime_audit import redact

KEY='user_plan_preferences_v1'

def empty():
    return dict(version=1,enabled=True,revision=0,samples=[],total=0,reset_at=None)

def context(settings,options,cfg):
    # A change in decision settings or mapping is a new context, not a physical
    # battery change. Diagnostic and notification choices have no bearing.
    relevant={k:v for k,v in (settings or {}).items() if k not in ('logovani','export_obdobi') and not k.startswith('notify_')}
    return digest([relevant,(options or {}).get('entities',{}),
                   {k:(options or {}).get(k) for k in ('paired','invert_grid','invert_battery','hdo_source')},cfg])

def load(db):
    value=get(db,KEY,empty())
    if (not isinstance(value,dict) or value.get('version')!=1 or type(value.get('enabled')) is not bool
            or type(value.get('revision')) is not int or value['revision']<0
            or type(value.get('total')) is not int or value['total']<0
            or not isinstance(value.get('samples'),list) or len(value['samples'])>model.MAX_SAMPLES):
        raise ValueError('Neplatný model uživatelských preferencí')
    for row in value['samples']:
        if (not isinstance(row,dict) or not isinstance(row.get('context'),str)
                or not isinstance(row.get('day'),str) or not model.finite(row.get('at'))
                or not isinstance(row.get('opportunity'),str) or not isinstance(row.get('votes'),dict)
                or not row['votes'] or any(k not in model.AXES or not model.finite(v) or not 0<v<=1 for k,v in row['votes'].items())
                or abs(sum(row['votes'].values())-1)>1e-6):
            raise ValueError('Neplatný vzorek uživatelských preferencí')
    return value

def clean_reason(value):
    if value is None:return ''
    if not isinstance(value,str) or len(value)>300:raise ValueError('Důvod výběru smí obsahovat nejvýše 300 znaků')
    return redact(value.strip())

def feedback(db,record,result,reason,at):
    """Called in the same transaction as accepted selection finalization.
    No extra positive feedback on retry, rejection, or cancelled generation.
    """
    s=load(db)
    context_id=context(record['settings'],record['options'],record['mode_config'])
    offered=[v for v in record['stored_variants'] if v.get('status')=='candidate']
    chosen=next((v for v in offered if v.get('id')==result['candidate_id']),None)
    if chosen is None:raise ValueError('Chybí vybraná varianta pro audit preference')
    others=[v for v in offered if v.get('id')!=chosen['id']]
    votes=model.vote(chosen.get('metrics'),[v.get('metrics') for v in others])
    # Deduplicate repeated decisions for the same context and price quarter.
    # The complete immutable offer is still linked from every accepted selection.
    opportunity=digest([context_id,int(record['now']//900)])
    rows=[x for x in s['samples'] if 0<=at-x['at']<=model.MAX_AGE]
    duplicate=any(x['opportunity']==opportunity for x in rows)
    informative=bool(s['enabled'] and votes and not duplicate)
    why=('Učení vypnuto' if not s['enabled'] else 'Pouze jedna varianta' if not others else
         'Opakovaná příležitost' if duplicate else 'Srovnatelný kompromis' if informative else
         'Bez jednoznačného srovnatelného kompromisu')
    if informative:
        rows.append(dict(context=context_id,opportunity=opportunity,at=at,
                         day=dt.datetime.fromtimestamp(at,TZ).date().isoformat(),votes=votes,
                         selection_id=digest(['variant_selection',result['run_id']])))
    s.update(samples=rows[-model.MAX_SAMPLES:],total=s['total']+1,revision=s['revision']+1)
    put(db,KEY,s)
    return dict(version=1,enabled=s['enabled'],informative=informative,reason=why,
                user_reason=reason,at=at,mode=record['mode'],context=context_id,
                opportunity=opportunity,offer_run_id=result['run_id'],snapshot_id=result['snapshot_id'],
                config_revision=record['revision_id'],model_revision=record.get('model_id'),
                recommended_id=(record.get('stored_result') or {}).get('recommended_id'),
                selected_id=chosen['id'],offered=[dict(id=v['id'],metrics=v.get('metrics'),
                    fingerprint=v.get('fingerprint')) for v in offered],
                votes=votes if informative else {},applied=True,physical_confirmed=False,
                actual_result=None,preference_revision=s['revision'])

