# Úsek 14 — rozložení panelů
Všechny čtyři pohledy používají společné applyLayout. Karty mají stabilní ID odvozené od titulku, verze formátu 1, samostatné desktop/mobile profily a stránku 0–3. Přesun táhnutím i tlačítky (klávesnice/dotyk), šířka třetina/polovina/celá; na úzkém displeji třetina přizpůsobena polovině. Skrýt/zobrazit, reset stránky, explicitní uložit/zrušit. Neznámé položky zachovány pro návrat karet; nové karty výchozí. Kritické STOP ovládání, horní stavová lišta, chybějící konfigurace, self-check a úplné stavové zprávy jsou mimo upravitelné karty.
Rozložení je společné pro administrátory dané instalace HA (nikoli jednotlivé účty); oddělený profil PC/mobil. Uložení pouze do skupiny layout v existující revizi SQLite, CAS expected; při konfliktu neschválený draft zůstává. Žádné fyzické povely, změna plánovacího stavu ani přímý zásah do recovery. Validátor odmítá neplatná ID, duplicity, hodnoty a verze. Testy LayoutBrowser a LayoutStorage. CI čeká.

První plná CI 48045036641: 279 testů, jedna regrese změny viewportu v izolovaném grafu; storage 48045036760 a Core 48045036633 success. Oprava: překreslení při přechodu desktop/mobile pouze po načtení panelu nebo vytvoření layout grid. Opakovaná CI čeká.

Opravný commit 2892969: storage 48045792146, full 48045791684, oba Core 48045791457 success. Úsek 14 technicky uzavřen.
