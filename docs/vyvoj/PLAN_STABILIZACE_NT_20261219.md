# Stabilizace NT — 19.12.2026

Reference: Energie_AI_v2_6_4_FINAL_OPRAVENO(6).zip, core/nt_baterie.py 285–465; stabilization-1.3.x custom_components/energie_ai_sim/live.py 188–260. Bez nového rozvoje.

## Plán
1. Audit řízení Deye a blokací.
2. Oprava NT nabíjení a obnovy registrů.
3. Souběh baterie, domácnosti, EV a prodeje.
4. Odstranění SIM, restart a STOP.
5. Úplná diagnostika 24h, sanitizace veřejného exportu, manifest.
6. Regrese, replay, závěrečný audit a release.

## Blok 01 — výsledky statického porovnání
- 2.6.4 výslovně připouští řízení podle platných aktuálních NT senzorů při neplatném budoucím HDO rozvrhu; live.py:200 odmítá celý provoz. Oddělit plánování od provedení schváleného okna. Aktuální NT a zbývající čas musí být důvěryhodné.
- 2.6.4 want_charge pro AI vyžaduje aktivní charge, NT, zbývající čas, platné SOC pod cílem a nepřítomnost manuálního prodeje. live.py:205 navíc vyžaduje aktuální spot. Odstranit tuto závislost pro již schválené NT nabíjení; ověřit policy.runtime_block zvlášť. Prodej neměnit bez samostatného auditu.
- 2.6.4 nastavuje všech šest power/SOC a Grid, TOU Week, GRID on; časovač volitelný. live.py:229–245 vyžaduje časovač a budoucí HDO okno, minimálně 180 s. Obnovit referenční mechanismus po ověření spolehlivého ukončení a obnovy i po restartu; nepřidávat nový přepínač bez zadání.
- live.py:227 spojuje target<=SOC, target<LOW a power<0.1 do jednoho důvodu. Rozlišit diagnostiku; konflikt LOW=99 při NT domácnosti řešit koordinací vlastníka, nikoli slepým snížením LOW.
- Zachovat fyzické limity BMS, validitu SOC, rozsah/krok registrů, vlastnictví, STOP, zálohu a obnovu. 2.6.4 při ukončení nejprve zakáže Grid ve všech šesti programech, pak obnovuje snapshot.
- 2.6.4 omezuje baterii na 3 kW při požadavku auta nebo skutečném nabíjení. Ověřit v bloku 03.

Stav: statické porovnání uvedených úseků dokončeno, širší policy a aktuální incidentové logy neověřeny. Žádné runtime změny ani testy v tomto bloku. Příčina konkrétního incidentu není prokázána. Blok 02 musí doplnit testy výše uvedených rozdílů před vydáním.
