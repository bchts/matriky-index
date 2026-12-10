"""Kroky s krakenem: doladění modelu PP-OCRv6 na přepsaných řádcích ruky a čtení řádků modelem. Běží v prostředí
s krakenem.

    python kraken_krok.py trenuj <složka ruky> <startovní model .safetensors> [--epochy 20]
    python kraken_krok.py cti <model .safetensors> <přípona> <složka řádků>... [--procesu 2]

trenuj vezme z <složka ruky>/prepis.tsv řádky s účelem trenink (bez vyřazených a prázdných), doladí model do
<složka ruky>/model/ a nejlepší epochu uloží jako <složka ruky>/model.safetensors; mezistavy .ckpt převede na
ep<epocha>-<přesnost>.safetensors a smaže. Trénink PP-OCRv6 v krakenu překládá síť (torch.compile), proto potřebuje
překladač C++: na Windows Visual Studio Build Tools (vcvars64.bat se najde přes vswhere), jinde gcc nebo clang.
cti zapíše ke každému <id>.png soubor <id>.<přípona>.txt.
"""
import argparse
import csv
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

PARAMETRY = ["--resize", "union", "-f", "path", "-p", "0.85", "--augment", "-B", "4", "--max-width", "2048",
             "-r", "1e-4", "--warmup", "20", "-q", "fixed"]


def vcvars():
    """Cesta k vcvars64.bat z Visual Studio Build Tools, nebo None."""
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / \
        "Microsoft Visual Studio/Installer/vswhere.exe"
    if vswhere.exists():
        r = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                           capture_output=True, text=True)
        cesta = Path(r.stdout.strip()) / "VC/Auxiliary/Build/vcvars64.bat"
        if r.stdout.strip() and cesta.exists():
            return cesta
    for rok in ("2022", "2019"):
        for edice in ("BuildTools", "Community", "Professional", "Enterprise"):
            p = Path(rf"C:\Program Files (x86)\Microsoft Visual Studio\{rok}\{edice}\VC\Auxiliary\Build\vcvars64.bat")
            if p.exists():
                return p
            p = Path(rf"C:\Program Files\Microsoft Visual Studio\{rok}\{edice}\VC\Auxiliary\Build\vcvars64.bat")
            if p.exists():
                return p
    return None


def prekladac_ok():
    if platform.system() == "Windows":
        return vcvars() is not None
    return any(shutil.which(c) for c in ("cc", "gcc", "clang"))


