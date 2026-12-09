"""Durable, bounded preference evidence in existing SQLite monitor and plan_runs."""
import copy
import datetime as dt
from .compare import digest
from .monitoring import get,put
from .planning_history import TZ
from .engine import user_preferences as model
from .runtime_audit import redact

KEY='user_plan_preferences_v1'

def empty():
    return dict(version=1,enabled=True,revision=0,samples=[],total=0,reset_at=None)

def context(settings,options,cfg):
    # Hard decision settings/mapping define a context. Soft explicit overrides
    # suppress application but must not hide learned evidence on switching back.
    ignored=('logovani','export_obdobi','strategie_prodeje','ai_autonomy','battery_saving')
    relevant={k:v for k,v in (settings or {}).items() if k not in ignored and not k.startswith('notify_')}
    # A soft strategy selection must not invalidate historical learning evidence.
    cfg=copy.deepcopy(cfg)
    if isinstance(cfg,dict):cfg.get('parameters',{}).pop('battery_ai_policy',None)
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


def planning_evidence(db,settings,options,cfg,now):
    s=load(db);ctx=context(settings,options,cfg)
    return dict(model.summarize(s,ctx,now),enabled=s['enabled'],revision=s['revision'],context=ctx)

def attach(physical,evidence):
    # Calculation copy only; never send to physical learning/store_model.
    out=copy.deepcopy(physical)
    if evidence is not None:out[model.KEY]=copy.deepcopy(evidence)
    return out

def safe_evidence(db,settings,options,cfg,now):
    try:return planning_evidence(db,settings,options,cfg,now)
    except (ValueError,TypeError,KeyError):
        return dict(enabled=False,learned=None,weight=0.,samples=0,reason='Model preference není čitelný')

def status(j,settings,cfg,now,history=False):
    from .storage import Storage
    if j.storage is None or j.storage_fault or j.restore_fault:
        raise ValueError('Úložiště preferencí není dostupné')
    with j.storage.transaction() as db:
        s=load(db);out=dict(planning_evidence(db,settings,j.options,cfg,now),
                            total=s['total'],reset_at=s['reset_at'],available=True)
        if history:
            rows=[]
            for ident,payload in db.execute("SELECT id,result_hash FROM plan_runs WHERE trigger='variant_selection' AND status='accepted' ORDER BY created DESC,id DESC LIMIT 20"):
                if not payload:continue
                result=Storage.get(db,payload);f=result.get('preference_feedback')
                if isinstance(f,dict):
                    rows.append(dict(selection_id=ident,**{k:f.get(k) for k in
                        ('at','mode','informative','reason','user_reason','recommended_id','selected_id','offered','votes','actual_result','context')}))
            out['history']=rows
        return out

def configure(j,settings,cfg,body,now,mode):
    from .planning_history import write_run,new_id
    storage=j.storage
    if storage is None or j.storage_fault or j.restore_fault or (j.folder/'restore_pending.json').exists():
        raise ValueError('Úložiště preferencí není dostupné')
    expected=body.get('expected')
    if type(expected) is not int:raise ValueError('Chybí revize preferencí')
    action=body.get('action')
    if action not in ('enabled','reset'):raise ValueError('Neplatná akce preference')
    if action=='enabled' and type(body.get('enabled')) is not bool:raise ValueError('Neplatný stav učení')
    if action=='reset' and body.get('confirm')!='reset_preferences':raise ValueError('Reset vyžaduje potvrzení')
    with storage.transaction(write=True) as db:
        s=load(db)
        if s['revision']!=expected:raise ValueError('Preference se změnily; obnov přehled')
        if action=='enabled' and s['enabled']==body['enabled']:changed=False
        else:
            changed=True
            if action=='reset':s.update(samples=[],reset_at=now)
            else:s['enabled']=body['enabled']
            s['revision']+=1
            put(db,KEY,s)
            write_run(db,dict(calculation_id=new_id(),now=now,mode=mode,trigger='preference_config',
                config_revision=j.config_revision,status='completed',result=dict(action=action,enabled=s['enabled'],
                    preference_revision=s['revision'],reset_at=s['reset_at']),reason='Výslovná změna učení uživatelem'))
        out=dict(model.summarize(s,context(settings,j.options,cfg),now),enabled=s['enabled'],
                 revision=s['revision'],total=s['total'],reset_at=s['reset_at'],available=True,changed=changed)
    return out
