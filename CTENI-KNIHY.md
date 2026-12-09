# Čtení celé knihy modelem doladěným na písaře

Návod pro ty, kdo chtějí pomoci strojově přečíst celou knihu matrik v české kurzívě 17.–18. století – i jen kouskem:
vlastníma očima (přepis 70 řádků), Claudem, nebo časem svého počítače. Skripty jsou v [`tools/ocr/`](tools/ocr/),
s Claude Code je vše v jednom skillu `cteni-knihy` ([.claude/skills/cteni-knihy/](.claude/skills/cteni-knihy/)).

> **Hledáme dobrovolníky:** čtenáře staré kurzívy, majitele Claude Code a počítače na trénink. A hlavně někoho, kdo
> postup vyzkouší na **macOS** a **Linuxu** – automatická zkouška tam prochází, ale ručně to tam ještě nikdo nedělal.
> Ozvěte se v [Issues](../../issues).

## Proč to stojí za to

Obecné modely (PERO, Transkribus, TužkaOCR) přečtou ze slov s velkým písmenem v těchto knihách zhruba čtvrtinu až
polovinu. Model **PP-OCRv6 doladěný na 50 řádcích jedné ruky** čte tu ruku o 10–15 bodů přesnosti znaků lépe a najde
o 14–27 bodů víc jmen než PERO; spolu s PERO najde nejvíc. Na jiného písaře se zisk přenese, jen když píše podobně,
proto se kniha dělí na úseky podle rukou a model se ladí na každou ruku zvlášť. Výsledek se do indexu zapíše jako
další strojové čtení (`ocr-pp6-<kniha>-<ruka>.tsv`) vedle PERO a hledá se v něm `tools/hledej.py` jako dosud.

## Role

Značky v tabulkách: 🤖 dělá počítač (skript), 🧑 dělá člověk, 💬 může místo člověka udělat Claude.

| role | co potřebuje | co dělá |
|---|---|---|
| 🧑 **Čtenář** | prohlížeč, umět číst kurzívu 17.–18. stol. | přepíše 50 + 20 řádků jedné ruky ve formuláři `prepis.html`, asi 1–2 hodiny |
| 💬 **Claude** | Claude Code (předplatné Pro nebo Max) | přepíše řádky nebo zkontroluje hranice písařů; asi 0,3 mil. tokenů na ruku |
| 🤖 **Počítač** | počítač se 4 a více jádry, 8 GB paměti, asi 3 GB disku (+1–2 GB na knihu); instalace podle oddílu níže | stáhne knihu, rozdělí ji na řádky a ruce, natrénuje modely, přečte knihu, připraví zápis do indexu |
| 🧑 **Správce** | | vybírá knihy, schvaluje hranice rukou a pull requesty, schovává modely |

Role se dají kombinovat i dělit: majitel počítače připraví podklady, čtenář je přepíše, majitel počítače dokončí.

## Instalace (role Počítač, jednou)

