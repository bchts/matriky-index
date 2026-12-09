"""Kandidáti na čtení celé knihy doladěným modelem: matriky z archivů, které tools/ocr stáhne sám (Porta fontium, VČA),
jeden řádek na knihu, jen z dat indexu (bez dotazů na archivy). Kniha, na které už někdo dolaďoval (čtení
ocr-pp6… nebo řádek v doladeni.tsv, i neúspěšný), se nevypíše; --i-zacate ji vypíše i s pokusy, třeba aby někdo
dodělal ruce, které na ní ještě nikdo nezkoušel. Pokus s jiným startovním modelem (sloupec start v doladeni.tsv),
než je dnešní (--model, OCR_START_MODEL, ~/matriky-ocr/modely/start.safetensors), knihu neskryje: nový model může
uspět tam, kde starý nevedl.

    python tools/ocr/kandidati.py [--farnost <regex>] [--roky 1700-1800] [--jazyk <regex>] [--i-zacate] [--limit 20]

Sloupce: kniha (<archiv>/<kniha> pro ocr.py), farnost nebo název, roky, snímků, jazyk a písmo podle popisu knihy
(lat, něm, čes, kurent, tab = tabulka), strojová čtení v indexu, zápisy očima. Jazyk a počet snímků jsou jen
v části knih; prázdné pole znamená „nezjištěno“, ne „není“. Kdo knihu čte, ukáže issue „Čtu: <archiv>/<kniha>“
(gh issue list --repo pe-pan/matriky-index --search "Čtu").
"""
import argparse
import csv
import hashlib
import os
import re
import sys
import unicodedata
from pathlib import Path

import yaml

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252
INDEX = Path(__file__).resolve().parents[2]
ARCHIVY = ("portafontium", "vca")
ZNAKY = [("lat", r"latin"), ("něm", r"německ|deutsch"), ("kurent", r"kurent"), ("čes", r"\bčesky\b"),
         ("tab", r"tabul")]


def bez_diakritiky(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def roky_knihy(d):
    for pole in ("roky", "nazev", "obsah"):
        text = re.sub(r"poř\.\s*č\.\s*\d+|sign\.?:?\s*[\w-]+(?: \d+)?", "", str(d.get(pole) or ""))
        r = [int(x) for x in re.findall(r"(?<!\d)(1[5-9]\d\d)(?!\d)", text)]
        if r:
            return min(r), max(r)
    return None


def snimku(slozka, d):
    t = slozka / "snimky.tsv"
    if t.exists():
        return sum(1 for _ in open(t, encoding="utf-8")) - 1
    m = re.search(r"(\d+)\s+snímk", str(d.get("obsah") or ""))
    return int(m[1]) if m else None


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--farnost", help="regulární výraz na farnost, název a obsah knihy, bez ohledu na diakritiku")
ap.add_argument("--roky", help="kniha zasahuje do rozsahu let, např. 1650-1750")
ap.add_argument("--jazyk", help="regulární výraz na značky jazyka a písma (lat, něm, kurent, čes, tab)")
ap.add_argument("--archiv", choices=ARCHIVY)
ap.add_argument("--max-ocima", type=int, default=20, help="nejvýš tolik zápisů očima (výchozí 20)")
ap.add_argument("--i-zacate", action="store_true",
                help="i knihy, na kterých už někdo dolaďoval (ocr-pp6…, doladeni.tsv), s jejich pokusy")
ap.add_argument("--model", help="startovní model, se kterým se bude ladit (výchozí jako ocr.py)")
ap.add_argument("--limit", type=int, default=20)
a = ap.parse_args()
od_do = tuple(int(x) for x in a.roky.split("-")) if a.roky else None
model = Path(a.model or os.environ.get("OCR_START_MODEL")
             or Path(os.environ.get("OCR_PRACE") or Path.home() / "matriky-ocr") / "modely" / "start.safetensors")
dnesni_start = hashlib.sha256(model.read_bytes()).hexdigest()[:16] if model.exists() else None

vypis = []
for archiv in ([a.archiv] if a.archiv else ARCHIVY):
    for y in sorted((INDEX / "knihy" / archiv).glob("*/kniha.yaml")):
        d = yaml.safe_load(y.read_text(encoding="utf-8")) or {}
        if d.get("druh", "matrika") != "matrika" or re.search(r"\bindex\b|^rejstřík", str(d.get("nazev") or "") + "|"
                                                               + str(d.get("obsah") or ""), re.I):
            continue  # rejstříky čtení celé knihy nepotřebují
        cteni = [str(o.get("soubor", "")).removeprefix("ocr-").removesuffix(".tsv") for o in d.get("ocr") or []]
        dol = y.parent / "doladeni.tsv"
        radky = list(csv.DictReader(open(dol, encoding="utf-8"), delimiter="\t")) if dol.exists() else []
        # bez otisku (neznámý dnešní model nebo starý řádek) se pokus bere jako dnešní
        dnes = [x for x in radky if not dnesni_start or not x.get("start") or x["start"] == dnesni_start]
        pokusy = [f"{x['ruka']} {x['vysledek']}" + ("" if x in dnes else f" (start {x['start']})") for x in radky]
        if not a.i_zacate and (dnes or any(c.startswith(("pp6-", "pp6start-")) for c in cteni)):
            continue
        p = y.parent / "precteno.tsv"
        ocima = sum(1 for _ in open(p, encoding="utf-8")) - 1 if p.exists() else 0
        if ocima > a.max_ocima:
            continue
        popis = " ".join(str(d.get(k) or "") for k in ("nazev", "obsah", "poznamka"))
        popis += " " + " ".join(str(o.get("poznamka") or "") for o in d.get("ocr") or [])
        znacky = [z for z, v in ZNAKY if re.search(v, popis, re.I)]
        if a.jazyk and not re.search(a.jazyk, " ".join(znacky)):
            continue
        nazev = str(d.get("nazev") or "")
        farnost = str(d.get("farnost") or (nazev.split(" – ", 1)[1] if " – " in nazev else nazev))
        if a.farnost and not re.search(bez_diakritiky(a.farnost), bez_diakritiky(farnost + " " + popis)):
            continue
        r = roky_knihy(d)
        if od_do and (not r or r[1] < od_do[0] or r[0] > od_do[1]):
            continue
        vypis.append((f"{archiv}/{y.parent.name}", farnost[:45], f"{r[0]}–{r[1]}" if r else "", snimku(y.parent, d),
                      ",".join(znacky), ",".join(cteni), ocima, "; ".join(pokusy)))

for kniha, farnost, roky, sn, znacky, cteni, ocima, pokusy in vypis[:a.limit]:
    print(f"{kniha:28s} {farnost:45s} {roky:9s} {str(sn or ''):>4s} sn.  {znacky:14s} {cteni or '–':10s} "
          f"očima {ocima}" + (f"  dolaďováno: {pokusy} (doladeni.tsv)" if pokusy else ""))
print(f"({len(vypis)} knih" + (f", vypsáno {a.limit}" if len(vypis) > a.limit else "") + ")")
