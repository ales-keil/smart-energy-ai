"""Validated TUV parameter editing through the existing HA options reload boundary."""
import copy
from .tuv_config import NUM,active,validate

async def update(live,body):
    async with live.gate:
        j=live.co.journal;d=live.data
        if d['mode']!='STOP' or d.get('snapshot') or d.get('tuv_owned') or live.pending or live.error or live.corrupt or live.closing or live.backup_busy or live.maintenance_fault or getattr(live.co,'configuration_pending',False):
            raise ValueError('Nastavení TUV vyžaduje bezpečný STOP bez obnovy')
        if not active(j.options):raise ValueError('TUV není povolena')
        if body.get('expected') is None or body['expected']!=j.config_revision:raise ValueError('Konfigurace se změnila; obnov přehled')
        values=body.get('values')
        if not isinstance(values,dict) or not values or set(values)-set(NUM)-{'heater_kw','water_target','summer_soc','margin_kw'}:
            raise ValueError('Neplatné parametry TUV')
        opts=dict(copy.deepcopy(j.options),**values)
        from .tuv_control import control_config
        control_config(opts,d)
        entry=live.hass.config_entries.async_get_entry(live.co.entry_id)
        if entry is None or dict(entry.options)!=j.options:raise ValueError('HA konfigurace se mezitím změnila')
        if opts==j.options:return dict(changed=False,reload_pending=False)
        from .migration import config_backup
        await live.hass.async_add_executor_job(config_backup,j.folder,dict(entry.data),dict(entry.options),entry.version,getattr(entry,'minor_version',1))
        if not await live.event('tuv_parameters_requested',values=values,revision=j.config_revision):raise OSError('Audit nedostupný')
        live.preview=None;live.generation+=1;live.co.configuration_pending=True
        try:
            if not live.hass.config_entries.async_update_entry(entry,options=opts):raise ValueError('HA změnu nepotvrdil')
        except Exception:
            live.co.configuration_pending=False;raise
        return dict(changed=True,reload_pending=True,message='Parametry uloženy do HA; ověř reload. STOP zachován.')
