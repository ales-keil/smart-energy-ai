# Budoucí rozvoj — Maximální prodej: potvrzení nad 4,6 kW

Datum: 2026-12-08. Stav: požadavek vlastníka evidován, neimplementováno. Bez změny 1.3.10, bez release.

## Závazný požadavek vlastníka
V režimu Maximální prodej upozornit na požadavek překročení 4,6 kW (4600 W) a vyžádat potvrzení před jeho povolením. Přesně 4600 W potvrzení nevyžaduje. Týká se režimu manual_sale, nikoli nevyžádané změny ostatních automatizací nebo fyzických limitů Deye/Zappi.

## Výchozí stav ověřený ve zdroji
automation_modes/sale.py: evaluate() používá parametr sale_power ve W, manual_sale() omezuje požadavek podle BMS, spotřeby domácnosti, kroku registru, SOC a času. Stávající ochrany, ukončovací podmínky, recovery a export po ukončení (0–20 W) zachovat. Nová podmínka schválení není náhradou za fyzické nebo smluvní limity dodávky do sítě.

## Návrh implementace k potvrzení
- Při nastavení/aktivaci maximálního prodeje s požadavkem nad 4600 W a při jeho zvýšení nad již schválenou hodnotu upozornit uživatele a vyžádat výslovný souhlas. Schválení před fyzickým příkazem, nikoli až po překročení. UI a telefonní akční notifikace: požadovaný výkon, hranice, plánovaný interval/doba, schválit/zamítnout. Bez souhlasu nepovolit více než 4600 W; návrh výchozího chování je omezit právě tento prodej na 4600 W (nikoli zvýšit nižší požadavek). Zda při odmítnutí pokračovat omezeně nebo prodej nespustit, potvrdit před implementací.
- Kontrola autoritativně na backendu, ve všech vstupních cestách manual_sale (UI, plánovaný start, služby, změna nastavení, přepočet/restart); frontendová hláška sama nestačí. Nepovolit vyšší hodnotu zaokrouhlením, opakovaným přepočtem nebo starým souhlasem. Při zamítnutí, nedoručené notifikaci, vypršení nebo ztrátě platnosti žádné překročení.
- Návrh: jednorázový souhlas pro konkrétní prodej, maximální potvrzený výkon a časovou platnost; nový prodej či zvýšení nad potvrzený výkon vyžaduje nové potvrzení. Přesný rozsah platnosti po restartu a během časového okna upřesnit. SIM pouze simuluje; schválení simulace nepřenášet na fyzický prodej.
- 4,6 kW interpretovat pro návrh jako celkový požadovaný export do sítě v režimu manual_sale (sale_power), nikoli výkon baterie, příkon domu nebo limit jednotlivé fáze. Výklad případného limitu na fázi a smluvní maximum potvrdit před implementací; schválení nikdy neopravňuje překročit povolený výkon dle smlouvy, připojení nebo zařízení. Při skutečném naměřeném překročení neschváleného či povoleného limitu upozornit a bezpečně omezit/ukončit prodej v rámci stávajících mechanismů, nezaměňovat příkaz s měřením.
- Audit do existujícího úložiště: požadavek, upozornění, schválení/zamítnutí, platnost, použitý limit, skutečně potvrzený exportní příkaz a dostupná měření. Zachovat stávající notifikace ukončení, časové, cenové, SOC/BMS a další ochrany.
- Testy: 4599/4600/4601 W, schválení/zamítnutí/bez odpovědi, opakované přepočty, zvýšení nad potvrzenou hodnotu, plánovaný start, expirace, restart, SIM, BMS a smluvní/hardwarové omezení, původní recovery. Bez nevyžádaných změn AI prodeje, Deye/Zappi nebo distribuce.

Implementace pouze na samostatný pokyn vlastníka; číslo budoucí verze zatím neurčeno.
