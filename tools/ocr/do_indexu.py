"""Zapíše čtení úseků jedné ruky do indexu jako další strojové čtení knihy: ocr-<název>.tsv, stranky-<název>.tsv
a položku v kniha.yaml. Bere jen řádky v úsecích dané ruky (useky.tsv).

    python do_indexu.py <pracovní složka knihy> <ruka> <archiv/kniha> <název čtení> --prepsal <kdo> \
        --start <startovní model> --kraken <verze> --tuzka <verze>
    python do_indexu.py … --bez-treninku     čtení startovním modelem; do kniha.yaml jde shoda se TužkouOCR
"""
import argparse
import csv
import hashlib
import json
import sys
from datetime import date
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import INDEX, soubory_snimku  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("prace")
ap.add_argument("ruka")
ap.add_argument("kniha")
ap.add_argument("nazev", help="název čtení, např. pp6-1314-r1685; soubor bude ocr-<název>.tsv")
ap.add_argument("--prepsal", help="kdo přepsal řádky tréninku, např. claude-opus-5-5/xhigh")
ap.add_argument("--bez-treninku", action="store_true", help="čtení startovním modelem bez doladění")
ap.add_argument("--start", required=True, help="startovní model, ze kterého se ladilo")
ap.add_argument("--kraken", required=True)
ap.add_argument("--tuzka", required=True)
ap.add_argument("--epochy", type=int, default=20)
a = ap.parse_args()
prace = Path(a.prace)
ruka = prace / "ruce" / a.ruka
kniha = INDEX / "knihy" / a.kniha

