"""Společné části čtení knihy doladěným modelem: pracovní složka knihy, stav, spouštění kroků a údaje z kniha.yaml."""
import contextlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

INDEX = Path(__file__).resolve().parents[2]
OCR = Path(__file__).resolve().parent
# Řádky užší než tolik pixelů (zbytky okrajů, čísla) se pro styl ani trénink nepoužívají.
MIN_SIRKA = 300


def prace(kniha, koren=None):
    """Pracovní složka knihy <archiv>/<kniha> mimo index: skeny, řádky, modely; v indexu z ní nic není."""
    koren = Path(koren or os.environ.get("OCR_PRACE") or Path.home() / "matriky-ocr")
    d = koren / kniha
    d.mkdir(parents=True, exist_ok=True)
    return d


def python_pro(cast):
    """Interpret pro TužkaOCR ('tuzka') nebo kraken ('kraken'); výchozí je tentýž Python, v němž běží ocr.py."""
    return os.environ.get(f"OCR_PYTHON_{cast.upper()}") or sys.executable


def spust(cast, skript, *args, env=None, wrap=None):
    """Spustí krok v prostředí dané části; skončí, když krok selže."""
    cmd = [python_pro(cast), str(OCR / skript), *map(str, args)]
    e = dict(os.environ, PYTHONUTF8="1", **(env or {}))
    if wrap:
        cmd = wrap(cmd)
    print("›", " ".join(Path(c).name if i < 2 else c for i, c in enumerate(cmd)), flush=True)
    r = subprocess.run(cmd, env=e)
    if r.returncode:
        sys.exit(f"krok {skript} skončil chybou {r.returncode}")


class Stav:
    """Stav práce na knize (stav.json): co je hotové, aby šlo přerušit a pokračovat."""

    def __init__(self, d):
        self.cesta = Path(d) / "stav.json"
        self.data = json.loads(self.cesta.read_text(encoding="utf-8")) if self.cesta.exists() else {}

    def __getitem__(self, k):
        return self.data.get(k)

    def __setitem__(self, k, v):
        self.data[k] = v
        self.cesta.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")


def kniha_yaml(kniha):
    import yaml
    p = INDEX / "knihy" / kniha / "kniha.yaml"
    if not p.exists():
        sys.exit(f"kniha {kniha} v indexu není (chybí {p.relative_to(INDEX)})")
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def soubory_snimku(kniha):
    """Název obrázku snímku, jak ho používají ocr-*.tsv indexu: ze snimky.tsv, jinak <prefix>_<snímek>."""
    p = INDEX / "knihy" / kniha / "snimky.tsv"
    if p.exists():
        import csv
        return {int(r["snimek"]): r["soubor"] for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")}
    prefix = ((kniha_yaml(kniha).get("import") or {}).get("prefix")) or Path(kniha).name
    return _Prefix(prefix)


class _Prefix(dict):
    def __init__(self, prefix):
        super().__init__()
        self.prefix = prefix

    def __missing__(self, sn):
        return f"{self.prefix}_{sn:04d}"


def cislo_snimku(stem):
    """Snímek z názvu staženého obrázku: poslední čtyřmístné číslo (0207, p1314_0207, 0270-o)."""
    m = re.search(r"(\d{4})(?:-[a-z]+)?$", stem)
    return int(m.group(1)) if m else None


def norm(s):
    """Slovo bez diakritiky a se sjednoceným starým pravopisem, pro hledání podobných tvarů."""
    s = s.replace("ſ", "s").replace("ß", "ss").lower()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = s.replace("w", "v").replace("y", "i").replace("j", "i").replace("cz", "c").replace("rz", "r")
    return re.sub(r"[^a-z]", "", s)


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def lev_usek(a, b):
    """Vzdálenost a od nejbližšího úseku b (cizí OCR dělí řádky jinak než my)."""
    prev = [0] * (len(b) + 1)
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return min(prev)


@contextlib.contextmanager
def bez_uspani(proc="trénink"):
    """Brání uspání počítače, dokud blok běží (Windows API, macOS caffeinate, Linux systemd-inhibit)."""
    pomocny = None
    system = platform.system()
    try:
        if system == "Windows":
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        elif system == "Darwin" and shutil.which("caffeinate"):
            pomocny = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        elif shutil.which("systemd-inhibit"):
            pomocny = subprocess.Popen(["systemd-inhibit", "--what=sleep:idle", f"--why={proc}", "sleep", "infinity"])
    except Exception as e:  # zabránit uspání je jen pohodlí, práce poběží i bez něj
        print(f"uspání nejde zakázat ({e}); počítač nesmí během kroku usnout", flush=True)
    try:
        yield
    finally:
        if system == "Windows":
            with contextlib.suppress(Exception):
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        if pomocny:
            pomocny.terminate()


DOLADENI = ["datum", "ruka", "useky", "trenink", "kontrola", "doladeny", "startovni", "tuzka", "jina_cteni", "naskok",
            "vysledek", "cteni", "start", "prepsal", "poznamka"]


def otisk(p):
    """Otisk souboru modelu (prvních 16 znaků sha256), jak ho uvádí kniha.yaml a doladeni.tsv."""
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


def volne_jmeno(kniha, nazev):
    """Jméno čtení, jehož ocr-<jméno>.tsv v gitu ještě není: čtení v indexu se nepřepisuje, nový model nebo nové
    doladění téže ruky dostane -2, -3 …; necommitnutý soubor z dřívějšího běhu se smí přepsat."""
    def v_gitu(jm):
        return subprocess.run(["git", "ls-files", "--error-unmatch", f"knihy/{kniha}/ocr-{jm}.tsv"], cwd=INDEX,
                              capture_output=True).returncode == 0
    jm, k = nazev, 2
    while v_gitu(jm):
        jm, k = f"{nazev}-{k}", k + 1
    return jm


def zapis_doladeni(kniha, radek):
    """Přidá do knihy/<archiv>/<kniha>/doladeni.tsv řádek o pokusu ruky (slovník se sloupci DOLADENI), i neúspěšném,
    aby další čtenář nezkoušel totéž. Stejný výsledek téže ruky se podruhé nezapíše."""
    import csv
    p = INDEX / "knihy" / kniha / "doladeni.tsv"
    novy = [str(radek.get(k, "")).replace("\t", " ") for k in DOLADENI]
    if p.exists():
        for r in csv.DictReader(open(p, encoding="utf-8", newline=""), delimiter="\t"):
            if all(r.get(k, "") == v for k, v in zip(DOLADENI, novy) if k not in ("datum", "prepsal", "poznamka")):
                return
    with open(p, "a", encoding="utf-8", newline="") as f:
        if not p.stat().st_size:
            f.write("\t".join(DOLADENI) + "\r\n")
        f.write("\t".join(novy) + "\r\n")
