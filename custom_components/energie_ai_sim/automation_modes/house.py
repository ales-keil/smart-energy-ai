from .common import *
from .car import nt_deadline

def evaluate(s,t,h,cfg,mem):
    mode='house_nt'
    if not cfg['enabled'][mode]:return Decision(mode,False,'Vypnuto')
    if not nt_ok(h,5) or ('windows' in h and nt_deadline(h,t,5) is None):return Decision(mode,False,'Čekám na NT (obnova 5 min před koncem)')
    if not within(value(s,LOW,t,300),0,100):return Decision(mode,False,'Chybí původní Low SOC')
    return Decision(mode,True,'Ochrana baterie v NT',('low_soc',),{LOW:99})
