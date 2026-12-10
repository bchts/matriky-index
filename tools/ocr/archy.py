"""Vybere řádky ruky k přepisu (trénink a kontrola) a připraví podklady: archy JPG po 10 řádcích pro Clauda,
formulář prepis.html pro člověka a prepis.tsv.

    python archy.py <pracovní složka knihy> <ruka> [--trenink 50] [--kontrola 20] [--precteno <precteno.tsv>]

Trénink je z 3 stran rozložených po úseku ruky, kontrola z 2 dalších stran téhož úseku, aby přesnost měřila čtení
stran, které model neviděl. Bere jen řádky aspoň 300 px široké (bez okrajových zlomků).

S --precteno dostanou přednost tréninkové strany se zápisy z indexu: řádky, které jde spárovat s doslovným textem
zápisu (navrhy.py), jsou v prepis.tsv předvyplněné s poznámkou „návrh: …“ a trénink je bere, až když poznámku
kontrola odstraní. Jména ze zápisů na vybraných stranách jdou do napovedy.tsv pro toho, kdo přepisuje.
Rok a měsíc vybraných stran odhadne ze čtení TužkyOCR do roky.tsv (roky.py), v mezích roků knihy z kniha.yaml.
"""
import argparse
import base64
import csv
import html
import json
import re
from pathlib import Path

import cv2
import numpy as np
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

ap = argparse.ArgumentParser()
ap.add_argument("prace")
ap.add_argument("ruka")
ap.add_argument("--trenink", type=int, default=50)
ap.add_argument("--kontrola", type=int, default=20)
ap.add_argument("--min-sirka", type=int, default=300)
ap.add_argument("--precteno", help="precteno.tsv knihy: návrhy přepisu a nápověda jmen ze zápisů v indexu")
ap.add_argument("--znovu", action="store_true", help="i přes rozpracovaný přepis; ten se uloží jako prepis-<čas>.tsv")
a = ap.parse_args()
# Přepis je nejdražší část postupu: nové podklady ho nesmí tiše přepsat.
_stary = Path(a.prace) / "ruce" / a.ruka / "prepis.tsv"
if _stary.exists():
    with open(_stary, encoding="utf-8") as _f:
        _s_textem = sum(1 for r in csv.DictReader(_f, delimiter="\t") if (r.get("text") or "").strip()
                        and not (r.get("poznamka") or "").startswith("návrh:"))
    if _s_textem and not a.znovu:
        raise SystemExit(f"{_stary} už má {_s_textem} přepsaných řádků; nejdřív je uložte do indexu (ocr.py uloz), "
                         f"nové podklady s --znovu (dosavadní přepis zůstane vedle jako prepis-<čas>.tsv)")
    if _s_textem:
        import datetime as _dt
        _zaloha = _stary.with_name(f"prepis-{_dt.datetime.now():%Y%m%d-%H%M%S}.tsv")
        _stary.rename(_zaloha)
        print(f"dosavadní přepis: {_zaloha}")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from navrhy import napovedy, navrhy, strana_zapisu  # noqa: E402
from roky import zapis_roky  # noqa: E402
from spolecne import INDEX  # noqa: E402
prace = Path(a.prace)

vsechny = {}
for f in sorted((prace / "radky").glob("*/radky.json")):
    for r in json.loads(f.read_text(encoding="utf-8"))["radky"]:
        vsechny[r["id"]] = r


def misto(rid):
    r = vsechny[rid]
    return r["snimek"], r["strana"], r["y"]


useky = [u for u in csv.DictReader(open(prace / "useky.tsv", encoding="utf-8"), delimiter="\t") if u["ruka"] == a.ruka]
if not useky:
    raise SystemExit(f"ruka {a.ruka} v useky.tsv není")
v_ruce = [r for r in vsechny.values()
          if any(misto(u["od"]) <= (r["snimek"], r["strana"], r["y"]) <= misto(u["do"]) for u in useky)]
