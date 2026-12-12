# 1.4.3 — blok 01 STOP (A01/A02)
Výslovný pokyn vlastníka 2026-12-11. Výchozí SHA 2e16bac6ff6713c0361710f073deaa6d9f9d589b. Pouze STOP, bezpečnost a testy; manifest/release 1.4.2 beze změny. Černý EQV zaznamenán pro blok 04.
- Central STOP latch před gate a před API auditním IO. Okamžitá invalidace náhledu/generace, více souběžných STOP, požadavek přežije zrušení HTTP čekání. Rozběhnuté fyzické povely a checkpointy nejsou rušeny. Kontrola přímo v transport coroutine Deye/Zappi a TUV ON; obnovovací povely dostupné. Čistý adaptivní a referenční výpočet na kopiích může být opuštěn; běžící executor thread může doběhnout, výsledek nepoužit. Ostatní IO může zdržet skutečnou obnovu. Zachována výhradní správa, BMS, export, HDO, souběh, původní snapshot a readback. Probouzení řídicího cyklu po STOP.
- UI: STOP dostupný při prvním načítání i chybě GET, po neúspěšném POST zobrazen neznámý stav a STOP k opakování; při obnově nehlásí fyzické dokončení.
- Nové testy test_stop_143.py: opuštění solveru, zrušené HTTP, rozběhnutý transport a blokace dalšího, souběžné STOP, browser GET/POST chyba a obnovovací stav. Testy zatím neprovedeny; čeká CI. Skutečná fyzická latence neověřena.
- Další krok po ověření výsledků a na pokyn vlastníka blok 02. Bez dalších funkcí.

- Ověření 11.12.: funkční SHA 55e2714; full 48786493956 success, 552 testů / 516 OK / 36 skipped / 0 chyb, všech pět nových testů OK; Core 48786493828, storage 48786494097 a load 48786493912 success. Katalog 48786493841 failure. Fyzické LIVE neověřeno.
