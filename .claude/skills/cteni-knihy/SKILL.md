---
name: cteni-knihy
description: >-
  Přečte celou knihu matrik v české kurzívě 17.–18. století strojově, modely PP-OCRv6 doladěnými na jednotlivé ruce
  písařů, a výsledek zapíše do indexu jako další strojové čtení (ocr-pp6-….tsv): stažení skenů, rozdělení na řádky,
  úseky podle písařů, přepis 50+20 řádků na ruku, trénink, kontrola přesnosti, čtení a pull request. Na začátku se
  zeptá, co chce člověk udělat nebo rozhodnout sám; zbytek udělají skripty tools/ocr a Claude. Použij, když uživatel
  chce přečíst nebo zaindexovat celou knihu, doladit čtecí model na písaře, „prožene knihu doladěným modelem“, nebo
  zmíní tools/ocr, PP-OCRv6, kraken či TužkuOCR.
---

# Čtení celé knihy doladěnými modely

Skripty jsou v `tools/ocr/` (přehled: `python tools/ocr/ocr.py --help`); návod pro lidi a role (čtenář, Claude,
počítač, správce) je v [CTENI-KNIHY.md](../../../CTENI-KNIHY.md) – když člověk chce dělat jen část, pošli ho tam.
Knihu z Porta fontium nebo VČA, ve které chce člověk jen přepsat řádky v prohlížeči, umí celou GitHub (cesta 3:
stránka https://pe-pan.github.io/matriky-index/cist.html, trénink spouští správce štítkem `trénovat`); pak nic
nespouštěj, jen ho tam pošli. Skill je spouští a dělá mezi nimi to, co
stroj sám neudělá: kontrolu hranic písařů a přepis řádků, pokud si je nevzal člověk. Pravidla indexu
z [AGENTS.md](../../../AGENTS.md) platí i tady (pole `cetl`, věkové hranice, pull request jen se souhlasem).

Proč takhle: model doladěný na 50 řádcích jedné ruky čte tu ruku o 10–15 bodů přesnosti znaků lépe než nedoladěný
model, TužkaOCR i Transkribus a najde o 14–27 bodů víc jmen než PERO. Na jinou ruku se zisk přenese, jen když píše
podobně; jinak čte hůř než PERO. Proto se ladí po úsecích jedné ruky a před zápisem se ověří na kontrolních řádcích.

## 1. Na začátku: co chce člověk udělat sám

Zeptej se jednou otázkou s více volbami (AskUserQuestion, multiSelect). Co nezaškrtne, udělá Claude:

| volba | když ji člověk nechce | když ji chce |
|---|---|---|
| výběr knihy | Claude navrhne knihu podle oddílu 3 | člověk zadá `<archiv>/<kniha>` (případně rozsah snímků) |
| hranice písařů | Claude prohlédne řádky na hranicích (oddíl 5) | člověk projde `useky.html` a opraví `useky.tsv` |
| které ruce ladit | ruce s `ladit = ano` v `useky.tsv` a doporučením „doladit“ v `shoda.tsv`; ostatní přečte startovní model | člověk vybere |
| přepis řádků | Claude přepíše archy (tokeny, odhad předem) | a) člověk ve formuláři `prepis.html`; b) Claude přepíše a člověk opraví ve formuláři |

Dále se zeptej, jak má být uveden v poli `cetl` a ve `--prepsal` (např. „Jan Novák“); s Claudem se k jménu připíše
model a effort (`Jan Novák + claude-opus-5-5/xhigh`). Před prací řekni odhad (oddíl 8) a počkej na souhlas.
Odeslání výsledku (pull request) potvrzuje člověk vždy.

## 2. Prostředí

1. `python tools/ocr/ocr.py over` (s Pythonem z prostředí `~/matriky-ocr/venv`). Ukáže Python, TužkuOCR, kraken,
   torch, překladač C++ a startovní model; na konci zkouší čtení vykresleného řádku.
2. Chybí-li něco: instalace stahuje Python balíky (asi 1,7 GB) a model (13 MB) – **jen s výslovným souhlasem
   uživatele**. Windows: `powershell -ExecutionPolicy Bypass -File tools\ocr\install.ps1`; macOS a Linux:
   `bash tools/ocr/install.sh`. Překladač C++ (jen pro trénink) skripty jen ohlásí; instaluje ho uživatel.
