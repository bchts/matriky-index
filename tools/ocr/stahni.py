"""Stáhne skeny knihy z archivu do pracovní složky, pojmenované podle snímku (<snímek>.jpg nebo <snímek>-x.jpg).
Hotové soubory přeskočí. Všechny dotazy jdou přes tools/scan/slusne.py (sdílený limit vůči archivům).

    python stahni.py <archiv/kniha> <složka skenů> [--snimky 1-50,60] [--sirka 2400] [--kod KÓD --sign SIGN]

Umí Porta fontium (tools/scan/pfl.py), VČA (zip knihy po částech), Acta Publica MZA (tools/scan/mza.py, kniha =
id z adresy matrika/detail/<id>) a eBadatelnu SOA Praha (tools/scan/ebget.py, kniha = matrikaId; počet snímků je
třeba zadat v --snimky). Jiné archivy: skeny stáhněte podle pravidel archivu ručně do složky skenů, pojmenované
číslem snímku (0001.jpg, 0002.jpg …).
"""
import argparse
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import INDEX, kniha_yaml  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("kniha")
ap.add_argument("skeny")
ap.add_argument("--snimky", help="rozsah snímků, např. 1-50,60; bez něj celá kniha")
ap.add_argument("--sirka", type=int, default=2400)
ap.add_argument("--kod", help="VČA: kód zipu knihy (CZ_215000010_00190_<kód>_…); bez něj z API ARON podle url v kniha.yaml")
ap.add_argument("--sign", help="VČA: signatura v názvu zipu (1314, 120-1, M06-1593); bez ní z API ARON")
ap.add_argument("--ze-stazenych", nargs="?", const=str(Path.home() / "Downloads"), metavar="SLOŽKA",
                help="převzít snímky stažené v prohlížeči (tools/ocr/prohlizec.js): <archiv>-<kniha>_<snímek>.jpg "
                     "ze složky stažených souborů")
a = ap.parse_args()
archiv = a.kniha.split("/")[0]
yml = kniha_yaml(a.kniha)
out = Path(a.skeny)
out.mkdir(parents=True, exist_ok=True)

if a.ze_stazenych:
    vzor = re.compile(rf"^{re.escape(archiv)}-{re.escape(Path(a.kniha).name)}_(\d{{4}})(?: \(\d+\))?\.jpg$")
    presunuto = 0
    for f in sorted(Path(a.ze_stazenych).iterdir()):
        m = vzor.match(f.name)
        if m and not (out / f"{m.group(1)}.jpg").exists():
            f.replace(out / f"{m.group(1)}.jpg")
            presunuto += 1
    cisla = sorted(int(p.stem[:4]) for p in out.glob("[0-9][0-9][0-9][0-9]*.jpg"))
    chybi = sorted(set(range(cisla[0], cisla[-1] + 1)) - set(cisla)) if cisla else []
    print(f"převzato {presunuto} snímků; ve složce {len(cisla)}" + (f", chybí {chybi[:20]}" if chybi else ""))
    sys.exit(0)

PROHLIZEC = ("Archiv skriptu snímky nevydal. Otevřete knihu v Chromu (ověření robotů projde jen člověk nebo sám "
             "prohlížeč), vložte do karty tools/ocr/prohlizec.js a spusťte stahování tam; pak "
             f"'stahni.py {a.kniha} {out} --ze-stazenych'.")


def rozsah(spec, nejvic):
    if not spec:
        return list(range(1, nejvic + 1))
    vysl = []
    for cast in spec.split(","):
        od, _, do = cast.partition("-")
        vysl += range(int(od), int(do or od) + 1)
    return [k for k in vysl if 1 <= k <= nejvic]


if archiv == "portafontium":
    url = yml.get("url") or f"https://www.portafontium.eu/register/soap-pn/{Path(a.kniha).name}"
    snimky_tsv = INDEX / "knihy" / a.kniha / "snimky.tsv"
    nejvic = sum(1 for _ in open(snimky_tsv, encoding="utf-8")) - 1 if snimky_tsv.exists() else 9999
    cisla = rozsah(a.snimky, nejvic)
    useky, i = [], 0
    while i < len(cisla):
        j = i
        while j + 1 < len(cisla) and cisla[j + 1] == cisla[j] + 1:
            j += 1
        useky.append(f"{cisla[i]}-{cisla[j]}")
        i = j + 1
    r = subprocess.run([sys.executable, "-I", str(INDEX / "tools/scan/pfl.py"), url, str(out), str(a.sirka), *useky])
    sys.exit(r.returncode)


