"""Přepsané řádky ruky do indexu: knihy/<archiv>/<kniha>/prepisy-radku.tsv, text každého řádku s jeho polohou na
snímku. Z nich jde model kdykoli doladit znovu (i jiný, lepší startovní model): snímek se stáhne z archivu a řádek
vyřízne podle polohy. Výřezy samotné do indexu nepatří.

    python prepisy.py <pracovní složka knihy> <ruka> <archiv/kniha> --prepsal <kdo>

Bere řádky z ruce/<ruka>/prepis.tsv kromě vyřazených, prázdných a nezkontrolovaných návrhů („návrh: …“); polohy
z radky/*/radky.json. Řádek, který už v souboru je (stejný snímek, poloha a text), se znovu nepřidá. ocr.py dokonci
to volá samo, i když doladěný model nevede: přepsané řádky mají cenu i tak.
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252
sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import INDEX, soubory_snimku  # noqa: E402

SOUBOR = "prepisy-radku.tsv"
HLAVICKA = ["snimek", "soubor", "strana", "x", "y", "sirka", "vyska", "sirka_obrazku", "vyska_obrazku", "text",
            "jistota", "ucel", "ruka", "prepsal", "poznamka"]


def klic(r):
    return str(r[0]), r[2], str(r[3]), str(r[4]), r[9]


def zapis(kniha, radky):
    """Připíše řádky (seznamy podle HLAVICKA) do prepisy-radku.tsv knihy; vrací (přidáno, už tam bylo)."""
    p = INDEX / "knihy" / kniha / SOUBOR
    stare = set()
    if p.exists():
        with open(p, encoding="utf-8", newline="") as f:
            stare = {klic(r) for r in list(csv.reader(f, delimiter="\t"))[1:] if len(r) >= 10}
    nove = [r for r in radky if klic(r) not in stare]
    if nove:
        novy = not p.exists()
        with open(p, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
            if novy:
                w.writerow(HLAVICKA)
            w.writerows(nove)
    return len(nove), len(radky) - len(nove)


def z_prace(prace, ruka, kniha, prepsal):
    """Řádky pro prepisy-radku.tsv z pracovní složky knihy (formát tools/ocr)."""
    prace = Path(prace)
    radky, rozmery = {}, {}
    for f in (prace / "radky").glob("*/radky.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for r in d["radky"]:
            radky[r["id"]] = r
            rozmery[r["snimek"]] = (d["w"], d["h"])
    soubory = soubory_snimku(kniha)
    prepis = prace / "ruce" / ruka / "prepis.tsv"
    vysl = []
    for r in csv.DictReader(open(prepis, encoding="utf-8"), delimiter="\t"):
        text = (r.get("text") or "").strip()
        pozn = (r.get("poznamka") or "").strip()
        if not text or (r.get("vyradit") or "").strip().lower() in ("ano", "1", "x") or pozn.startswith("návrh:"):
            continue
        g = radky.get(r["radek"])
        if g is None:
            sys.exit(f"řádek {r['radek']} z {prepis} není v radky/*/radky.json; rozložení stran se od přepisu změnilo")
        w, h = rozmery[g["snimek"]]
        vysl.append([g["snimek"], soubory[g["snimek"]], g["strana"], g["x0"], g["top"], g["x1"] - g["x0"],
                     g["bottom"] - g["top"], w, h, " ".join(text.split()), (r.get("jistota") or "").strip(), r["ucel"],
                     ruka, prepsal, " ".join(pozn.split())])
    return vysl


def s_datem(prepsal, prepis):
    # datum přepisu, ne zápisu do indexu: soubor prepis.tsv se po přepisu už nemění
    if any(c.isdigit() and len(c) == 10 and c[4] == "-" for c in prepsal.split()):
        return prepsal
    return f"{prepsal} {date.fromtimestamp(Path(prepis).stat().st_mtime).isoformat()}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("prace")
    ap.add_argument("ruka")
    ap.add_argument("kniha")
    ap.add_argument("--prepsal", required=True, help="kdo řádky přepsal, jako cetl v precteno.tsv")
    a = ap.parse_args()
    prepis = Path(a.prace) / "ruce" / a.ruka / "prepis.tsv"
    pridano, bylo = zapis(a.kniha, z_prace(a.prace, a.ruka, a.kniha, s_datem(a.prepsal, prepis)))
    print(f"{SOUBOR}: přidáno {pridano} přepsaných řádků ruky {a.ruka}" + (f", {bylo} už tam bylo" if bylo else ""))
