# Úsek 27 — čistý HA a přímý upgrade skutečné 1.3.0

Zachován původní smoke test čisté config entry a upgrade schématu. Dále na obou skutečných HA Core 2026.11.0 a 2026.12.0 nezávisle spustit přesný publikovaný zdroj v1.3.0 (ba81d2fe3e5c54a2506aab90b275247cc54b7a68), poté při zastaveném testovacím HA vyměnit pouze zdroj integrace za aktuální checkout; boot, převod vlastních dat, restart, idempotence.

- Workflow stáhne a ověří neměnný tag a archivuje jeho integrační adresář. Žádné vytvoření tagu ani release.
- tools/ha_smoke.py ověřuje startup_complete, platformy, režim SIM a absenci pending recovery, zachování ID config entry/mapování, min_soc, monitor a snapshot, model a dva logové záznamy. Ověří původní archiv včetně obsahu, CRC a SHA256, jeden importovaný model a jediný import logů, neměnné ID revize a manifestu po dalším restartu. Čistá instalace nesmí vytvářet legacy konverzní archiv.
- Vstupní data jsou syntetická a vytvořená po skutečném startu vydaného kódu. Žádné privátní data ani zařízení. Jde o výměnu zdroje v izolovaném CI kontejneru, nikoli skutečný Marketplace UI/update.
- Fault injection: selhání zápisu guardu po transakční aktivaci nezpůsobí další import ani archiv, zachová původní revizi, model, monitor a počty. Nedokončená kompenzace fyzického zápisu blokuje konverzi.

Stav: implementováno; všechny tři CI a oba rozšířené Core běhy musí projít před akceptací. Číslování 1.3.9 až po výsledku. Žádný release.
