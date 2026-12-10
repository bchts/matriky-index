"""Přepis ruky do indexu: řádky do knihy/<archiv>/<kniha>/prepisy-radku.tsv (text řádku s polohou na snímku) a celé
zápisy, které přepisující při přepisu vypsal (ruce/<ruka>/zapisy.tsv), do precteno.tsv. Z řádků jde model kdykoli
doladit znovu (i jiný, lepší startovní model): snímek se stáhne z archivu a řádek vyřízne podle polohy. Výřezy samotné
do indexu nepatří.

    python prepisy.py <pracovní složka knihy> <ruka> <archiv/kniha> --prepsal <kdo>

Bere řádky z ruce/<ruka>/prepis.tsv kromě vyřazených, prázdných a nezkontrolovaných návrhů („návrh: …“); polohy
z radky/*/radky.json. Opravený přepis téhož řádku téže ruky nahradí dřívější text; zápis, který už v precteno.tsv je
(stejný snímek, datum, typ a kdo četl), se znovu nepřidá. ocr.py dokonci to volá samo hned na začátku, takže přepis
zůstane v indexu, i když trénink nedoběhne nebo model nevede.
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
HLAVICKA_PRECTENO = ["snimek", "datum", "typ", "obec", "osoby", "ostatni", "jistota", "cetl", "odkaz", "text"]
POZNAMKA_ZAPISU = "jen řádky vybrané k tréninku modelu"


def poloha(r):
    """Klíč řádku: snímek, strana, poloha a ruka; text se smí opravit."""
    return str(r[0]), r[2], str(r[3]), str(r[4]), r[12]


def bez_data(kdo):
    return " ".join(c for c in kdo.split() if not (len(c) == 10 and c[4] == "-" and c[:4].isdigit()))


def zapis(kniha, radky):
    """Zapíše řádky (seznamy podle HLAVICKA) do prepisy-radku.tsv knihy; vrací (přidáno nebo opraveno, beze změny).
    Řádek téže ruky na téže poloze od téhož přepisujícího nahradí dřívější text."""
    p = INDEX / "knihy" / kniha / SOUBOR
    stare = []
    if p.exists():
        with open(p, encoding="utf-8", newline="") as f:
            stare = [r for r in list(csv.reader(f, delimiter="\t"))[1:] if any(r)]
    podle_polohy = {(poloha(r), bez_data(r[13])): i for i, r in enumerate(stare) if len(r) >= 14}
    zmeneno = beze_zmeny = 0
    for r in radky:
        r = [str(c) for c in r]
        i = podle_polohy.get((poloha(r), bez_data(r[13])))
        if i is None:
            stare.append(r)
            podle_polohy[(poloha(r), bez_data(r[13]))] = len(stare) - 1
            zmeneno += 1
        elif stare[i][9:12] != r[9:12] or stare[i][14:15] != r[14:15]:
            stare[i] = r
            zmeneno += 1
        else:
            beze_zmeny += 1
    if zmeneno:
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
            w.writerow(HLAVICKA)
            w.writerows(stare)
    return zmeneno, beze_zmeny


def nacti_prepis(prace, ruka):
    """Platné řádky prepis.tsv: bez vyřazených, prázdných a nezkontrolovaných návrhů."""
    vysl = []
    for r in csv.DictReader(open(Path(prace) / "ruce" / ruka / "prepis.tsv", encoding="utf-8"), delimiter="\t"):
        text = " ".join((r.get("text") or "").split())
        pozn = " ".join((r.get("poznamka") or "").split())
        if text and (r.get("vyradit") or "").strip().lower() not in ("ano", "1", "x") and not pozn.startswith("návrh:"):
            vysl.append({**r, "text": text, "poznamka": pozn})
    return vysl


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
    vysl = []
    for r in nacti_prepis(prace, ruka):
        g = radky.get(r["radek"])
        if g is None:
            sys.exit(f"řádek {r['radek']} z přepisu ruky {ruka} není v radky/*/radky.json; rozložení stran se od "
                     f"přepisu změnilo")
        w, h = rozmery[g["snimek"]]
        vysl.append([g["snimek"], soubory[g["snimek"]], g["strana"], g["x0"], g["top"], g["x1"] - g["x0"],
                     g["bottom"] - g["top"], w, h, r["text"], (r.get("jistota") or "").strip(), r["ucel"], ruka,
                     prepsal, r["poznamka"]])
    return vysl


def zapisy_do_precteno(prace, ruka, kniha, cetl):
    """Celé zápisy ze zapisy.tsv (vypisuje je přepisující, viz zadani-prepisu.md) do precteno.tsv knihy, s doslovným
    textem složeným z přepsaných řádků (konce řádků |). Vrací (přidáno, už tam bylo)."""
    zdroj = Path(prace) / "ruce" / ruka / "zapisy.tsv"
    if not zdroj.exists():
        return 0, 0
    prepis = {r["radek"]: r["text"] for r in nacti_prepis(prace, ruka)}
    p = INDEX / "knihy" / kniha / "precteno.tsv"
    obsah = p.read_bytes().decode("utf-8") if p.exists() else "\t".join(HLAVICKA_PRECTENO) + "\n"
    konec = "\r\n" if "\r\n" in obsah else "\n"
    hlavicka, _, telo = obsah.partition(konec)
    znami = {(c[0], c[1], c[2], bez_data(c[7])) for c in (r.split("\t") for r in telo.split(konec)) if len(c) >= 8}
    nove = []
    for z in csv.DictReader(open(zdroj, encoding="utf-8"), delimiter="\t"):
        if (z["snimek"], z["datum"], z["typ"], bez_data(cetl)) in znami:
            continue
        ids = [i.strip() for i in (z.get("radky") or "").split(",") if i.strip()]
        # text z přepsaných řádků; když některý chybí (vyřazený), platí text, který vypsal přepisující
        text = ("|".join(prepis[i] for i in ids) if ids and all(i in prepis for i in ids)
                else " ".join((z.get("text") or "").split()))
        ostatni = " ".join((z.get("ostatni") or "").split())
        if POZNAMKA_ZAPISU not in ostatni:
            ostatni = f"{ostatni}; {POZNAMKA_ZAPISU}" if ostatni else POZNAMKA_ZAPISU
        nove.append([z["snimek"], z["datum"], z["typ"], z.get("obec") or "", " ".join((z.get("osoby") or "").split()),
                     ostatni, "nízká", cetl, "", text])
    if not nove:
        return 0, 0
    if hlavicka.split("\t") == HLAVICKA_PRECTENO[:-1]:
        hlavicka = "\t".join(HLAVICKA_PRECTENO)
    if not telo.endswith(konec) and telo:
        telo += konec
    telo += "".join("\t".join(r).rstrip("\t") + konec for r in nove)
    p.write_bytes((hlavicka + konec + telo).encode("utf-8"))
    return len(nove), 0


def s_datem(prepsal, prepis):
    # datum přepisu, ne zápisu do indexu: soubor prepis.tsv se po přepisu už nemění
    if bez_data(prepsal) != " ".join(prepsal.split()):
        return prepsal
    return f"{prepsal} {date.fromtimestamp(Path(prepis).stat().st_mtime).isoformat()}"


def uloz(prace, ruka, kniha, prepsal):
    """Řádky i zápisy přepisu ruky do indexu; vrací ((řádky přidané, beze změny), (zápisy přidané, už byly))."""
    kdo = s_datem(prepsal, Path(prace) / "ruce" / ruka / "prepis.tsv")
    return zapis(kniha, z_prace(prace, ruka, kniha, kdo)), zapisy_do_precteno(prace, ruka, kniha, kdo)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("prace")
    ap.add_argument("ruka")
    ap.add_argument("kniha")
    ap.add_argument("--prepsal", required=True, help="kdo řádky přepsal, jako cetl v precteno.tsv")
    a = ap.parse_args()
    (radku, stejnych), (zapisu, _) = uloz(a.prace, a.ruka, a.kniha, a.prepsal)
    print(f"{SOUBOR}: přidáno nebo opraveno {radku} přepsaných řádků ruky {a.ruka}"
          + (f", {stejnych} beze změny" if stejnych else "") + f"; precteno.tsv: přidáno {zapisu} zápisů")
