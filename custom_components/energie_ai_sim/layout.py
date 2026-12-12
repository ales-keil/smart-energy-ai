"""Presentation-only configuration; never grants actuator ownership."""
import re
from copy import deepcopy

ENERGY_COLUMNS=['nt','vt','house_nt','house_vt','house_bat','house_grid_cost','house_bat_cost','house_saving','car','tuv','export','buy','sell','net']

def clean_layout(value):
    if value == {} or value is None:
        return {'version':1,'profiles':{'desktop':{},'mobile':{}}}
    if not isinstance(value,dict) or not {'version','profiles'}<=set(value) or set(value)-{'version','profiles','energy_stats_columns','vehicle_icon'} or type(value['version']) is not int or value['version']!=1:
        raise ValueError('Neplatná verze rozložení')
    if 'vehicle_icon' in value and value['vehicle_icon'] not in ('generic','eqv'):
        raise ValueError('Neplatná miniatura vozidla')
    if 'energy_stats_columns' in value:
        columns=value['energy_stats_columns']
        if not isinstance(columns,list) or len(columns)!=len(ENERGY_COLUMNS) or not all(isinstance(x,str) for x in columns) or set(columns)!=set(ENERGY_COLUMNS):
            raise ValueError('Neplatné pořadí sloupců statistiky')
    profiles=value['profiles']
    if not isinstance(profiles,dict) or set(profiles)!={'desktop','mobile'}:
        raise ValueError('Neplatný profil rozložení')
    for pages in profiles.values():
        if not isinstance(pages,dict) or set(pages)-{'0','1','2','3','4'}:raise ValueError('Neplatná stránka rozložení')
        for cards in pages.values():
            if not isinstance(cards,list) or len(cards)>120:raise ValueError('Neplatný seznam karet')
            ids=set()
            for card in cards:
                if not isinstance(card,dict) or set(card)!={'id','span','hidden'}:raise ValueError('Neplatná karta')
                ident=card['id']
                if not isinstance(ident,str) or not re.fullmatch(r'[a-z0-9_-]{1,120}',ident) or ident in ids:raise ValueError('Neplatné ID karty')
                if type(card['span']) is not int or card['span'] not in (4,6,12) or type(card['hidden']) is not bool:raise ValueError('Neplatná velikost/viditelnost')
                ids.add(ident)
    return deepcopy(value)
