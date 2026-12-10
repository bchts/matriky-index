# Čtení celé knihy modelem doladěným na písaře

Pochází váš rod z Dlouhé Lhoty a rádi byste, aby se v matrikách, které se Dlouhé Lhoty týkají, dalo hledat v celé
knize? Vyberte si knihu vesnice, města nebo čtvrti podle svého a pomozte ji celou naindexovat. Stačí kousek práce:
přepíšete 70 řádků jednoho písaře (nebo to necháte udělat Clauda či jiný AI model), nebo půjčíte na pár hodin svůj
počítač. Vašich 70 přečtených řádků poslouží jako trénink pro automatické čtení celého zbytku knihy: AI model se
z vašeho čtení naučí číst zbytek textu stejného písaře. Podle našich zkušebních čtení takto natrénovaný model přečte
správně zhruba 80–88 % znaků. Navíc je to mnohem levnější než číst celou knihu Claudem.

## Kterou cestou

| | máte | uděláte | návod |
|---|---|---|---|
| **1** | Claude Code | celou knihu s Claudem; instalaci i všechny kroky obstará skill `cteni-knihy` | [Cesta 1](#cesta-1-s-claudem) |
| **2** | počítač a chuť instalovat nástroje a spouštět skripty | celou knihu sami, přepis řádků sami nebo s někým | [Cesta 2](#cesta-2-se-skripty) |
| **3** | jen prohlížeč a umíte číst staré písmo | přepis 70 řádků jednoho písaře; zbytek knihy přečte GitHub (u Porta fontium a VČA), jinak někdo s počítačem | [Cesta 3](#cesta-3-jen-přepis-řádků) |

> **Hledáme dobrovolníky** pro všechny tři cesty – a hlavně někoho, kdo cestu 2 vyzkouší na **macOS** a **Linuxu**:
> automatická zkouška tam prochází, ale ručně to tam ještě nikdo nedělal. Ozvěte se v [Issues](../../issues).

## Proč to stojí za to

Obecné modely – [PERO OCR](https://pero-ocr.fit.vutbr.cz/) (FIT VUT Brno), [Transkribus](https://www.transkribus.org/)
(model Czech Handwriting M1) a [TužkaOCR](https://github.com/moravianlibrary/TuzkaOCR) (Moravská zemská knihovna) –
přečtou ze slov s velkým písmenem v těchto knihách zhruba čtvrtinu až polovinu. Zkoušeli jsme i
[TrOCR pro kurent](https://huggingface.co/dh-unibe/trocr-kurrent-XVI-XVII) a německý model nástroje
[kraken](https://kraken.re/); na české kurzívě čtou hůř než PERO.

Model [PP-OCRv6](https://zenodo.org/records/21788405) (kraken, Apache-2.0) **doladěný na 50 řádcích jedné ruky** čte
tu ruku o 10–15 bodů přesnosti znaků lépe a najde o 14–27 bodů víc jmen než PERO; spolu s PERO najde nejvíc. Na
jiného písaře se zisk přenese, jen když píše podobně, proto se kniha dělí na úseky podle rukou a model se ladí na
každou ruku zvlášť. Výsledek se do indexu zapíše jako další strojové čtení (`ocr-pp6-<kniha>-<ruka>.tsv`) vedle PERO
a hledá se v něm `tools/hledej.py` jako dosud.

## Výběr knihy

Knihu si vyberete sami, nejčastěji podle vesnice, odkud pochází váš rod. Stačí, že ji ještě nikdo nečte (issue
„Čtu: <archiv>/<kniha>“, formulář „Čtu knihu“ v [Issues](../../issues/new/choose)) a nemá doladěné čtení
(`ocr-pp6-…` v `knihy/<archiv>/<kniha>/kniha.yaml`). Knihy z archivů, které skripty stáhnou, vypíše
`python tools/ocr/kandidati.py --farnost <obec>` (další volby `--roky 1650-1750`, `--jazyk lat`, `--help`); knihy,
na kterých už někdo dolaďoval, ukáže jen s `--i-zacate`.

Má-li kniha už přečtené zápisy v `precteno.tsv`, ušetří část přepisu: řádky zápisů s doslovným textem (sloupec
`text`, konce řádků `|`, viz [README](README.md#precteno-tsv--zápisy-přečtené-očima)) se v podkladech pro přepis
předvyplní a stačí je zkontrolovat, jména ze zápisů dostane přepisující jako nápovědu.

## Cesta 1: s Claudem

V Claude Code ve složce klonu indexu (`git clone https://github.com/pe-pan/matriky-index`) napište:

```
Přečti knihu <archiv>/<kniha> doladěným modelem
```

Skill `cteni-knihy` ([.claude/skills/cteni-knihy/](.claude/skills/cteni-knihy/)) se nejdřív zeptá, co chcete dělat
vlastníma rukama (výběr knihy, kontrola hranic písařů, přepis řádků), řekne odhad času a tokenů a pak provede
instalaci i všechny kroky cesty 2. Přepis řádků jednoho písaře Claudem (Opus 5.5) zpracuje 5–20 milionů tokenů,
většinou levné čtení z mezipaměti; v cenách API to dělá 3–9 dolarů. Další tokeny spotřebuje sezení, které práci řídí
(při štíhlém postupu asi 2,5 milionu, přes 1 dolar). Kolik to ubere z limitu vašeho předplatného,
ukáže [claude.ai/settings/usage](https://claude.ai/settings/usage).

## Cesta 2: se skripty

### Instalace (jednou)

Máte-li Git a Python 3.12, stačí v příkazové řádce:

```
git clone https://github.com/pe-pan/matriky-index
cd matriky-index
powershell -ExecutionPolicy Bypass -File tools\ocr\install.ps1     (Windows)
bash tools/ocr/install.sh                                           (macOS, Linux)
```

Co je k tomu potřeba podle systému:

| krok | Windows | macOS | Linux |
|---|---|---|---|
| Git | `winget install Git.Git` | `xcode-select --install` (přinese i překladač) | `sudo apt install git` |
| Python 3.12 | `winget install Python.Python.3.12` nebo [python.org 3.12.10](https://www.python.org/downloads/release/python-31210/) („Add to PATH“) | [python.org](https://www.python.org/downloads/) nebo `brew install python@3.12` | `sudo apt install python3.12 python3.12-venv` |
| překladač C++ (jen trénink) | `winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"` (asi 6,5 GB disku) | z `xcode-select --install` | `sudo apt install build-essential` |

Po instalaci Gitu a Pythonu otevřete **nové okno** příkazové řádky; v tom starém je `git` ani `py` nenajde.

Na Windows, které se dlouho neaktualizovaly (Windows 11 z roku 2022), je winget starý: `winget --version` ukáže
v1.2 a `winget install` spadne bez hlášky. Aktualizujte v Microsoft Storu aplikaci „Instalační služba aplikace“ (App
Installer), nebo nainstalujte vše z webu: Git z [git-scm.com](https://git-scm.com/download/win), Python 3.12.10
z [python.org](https://www.python.org/downloads/release/python-31210/) („Windows installer (64-bit)“; novější
Python 3.13 nebo 3.14 instalační skript nevezme) a překladač z
[visualstudio.microsoft.com/visual-cpp-build-tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
(v instalátoru zaškrtněte „Vývoj desktopových aplikací pomocí C++“).

Instalační skript vytvoří prostředí v `~/matriky-ocr/venv` (asi 1,7 GB balíků: kraken s PyTorchem pro procesor,
TužkaOCR), stáhne startovní model PP-OCRv6 (13 MB) a na konci prostředí vyzkouší. Stačí počítač se 4 a více jádry,
8 GB paměti a asi 3 GB disku (+ asi 7 MB na snímek knihy, kniha o 300 snímcích 2,2 GB; trénink ruky dočasně
1,3 GB; na Windows +6,5 GB překladač); grafická karta není potřeba. Další příkazy spouštějte Pythonem z prostředí:
`~/matriky-ocr/venv/bin/python` (Windows `%USERPROFILE%\matriky-ocr\venv\Scripts\python.exe`).

### Postup po krocích

🤖 dělá počítač (skript), 🧑 dělá člověk, 💬 může místo člověka udělat Claude. `ocr.py` = `<python z prostředí>
tools/ocr/ocr.py`; `<kniha>` = `<archiv>/<složka knihy>` jako v `knihy/`.

| # | krok | kdo | jak | výsledek | čas |
|---|---|---|---|---|---|
| 1 | výběr knihy | 🧑 | podle oddílu [Výběr knihy](#výběr-knihy) | issue „Čtu: <archiv>/<kniha>“ | |
| 2 | stažení, řádky, úseky písařů, podklady | 🤖 | `ocr.py priprav <kniha>` | `~/matriky-ocr/<kniha>/`: `useky.html`, `useky.tsv`, `shoda.tsv`, `ruce/<ruka>/prepis.html`, `arch_*.jpg` | stažení minuty až desítky minut (VČA 319 snímků za 3 min); řádky 5 min / 130 snímků na 16 jádrech, 3 h / 319 snímků na 2 jádrech |
| 3 | kontrola hranic písařů | 🧑 💬 | `useky.html`: je na hranici opravdu jiná ruka? Opravy v `useky.tsv` (sloupec `ruka` sloučí úseky, `od`/`do` posune hranici, `ladit`), pak `ocr.py archy <kniha> <ruka>`. Kniha řazená po obcích střídá písaře v každém oddílu znovu a jinou ruku uvnitř úseku hranice neukážou: projděte i snímky, kde se mění hustota řádků (výpis `priprav`) nebo rok skočí zpět | potvrzené ruce | 10–20 min |
| 4 | přepis 50 + 20 řádků každé ruky, kterou `shoda.tsv` doporučuje doladit | 🧑 💬 | `prepis.html` v prohlížeči (oddíl [Cesta 3](#cesta-3-jen-přepis-řádků)); `prepis.tsv` patří do `ruce/<ruka>/` | `prepis.tsv` | 1–2 h člověk / 25–45 min Claude |
| 5 | přepis do indexu, trénink, kontrola, čtení, zápis | 🤖 | `ocr.py dokonci <kniha> <ruka> --prepsal "<jméno>"`; jen uložit přepis bez tréninku: `ocr.py uloz <kniha> <ruka> --prepsal "<jméno>"` | hned na začátku přepsané řádky do `prepisy-radku.tsv` a celé zápisy ze `zapisy.tsv` do `precteno.tsv`; pak `knihy/<kniha>/ocr-pp6-…tsv` a položka v `kniha.yaml`, nebo „model nevede“ a zapíše se jen řádek pokusu do `doladeni.tsv`. Ruka „bez tréninku“: `ocr.py dokonci <kniha> <ruka> --bez-treninku` zapíše čtení startovním modelem (`ocr-pp6start-…tsv`) | asi 1 h na 16 jádrech, 2 h na 4; na 2 jádrech trénink 4 h (12 min na epochu) a čtení 20 000 řádků 75 min |
| 6 | zápisy přečtené při přepisu | 🧑 💬 | Claude je vypíše do `ruce/<ruka>/zapisy.tsv` a krok 5 je převezme sám; člověk, který při přepisu přečetl celý zápis, ho může do `precteno.tsv` dopsat podle [README](README.md#precteno-tsv--zápisy-přečtené-očima) (jeho řádky jsou v indexu i bez toho) | nové řádky `precteno.tsv` | |
| 7 | odeslání | 🧑 | `python tools/kontrola.py`, pull request podle [CONTRIBUTING](CONTRIBUTING.md); do popisu ruce, přesnost z kontroly, model | pull request | |

Každý krok jde přerušit a spustit znovu; hotové části se přeskočí. Stav knihy: `ocr.py stav <kniha>`. Skripty brání
uspání počítače, ne restartu: na Windows na dobu kroků 2 a 5 pozastavte aktualizace (Nastavení › Windows Update ›
Pozastavit aktualizace), jinak po noční aktualizaci počítač restartuje a krok začne znovu.

**Když model nevede** (krok 5 zapíše jen pokus do `doladeni.tsv`, čtení ne; i ten řádek pošlete, ať knihu nikdo
nezkouší znovu stejně; s novým startovním modelem ji `kandidati.py` nabídne znovu; vést znamená být na kontrolních řádcích aspoň o 2 body přesnosti
znaků lepší než startovní model, TužkaOCR i čtení v indexu): zkuste jiné tréninkové strany (`ocr.py archy` po úpravě
`useky.tsv`), sloučení s podobnou rukou, nebo ruku nechte PERO. Úhlednou ruku, kterou startovní model čte kolem 90 %,
doladění nezlepší; takovou ruku pozná už krok 2 (`shoda.tsv`: startovní model a TužkaOCR se shodují aspoň na 85 %)
a stačí ji přečíst startovním modelem bez přepisu řádků (`--bez-treninku`).

### Stažení podle archivu

Skripty stahují přes `tools/scan/slusne.py`, který sám dodržuje limity archivů.

| archiv | jak |
|---|---|
| [Porta fontium](https://www.portafontium.eu/) (SOA Plzeň) | `ocr.py priprav` stáhne sám |
| [VČA – ARON](https://aron.vychodoceskearchivy.cz/) (SOA Zámrsk) | `ocr.py priprav` stáhne sám; zip knihy najde podle odkazu v `kniha.yaml` |
| [eBadatelna SOA Praha](https://ebadatelna.soapraha.cz/) | v Chromu: otevřít knihu, do karty vložit [`tools/ocr/prohlizec.js`](tools/ocr/prohlizec.js), `stahniEbadatelna(<id>, <od>, <do>)` (15 s na snímek; Chrome se napoprvé zeptá na automatické stahování), pak `stahni.py soapraha/<id> <skeny> --ze-stazenych` a `ocr.py priprav <kniha> --bez-stazeni` |
| [Acta Publica](https://www.mza.cz/actapublica/) (MZA Brno) | v prohlížeči jen po jednotlivých snímcích (`stahniMza`); při rychlém stahování archiv dočasně blokuje IP |
| [Digitální badatelna ZA Opava](https://digi.archives.cz/da/), [FamilySearch](https://www.familysearch.org/) | ručně; snímky pojmenované číslem (`0001.jpg`) do `~/matriky-ocr/<kniha>/skeny/`, pak `--bez-stazeni` |
| [DigiArchiv SOA Třeboň](https://digi.ceskearchivy.cz/) | skripty ho nestahují |

## Cesta 3: jen přepis řádků

**Chcete přepisovat?** Otevřete stránku [Přepis řádků](https://pe-pan.github.io/matriky-index/cist.html) na webu
indexu. Stačí prohlížeč; nic se neinstaluje, účet nepotřebujete a váš počítač nemusí nic počítat.

1. **Vybrat knihu:** najdete knihu své obce nebo farnosti (hledáním, nebo podle kraje a okresu) a kliknete na „Chci
   číst tuto knihu“. Kniha se připraví za několik hodin; mezitím si ji můžete prohlédnout v archivu. Chcete-li,
   necháte e-mail a přijde vám zpráva, až bude připravená.
2. **Číst připravenou knihu:** vyberete písaře připravené knihy a přepíšete jeho 70 řádků přímo na stránce, podle
   pravidel níže. U každého řádku je výřez, tlačítko „Celá strana“ ukáže stranu, ze které řádek je. Rozpracovaný
   přepis si stránka pamatuje v prohlížeči, takže můžete pokračovat jindy.
3. **Odeslat:** napíšete jméno, jak chcete být uvedeni v indexu, a přepis odešlete. Index ho do pár minut převezme
   a správce pak spustí učení a čtení zbytku knihy.
4. **Výsledek:** v rámečku „Moje knihy“ na stránce (a e-mailem, pokud jste ho nechali) se dozvíte, jak počítač po
   učení čte: kolik znaků kontrolních řádků přečte správně, srovnání vašeho a jeho čtení a odkaz na celý strojově
   přečtený text knihy, ve kterém jde hledat jména.

Kdo má účet na GitHubu, může místo formuláře na webu stáhnout `prepis.html` z komentáře v issue knihy „Čtu:
<archiv>/<kniha>“, uložit přepis tlačítkem „Uložit prepis.tsv“ a soubor přetáhnout do nového komentáře v témže issue
s řádkem `Jméno: Jan Novák`; jde i zip s ním. O knihu, kterou web nenabízí (jiný archiv), si řekněte formulářem
[„Přepíšu řádky“](../../issues/new?template=prepisu-radky.yml).

Nahoře ve formuláři jsou dva vzorové řádky, jeden přepsaný správně a jeden s chybou, kterou si můžete zkusit opravit.
U každého řádku knihy je výřez a pole:

- přepište doslovně, jak je napsáno: stará ortografie (w, g za j, y, ss, cz, rz, au), velká a malá písmena
  a interpunkce podle rukopisu; zkratky nerozvádějte a pište i s tečkou; dlouhé s jako „s“; dělicí znaménko na
  konci řádku vynechte; v latině pište u/v, i/j a ij, æ a ę tak, jak jsou psané, a nadepsaná písmena do řádku (Stæ);
  zkratkovou čárku nebo vlnovku nad písmenem (Āna za Anna) vynechte, zkratku „et“ podobnou písmenu A nebo & pište
  „et“;
- co nepřečtete jistě, označte „nejisté“ a do poznámky napište proč; řádek s přeškrtnutým nebo cizím textem nebo
  špatně vyříznutý označte „vyřadit“;
- žlutě označené řádky jsou předvyplněné ze zápisů, které už někdo do indexu přečetl: porovnejte je s výřezem,
  opravte a zaškrtněte „zkontrolováno“ (oprava textu ho zaškrtne sama); nezkontrolovaný řádek se do tréninku
  nevezme. Předvyplnění z citátu je jen přibližné: často chybí začátek nebo konec řádku (slovo rozdělené mezi
  řádky), interpunkce je jiná a slova bývají přiřazená k sousednímu řádku, takže řádek přepište podle výřezu;
- modrý rámeček nad prvním řádkem strany vypisuje zápisy té strany z indexu: jména, která se vám na výřezu
  špatně čtou, v něm najdete, ale přepisujte, jak je napsáno na výřezu;
- práce se ukládá průběžně v prohlížeči. Ve staženém `prepis.html` uložíte hotovou práci tlačítkem „Uložit
  prepis.tsv“ a tlačítkem „načíst“ otevřete i rozpracovaný nebo Claudův přepis k opravě.

Opravený přepis téže ruky odešlete znovu (nebo přiložte do dalšího komentáře); nahradí ten dřívější.

## Předávání mezi cestami

Vše běží přes issue „Čtu: <archiv>/<kniha>“; `<archiv>/<kniha>` podle složky v `knihy/` patří do názvu issue, např.
`Čtu: vca/62112025`. Issue založí čtenář na webu („Chci číst tuto knihu“, za něj bot prostředníka), nebo kdokoli
formulářem „Čtu knihu“. U knih z Porta fontium a VČA udělá všechno kromě přepisu GitHub (workflow
`cteni-priprava.yml`, `cteni-prepis.yml`, `cteni-trenink.yml` a `cteni-zverejneno.yml`; web `cist.html` sestavuje
`pages.yml`):

| krok | kdo | jak | co se stane |
|---|---|---|---|
| příprava | čtenář na webu (VČA, nejvýš 3 knihy denně) nebo správce | „Chci číst tuto knihu“ na webu, nebo štítek `připravit` na issue | GitHub stáhne skeny (přes `tools/scan/slusne.py`; při 403, 429 nebo 503 skončí a napíše to do issue), spustí `ocr.py priprav`, do issue napíše tabulku rukou a na web dá formuláře rukou, které hledají čtenáře; přidá štítek `hledá čtenáře`. Na 300 snímků asi 1–2 h. Knihy z Porta fontium připravuje vždy správce |
| kontrola hranic | správce | `useky.html` z komentáře | je na hranici úseků opravdu jiná ruka? Opravu hranic workflow zatím neumí (viz níže) |
| přepis | čtenář | „Odeslat“ ve formuláři na webu, nebo `prepis.tsv` do komentáře | z webu přijde přepis jako komentář bota s blokem ```` ```tsv ````; GitHub ho zkontroluje (jen jako data: sloupce, id řádků z přípravy, účel) a přepsané řádky hned zapíše do `prepisy-radku.tsv` v pull requestu z větve `cteni-<issue>`; odpoví komentářem |
| trénink | správce | štítek `trénovat` | pro každou ruku s přepisem `ocr.py dokonci` (asi 1–3 h na ruku), ruce „bez tréninku“ přečte startovní model; výsledek, i „model nevede“, přidá do pull requestu a napíše do issue. Až má výsledek každá ruka k doladění, dostane pull request `Closes #<issue>` |
| sloučení | správce | pull request | kontrola dat je v komentáři pull requestu jako u ostatních; přepis jde sloučit i před tréninkem. Po sloučení dostanou čtenáři e-mail (nechali-li ho) a na webu je stránka výsledku |

Štítky `připravit` a `trénovat` smí dávat jen člověk s právem zápisu (a `připravit` bot prostředníka); workflow je
po doběhnutí sundá, takže jdou dát znovu (`trénovat` jen tehdy, když trénink neběží). Oba kroky jdou spustit i ručně
v Actions s číslem issue. Formulář na webu odesílá přes prostředníka u Cloudflare, protože statická stránka sama do
repozitáře psát nemůže; jeho nastavení je v [tools/cteni_relay/README.md](tools/cteni_relay/README.md). E-mail
čtenáře zůstává jen u prostředníka a po odeslání zprávy se smaže.

Kde co zůstane: `prepis.html`, podklady formulářů na webu (výřezy a zmenšené celé strany, ze kterých jsou),
kontrolní řádky po tréninku, `useky.html` a kostra knihy (id a polohy řádků, šablony přepisu, bez obrázků)
v předběžném vydání [podklady-k-prepisu](../../releases/tag/podklady-k-prepisu); pracovní složka bez skenů pro
trénink v artefaktu běhu přípravy (90 dní); model každé doladěné ruky v artefaktu běhu tréninku (90 dní); stav knihy
v komentáři workflow v issue. Vyprší-li pracovní složka dřív, než se trénuje, stačí znovu štítek `připravit`:
rozložení řádků TužkaOCR je deterministické a ruka, kterou už někdo přepisuje, dostane tytéž řádky.

Knihu z jiného archivu, knihu s opravenými hranicemi písařů nebo knihu, jejíž příprava se nevejde do 6 h na běh,
připraví někdo na svém počítači (cesta 1 nebo 2): napíše do issue, které ruce hledají čtenáře, přidá štítek
„hledá čtenáře“ a přiloží zip s `prepis.html`; čtenář přiloží hotový `prepis.tsv` a trénink udělá ten, kdo knihu
připravil. Výsledek přijde jako pull request s `Closes #<issue>`.

Přepsané řádky jdou do indexu samy: `ocr.py dokonci` je hned na začátku zapíše do `prepisy-radku.tsv` knihy s polohou
na snímku, i když trénink nedoběhne nebo model nevede, aby se na nich dal kdykoli doladit nový model. Kdo přepis od
čtenáře dostane a hned trénovat nemůže, uloží ho `ocr.py uloz`; `ocr.py archy` hotový přepis nepřepíše (s `--znovu`
ho nechá vedle jako `prepis-<čas>.tsv`).
Model ruky (`ruce/<ruka>/model.safetensors`, 13 MB) si nechte; hodí se jako start pro podobnou ruku a správce indexu
o něj může požádat.

## Jaké písmo

Postup je ověřený na české kurzívě 17.–18. století (čtyři knihy z Plzeňska a východních Čech) a na latině
18. století. V matrice Deštné v Orlických horách 1756–1784 (VČA, sign. 24-4) přečetl model doladěný na 41 řádcích
souvislého latinského textu jedné ruky 88,4 % znaků kontrolních řádků (startovní model 82,6 %, TužkaOCR 74,7 %)
a 54 % slov s velkým písmenem (startovní model 38 %, TužkaOCR 28 %); jiná ruka téže knihy 88,6 % znaků (startovní
model 75,5 %, TužkaOCR 74,6 %) a 50 % slov s velkým písmenem (startovní model i TužkaOCR 9 %). Úhlednou ruku téže knihy v latinské tabulce
četl už startovní model na 89,8 % a doladění na 43 řádcích přidalo jen 0,8 bodu (90,6 %, TužkaOCR 88,0 %), jména
nečetlo lépe. PERO tahle kniha nemá, srovnání s ním chybí.

Na německém kurentu doladěný model nevedl. V matrice oddaných Rokytnice v Orlických horách 1812–1857 (VČA,
sign. 138-11) píše farář F. Schmid 1835–1857 rychlý, silně skloněný kurent v tabulce. Na 18 kontrolních řádcích
přečetl startovní model 55,5 % znaků, model doladěný na 45 řádcích 63,1 %, TužkaOCR 63,8 % a PERO 65,8 %; na 8
řádcích, jejichž přepisem si byl Claude jistý, doladěný 67,6 % a TužkaOCR 69,3 %. Doladění přidalo 7,6 bodu, ale
start na kurentu je tak nízko, že 45 řádků nestačí; kurent zatím čte nejlépe PERO. Přepis byl nejistý u 29 ze 63
řádků (jména a místa) a šikmé písmo dává do výřezu kus sousedního řádku. Jestli pomůže víc tréninkových řádků nebo
přepis od člověka, který kurent čte, zatím nikdo nezkusil. Pozdější písmo (latinku 19. století) zatím nikdo
nezkusil; kontrola v kroku 5 ukáže, jestli model vede. Kdo to zkusí, napište výsledek do issue knihy.

## Kontrola mimo vaše počítače

Při každé změně v `tools/ocr/` projde automatická zkouška na Linuxu, macOS a Windows
([`.github/workflows/ocr.yml`](.github/workflows/ocr.yml)): instalace, kontrola prostředí a celý postup na vykreslené
knize s tréninkem jedné epochy. Kroky cesty 3 na GitHubu (kniha z issue, stav, kontrola přepisu z přílohy i z webu,
podklady formulářů a data webu, plán a výsledky tréninku, popis pull requestu) zkouší bez GitHubu a bez OCR
[`tools/zkouska_cteni_issue.py`](tools/zkouska_cteni_issue.py), prostředníka bez Cloudflare
[`tools/cteni_relay/zkouska.js`](tools/cteni_relay/zkouska.js)
([`.github/workflows/cteni-zkouska.yml`](.github/workflows/cteni-zkouska.yml)).
