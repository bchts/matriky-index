"""Cesta 3 čtení knihy v GitHub Actions (CTENI-KNIHY.md): stav v issue „Čtu: <archiv>/<kniha>“, kostra přípravy,
převzetí přepisu z přílohy komentáře, plán a výsledky tréninku a popis pull requestu. Volají ho workflow
cteni-priprava.yml, cteni-prepis.yml a cteni-trenink.yml; síť používá jen ke stažení přílohy komentáře z GitHubu.

Text issue, komentáře i příloha jsou nedůvěryhodné: čtou se jen jako data a do výstupů (GITHUB_OUTPUT, komentáře,
data indexu) jdou jen ověřené hodnoty: kniha podle složky v knihy/, ruka a id řádků z podkladů přípravy, čísla, data
a jméno očištěné na písmena. Spouštět s python -I.

    kniha <issue.json> <výstup>                       kniha z názvu issue (nebo odkazu na portál v textu)
    stav <komentáře.json> <stav.json>                 stav z komentáře workflow (prázdný, když není)
    stav-komentar <stav.json> <komentář.md> --repo R  komentář se stavem (přepisuje se, nikoho neupozorní)
    over-skeny <složka skenů>                         stažené skeny jsou obrázky JPEG, ne stránka archivu
    kostra <pracovní složka> <kostra.zip>             id a polohy řádků, úseky, šablony přepisu (bez obrázků)
    rozbal <kostra.zip> <pracovní složka>
    sablony-pred <stará kostra> <pracovní složka>     šablony přepisu z dřívější přípravy, aby je archy nepřepsal
    sablony-po <stará kostra> <pracovní složka>       ponechá jen šablony, jejichž řádky se nezměnily
    priprava <pracovní složka> <stav.json> <výstup> --kniha K --issue N --run R --repo R
    prepis <komentář.json> <pracovní složka> <stav.json> <výstup> --kniha K --issue N --repo R
    plan <stav.json> <výstup>                         ruce k tréninku a ke čtení startovním modelem
    trenuj <stav.json> <ruka> <pracovní složka> <výstup> --kniha K [--bez-treninku] [--komentar <komentář.json>]
    vysledky <stav.json> <složka vysledek-*.json> <výstup> --issue N --run R --repo R
    pr <stav.json> <výstup> --issue N --repo R        název a popis pull requestu
    formular <pracovní složka> <ruka> <výstup.json> --kniha K    podklady formuláře na webu (výřezy, snímky)
    kontrola <pracovní složka> <ruka> <výstup.json> --kniha K    kontrolní řádky po tréninku pro stránku výsledku
    web <_site> --repo R [--vydani <složka>]          cist.html a data cesty 3 pro web indexu

Přepis přijde jako příloha komentáře (.tsv, .txt, .zip), nebo vložený do komentáře jako blok ```tsv: tak ho posílá
formulář na webu přes prostředníka (tools/cteni_relay/), protože čtenář z webu nemá účet na GitHubu.
"""
import argparse
import base64
import csv
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # python -I nebere PYTHONUTF8
INDEX =Path(__file__).resolve().parent.parent
KNIHY = INDEX / "knihy"
sys.path.insert(0, str(INDEX / "tools"))
sys.path.insert(0, str(INDEX / "tools" / "ocr"))

# Archivy, jejichž knihy stáhne tools/ocr/stahni.py bez prohlížeče.
ARCHIVY = ("portafontium", "vca")
ZNACKA = "<!-- cteni-stav"
BOT = "github-actions[bot]"
VYDANI = "podklady-k-prepisu"
LHUTA = 100
ZWSP = "​"
RUKA = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
RADEK = re.compile(r"^\d{4}[LR]_\d{2,3}$")
KNIHA = re.compile(r"^(portafontium|vca|testy)/[a-z0-9][a-z0-9-]{0,63}$")
PRILOHA = re.compile(r"https://github\.com/(?:user-attachments/files|[\w.-]+/[\w.-]+/files)/\d+/[^\s)\]\"'<>]+")
PRIPONY = (".tsv", ".txt", ".zip")
HOSTY = ("github.com", "objects.githubusercontent.com")
MAX_PRILOHA = 5 << 20
MAX_TSV = 1 << 20
MAX_PRILOH = 5
SLOUPCE = ["radek", "ucel", "text", "jistota", "vyradit", "poznamka"]
MIN_TRENINK, MIN_KONTROLA = 20, 10


class Chyba(Exception):
    pass


# --- společné ---------------------------------------------------------------------------------------------------

def vystup(**hodnoty):
    """Ověřené hodnoty do GITHUB_OUTPUT a do CTENI_HODNOTY (soubor, ze kterého je čte tools/cteni_gh.sh)."""
    radky = [f"{k}={v}" for k, v in hodnoty.items()]
    for r in radky:
        assert "\n" not in r and "\r" not in r
    cile = [c for c in (os.environ.get("GITHUB_OUTPUT"), os.environ.get("CTENI_HODNOTY")) if c]
    for cil in cile:
        with open(cil, "a", encoding="utf-8") as f:
            f.write("\n".join(radky) + "\n")
    if not cile:
        print("\n".join(radky))


def md(text):
    """Text z nedůvěryhodného zdroje do komentáře: bez HTML a markdownu, bez @ a #, zkrácený."""
    text = " ".join(str(text).split())[:120]
    text = re.sub(r"[<>`*_\[\]|\\]", "", text)
    return text.replace("@", "@" + ZWSP).replace("#", "#" + ZWSP)


def cislo(n):
    return f"{n:,}".replace(",", " ")


def procenta(v):
    return "–" if v in (None, "") else f"{v:.1f}".replace(".", ",")