strany = {}
for r in v_ruce:
    if r["x1"] - r["x0"] >= a.min_sirka:
        strany.setdefault((r["snimek"], r["strana"]), []).append(r)
strany = {k: sorted(v, key=lambda r: r["y"]) for k, v in sorted(strany.items()) if len(v) >= 10}
if len(strany) < 5:
    raise SystemExit(f"ruka {a.ruka} má jen {len(strany)} stran s aspoň 10 řádky; na doladění je to málo")
klice = list(strany)
navrh = {rid: v for rid, v in navrhy(prace, a.precteno, v_ruce).items()
         if any(r["id"] == rid for s in strany.values() for r in s)}
s_navrhy = {k: sum(r["id"] in navrh for r in v) for k, v in strany.items()}


def radky_strany(k, pocet):
    # předvyplněné řádky přednostně, ostatní shora; výsledek v pořadí na straně
    v = sorted(strany[k], key=lambda r: (r["id"] not in navrh, r["y"]))[:pocet]
    return sorted(v, key=lambda r: r["y"])


def vyber(podily, pocet, zakazane, prednost=()):
    vybrane = []
    na_stranu = -(-pocet // len(podily))
    pred = list(prednost[:len(podily)])
    for k in pred:
        zakazane.add(k)
        vybrane += radky_strany(k, na_stranu)
    for p in podily[len(pred):]:
        i = round(p * (len(klice) - 1))
        while klice[i] in zakazane and i + 1 < len(klice):
            i += 1
        zakazane.add(klice[i])
        vybrane += radky_strany(klice[i], na_stranu)
    return vybrane[:pocet]


pouzite = set()
# strana s jedním dvěma návrhy nestojí za to, aby trénink přišel o rozložení po úseku ruky
prednost = sorted((k for k, n in s_navrhy.items() if n >= 3), key=lambda k: -s_navrhy[k])
trenink = vyber([0.2, 0.5, 0.8], a.trenink, pouzite, prednost)
kontrola = vyber([0.35, 0.65], a.kontrola, pouzite)
cil = prace / "ruce" / a.ruka
cil.mkdir(parents=True, exist_ok=True)
polozky = [(r, "trenink") for r in trenink] + [(r, "kontrola") for r in kontrola]
jmena = napovedy(a.precteno, {(r["snimek"], r["strana"]) for r, _ in polozky})
if jmena:
    with open(cil / "napovedy.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["snimek", "datum", "osoby"])
        w.writerows(jmena)
import yaml  # noqa: E402
yml = INDEX / "knihy" / prace.parent.name / prace.name / "kniha.yaml"
roky_knihy = re.findall(r"\d{4}", str(yaml.safe_load(yml.read_text(encoding="utf-8")).get("roky") or "")) \
    if yml.exists() else []
zapis_roky(prace, {(r["snimek"], r["strana"]) for r, _ in polozky}, cil / "roky.tsv",
           (int(min(roky_knihy)), int(max(roky_knihy))) if roky_knihy else (1500, 1899))


def obraz(r):
    return cv2.imread(str(prace / "radky" / f"{r['snimek']:04d}" / f"{r['id']}.png"), cv2.IMREAD_GRAYSCALE)


# archy pro Clauda: 10 řádků, vlevo id
for k in range(0, len(polozky), 10):
    casti = []
    for r, _ in polozky[k:k + 10]:
        g = obraz(r)
        if g.shape[1] > 1100:
            g = cv2.resize(g, (1100, int(g.shape[0] * 1100 / g.shape[1])))
        g = np.hstack([g, np.full((g.shape[0], 1100 - g.shape[1]), 255, np.uint8)]) if g.shape[1] < 1100 else g
        stitek = np.full((g.shape[0], 150), 255, np.uint8)
        cv2.putText(stitek, r["id"], (4, g.shape[0] // 2 + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 0, 2)
        casti.append(np.hstack([stitek, g]))
    cv2.imwrite(str(cil / f"arch_{k // 10 + 1:02d}.jpg"), np.vstack(casti), [cv2.IMWRITE_JPEG_QUALITY, 88])

with open(cil / "prepis.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["radek", "ucel", "text", "jistota", "vyradit", "poznamka"])
    for r, ucel in polozky:
        t, odkud = navrh.get(r["id"], ("", ""))
        w.writerow([r["id"], ucel, t, "", "", f"návrh: {odkud}" if t else ""])

jmena_strany = {}
for sn, datum, osoby in jmena:
    jmena_strany.setdefault(strana_zapisu(sn), []).append(f"{datum} {osoby}".strip())
radky_html = []
predchozi = None
for r, ucel in polozky:
    strana = (r["snimek"], r["strana"])
    if strana != predchozi and jmena_strany.get(strana):
        # formulář dostane čtenář sám, bez napovedy.tsv: jména ze zápisů patří k řádkům jejich strany
        radky_html.append(f'<div class="napoveda"><b>Snímek {r["snimek"]}{r["strana"]}: zápisy v indexu</b> '
                          '(nápověda ke jménům; přepisujte podle obrázku)<br>'
                          + "<br>".join(html.escape(j) for j in jmena_strany[strana]) + '</div>')
    predchozi = strana
    ok, buf = cv2.imencode(".jpg", obraz(r), [cv2.IMWRITE_JPEG_QUALITY, 88])
    t, odkud = navrh.get(r["id"], ("", ""))
    kontrola_navrhu = (f'<div class="navrh">Předvyplněno ze zápisu v indexu ({html.escape(odkud)}); porovnejte '
                       f's obrázkem a opravte. <label><input type="checkbox" class="k"> zkontrolováno</label></div>'
                       if t else "")
    radky_html.append(
        f'<div class="r" data-id="{r["id"]}" data-ucel="{ucel}" data-navrh="{html.escape(odkud)}">'
        f'<div class="id">{r["id"]} · {ucel}</div>'
        f'<img src="data:image/jpeg;base64,{base64.b64encode(buf).decode()}">{kontrola_navrhu}'
        f'<input class="t" placeholder="přepis řádku" spellcheck="false" value="{html.escape(t)}">'
        f'<label><input type="checkbox" class="n"> nejisté</label> '
        f'<label><input type="checkbox" class="v"> vyřadit (škrt, cizí text, špatný výřez)</label> '
        f'<input class="p" placeholder="poznámka"></div>')


def vzor(jmeno):
    return base64.b64encode((Path(__file__).resolve().parent / "vzor" / jmeno).read_bytes()).decode()


# Vzory z Malého Boru 02: první přepsaný správně, druhý převedený do dnešní češtiny k opravě.
VZOR_SPRAVNE = "ditie Dorotha, Bartholomiege Kossnarze, zewsy"
VZOR_CIL = "Trzebomyslyczkeho, a Dorothy Mž. geho. Kmotrowe"
VZOR_CHYBA = "Třebomyslického, a Doroty manželky jeho. Kmotrové"
stranka = f"""<!doctype html><meta charset="utf-8"><title>Přepis řádků – ruka {html.escape(a.ruka)}</title>
<style>body{{font-family:sans-serif;margin:16px;max-width:1150px}}.r{{margin:14px 0;padding-bottom:8px;
border-bottom:1px solid #ddd}}img{{max-width:100%;display:block}}.t{{width:100%;font-size:18px;padding:4px;
margin:4px 0}}.p{{width:60%}}.id{{color:#777;font-size:12px}}button{{font-size:16px;padding:6px 14px}}
.vzor{{background:#f6f8fa;border:1px solid #d0d7de;padding:8px 12px;margin:12px 0}}.ok{{color:#1a7f37}}
.chyba{{color:#cf222e}}.navrh{{background:#fff8c5;padding:2px 6px;font-size:14px}}
.napoveda{{background:#ddf4ff;padding:4px 8px;margin-top:18px;font-size:14px}}</style>
<h1>Přepis řádků – ruka {html.escape(a.ruka)}</h1>
<p>Přepište každý řádek přesně, jak je napsán: stará ortografie (w, g za j, y, ss, cz, rz), velká a malá písmena
a interpunkce podle rukopisu, zkratky nerozvádějte a pište i s tečkou, dlouhé s jako „s“, dělicí znaménko na konci
řádku vynechte. V latině pište u/v, i/j a ij, æ a ę tak, jak jsou psané, a nadepsaná písmena do řádku (Stæ).
Zkratkovou čárku nebo vlnovku nad písmenem (Āna za Anna) vynechte, zkratku „et“ podobnou písmenu A nebo &amp; pište
„et“. Co nepřečtete jistě, označte „nejisté“ a do poznámky napište proč. Řádek, ve kterém je přeškrtnutý
nebo cizí text nebo který je špatně vyříznutý, označte „vyřadit“. Žluté řádky jsou předvyplněné ze zápisů v indexu,
jen přibližně: přepište je podle obrázku. Modrý rámeček vypisuje zápisy strany z indexu jako nápovědu ke jménům.
Rozpracovaný přepis se ukládá v tomto prohlížeči; hotový uložte tlačítkem a soubor <b>prepis.tsv</b> pošlete dál.</p>
<div class="vzor"><b>Vzor</b> (z jiné knihy, do přepisu se neukládá)
<img src="data:image/png;base64,{vzor('spravne.png')}">
<input class="t" value="{VZOR_SPRAVNE}" readonly>
<div class="ok">✓ Správně: slova jsou přepsaná tak, jak je písař napsal (ditie, Bartholomiege, Kossnarze, zewsy dohromady).</div>
<img src="data:image/png;base64,{vzor('chyba.png')}">
<input class="t" id="vzor" value="{VZOR_CHYBA}" spellcheck="false">
<div id="vzorZprava" class="chyba">✗ Tento řádek je převedený do dnešní češtiny. Přepisujte doslova: rz místo ř, y místo
i, g místo j, w místo v, zkratku „Mž.“ nerozvádějte. Zkuste ho opravit.</div></div>
<button onclick="ulozit()">Uložit prepis.tsv</button>
<label> nebo načíst rozpracovaný prepis.tsv (třeba přepis Clauda k opravě):
<input type="file" accept=".tsv,.txt" onchange="nacist(this.files[0])"></label>
{''.join(radky_html)}
<button onclick="ulozit()">Uložit prepis.tsv</button>
<script>
// vzor se hodnotí jen podle písmen: interpunkce a mezery v přepisu kontroly nikdo neověřil
const pismena = s => s.toLowerCase().replace(/[^\\p{{L}}]/gu, "");
const VZOR_CIL = {json.dumps(VZOR_CIL, ensure_ascii=False)};
document.getElementById("vzor").addEventListener("input", e => {{
  const z = document.getElementById("vzorZprava");
  if (pismena(e.target.value) === pismena(VZOR_CIL)) {{ z.className = "ok"; z.textContent = "✓ Správně, takhle se přepisuje."; }}
  else {{ z.className = "chyba"; z.textContent = "✗ Ještě ne: přepisujte doslova, jak je napsáno (rz, y, g, w, zkratka Mž.)."; }}
}});
const KLIC = "prepis-" + {json.dumps(a.ruka)} + "-" + location.pathname;
const radky = [...document.querySelectorAll(".r")];
// předvyplněný řádek bez zaškrtnutého „zkontrolováno“ se uloží s poznámkou „návrh: …“ a trénink ho vynechá
const zkontrolovano = r => {{ const k = r.querySelector(".k"); return !k || k.checked; }};
function stav() {{ return radky.map(r => ({{id: r.dataset.id, ucel: r.dataset.ucel,
  t: r.querySelector(".t").value, n: r.querySelector(".n").checked, v: r.querySelector(".v").checked,
  p: r.querySelector(".p").value, k: zkontrolovano(r), navrh: r.dataset.navrh}})); }}
try {{ const s = JSON.parse(localStorage.getItem(KLIC) || "[]");
  s.forEach((x, i) => {{ const r = radky[i]; if (!r || r.dataset.id !== x.id) return;
    r.querySelector(".t").value = x.t; r.querySelector(".n").checked = x.n; r.querySelector(".v").checked = x.v;
    r.querySelector(".p").value = x.p; if (r.querySelector(".k")) r.querySelector(".k").checked = x.k; }}); }}
catch (e) {{}}
document.addEventListener("input", e => {{
  // oprava předvyplněného textu je zároveň jeho kontrola
  const r = e.target.classList.contains("t") && e.target.closest(".r");
  if (r && r.querySelector(".k")) r.querySelector(".k").checked = true;
  try {{ localStorage.setItem(KLIC, JSON.stringify(stav())); }} catch (e) {{}} }});
function cisty(s) {{ return s.replace(/[\\t\\r\\n]+/g, " ").trim(); }}
async function nacist(f) {{
  if (!f) return;
  const radkyTsv = (await f.text()).split(/\\r?\\n/).filter(Boolean);
  const hlava = radkyTsv.shift().split("\\t");
  const sl = k => hlava.indexOf(k);
  const podleId = Object.fromEntries(radkyTsv.map(l => {{ const c = l.split("\\t"); return [c[sl("radek")], c]; }}));
  radky.forEach(r => {{ const c = podleId[r.dataset.id]; if (!c) return;
    r.querySelector(".t").value = c[sl("text")] || ""; r.querySelector(".n").checked = c[sl("jistota")] === "nejistá";
    r.querySelector(".v").checked = c[sl("vyradit")] === "ano";
    const p = c[sl("poznamka")] || "", jeNavrh = p.startsWith("návrh:");
    r.querySelector(".p").value = jeNavrh ? p.replace(/^návrh:[^;]*;? ?/, "") : p;
    if (r.querySelector(".k")) r.querySelector(".k").checked = !jeNavrh; }});
  try {{ localStorage.setItem(KLIC, JSON.stringify(stav())); }} catch (e) {{}}
}}
function ulozit() {{
  const t = ["radek\\tucel\\ttext\\tjistota\\tvyradit\\tpoznamka"].concat(stav().map(x =>
    [x.id, x.ucel, cisty(x.t), x.n ? "nejistá" : (x.t ? "jistá" : ""), x.v ? "ano" : "",
     x.k ? cisty(x.p) : ["návrh: " + x.navrh, cisty(x.p)].filter(Boolean).join("; ")].join("\\t")));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([t.join("\\n") + "\\n"], {{type: "text/tab-separated-values"}}));
  a.download = "prepis.tsv"; a.click();
}}
</script>"""
(cil / "prepis.html").write_text(stranka, encoding="utf-8")
print(f"ruka {a.ruka}: trénink {len(trenink)} řádků ze stran "
      + ", ".join(sorted({f"{r['snimek']}{r['strana']}" for r in trenink}))
      + f"; kontrola {len(kontrola)} ze stran " + ", ".join(sorted({f"{r['snimek']}{r['strana']}" for r in kontrola})))
print(f"podklady: {cil / 'prepis.html'} (člověk), {cil}/arch_*.jpg a prepis.tsv (Claude)")
predvyplneno = sum(r["id"] in navrh for r, _ in polozky)
if predvyplneno or jmena:
    print(f"ze zápisů v indexu: {predvyplneno} řádků předvyplněno ke kontrole (poznámka „návrh: …“), "
          f"{len(jmena)} zápisů jako nápověda jmen v napovedy.tsv")
