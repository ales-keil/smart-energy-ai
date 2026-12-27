"""Czech guided setup and editable options. Existing mappings survive omitted selections."""
import voluptuous as vol
# Native HA 2026.12 uses probatio for flow serialization and validation.
# Retain compatibility with older supported Core versions.
try:
    import probatio as solar_schema
except ImportError:
    solar_schema=vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import EntitySelector,EntitySelectorConfig,NumberSelector,NumberSelectorConfig,NumberSelectorMode
from .fields import FIELDS,PARAMS
from .runtime_audit import persistent
from .const import CONFIG_SCHEMA_VERSION
from .migration import standalone_options
from .setup_sources import hdo_form_values, hdo_from_form, register_candidates
from .setup_sources import candidates,weekly_schedule,selection_candidates,source_domains,merge_selected,selection_valid,duplicate_measurements
from .device_profile import keys as register_keys,aliases
from .config_check import missing_settings, LABELS as CONFIG_LABELS

FLAGS={'wallbox':False,'vehicle':False,'modules':False,'summer':False}
class Wizard:
    def external_states(self):
        registry=er.async_get(self.hass)
        return [st for st in self.hass.states.async_all()
                if not ((entry:=registry.async_get(st.entity_id)) and entry.platform=='energie_ai_sim')]

    def external_state(self,entity_id):
        entry=er.async_get(self.hass).async_get(entity_id)
        return None if entry and entry.platform=='energie_ai_sim' else self.hass.states.get(entity_id)

    async def start(self,step,data):
        if data is None:
            old=standalone_options({},self.config_entry.options) if step=='init' else {}
            self.saved=old
            self.initial_options=dict(self.config_entry.options) if step=='init' else {}
            self.values=dict(old)
            self.selected=dict(old.get('entities') or {})
            defaults=dict(FLAGS,wallbox=self.hass.states.get('sensor.myenergi_wallbox1_power_charging') is not None,
                vehicle=self.hass.states.get('sensor.el999hb_state_of_charge') is not None,
                modules=self.hass.states.get(FIELDS['modules'][0][1]) is not None)
            form={vol.Required(k,default=old.get(k,v)):bool for k,v in defaults.items()}
            from .connections import module_count
            form[vol.Required('module_count',default=module_count(old))]=NumberSelector(NumberSelectorConfig(min=1,max=15,step=1,mode=NumberSelectorMode.BOX))
            form[vol.Required('minutes',default=old.get('minutes',5))]=NumberSelector(NumberSelectorConfig(min=1,max=15,step=1,mode=NumberSelectorMode.BOX))
            return self.async_show_form(step_id=step,data_schema=vol.Schema(form))
        if 'module_count' in data:data['module_count']=int(data['module_count'])
        self.values.update(data)
        self.values.update(paired=False,read_model=False)
        return await self.async_step_sources()

    async def async_step_sources(self,user_input=None):
        if user_input is None:
            states=self.external_states()
            found=lambda k:'Nalezeno ('+str(len(selection_candidates(k,states)))+')' if selection_candidates(k,states) else 'Nenalezeno'
            return self.async_show_form(step_id='sources',description_placeholders={'soc':found('soc'),'hdo':found('schedule'),'price':found('price')},data_schema=vol.Schema({vol.Required('hdo_source',default=self.saved.get('hdo_source','entity')):vol.In(['entity','manual'])}))
        self.values.update(user_input)
        data=self.values
        self.pages=['core','bms','meters','tariffs']
        # Runtime settings are edited in the native panel, not duplicated in OptionsFlow.
        if not isinstance(self,config_entries.OptionsFlow):self.pages.append('limits')
        if data['hdo_source']=='manual':self.pages.insert(0,'manual_hdo')
        self.pages.extend(k for k in ('modules','wallbox','vehicle','summer') if data[k])
        self.pages.append('registers')
        self.pages.append('notifications')
        return await self.page(self.pages[0],None)

    def notify_services(self):
        return ['notify.'+k for k in sorted(self.hass.services.async_services().get('notify',{})) if k.startswith('mobile_app_')]

    async def page(self,step,data):
        errors={}
        fields=[f for f in FIELDS.get(step,[]) if f[0]!='cartarget' and not (self.values.get('hdo_source')=='manual' and f[0] in ('schedule','expiry','duration'))]
        if step=='modules':fields=fields[:int(self.values.get('module_count',15))]
        if step=='summer':
            from .tuv_config import panel_owns_numbers,PANEL_NUM,BASE_NUM
            panel_owned=panel_owns_numbers(self.saved)
            if panel_owned and data is not None:
                data={k:v for k,v in data.items() if k not in PANEL_NUM and k not in ('tuv_b2_enabled','tuv_adaptive')}
        if data is not None:
            if step=='notifications':
                service=data.get('notify_service','')
                if service and service not in self.notify_services() and service!=self.saved.get('notify_service'):errors['base']='invalid_notify'
            if step=='wallbox' and 'zappi_mode' in data:
                key=register_keys()[-1]
                target=data.pop('zappi_mode')
                if target not in register_candidates(key,self.external_states()) and target!=self.saved.get('device_registers',{}).get(key):errors['base']='invalid_registers'
                else:self.values['device_registers']={**self.values.get('device_registers',{}),key:target}
            if step=='vehicle' and not (data.get('carsoc') or self.selected.get('carsoc')):errors['carsoc']='incompatible_entity'
            if step=='registers':
                try:
                    registers=dict(self.values.get('device_registers',{}))
                    registers.update({key:data['reg_'+str(i)] for i,key in enumerate(register_keys()[:-1]) if data.get('reg_'+str(i))})
                    aliases({'device_registers':registers})
                    for key,actual in registers.items():
                        if actual not in register_candidates(key,self.external_states()) and actual!=self.saved.get('device_registers',{}).get(key):raise ValueError('Nesprávný typ registru')
                    data={'device_registers':registers}
                except ValueError:errors['base']='invalid_registers'
            if step=='manual_hdo':
                try:data=dict(hdo_from_form(data),hdo_timezone=self.hass.config.time_zone)
                except ValueError:errors['base']='invalid_schedule'
            keys={f[0] for f in fields}
            clearable=keys-{'soc','schedule','price','carsoc'}
            for k in keys:
                if data.get('clear_'+k) is True and k in clearable:continue
                if data.get(k) and not selection_valid(k,data[k],self.selected.get(k),self.external_state):
                    errors[k]='incompatible_entity'
            proposed=merge_selected(self.selected,data,keys,clearable)
            if duplicate_measurements(proposed) and (not duplicate_measurements(self.selected) or proposed!=self.selected):errors['base']='duplicate_source'
            if step=='summer':
                from .tuv_config import validate, NUM as TUV_NUM
                try:validate(dict(self.values,**data,entities=proposed))
                except ValueError as exc:
                    key=str(exc).split()[-1] if str(exc).split() else ''
                    if not panel_owned and key in TUV_NUM:errors[key]='invalid_tuv'
                    else:errors['base']='invalid_tuv'
            # Missing optional meters disable only the corresponding estimate.
            if not errors:
                self.selected=proposed
                self.values.update({k:v for k,v in data.items() if k not in keys and not k.startswith('clear_')})
                i=self.pages.index(step)+1
                if i<len(self.pages):return await self.page(self.pages[i],None)
                self.values['entities']=self.selected
                self.values=standalone_options({},self.values)
                if isinstance(self,config_entries.OptionsFlow):
                    co=getattr(self.config_entry,'runtime_data',None)
                    if co and co.live.data['mode']=='LIVE':
                        return await self.save_running(co,self.initial_options,self.values)
                    if co:
                        async with co.live.gate:
                            if co.live.closing or co.live.data['mode']=='LIVE' or co.live.data.get('snapshot') or co.live.data.get('tuv_owned') or co.live.pending or co.live.backup_busy or co.live.maintenance_fault or co.live.corrupt or getattr(co,'configuration_pending',False):
                                return self.async_abort(reason='live_active')
                            # A stale mapping wizard must not revert a newer panel/HA edit.
                            if standalone_options({},self.config_entry.options)!=self.saved:
                                return self.async_abort(reason='live_active')
                            # A previously calculated preview cannot be armed after options changed.
                            co.live.generation+=1
                            co.live.preview=None
                            co.configuration_pending=self.values!=dict(self.config_entry.options)
                            return self.async_create_entry(title='',data=self.values)
                    return self.async_create_entry(title='',data=self.values)
                return self.async_create_entry(title='Smart Energy AI',data={},options=self.values)
        form={}
        old=self.saved.get('entities',{})
        for k,e,_,_ in fields:
            states=self.external_states()
            suggested=candidates(k,states,e)
            found=selection_candidates(k,states,e)
            required=k=='carsoc' or k in ('soc','schedule','price') and bool(found or old.get(k))
            chosen=(data or {}).get(k) or self.selected.get(k)
            # Keep previously selected entities during an outage, never silently remap.
            if old.get(k) and old[k] not in found:found.append(old[k])
            if not chosen and ('entities' not in self.saved or not self.saved.get(step,True)) and self.hass.states.get(e):chosen=e
            if not chosen and k=='volts' and self.hass.states.get('sensor.deye_stridac_battery_voltage') and not self.saved:
                soc=self.hass.states.get(self.selected.get('soc','sensor.deye_stridac_battery'))
                if not soc or 'BMS Voltage' not in soc.attributes:chosen='sensor.deye_stridac_battery_voltage'
            if chosen not in found:chosen=None
            if not chosen and len(suggested)==1 and (required or not self.saved) and k not in ('nt','stop','amps','maxamps','volts','water2','heater_switch','pump_switch','pump_power') and suggested[0] in found:chosen=suggested[0]
            if k in ('amps','volts','maxamps') and not old.get(k):
                soc=self.hass.states.get(self.selected.get('soc',''))
                if soc and {'amps':'BMS Charging Current','volts':'BMS Voltage','maxamps':'BMS Max Charging Current'}[k] in soc.attributes:chosen=None
            field=vol.Required if required else vol.Optional
            domains=source_domains(k)
            form[field(k,description={'suggested_value':chosen} if chosen else {})]=EntitySelector(EntitySelectorConfig(domain=domains,include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
            if k not in ('soc','schedule','price','carsoc') and self.selected.get(k):
                form[vol.Optional('clear_'+k,default=False)]=bool
        if step=='notifications':
            available=['',*self.notify_services()]
            selected=self.saved.get('notify_service','')
            if selected and selected not in available:available.append(selected)
            form[vol.Required('notify_service',default=selected)]=vol.In(available)
        if step=='wallbox':
            key=register_keys()[-1]
            found=register_candidates(key,self.external_states())
            prior=self.saved.get('device_registers',{}).get(key)
            if prior and prior not in found:found.append(prior)
            form[vol.Optional('zappi_mode',description={'suggested_value':prior} if prior else {})]=EntitySelector(EntitySelectorConfig(domain='select',include_entities=found))
        if step=='registers':
            prior=self.saved.get('device_registers',{})
            for i,key in enumerate(register_keys()[:-1]):
                chosen=prior.get(key,key)
                found=register_candidates(key,self.external_states())
                if key in prior and chosen not in found:found.append(chosen)
                form[vol.Optional('reg_'+str(i),description={'suggested_value':chosen} if chosen in found else {})]=EntitySelector(EntitySelectorConfig(domain=key.split('.')[0],include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
        if step=='manual_hdo':
            defaults=hdo_form_values(self.saved)
            for k,v in defaults.items():
                form[vol.Optional(k,default=(data or {}).get(k,v))]=str
        if step=='meters':
            for k in ('invert_grid','invert_battery'):form[vol.Required(k,default=self.saved.get(k,False))]=bool
        if step=='limits':
            from .live import NUM
            for k in PARAMS:
                v,lo,hi=NUM[k]
                form[vol.Required(k,default=self.saved.get(k,v))]=NumberSelector(NumberSelectorConfig(min=lo,max=hi,step='any',mode=NumberSelectorMode.BOX))
        return self.async_show_form(step_id=step,data_schema=vol.Schema(form),errors=errors)

class Flow(Wizard,config_entries.ConfigFlow,domain='energie_ai_sim'):
    VERSION=CONFIG_SCHEMA_VERSION
    MINOR_VERSION=1
    async def async_step_user(self,user_input=None):
        await self.async_set_unique_id('energie_ai_sim')
        self._abort_if_unique_id_configured()
        return await self.start('user',user_input)
    @staticmethod
    @callback
    def async_get_options_flow(config_entry):return Options()

class Options(Wizard,config_entries.OptionsFlow):
    async def save_running(self,co,old,updated):
        from .connections import save
        from .compare import digest
        try:await save(co,dict(revision=digest(old)),wizard=updated)
        except ValueError as exc:
            self.retry_options=(co,old,updated)
            self.retry_reason=str(exc)
            return await self.async_step_connection_retry()
        return self.async_create_entry(title='',data=dict(self.config_entry.options))

    async def async_step_connection_retry(self,user_input=None):
        if user_input is not None:
            if user_input.get('edit') and getattr(self,'pages',None):
                self.values=dict(self.retry_options[2])
                self.saved=dict(self.values)
                self.selected=dict(self.values['entities'])
                return await self.page(self.pages[0],None)
            return await self.save_running(*self.retry_options)
        return self.async_show_form(step_id='connection_retry',description_placeholders={'reason':self.retry_reason},
            data_schema=vol.Schema({vol.Optional('edit',default=False):bool} if getattr(self,'pages',None) else {}))

    def busy(self):
        co=getattr(self.config_entry,'runtime_data',None)
        return bool(co and (co.live.closing or co.live.data['mode']!='LIVE' and (co.live.data.get('snapshot') or co.live.data.get('tuv_owned') or co.live.pending) or co.live.backup_busy or co.live.maintenance_fault or co.live.corrupt or getattr(co,'configuration_pending',False)))

    async def async_step_init(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        if user_input is None:
            missing=missing_settings(standalone_options({},self.config_entry.options),self.hass.states.get)
            if missing:
                return self.async_show_menu(step_id='init_missing',menu_options=['repair_missing','full','solar'],
                    description_placeholders={'missing':', '.join(CONFIG_LABELS[k] for k in missing)})
            return self.async_show_menu(step_id='configure_menu',menu_options=['full','solar'])
        return await self.start('init',user_input)

    async def async_step_configure_menu(self,user_input=None):
        return await self.async_step_init()

    async def async_step_init_missing(self,user_input=None):
        # HA menus route the selected option via its step id.
        return await self.async_step_init()

    async def async_step_full(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        # Full wizard keeps the existing init form and defaults.
        return await self.start('init',user_input)

    async def _save_solar(self,source):
        updated=standalone_options({},self.config_entry.options)
        if source:updated['solar_entry_id']=source
        else:updated.pop('solar_entry_id',None)
        co=getattr(self.config_entry,'runtime_data',None)
        if co and co.live.data['mode']=='LIVE':
            return await self.save_running(co,dict(self.config_entry.options),updated)
        if co:
            async with co.live.gate:
                if self.busy():return self.async_abort(reason='live_active')
                co.live.generation+=1
                co.live.preview=None
                co.configuration_pending=updated!=dict(self.config_entry.options)
                return self.async_create_entry(title='',data=updated)
        return self.async_create_entry(title='',data=updated)

    async def async_step_solar(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        entries=self.hass.config_entries.async_entries('forecast_solar')
        choices={'off':'Vypnuto / historie','new':'Nová konfigurace jedné roviny'}
        choices.update({e.entry_id:e.title+' ('+e.entry_id[-4:]+')' for e in entries})
        errors={}
        if user_input is not None:
            v=user_input.get('solar_source')
            if v=='off':return await self._save_solar(None)
            if v=='new':return await self.async_step_solar_plane()
            if v in {e.entry_id for e in entries}:return await self._save_solar(v)
            errors['base']='invalid_solar'
        old=self.config_entry.options.get('solar_entry_id','off')
        co=getattr(self.config_entry,'runtime_data',None)
        from .solar_forecast import status,KEY
        import time
        if old=='off':current='Historie – externí předpověď není nastavena'
        elif old not in choices:current='Vybraný Forecast.Solar již neexistuje – vyber existující nebo vytvoř novou konfiguraci'
        elif co and getattr(co,'solar',None) and co.solar.entry_id==old:
            current=status({KEY:co.solar.row},time.time())
        else:current='Forecast.Solar vybrán – čeká na ověření dat'
        return self.async_show_form(step_id='solar',description_placeholders={'status':current},data_schema=solar_schema.Schema({solar_schema.Required('solar_source',default=old if old in choices else 'off'):solar_schema.In(choices)}),errors=errors)

    async def async_step_solar_plane(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        from .solar_setup import plane,location
        errors={}
        if user_input is not None:
            try:
                self._solar_plane=plane(user_input['azimuth'],user_input['tilt'],user_input['tilt_unit'],user_input['kwp'])
                self._solar_home=user_input['location_mode']=='home'
                if self._solar_home:
                    coords=location(self.hass.config.latitude,self.hass.config.longitude)
                    self._solar_candidates=[dict(label='Lokalita Home Assistantu',coordinates=coords)]
                    return await self.async_step_solar_confirm()
                return await self.async_step_solar_address()
            except (ValueError,TypeError,KeyError):errors['base']='invalid_solar'
        return self.async_show_form(step_id='solar_plane',data_schema=solar_schema.Schema({
            solar_schema.Required('location_mode',default='address'):solar_schema.In({'address':'Adresa FVE','home':'Lokalita Home Assistantu'}),
            solar_schema.Required('azimuth',default=180):solar_schema.All(solar_schema.Coerce(float),solar_schema.Range(min=0,max=360)),
            solar_schema.Required('tilt',default=15):solar_schema.All(solar_schema.Coerce(float),solar_schema.Range(min=0,max=1000)),
            solar_schema.Required('tilt_unit',default='percent'):solar_schema.In({'percent':'%','deg':'°'}),
            solar_schema.Required('kwp'):solar_schema.All(solar_schema.Coerce(float),solar_schema.Range(min=.1,max=100)),
        }),errors=errors)

    async def async_step_solar_address(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        from .solar_setup import geocode
        errors={}
        if user_input is not None:
            if user_input.get('consent') is not True:errors['base']='solar_consent'
            else:
                try:
                    self._solar_candidates=await geocode(self.hass,user_input)
                    return await self.async_step_solar_confirm()
                except Exception:errors['base']='solar_geocode'
        return self.async_show_form(step_id='solar_address',data_schema=solar_schema.Schema({
            solar_schema.Required('street'):str,solar_schema.Required('city'):str,solar_schema.Required('postcode'):str,
            solar_schema.Required('country',default='CZ'):solar_schema.In({'CZ':'Česká republika'}),
            solar_schema.Required('consent',default=False):bool,
        }),errors=errors)

    async def async_step_solar_confirm(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        from .solar_setup import create_solar,create_weather
        errors={}
        choices={str(i):row['label']+' · '+format(row['coordinates']['latitude'],'.5f')+', '+format(row['coordinates']['longitude'],'.5f') for i,row in enumerate(self._solar_candidates)}
        if user_input is not None:
            if user_input.get('confirm') is not True or user_input.get('candidate') not in choices:errors['base']='solar_consent'
            else:
                coords=self._solar_candidates[int(user_input['candidate'])]['coordinates']
                if self._solar_home and (coords['latitude'],coords['longitude'])!=(self.hass.config.latitude,self.hass.config.longitude):
                    return self.async_abort(reason='solar_native_failed')
                try:
                    source=await create_solar(self.hass,self._solar_plane,coords,self._solar_home)
                except ValueError:return self.async_abort(reason='solar_native_failed')
                weather_ok=True
                if user_input.get('open_meteo'):
                    try:weather_ok=await create_weather(self.hass,coords)
                    except ValueError:weather_ok=False
                if not weather_ok:
                    # No creation or alteration of zones without a separate user action.
                    from homeassistant.components import persistent_notification
                    await persistent(self.hass,'weather_setup','Open-Meteo: pro ověřenou polohu není dostupná odpovídající zóna nebo nativní průvodce. Nastav ji v HA → Zařízení a služby → Přidat integraci → Open-Meteo. Forecast.Solar může fungovat samostatně.',title='Smart Energy AI – počasí',notification_id='energie_ai_solar_weather')
                return await self._save_solar(source)
        return self.async_show_form(step_id='solar_confirm',data_schema=solar_schema.Schema({
            solar_schema.Required('candidate',default='0'):solar_schema.In(choices),
            solar_schema.Required('confirm',default=False):bool,
            solar_schema.Required('open_meteo',default=True):bool,
        }),description_placeholders={'plane':str(self._solar_plane['declination'])+'° / '+str(self._solar_plane['azimuth'])+'° / '+str(self._solar_plane['modules_power']/1000)+' kWp'},errors=errors)

    async def async_step_repair_missing(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        old=standalone_options({},self.config_entry.options)
        missing=missing_settings(old,self.hass.states.get)
        if not missing:return self.async_abort(reason='nothing_missing')
        errors={}
        if user_input is not None:
            entities=dict(old.get('entities') or {})
            updated=dict(old,entities=entities)
            for k in missing:
                if k not in user_input:continue
                if k.startswith('hdo_'):
                    updated[k]=user_input[k]
                else:
                    selected=user_input.get(k)
                    if not selected:continue
                    if not selection_valid(k,selected,entities.get(k),self.external_state):
                        errors[k]='incompatible_entity'
                    else:entities[k]=selected
            if any(k.startswith('hdo_') and k in user_input for k in missing):
                try:weekly_schedule(updated.get('hdo_workdays'),updated.get('hdo_weekend'))
                except ValueError:errors['base']='invalid_schedule'
                updated['hdo_timezone']=self.hass.config.time_zone
            if duplicate_measurements(entities):errors['base']='duplicate_source'
            if not errors:
                co=getattr(self.config_entry,'runtime_data',None)
                if co and co.live.data['mode']=='LIVE':
                    return await self.save_running(co,dict(self.config_entry.options),updated)
                if co:
                    async with co.live.gate:
                        if self.busy():return self.async_abort(reason='live_active')
                        co.live.generation+=1
                        co.live.preview=None
                        co.configuration_pending=updated!=dict(self.config_entry.options)
                        return self.async_create_entry(title='',data=updated)
                return self.async_create_entry(title='',data=updated)
        form={}
        for k in missing:
            if k.startswith('hdo_'):
                form[vol.Required(k,default=(user_input or {}).get(k,old.get(k,'')))]=str
                continue
            states=self.external_states()
            found=selection_candidates(k,states)
            suggested=candidates(k,states)
            domains=source_domains(k)
            chosen=(user_input or {}).get(k)
            if chosen not in found:chosen=suggested[0] if len(suggested)==1 and suggested[0] in found else None
            form[vol.Optional(k,description={'suggested_value':chosen} if chosen else {})]=EntitySelector(EntitySelectorConfig(domain=domains,include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
        return self.async_show_form(step_id='repair_missing',data_schema=vol.Schema(form),errors=errors,
            description_placeholders={'missing':', '.join(CONFIG_LABELS[k] for k in missing)})

def make_step(step):
    async def show(self,user_input=None):return await self.page(step,user_input)
    return show
for name in [*FIELDS,'limits','manual_hdo','registers','notifications']:
    setattr(Wizard,'async_step_'+name,make_step(name))
