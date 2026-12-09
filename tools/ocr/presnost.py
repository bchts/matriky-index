"""Přesnost znaků doladěného modelu na kontrolních řádcích ruky proti startovnímu modelu, TužceOCR a strojovým
čtením v indexu (ocr-*.tsv, přiřazeným podle souřadnic). Zapíše presnost.json a řekne, jestli model vede.

    python presnost.py <pracovní složka knihy> <ruka> [--index <knihy/archiv/kniha>]
"""
import argparse
import csv
import json
import sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import lev, lev_usek  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("prace")
ap.add_argument("ruka")
ap.add_argument("--index", help="složka knihy v indexu, pro porovnání s jejími strojovými čteními")
a = ap.parse_args()
prace = Path(a.prace)
ruka = prace / "ruce" / a.ruka

radky, snimky = {}, {}
for f in sorted((prace / "radky").glob("*/radky.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    for r in d["radky"]:
        radky[r["id"]] = r
        snimky[r["snimek"]] = (d["w"], d["h"])

cizi = {}
if a.index:
    kniha = Path(a.index)
    for ocr in sorted(kniha.glob("ocr-*.tsv")):
        jmeno = ocr.stem.removeprefix("ocr-")
        if jmeno.startswith("pp6-"):
            continue
        st = kniha / ("stranky.tsv" if jmeno == "pero" else f"stranky-{jmeno}.tsv")
        sirky = {}
        if st.exists():
            sirky = {int(r["snimek"]): int(r["sirka_obrazku"]) for r in csv.DictReader(open(st, encoding="utf-8"),
                                                                                         delimiter="\t")}
        po_snimcich = {}
        for r in csv.DictReader(open(ocr, encoding="utf-8"), delimiter="\t"):
            po_snimcich.setdefault(int(r["snimek"]), []).append(r)
        cizi[jmeno] = (po_snimcich, sirky)


def cizi_text(jmeno, r):
    po_snimcich, sirky = cizi[jmeno]
    radky_ocr = po_snimcich.get(r["snimek"])
    if not radky_ocr:
        return None
    k = snimky[r["snimek"]][0] / sirky.get(r["snimek"], snimky[r["snimek"]][0])
    shoda = []
    for o in radky_ocr:
        x, y, w, h = (int(o[c]) * k for c in ("x", "y", "sirka", "vyska"))
        if y - 15 <= r["y"] <= y + h + 15 and min(r["x1"], x + w) - max(r["x0"], x) > 0.3 * (r["x1"] - r["x0"]):
            shoda.append((x, o["text"]))
    return " ".join(t for _, t in sorted(shoda)) if shoda else None


cteni = ["model", "start", "tz"] + sorted(cizi)
chyby = dict.fromkeys(cteni, 0)
znaku = dict.fromkeys(cteni, 0)
radku = 0
for gt in sorted((ruka / "kontrola").glob("*.gt.txt")):
    rid = gt.name[:-len(".gt.txt")]
    ref = gt.read_text(encoding="utf-8").strip()
    r = radky[rid]
    texty = {
        "model": (ruka / "kontrola" / f"{rid}.model.txt"),
        "start": (ruka / "kontrola" / f"{rid}.start.txt"),
        "tz": prace / "radky" / f"{r['snimek']:04d}" / f"{rid}.tz.txt",
    }
    radku += 1
    for c in cteni:
        if c in texty:
            if not texty[c].exists():
                continue
            chyby[c] += lev(ref, texty[c].read_text(encoding="utf-8").strip())
        else:
            t = cizi_text(c, r)
            if t is None:
                continue
            chyby[c] += lev_usek(ref, t)
        znaku[c] += len(ref)

vysledek = {c: round(100 * (1 - chyby[c] / znaku[c]), 1) for c in cteni if znaku[c]}
ostatni = [v for c, v in vysledek.items() if c != "model"]
vede = bool(ostatni) and "model" in vysledek and vysledek["model"] > max(ostatni)
(ruka / "presnost.json").write_text(json.dumps({"radku": radku, "presnost": vysledek, "vede": vede},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
popis = {"model": "doladěný model", "start": "startovní model", "tz": "TužkaOCR"}
print(f"kontrolních řádků {radku}; přesnost znaků:")
for c, v in sorted(vysledek.items(), key=lambda x: -x[1]):
    print(f"  {popis.get(c, c):20s} {v:5.1f} %")
print("doladěný model vede, nasadí se" if vede else "doladěný model nevede: čtení ruky se do indexu nedá")
sys.exit(0 if vede else 3)
