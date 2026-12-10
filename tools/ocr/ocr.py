"""Čtení celé knihy modely doladěnými na jednotlivé ruce (písaře): hlavní příkaz, který spojuje kroky do bloků.

    python tools/ocr/ocr.py over                         prostředí: Python, TužkaOCR, kraken, překladač, model
    python tools/ocr/ocr.py priprav <archiv/kniha>       stažení, řádky, úseky písařů, podklady k přepisu
    python tools/ocr/ocr.py archy <archiv/kniha> <ruka>  znovu podklady ruky (po opravě useky.tsv); hotový přepis
                                                         nepřepíše, s --znovu ho uloží vedle
    python tools/ocr/ocr.py uloz <archiv/kniha> <ruka> --prepsal <kdo>
                                                         přepis ruky do indexu (prepisy-radku.tsv, zápisy do
                                                         precteno.tsv) bez tréninku
    python tools/ocr/ocr.py dokonci <archiv/kniha> <ruka> --prepsal <kdo>
                                                         přepis do indexu, trénink, kontrola přesnosti, čtení
                                                         úseků, zápis do indexu
    python tools/ocr/ocr.py dokonci <archiv/kniha> <ruka> --bez-treninku
                                                         čtení úseků startovním modelem (ruka s doporučením
                                                         „bez tréninku“ v shoda.tsv), zápis do indexu
    python tools/ocr/ocr.py stav <archiv/kniha>

Mezi bloky pracuje člověk nebo Claude: po „priprav“ zkontroluje úseky (useky.html, oprava v useky.tsv) a přepíše
řádky ruky (ruce/<ruka>/prepis.html nebo arch_*.jpg do prepis.tsv); ruku s doporučením „bez tréninku“ v shoda.tsv
(startovní model ji čte shodně s TužkouOCR) nepřepisuje a přečte ji dokonci --bez-treninku. Pracovní složka knihy je
~/matriky-ocr/<archiv>/<kniha> (jinak --prace nebo OCR_PRACE); v indexu z ní končí jen ocr-<čtení>.tsv,
stranky-<čtení>.tsv a položka v kniha.yaml. Každý blok jde přerušit a spustit znovu, hotové kroky přeskočí.
Startovní model: --model, OCR_START_MODEL, jinak <pracovní kořen>/modely/start.safetensors.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import (INDEX, OCR, Stav, bez_uspani, otisk, prace, python_pro, spust, volne_jmeno,  # noqa: E402
                      zapis_doladeni)


def koren(a):
    return Path(a.prace or os.environ.get("OCR_PRACE") or Path.home() / "matriky-ocr")


def start_model(a):
    m = Path(a.model or os.environ.get("OCR_START_MODEL") or koren(a) / "modely" / "start.safetensors")
    if not m.exists():
        sys.exit(f"startovní model {m} neexistuje (instalační skript ho stáhne; jinak --model <soubor.safetensors>)")
    return m


def verze(cast, balik):
    r = subprocess.run([python_pro(cast), "-c", f"import importlib.metadata as m; print(m.version('{balik}'))"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


def over(a):
    ok = True
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    for cast, balik in (("tuzka", "tuzkaocr"), ("kraken", "kraken"), ("kraken", "torch")):
        v = verze(cast, balik)
        print(f"  {balik:9s} {v or 'CHYBÍ'}" + (f"  ({python_pro(cast)})" if os.environ.get(f"OCR_PYTHON_{cast.upper()}")
                                              else ""))
        ok &= bool(v)
    r = subprocess.run([python_pro("kraken"), str(OCR / "kraken_krok.py"), "prekladac"], capture_output=True, text=True)
    prekl = r.stdout.strip() == "ok"
    print(f"  překladač C++ (jen trénink): {'ano' if prekl else 'CHYBÍ – trénink nepůjde, čtení ano'}")
    m = Path(a.model or os.environ.get("OCR_START_MODEL") or koren(a) / "modely" / "start.safetensors")
    print(f"  startovní model: {m if m.exists() else 'CHYBÍ (' + str(m) + ')'}")
    ok &= m.exists()
    if ok:
        r = subprocess.run([python_pro("kraken"), str(OCR / "zkouska.py"), str(m)], env=dict(os.environ, PYTHONUTF8="1"))
        r2 = subprocess.run([python_pro("tuzka"), str(OCR / "zkouska.py"), "--tuzka"],
                            env=dict(os.environ, PYTHONUTF8="1"))
        ok &= r.returncode == 0 and r2.returncode == 0
    print("prostředí je připravené" if ok else "prostředí není kompletní, viz výše")
    sys.exit(0 if ok else 1)


def priprav(a):
    d = prace(a.kniha, koren(a))
    stav = Stav(d)
    skeny = d / "skeny"
    args = [a.kniha, skeny, "--sirka", a.sirka] + (["--snimky", a.snimky] if a.snimky else []) \
        + (["--kod", a.kod] if a.kod else []) + (["--sign", a.sign] if a.sign else [])
    if a.bez_stazeni:
        if not any(skeny.glob("*.jpg")):
            sys.exit(f"ve {skeny} nejsou žádné skeny (<snímek>.jpg)")
        stav["stazeno"] = True
    if not stav["stazeno"]:
        spust("kraken", "stahni.py", *args)
        stav["stazeno"] = True
    if not stav["radky"]:
        with bez_uspani("řádky"):
            spust("tuzka", "radky.py", skeny, d / "radky")
        stav["radky"] = True
    if not stav["useky"] or a.znovu:
        spust("tuzka", "useky.py", d, "--lambda", a.lam, "--min-radku", a.min_radku, *precteno(a.kniha))
        stav["useky"] = True
        stav["shoda"] = False
    m = Path(a.model or os.environ.get("OCR_START_MODEL") or koren(a) / "modely" / "start.safetensors")
    if not stav["shoda"] and m.exists():
        spust("kraken", "shoda.py", d, m)
        stav["shoda"] = True
    import csv
    ruce = sorted({u["ruka"] for u in csv.DictReader(open(d / "useky.tsv", encoding="utf-8"), delimiter="\t")
                   if u["ladit"] == "ano"})
    for r in ruce:
        if not (d / "ruce" / r / "prepis.tsv").exists():
            spust("tuzka", "archy.py", d, r, *precteno(a.kniha))
    stav["ruce"] = ruce
    bez = sorted(bez_treninku(d) & set(ruce))
    dolad = [r for r in ruce if r not in bez]
    print(f"\nhotovo: {d}\n1. zkontrolujte úseky v useky.html (opravy v useky.tsv, pak 'ocr.py archy' pro změněné ruce)"
          f"\n2. přepište řádky rukou {', '.join(dolad) or '(žádná)'}: ruce/<ruka>/prepis.html "
          f"nebo arch_*.jpg do prepis.tsv\n3. ocr.py dokonci {a.kniha} <ruka> --prepsal <kdo>"
          + (f"\nruce {', '.join(bez)} čte startovní model shodně s TužkouOCR (shoda.tsv), bez přepisu: "
             f"ocr.py dokonci {a.kniha} <ruka> --bez-treninku" if bez else ""))


def bez_treninku(d):
    """Ruce, které podle shoda.tsv stačí přečíst startovním modelem."""
    import csv
    p = d / "shoda.tsv"
    if not p.exists():
        return set()
    return {r["ruka"] for r in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")
            if r["doporuceni"] == "bez tréninku"}


def precteno(kniha):
    p = INDEX / "knihy" / kniha / "precteno.tsv"
    return ["--precteno", p] if p.exists() else []


def archy(a):
    d = prace(a.kniha, koren(a))
    spust("tuzka", "archy.py", d, a.ruka, "--trenink", a.trenink, "--kontrola", a.kontrola, *precteno(a.kniha),
          *(["--znovu"] if a.znovu else []))


def cist_a_zapsat(a, d, model, nazev, *volby):
    """Přečte úseky ruky modelem a zapíše čtení do indexu (ocr-<název>.tsv, položka v kniha.yaml), pak kontrola."""
    import csv
    useky = [u for u in csv.DictReader(open(d / "useky.tsv", encoding="utf-8"), delimiter="\t") if u["ruka"] == a.ruka]
    snimky = sorted({s for u in useky for s in range(int(u["od"][:4]), int(u["do"][:4]) + 1)})
    slozky = [d / "radky" / f"{s:04d}" for s in snimky if (d / "radky" / f"{s:04d}").exists()]
    with bez_uspani("čtení"):
        spust("kraken", "kraken_krok.py", "cti", model, a.ruka, *slozky, "--procesu", a.procesu)
    spust("tuzka", "do_indexu.py", d, a.ruka, a.kniha, nazev, "--start", start_model(a),
          "--kraken", verze("kraken", "kraken") or "?", "--tuzka", verze("tuzka", "tuzkaocr") or "?", *volby)
    subprocess.run([sys.executable, str(INDEX / "tools/kontrola.py"), "--zmeny", "HEAD"], cwd=INDEX,
                   env=dict(os.environ, PYTHONUTF8="1"))


def pokus(a, d, vysledek, cteni="", poznamka=""):
    """Zapíše pokus o ruku do doladeni.tsv knihy (i neúspěšný), aby další čtenář věděl, co se zkoušelo."""
    import csv
    from datetime import date
    ruka = d / "ruce" / a.ruka
    useky = [u for u in csv.DictReader(open(d / "useky.tsv", encoding="utf-8"), delimiter="\t") if u["ruka"] == a.ruka]
    pj = ruka / "presnost.json"
    p = json.loads(pj.read_text(encoding="utf-8")) if pj.exists() else {}
    pr = p.get("presnost", {})
    jina = "; ".join(f"{k} {v}" for k, v in pr.items() if k not in ("model", "start", "tz"))
    zapis_doladeni(a.kniha, {
        "datum": date.today().isoformat(), "ruka": a.ruka,
        "useky": "; ".join(f"{u['od'][:4].lstrip('0')}{u['od'][4]}–{u['do'][:4].lstrip('0')}{u['do'][4]}" for u in useky),
        "trenink": len(list((ruka / "trenink").glob("*.gt.txt"))) if vysledek != "bez tréninku" else "",
        "kontrola": p.get("radku", ""), "doladeny": "" if vysledek == "bez tréninku" else pr.get("model", ""),
        "startovni": pr.get("start", ""), "tuzka": pr.get("tz", ""), "jina_cteni": jina,
        "naskok": "" if vysledek == "bez tréninku" else p.get("naskok", ""), "vysledek": vysledek, "cteni": cteni,
        "start": otisk(start_model(a)), "prepsal": a.prepsal or "", "poznamka": poznamka})


def uloz_prepis(a, d):
    """Přepis ruky do indexu ještě před tréninkem: řádky do prepisy-radku.tsv, celé zápisy ze zapisy.tsv do
    precteno.tsv. Přepis je nejdražší část postupu a nesmí se ztratit, ani když trénink nebo měření nedoběhne."""
    from prepisy import SOUBOR, uloz
    radku, zapisu = uloz(d, a.ruka, a.kniha, a.prepsal)
    print(f"{SOUBOR}: přidáno {radku[0]} přepsaných řádků" + (f", {radku[1]} už tam bylo" if radku[1] else "")
          + (f"; precteno.tsv: přidáno {zapisu[0]} zápisů ze zapisy.tsv" if zapisu[0] else ""))


def treba_trenovat(ruka, model):
    """Doladit znovu, jen když model chybí nebo se změnil přepis, na kterém se trénoval. Čas souboru nestačí:
    prepis.tsv rozbalený ze zipu z issue nese místní čas čtenáře, v jiném časovém pásmu i budoucí."""
    if not model.exists():
        return True
    zaznam = ruka / "model.prepis"
    if zaznam.exists():
        return zaznam.read_text(encoding="utf-8").strip() != otisk(ruka / "prepis.tsv")
    return (ruka / "prepis.tsv").stat().st_mtime > model.stat().st_mtime


def dokonci(a):
    d = prace(a.kniha, koren(a))
    ruka = d / "ruce" / a.ruka
    if a.bez_treninku:
        nazev = volne_jmeno(a.kniha, a.nazev or f"pp6start-{Path(a.kniha).name[:12].lower()}-{a.ruka}")
        cist_a_zapsat(a, d, start_model(a), nazev, "--bez-treninku")
        import csv
        shoda = {r["ruka"]: r["shoda"] for r in csv.DictReader(open(d / "shoda.tsv", encoding="utf-8"), delimiter="\t")} \
            if (d / "shoda.tsv").exists() else {}
        pokus(a, d, "bez tréninku", f"ocr-{nazev}.tsv",
              f"shoda startovního modelu s TužkouOCR {shoda[a.ruka]} %" if shoda.get(a.ruka) else "")
        Stav(d)[f"ruka {a.ruka}"] = {"nazev": nazev, "bez_treninku": True}
        print(f"\nhotovo: čtení ruky {a.ruka} startovním modelem je v knihy/{a.kniha}/ocr-{nazev}.tsv; zkontrolujte "
              "a pošlete pull request")
        return
    if not a.prepsal:
        sys.exit("chybí --prepsal <kdo přepsal řádky> (nebo --bez-treninku)")
    if not (ruka / "prepis.tsv").exists():
        sys.exit(f"chybí {ruka / 'prepis.tsv'}; nejdřív ocr.py priprav a přepis řádků")
    uloz_prepis(a, d)
    model = ruka / "model.safetensors"
    start = start_model(a)
    if treba_trenovat(ruka, model):
        with bez_uspani("trénink"):
            spust("kraken", "kraken_krok.py", "trenuj", ruka, start, "--epochy", a.epochy)
        (ruka / "model.prepis").write_text(otisk(ruka / "prepis.tsv") + "\n", encoding="utf-8")
    spust("kraken", "kraken_krok.py", "cti", model, "model", ruka / "kontrola", "--procesu", "1")
    spust("kraken", "kraken_krok.py", "cti", start, "start", ruka / "kontrola", "--procesu", "1")
    # nové doladění téže ruky (lepší model, jiné řádky) se zapíše vedle starého a musí vést i před ním
    nazev = volne_jmeno(a.kniha, a.nazev or f"pp6-{Path(a.kniha).name[:12].lower()}-{a.ruka}")
    r = subprocess.run([python_pro("tuzka"), str(OCR / "presnost.py"), str(d), a.ruka, "--index",
                        str(INDEX / "knihy" / a.kniha), "--min-naskok", str(a.min_naskok), "--vynech", nazev],
                       env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode == 3 and not a.presto:
        pokus(a, d, "nevede")
        p = json.loads((ruka / "presnost.json").read_text(encoding="utf-8"))["presnost"]
        start_vede = p.get("start", 0) >= max(v for c, v in p.items() if c != "model")
        sys.exit("model nevede (zapsáno do doladeni.tsv a prepisy-radku.tsv, commitněte je); zkuste jiné řádky "
                 "tréninku (ocr.py archy) "
                 "nebo ruku nechte PERO a Tužce"
                 + (f"; startovní model tu čte nejlépe z ostatních ({p['start']} %), jeho čtení zapíše "
                    f"ocr.py dokonci {a.kniha} {a.ruka} --bez-treninku" if start_vede else ""))
    if r.returncode not in (0, 3):
        sys.exit("měření přesnosti selhalo")
    cist_a_zapsat(a, d, model, nazev, "--prepsal", a.prepsal, "--epochy", a.epochy)
    pokus(a, d, "zapsáno" if r.returncode == 0 else "zapsáno, ač nevede (--presto)", f"ocr-{nazev}.tsv")
    Stav(d)[f"ruka {a.ruka}"] = {"nazev": nazev, **json.loads((ruka / "presnost.json").read_text(encoding="utf-8"))}
    print(f"\nhotovo: čtení ruky {a.ruka} je v knihy/{a.kniha}/ocr-{nazev}.tsv; zkontrolujte a pošlete pull request")


def stav(a):
    d = prace(a.kniha, koren(a))
    print(json.dumps(Stav(d).data, ensure_ascii=False, indent=1))
    for r in sorted((d / "ruce").glob("*")) if (d / "ruce").exists() else []:
        hotovo = [n for n in ("prepis.tsv", "model.safetensors", "presnost.json") if (r / n).exists()]
        print(f"ruka {r.name}: {', '.join(hotovo) or 'nic'}")


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--prace", help="pracovní kořen (výchozí ~/matriky-ocr nebo OCR_PRACE)")
ap.add_argument("--model", help="startovní model .safetensors")
sub = ap.add_subparsers(dest="prikaz", required=True)
p = sub.add_parser("over")
p.set_defaults(fn=over)
p = sub.add_parser("priprav")
p.add_argument("kniha")
p.add_argument("--snimky")
p.add_argument("--sirka", type=int, default=2400)
p.add_argument("--kod")
p.add_argument("--sign")
p.add_argument("--lambda", dest="lam", type=float, default=3000)
p.add_argument("--min-radku", type=int, default=400)
p.add_argument("--znovu", action="store_true", help="znovu rozdělit na úseky (přepíše useky.tsv)")
p.add_argument("--bez-stazeni", action="store_true",
               help="skeny už jsou v <prace>/skeny (stažené ručně nebo v prohlížeči), nestahovat")
p.set_defaults(fn=priprav)
p = sub.add_parser("archy")
p.add_argument("kniha")
p.add_argument("ruka")
p.add_argument("--trenink", type=int, default=50)
p.add_argument("--kontrola", type=int, default=20)
p.add_argument("--znovu", action="store_true",
               help="nové řádky i přes rozpracovaný přepis (ten se uloží vedle jako prepis-<čas>.tsv)")
p.set_defaults(fn=archy)
p = sub.add_parser("uloz", help="přepis ruky do indexu bez tréninku (dokonci to dělá samo na začátku)")
p.add_argument("kniha")
p.add_argument("ruka")
p.add_argument("--prepsal", required=True)
p.set_defaults(fn=lambda a: uloz_prepis(a, prace(a.kniha, koren(a))))
p = sub.add_parser("dokonci")
p.add_argument("kniha")
p.add_argument("ruka")
p.add_argument("--prepsal", help="kdo přepsal řádky: jméno nebo model Clauda (claude-opus-5-5/xhigh)")
p.add_argument("--bez-treninku", action="store_true",
               help="nedolaďovat: přečíst úseky ruky startovním modelem (ruka s doporučením „bez tréninku“ v shoda.tsv)")
p.add_argument("--nazev", help="název čtení v indexu (výchozí pp6-<kniha>-<ruka>)")
p.add_argument("--epochy", type=int, default=20)
p.add_argument("--procesu", type=int, default=2)
p.add_argument("--min-naskok", type=float, default=2.0,
               help="o kolik bodů přesnosti znaků musí doladěný model vést před ostatními čteními (výchozí 2)")
p.add_argument("--presto", action="store_true", help="zapsat čtení, i když model nevede")
p.set_defaults(fn=dokonci)
p = sub.add_parser("stav")
p.add_argument("kniha")
p.set_defaults(fn=stav)
a = ap.parse_args()
a.fn(a)
