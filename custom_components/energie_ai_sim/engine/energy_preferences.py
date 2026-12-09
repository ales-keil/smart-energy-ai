"""Optional planning preferences. Defaults keep 2.6.1 objective."""
POWER='input_select.nt_baterie_vykon_rezim'
CHARGE='input_select.nt_baterie_strategie_nabijeni'
SALE='input_select.nt_baterie_strategie_prodeje'
SALE_DURATION='input_select.nt_baterie_sale_duration'
SALE_DURATIONS=('30 min','AI','15 min')
RESERVE='input_select.nt_baterie_rezerva_rezim'
LOAD='input_select.nt_baterie_spotreba_rezim'
DEVIATION='input_select.nt_baterie_odchylka_rezim'
TEST='input_boolean.nt_baterie_test_nabijeni'
LEGACY='Dosavadní nastavení'
FIXED='Nastavený výkon';BMS='Aktuální BMS';ADAPT='Adaptivní BMS a historie'
MAX_SALE='Maximalizace následného prodeje';MAX_NT='Maximální využití NT';NEEDED='Pouze pro plánovaný prodej';SMART='Adaptivní podle cen a domu'
CONT='Souvislý prodej';PEAK='Cenové špičky';MIX='Kombinace podle cen';AI='AI preference'
NOTIFY='Pouze upozornit';REPLAN='Upozornit a přepočítat';MAJOR='Upozornit a přepočítat významnou odchylku'
def state(s,e,d=LEGACY):return s.get(e,{}).get('state',d)
def dynamic(s):return state(s,POWER) in (BMS,ADAPT) or state(s,POWER)==LEGACY and state(s,'input_boolean.nt_baterie_bms_plan')=='on'
def adaptive(s):return state(s,POWER)==ADAPT or state(s,POWER)==LEGACY and (dynamic(s) or state(s,CHARGE)==MAX_SALE)
