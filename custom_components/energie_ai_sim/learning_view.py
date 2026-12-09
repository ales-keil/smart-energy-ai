"""Read-only explanation of model quality; never decides or writes hardware."""
from .engine import ai_engine as ai,energy_forecast as forecast
from .engine.learning_quality import number
from .engine.adaptive_policy import learned_tolerance
import datetime as dt

def summary(model,s,now,limits,*,evidence_key=None):
    nominal=ai.cfg(s,'kapacita',50)
    estimates=[number(x) for x in model.get('capacity_estimates',[]) if number(x) is not None]
    valid=[x for x in estimates if .5*nominal<=x<=1.5*nominal]
    evidence=model.get('physical_efficiency',{})
    learned=number(model.get('efficiency_cycle'))
    qualified=bool(evidence.get('charge_ac',0)>=5 and evidence.get('discharge_dc',0)>=5 and learned is not None)
    profiles={}
    for kind in ('pv','house'):
        rows=model.get('profiles',{}).get(kind,{})
        quality=model.get('profile_evidence',{}).get(kind,{})
        profiles[kind]=dict(days=len(rows),slots=sum(len(v) for v in rows.values()),measured_slots=sum(len(epoch) for day in quality.values() for epoch in day.values()),hours=round(sum(v[1] for day in quality.values() for slot in day.values() for v in slot.values())/3600,2))
    characteristics=[dict(bucket=k,**{x:v.get(x) for x in ('n','kw','bms_kw','at')}) for k,v in sorted(model.get('charge_characteristic',{}).items()) if isinstance(v,dict)]
    last=model.get('charge_test_last',{})
    return dict(capacity=dict(configured=nominal,used=ai.usable_capacity(s,model),samples=len(valid),source='medián DC/SOC' if len(valid)>=3 else 'nastavená kapacita',estimates=valid),
        efficiency=dict(configured=ai.cfg(s,'ucinnost_cyklu',85),used=learned if learned is not None else ai.cfg(s,'ucinnost_cyklu',85),source='fyzicky měřené LIVE přírůstky' if qualified else 'historická hodnota bez nové evidence' if learned is not None else 'nastavená účinnost',
        qualified=qualified,**{k:evidence.get(k) for k in ('charge_ac','charge_dc','discharge_ac','discharge_dc','charge_ratio','discharge_ratio','at')}),
        profiles=profiles,forecast=forecast.predict(model,s,now,now),errors=model.get('forecast_errors',{}),backtest=model.get('forecast_backtest',{}),
        soc_error=model.get('soc_error',{}),soc_tolerance=learned_tolerance(model,now,evidence_key),characteristics=characteristics,last_bms_at=model.get('last_bms_at'),last_soc95=limits.get('last_soc95'),weekly_due=limits.get('weekly_due'),
        charge_test={k:last.get(k) for k in ('at','start','kw','samples','soc','temperature_c','bms_kw')},history=model.get('history_status'),archived_sources=len(model.get('profile_source_history',[])),observed_charge_kw=model.get('observed_charge_kw'),observed_sell_kw=model.get('observed_sell_kw'))