def aron_kod_sign(url):
    """Kód a signatura zipu knihy VČA z názvu souboru snímku v API ARON (jeden dotaz); signatura v názvu knihy
    se od té v zipu liší (M-6 1593 je M06-1593)."""
    m = re.search(r"/apu/([0-9a-f-]{36})", url or "")
    if not m:
        return None, None
    sys.path.insert(0, str(INDEX / "tools/scan"))
    import json
    import slusne
    try:
        data = json.load(slusne.urlopen(f"https://aron.vychodoceskearchivy.cz/api/aron/apu/{m[1]}", druh="stranka",
                                        timeout=60))
    except Exception as e:  # ARON občas vypadne; pak zbývá --kod a --sign
        print(f"API ARON neodpovědělo: {e}", flush=True)
        return None, None
    for do in data.get("digitalObjects") or []:
        for f in do.get("files") or []:
            m = re.match(r"CZ_215000010_00190_([A-Z0-9]{8})_\d+_sign-(.+)\.jpe?g$", f.get("name") or "", re.I)
            if m:
                return m[1], m[2]
    return None, None


if archiv == "vca":
    nazev = yml.get("nazev", "")
    kod = a.kod or (re.search(r"kód ([A-Z0-9]{8})", nazev) or [None, None])[1]
    sign = a.sign
    if not kod or not sign:
        aron_kod, aron_sign = aron_kod_sign(yml.get("url"))
        kod = kod or aron_kod
        sign = sign or aron_sign or (re.search(r"sign\.?:? ?([0-9][0-9A-Za-z-]*)", nazev) or [None, None])[1]
    if not kod or not sign:
        sys.exit("VČA: zadejte --kod a --sign (z názvu souboru snímku v ARON: CZ_215000010_00190_<kód>_…_sign-<sign>)")
    print(f"VČA: kód {kod}, signatura {sign}", flush=True)
    sys.path.insert(0, str(INDEX / "tools/scan"))
    from PIL import Image
    from rzip import RangeFile
    zurl = f"https://storage.vychodoceskearchivy.cz/matriky/{kod[0]}/CZ_215000010_00190_{kod}_sign-{sign}.zip"
    z = zipfile.ZipFile(io.BufferedReader(RangeFile(zurl), buffer_size=1 << 16))
    jmena = sorted(z.namelist())
    for k in rozsah(a.snimky, len(jmena)):
        p = out / f"{k:04d}.jpg"
        if p.exists():
            continue
        im = Image.open(io.BytesIO(z.read(jmena[k - 1]))).convert("L")
        if im.width > a.sirka:
            im = im.resize((a.sirka, round(im.height * a.sirka / im.width)), Image.LANCZOS)
        im.save(p, "JPEG", quality=85)
        print(p.name, flush=True)
    sys.exit(0)

if archiv == "mza":
    bid = Path(a.kniha).name
    sys.path.insert(0, str(INDEX / "tools/scan"))
    import mza
    try:
        pocet = len(mza.info(bid, quiet=True)["iiif"])
    except Exception:  # seznam obrázků je za ověřením ALTCHA
        sys.exit(PROHLIZEC + f" V kartě knihy: stahniMza(mzaSeznam(), {{predpona: 'mza-{bid}'}}).")
    spec = a.snimky or f"1-{pocet}"
    r = subprocess.run([sys.executable, "-I", str(INDEX / "tools/scan/mza.py"), "snimek", bid, spec, str(out),
                        str(a.sirka)])
    if r.returncode or not any(out.glob("*.jpg")):
        sys.exit(PROHLIZEC + f" V kartě knihy: stahniMza(mzaSeznam(), {{predpona: 'mza-{bid}'}}).")
    sys.exit(0)

if archiv == "soapraha":
    if not a.snimky:
        sys.exit("eBadatelna: zadejte --snimky 1-<počet snímků knihy> (počet je v prohlížeči knihy na portálu)")
    r = subprocess.run([sys.executable, "-I", str(INDEX / "tools/scan/ebget.py"), Path(a.kniha).name, "x", str(out),
                        *a.snimky.split(",")])
    for nahled in out.glob("*_s.jpg"):
        nahled.unlink()
    if r.returncode or not any(out.glob("*.jpg")):
        od, _, do = a.snimky.split(",")[0].partition("-")
        sys.exit(PROHLIZEC + f" V kartě knihy: stahniEbadatelna({Path(a.kniha).name}, {od}, {do or od}).")
    sys.exit(0)

sys.exit(f"archiv {archiv} skript nestahuje: skeny stáhněte podle pravidel archivu ručně do {out}, "
         "pojmenované číslem snímku (0001.jpg, 0002.jpg …), a spusťte příkaz znovu")
