# Etapa 3/5 — automatizace a bezpečnost (dev.8)

Referenční zdroj: uživatelem dodaný Energie AI 2.6.4 FINAL OPRAVENO, `config/packages/energie_ai/automatizace_fve.yaml` (auto_rizeni_jadro, FVE prodej), `core/energy_coordination.py`, Python řadič baterie. Porovnání rozhodovacích podmínek a sekvencí, nikoli vykonání YAML v HA. Nové regresní testy jsou v `test_stage3_128.py`.

| Režim | Ověřená pravidla v offline testech | Rozdíl / omezení |
|---|---|---|
| Auto NT | NT, časová rezerva, dosažení cíle, hystereze, minimum opakovaného startu, odpojení 60 s a opětovné připojení | Integrace používá uložený původní Low SOC; 2.6.4 také používá pomocník endcharging_soc. Výpadek dat vede k přísnější obnově, nikoli 90s toleranci. |
| Auto FVE | Minimum SOC, hystereze startu a pokračování, ukončení a STOP | FAST s rezervou; povolené stavy a přechody nejsou testovány na skutečném Zappi. |
| Auto Grid | FAST, Low SOC 99, návrat, vlastnictví | Pouze potvrzené fyzické vstupy. |
| Domácnost NT | 99 %, 5 min před koncem, sdílená ochrana s NT/Grid, zachování Low SOC po STOP auta při stále platné ochraně domu | Nezávislé souběžné vlastnictví s každým typem bateriové akce není dokonale shodné. |
| Ruční nabíjení | Časové okno, SOC, BMS, potvrzení všech šesti programů, obnova | Striktnější platnost HDO i pro ruční režim. |
| Ruční prodej | Priorita před autem/domem, limity, výchozí export a Low SOC, návrat; čas se nespustí před převzetím bezpečné zálohy | Výkon po prodeji 0–20 W, bezpečnostní minimum SOC 20 %, délka od převzetí transakce (konzervativnější než potvrzený běh). |
| Baterie AI | Referenční rozhodnutí při startu, ruční i AI souběh s autem, potvrzené omezení 3 kW, STOP při odchylce | Přechody mezi různými typy aktivní akce stále mohou vyžadovat úplnou obnovu a nový start. Adaptivní výpočty a ekonomika jsou etapa 4. |

## Změny bezpečnosti

- Všechny služby zařízení procházejí jedinou zapisovací bránou. Readback musí být novější než čas povelu. Jiný běžný povel nesmí zahodit nepotvrzený předchozí povel.
- Při STOP a nepotvrzeném native povelu se trvale zaznamená kompenzační záměr a vynutí bezpečný zápis i tehdy, když staré měření již vypadá bezpečně. Obnova stále vyžaduje nová potvrzení. Restart zachová žurnál. Zpožděné cloudové povely nejsou hardwarově vyloučeny.
- Při souběhu se přednostně zastaví Zappi, dostupné Grid programy se vypínají i při nedostupnosti jiného registru. Před FAST musí být všech šest výkonů nejvýše 3000 W a nové fyzické měření minimálně 30 s v limitu 3300 W (DC tolerance reference, nikoli garantovaný příkon ze sítě). Zappi STOP a nové fyzické údaje s čekáním 180 s před uvolněním rezervy.
- Při zpřísnění cíle SOC, výkonu nebo limitu prodeje se neudržuje původní akce mimo nový bezpečný rozsah. Před zápisem se znovu validuje akce.
- Domácnost NT a Auto NT/Grid sdílí Low SOC 99 bez změny fyzických hodnot jen při kompatibilních setpointech. Při ukončení auta je možné předat uloženou původní hodnotu domácnosti, pouze po potvrzeném STOP, bez chyby a bez konkurenčního požadavku. Centrální STOP vždy obnovuje původní hodnoty.

## Co není prokázáno

Skutečný HA Core, hardware, cloudové zpoždění Zappi, všechny kombinace a závody původního YAML, nezávislá fyzická pojistka prodeje při výpadku HA, univerzální zámek proti neznámému externímu řadiči, úplná 1:1 funkční shoda. Ruční HDO pro LIVE zůstává zakázané. SIM neprovádí žádné fyzické zápisy. Při ztrátě vlastnictví se neprovádí ani obnova, žurnál zůstává pro bezpečné řešení. Pro skutečné nasazení zatím ponechat 2.6.4 a SIM.
