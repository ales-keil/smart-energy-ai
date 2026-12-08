# Budoucí rozvoj — zjednodušení strategií a rozbalovacích nastavení

Datum evidence: 2026-12-08. Stav: požadavek vlastníka evidován, neimplementováno. Bez změny 1.3.10, bez release.

## Závazné zadání
Rozbalovací nastavení strategií a všechna rozbalovací provozní nastavení ve vlastních panelech Smart Energy AI nahradit stupňovými posuvníky s viditelnou aktuální hodnotou a zjednodušit volby ve stylu LOW / MED / HIGH / EXTRA HIGH. Uživatel nemá otevírat seznam, aby zjistil aktuální nastavení. Zachovat stávající rozmístění karet a funkční mechanismy mimo výslovně požadovanou změnu. Číselné posuvníky s přesným vstupem, přepínače, datum/čas a existující bezpečnostní režimy zachovat.

## Inventura skutečného stavu
Zdroj: live.py SELECT, frontend/panel.js, test_learning_137.py a STABILIZACE_15_SETTINGS.md / STABILIZACE_21_ADAPTIVE.md, ověřeno na 0f57bd3bae70a043c04b40c2f5f4d3551659e931.

| Klíč | Stávající volby / charakter |
|---|---|
| ekonomika | policy.MODES, skutečná ekonomická podmínka; zachovat význam jednotlivých režimů |
| vykon_rezim | Dosavadní nastavení; Nastavený výkon; Aktuální BMS; Adaptivní BMS a historie |
| strategie_nabijeni | Dosavadní nastavení; Pouze pro plánovaný prodej; Maximální využití NT; Adaptivní podle cen a domu; Maximalizace následného prodeje |
| strategie_prodeje | Dosavadní nastavení; Souvislý prodej; Cenové špičky; Kombinace podle cen; AI preference |
| rezerva_rezim | Dosavadní nastavení; Pevná rezerva; Dynamická podle spotřeby; Pevná + dynamická |
| spotreba_rezim | Dosavadní nastavení; Pevná spotřeba; Historie; Historie + aktuální trend |
| odchylka_rezim | pref.NOTIFY / REPLAN / MAJOR (tři odlišné reakce) |
| logovani | DEBUG / NORMAL |
| export_obdobi | 7 dní / 24 hodin / 30 dní / Vše |

Další select v panelu: profil rozložení PC/mobil, šířka karet, období historie; filtry logů a přepočtů, výběr archivu obnovy. Je nutné rozlišit skutečné provozní nastavení od filtrů, navigace a výběru konkrétního objektu. Nativní HA výběr entit v OptionsFlow není stupnice strategie; nenahrazovat ho čtyřmi anonymními stupni. Rozsah těchto nestupnicových výběrů před implementací potvrdit s vlastníkem; žádný tichý redesign nebo ztráta možností.