3. Pracovní složka knihy je `~/matriky-ocr/<archiv>/<kniha>` (jinak `--prace` nebo `OCR_PRACE`); skeny, řádky a
   modely do indexu nejdou. Dvě oddělená prostředí: `OCR_PYTHON_TUZKA`, `OCR_PYTHON_KRAKEN`; startovní model jinde
   než v `~/matriky-ocr/modely/start.safetensors`: `OCR_START_MODEL`.

## 3. Výběr knihy

- Knihu vybírá člověk, obvykle podle vesnice svého rodu; Claude ji jen navrhne, když o to požádá.
- Kandidáty vypiš jedním příkazem, `kniha.yaml`, `precteno.tsv` ani `PREHLED.md` nečti:
  `python tools/ocr/kandidati.py [--farnost <obec>] [--roky 1650-1750] [--jazyk 'lat|něm|kurent|čes|tab']`. Vypíše
  matriky z archivů, které skripty stáhnou, bez knih, na kterých už někdo dolaďoval (`ocr-pp6`, `doladeni.tsv`;
  `--i-zacate` je ukáže i s pokusy), jeden řádek na knihu (roky, snímky, jazyk a písmo
  podle popisu, strojová čtení, zápisy očima). Ukázkové snímky neotvírej, písmo napoví jazyk a roky.
- Nikdo ji nečte: `gh issue list --repo pe-pan/matriky-index --search "Čtu"` (jeden dotaz na všechny knihy).
  Nabídni založení issue „Čtu: <archiv>/<kniha>“ (se souhlasem).
- Ověřeno na české kurzívě 17.–18. století a na latině 18. století (Deštné 24-4: souvislý text o 6 bodů znaků lépe
  než startovní model; úhlednou ruku v tabulce čte už startovní model kolem 90 % a doladění přidá málo). Na německém
  kurentu (Rokytnice 138-11, tabulka) doladěný model na 45 řádcích nevedl: 63,1 % proti TužkaOCR 63,8 % a PERO
  65,8 %; kurent zatím nechte PERO. Kontrola v oddílu 7 ukáže, jestli model vede; výsledek zapiš do issue knihy.
- Kniha, kterou index ještě nemá: založ `knihy/<archiv>/<kniha>/kniha.yaml` podle AGENTS.md („Nová kniha“).
- Do indexu se zapisuje jen to, co dovolují pravidla AGENTS.md; skripty sami dodržují limity archivů.

## 4. Stažení skenů

Všechny dotazy jdou přes `tools/scan/slusne.py`. Ověření robotů (CAPTCHA, ALTCHA, „nejste robot“) nikdy neřeš a
neobcházej; cookies ani přihlášení z prohlížeče nikdy nedávej skriptům.

| archiv | jak |
|---|---|
| Porta fontium, VČA | `ocr.py priprav` stáhne sám (VČA: kód a signaturu zipu najde v API ARON podle `url`; když ARON neodpoví, `--kod`, `--sign` z názvu souboru snímku) |
| eBadatelna SOA Praha | skriptům 403: kniha otevřená v Chromu uživatele, do karty vložit `tools/ocr/prohlizec.js`, `stahniEbadatelna(<id>, <od>, <do>)` (15 s na snímek; Chrome se napoprvé zeptá na automatické stahování); pak `python tools/ocr/stahni.py soapraha/<id> <skeny> --ze-stazenych` |
| Acta Publica MZA | jen jednotlivé snímky (`stahniMza` v prohlížeči); po desítkách dotazů na dlaždice blokuje IP. Celé knihy ne. |
| ZA Opava, FamilySearch | stahuje člověk ručně; snímky pojmenované číslem snímku (`0001.jpg`) do `<prace>/skeny/` |
| DigiArchiv SOA Třeboň | ne: podmínky zakazují nástroje AI i hromadné stahování |

Skeny se jmenují číslem snímku (`0207.jpg`) a leží v `<prace>/skeny/`. Stažené ručně nebo v prohlížeči:
`ocr.py priprav <archiv>/<kniha> --bez-stazeni`.

## 5. Příprava a hranice písařů

1. `python tools/ocr/ocr.py priprav <archiv>/<kniha>`: řádky (TužkaOCR), styl písma, úseky (`useky.tsv`,
   `useky.html`), návrh rukou a podklady k přepisu (`ruce/<ruka>/prepis.html`, `arch_*.jpg`, `prepis.tsv`).
   Jde přerušit a spustit znovu.
