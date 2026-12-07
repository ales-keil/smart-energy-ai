# Stabilizace Smart Energy AI – pět etap

Každá etapa: samostatný commit, kumulativní CHANGELOG, kompletní instalační strom, test report, ověření nahraných souborů. Bez samovolného LIVE. Publikovat až po splnění dostupných offline testů; skutečný HA ověřovat postupně. Starší konfiguraci a data nemazat. Provozní data zůstávají soukromá.

| Etapa | Rozsah | Akceptace |
|---|---|---|
| 1 – start, měření a diagnostika | Oprava pozdní dostupnosti zdrojů, refresh, správný stav SIM/STOP, logy | Offline hotovo dev.6, čeká skutečný HA: SOC/BMS/HDO/ceny a kontinuální cykly |
| 2 – instalace a migrace | Kumulativní migrace, vlastní entity, doplnění konfigurace, předpoklady, HDO a mapování | Offline hotovo dev.7: známá schémata, záloha, rollback, kopie reálné DB; čeká skutečný HA a kompletní historické fixture |
| 3 – automatizace a bezpečnost | Auto NT/FVE/Grid, domácnost NT, ruční režimy, souběh 3 kW, STOP, vlastnictví a návrat hodnot | Offline hotovo dev.8: regrese sedmi režimů, souběh, STOP, předání Low SOC, SIM bez zápisů; čeká skutečný HA a fyzické ověření |
| 4 – AI, data a ekonomika | Adaptivní plán, učení, finanční historie a FIFO, notifikace, zálohy | Offline hotovo dev.9: 3 shodné referenční scénáře, 11 regresí, účetnictví, Recorder, zálohy; čeká reálné HA a data |
| 5 – rozhraní a vydání | Čtyři desktopové panely 1:1, diagnostika na jednom místě, dokumentace, verzování a CI | Kandidát rc.1: desktopové doplnění, API, 129 úspěšných offline testů, CI workflow; skutečný HA a vizuální 1:1 čekají. |

Etapy 1–4 jsou ověřeny offline v uvedeném rozsahu, nikoli v reálném HA. Etapa 5 implementována v uvedeném rozsahu jako kandidát; produkční akceptace zůstává otevřená. Úplná shoda 2.6.4 není doložena. Část funkcí již existuje, vyžaduje ověření a dokončení. Mobilní zjednodušené pohledy mimo rozsah.