def cti_json(p, vychozi=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() and p.stat().st_size else vychozi


def pis(p, text):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(text, encoding="utf-8")


def tsv(p):
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def asset(kniha, nazev):
    return f"{kniha.replace('/', '-')}-{nazev}"


def asset_url(repo, kniha, nazev):
    return f"https://github.com/{repo}/releases/download/{VYDANI}/{asset(kniha, nazev)}"


def web_url(repo):
    vlastnik, nazev = repo.split("/", 1)
    return f"https://{vlastnik.lower()}.github.io/{nazev}/"


def navod(repo):
    return f"https://github.com/{repo}/blob/main/CTENI-KNIHY.md#cesta-3-jen-přepis-řádků"


def run_url(repo, run):
    return f"https://github.com/{repo}/actions/runs/{run}"


def ruka_ok(r):
    if not RUKA.match(r or ""):
        raise Chyba(f"neplatný název ruky {md(r)}")
    return r


def kniha_ok(k):
    if not KNIHA.match(k or "") or not (KNIHY / k / "kniha.yaml").exists():
        raise Chyba(f"kniha {md(k)} v knihy/ není")
    return k


# --- kniha z issue ----------------------------------------------------------------------------------------------

def kniha_z_issue(issue):
    """(kniha, chyba): <archiv>/<kniha> z názvu issue, jinak z textu (cesta nebo odkaz na portál)."""
    from z_issue import PORTALY
    nalezene, jine = [], []
    for zdroj in (issue.get("title") or "", issue.get("body") or ""):
        for archiv, slozka in re.findall(r"(?<![\w/])([a-z]+)/([A-Za-z0-9][A-Za-z0-9._-]{0,79})", zdroj):
            if (KNIHY / archiv / slozka / "kniha.yaml").exists():
                (nalezene if archiv in ARCHIVY else jine).append(f"{archiv}/{slozka}")
        for archiv, vzor, slozka_z_id, _ in PORTALY:
            for m in vzor.finditer(zdroj):
                k = f"{archiv}/{slozka_z_id(m.group(1))}"
                if (KNIHY / k / "kniha.yaml").exists():
                    (nalezene if archiv in ARCHIVY else jine).append(k)
        if nalezene or jine:
            break
    nalezene = list(dict.fromkeys(nalezene))
    if len(nalezene) == 1 and KNIHA.match(nalezene[0]):
        return nalezene[0], None
    if len(nalezene) > 1:
        return None, ("V issue je víc knih (" + ", ".join(f"`{k}`" for k in nalezene) + "). Nechte prosím v názvu "
                      "jen jednu, jako `Čtu: vca/62112025`.")
    if jine:
        return None, (f"Kniha `{jine[0]}` je z archivu, ze kterého skripty skeny nestáhnou (umí jen Porta fontium a "
                      "VČA). Takovou knihu připravte na svém počítači (cesta 2 v CTENI-KNIHY.md).")
    return None, ("V názvu issue jsem nenašel knihu z indexu. Napište ho prosím jako `Čtu: <archiv>/<kniha>` podle "
                  "složky v `knihy/`, např. `Čtu: vca/62112025`, a štítek dejte znovu.")


def prilis_mlada(kniha):
    import yaml
    y = yaml.safe_load((KNIHY / kniha / "kniha.yaml").read_text(encoding="utf-8")) or {}
    roky = [int(r) for r in re.findall(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", str(y.get("roky") or ""))]
    konec = max(roky, default=None)
    return konec is None or konec > datetime.date.today().year - LHUTA


def cmd_kniha(a):
    issue = cti_json(a.issue, {})
    kniha, chyba = kniha_z_issue(issue)
    if kniha and prilis_mlada(kniha):
        kniha, chyba = None, (f"Kniha `{kniha}` nemá v `kniha.yaml` roky, nebo končí později než před {LHUTA} lety; "
                              "přepisy řádků do indexu jdou jen ze starších knih.")
    if chyba:
        pis(Path(a.vystup) / "chyba.md", chyba + "\n")
        vystup(ok="0")
        return 1
    vystup(ok="1", kniha=kniha, archiv=kniha.split("/")[0])
    return 0


# --- stav v komentáři -------------------------------------------------------------------------------------------

def komentare(p):
    """Komentáře z gh api --paginate (pole po stránkách nebo objekt na řádek)."""
    text = Path(p).read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [k for x in data for k in (x if isinstance(x, list) else [x])]
        return [data]
    except json.JSONDecodeError:
        dec, i, out = json.JSONDecoder(), 0, []
        while i < len(text):
            obj, j = dec.raw_decode(text, i)
            out += obj if isinstance(obj, list) else [obj]
            i = j
            while i < len(text) and text[i].isspace():
                i += 1
        return out


def stav_z_komentaru(seznam):
    """(stav, id komentáře): jen z komentáře workflow (github-actions[bot]); ostatní komentáře stav nemají."""
    for k in reversed(seznam):
        telo = k.get("body") or ""
        if (k.get("user") or {}).get("login") != BOT or not telo.startswith(ZNACKA):
            continue
        m = re.search(r"<!-- cteni-stav:([A-Za-z0-9+/=]+) -->", telo)
        if m:
            return json.loads(base64.b64decode(m.group(1)).decode("utf-8")), k.get("id")
    return {}, None


def cmd_stav(a):
    stav, kid = stav_z_komentaru(komentare(a.komentare))
    pis(a.stav, json.dumps(stav, ensure_ascii=False, indent=1))
    vystup(stav_id=str(kid or ""), pripraveno="1" if stav.get("priprava") else "0",
           kniha=stav.get("kniha", "") if KNIHA.match(stav.get("kniha", "")) else "")
    return 0


def popis_vysledku(v):
    if not v:
        return ""
    if v["stav"] == "zapsáno":
        return f"zapsáno `{v['cteni']}`"
    if v["stav"] == "bez tréninku":
        return f"přečteno startovním modelem `{v['cteni']}`"
    if v["stav"] == "nevede":
        return "model nevede, zapsán jen pokus do `doladeni.tsv`"
    return "trénink selhal"


def stav_ruky(r, info):
    if info.get("vysledek"):
        return popis_vysledku(info["vysledek"])
    if info.get("prepis"):
        p = info["prepis"]
        return f"přepsáno ({p['prepsal']}, {p['datum']}), čeká na trénink"
    if info.get("doporuceni") == "bez tréninku":
        return "přečte startovní model, bez přepisu"
    if info.get("ladit"):
        return "hledá čtenáře"
    return "málo řádků, zůstane PERO a TužceOCR"


def cmd_stav_komentar(a):
    stav = cti_json(a.stav, {})
    kniha = stav.get("kniha", "?")
    radky = [f"{ZNACKA} -->", f"**Stav čtení knihy `{kniha}` doladěným modelem** (spravuje workflow, neupravujte; "
             f"postup v [CTENI-KNIHY.md]({navod(a.repo)}))", ""]
    if stav.get("priprava"):
        p = stav["priprava"]
        radky += [f"Příprava: [běh {p['run']}]({run_url(a.repo, p['run'])}), {p['datum']}; "
                  f"[hranice písařů]({asset_url(a.repo, kniha, 'useky.html')})", "",
                  "| ruka | řádků | stav |", "|---|---|---|"]
        for r, info in sorted(stav.get("ruce", {}).items()):
            odkaz = (f" · [prepis.html]({asset_url(a.repo, kniha, r + '-prepis.html')})"
                     if info.get("ladit") and info.get("doporuceni") != "bez tréninku" and not info.get("vysledek")
                     else "")
            radky.append(f"| {r} | {cislo(info.get('radku', 0))} | {stav_ruky(r, info)}{odkaz} |")
    sifra = base64.b64encode(json.dumps(stav, ensure_ascii=False, separators=(",", ":")).encode()).decode()
    radky += ["", f"<!-- cteni-stav:{sifra} -->"]
    pis(a.vystup, "\n".join(radky) + "\n")
    return 0


# --- skeny a kostra ---------------------------------------------------------------------------------------------

def cmd_over_skeny(a):
    d = Path(a.skeny)
    skeny = sorted(d.glob("*.jpg"))
    spatne = [p for p in skeny if p.read_bytes()[:2] != b"\xff\xd8"]
    for p in spatne:
        p.unlink()
    if spatne:
        print(f"{len(spatne)} souborů není JPEG (archiv místo snímku poslal stránku, třeba ověření robotů)")
        vystup(skeny="0", duvod="stranka")
        return 1
    if len(skeny) < 10:
        print(f"staženo jen {len(skeny)} snímků")
        vystup(skeny="0", duvod="malo")
        return 1
    vystup(skeny=str(len(skeny)), duvod="")
    return 0


def radky_json(prace):
    out = {}
    for f in sorted(Path(prace).glob("radky/*/radky.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for r in d["radky"]:
            out[r["id"]] = r
    return out


def poloha(r):
    return (r["snimek"], r["strana"], r["x0"], r["x1"], r["top"], r["bottom"])


def blizko(a, b, px=3):
    """Tentýž řádek ve dvou přípravách: rozložení TužkaOCR je na jednom stroji deterministické, na jiném procesoru se
    účaří může posunout o pixel; id (pořadí na straně) se tím nemění."""
    return a["snimek"] == b["snimek"] and a["strana"] == b["strana"] and \
        all(abs(a[k] - b[k]) <= px for k in ("x0", "x1", "top", "bottom"))


def sablona(prace, ruka):
    """Šablona přepisu ruky z archy.py: {id: účel} v pořadí formuláře."""
    p = Path(prace) / "ruce" / ruka / "prepis.tsv"
    return {r["radek"]: r["ucel"] for r in tsv(p)} if p.exists() else {}


def otisk_sablony(prace, ruka, radky=None):
    radky = radky if radky is not None else radky_json(prace)
    h = hashlib.sha256()
    for rid, ucel in sorted(sablona(prace, ruka).items()):
        h.update(f"{rid}:{ucel}:{poloha(radky[rid]) if rid in radky else ''}\n".encode())
    return h.hexdigest()[:16]


def cmd_kostra(a):
    """Kostra přípravy bez obrázků a čtení: stačí k převzetí přepisu a k ověření, že se řádky nezměnily."""
    prace = Path(a.prace)
    with zipfile.ZipFile(a.zip, "w", zipfile.ZIP_DEFLATED) as z:
        def dej(jmeno, data):
            info = zipfile.ZipInfo(jmeno, (2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        for f in sorted(prace.glob("radky/*/radky.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            d["radky"] = [{k: r[k] for k in ("id", "snimek", "strana", "y", "x0", "x1", "top", "bottom")}
                          for r in d["radky"]]
            dej(f"radky/{f.parent.name}/radky.json", json.dumps(d, separators=(",", ":")))
        for jmeno in ("useky.tsv", "shoda.tsv", "stav.json"):
            if (prace / jmeno).exists():
                dej(jmeno, (prace / jmeno).read_bytes())
        for f in sorted(prace.glob("ruce/*/prepis.tsv")):
            dej(f"ruce/{f.parent.name}/prepis.tsv", f.read_bytes())
    print(f"kostra: {a.zip} ({Path(a.zip).stat().st_size // 1024} kB)")
    return 0


KOSTRA_JMENA = re.compile(r"^(radky/\d{4}/radky\.json|useky\.tsv|shoda\.tsv|stav\.json|ruce/[A-Za-z0-9_-]{1,24}/prepis\.tsv)$")


def cmd_rozbal(a):
    cil = Path(a.prace)
    with zipfile.ZipFile(a.zip) as z:
        for info in z.infolist():
            if not KOSTRA_JMENA.match(info.filename) or info.file_size > 20 << 20:
                raise Chyba(f"neočekávaný soubor v kostře: {md(info.filename)}")
            p = cil / info.filename
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(info))
    return 0


def cmd_sablony_pred(a):
    stara, prace = Path(a.stara), Path(a.prace)
    for f in sorted(stara.glob("ruce/*/prepis.tsv")):
        cil = prace / "ruce" / f.parent.name / "prepis.tsv"
        cil.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(f, cil)
        print(f"šablona ruky {f.parent.name} z dřívější přípravy")
    return 0


def cmd_sablony_po(a):
    """Šablona z dřívější přípravy platí, jen když všechny její řádky leží na stejném místě a ve stejné ruce;
    jinak se smaže a ruka dostane nové podklady (archy.py). Vypíše ruce s novými podklady."""
    stara, prace = Path(a.stara), Path(a.prace)
    stare, nove = radky_json(stara), radky_json(prace)
    useky = tsv(prace / "useky.tsv")

    def misto(rid):
        r = nove[rid]
        return r["snimek"], r["strana"], r["y"]

    znovu = []
    for f in sorted(stara.glob("ruce/*/prepis.tsv")):
        ruka = f.parent.name
        ids = list(sablona(stara, ruka))
        jeji = [u for u in useky if u["ruka"] == ruka and u["ladit"] == "ano"]
        ok = bool(jeji) and all(
            rid in nove and rid in stare and blizko(nove[rid], stare[rid])
            and any(misto(u["od"]) <= misto(rid) <= misto(u["do"]) for u in jeji if u["od"] in nove and u["do"] in nove)
            for rid in ids)
        if not ok:
            (prace / "ruce" / ruka / "prepis.tsv").unlink(missing_ok=True)
            if jeji:
                znovu.append(ruka)
            print(f"ruka {ruka}: řádky se od dřívější přípravy změnily, podklady budou nové")
    vystup(znovu=" ".join(znovu))
    return 0


# --- příprava ---------------------------------------------------------------------------------------------------

def popis_useku(useky):
    return ", ".join(f"{u['od'][:4].lstrip('0')}{u['od'][4]}–{u['do'][:4].lstrip('0')}{u['do'][4]}" for u in useky)


def cmd_priprava(a):
    prace, kniha = Path(a.prace), kniha_ok(a.kniha)
    stav = cti_json(a.stav, {})
    stare_ruce = stav.get("ruce", {}) if stav.get("kniha") == kniha else {}
    useky = tsv(prace / "useky.tsv")
    shoda = {r["ruka"]: r for r in tsv(prace / "shoda.tsv")} if (prace / "shoda.tsv").exists() else {}
    radky = radky_json(prace)
    ruce, upozorneni, assets = {}, [], []
    for r in dict.fromkeys(u["ruka"] for u in useky):
        ruka_ok(r)
        jeji = [u for u in useky if u["ruka"] == r]
        ladit = any(u["ladit"] == "ano" for u in jeji)
        info = {"useky": popis_useku(jeji), "radku": sum(int(u["radku"] or 0) for u in jeji), "ladit": ladit}
        if r in shoda:
            info["shoda"] = float(shoda[r]["shoda"])
            info["doporuceni"] = shoda[r]["doporuceni"]
        if ladit and (prace / "ruce" / r / "prepis.tsv").exists():
            info["otisk"] = otisk_sablony(prace, r, radky)
        stara = stare_ruce.get(r, {})
        if stara.get("otisk") and stara.get("otisk") == info.get("otisk"):
            info.update({k: stara[k] for k in ("prepis", "vysledek") if k in stara})
        elif stara.get("prepis"):
            upozorneni.append(f"Podklady ruky {r} se změnily; dřívější přepis ({stara['prepis']['prepsal']}) "
                              "k nim nepatří a trénovat se z něj nebude; jeho řádky v `prepisy-radku.tsv` zůstávají. "
                              "Ruka potřebuje nový přepis.")
        html_p = prace / "ruce" / r / "prepis.html"
        if ladit and html_p.exists():
            assets.append((html_p, asset(kniha, f"{r}-prepis.html")))
        ruce[r] = info
    if (prace / "useky.html").exists():
        assets.append((prace / "useky.html", asset(kniha, "useky.html")))
    stav.update({"verze": 1, "kniha": kniha, "ruce": ruce,
                 "priprava": {"run": int(a.run), "datum": datetime.date.today().isoformat()}})
    pis(a.stav, json.dumps(stav, ensure_ascii=False, indent=1))
    out = Path(a.vystup)
    out.mkdir(parents=True, exist_ok=True)
    hleda = [r for r, i in ruce.items() if i["ladit"] and i.get("doporuceni") != "bez tréninku"
             and not i.get("prepis") and not i.get("vysledek")]
    if a.formulare:
        for r in hleda:
            for cil in formular(prace, r, kniha, out / asset(kniha, f"{r}-formular.json")):
                assets.append((cil, cil.name))
    with open(out / "assets.tsv", "w", encoding="utf-8", newline="") as f:
        for src, jmeno in assets:
            f.write(f"{src}\t{jmeno}\n")

    bez = [r for r, i in ruce.items() if i["ladit"] and i.get("doporuceni") == "bez tréninku"]
    malo = [r for r, i in ruce.items() if not i["ladit"]]
    t = [f"Kniha `{kniha}` je připravená ([běh]({run_url(a.repo, a.run)})). Hranice písařů ukazuje "
         f"[useky.html]({asset_url(a.repo, kniha, 'useky.html')}).", "",
         "| ruka | úseky (snímky) | řádků | shoda startovního modelu s TužkouOCR | co dál |", "|---|---|---|---|---|"]
    for r, i in ruce.items():
        if r in hleda:
            dal = (f"**hledá čtenáře:** [číst na webu]({web_url(a.repo)}cist.html#prepis/{kniha}/{r}) · "
                   f"[prepis.html]({asset_url(a.repo, kniha, r + '-prepis.html')})")
        else:
            dal = stav_ruky(r, i)
        t.append(f"| {r} | {i['useky']} | {cislo(i['radku'])} | "
                 f"{procenta(i.get('shoda')) + ' %' if 'shoda' in i else '–'} | {dal} |")
    t.append("")
    if hleda:
        t += [f"**Čtenáři:** otevřete „číst na webu“ u ruky, kterou chcete přepsat ([přepis řádků]({web_url(a.repo)}"
              "cist.html#cist)); řádky přepíšete přímo na stránce a odešlete, účet není potřeba. Přepíšete 50 řádků "
              f"na trénink a 20 na kontrolu podle [návodu]({navod(a.repo)}). Kdo má účet na GitHubu, může místo toho "
              "stáhnout `prepis.html`, uložit přepis tlačítkem „Uložit prepis.tsv“ a soubor přetáhnout do nového "
              "komentáře v tomto issue s řádkem `Jméno: Jan Novák`. Přepis se uloží do indexu hned.", ""]
    if bez:
        t += [f"Ruce {', '.join(bez)} čte startovní model shodně s TužkouOCR; přečte je bez přepisu trénink.", ""]
    if malo:
        t += [f"Ruce {', '.join(malo)} mají málo řádků na doladění; zůstanou PERO a TužceOCR.", ""]
    t += [f"- {u}" for u in upozorneni] + ([""] if upozorneni else [])
    t.append("**Správce:** zkontrolujte prosím hranice písařů v `useky.html`. Až bude přepis v issue, dejte štítek "
             "`trénovat`" + (" (ruce bez přepisu přečte i bez něj)." if bez else "."))
    pis(out / "komentar.md", "\n".join(t) + "\n")
    vystup(hleda="1" if hleda else "0")
    return 0


# --- převzetí přepisu -------------------------------------------------------------------------------------------

class _Presmerovani(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlsplit(newurl)
        if u.scheme != "https" or u.hostname not in HOSTY:
            raise Chyba("příloha přesměrovává mimo GitHub")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def stahni(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.hostname != "github.com":
        raise Chyba("příloha není na GitHubu")
    otvirac = urllib.request.build_opener(_Presmerovani)
    req = urllib.request.Request(url, headers={"User-Agent": "matriky-index-cteni"})
    with otvirac.open(req, timeout=60) as r:
        data = r.read(MAX_PRILOHA + 1)
    if len(data) > MAX_PRILOHA:
        raise Chyba("příloha je větší než 5 MB")
    return data


def soubory_prepisu(jmeno, data):
    """[(jméno, bajty TSV)] z přílohy: TSV/TXT přímo, ze zipu soubory prepis*.tsv/.txt (nic se nerozbaluje na disk)."""
    if jmeno.lower().endswith(".zip"):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise Chyba("zip nejde otevřít")
        out = []
        for info in z.infolist():
            zaklad = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
            if info.is_dir() or info.filename.startswith("__MACOSX") or zaklad.startswith("."):
                continue
            if re.match(r"(?i)^prepis.*\.(tsv|txt)$", zaklad):
                if info.file_size > MAX_TSV:
                    raise Chyba(f"{md(zaklad)} v zipu je větší než 1 MB")
                out.append((zaklad, z.read(info)))
        if not out:
            raise Chyba("v zipu není soubor prepis.tsv")
        return out
    if len(data) > MAX_TSV:
        raise Chyba("soubor je větší než 1 MB")
    return [(jmeno, data)]


def ocisti(s, delka):
    # neviditelné formátovací znaky (měkký spojovník, nulová mezera) se z kopírovaného textu jen vypustí
    s = "".join(c for c in unicodedata.normalize("NFC", s) if unicodedata.category(c) != "Cf").strip()
    if any(unicodedata.category(c) == "Cc" for c in s):
        raise ValueError("řídicí znaky")
    if len(s) > delka:
        raise ValueError(f"delší než {delka} znaků")
    # csv.DictReader v tools/ocr bere uvozovku na začátku pole jako začátek citace
    if s.startswith('"'):
        raise ValueError("uvozovka \" na začátku pole (pište „ nebo ji vynechte)")
    return s


def rozeber_prepis(data, sablony):
    """Ověří přepis jako data proti šablonám přípravy. Vrací (ruka, řádky [{sloupec: hodnota}], počty, chyby)."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, [], {}, ["soubor není v kódování UTF-8"]
    radky = [r for r in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if r.strip()]
    if not radky:
        return None, [], {}, ["soubor je prázdný"]
    hlava = [h.strip().lower() for h in radky[0].split("\t")]
    if "radek" not in hlava:
        return None, [], {}, ["není to přepis (chybí sloupec radek)"]
    chybi = [s for s in ("radek", "ucel", "text") if s not in hlava]
    if chybi:
        return None, [], {}, [f"chybí sloupce {', '.join(chybi)}"]
    if len(radky) > 501:
        return None, [], {}, ["přepis má víc než 500 řádků"]
    chyby, zaznamy, videne = [], [], set()
    for i, radek in enumerate(radky[1:], 2):
        c = radek.split("\t")
        if len(c) > len(hlava):
            chyby.append(f"řádek {i}: víc sloupců než v hlavičce")
            continue
        z = {s: (c[hlava.index(s)] if s in hlava and hlava.index(s) < len(c) else "") for s in SLOUPCE}
        rid = z["radek"].strip()
        if not RADEK.match(rid):
            chyby.append(f"řádek {i}: id řádku {md(rid)} nemá tvar 0123L_04")
            continue
        if rid in videne:
            chyby.append(f"řádek {i}: řádek {rid} je v souboru dvakrát")
            continue
        videne.add(rid)
        try:
            z = {"radek": rid, "ucel": z["ucel"].strip(), "text": " ".join(ocisti(z["text"], 400).split()),
                 "jistota": z["jistota"].strip(), "vyradit": z["vyradit"].strip().lower(),
                 "poznamka": " ".join(ocisti(z["poznamka"], 300).split())}
        except ValueError as e:
            chyby.append(f"řádek {i} ({rid}): {e}")
            continue
        if z["jistota"] not in ("", "jistá", "nejistá"):
            chyby.append(f"řádek {i} ({rid}): jistota musí být jistá, nejistá nebo prázdná")
        if z["vyradit"] not in ("", "ano"):
            chyby.append(f"řádek {i} ({rid}): vyradit musí být ano nebo prázdné")
        if "\\" in z["text"] or "|" in z["text"]:
            chyby.append(f"řádek {i} ({rid}): znaky \\ a | do přepisu řádku nepatří")
        zaznamy.append(z)
    if not zaznamy:
        return None, [], {}, chyby or ["přepis nemá žádný řádek"]
    hlasy = {r: sum(z["radek"] in s for z in zaznamy) for r, s in sablony.items()}
    ruka = max(hlasy, key=hlasy.get, default=None)
    if not ruka or not hlasy[ruka]:
        return None, [], {}, chyby + ["žádný řádek souboru není v podkladech této knihy (přepis jiné knihy, nebo "
                                     "podklady z dřívější přípravy?)"]
    for z in zaznamy:
        ucel = sablony[ruka].get(z["radek"])
        if ucel is None:
            chyby.append(f"řádek {z['radek']} není v podkladech ruky {ruka}")
        elif z["ucel"] != ucel:
            chyby.append(f"řádek {z['radek']}: účel {md(z['ucel'])}, v podkladech {ucel}")
    platne = [z for z in zaznamy if z["text"] and z["vyradit"] != "ano" and not z["poznamka"].startswith("návrh:")]
    pocty = {"trenink": sum(z["ucel"] == "trenink" for z in platne),
             "kontrola": sum(z["ucel"] == "kontrola" for z in platne),
             "nejistych": sum(z["jistota"] == "nejistá" for z in platne),
             "vyrazenych": sum(z["vyradit"] == "ano" for z in zaznamy),
             "navrhu": sum(bool(z["text"]) and z["poznamka"].startswith("návrh:") for z in zaznamy)}
    if not chyby and pocty["trenink"] < MIN_TRENINK:
        chyby.append(f"přepsaných tréninkových řádků je {pocty['trenink']}, potřeba je aspoň {MIN_TRENINK} "
                     "(lépe všech 50)")
    if not chyby and pocty["kontrola"] < MIN_KONTROLA:
        chyby.append(f"přepsaných kontrolních řádků je {pocty['kontrola']}, potřeba je aspoň {MIN_KONTROLA} "
                     "(lépe všech 20)")
    poradi = list(sablony[ruka])
    zaznamy.sort(key=lambda z: poradi.index(z["radek"]) if z["radek"] in poradi else len(poradi))
    return ruka, zaznamy, pocty, chyby


def zapis_prepis(prace, ruka, zaznamy):
    p = Path(prace) / "ruce" / ruka / "prepis.tsv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(SLOUPCE) + "\n")
        for z in zaznamy:
            f.write("\t".join(z[s] for s in SLOUPCE) + "\n")


def jmeno_z_komentare(telo, login):
    m = re.search(r"(?im)^[ \t>*_-]*(?:jméno|jmeno|přepsal[a]?|prepsal[a]?)[ \t*_]*:[ \t]*(.+)$", telo or "")
    if m:
        jm = unicodedata.normalize("NFC", m.group(1))
        jm = "".join(c if (c.isalpha() or c in " .'’-") else " " for c in jm)
        jm = " ".join(jm.split())[:60].strip(" .-'’")
        if sum(c.isalpha() for c in jm) >= 2:
            return jm
    login = login or ""
    return login if re.match(r"^[A-Za-z0-9-]{1,39}$", login) else "neznámý čtenář"


VLOZENY_ZNACKA = "<!-- cteni-prepis-web -->"
VLOZENY = re.compile(r"^```tsv[ \t]*\r?\n(.*?)\r?\n```[ \t]*$", re.S | re.M)


def prepis_v_textu(telo):
    """Přepis vložený do komentáře jako blok ```tsv (z formuláře na webu přes prostředníka, nebo vložený ručně)."""
    m = VLOZENY.search(telo or "")
    return (m.group(1) + "\n").encode("utf-8") if m else None


def sablony_prace(prace):
    return {f.parent.name: sablona(prace, f.parent.name) for f in sorted(Path(prace).glob("ruce/*/prepis.tsv"))
            if RUKA.match(f.parent.name)}


def cmd_prepis(a):
    kniha, prace = kniha_ok(a.kniha), Path(a.prace)
    komentar = cti_json(a.komentar, {})
    stav = cti_json(a.stav, {})
    out = Path(a.vystup)
    out.mkdir(parents=True, exist_ok=True)
    telo = komentar.get("body") or ""
    if a.soubor:
        prilohy = [(Path(f).name, Path(f)) for f in a.soubor]
    else:
        prilohy = [(urllib.parse.unquote(u.rsplit("/", 1)[-1]), u) for u in dict.fromkeys(PRILOHA.findall(telo))
                   if urllib.parse.unquote(u).lower().endswith(PRIPONY)][:MAX_PRILOH]
        vlozeny = prepis_v_textu(telo)
        if vlozeny is not None:
            prilohy.append(("prepis.tsv", vlozeny))
    if not prilohy:
        vystup(prijato="", odpovedet="0")
        return 0
    sablony = sablony_prace(prace)
    login = (komentar.get("user") or {}).get("login") or ""
    jmeno = jmeno_z_komentare(telo, login)
    datum = (komentar.get("updated_at") or komentar.get("created_at") or "")[:10]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", datum):
        datum = datetime.date.today().isoformat()
    prepsal = f"{jmeno} {datum}"
    prijate, zpravy = [], []
    for jmeno_prilohy, zdroj in prilohy:
        nazev = md(jmeno_prilohy)
        url = zdroj if isinstance(zdroj, str) else ""
        try:
            data = zdroj if isinstance(zdroj, bytes) else zdroj.read_bytes() if isinstance(zdroj, Path) \
                else stahni(zdroj)
            sha = hashlib.sha256(data).hexdigest()
            for jm, obsah in soubory_prepisu(jmeno_prilohy, data):
                ruka, zaznamy, pocty, chyby = rozeber_prepis(obsah, sablony)
                if chyby == ["není to přepis (chybí sloupec radek)"] and not re.match(r"(?i)^prepis", jm):
                    continue
                if chyby:
                    zpravy.append(f"Přílohu `{nazev}` jsem nepřevzal:\n" + "\n".join(f"- {c}" for c in chyby[:15])
                                  + (f"\n- … a dalších {len(chyby) - 15} chyb" if len(chyby) > 15 else ""))
                    continue
                info = stav.setdefault("ruce", {}).setdefault(ruka, {})
                if (info.get("prepis") or {}).get("sha256") == sha:
                    continue
                zapis_prepis(prace, ruka, zaznamy)
                from prepisy import uloz
                (radku, stejnych), _ = uloz(prace, ruka, kniha, prepsal)
                info["prepis"] = {"url": url, "sha256": sha, "soubor": jm, "prepsal": jmeno,
                                  "zdroj": "komentar" if isinstance(zdroj, bytes) else "priloha",
                                  "datum": datum, "komentar": komentar.get("id"), "autor": login, **pocty}
                prijate.append(ruka)
                navrhy = (f"; {pocty['navrhu']} předvyplněných řádků bez zaškrtnutého „zkontrolováno“ se do "
                          "tréninku nevezme" if pocty["navrhu"] else "")
                vyrazene = f", {pocty['vyrazenych']} vyřazených" if pocty["vyrazenych"] else ""
                zpravy.append(f"Děkujeme! Přepis ruky **{ruka}** je převzatý: {pocty['trenink']} tréninkových a "
                              f"{pocty['kontrola']} kontrolních řádků ({pocty['nejistych']} nejistých{vyrazene}"
                              f"{navrhy}), přepsal(a) {jmeno}. Do `prepisy-radku.tsv` přibylo nebo se opravilo "
                              f"{radku} řádků." + (f" ({stejnych} už tam bylo.)" if stejnych else ""))
        except Chyba as e:
            zpravy.append(f"Přílohu `{nazev}` jsem nepřevzal: {e}.")
        except (OSError, ValueError) as e:
            zpravy.append(f"Přílohu `{nazev}` se nepodařilo stáhnout ({type(e).__name__}); zkuste ji prosím "
                          "přiložit znovu.")
    if VLOZENY_ZNACKA in telo:
        zpravy = [z.replace("Přílohu `prepis.tsv` jsem", "Přepis z formuláře na webu jsem") for z in zpravy]
    if not zpravy:
        vystup(prijato="", odpovedet="0")
        return 0
    if any(not z.startswith("Děkujeme") for z in zpravy):
        zpravy.append("Opravte prosím soubor (nejlépe ho znovu uložte tlačítkem ve formuláři) a přiložte ho do "
                      "nového komentáře, nebo komentář upravte.")
    pis(a.stav, json.dumps(stav, ensure_ascii=False, indent=1))
    pis(out / "komentar.md", "\n\n".join(zpravy) + "\n")
    hleda = [r for r, i in stav.get("ruce", {}).items() if i.get("ladit") and i.get("doporuceni") != "bez tréninku"
             and not i.get("prepis") and not i.get("vysledek")]
    vystup(prijato=" ".join(prijate), odpovedet="1", hleda="1" if hleda else "0")
    return 0


# --- trénink ----------------------------------------------------------------------------------------------------

def cmd_plan(a):
    stav = cti_json(a.stav, {})
    plan = []
    for r, i in sorted(stav.get("ruce", {}).items()):
        ruka_ok(r)
        v = i.get("vysledek") or {}
        if i.get("prepis") and (not v or v.get("stav") == "chyba" or v.get("prepis_sha256") != i["prepis"]["sha256"]):
            plan.append({"ruka": r, "bez": False})
        elif i.get("ladit") and i.get("doporuceni") == "bez tréninku" and (not v or v.get("stav") == "chyba"):
            plan.append({"ruka": r, "bez": True})
    trenuj = [p["ruka"] for p in plan if not p["bez"]]
    bez = [p["ruka"] for p in plan if p["bez"]]
    casti = ([f"trénink rukou {', '.join(trenuj)} (asi 1–3 h na ruku)"] if trenuj else []) + \
        ([f"čtení rukou {', '.join(bez)} startovním modelem"] if bez else [])
    pis(Path(a.vystup) / "plan.md", ("; ".join(casti) if casti else "") + "\n")
    vystup(plan=json.dumps(plan, separators=(",", ":")), pocet=str(len(plan)))
    return 0


def obnov_prepis(stav, ruka, prace, soubor=None, komentar=None):
    """Přepis ruky, který workflow převzal: příloha se stáhne znovu, vložený přepis se vezme z komentáře (JSON
    z API); otisk musí sedět a přepis se znovu zkontroluje."""
    p = stav["ruce"][ruka]["prepis"]
    if soubor:
        data = Path(soubor).read_bytes()
    elif p.get("zdroj") == "komentar":
        k = cti_json(komentar, {}) if komentar else {}
        if k.get("id") != p.get("komentar"):
            raise Chyba("chybí komentář s přepisem")
        data = prepis_v_textu(k.get("body")) or b""
    else:
        data = stahni(p["url"])
    if hashlib.sha256(data).hexdigest() != p["sha256"]:
        raise Chyba("příloha se od převzetí změnila")
    sablony = sablony_prace(prace)
    for jm, obsah in soubory_prepisu(p.get("soubor") or p["url"].rsplit("/", 1)[-1], data):
        r, zaznamy, _, chyby = rozeber_prepis(obsah, sablony)
        if r == ruka and not chyby:
            zapis_prepis(prace, ruka, zaznamy)
            return f"{p['prepsal']} {p['datum']}"
    raise Chyba("přepis už neodpovídá podkladům ruky")


def cmd_trenuj(a):
    stav, ruka, kniha = cti_json(a.stav, {}), ruka_ok(a.ruka), kniha_ok(a.kniha)
    prace, out = Path(a.prace), Path(a.vystup)
    out.mkdir(parents=True, exist_ok=True)
    vysl = {"ruka": ruka, "bez": a.bez_treninku}
    py = sys.executable
    if a.bez_treninku:
        cmd = [py, str(INDEX / "tools/ocr/ocr.py"), "dokonci", kniha, ruka, "--bez-treninku", "--procesu", "2"]
    else:
        try:
            prepsal = obnov_prepis(stav, ruka, prace, a.soubor, a.komentar)
        except (Chyba, OSError, KeyError) as e:
            vysl.update(stav="chyba", duvod=f"přepis nejde obnovit: {e}")
            pis(out / f"vysledek-{ruka}.json", json.dumps(vysl, ensure_ascii=False))
            print(vysl["duvod"])
            return 1
        vysl["prepis_sha256"] = stav["ruce"][ruka]["prepis"]["sha256"]
        cmd = [py, str(INDEX / "tools/ocr/ocr.py"), "dokonci", kniha, ruka, "--prepsal", prepsal, "--procesu", "2"]
        if a.epochy:
            cmd += ["--epochy", str(a.epochy)]
    log = out / f"dokonci-{ruka}.log"
    with open(log, "w", encoding="utf-8") as f:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", env=dict(os.environ, PYTHONUTF8="1"))
        for radek in proc.stdout:
            sys.stdout.write(radek)
            sys.stdout.flush()
            f.write(radek)
        kod = proc.wait()
    text = log.read_text(encoding="utf-8")
    sj = cti_json(prace / "stav.json", {}).get(f"ruka {ruka}") or {}
    pj = cti_json(prace / "ruce" / ruka / "presnost.json", {}) or {}
    if kod == 0:
        vysl.update(stav="bez tréninku" if a.bez_treninku else "zapsáno", cteni=f"ocr-{sj.get('nazev', '?')}.tsv")
    elif "model nevede" in text:
        vysl["stav"] = "nevede"
    else:
        vysl.update(stav="chyba", duvod=f"ocr.py dokonci skončil chybou {kod}")
    if pj and not a.bez_treninku:
        vysl.update(presnost=pj.get("presnost"), radku=pj.get("radku"), naskok=pj.get("naskok"))
    pis(out / f"vysledek-{ruka}.json", json.dumps(vysl, ensure_ascii=False))
    print(f"ruka {ruka}: {vysl['stav']}")
    return 0 if vysl["stav"] != "chyba" else 1


def cmd_vysledky(a):
    stav = cti_json(a.stav, {})
    radky = ["| ruka | výsledek | přesnost znaků na kontrolních řádcích: doladěný / startovní / TužkaOCR |",
             "|---|---|---|"]
    zmena = False
    for f in sorted(Path(a.slozka).glob("vysledek-*.json")):
        v = cti_json(f, {})
        r = ruka_ok(v.get("ruka", ""))
        if r not in stav.get("ruce", {}):
            continue
        v.update(run=int(a.run), datum=datetime.date.today().isoformat())
        stav["ruce"][r]["vysledek"] = v
        zmena = True
        p = v.get("presnost") or {}
        presn = (f"{procenta(p.get('model'))} / {procenta(p.get('start'))} / {procenta(p.get('tz'))} % "
                 f"({v.get('radku', '?')} řádků)" if p else "–")
        radky.append(f"| {r} | {popis_vysledku(v)}{': ' + md(v['duvod']) if v.get('duvod') else ''} | {presn} |")
    pis(a.stav, json.dumps(stav, ensure_ascii=False, indent=1))
    t = [f"Trénink skončil ([běh]({run_url(a.repo, a.run)})).", ""] + radky + [""]
    if not zmena:
        t = [f"Trénink nedoběhl ([běh]({run_url(a.repo, a.run)})); žádná ruka nemá výsledek. Správce: podívejte se "
             "prosím do běhu a štítek `trénovat` dejte znovu.", ""]
    else:
        t.append("Model každé doladěné ruky je ke stažení v artefaktech běhu (90 dní); hodí se jako start pro "
                 "podobnou ruku.")
    pis(Path(a.vystup) / "komentar.md", "\n".join(t) + "\n")
    vystup(zmena="1" if zmena else "0")
    return 0


# --- web --------------------------------------------------------------------------------------------------------

def jpeg_data(cesta, sirka=None, kvalita=85):
    """Obrázek jako data:image/jpeg;base64 (zmenšený na šířku), pro formulář a výsledek na webu."""
    from PIL import Image
    im = Image.open(cesta).convert("L")
    if sirka and im.width > sirka:
        im = im.resize((sirka, round(im.height * sirka / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=kvalita)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), im.width


def cmd_formular(a):
    formular(Path(a.prace), ruka_ok(a.ruka), kniha_ok(a.kniha), a.vystup)
    return 0


def snimky_formulare(vystup):
    return Path(str(vystup).removesuffix("-formular.json") + "-snimky.json")


def formular(prace, ruka, kniha, vystup):
    """Podklady formuláře ruky pro web (cist.html): řádky šablony s výřezy, návrhy ze zápisů v indexu, nápovědy
    jmen a polohy řádků; zmenšené celé snímky, ze kterých řádky jsou, jdou do vedlejšího <…>-snimky.json, který
    stránka načte, až je čtenář chce vidět. Vrací zapsané soubory."""
    from navrhy import strana_zapisu
    radky, sirky = {}, {}
    for f in sorted(prace.glob("radky/*/radky.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for r in d["radky"]:
            radky[r["id"]] = r
            sirky[r["snimek"]] = d["w"]
    out = {"kniha": kniha, "ruka": ruka, "radky": [], "snimky": {}, "napovedy": {}}
    for z in tsv(prace / "ruce" / ruka / "prepis.tsv"):
        r = radky[z["radek"]]
        pozn = z.get("poznamka") or ""
        img, _ = jpeg_data(prace / "radky" / z["radek"][:4] / f"{z['radek']}.png", kvalita=75)
        out["radky"].append({
            "id": z["radek"], "ucel": z["ucel"], "snimek": r["snimek"], "strana": r["strana"], "img": img,
            "ram": [r["x0"], r["top"], r["x1"], r["bottom"]],
            "navrh": (z.get("text") or "") if pozn.startswith("návrh:") else "",
            "odkud": pozn[len("návrh:"):].strip() if pozn.startswith("návrh:") else ""})
    sken = {cislo: p for p in (prace / "skeny").glob("*.jpg") if (cislo := _cislo_skenu(p.stem)) is not None}
    obrazky = {}
    for sn in sorted({r["snimek"] for r in out["radky"]}):
        if sn in sken:
            obrazky[str(sn)], sirka = jpeg_data(sken[sn], 1400, 65)
            out["snimky"][str(sn)] = {"meritko": round(sirka / sirky[sn], 5)}
    p = prace / "ruce" / ruka / "napovedy.tsv"
    if p.exists():
        for z in tsv(p):
            s = strana_zapisu(z.get("snimek") or "")
            if s:
                out["napovedy"].setdefault(f"{s[0]}{s[1]}", []).append(f"{z.get('datum', '')} {z.get('osoby', '')}".strip())
    pis(vystup, json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    pis(snimky_formulare(vystup), json.dumps(obrazky, separators=(",", ":")))
    print(f"formulář ruky {ruka}: {len(out['radky'])} řádků, {Path(vystup).stat().st_size // 1024} kB; "
          f"{len(obrazky)} snímků, {snimky_formulare(vystup).stat().st_size // 1024} kB")
    return [Path(vystup), snimky_formulare(vystup)]


def _cislo_skenu(stem):
    m = re.search(r"(\d{4})(?:-[a-z]+)?$", stem)
    return int(m.group(1)) if m else None


def cmd_kontrola(a):
    """Kontrolní řádky ruky po tréninku pro stránku výsledku: výřez, přepis čtenáře a čtení doladěného modelu,
    startovního modelu a TužkyOCR."""
    prace, ruka, kniha = Path(a.prace), ruka_ok(a.ruka), kniha_ok(a.kniha)
    d = prace / "ruce" / ruka / "kontrola"
    out = {"kniha": kniha, "ruka": ruka, "presnost": (cti_json(prace / "ruce" / ruka / "presnost.json", {}) or {}),
           "radky": []}

    def cti(p):
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    for png in sorted(d.glob("*.png")):
        rid = png.stem
        img, _ = jpeg_data(png)
        out["radky"].append({"id": rid, "img": img, "prepis": cti(d / f"{rid}.gt.txt"),
                             "model": cti(d / f"{rid}.model.txt"), "start": cti(d / f"{rid}.start.txt"),
                             "tuzka": cti(prace / "radky" / rid[:4] / f"{rid}.tz.txt")})
    pis(a.vystup, json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"kontrolní řádky ruky {ruka}: {len(out['radky'])}")
    return 0


# Kraje podle okresů (strom knih na webu); okresy jsou jména z RÚIAN jako v ciselniky/.
KRAJE = {
    "Hlavní město Praha": ["území Hlavního města Prahy"],
    "Středočeský": ["Benešov", "Beroun", "Kladno", "Kolín", "Kutná Hora", "Mělník", "Mladá Boleslav", "Nymburk",
                    "Praha-východ", "Praha-západ", "Příbram", "Rakovník"],
    "Jihočeský": ["České Budějovice", "Český Krumlov", "Jindřichův Hradec", "Písek", "Prachatice", "Strakonice",
                  "Tábor"],
    "Plzeňský": ["Domažlice", "Klatovy", "Plzeň-jih", "Plzeň-město", "Plzeň-sever", "Rokycany", "Tachov"],
    "Karlovarský": ["Cheb", "Karlovy Vary", "Sokolov"],
    "Ústecký": ["Děčín", "Chomutov", "Litoměřice", "Louny", "Most", "Teplice", "Ústí nad Labem"],
    "Liberecký": ["Česká Lípa", "Jablonec nad Nisou", "Liberec", "Semily"],
    "Královéhradecký": ["Hradec Králové", "Jičín", "Náchod", "Rychnov nad Kněžnou", "Trutnov"],
    "Pardubický": ["Chrudim", "Pardubice", "Svitavy", "Ústí nad Orlicí"],
    "Vysočina": ["Havlíčkův Brod", "Jihlava", "Pelhřimov", "Třebíč", "Žďár nad Sázavou"],
    "Jihomoravský": ["Blansko", "Brno-město", "Brno-venkov", "Břeclav", "Hodonín", "Vyškov", "Znojmo"],
    "Olomoucký": ["Jeseník", "Olomouc", "Prostějov", "Přerov", "Šumperk"],
    "Zlínský": ["Kroměříž", "Uherské Hradiště", "Vsetín", "Zlín"],
    "Moravskoslezský": ["Bruntál", "Frýdek-Místek", "Karviná", "Nový Jičín", "Opava", "Ostrava-město"],
}
KRAJ_OKRESU = {o: k for k, okresy in KRAJE.items() for o in okresy}
# Německy psaná kniha podle popisu (značky jazyka jako tools/ocr/kandidati.py a německé názvy matrik): na kurentu
# doladěný model zatím nevedl (CTENI-KNIHY.md, Jaké písmo).
NEMECKY = re.compile(r"německ|deutsch|kurent|taufbuch|trauungsbuch|sterbebuch|geburtsbuch|tauf-|trauungs-|sterbe-",
                     re.I)


def knihy_ke_cteni():
    """Matriky z Porta fontium a VČA starší než 100 let pro strom na webu: kraj, okres a fara podle tools/web.py."""
    import yaml
    import web
    fary, ruian = web.nacti_fary(), web.nacti_ruian()
    out = []
    for archiv in ARCHIVY:
        for p in sorted((KNIHY / archiv).glob("*/kniha.yaml")):
            d = p.parent
            meta = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            if str(meta.get("druh") or "matrika") != "matrika" or prilis_mlada(f"{archiv}/{d.name}"):
                continue
            _, jmeno = web.fara_knihy(archiv, d, meta)
            okres = ""
            if jmeno and web.klic_fary(jmeno) in fary:
                okres = fary[web.klic_fary(jmeno)][0]
            elif jmeno and len(ruian.get(web.klic_obce(jmeno), ())) == 1:
                okres = next(iter(ruian[web.klic_obce(jmeno)]))
            ocr = meta.get("ocr") or []
            dolad = any(str(o.get("soubor", "")).startswith("ocr-pp6") for o in (ocr if isinstance(ocr, list) else [ocr])
                        if isinstance(o, dict))
            roky = [int(r) for r in re.findall(r"(?<!\d)(1[0-9]{3})(?!\d)", str(meta.get("roky") or ""))]
            popis = f"{meta.get('nazev') or ''} {meta.get('obsah') or ''} {meta.get('poznamka') or ''}"
            out.append({"id": f"{archiv}/{d.name}", "nazev": str(meta.get("nazev") or d.name), "fara": jmeno or "",
                        "okres": okres, "kraj": KRAJ_OKRESU.get(okres, ""), "roky": str(meta.get("roky") or ""),
                        "od": min(roky) if roky else None, "nemecky": bool(NEMECKY.search(popis)),
                        "obsah": str(meta.get("obsah") or "")[:400], "url": str(meta.get("url") or ""),
                        "precteno": dolad})
    return out


def gh_api(cesta, token):
    req = urllib.request.Request(f"https://api.github.com/{cesta}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "matriky-index"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def stavy_z_githubu(repo, token):
    """[{issue, title, state, labels, stav}] issues se štítkem „čtu“ a jejich stav z komentáře workflow."""
    out = []
    for strana in range(1, 20):
        issues = gh_api(f"repos/{repo}/issues?labels=%C4%8Dtu&state=all&per_page=100&page={strana}", token)
        for i in issues:
            if i.get("pull_request"):
                continue
            stav = {}
            if i.get("comments"):
                kom = []
                for s in range(1, 20):
                    dalsi = gh_api(f"repos/{repo}/issues/{i['number']}/comments?per_page=100&page={s}", token)
                    kom += dalsi
                    if len(dalsi) < 100:
                        break
                stav, _ = stav_z_komentaru(kom)
            out.append({"issue": i["number"], "title": i.get("title") or "", "state": i.get("state"),
                        "labels": [x["name"] for x in i.get("labels") or []], "stav": stav})
        if len(issues) < 100:
            break
    return out


def cmd_web(a):
    """Data a stránka cesty 3 pro web indexu (GitHub Pages): cist.html, strom knih se stavem čtení, ruce hledající
    čtenáře, výsledky, podklady formulářů a kontrolní řádky z vydání podkladů, adresa prostředníka."""
    site = Path(a.site)
    (site / "data").mkdir(parents=True, exist_ok=True)
    if a.issues:
        issues = cti_json(a.issues, [])
    elif os.environ.get("GH_TOKEN"):
        issues = stavy_z_githubu(a.repo, os.environ["GH_TOKEN"])
    else:
        issues = []
    vydani = Path(a.vydani) if a.vydani else None
    knihy = knihy_ke_cteni()
    podle_id = {k["id"]: k for k in knihy}
    ruce, vysledky = [], []
    for i in issues:
        stav = i.get("stav") or {}
        kniha = stav.get("kniha") or next((m for m in re.findall(r"[a-z]+/[a-z0-9-]+", i.get("title") or "")
                                           if m in podle_id), None)
        if not kniha or kniha not in podle_id:
            continue
        k = podle_id[kniha]
        if i.get("state") == "open":
            if stav.get("priprava"):
                k["stav"] = "pripraveno"
            elif "připravit" in i.get("labels", []):
                k["stav"] = "pripravuje"
            else:
                k["stav"] = "ceka"
            k["issue"] = i["issue"]
        for r, info in sorted((stav.get("ruce") or {}).items()):
            if not RUKA.match(r):
                continue
            formular = asset(kniha, f"{r}-formular.json")
            if (i.get("state") == "open" and info.get("ladit") and info.get("doporuceni") != "bez tréninku"
                    and not info.get("prepis") and not info.get("vysledek")
                    and (vydani is None or (vydani / formular).exists())):
                ruce.append({"kniha": kniha, "ruka": r, "issue": i["issue"], "radku": info.get("radku", 0),
                             "useky": info.get("useky", ""), "formular": f"prepis/{formular}"})
            v, p = info.get("vysledek") or {}, info.get("prepis") or {}
            if p or v:
                kontrola = asset(kniha, f"{r}-kontrola.json")
                vysledky.append({
                    "kniha": kniha, "ruka": r, "issue": i["issue"], "prepsal": p.get("prepsal", ""),
                    "datum": p.get("datum", ""), "trenink": p.get("trenink"), "kontrola": p.get("kontrola"),
                    "stav": v.get("stav", "prijato" if p else ""), "cteni": v.get("cteni", ""),
                    "presnost": v.get("presnost") or {}, "radku": v.get("radku"),
                    "zverejneno": i.get("state") == "closed" or bool(k.get("precteno")),
                    "kontrolni": f"vysledky/{kontrola}" if vydani is not None and (vydani / kontrola).exists() else ""})
    pis(site / "data" / "cteni-knihy.json", json.dumps(knihy, ensure_ascii=False, separators=(",", ":")))
    pis(site / "data" / "cteni-ruce.json", json.dumps(ruce, ensure_ascii=False, separators=(",", ":")))
    pis(site / "data" / "cteni-vysledky.json", json.dumps(vysledky, ensure_ascii=False, separators=(",", ":")))
    relay = os.environ.get("CTENI_RELAY", "")
    pis(site / "data" / "cteni-config.json", json.dumps({
        "relay": relay if relay.startswith("https://") else "",
        "turnstile": os.environ.get("TURNSTILE_SITEKEY", ""), "repo": a.repo}))
    shutil.copy(INDEX / "web" / "cist.html", site / "cist.html")
    (site / "vzor").mkdir(exist_ok=True)
    for f in (INDEX / "tools" / "ocr" / "vzor").glob("*.png"):
        shutil.copy(f, site / "vzor" / f.name)
    if vydani is not None:
        for cil, vzor in (("prepis", "*-formular.json"), ("prepis", "*-snimky.json"), ("vysledky", "*-kontrola.json")):
            (site / cil).mkdir(exist_ok=True)
            for f in vydani.glob(vzor):
                shutil.copy(f, site / cil / f.name)
    print(f"cesta 3 na webu: {len(knihy)} knih ve stromu, {len(ruce)} rukou hledá čtenáře, {len(vysledky)} výsledků")
    return 0


# --- pull request -----------------------------------------------------------------------------------------------

def hotovo(stav):
    ruce = [i for i in stav.get("ruce", {}).values() if i.get("ladit")]
    return bool(ruce) and all((i.get("vysledek") or {}).get("stav") in ("zapsáno", "nevede", "bez tréninku")
                              for i in ruce)


def cmd_pr(a):
    stav = cti_json(a.stav, {})
    kniha = kniha_ok(stav.get("kniha", ""))
    ruce = stav.get("ruce", {})
    zapsane = [r for r, i in ruce.items() if (i.get("vysledek") or {}).get("stav") in ("zapsáno", "bez tréninku")]
    prepsane = [r for r, i in ruce.items() if i.get("prepis")]
    if zapsane:
        titul = f"{kniha}: čtení doladěným modelem (ruce {', '.join(zapsane)})"
    elif any(i.get("vysledek") for i in ruce.values()):
        titul = f"{kniha}: přepis řádků a pokus o doladění (ruce {', '.join(prepsane)})"
    else:
        titul = f"{kniha}: přepis řádků (ruce {', '.join(prepsane)}), trénink čeká"
    t = [f"Čtení knihy `{kniha}` z issue #{a.issue} (cesta 3 v CTENI-KNIHY.md, GitHub Actions). Řádky přepsali "
         "čtenáři ve formuláři `prepis.html`; trénink, kontrolu přesnosti a čtení udělal workflow `cteni-trenink.yml` "
         "(PP-OCRv6 doladěný krakenem na procesoru, řádky z rozložení TužkaOCR).", "",
         "| ruka | přepsal(a) | řádků trénink / kontrola | výsledek | přesnost znaků: doladěný / startovní / TužkaOCR |",
         "|---|---|---|---|---|"]
    for r, i in sorted(ruce.items()):
        p, v = i.get("prepis") or {}, i.get("vysledek") or {}
        if not p and not v:
            continue
        pr = v.get("presnost") or {}
        t.append(f"| {r} | {md(p.get('prepsal', '–'))} {p.get('datum', '')} | "
                 f"{p.get('trenink', '–')} / {p.get('kontrola', '–')} | {popis_vysledku(v) or 'trénink čeká'} | "
                 + (f"{procenta(pr.get('model'))} / {procenta(pr.get('start'))} / {procenta(pr.get('tz'))} %"
                    if pr else "–") + " |")
    t += ["", "Přepsané řádky jsou v `prepisy-radku.tsv` s polohou na snímku, pokusy o doladění v `doladeni.tsv`. "
          "Kontrola dat je v komentáři níže; přesnost znaků je měřená na kontrolních řádcích, které model při "
          "tréninku neviděl."]
    if hotovo(stav):
        t += ["", f"Closes #{a.issue}"]
    pis(Path(a.vystup) / "pr.md", "\n".join(t) + "\n")
    pis(Path(a.vystup) / "titul.txt", titul + "\n")
    vystup(hotovo="1" if hotovo(stav) else "0")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="prikaz", required=True)

    def p(jmeno, fn, *poz, **volby):
        s = sub.add_parser(jmeno)
        for x in poz:
            s.add_argument(x)
        for x, kw in volby.items():
            s.add_argument("--" + x.replace("_", "-"), **kw)
        s.set_defaults(fn=fn)
        return s

    p("kniha", cmd_kniha, "issue", "vystup")
    p("stav", cmd_stav, "komentare", "stav")
    p("stav-komentar", cmd_stav_komentar, "stav", "vystup", repo={"required": True})
    p("over-skeny", cmd_over_skeny, "skeny")
    p("kostra", cmd_kostra, "prace", "zip")
    p("rozbal", cmd_rozbal, "zip", "prace")
    p("sablony-pred", cmd_sablony_pred, "stara", "prace")
    p("sablony-po", cmd_sablony_po, "stara", "prace")
    p("priprava", cmd_priprava, "prace", "stav", "vystup", kniha={"required": True}, issue={"required": True},
      run={"required": True}, repo={"required": True},
      formulare={"action": "store_true", "help": "i podklady formulářů pro web (potřebuje Pillow)"})
    p("prepis", cmd_prepis, "komentar", "prace", "stav", "vystup", kniha={"required": True},
      issue={"required": True}, repo={"required": True},
      soubor={"nargs": "+", "help": "místní soubor místo přílohy (zkouška mimo GitHub)"})
    p("plan", cmd_plan, "stav", "vystup")
    p("trenuj", cmd_trenuj, "stav", "ruka", "prace", "vystup", kniha={"required": True},
      bez_treninku={"action": "store_true"}, soubor={"help": "místní soubor místo přílohy (zkouška mimo GitHub)"},
      komentar={"help": "komentář s vloženým přepisem (JSON z API), když přepis přišel z formuláře na webu"},
      epochy={"type": int, "help": "počet epoch tréninku (výchozí jako ocr.py dokonci)"})
    p("formular", cmd_formular, "prace", "ruka", "vystup", kniha={"required": True})
    p("kontrola", cmd_kontrola, "prace", "ruka", "vystup", kniha={"required": True})
    p("web", cmd_web, "site", repo={"required": True}, vydani={"help": "složka se staženým vydáním podkladů"},
      issues={"help": "stav issues ze souboru místo z API (zkouška)"})
    p("vysledky", cmd_vysledky, "stav", "slozka", "vystup", issue={"required": True}, run={"required": True},
      repo={"required": True})
    p("pr", cmd_pr, "stav", "vystup", issue={"required": True}, repo={"required": True})
    a = ap.parse_args()
    try:
        sys.exit(a.fn(a))
    except Chyba as e:
        print(f"chyba: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