2. Hranice ověř vždy, styl je jen návrh: na Litomyšli s λ 10000 slil čtyři ruce do jednoho úseku. Claude prohlédne
   `hranice/hranice_*.jpg` (u každé hranice v `useky.tsv` 3 řádky před a 3 po, dvě hranice na obrázek) a podle tvarů
   písmen rozhodne, jestli jde o jinou ruku. Úsek o pár desítkách řádků bývá prosáklý text z rubu nebo nadpis.
   Obrázky ukážou jen hranice, které stroj našel, ne jinou ruku uvnitř úseku. V knize řazené po obcích (každý oddíl
   začíná znovu prvním rokem) se písaři střídají v každém oddílu znovu: v Rokytnici 138-11 (VČA) skryl úsek faráře
   Schmida pět oddílů starší ruky. Napoví hustota řádků, kterou `priprav` vypíše u `radky.py` (snímek, řádků vlevo,
   vpravo; starší ruka 130–180 řádků na stranu, Schmid 55–90), a roky stran; podezřelé snímky otevře agent celé.
   Oprava: v `useky.tsv` přejmenuj `ruka` (sloučení), rozděl úsek, posuň `od`/`do` (id řádků), `ladit` ano/ne.
   Po změně `python tools/ocr/ocr.py archy <archiv>/<kniha> <ruka>`.
3. Ruka na tréninkových a kontrolních stranách (`archy.py` je vypíše) musí být táž; jinak vyber jiné strany.
4. Ne každou ruku má smysl dolaďovat. `priprav` po úsecích nechá startovní model přečíst 3 strany každé ruky
   a porovná je se čtením TužkyOCR (`shoda.tsv`): když se dva nezávislé modely shodují, čtou oba dobře. Ruka
   s doporučením „bez tréninku“ (shoda aspoň 85 %) se nepřepisuje, přečte ji startovní model:
   `ocr.py dokonci <archiv>/<kniha> <ruka> --bez-treninku` (čtení `ocr-pp6start-…`). Hranice je z Deštného 24-4:
   shoda 86 % = startovní model 89,8 % znaků, doladění přidalo 0,8 bodu; shoda 74 % = start 82,6 %, doladění
   +5,8 bodu; shoda 73 % = start 75,5 %, doladění +13,1 bodu. Ušetří to celý přepis ruky (5–9 USD). Po opravě `useky.tsv` spusť shodu znovu (počítá jen ruce s `ladit` ano):
   `python tools/ocr/shoda.py <pracovní složka knihy> <startovní model>`.

## 6. Přepis řádků

Archy: `ruce/<ruka>/arch_*.jpg` (10 řádků, vlevo id). Výstup: `ruce/<ruka>/prepis.tsv` se sloupci `radek ucel text
jistota vyradit poznamka`; `ucel` (trenink/kontrola) je předvyplněný, nesmí se měnit.

Zápisy, které už jsou v `precteno.tsv` knihy, pomáhají (`archy.py` je bere sám): tréninkové strany volí tam, kde
jsou, řádky spárované s doslovným `text` zápisu (nebo s citátem „…“ v `ostatni`) předvyplní s poznámkou `návrh: …`
a jména z nich dá do `napovedy.tsv`. Návrh je jen podklad: kdo přepisuje, porovná ho s obrázkem a poznámku smaže
(ve formuláři zaškrtne „zkontrolováno“, nebo text opraví); trénink řádek s poznámkou `návrh` vynechá. Párování podle
`|` v doslovném textu sedělo na zkoušce (Deštné) ve 48 řádcích z 55 a ani jednou vedle; citáty bez `|` se párují
přibližně a opakované formule se občas přiřadí k cizímu řádku.

Pravidla přepisu (stejná pro člověka i Clauda):
- doslovně: stará ortografie (w, g za j, y, ss, cz, rz, au), velká a malá písmena a interpunkce podle rukopisu;
- latina: u/v, i/j/y a ij jak jsou psané (Vxor, Antonij), spřežka æ a e s ocáskem ę jak jsou psané, nadepsaná písmena
  do řádku (Stæ), zkracovací čárku a kličku za zkratkou vynechat (oes, hort:), et-značku psát et, přízvuky ponechat
  (Deschnâ, quòd);
- němčina (kurent): ß jako ß, přehlásky jen napsané, oblouček nad u nepsat, čárku zdvojení nad m a n vynechat
  (jedno písmeno, jak je napsané), slova psaná latinkou bez označení, dělicí znaménko `=` vynechat;
