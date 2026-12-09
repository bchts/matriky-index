"""Předběžný odhad, jestli má smysl ruku dolaďovat, ještě před přepisem řádků: startovní model přečte pár stran
každé ruky a jeho čtení se porovná se čtením TužkyOCR z radky.py. Shodnou-li se dva nezávislé modely, čtou oba dobře
a doladění na 50 řádcích přidá málo; ruku pak stačí přečíst startovním modelem (ocr.py dokonci --bez-treninku).
Zapíše shoda.tsv (ruka, snímky, řádků, shoda, doporučení). Běží v prostředí s krakenem.

    python shoda.py <pracovní složka knihy> <startovní model> [--stran 3] [--hranice 85]

Hranice je z Deštného 24-4 (VČA, latina): ruka se shodou 87 % četla startovním modelem 89,8 % znaků a doladění
přidalo 0,8 bodu; ruce se shodou 73 % četla 82,6 % a doladění přidalo 5,8 bodu.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import MIN_SIRKA, lev  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("prace")
ap.add_argument("model")
ap.add_argument("--stran", type=int, default=3, help="kolik snímků každé ruky přečíst (výchozí 3)")
ap.add_argument("--hranice", type=float, default=85.0, help="shoda v %%, od které se ruka nedolaďuje (výchozí 85)")
a = ap.parse_args()
prace = Path(a.prace)

radky = []
for f in sorted((prace / "radky").glob("*/radky.json")):
    radky += json.loads(f.read_text(encoding="utf-8"))["radky"]
radky.sort(key=lambda r: (r["snimek"], r["strana"], r["y"]))
misto = {r["id"]: (r["snimek"], r["strana"], r["y"]) for r in radky}
po_rukach = {}
for u in csv.DictReader(open(prace / "useky.tsv", encoding="utf-8"), delimiter="\t"):
    if u["ladit"] != "ano":
        continue
    od, do = misto[u["od"]], misto[u["do"]]
    po_rukach.setdefault(u["ruka"], []).extend(
        r for r in radky if od <= misto[r["id"]] <= do and r["sirka"] >= MIN_SIRKA)


def txt(r, pripona):
    return prace / "radky" / f"{r['snimek']:04d}" / f"{r['id']}.{pripona}.txt"


vyber = {}
for ruka, rr in po_rukach.items():
    podily = [(k + 1) / (a.stran + 1) for k in range(a.stran)]
    vyber[ruka] = sorted({rr[round(p * (len(rr) - 1))]["snimek"] for p in podily}) if rr else []
cist = sorted({sn for ruka, sn_ in vyber.items() for sn in sn_
               if any(not txt(r, "start").exists() for r in po_rukach[ruka] if r["snimek"] == sn)})
if cist:
    cmd = [sys.executable, str(Path(__file__).resolve().parent / "kraken_krok.py"), "cti", a.model, "start",
           *(str(prace / "radky" / f"{sn:04d}") for sn in cist), "--procesu", "2"]
    if subprocess.run(cmd, env=dict(os.environ, PYTHONUTF8="1")).returncode:
        sys.exit("čtení startovním modelem selhalo")

vysledek = []
for ruka in sorted(po_rukach):
    chyb = znaku = n = 0
    for r in po_rukach[ruka]:
        if r["snimek"] not in vyber[ruka] or not txt(r, "start").exists() or not txt(r, "tz").exists():
            continue
        s, t = txt(r, "start").read_text(encoding="utf-8").strip(), txt(r, "tz").read_text(encoding="utf-8").strip()
        chyb += lev(s, t)
        znaku += max(len(s), len(t), 1)
        n += 1
    shoda = round(100 * (1 - chyb / znaku), 1) if znaku else None
    doporuceni = "bez tréninku" if shoda is not None and shoda >= a.hranice else "doladit"
    vysledek.append([ruka, ",".join(map(str, vyber[ruka])), n, "" if shoda is None else shoda, doporuceni])

with open(prace / "shoda.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["ruka", "snimky", "radku", "shoda", "doporuceni"])
    w.writerows(vysledek)
print(f"shoda startovního modelu s TužkouOCR (bez doladění stačí od {a.hranice:g} %):")
for ruka, sn, n, shoda, dop in vysledek:
    print(f"  {ruka:8s} {shoda if shoda != '' else '–':>5} %  ({n} řádků ze snímků {sn}): {dop}")