radky, snimky = {}, {}
for f in sorted((prace / "radky").glob("*/radky.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    snimky[d["radky"][0]["snimek"] if d["radky"] else None] = d
    for r in d["radky"]:
        radky[r["id"]] = r
useky = [u for u in csv.DictReader(open(prace / "useky.tsv", encoding="utf-8"), delimiter="\t") if u["ruka"] == a.ruka]


def misto(r):
    return r["snimek"], r["strana"], r["y"]


meze = [(misto(radky[u["od"]]), misto(radky[u["do"]])) for u in useky]
soubory = soubory_snimku(a.kniha)
ocr, stranky = [], []
for sn in sorted(s for s in snimky if s is not None):
    d = snimky[sn]
    n = 0
    for strana in ("L", "R"):
        cislo = 0
        for r in sorted((r for r in d["radky"] if r["strana"] == strana), key=lambda r: (r["y"], r["x0"])):
            if not any(od <= misto(r) <= do for od, do in meze):
                continue
            f = prace / "radky" / f"{sn:04d}" / f"{r['id']}.{a.ruka}.txt"
            text = f.read_text(encoding="utf-8").strip() if f.exists() else ""
            if not text:
                continue
            cislo += 1
            n += 1
            ocr.append([sn, soubory[sn], strana, cislo, r["x0"], r["top"], r["x1"] - r["x0"], r["bottom"] - r["top"],
                        "", text.replace("\t", " ")])
    if n:
        stranky.append([sn, soubory[sn], d["w"], d["h"], n])
if not ocr:
    sys.exit("v úsecích ruky není žádný přečtený řádek; nejdřív ocr.py dokonci")


def zapis(cesta, hlavicka, radky_tsv):
    with open(cesta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\r\n", quoting=csv.QUOTE_NONE, escapechar="\\")
        w.writerow(hlavicka)
        w.writerows(radky_tsv)


zapis(kniha / f"ocr-{a.nazev}.tsv", ["snimek", "soubor", "strana", "radek", "x", "y", "sirka", "vyska", "jistota",
                                       "text"], ocr)
zapis(kniha / f"stranky-{a.nazev}.tsv", ["snimek", "soubor", "sirka_obrazku", "vyska_obrazku", "radku"], stranky)


def otisk(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


def rozsahy(cisla):
    cisla, casti, i = sorted(set(cisla)), [], 0
    while i < len(cisla):
        j = i
        while j + 1 < len(cisla) and cisla[j + 1] == cisla[j] + 1:
            j += 1
        casti.append(f"{cisla[i]}–{cisla[j]}" if j > i else str(cisla[i]))
        i = j + 1
    return ", ".join(casti)


def cislo(x):
    return str(x).replace(".", ",")


useky_txt = "; ".join(f"{u['od'][:4].lstrip('0')}{u['od'][4]} – {u['do'][:4].lstrip('0')}{u['do'][4]}" for u in useky)
if a.bez_treninku:
    shoda = {}
    if (prace / "shoda.tsv").exists():
        shoda = {r["ruka"]: r for r in csv.DictReader(open(prace / "shoda.tsv", encoding="utf-8"), delimiter="\t")}
    s = shoda.get(a.ruka)
    presnost = json.loads((ruka / "presnost.json").read_text(encoding="utf-8")) if (ruka / "presnost.json").exists() \
        else None
    popis = ["startovní model bez doladění"]
    if s and s["shoda"]:
        popis.append(f"shoda se čtením TužkaOCR na {s['radku']} řádcích ruky {cislo(s['shoda'])} %")
    if presnost and "start" in presnost["presnost"]:
        popis.append(f"na {presnost['radku']} kontrolních řádcích přesnost znaků {cislo(presnost['presnost']['start'])} %")
    model_txt = (f'{a.nazev}: PP-OCRv6 small (Zenodo 10.5281/zenodo.21788405, Apache-2.0) bez doladění; soubor modelu '
                 f'sha256 {otisk(a.start)}')
else:
    if not a.prepsal:
        sys.exit("chybí --prepsal")
    prepis = list(csv.DictReader(open(ruka / "prepis.tsv", encoding="utf-8"), delimiter="\t"))
    tren = [r for r in prepis if r["ucel"] == "trenink" and r["text"].strip() and r.get("vyradit", "") != "ano"]
    strany_tren = sorted({(int(r["radek"][:4]), r["radek"][4]) for r in tren})
    presnost = json.loads((ruka / "presnost.json").read_text(encoding="utf-8"))
    popis = [f"doladěno na {len(tren)} řádcích (strany " + ", ".join(f"{s}{st}" for s, st in strany_tren)
             + f"; přepis {a.prepsal}) od modelu sha256 {otisk(a.start)}, {a.epochy} epoch",
             f"na {presnost['radku']} kontrolních řádcích přesnost znaků {cislo(presnost['presnost']['model'])} %"]
    model_txt = (f'{a.nazev}: PP-OCRv6 small (Zenodo 10.5281/zenodo.21788405, Apache-2.0) doladěný na jedné ruce této '
                 f'knihy; soubor modelu sha256 {otisk(ruka / "model.safetensors")}')
polozka = [
    f'- soubor: "ocr-{a.nazev}.tsv"',
    f'  nastroj: "kraken {a.kraken} spuštěný lokálně na procesoru; řádky z rozložení TužkaOCR {a.tuzka}"',
    f'  model: "{model_txt}"',
    f'  nastaveni: "{"; ".join(popis + ["úsek ruky určený podle stylu písma"])}"',
    f'  datum: "{date.today().isoformat()}"',
    f'  snimky: "{rozsahy(r[0] for r in stranky)}"',
    f'  stranek: {len(stranky)}',
    f'  radku: {len(ocr)}',
    f'  poznamka: "jen úseky jedné ruky ({useky_txt}); souřadnice v pixelech obrázku (viz stranky-{a.nazev}.tsv), '
    f'rámeček z účaří a výšky řádku; jistotu znaků nástroj neukládá; text je strojový, nekontrolovaný"',
]
yml = kniha / "kniha.yaml"
obsah = yml.read_text(encoding="utf-8")
if f'soubor: "ocr-{a.nazev}.tsv"' in obsah:
    print(f"kniha.yaml už položku ocr-{a.nazev}.tsv má; nechávám ji, soubory čtení jsou přepsané")
else:
    import re
    konec = "\r\n" if "\r\n" in obsah else "\n"
    if not obsah.endswith(("\n", "\r\n")):
        obsah += konec
    klice = re.findall(r"^([a-z_]+):", obsah, re.M)
    if "ocr" not in klice:
        obsah += "ocr:" + konec
    elif klice[-1] != "ocr":
        sys.exit("v kniha.yaml není ocr posledním klíčem; položku čtení vložte ručně:\n" + "\n".join(polozka))
    yml.write_text(obsah + konec.join(polozka) + konec, encoding="utf-8", newline="")
print(f"zapsáno ocr-{a.nazev}.tsv: {len(ocr)} řádků na {len(stranky)} snímcích; položka v kniha.yaml")
