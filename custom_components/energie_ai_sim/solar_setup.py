"""Admin-initiated optional native integrations; no direct config entry writes.
Private address/location only in flow memory and the native HA entry.
"""
import asyncio
import math
from collections.abc import Mapping
from .solar_forecast import finite

GEOCODE='https://ags.cuzk.gov.cz/arcgis/rest/services/RUIAN/MapServer/exts/GeocodeSOE/findAddressCandidates'

def location(lat,lon):
    if not finite(lat) or not finite(lon) or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('Neplatná poloha')
    return dict(latitude=lat,longitude=lon)

def plane(azimuth,tilt,unit,kwp):
    if not all(finite(v) for v in (azimuth,tilt,kwp)) or not 0<=azimuth<=360 or not .1<=kwp<=100 or tilt<0 or unit not in ('deg','percent') or unit=='deg' and tilt>90 or unit=='percent' and tilt>1000:raise ValueError('Neplatné parametry panelů')
    degrees=math.degrees(math.atan(tilt/100)) if unit=='percent' else tilt
    # Native form currently accepts integer angles and total module watts.
    return dict(azimuth=round(azimuth)%360,declination=round(degrees),modules_power=round(kwp*1000))

def address_query(data):
    fields=[data.get(k) for k in ('street','city','postcode')]
    if data.get('country')!='CZ' or any(not isinstance(v,str) or not v.strip() for v in fields):raise ValueError('Neplatná česká adresa')
    q=', '.join(v.strip() for v in fields)
    if len(q)>100:raise ValueError('Adresa příliš dlouhá')
    return q

def candidates(payload):
    if not isinstance(payload,Mapping) or payload.get('error'):raise ValueError('Geokódování selhalo')
    sr=payload.get('spatialReference',{})
    if not isinstance(sr,Mapping) or 4326 not in (sr.get('wkid'),sr.get('latestWkid')):raise ValueError('Neověřený souřadnicový systém')
    out=[]
    rows=payload.get('candidates')
    if not isinstance(rows,list):raise ValueError('Neplatné výsledky')
    for row in rows[:10]:
        if not isinstance(row,Mapping):continue
        point=row.get('location');label=row.get('address');score=row.get('score')
        if not isinstance(point,Mapping) or not isinstance(label,str) or not label.strip() or not finite(score) or score<70:continue
        try:coords=location(point.get('y'),point.get('x'))
        except ValueError:continue
        if not (48<=coords['latitude']<=52 and 12<=coords['longitude']<=19):continue
        out.append(dict(label=label[:300],coordinates=coords))
    if not out:raise ValueError('Adresa nenalezena')
    return out

async def geocode(hass,data):
    if data.get('consent') is not True:raise ValueError('Chybí souhlas s předáním adresy')
    q=address_query(data)
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    session=async_get_clientsession(hass)
    async with asyncio.timeout(12):
        async with session.get(GEOCODE,params={'SingleLine':q,'outSR':'4326','maxLocations':'5','outFields':'Addr_type,Loc_name','f':'json'},allow_redirects=False) as response:
            if response.status!=200:raise ValueError('Geokódování nedostupné')
            return candidates(await response.json(content_type=None))

async def create_native(hass,domain,steps):
    """Use only the known public user config flow steps. If HA changes
    the contract, abort and direct the administrator to its own wizard.
    """
    flow=hass.config_entries.flow;fid=None
    try:
        async with asyncio.timeout(45):
            result=await flow.async_init(domain,context={'source':'user'})
            fid=result.get('flow_id')
            for expected,fields in steps:
                if result.get('type')!='form' or result.get('step_id')!=expected:raise ValueError('Nepodporovaný průvodce')
                result=await flow.async_configure(fid,user_input=fields)
            if result.get('type')!='create_entry':raise ValueError('Nativní konfigurace nepotvrzena')
            entry=result.get('result')
            if entry is None or entry.domain!=domain:raise ValueError('Nativní konfigurace nepotvrzena')
            return entry.entry_id
    except asyncio.CancelledError:raise
    except Exception:
        if fid:
            try:flow.async_abort(fid)
            except Exception:pass
        raise ValueError('Použij nativní průvodce Home Assistantu') from None

async def create_solar(hass,params,coords,use_home):
    fields=dict(params)
    if not use_home:fields['coordinates']=coords
    return await create_native(hass,'forecast_solar',[('user',dict(location='home' if use_home else 'fixed',declination_source='fixed',azimuth_source='fixed')),('plane',fields)])

def matching_zone(hass,coords):
    for st in hass.states.async_all('zone'):
        a=st.attributes
        lat,lon=a.get('latitude'),a.get('longitude')
        if finite(lat) and finite(lon) and abs(lat-coords['latitude'])<.0001 and abs(lon-coords['longitude'])<.0001:return st.entity_id
    return None

async def create_weather(hass,coords):
    zone=matching_zone(hass,coords)
    if not zone:return False
    if any(e.data.get('zone')==zone for e in hass.config_entries.async_entries('open_meteo')):return True
    await create_native(hass,'open_meteo',[('user',{'zone':zone})])
    return True
