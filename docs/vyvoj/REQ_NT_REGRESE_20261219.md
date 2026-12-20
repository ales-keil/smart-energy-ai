# REQ-NT-20261219 — funkční nabíjení a diagnostika

Vlastník 19.12.2026 výslovně požaduje opravu nabíjení podle funkční 2.6.4, bez samovolně přidaných zbytečných podmínek a funkcí, a vysvětlení malého exportu logů. Implementace schválena, release nikoli. Stav: otevřeno.

- Referenční ZIP Energie_AI_v2_6_4_FINAL_OPRAVENO(6).zip. Porovnat skutečné pořadí zápisů Deye, šest programů, HDO, souběh EV/domácnosti a obnovu. Zachovat fyzické limity BMS a zařízení, neodstraňovat ochrany naslepo. Ověřit každou dodatečnou blokaci proti referenci; přesný důvod odmítnutí a měřený výkon.
- Dřívější požadavek vlastníka: pouze zapnuto/STOP, bez SIM a zbytečného potvrzování; bezpečné obnovení po restartu bez souběžného vlastnictví.
- live.py: plánovaná charge cesta vyžaduje aktuální spot, platný HDO rozvrh, čerstvé registry, BMS, časové rozložení a target >= Low SOC. Jsou to kandidáti k ověření, nikoli potvrzená příčina incidentu.
- github_diagnostics.py: DAY=86400, PART_BYTES=240000, STREAM_BYTES=2000000, MAX_ROWS=12000, čtení logů 25 s a allowlist. Prověřit kompletní export 24 h, dělení na části bez tichého ořezu, manifest počtů a explicitní chybu při neúplnosti; zachovat ochranu soukromých údajů a přístupových údajů ve veřejném repo.
- Akceptace: skutečný NT start, měřený nabíjecí výkon, souběh auta, konec NT a obnova registrů, restart, neúplné budoucí ceny/HDO, test velkého exportu a replay skutečného incidentu. Žádné nové funkce mimo zadání.

Při původním zápisu 19. 12. pouze evidence, aktuální provozní soubory větve diagnostics nebyly načteny, příčina incidentu není prokázána. Runtime nezměněn, žádný release.

20. 12. 2026 – [opakovaný blok 01](PLAN_STABILIZACE_NT_20261219.md) zahrnuje i kontrolu skutečného exportu, experiment s odpočtem HDO a automatické testy. Zbývající opravy a fyzické ověření zůstávají otevřené.
