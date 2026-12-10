"""Zkouška tools/cteni_issue.py bez GitHubu a bez OCR: umělá příprava knihy, převzetí dobrého i vadného přepisu,
šablony z dřívější přípravy, plán tréninku, výsledky a popis pull requestu. Kniha testy/cteni-zkouska vznikne
v indexu jen dočasně a na konci se smaže.

    python tools/zkouska_cteni_issue.py [--nechat]
"""
import argparse
import base64
import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INDEX = Path(__file__).resolve().parent.parent
SKRIPT = INDEX / "tools" / "cteni_issue.py"
KNIHA = "testy/cteni-zkouska"
REPO = "nekdo/matriky-index"

ap = argparse.ArgumentParser()
ap.add_argument("--nechat", action="store_true", help="nemazat zkušební knihu a pracovní složku")
a = ap.parse_args()

tmp = Path(tempfile.mkdtemp(prefix="cteni-zkouska-"))
kniha_dir = INDEX / "knihy" / KNIHA
prace = tmp / "prace" / KNIHA
chyby = []


def over(podminka, popis):
    print(("ok   " if podminka else "CHYBA ") + popis)
    if not podminka:
        chyby.append(popis)


def spust(*args, ocekavany=0):
    hodnoty = tmp / "hodnoty.env"
    hodnoty.write_text("", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
    env.update(PYTHONUTF8="1", CTENI_HODNOTY=str(hodnoty))
    r = subprocess.run([sys.executable, "-I", str(SKRIPT), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", env=env)
    if r.returncode != ocekavany:
        print(r.stdout, r.stderr)
    over(r.returncode == ocekavany, f"{args[0]}: návratový kód {r.returncode} (čekán {ocekavany})")
    vysl = {}
    for radek in hodnoty.read_text(encoding="utf-8").splitlines():
        k, _, v = radek.partition("=")
        vysl[k] = v
    return vysl


def pis_tsv(p, hlavicka, radky):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\t".join(hlavicka) + "\n" + "".join("\t".join(map(str, r)) + "\n" for r in radky),
                 encoding="utf-8")


def priprav_umelou_knihu(d):
    """Pracovní složka jako po ocr.py priprav: 8 snímků po 2 stranách a 15 řádcích, ruce r1 (k doladění),
    r2 (bez tréninku) a r3 (málo řádků)."""
    for sn in range(1, 9):
        radky = []
        for strana, x0 in (("L", 100), ("R", 1300)):
            for i in range(15):
                radky.append({"id": f"{sn:04d}{strana}_{i:02d}", "snimek": sn, "strana": strana, "y": 100 + i * 60,
                              "x0": x0, "x1": x0 + 900, "top": 70 + i * 60, "bottom": 130 + i * 60, "sirka": 900,
                              "styl": [0.1] * 8})
        p = d / "radky" / f"{sn:04d}" / "radky.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"soubor": f"{sn:04d}", "w": 2400, "h": 1800, "radky": radky}), encoding="utf-8")
    pis_tsv(d / "useky.tsv", ["usek", "ruka", "od", "do", "radku", "roky", "ladit"],
            [[1, "r1", "0001L_00", "0005R_14", 150, "", "ano"], [2, "r2", "0006L_00", "0008L_14", 75, "", "ano"],
             [3, "r3", "0008R_00", "0008R_14", 15, "", "ne"]])
    pis_tsv(d / "shoda.tsv", ["ruka", "snimky", "radku", "shoda", "doporuceni"],
            [["r1", "1,3,5", 90, "72.5", "doladit"], ["r2", "6,7,8", 60, "88.0", "bez tréninku"]])
    (d / "stav.json").write_text('{"stazeno": true, "radky": true, "useky": true}', encoding="utf-8")
    sablona = [[f"{sn:04d}{st}_{i:02d}", "trenink"] for sn in (1, 3, 5) for st in "LR" for i in range(15)][:50] + \
        [[f"{sn:04d}L_{i:02d}", "kontrola"] for sn in (2, 4) for i in range(10)]
    pis_tsv(d / "ruce" / "r1" / "prepis.tsv", ["radek", "ucel", "text", "jistota", "vyradit", "poznamka"],
            [r + ["", "", "", ""] for r in sablona])
    pis_tsv(d / "ruce" / "r2" / "prepis.tsv", ["radek", "ucel", "text", "jistota", "vyradit", "poznamka"],
            [[f"0006L_{i:02d}", "trenink", "", "", "", ""] for i in range(15)])
    (d / "ruce" / "r1" / "prepis.html").write_text("<!doctype html>", encoding="utf-8")
    (d / "useky.html").write_text("<!doctype html>", encoding="utf-8")
    from PIL import Image
    (d / "skeny").mkdir(exist_ok=True)
    for sn in range(1, 9):
        Image.new("L", (2400, 1800), 230).save(d / "skeny" / f"{sn:04d}.jpg")
        for strana in "LR":
            for i in range(15):
                Image.new("L", (900, 80), 200).save(d / "radky" / f"{sn:04d}" / f"{sn:04d}{strana}_{i:02d}.png")
    pis_tsv(d / "ruce" / "r1" / "napovedy.tsv", ["snimek", "datum", "osoby"], [["1L", "1701-02-03", "Jan Novák"]])
    return sablona


def prepis_soubor(p, sablona, uprav=None):
    radky = [[rid, ucel, f"Pokrztien gest Jan Syn {i}", "jistá", "", ""] for i, (rid, ucel) in enumerate(sablona)]
    if uprav:
        uprav(radky)
    pis_tsv(p, ["radek", "ucel", "text", "jistota", "vyradit", "poznamka"], radky)
    return p


def komentar(telo, kid=1, login="ctenar-1"):
    p = tmp / f"komentar-{kid}.json"
    p.write_text(json.dumps({"id": kid, "body": telo, "user": {"login": login},
                             "updated_at": "2026-12-11T10:00:00Z"}), encoding="utf-8")
    return p


try:
    if kniha_dir.exists():
        shutil.rmtree(kniha_dir)
    kniha_dir.mkdir(parents=True)
    (kniha_dir / "kniha.yaml").write_text('archiv: "testy"\nkniha: "cteni-zkouska"\nnazev: "Zkouška cteni_issue"\n'
                                          'roky: "1700–1710"\nimport:\n  prefix: "cz"\n', encoding="utf-8")
    sablona = priprav_umelou_knihu(prace)

    # kniha z issue
    def issue(titul, telo=""):
        p = tmp / "issue.json"
        p.write_text(json.dumps({"title": titul, "body": telo}), encoding="utf-8")
        return p
    v = spust("kniha", issue("Čtu: vca/62112025"), tmp)
    over(v.get("kniha") == "vca/62112025" and v.get("archiv") == "vca", "kniha z názvu issue")
    v = spust("kniha", issue("Čtu: Deštné", "https://aron.vychodoceskearchivy.cz/apu/62112025-c223-45e1-930d-5bba354316cc"), tmp)
    over(v.get("kniha") == "vca/62112025", "kniha z odkazu na ARON v textu issue")
    v = spust("kniha", issue("Čtu: testy/cteni-zkouska"), tmp, ocekavany=1)
    over(v.get("ok") == "0" and "nestáhnou" in (tmp / "chyba.md").read_text(encoding="utf-8"),
         "archiv, který skripty nestáhnou, se odmítne")
    v = spust("kniha", issue("Čtu: nějaká kniha"), tmp, ocekavany=1)
    over("Čtu: <archiv>/<kniha>" in (tmp / "chyba.md").read_text(encoding="utf-8"), "issue bez knihy: návod k názvu")
    v = spust("kniha", issue("Čtu: vca/62112025 a vca/0484f35a"), tmp, ocekavany=1)
    over("víc knih" in (tmp / "chyba.md").read_text(encoding="utf-8"), "dvě knihy v názvu se odmítnou")
    v = spust("kniha", issue("Čtu: vca/62112025; rm -rf / `id` $(id)"), tmp)
    over(v.get("kniha") == "vca/62112025", "zbytek názvu se ignoruje")

    # kostra a rozbalení
    zipp = tmp / "kostra.zip"
    spust("kostra", prace, zipp)
    with zipfile.ZipFile(zipp) as z:
        jmena = z.namelist()
        r0 = json.loads(z.read("radky/0001/radky.json"))["radky"][0]
    over("ruce/r1/prepis.tsv" in jmena and "useky.tsv" in jmena and "styl" not in r0, "kostra bez stylu, se šablonami")
    stara = tmp / "stara"
    spust("rozbal", zipp, stara)
    over((stara / "ruce" / "r1" / "prepis.tsv").exists(), "rozbalení kostry")
    zle = tmp / "zle.zip"
    with zipfile.ZipFile(zle, "w") as z:
        z.writestr("../venku.txt", "x")
    spust("rozbal", zle, tmp / "zle", ocekavany=2)
    over(not (tmp / "venku.txt").exists(), "kostra s cizí cestou se nerozbalí")

    # šablony z dřívější přípravy
    nova = tmp / "nova" / KNIHA
    priprav_umelou_knihu(nova)
    shutil.rmtree(nova / "ruce")
    spust("sablony-pred", stara, nova)
    v = spust("sablony-po", stara, nova)
    over(v.get("znovu") == "" and (nova / "ruce" / "r1" / "prepis.tsv").exists(), "stejné řádky: šablona zůstane")
    j = nova / "radky" / "0003" / "radky.json"
    d = json.loads(j.read_text(encoding="utf-8"))
    d["radky"][0]["top"] += 2
    j.write_text(json.dumps(d), encoding="utf-8")
    v = spust("sablony-po", stara, nova)
    over(v.get("znovu") == "" and (nova / "ruce" / "r1" / "prepis.tsv").exists(),
         "řádek posunutý o 2 px (jiný procesor): šablona zůstane")
    d["radky"][0]["top"] += 3
    j.write_text(json.dumps(d), encoding="utf-8")
    v = spust("sablony-po", stara, nova)
    over(v.get("znovu") == "r1" and not (nova / "ruce" / "r1" / "prepis.tsv").exists(),
         "posunutý řádek: šablona se zahodí, ruka dostane nové podklady")

    # příprava a stav
    stav = tmp / "stav.json"
    stav.write_text("{}", encoding="utf-8")
    v = spust("priprava", prace, stav, tmp / "priprava", "--kniha", KNIHA, "--issue", 7, "--run", 111, "--repo", REPO)
    s = json.loads(stav.read_text(encoding="utf-8"))
    over(v.get("hleda") == "1" and s["ruce"]["r1"].get("otisk") and s["ruce"]["r2"]["doporuceni"] == "bez tréninku"
         and not s["ruce"]["r3"]["ladit"], "příprava: ruce, doporučení a otisk šablony")
    assets = (tmp / "priprava" / "assets.tsv").read_text(encoding="utf-8")
    over("testy-cteni-zkouska-r1-prepis.html" in assets and "testy-cteni-zkouska-useky.html" in assets
         and "r2-prepis" not in assets, "příprava: podklady do vydání")
    kom = (tmp / "priprava" / "komentar.md").read_text(encoding="utf-8")
    over("releases/download/podklady-k-prepisu/testy-cteni-zkouska-r1-prepis.html" in kom and "Jméno:" in kom,
         "příprava: komentář s odkazem na prepis.html a návodem")

    spust("stav-komentar", stav, tmp / "stav.md", "--repo", REPO)
    telo = (tmp / "stav.md").read_text(encoding="utf-8")
    podvrh = "<!-- cteni-stav -->\n<!-- cteni-stav:" + base64.b64encode(b'{"kniha":"vca/x"}').decode() + " -->"
    (tmp / "komentare.json").write_text(json.dumps([[
        {"id": 5, "user": {"login": "github-actions[bot]"}, "body": telo},
        {"id": 6, "user": {"login": "utocnik"}, "body": podvrh}]]), encoding="utf-8")
    v = spust("stav", tmp / "komentare.json", tmp / "stav2.json")
    over(v.get("stav_id") == "5" and v.get("kniha") == KNIHA and v.get("pripraveno") == "1",
         "stav jen z komentáře workflow, podvržený se ignoruje")
    over(json.loads((tmp / "stav2.json").read_text(encoding="utf-8")) == s, "stav projde komentářem beze změny")

    # převzetí přepisu
    url = "[prepis.tsv](https://github.com/user-attachments/files/1/prepis.tsv)"
    dobry = prepis_soubor(tmp / "dobry" / "prepis.tsv", sablona,
                          lambda r: (r[3].__setitem__(3, "nejistá"), r[4].__setitem__(4, "ano")))
    v = spust("prepis", komentar(f"Jméno: Jan Novák\n{url}"), prace, stav, tmp / "p1", "--kniha", KNIHA,
              "--issue", 7, "--repo", REPO, "--soubor", dobry)
    s = json.loads(stav.read_text(encoding="utf-8"))
    p = s["ruce"]["r1"].get("prepis", {})
    over(v.get("prijato") == "r1" and p.get("prepsal") == "Jan Novák" and p.get("datum") == "2026-12-11"
         and p.get("trenink") == 49 and p.get("kontrola") == 20 and p.get("nejistych") == 1,
         "dobrý přepis: převzatý, počty řádků")
    pr = list(csv.DictReader(open(kniha_dir / "prepisy-radku.tsv", encoding="utf-8"), delimiter="\t"))
    over(len(pr) == 69 and pr[0]["prepsal"] == "Jan Novák 2026-12-11" and pr[0]["soubor"] == "cz_0001",
         "dobrý přepis: řádky v prepisy-radku.tsv s polohou a jménem")
    v = spust("prepis", komentar(f"Jméno: Jan Novák\n{url}", kid=2), prace, stav, tmp / "p2", "--kniha", KNIHA,
              "--issue", 7, "--repo", REPO, "--soubor", dobry)
    over(v.get("odpovedet") == "0", "tentýž soubor podruhé: bez odpovědi")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("__MACOSX/._prepis.tsv", "x")
        z.writestr("slozka/prepis.tsv", dobry.read_bytes())
    zp = tmp / "zip" / "prepis.zip"
    zp.parent.mkdir()
    zp.write_bytes(buf.getvalue())
    v = spust("prepis", komentar("Přepsala: Marie Dvořáková\n[prepis.zip](https://github.com/user-attachments/files/2/prepis.zip)", kid=3),
              prace, stav, tmp / "p3", "--kniha", KNIHA, "--issue", 7, "--repo", REPO, "--soubor", zp)
    pr = list(csv.DictReader(open(kniha_dir / "prepisy-radku.tsv", encoding="utf-8"), delimiter="\t"))
    over(v.get("prijato") == "r1" and len(pr) == 138, "přepis v zipu od jiného čtenáře: další řádky")

    def vadny(nazev, uprav, ocekavam):
        f = prepis_soubor(tmp / nazev / "prepis.tsv", sablona, uprav)
        v = spust("prepis", komentar(f"[prepis.tsv](https://github.com/user-attachments/files/9/prepis.tsv)",
                                     kid=nazev), prace, stav, tmp / nazev, "--kniha", KNIHA, "--issue", 7,
                  "--repo", REPO, "--soubor", f)
        text = (tmp / nazev / "komentar.md").read_text(encoding="utf-8") if (tmp / nazev / "komentar.md").exists() else ""
        over(v.get("prijato") == "" and ocekavam in text, f"vadný přepis ({nazev}): „{ocekavam}“")

    vadny("cizi-id", lambda r: r[0].__setitem__(0, "0009L_00"), "není v podkladech ruky r1")
    vadny("ucel", lambda r: r[0].__setitem__(1, "kontrola"), "účel kontrola, v podkladech trenink")
    vadny("dvakrat", lambda r: r[1].__setitem__(0, r[0][0]), "je v souboru dvakrát")
    vadny("ridici", lambda r: r[0].__setitem__(2, "Jan\x07"), "řídicí znaky")
    vadny("uvozovka", lambda r: r[0].__setitem__(2, '"dtto" Jan'), "uvozovka")
    vadny("malo", lambda r: [x.__setitem__(2, "") for x in r[:40]], "aspoň 20")
    vadny("tvar-id", lambda r: r[0].__setitem__(0, "../../etc"), "nemá tvar")
    vadny("svislitko", lambda r: r[0].__setitem__(2, "Jan|Syn"), "do přepisu řádku nepatří")
    f = tmp / "kodovani" / "prepis.tsv"
    f.parent.mkdir()
    f.write_bytes("radek\tucel\ttext\n0001L_00\ttrenink\tPokřtěn\n".encode("cp1250"))
    v = spust("prepis", komentar(url, kid=20), prace, stav, tmp / "kodovani", "--kniha", KNIHA, "--issue", 7,
              "--repo", REPO, "--soubor", f)
    over("UTF-8" in (tmp / "kodovani" / "komentar.md").read_text(encoding="utf-8"), "soubor v cp1250 se odmítne")
    f = tmp / "jiny" / "poznamky.txt"
    f.parent.mkdir()
    f.write_text("jen poznámky ke knize", encoding="utf-8")
    v = spust("prepis", komentar("[poznamky.txt](https://github.com/user-attachments/files/3/poznamky.txt)", kid=21),
              prace, stav, tmp / "jiny", "--kniha", KNIHA, "--issue", 7, "--repo", REPO, "--soubor", f)
    over(v.get("odpovedet") == "0", "příloha, která není přepis, se přejde bez odpovědi")
    over(sum(1 for _ in open(kniha_dir / "prepisy-radku.tsv", encoding="utf-8")) == 139,
         "vadné přepisy nic nezapsaly")

    # přepis z formuláře na webu: komentář bota s blokem ```tsv
    sys.path.insert(0, str(INDEX / "tools"))
    import cteni_issue as ci  # noqa: E402
    vlozeny = prepis_soubor(tmp / "vlozeny" / "prepis.tsv", sablona, lambda r: r[0].__setitem__(2, "Pokrztien w Lhotie"))
    telo_bota = (f"{ci.VLOZENY_ZNACKA}\nPřepis ruky **r1** z formuláře na webu indexu.\nJméno: Eva Malá\n\n```tsv\n"
                 + vlozeny.read_text(encoding="utf-8").rstrip("\n") + "\n```\n")
    kb = tmp / "komentar-bota.json"
    kb.write_text(json.dumps({"id": 77, "body": telo_bota, "user": {"login": "matriky-prepis[bot]", "type": "Bot"},
                              "updated_at": "2026-12-12T09:00:00Z"}), encoding="utf-8")
    v = spust("prepis", kb, prace, stav, tmp / "pweb", "--kniha", KNIHA, "--issue", 7, "--repo", REPO)
    s = json.loads(stav.read_text(encoding="utf-8"))
    p = s["ruce"]["r1"]["prepis"]
    over(v.get("prijato") == "r1" and p["zdroj"] == "komentar" and p["prepsal"] == "Eva Malá" and p["komentar"] == 77
         and p["datum"] == "2026-12-12", "přepis z webu (komentář bota): převzatý, jméno z řádku Jméno")
    over(any(r["text"] == "Pokrztien w Lhotie" and r["prepsal"] == "Eva Malá 2026-12-12"
             for r in csv.DictReader(open(kniha_dir / "prepisy-radku.tsv", encoding="utf-8"), delimiter="\t")),
         "přepis z webu: řádky v prepisy-radku.tsv")
    over(ci.obnov_prepis(s, "r1", prace, komentar=kb) == "Eva Malá 2026-12-12", "trénink obnoví přepis z komentáře")
    spatny = tmp / "komentar-zmeneny.json"
    spatny.write_text(json.dumps({"id": 77, "body": telo_bota.replace("w Lhotie", "v Lhotě")}), encoding="utf-8")
    try:
        ci.obnov_prepis(s, "r1", prace, komentar=spatny)
        over(False, "změněný komentář se odmítne")
    except ci.Chyba:
        over(True, "změněný komentář se odmítne")
    zly = tmp / "komentar-zly.json"
    zly.write_text(json.dumps({"id": 78, "body": f"{ci.VLOZENY_ZNACKA}\nJméno: X\n\n```tsv\nradek\tucel\ttext\n0009L_00\ttrenink\tx\n```",
                               "user": {"login": "matriky-prepis[bot]"}}), encoding="utf-8")
    v = spust("prepis", zly, prace, stav, tmp / "pzly", "--kniha", KNIHA, "--issue", 7, "--repo", REPO)
    over(v.get("prijato") == "" and "Přepis z formuláře na webu jsem nepřevzal" in
         (tmp / "pzly" / "komentar.md").read_text(encoding="utf-8"), "vadný přepis z webu: odpověď bez názvu přílohy")

    # podklady formuláře a kontrolní řádky pro web
    spust("formular", prace, "r1", tmp / "formular.json", "--kniha", KNIHA)
    f = json.loads((tmp / "formular.json").read_text(encoding="utf-8"))
    over(len(f["radky"]) == 70 and f["radky"][0]["img"].startswith("data:image/jpeg;base64,")
         and f["radky"][0]["ram"] == [100, 70, 1000, 130] and set(f["snimky"]) == {"1", "2", "3", "4"}
         and f["snimky"]["1"]["meritko"] == round(1400 / 2400, 5) and f["napovedy"] == {"1L": ["1701-02-03 Jan Novák"]},
         "formulář: výřezy, poloha řádku, zmenšené snímky a nápovědy")
    kd = prace / "ruce" / "r1" / "kontrola"
    kd.mkdir(exist_ok=True)
    from PIL import Image
    Image.new("L", (900, 80), 200).save(kd / "0002L_00.png")
    (kd / "0002L_00.gt.txt").write_text("Pokrztien gest", encoding="utf-8")
    (kd / "0002L_00.model.txt").write_text("Pokrztien yest", encoding="utf-8")
    (prace / "ruce" / "r1" / "presnost.json").write_text('{"presnost": {"model": 88.4, "start": 82.6}}', encoding="utf-8")
    spust("kontrola", prace, "r1", tmp / "kontrola.json", "--kniha", KNIHA)
    k = json.loads((tmp / "kontrola.json").read_text(encoding="utf-8"))
    over(k["radky"][0]["prepis"] == "Pokrztien gest" and k["radky"][0]["model"] == "Pokrztien yest"
         and k["presnost"]["presnost"]["model"] == 88.4, "kontrolní řádky pro stránku výsledku")
    v = spust("priprava", prace, tmp / "stav-f.json", tmp / "priprava-f", "--kniha", KNIHA, "--issue", 7, "--run", 3,
              "--repo", REPO, "--formulare")
    over("testy-cteni-zkouska-r1-formular.json" in (tmp / "priprava-f" / "assets.tsv").read_text(encoding="utf-8")
         and "cist.html#prepis/testy/cteni-zkouska/r1" in (tmp / "priprava-f" / "komentar.md").read_text(encoding="utf-8"),
         "příprava s formuláři: podklady pro web do vydání a odkaz na formulář v komentáři")

    # data webu: strom knih, ruce hledající čtenáře, výsledky
    site, vyd = tmp / "_site", tmp / "vydani"
    vyd.mkdir()
    (vyd / "vca-9765b1ce-r2-formular.json").write_text("{}", encoding="utf-8")
    (vyd / "vca-9765b1ce-r3-kontrola.json").write_text("{}", encoding="utf-8")
    (tmp / "issues.json").write_text(json.dumps([{
        "issue": 12, "title": "Čtu: vca/9765b1ce", "state": "open", "labels": ["čtu"], "stav": {
            "kniha": "vca/9765b1ce", "priprava": {"run": 5}, "ruce": {
                "r2": {"ladit": True, "doporuceni": "doladit", "radku": 900, "useky": "3L–40R"},
                "r3": {"ladit": True, "doporuceni": "doladit", "prepis": {"prepsal": "Eva Malá", "datum": "2026-12-12",
                                                                          "trenink": 50, "kontrola": 20},
                       "vysledek": {"stav": "zapsáno", "cteni": "ocr-pp6-9765b1ce-r3.tsv", "presnost": {"model": 87.0}}}}}},
        {"issue": 13, "title": "Čtu: vca/0484f35a", "state": "open", "labels": ["čtu", "připravit"], "stav": {}}]),
        encoding="utf-8")
    spust("web", site, "--repo", REPO, "--vydani", vyd, "--issues", tmp / "issues.json")
    kn = {x["id"]: x for x in json.loads((site / "data" / "cteni-knihy.json").read_text(encoding="utf-8"))}
    ruce = json.loads((site / "data" / "cteni-ruce.json").read_text(encoding="utf-8"))
    vys = json.loads((site / "data" / "cteni-vysledky.json").read_text(encoding="utf-8"))
    over(kn["vca/9765b1ce"]["stav"] == "pripraveno" and kn["vca/9765b1ce"]["kraj"] == "Královéhradecký"
         and kn.get("vca/0484f35a", {}).get("stav") in ("pripravuje", None) and "testy/cteni-zkouska" not in kn,
         "web: strom knih s krajem a stavem čtení")
    over(ruce == [{"kniha": "vca/9765b1ce", "ruka": "r2", "issue": 12, "radku": 900, "useky": "3L–40R",
                   "formular": "prepis/vca-9765b1ce-r2-formular.json"}], "web: ruka hledající čtenáře s formulářem")
    over(len(vys) == 1 and vys[0]["ruka"] == "r3" and vys[0]["kontrolni"] == "vysledky/vca-9765b1ce-r3-kontrola.json"
         and vys[0]["prepsal"] == "Eva Malá", "web: výsledek ruky s kontrolními řádky")
    over((site / "cist.html").exists() and (site / "prepis" / "vca-9765b1ce-r2-formular.json").exists()
         and (site / "vzor" / "chyba.png").exists()
         and json.loads((site / "data" / "cteni-config.json").read_text(encoding="utf-8"))["relay"] == "",
         "web: stránka, podklady, vzory a prázdná adresa prostředníka")

    # jméno z komentáře
    over(ci.jmeno_z_komentare("Jméno: <b>Eva</b> @admin #3", "x") == "b Eva b admin", "jméno očištěné na písmena")
    over(ci.jmeno_z_komentare("bez jména", "ctenar-1") == "ctenar-1", "bez jména: účet na GitHubu")
    over(ci.md("@kdo #12 `x` <img>") == "@​kdo #​12 x img", "text do komentáře bez označení a HTML")

    # plán, výsledky a pull request
    v = spust("plan", stav, tmp)
    plan = json.loads(v.get("plan", "[]"))
    over(plan == [{"ruka": "r1", "bez": False}, {"ruka": "r2", "bez": True}], "plán: trénink r1, čtení r2")
    sha = json.loads(stav.read_text(encoding="utf-8"))["ruce"]["r1"]["prepis"]["sha256"]
    vys = tmp / "vysledky"
    vys.mkdir()
    (vys / "vysledek-r1.json").write_text(json.dumps({
        "ruka": "r1", "bez": False, "stav": "zapsáno", "cteni": "ocr-pp6-cteni-zkousk-r1.tsv", "prepis_sha256": sha,
        "presnost": {"model": 88.4, "start": 82.6, "tz": 74.7}, "radku": 20}), encoding="utf-8")
    (vys / "vysledek-r2.json").write_text(json.dumps({"ruka": "r2", "bez": True, "stav": "bez tréninku",
                                                       "cteni": "ocr-pp6start-cteni-zkousk-r2.tsv"}), encoding="utf-8")
    v = spust("vysledky", stav, vys, tmp / "zaver", "--issue", 7, "--run", 222, "--repo", REPO)
    kom = (tmp / "zaver" / "komentar.md").read_text(encoding="utf-8")
    over(v.get("zmena") == "1" and "88,4 / 82,6 / 74,7 %" in kom, "výsledky do stavu a komentáře")
    v = spust("plan", stav, tmp)
    over(v.get("pocet") == "0", "po tréninku není co trénovat")
    v = spust("pr", stav, tmp, "--issue", 7, "--repo", REPO)
    body = (tmp / "pr.md").read_text(encoding="utf-8")
    titul = (tmp / "titul.txt").read_text(encoding="utf-8")
    over(v.get("hotovo") == "1" and "Closes #7" in body and titul.startswith(f"{KNIHA}: čtení doladěným modelem"),
         "pull request: název a Closes, když má výsledek každá ruka")
finally:
    if not a.nechat:
        shutil.rmtree(kniha_dir, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print(f"nechávám {kniha_dir} a {tmp}")

print(f"\n{'všechno prošlo' if not chyby else f'{len(chyby)} chyb'}")
sys.exit(1 if chyby else 0)
