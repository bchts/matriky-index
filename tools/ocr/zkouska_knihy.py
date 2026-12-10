"""Zkouška celého postupu na umělé knize bez archivu (pro CI na Linuxu, macOS a Windows): vykreslí dvojstrany
s textem, spustí ocr.py priprav, vyplní přepis řádků známým textem, spustí ocr.py dokonci a ověří, že vzniklo čtení
v indexu. Kniha testy/ocr-ci se v indexu vytvoří jen dočasně a na konci se smaže.

    python tools/ocr/zkouska_knihy.py [--epochy 1] [--nechat]

Potřebuje hotové prostředí (install.ps1 / install.sh) a startovní model; pracovní kořen bere z OCR_PRACE.
"""
import argparse
import csv
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252
sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import INDEX, OCR  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--epochy", type=int, default=1)
ap.add_argument("--snimku", type=int, default=6)
ap.add_argument("--nechat", action="store_true", help="nemazat zkušební knihu v indexu")
a = ap.parse_args()

KNIHA = "testy/ocr-ci"
SLOVA = ("Pokrztien gest Jan Syn Waczlawa Matiege Dorothy Manzelky geho Kmotr Katerzyna Hegny Welkych Hycziczych "
         "ditie Anna Marye Pawel Girzik Lidmila zewsy Kmotrowe Martin Mandalena Wogtiech Thomass Kotyss pozustaly "
         "Nebosstjka dczera Sauseda miesta Horazdowic Leta Panie Oddanj Zenich Niewesta w przitomnosti").split()

koren = Path(os.environ.get("OCR_PRACE") or Path.home() / "matriky-ocr")
prace = koren / KNIHA
kniha_dir = INDEX / "knihy" / KNIHA
if prace.exists():
    shutil.rmtree(prace)
if kniha_dir.exists():
    shutil.rmtree(kniha_dir)
kniha_dir.mkdir(parents=True)
(kniha_dir / "kniha.yaml").write_text(
    'archiv: "testy"\nkniha: "ocr-ci"\nnazev: "Zkouška tools/ocr na vykreslené knize"\nroky: "1700–1710"\n'
    'import:\n  prefix: "ocr-ci"\n',
    encoding="utf-8")

# vykreslené dvojstrany: na každé straně 18 řádků po 5–7 slovech
rnd = random.Random(1)
font = ImageFont.load_default(size=46)
skeny = prace / "skeny"
skeny.mkdir(parents=True)
pravda = []
for sn in range(1, a.snimku + 1):
    im = Image.new("L", (2400, 1800), 235)
    d = ImageDraw.Draw(im)
    for strana, x0 in (("L", 90), ("R", 1290)):
        for i in range(18):
            text = " ".join(rnd.choice(SLOVA) for _ in range(rnd.randint(4, 6)))
            y = 120 + i * 88
            d.text((x0, y), text, fill=20, font=font)
            pravda.append({"snimek": sn, "strana": strana, "y": y + 40, "text": text})
    im.save(skeny / f"{sn:04d}.jpg", quality=90)
(prace / "pravda.json").write_text(json.dumps(pravda, ensure_ascii=False), encoding="utf-8")
env = dict(os.environ, PYTHONUTF8="1", OCR_PRACE=str(koren))


def ocr(*args):
    print("» ocr.py", *args, flush=True)
    r = subprocess.run([sys.executable, str(OCR / "ocr.py"), *map(str, args)], env=env)
    if r.returncode:
        sys.exit(f"ocr.py {args[0]} skončil chybou {r.returncode}")


try:
    ocr("priprav", KNIHA, "--bez-stazeni", "--min-radku", "40")
    ruce = sorted(p.name for p in (prace / "ruce").iterdir() if (p / "prepis.tsv").exists())
    if not ruce:
        sys.exit("priprav nenavrhl žádnou ruku k doladění")
    ruka = ruce[0]
    radky = {}
    for f in (prace / "radky").glob("*/radky.json"):
        for r in json.loads(f.read_text(encoding="utf-8"))["radky"]:
            radky[r["id"]] = r
    prepis = prace / "ruce" / ruka / "prepis.tsv"
    rows = list(csv.DictReader(open(prepis, encoding="utf-8"), delimiter="\t"))
    vyplneno = 0
    for row in rows:
        r = radky[row["radek"]]
        kandidati = [p for p in pravda if p["snimek"] == r["snimek"] and p["strana"] == r["strana"]]
        p = min(kandidati, key=lambda p: abs(p["y"] - r["y"]))
        if abs(p["y"] - r["y"]) < 40:
            row["text"], row["jistota"] = p["text"], "jistá"
            vyplneno += 1
    with open(prepis, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"přepis ruky {ruka}: vyplněno {vyplneno} z {len(rows)} řádků", flush=True)
    ocr("dokonci", KNIHA, ruka, "--prepsal", "zkouska CI", "--epochy", a.epochy, "--presto", "--procesu", "1")
    vysledek = list(kniha_dir.glob("ocr-pp6-*.tsv"))
    if not vysledek:
        sys.exit("dokonci nezapsal čtení do indexu")
    pocet = sum(1 for _ in open(vysledek[0], encoding="utf-8")) - 1
    presnost = json.loads((prace / "ruce" / ruka / "presnost.json").read_text(encoding="utf-8"))
    if not (prace / "shoda.tsv").exists():
        sys.exit("priprav nezapsal shoda.tsv")
    ocr("dokonci", KNIHA, ruka, "--bez-treninku", "--procesu", "1")
    start = list(kniha_dir.glob("ocr-pp6start-*.tsv"))
    if not start:
        sys.exit("dokonci --bez-treninku nezapsal čtení startovním modelem")
    print(f"OK: {vysledek[0].name} má {pocet} řádků; přesnost na kontrolních řádcích {presnost['presnost']}; "
          f"čtení startovním modelem {start[0].name}")
finally:
    if not a.nechat:
        shutil.rmtree(kniha_dir, ignore_errors=True)