def priprav_sadu(ruka):
    """Z prepis.tsv vytvoří složky trenink/ a kontrola/ s PNG a .gt.txt; vrátí seznam tréninkových PNG."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    prace = ruka.parents[1]
    tren, nezkontrolovane = [], 0
    for ucel in ("trenink", "kontrola"):
        d = ruka / ucel
        if d.exists():
            shutil.rmtree(d)
        d.mkdir()
    for r in csv.DictReader(open(ruka / "prepis.tsv", encoding="utf-8"), delimiter="\t"):
        text = (r.get("text") or "").strip()
        if not text or (r.get("vyradit") or "").strip().lower() in ("ano", "1", "x"):
            continue
        # předvyplněný návrh ze zápisu v indexu (archy.py --precteno) platí, až když ho kontrola potvrdí
        if (r.get("poznamka") or "").startswith("návrh:"):
            nezkontrolovane += 1
            continue
        rid = r["radek"]
        png = prace / "radky" / rid[:4] / f"{rid}.png"
        d = ruka / r["ucel"]
        shutil.copy(png, d / png.name)
        (d / f"{rid}.gt.txt").write_text(text, encoding="utf-8")
        if r["ucel"] == "trenink":
            tren.append(f"{r['ucel']}/{png.name}")
    if nezkontrolovane:
        print(f"vynecháno {nezkontrolovane} nezkontrolovaných návrhů ze zápisů v indexu (poznámka „návrh: …“)")
    return tren


def trenuj(a):
    ruka = Path(a.ruka).resolve()
    tren = priprav_sadu(ruka)
    if len(tren) < 20:
        sys.exit(f"přepsaných tréninkových řádků je jen {len(tren)}; potřeba je aspoň 20, lépe 50")
    if not prekladac_ok():
        sys.exit("chybí překladač C++ (Windows: Visual Studio Build Tools s C++; macOS: xcode-select --install; "
                 "Linux: build-essential)")
    vystup = ruka / "model"
    vystup.mkdir(exist_ok=True)
    seznam = ruka / "trenink.txt"
    seznam.write_text("\n".join(tren) + "\n", encoding="utf-8")
    cmd = [sys.executable, "-c", "import sys; from kraken.ketos import cli; cli()", "train", "-i",
           str(Path(a.model).resolve()), *PARAMETRY, "-N", str(a.epochy), "-o", str(vystup), "-t", str(seznam)]
    env = dict(os.environ, PYTHONUTF8="1", COLUMNS="160")
    if platform.system() == "Windows":
        bat = ruka / "trenink.cmd"
        bat.write_text(f'@echo off\r\ncall "{vcvars()}" >nul\r\nif errorlevel 1 exit /b 1\r\n'
                       + subprocess.list2cmdline(cmd) + "\r\n", encoding="utf-8")
        cmd = ["cmd", "/c", str(bat)]
    print(f"trénink: {len(tren)} řádků, {a.epochy} epoch, výstup {vystup}", flush=True)
    zacatek = time.time()
    with open(ruka / "trenink.log", "w", encoding="utf-8") as log:
        r = subprocess.run(cmd, cwd=ruka, env=env, stdout=log, stderr=subprocess.STDOUT)
    if r.returncode:
        # na slabém počítači trvá trénink hodiny; pád v poslední epoše nemá zahodit mezistavy, které už jsou uložené
        mezistavy = [c for c in vystup.glob("checkpoint_*-*.ckpt") if c.stat().st_mtime >= zacatek]
        if not mezistavy:
            sys.exit(f"trénink skončil chybou {r.returncode}, podrobnosti v {ruka / 'trenink.log'}")
        nej = max(mezistavy, key=lambda c: float(c.stem.rsplit("-", 1)[1]))
        best = nej.with_name(f"best_{nej.stem.rsplit('-', 1)[1]}.safetensors")
        subprocess.run([sys.executable, "-c", "import sys; from kraken.ketos import cli; cli()", "convert", "-o",
                        str(best), str(nej)], env=env, capture_output=True)
        if not best.exists():
            sys.exit(f"trénink skončil chybou {r.returncode} a mezistav {nej.name} nejde převést, podrobnosti v "
                     f"{ruka / 'trenink.log'}")
        print(f"trénink skončil chybou {r.returncode} (podrobnosti v {ruka / 'trenink.log'}); použit nejlepší uložený "
              f"mezistav {nej.name}", flush=True)
    nejlepsi = sorted(vystup.glob("best_*.safetensors"), key=lambda p: p.stat().st_mtime)
    if not nejlepsi:
        sys.exit(f"trénink nevytvořil model, podrobnosti v {ruka / 'trenink.log'}")
    shutil.copy(nejlepsi[-1], ruka / "model.safetensors")
    for c in sorted(vystup.glob("checkpoint_*.ckpt")):
        ep = c.with_name(c.name.replace("checkpoint_", "ep").replace(".ckpt", ".safetensors"))
        r = subprocess.run([sys.executable, "-c", "import sys; from kraken.ketos import cli; cli()", "convert", "-o",
                            str(ep), str(c)], env=env, capture_output=True)
        if r.returncode == 0 and ep.exists() and ep.stat().st_size > 0:
            c.unlink()
    print(f"model: {ruka / 'model.safetensors'} (nejlepší epocha {nejlepsi[-1].stem})", flush=True)


def cti_slozky(model_path, pripona, slozky):
    from PIL import Image
    from kraken.configs import RecognitionInferenceConfig
    from kraken.containers import BBoxLine, Segmentation
    from kraken.tasks import RecognitionTaskModel
    model = RecognitionTaskModel.load_model(model_path)
    config = RecognitionInferenceConfig(num_workers=0, num_line_workers=0)
    for d in slozky:
        for png in sorted(Path(d).glob("*.png")):
            im = Image.open(png)
            seg = Segmentation(type="bbox", imagename=str(png), text_direction="horizontal-lr", script_detection=False,
                               lines=[BBoxLine(id="l", bbox=(0, 0, im.width, im.height))])
            rec = next(iter(model.predict(im, seg, config)))
            png.with_name(png.stem + f".{pripona}.txt").write_text(rec.prediction, encoding="utf-8")


def cti(a):
    slozky = [str(Path(s)) for s in a.slozky]
    if a.procesu <= 1 or len(slozky) < 2:
        cti_slozky(a.model, a.pripona, slozky)
        return
    jader = os.cpu_count() or 4
    env = dict(os.environ, PYTHONUTF8="1", OMP_NUM_THREADS=str(max(1, jader // a.procesu)))
    procesy = []
    for i in range(a.procesu):
        cast = slozky[i::a.procesu]
        if cast:
            procesy.append(subprocess.Popen([sys.executable, __file__, "cti", a.model, a.pripona, *cast,
                                             "--procesu", "1"], env=env))
    if any(p.wait() for p in procesy):
        sys.exit("čtení řádků skončilo chybou")


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="prikaz", required=True)
p = sub.add_parser("trenuj")
p.add_argument("ruka")
p.add_argument("model")
p.add_argument("--epochy", type=int, default=20)
p.set_defaults(fn=trenuj)
p = sub.add_parser("cti")
p.add_argument("model")
p.add_argument("pripona")
p.add_argument("slozky", nargs="+")
p.add_argument("--procesu", type=int, default=2)
p.set_defaults(fn=cti)
p = sub.add_parser("prekladac")
p.set_defaults(fn=lambda a: print("ok" if prekladac_ok() else "chybí"))
a = ap.parse_args()
a.fn(a)
