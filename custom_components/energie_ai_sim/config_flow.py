"""Czech guided setup and editable options. Optional empty selections stay empty."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector,EntitySelectorConfig,NumberSelector,NumberSelectorConfig,NumberSelectorMode
from .fields import FIELDS,PARAMS
from .const import CONFIG_SCHEMA_VERSION
from .migration import migrate_options
from .setup_sources import hdo_form_values, hdo_from_form, register_candidates
from .setup_sources import candidates,compatible,weekly_schedule
from .device_profile import keys as register_keys,aliases
from .config_check import missing_settings, LABELS as CONFIG_LABELS

FLAGS={'alerts':True,'paired':True,'read_model':True,'paused':False,'wallbox':False,'vehicle':False,'modules':False,'summer':False}
class Wizard:
    async def start(self,step,data):
        if data is None:
            old=dict(self.config_entry.options) if step=='init' else {}
            self.saved=old
            self.values=dict(old)
            self.selected=dict(old.get('entities') or {})
            defaults=dict(FLAGS,paired=self.hass.states.get('input_boolean.energie_centralni_stop') is not None,wallbox=self.hass.states.get('sensor.myenergi_wallbox1_power_charging') is not None,
                vehicle=self.hass.states.get('sensor.el999hb_state_of_charge') is not None,
                modules=self.hass.states.get(FIELDS['modules'][0][1]) is not None)
            form={vol.Required(k,default=old.get(k,v)):bool for k,v in defaults.items()}
            form[vol.Required('minutes',default=old.get('minutes',5))]=NumberSelector(NumberSelectorConfig(min=1,max=15,step=1,mode=NumberSelectorMode.BOX))
            return self.async_show_form(step_id=step,data_schema=vol.Schema(form))
        self.values.update(data)
        return await self.async_step_sources()

    async def async_step_sources(self,user_input=None):
        if user_input is None:
            states=self.hass.states.async_all()
            found=lambda k:'Nalezeno ('+str(len(candidates(k,states)))+')' if candidates(k,states) else 'Nenalezeno'
            return self.async_show_form(step_id='sources',description_placeholders={'soc':found('soc'),'hdo':found('schedule'),'price':found('price')},data_schema=vol.Schema({vol.Required('hdo_source',default=self.saved.get('hdo_source','entity' if candidates('schedule',states) else 'manual')):vol.In(['entity','manual'])}))
        self.values.update(user_input)
        data=self.values
        self.pages=['core','bms','meters','tariffs','legacy' if data['paired'] else 'limits']
        if data['hdo_source']=='manual':self.pages.insert(0,'manual_hdo')
        self.pages.extend(k for k in ('modules','wallbox','vehicle','summer') if data[k])
        if not data['paired']:self.pages.append('registers')
        self.pages.append('notifications')
        return await self.page(self.pages[0],None)

    def notify_services(self):
        return ['notify.'+k for k in sorted(self.hass.services.async_services().get('notify',{})) if k.startswith('mobile_app_')]

    async def page(self,step,data):
        errors={}
        fields=[f for f in FIELDS.get(step,[]) if not (self.values.get('hdo_source')=='manual' and f[0] in ('schedule','expiry','duration'))]
        if data is not None:
            if step=='notifications':
                service=data.get('notify_service','')
                if service and service not in self.notify_services() and service!=self.saved.get('notify_service'):errors['base']='invalid_notify'
            if step=='registers':
                try:
                    registers={key:data.get('reg_'+str(i)) for i,key in enumerate(register_keys()) if data.get('reg_'+str(i))}
                    aliases({'device_registers':registers})
                    for key,actual in registers.items():
                        if actual not in register_candidates(key,self.hass.states.async_all()) and actual!=self.saved.get('device_registers',{}).get(key):raise ValueError('Nesprávný typ registru')
                    data={'device_registers':registers}
                except ValueError:errors['base']='invalid_registers'
            if step=='manual_hdo':
                try:data=dict(hdo_from_form(data),hdo_timezone=self.hass.config.time_zone)
                except ValueError:errors['base']='invalid_schedule'
            for k,_,_,_ in fields:
                if data.get(k):
                    st=self.hass.states.get(data[k])
                    if (st is None or not compatible(k,st.entity_id,st.attributes,st.state)) and data[k]!=self.saved.get('entities',{}).get(k):errors[k]='incompatible_entity'
            # Missing optional meters disable only the corresponding estimate.
            if not errors:
                for key,e,_,_ in fields:
                    if data.get(key):self.selected[key]=data[key]
                    else:self.selected.pop(key,None)
                self.values.update({k:v for k,v in data.items() if k not in {f[0] for f in fields}})
                i=self.pages.index(step)+1
                if i<len(self.pages):return await self.page(self.pages[i],None)
                self.values['entities']=self.selected
                self.values=migrate_options({},self.values)
                if isinstance(self,config_entries.OptionsFlow):
                    co=getattr(self.config_entry,'runtime_data',None)
                    if co:
                        async with co.live.gate:
                            if co.live.closing or co.live.data['mode']=='LIVE' or co.live.data.get('snapshot') or co.live.pending or co.live.corrupt:
                                return self.async_abort(reason='live_active')
                            # A previously calculated preview cannot be armed after options changed.
                            co.live.generation+=1
                            co.live.preview=None
                            return self.async_create_entry(title='',data=self.values)
                    return self.async_create_entry(title='',data=self.values)
                return self.async_create_entry(title='Smart Energy AI',data={},options=self.values)
        form={}
        old=self.saved.get('entities',{})
        for k,e,_,_ in fields:
            required=k in ('soc','schedule','stop','price')
            chosen=(data or {}).get(k) or old.get(k)
            found=candidates(k,self.hass.states.async_all(),e)
            # Keep previously selected entities during an outage, never silently remap.
            if old.get(k) and old[k] not in found:found.append(old[k])
            if not chosen and ('entities' not in self.saved or not self.saved.get(step,True)) and self.hass.states.get(e):chosen=e
            if not chosen and k=='volts' and self.hass.states.get('sensor.deye_stridac_battery_voltage') and not self.saved:
                soc=self.hass.states.get(self.selected.get('soc','sensor.deye_stridac_battery'))
                if not soc or 'BMS Voltage' not in soc.attributes:chosen='sensor.deye_stridac_battery_voltage'
            if chosen not in found:chosen=None
            if not chosen and len(found)==1 and (required or not self.saved) and k not in ('nt','stop','amps','maxamps','volts'):chosen=found[0]
            if k in ('amps','volts','maxamps') and not old.get(k):
                soc=self.hass.states.get(self.selected.get('soc',''))
                if soc and {'amps':'BMS Charging Current','volts':'BMS Voltage','maxamps':'BMS Max Charging Current'}[k] in soc.attributes:chosen=None
            field=vol.Required if required else vol.Optional
            domains=['binary_sensor','input_boolean'] if k in ('nt','stop') else ['sensor','number','input_number','input_datetime'] if k in ('cartarget','expiry','amps','volts','maxamps') else ['sensor']
            form[field(k,description={'suggested_value':chosen} if chosen else {})]=EntitySelector(EntitySelectorConfig(domain=domains,include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
        if step=='notifications':
            available=['',*self.notify_services()]
            selected=self.saved.get('notify_service','')
            if selected and selected not in available:available.append(selected)
            form[vol.Required('notify_service',default=selected)]=vol.In(available)
        if step=='registers':
            prior=self.saved.get('device_registers',{})
            for i,key in enumerate(register_keys()):
                chosen=prior.get(key,key)
                found=register_candidates(key,self.hass.states.async_all())
                if key in prior and chosen not in found:found.append(chosen)
                form[vol.Optional('reg_'+str(i),description={'suggested_value':chosen} if chosen in found else {})]=EntitySelector(EntitySelectorConfig(domain=key.split('.')[0],include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
        if step=='manual_hdo':
            defaults=hdo_form_values(self.saved)
            for k,v in defaults.items():
                form[vol.Optional(k,default=(data or {}).get(k,v))]=str
        if step=='meters':
            for k in ('invert_grid','invert_battery'):form[vol.Required(k,default=self.saved.get(k,False))]=bool
        if step=='limits':
            for k,(v,lo,hi,_,_) in PARAMS.items():form[vol.Required(k,default=self.saved.get(k,v))]=NumberSelector(NumberSelectorConfig(min=lo,max=hi,step='any',mode=NumberSelectorMode.BOX))
        if step=='summer':
            for k,v,lo,hi in [('heater_kw',2,0.1,20),('water_target',55,10,90),('summer_soc',80,0,100),('margin_kw',0.2,0,10)]:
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
    def busy(self):
        co=getattr(self.config_entry,'runtime_data',None)
        return bool(co and (co.live.closing or co.live.data['mode']=='LIVE' or co.live.data.get('snapshot') or co.live.pending or co.live.corrupt))

    async def async_step_init(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        if user_input is None:
            missing=missing_settings(self.config_entry.options,self.hass.states.get)
            if missing:
                return self.async_show_menu(step_id='init_missing',menu_options=['repair_missing','full'],
                    description_placeholders={'missing':', '.join(CONFIG_LABELS[k] for k in missing)})
        return await self.start('init',user_input)

    async def async_step_init_missing(self,user_input=None):
        # HA menus route the selected option via its step id.
        return await self.async_step_init()

    async def async_step_full(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        # Full wizard keeps the existing init form and defaults.
        return await self.start('init',user_input)

    async def async_step_repair_missing(self,user_input=None):
        if self.busy():return self.async_abort(reason='live_active')
        old=dict(self.config_entry.options)
        missing=missing_settings(old,self.hass.states.get)
        if not missing:return self.async_abort(reason='nothing_missing')
        errors={}
        if user_input is not None:
            entities=dict(old.get('entities') or {})
            updated=dict(old,entities=entities)
            for k in missing:
                if k.startswith('hdo_'):
                    updated[k]=user_input.get(k,'')
                else:
                    selected=user_input.get(k)
                    st=self.hass.states.get(selected) if selected else None
                    if st is None or not compatible(k,st.entity_id,st.attributes,st.state):
                        errors[k]='incompatible_entity'
                    else:entities[k]=selected
            if any(k.startswith('hdo_') for k in missing):
                try:weekly_schedule(updated.get('hdo_workdays'),updated.get('hdo_weekend'))
                except ValueError:errors['base']='invalid_schedule'
                updated['hdo_timezone']=self.hass.config.time_zone
            if not errors:
                co=getattr(self.config_entry,'runtime_data',None)
                if co:
                    async with co.live.gate:
                        if self.busy():return self.async_abort(reason='live_active')
                        co.live.generation+=1
                        co.live.preview=None
                        return self.async_create_entry(title='',data=updated)
                return self.async_create_entry(title='',data=updated)
        form={}
        for k in missing:
            if k.startswith('hdo_'):
                form[vol.Required(k,default=(user_input or {}).get(k,old.get(k,'')))]=str
                continue
            found=candidates(k,self.hass.states.async_all())
            domains=['binary_sensor','input_boolean'] if k=='stop' else ['sensor','number','input_number'] if k=='amps' else ['sensor']
            chosen=(user_input or {}).get(k)
            if chosen not in found:chosen=found[0] if len(found)==1 else None
            form[vol.Required(k,description={'suggested_value':chosen} if chosen else {})]=EntitySelector(EntitySelectorConfig(domain=domains,include_entities=found,exclude_entities=[] if found else [st.entity_id for st in self.hass.states.async_all()]))
        return self.async_show_form(step_id='repair_missing',data_schema=vol.Schema(form),errors=errors,
            description_placeholders={'missing':', '.join(CONFIG_LABELS[k] for k in missing)})

def make_step(step):
    async def show(self,user_input=None):return await self.page(step,user_input)
    return show
for name in [*FIELDS,'limits','manual_hdo','registers','notifications']:
    setattr(Wizard,'async_step_'+name,make_step(name))