- zkratky nerozvádět, přepsat i s tečkou; dlouhé s jako „s“; dělicí znaménko na konci řádku vynechat;
- bez závorek a otazníků v textu; nejisté místo → `jistota nejistá` a poznámka; škrt, dva řádky v jednom výřezu,
  cizí text nebo useknuté písmeno ve výřezu → `vyradit ano`. Výřez, který začíná nebo končí čistě mezi písmeny
  uprostřed slova (zbytek je v sousedním výřezu nebo ve vazbě), do tréninku smí: přepiš jen to, co je ve výřezu.
  Řádek s jedním sporným písmenem do tréninku smí.

Claude: jeden pomocný agent (model opus, effort high), jen místní soubory, nejvýš 30 otevřených obrázků, žádní
další agenti; zadání podle [zadani-prepisu.md](zadani-prepisu.md). Agent si smí zvětšit výřez z celého snímku
(`skeny/`), řádky v `radky/` mají jen 80 px. Effort xhigh se nevyplatí: na 20 kontrolních řádcích Deštného (r4) se
přepisy s high a xhigh shodly na 95 % znaků a každý se spletl v jiných jménech. Cenu dělá hlavně počet kroků agenta
(každý znovu čte celý jeho kontext), proto zadání chce obrázky po několika v jednom kroku a rok a měsíc stran
z `roky.tsv`. Člověk: pošli mu `prepis.html` (přepis ukládá průběžně v prohlížeči, tlačítkem uloží `prepis.tsv`;
tlačítkem „načíst“ otevře i přepis Clauda k opravě). Hotový `prepis.tsv` patří do `ruce/<ruka>/`.

Celé zápisy, které se při přepisu přečtou, agent vypíše do `ruce/<ruka>/zapisy.tsv` (sloupec `radky` s id řádků).
`ocr.py dokonci` (nebo `ocr.py uloz` bez tréninku) je hned na začátku převezme do `knihy/<archiv>/<kniha>/precteno.tsv`
(`jistota nízká`, v `ostatni` poznámka, že jde jen o řádky vybrané k tréninku, `text` složený z přepsaných řádků
s konci `|`) a přepsané řádky zapíše do `prepisy-radku.tsv`. Zkontroluj, že `zapisy.tsv` existuje a má `radky`;
přepis od člověka ve formuláři zápisy nemá, jeho řádky se uloží i tak.

## 7. Dokončení ruky

`python tools/ocr/ocr.py dokonci <archiv>/<kniha> <ruka> --prepsal "<jméno> + <model>/<effort>"`:
trénink (asi 35 min, počítač nesmí usnout – skript to zařídí), přesnost na kontrolních řádcích proti startovnímu
modelu, TužceOCR a čtením v indexu, čtení úseků ruky, zápis `ocr-pp6-<kniha>-<ruka>.tsv`, `stranky-…tsv`, položka
v `kniha.yaml` a `tools/kontrola.py`.

- Model vede, když je na kontrolních řádcích aspoň o 2 body přesnosti znaků lepší než startovní model, TužkaOCR
  i každé čtení v indexu (`--min-naskok`, výchozí 2): na 15–20 řádcích je menší rozdíl náhoda.
- Každý pokus o ruku, i neúspěšný, zapíše `dokonci` jako řádek do `knihy/<archiv>/<kniha>/doladeni.tsv` (přesnost
  doladěného a startovního modelu, TužkyOCR a ostatních čtení, náskok, výsledek); commitni ho i bez čtení, ať další
  čtenář ruku nezkouší znovu. `kandidati.py` takovou knihu nenabízí (s `--i-zacate` ji vypíše i s pokusy); pokus
  s jiným startovním modelem (sloupec `start`) knihu neskryje, nový model může uspět tam, kde starý nevedl.
- Přepsané řádky zapíše `dokonci` do `knihy/<archiv>/<kniha>/prepisy-radku.tsv` (text s polohou na snímku), i když
  model nevede; commitni je s `doladeni.tsv`. Přepis je nejdražší část postupu a nový model se na něm dá doladit
  znovu. Starší přepis bez zápisu doplní `python tools/ocr/prepisy.py <pracovní složka> <ruka> <archiv/kniha>
  --prepsal <kdo>`.
- Nové doladění ruky, která už čtení v indexu má (lepší startovní model, jiné řádky), se zapíše pod nové jméno
  (`…-r4-2`) vedle starého a musí vést o 2 body i před ním; čtení, které už je v gitu, se nepřepisuje.
