"""Czech guided setup and editable options. Optional empty selections stay empty."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.selector import EntitySelector,EntitySelectorConfig,NumberSelector,NumberSelectorConfig,NumberSelectorMode
from .fields import FIELDS,PARAMS

FLAGS={'alerts':True,'paired':True,'read_model':True,'paused':False,'wallbox':False,'vehicle':False,'modules':False,'summer':False}
class Wizard:
    async def start(self,step,data):
        if data is None:
            old=dict(self.config_entry.options) if step=='init' else {}
            self.saved=old
            self.values={}
            self.selected={}
            defaults=dict(FLAGS,paired=self.hass.states.get('input_boolean.energie_centralni_stop') is not None,wallbox=self.hass.states.get('sensor.myenergi_wallbox1_power_charging') is not None,
                vehicle=self.hass.states.get('sensor.el999hb_state_of_charge') is not None,
                modules=self.hass.states.get(FIELDS['modules'][0][1]) is not None)
            form={vol.Required(k,default=old.get(k,v)):bool for k,v in defaults.items()}
            form[vol.Required('minutes',default=old.get('minutes',5))]=NumberSelector(NumberSelectorConfig(min=1,max=15,step=1,mode=NumberSelectorMode.BOX))
            return self.async_show_form(step_id=step,data_schema=vol.Schema(form))
        self.values.update(data)
        self.pages=['core','bms','meters','tariffs','legacy' if data['paired'] else 'limits']
        self.pages.extend(k for k in ('modules','wallbox','vehicle','summer') if data[k])
        return await self.page(self.pages[0],None)

    async def page(self,step,data):
        errors={}
        if data is not None:
            # Missing optional meters disable only the corresponding estimate.
            if not errors:
                for key,e,_,_ in FIELDS.get(step,[]):
                    if data.get(key):self.selected[key]=data[key]
                self.values.update({k:v for k,v in data.items() if k not in self.selected})
                i=self.pages.index(step)+1
                if i<len(self.pages):return await self.page(self.pages[i],None)
                self.values['entities']=self.selected
                if isinstance(self,config_entries.OptionsFlow):
                    co=getattr(self.config_entry,'runtime_data',None)
                    if co:
                        async with co.live.gate:
                            if co.live.closing or co.live.data['mode']=='LIVE' or co.live.data.get('snapshot'):
                                return self.async_abort(reason='live_active')
                            # A previously calculated preview cannot be armed after options changed.
                            co.live.generation+=1
                            co.live.preview=None
                            return self.async_create_entry(title='',data=self.values)
                    return self.async_create_entry(title='',data=self.values)
                return self.async_create_entry(title='Smart Energy AI',data={},options=self.values)
        form={}
        old=self.saved.get('entities',{})
        for k,e,_,_ in FIELDS.get(step,[]):
            required=step=='core' or k=='stop'
            chosen=(data or {}).get(k) or old.get(k)
            if not chosen and ('entities' not in self.saved or not self.saved.get(step,True)) and self.hass.states.get(e):chosen=e
            if not chosen and k=='volts' and self.hass.states.get('sensor.deye_stridac_battery_voltage') and not self.saved:
                soc=self.hass.states.get(self.selected.get('soc','sensor.deye_stridac_battery'))
                if not soc or 'BMS Voltage' not in soc.attributes:chosen='sensor.deye_stridac_battery_voltage'
            field=vol.Required if required else vol.Optional
            domains=['binary_sensor','input_boolean'] if k in ('nt','stop') else ['sensor','number','input_number','input_datetime'] if k in ('cartarget','expiry','amps','volts','maxamps') else ['sensor']
            form[field(k,description={'suggested_value':chosen} if chosen else {})]=EntitySelector(EntitySelectorConfig(domain=domains))
        if step=='meters':
            for k in ('invert_grid','invert_battery'):form[vol.Required(k,default=self.saved.get(k,False))]=bool
        if step=='limits':
            for k,(v,lo,hi,_,_) in PARAMS.items():form[vol.Required(k,default=self.saved.get(k,v))]=NumberSelector(NumberSelectorConfig(min=lo,max=hi,step='any',mode=NumberSelectorMode.BOX))
        if step=='summer':
            for k,v,lo,hi in [('heater_kw',2,0.1,20),('water_target',55,10,90),('summer_soc',80,0,100),('margin_kw',0.2,0,10)]:
                form[vol.Required(k,default=self.saved.get(k,v))]=NumberSelector(NumberSelectorConfig(min=lo,max=hi,step='any',mode=NumberSelectorMode.BOX))
        return self.async_show_form(step_id=step,data_schema=vol.Schema(form),errors=errors)

class Flow(Wizard,config_entries.ConfigFlow,domain='energie_ai_sim'):
    VERSION=1
    async def async_step_user(self,user_input=None):
        await self.async_set_unique_id('energie_ai_sim')
        self._abort_if_unique_id_configured()
        return await self.start('user',user_input)
    @staticmethod
    @callback
    def async_get_options_flow(config_entry):return Options()

class Options(Wizard,config_entries.OptionsFlow):
    async def async_step_init(self,user_input=None):
        co=getattr(self.config_entry,'runtime_data',None)
        if co and (co.live.data['mode']=='LIVE' or co.live.data.get('snapshot')):
            return self.async_abort(reason='live_active')
        return await self.start('init',user_input)

def make_step(step):
    async def show(self,user_input=None):return await self.page(step,user_input)
    return show
for name in [*FIELDS,'limits']:
    setattr(Wizard,'async_step_'+name,make_step(name))
