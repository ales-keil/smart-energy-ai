"""Physical register mapping. Internal keys remain stable for the reference engine.
No service invocation or inferred fallback for explicitly configured registers.
"""
import re

def keys():
    from .live import CONTROLS, ALARMS, SOLAR, GRID_AMPS, MAX_AMPS, ZAPPI
    return [*CONTROLS,SOLAR,*ALARMS,GRID_AMPS,MAX_AMPS,ZAPPI]

def aliases(opts):
    raw=opts.get('device_registers',{})
    if not isinstance(raw,dict) or set(raw)-set(keys()):raise ValueError('Neznámý ovládací registr')
    out={k:raw.get(k,k) for k in keys()}
    for key,entity in out.items():
        if not isinstance(entity,str) or not re.fullmatch(r'[a-z_]+\.[a-z0-9_]+',entity) or key.split('.')[0]!=entity.split('.')[0]:
            raise ValueError('Nesprávný typ ovládací entity: '+key)
    if len(set(out.values()))!=len(out):raise ValueError('Duplicitní fyzický registr')
    return out

def entity_for(opts,key):
    return aliases(opts).get(key,key)


def validate_mapped_units(raw,opts):
    """Custom aliases require explicit units; reference defaults retain compatibility."""
    from .live import POWERS,SOCS,LOW,EXPORT
    errors=[]
    for key,actual in aliases(opts).items():
        if actual==key:continue
        unit=raw.get(key,{}).get('attributes',{}).get('unit_of_measurement')
        if key in POWERS+[EXPORT] and unit!='W':errors.append('Registr '+actual+' musí být ve W')
        if key in SOCS+[LOW] and unit!='%':errors.append('Registr '+actual+' musí být v %')
    return errors