- Když doladěný model nevede, skript skončí bez zápisu čtení. Řekni výsledek a navrhni: jiné tréninkové řádky
  (`ocr.py archy` s jinými stranami), sloučení s podobnou rukou, ruku nechat PERO, nebo čtení startovním modelem
  (`--bez-treninku`), když startovní model čte lépe než TužkaOCR a čtení v indexu (skript to vypíše). Čte-li už startovní model
  kolem 90 % (úhledná ruka, Deštné 24-4 r1772: start 89,8 %, doladěný 90,6 %), doladění nepomůže. `--presto` jen na
  výslovné přání uživatele.
- Na konci `python tools/kontrola.py` musí ukázat 0 chyb; commit změn v `knihy/`.

## 8. Odhad nákladů (na jednu ruku)

| krok | čas | tokeny Clauda |
|---|---|---|
| instalace (jednou) | asi 10 min | – |
| stažení, řádky, úseky (celá kniha) | VČA 3–35 min (184 snímků 3 min, 284 snímků 35 min), řádky a úseky 5–10 min | – |
| kontrola hranic Claudem | – | malé (`hranice_*.jpg`, obrázek na dvě hranice) |
| shoda startovního modelu s TužkouOCR (`shoda.tsv`, v `priprav`) | 3 min | – |
| přepis 70 řádků Claudem (Opus 5.5) | 11–45 min | xhigh: 5–20 milionů, z toho 95 % čtení z mezipaměti, v cenách API 3–9 USD; high s obrázky po několika: 20 řádků za 1,1 milionu, 1,2 USD |
| trénink, kontrola, čtení | 45–60 min na 16 jádrech (z toho trénink 35–40 min) | – |
| čtení ruky startovním modelem (`--bez-treninku`) | 10–15 min | – |
| hlavní sezení, které práci řídí | po celou dobu | roste s délkou sezení; viz níže |

Naměřeno na latinské matrice Deštné 24-4 (VČA, 12/2026): ruka v tabulce (66 řádků, 19 otevřených obrázků) 5,6 milionu
tokenů, 3,2 USD, 11 min; souvislý text (70 řádků, 30 obrázků) 9,2 milionu, 5,3 USD, 19 min. Oba agenti dohromady
ubrali na plánu Team asi 1 bod týdenního a 9 bodů pětihodinového limitu. Hlavní sezení (výběr knihy, hranice,
zadání, kontrola, k tomu opravy nástrojů) spotřebovalo 33 milionů tokenů, 10 USD. Třetí ruka téže knihy podle zásad
níže: agent 12,2 milionu, 5,8 USD, 22 min (79 volání, 30 obrázků), hlavní sezení jen 2,5 milionu, 1,2 USD (22 volání).
Kurent (Rokytnice 138-11, 12/2026) s agentem na effortu high a obrázky po několika: přepis 70 řádků 1,1 milionu,
1,7 USD, 8 min (10 volání, 17 obrázků); kontrola hranic agentem 1,3 milionu, 1,15 USD; hlavní sezení 8,4 milionu,
3,15 USD (53 volání, nejvíc výběr knihy z výpisů indexu). Limit Team: pětihodinový +2 body, týdenní +1 bod.
Každé volání znovu čte celý kontext sezení (na začátku asi 90 tisíc tokenů, s každým souborem, obrázkem a výpisem
roste), takže hlavní sezení drž štíhlé:
- kód nástrojů nečti, stačí `--help` a tento skill;
- obrázky (ukázky písma, `hranice_*.jpg`) otevírej v agentovi, který vrátí jen závěr, ne v hlavním sezení;
- dlouhé kroky (`priprav`, `dokonci` pro všechny ruce za sebou) spusť jedním příkazem na pozadí a čekej na oznámení
  o konci, bez průběžných kontrol; z výpisů čti jen konec (`tail`).

Tokeny agenta sečti z jeho přepisu (`usage` všech volání); číslo, které vrátí nástroj Agent, je jen kontext
posledního volání (u přepisu asi 0,3 milionu). Uživateli s předplatným řekni stav limitu před přepisem a po něm.

## 9. Odeslání

Shrň výsledek (ruce, přesnost na kontrolních řádcích, počet řádků, co zůstalo PERO) a nabídni pull request podle
AGENTS.md; do popisu napiš i jméno modelu, jeho otisk z `kniha.yaml` a startovní model. Bez souhlasu nic neodesílej.
Model ruky (`ruce/<ruka>/model.safetensors`) a `prepis.tsv` uživatel schová; jsou startem pro další knihy a správce
indexu o ně může požádat.
