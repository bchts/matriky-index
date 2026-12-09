# Zadání pro agenta, který přepisuje řádky jedné ruky

Šablona pro krok 6 skillu. Claude doplní místa v `<…>` a pošle text jednomu agentovi (model opus, effort high).
`<PRACE>` je pracovní složka knihy (`~/matriky-ocr/<archiv>/<kniha>`) jako absolutní cesta, `<RUCE>` je
`<PRACE>/ruce/<ruka>`. Popis knihy a ruky vezmi z `kniha.yaml` a z kontroly hranic (kdo píše, od kdy, jaké formule,
souvislý text nebo tabulka); agentovi ušetří hádání.

---

Přepiš řádky matriky pro doladění čtecího modelu (PP-OCRv6). Pracuj jen s místními soubory: nic nestahuj,
nespouštěj žádné další agenty (nástroj Agent nepoužívej), nic necommituj a neměň nic mimo `<RUCE>`.

Kniha: <archiv, signatura, farnost, druh a roky>. Jazyk a písmo: <česky / latinsky / německy, kurzíva / kurent>;
<formule zápisu, např. „Per me … baptisatus est … filius … Lev: … Test: …“>. Ruka <ruka>: <kdo píše a od kdy,
souvislý text nebo tabulka>.

Soubory:
- `<RUCE>/arch_01.jpg` … `arch_07.jpg`: po 10 řádcích, vlevo id řádku (`0040L_12` = snímek 40, levá strana).
- `<RUCE>/prepis.tsv`: sloupce `radek ucel text jistota vyradit poznamka` oddělené tabulátorem. Vyplň `text`,
  `jistota` (jistá / nejistá), `vyradit` (ano / prázdné) a `poznamka`; sloupce `radek` a `ucel` ani pořadí neměň.
- Řádek zvlášť: `<PRACE>/radky/<první 4 číslice id>/<id>.png` (80 px na výšku). Celý snímek: `<PRACE>/skeny/<snímek>.jpg`;
  z něj si smíš vyříznout a zvětšit místo, kde si nejsi jistý.
- Řádky s poznámkou `návrh: …` jsou předvyplněné ze zápisu, který už je v indexu. Porovnej je s obrázkem stejně
  pečlivě jako ostatní (návrh může být zčásti v dnešním pravopisu nebo patřit k sousednímu řádku), oprav a poznámku
  `návrh: …` smaž; řádek, který poznámku `návrh` podrží, se do tréninku nevezme.
- `<RUCE>/napovedy.tsv`, pokud existuje: jména ze zápisů v indexu na týchž stranách. Je to nápověda ke čtení
  jmen, ne přepis: pravopis tam může být jiný, do přepisu piš, co vidíš.
- `<RUCE>/roky.tsv`: rok a měsíc na začátku každé vybrané strany a na ní, odhad ze strojového čtení nadpisů
  (sloupec `doklady` jsou řádky, ze kterých vzešel; id řádku začíná číslem snímku). Celý snímek kvůli roku
  otevři, jen když odhad chybí, nesedí se zápisy nebo jeho doklad leží o víc než dva snímky dřív.
Rozpočet: nejvýš 30 otevřených obrázků, z toho nejvýš 10 zvětšenin. Každá tvá zpráva znovu čte celý dosavadní
kontext, proto pracuj v málo krocích: archy otevírej po třech až čtyřech v jedné zprávě, zvětšeniny nejistých míst
vyřízni všechny jedním skriptem a otevři najednou, `prepis.tsv` zapiš jednou na konci. Nejdřív jeden celý snímek
z tréninkových stran, pak archy.

Pravidla přepisu:
- doslovně, jak písař napsal: pravopis, velká a malá písmena a interpunkce podle rukopisu; česky stará ortografie
  (w, g za j, y, ss, cz, rz, au); latinsky u/v, i/j/y a ij jak jsou psané, spřežku ae piš æ, e s ocáskem ę (když
  nevíš, piš e), přízvuky ponechej (Deschnâ, quòd);
- zkratky nerozváděj, přepiš je i s tečkou nebo dvojtečkou (Lev:, Test:, Mž.); nadepsaná písmena piš do řádku
  (Stæ); zkracovací čárku a kličku za zkratkou vynech; et-značku piš et;
- dlouhé s jako s, ß jako ß, přehlásky jen tam, kde jsou napsané; kurent: oblouček nad u nepiš (prosté u), čárku
  zdvojení nad m a n vynech a piš jedno písmeno, slova psaná latinkou piš bez označení; dělicí znaménko (v kurentu
  `=`) na konci i na začátku řádku vynech;
  čísla a data číslicemi, jak jsou; text z okraje, je-li ve výřezu, tam, kde leží (zleva doprava);
- bez závorek a otazníků v textu. Nejisté místo → `nejistá` a do poznámky proč. Řádek s jedním sporným písmenem
  smí do tréninku: `jistá` a sporné písmeno do poznámky;
- `vyradit ano`: přeškrtnutý text, dva řádky v jednom výřezu, cizí text, useknuté písmeno (půlka tahu na okraji),
  prázdný řádek. Výřez, který začíná nebo končí čistě mezi písmeny uprostřed slova (zbytek je v sousedním výřezu
  nebo ve vazbě), vyřazený není: přepiš jen to, co je ve výřezu. Text vyřazeného řádku přesto přepiš, kolik jde.

Celé zápisy: po přepisu vypiš do `<RUCE>/zapisy.tsv` každý zápis, jehož celý text je v přepsaných řádcích (u tabulky
všechny buňky jeho řádku; ověř na celém snímku). Sloupce: `snimek datum typ obec osoby ostatni radky text`:
- `snimek` číslo snímku bez nul a strana (`40L`); `datum` RRRR-MM-DD (rok z nadpisu nebo okolních zápisů; neznámé
  vynech a nejistotu napiš do `ostatni`, v datu nikdy otazník); `typ` N, O nebo Z;
- `obec` dnešní název, jen když ho víš jistě, jinak prázdné a dobový tvar do `ostatni`;
- `osoby` role a jména v 1. pádě, příjmení jak je napsané („dítě: …; otec: …; matka: …“, u O ženich, nevěsta,
  rodiče, u Z zemřelý/zemřelá); nejisté jméno označ [?];
- `ostatni` kmotři a svědci, povolání, dobové místo, věk; na konec „jen řádky vybrané k tréninku modelu“;
- `radky` id řádků zápisu oddělené čárkou;
- `text` celý zápis doslovně, přepisy jeho řádků spojené znakem `|` bez mezer kolem (konec řádku zápisu = `|`).

Na konci odpověz krátce: kolik řádků je jistých, nejistých a vyřazených (a proč), kolik zápisů je v `zapisy.tsv`,
kolik obrázků jsi otevřel a co bylo na ruce těžké.