| krok | Windows | macOS | Linux |
|---|---|---|---|
| Git | `winget install Git.Git` | `xcode-select --install` (přinese i překladač) | `sudo apt install git` |
| Python 3.12 | `winget install Python.Python.3.12` nebo [python.org](https://www.python.org/downloads/) („Add to PATH“) | [python.org](https://www.python.org/downloads/) nebo `brew install python@3.12` | `sudo apt install python3.12 python3.12-venv` |
| překladač C++ (jen trénink) | `winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"` (několik GB) | z `xcode-select --install` | `sudo apt install build-essential` |
| klon indexu | `git clone https://github.com/pe-pan/matriky-index` | totéž | totéž |
| 🤖 prostředí a model | `powershell -ExecutionPolicy Bypass -File tools\ocr\install.ps1` | `bash tools/ocr/install.sh` | `bash tools/ocr/install.sh` |
| 🤖 kontrola | spustí ji instalační skript (`ocr.py over`) | totéž | totéž |

Instalační skript vytvoří prostředí v `~/matriky-ocr/venv` (asi 1,7 GB balíků: kraken s PyTorchem pro procesor,
TužkaOCR) a stáhne startovní model PP-OCRv6 (13 MB, Zenodo, Apache-2.0). Grafická karta není potřeba. Další příkazy
spouštějte Pythonem z prostředí: `~/matriky-ocr/venv/bin/python` (Windows `%USERPROFILE%\matriky-ocr\venv\Scripts\python.exe`).

## Postup po krocích

`ocr.py` = `<python z prostředí> tools/ocr/ocr.py`; `<kniha>` = `<archiv>/<složka knihy>` jako v `knihy/`.

| # | krok | kdo | jak | výsledek | čas |
|---|---|---|---|---|---|
| 1 | výběr knihy | 🧑 💬 | česká kurzíva, starší než 100/75 let, bez `ocr-pp6-…` v `kniha.yaml`, archiv dovoluje stažení (tabulka níže) | issue „Čtu: <archiv>/<kniha>“ (formulář „Čtu knihu“) | |
| 2 | stažení, řádky, úseky písařů, podklady | 🤖 | `ocr.py priprav <kniha>` | `~/matriky-ocr/<kniha>/`: `useky.html`, `useky.tsv`, `ruce/<ruka>/prepis.html`, `arch_*.jpg` | stažení desítky minut, řádky 5 min / 130 snímků |
| 3 | kontrola hranic písařů | 🧑 💬 | `useky.html`: je na hranici opravdu jiná ruka? Opravy v `useky.tsv` (sloupec `ruka` sloučí úseky, `od`/`do` posune hranici, `ladit`), pak `ocr.py archy <kniha> <ruka>` | potvrzené ruce | 10–20 min |
| 4 | přepis 50 + 20 řádků každé ruky | 🧑 💬 | `prepis.html` v prohlížeči → tlačítko „Uložit prepis.tsv“; soubor patří do `ruce/<ruka>/` | `prepis.tsv` | 1–2 h člověk / 25–45 min Claude |
| 5 | trénink, kontrola, čtení, zápis | 🤖 | `ocr.py dokonci <kniha> <ruka> --prepsal "<jméno>"` (s Claudem `"<jméno> + claude-opus-5-5/xhigh"`) | `knihy/<kniha>/ocr-pp6-…tsv` a položka v `kniha.yaml`; nebo „model nevede“ a nic se nezapíše | asi 1 h na 16 jádrech, 2 h na 4 |
| 6 | zápisy přečtené při přepisu | 🧑 💬 | celé zápisy, které čtenář při přepisu přečetl, do `precteno.tsv` podle [README](README.md#precteno-tsv--zápisy-přečtené-očima) | nové řádky `precteno.tsv` | |
| 7 | kontrola a odeslání | 🧑 | `python tools/kontrola.py`, pull request podle [CONTRIBUTING](CONTRIBUTING.md); do popisu ruce, přesnost z kontroly, model | pull request | |

Každý krok jde přerušit a spustit znovu; hotové části se přeskočí. Stav knihy: `ocr.py stav <kniha>`.

**Když model nevede** (krok 5 skončí bez zápisu): zkuste jiné tréninkové strany (`ocr.py archy` po úpravě
`useky.tsv`), sloučení s podobnou rukou, nebo ruku nechte PERO. Model, který čte hůř než obecné modely, se do
indexu nedává.

## Stažení podle archivu

Pravidla [Ohleduplnosti k archivům](README.md#ohleduplnost-k-archivům) platí plně: celou knihu stahujte jen tehdy,
když ji opravdu budete číst, a vždy přes `tools/scan/slusne.py`. Ověření „nejste robot“ nikdy neobcházejte.

| archiv | jak | kdo |
|---|---|---|
| Porta fontium (SOA Plzeň) | `ocr.py priprav` stáhne sám | 🤖 |
| VČA (SOA Zámrsk) | `ocr.py priprav` stáhne sám (případně `--kod` a `--sign` z názvu souboru v ARON) | 🤖 |
| eBadatelna SOA Praha | skriptům odpovídá 403: knihu otevřít v Chromu, do karty vložit [`tools/ocr/prohlizec.js`](tools/ocr/prohlizec.js), `stahniEbadatelna(<id>, <od>, <do>)` (15 s na snímek, Chrome se napoprvé zeptá na automatické stahování), pak `stahni.py soapraha/<id> <skeny> --ze-stazenych` a `ocr.py priprav <kniha> --bez-stazeni` | 🧑 🤖 |
| Acta Publica (MZA) | jen jednotlivé snímky; po desítkách dotazů na dlaždice archiv blokuje IP. Celé knihy ne. | 🧑 |
| ZA Opava, FamilySearch | ručně podle pravidel archivu, snímky pojmenované číslem (`0001.jpg`) do `~/matriky-ocr/<kniha>/skeny/`, pak `--bez-stazeni` | 🧑 |
| DigiArchiv SOA Třeboň | ne: podmínky zakazují nástroje AI i hromadné stahování | – |

## Přepis řádků (role Čtenář)

Dostanete soubor `prepis.html` (otevřete ho v prohlížeči, nic se neinstaluje). U každého řádku je výřez a pole:

- přepište doslovně, jak je napsáno: stará ortografie (w, g za j, y, ss, cz, rz, au), velká a malá písmena
  a interpunkce podle rukopisu; zkratky nerozvádějte a pište i s tečkou; dlouhé s jako „s“; dělicí znaménko na
  konci řádku vynechte;
- co nepřečtete jistě, označte „nejisté“ a do poznámky napište proč; řádek s přeškrtnutým nebo cizím textem nebo
  špatně vyříznutý označte „vyřadit“;
- práce se ukládá průběžně v prohlížeči; hotovou uložte tlačítkem „Uložit prepis.tsv“ a pošlete zpět (příloha
  v issue knihy, zabalená do zipu). Tlačítkem „načíst“ otevřete i rozpracovaný nebo Claudův přepis k opravě.

Výřezy řádků jsou ze skenů archivu a slouží jen k přepisu pro tento index; dál je nešiřte.

## Předávání mezi rolemi

Vše běží přes issue „Čtu: <archiv>/<kniha>“: majitel počítače tam napíše, které ruce hledají čtenáře, a přiloží
zip s `prepis.html`; čtenář přiloží zip s hotovým `prepis.tsv`; výsledek přijde jako pull request s `Closes #<issue>`.
Model ruky (`ruce/<ruka>/model.safetensors`, 13 MB) a `prepis.tsv` si nechte; správce o ně může požádat, protože
jsou startem pro další knihy.

## Kontrola mimo vaše počítače

Při každé změně v `tools/ocr/` projde automatická zkouška na Linuxu, macOS a Windows
([`.github/workflows/ocr.yml`](.github/workflows/ocr.yml)): instalace, kontrola prostředí a celý postup na vykreslené
knize s tréninkem jedné epochy.