## Návrh UX a zjednodušení (k odsouhlasení)
- Jeden společný diskrétní posuvník pro strategie: LOW (nízká), MED (střední), HIGH (vysoká), EXTRA HIGH (velmi vysoká), s viditelnými značkami všech stupňů, zvýrazněnou hodnotou a krátkým českým popisem konkrétního chování právě zvoleného stupně. Např. u intenzity adaptivity LOW = konzervativní, MED = běžná, HIGH = aktivní, EXTRA HIGH = maximální adaptivita v povolených mezích; toto je ukázka UI, nikoli schválené mapování existujících algoritmů.
- Čtyři stupně použít tam, kde je možné doložit smysluplnou uspořádanou škálu. Pro dvou- nebo tříhodnotové či skutečně kategoriální volby použít posuvník s odpovídajícím počtem poloh a významovými názvy (např. NORMAL/DEBUG, 24 h/7 dní/30 dní/Vše); nevymýšlet další algoritmy jen kvůli čtyřem značkám. U dlouhých seznamů objektů zachovat vyhledávání a jednoznačný výběr; případnou změnu formy potvrdit.
- Před změnou backendu sestavit matici starý klíč/hodnota → nový stupeň → konkrétní skutečné chování → kompatibilita a test. Zejména pět voleb nabíjení/prodeje nelze beze ztráty významu mechanicky zredukovat na čtyři. Návrh sloučení či zpřístupnění původních odlišných možností předložit vlastníkovi ke schválení. Stávající hodnotu po upgradu zachovat přesně, případně zobrazit jako původní/vlastní konfiguraci; žádné automatické přepnutí strategie na nejbližší stupeň nebo smazání uložených nastavení. Backendové klíče, HA entity, API, revize a zálohy zachovat kompatibilní, pokud není schválena konkrétní změna.
- U každého posuvníku nápověda popíše všechny polohy, rozdíly a dopady (ekonomika, SOC, plán, adaptivní přepočet). Aktuální hodnota čitelná bez interakce, změna viditelná ihned v draftu; uložit pouze existujícím potvrzeným postupem, zachovat zahodit, revize, validaci, bezpečnostní blokace LIVE. Posun UI sám nesmí spouštět fyzický příkaz nebo měnit plán.
- PC i mobil, ovládání dotykem i klávesnicí, přístupný popis vybrané hodnoty, žádná skrytá mezilehlá hodnota. Použít stejný vzor v budoucím TUV tam, kde jde o stupňové nastavení; nezasahovat do schválených ochran a individuálních souhlasů.
- Akceptace: inventura všech rozbalovacích provozních nastavení, odsouhlasená mapa zjednodušení, kontrola správné hodnoty po přímé aktualizaci/restartu, zachování všech starých strategií bez neodsouhlasené změny chování, test každé skutečné volby a odpovídajícího výpočtu, uložení/zahození/revize, PC/mobil a klávesnice, STOP/SIM/LIVE a fyzické ochrany beze změny. Bez nevyžádaného vývoje dalších funkcí.

## Doplnění vlastníka — denní doplnění plánu: Vypnuto / HH:MM (2026-12-08)

**Závazný požadavek:** stávající nastavení automatického denního doplnění plánu na další den sjednotit do jednoho ovládacího prvku: posuvník s polohou Vypnuto a následnými denními časy ve formátu HH:MM. Nikde v uživatelském nastavení této funkce nezobrazovat minutu dne 0–1439 ani vyžadovat ruční přepočítávání času.

- Ověřený stav na e125b97c9c12213774e53904df2cbe68f8b45b58: live.py má BOOL auto_doplnit (výchozí True) a NUM auto_doplnit_minuta (výchozí 870, tj. 14:30, rozsah 0–1439); own_states převádí na HH:MM:00. panel.js nyní zobrazuje dva prvky, souhrn už ukazuje HH:MM. Jde o úpravu UI existujícího doplňování zítřka, nikoli nový plánovač.
- Návrh jednoho posuvníku: první poloha Vypnuto, další polohy 00:00 až 23:59, po minutě; aktuální hodnota viditelná vedle názvu. Pro přesné a pohodlné nastavení doplnit synchronizované pole HH:MM, ne číselné pole minut dne. Půlnoc 00:00 není Vypnuto. Krok ovladače nesmí omezit přesné nastavení na násobky 15/30/60 minut. Čas v místní zóně HA, nikoli v zóně prohlížeče.
- Zachovat stávající backendové klíče, hodnoty a chování plánovače. Vypnuto mapovat na auto_doplnit=false a ponechat poslední uložený čas pro případné opětovné zapnutí; konkrétní čas mapovat na auto_doplnit=true a odpovídající auto_doplnit_minuta. Při upgradu zachovat skutečný uložený čas a stav, nepřepsat je výchozí hodnotou 14:30. Změny obou hodnot uložit společně stávajícím potvrzeným postupem, zachovat draft, zahodit, revize, zálohy, validaci a LIVE ochrany. Bez přímého spuštění doplnění pouhým posunem ovladače.
- Akceptace: Vypnuto, 00:00, 14:30 (=870 interně), 23:59 a libovolný čas po minutě; přesný převod oběma směry, zachování aktivní i neaktivní konfigurace po přímé aktualizaci a restartu, uložení/zahození, ovládání PC/mobil/klávesnicí, nezměněné skutečné plánování a lokální čas HA včetně stávajícího chování při změně času. Nápověda popisuje doplnění plánu na další den, ne minuty od půlnoci.

Implementovat až na samostatný pokyn vlastníka. Číslo budoucí verze neurčeno.
