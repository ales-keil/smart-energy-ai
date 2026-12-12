# Provozní audit po 1.4.2 — 2026-12-11
Pouze evidence po pokynu vlastníka k analýze, žádný nový vývoj ani release. Soukromý export, adresy, entity, časové řady a konkrétní provozní hodnoty nejsou publikovány.

- REQ-141-03: potvrzeno, že zdroj externí předpovědi v kontrolovaném exportu není nakonfigurován. OptionsFlow v tagu v1.4.2 obsahuje Počasí a FVE, vypnuto / existující / nová konfigurace, potvrzení polohy a parametrů. Open-Meteo je volitelné a není samostatným numerickým vstupem solveru. Automatická konfigurace a dostupnost služby v reálném HA zatím neověřeny.
- FIX-141-02/06: provozní záznam potvrzuje nedostatečný počet unikátních variant; generátor vyčerpal kombinace, většina duplicitní, žádné odmítnuté či neprohledané pokusy; současně chyběly zítřejší ceny. Nutný cílený replay a ověření prostoru skutečně rozdílných přípustných strategií. Nevytvářet umělé duplicity.
- A04: potvrzeno skutečné odmítnutí uložení varianty v běžné době výběru (hláška Změnil se model nebo je nedostupný). variant_selection.py check_revision porovnává otisk celého modelu nebo nedostupnost modelu. Přesný důvod větve odmítnutí zatím neodlišen. Ověřit relevantní změny vs běžné učení, zachovat tvrdé bezpečnostní kontroly.
- FIX-141-07: historické vysoké horní odhady byly potvrzeny na skutečných plánovacích záznamech. Odpovídají výpočtu doby krát maximální příkazový výkon krát NT cenu, nikoli očekávanému nominálnímu výkonu. V aktuálním 1.4.2 záznamu jsou expected_cash a horní odhad oddělené. Konkrétní skutečné budoucí náklady neověřeny.
- FIX-141-05: nová domácí evidence má v exportu velmi nízké pokrytí; část historie před aktualizací není v novém účtu doložena. Ověřit alokaci po delším sběru, nulové částečné hodnoty nepovažovat za celodenní statistiku.
- Stav řadiče: SIM, bez aktivního plánu, SQLite quick_check OK, přítomny známé konflikty s původním profilem 2.x; LIVE neověřen.
- Diagnostický export vykazuje velmi vysoký objem opakovaných plánovacích a provozních záznamů, DEBUG a export Vše. Změřit samostatně růst DB, logů, redundanci exportu; bez automatického mazání dat a bez změn retence bez pokynu.
- EQV: viz AKCEPTACE_1_4_2_EQV.md. Dosavadní otevřené vady auditu zůstávají evidované.

Rozsah: soukromě přečten manifest, model, stav řadiče, evidence energie, cíleně zpracovány plánovací záznamy a provozní logy 1.4.2, historické vysoké odhady. Neproveden úplný deterministický replay všech historických cyklů ani fyzická zkouška. Žádné úpravy runtime, main, tagu či releasu.
