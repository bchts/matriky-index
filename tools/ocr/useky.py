"""Rozdělí knihu na úseky podle stylu písma řádků a podobné úseky sloučí do rukou (písařů). Zapíše useky.tsv
(k ruční opravě: sloupec ruka, hranice od/do) a useky.html s výřezy hranic a ukázkami rukou ke kontrole okem.

    python useky.py <pracovní složka knihy> [--lambda 3000] [--min-radku 400] [--precteno <precteno.tsv>]

Styl je z radky.py (po úpravě kontrastu). Kniha se dělí po blocích 4 řádků jedné strany, takže změnu ruky najde
i uprostřed strany. Větší lambda dává méně a delší úseky; 3000 rozlišila ruce Litomyšle 1314, 10000 je slévala.
"""
import argparse
import base64
import collections
import csv
import json
import re
from pathlib import Path

import cv2
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

ap = argparse.ArgumentParser()
ap.add_argument("prace")
ap.add_argument("--lambda", dest="lam", type=float, default=3000)
ap.add_argument("--min-radku", type=int, default=400, help="ruka s méně řádky se k doladění nenavrhne")
ap.add_argument("--precteno", help="precteno.tsv knihy; roky úseků z jeho dat")
ap.add_argument("--min-sirka", type=int, default=300)
a = ap.parse_args()
prace = Path(a.prace)
BLOK, MIN_BLOKU, PRAH_RUKY = 4, 5, 0.6

roky = collections.defaultdict(list)
if a.precteno and Path(a.precteno).exists():
    for r in csv.DictReader(open(a.precteno, encoding="utf-8"), delimiter="\t"):
        m = re.match(r"(\d+)", r["snimek"])
        if m and r["datum"][:4].isdigit():
            roky[int(m.group(1))].append(int(r["datum"][:4]))

radky = []
for f in sorted((prace / "radky").glob("*/radky.json")):
    for r in json.loads(f.read_text(encoding="utf-8"))["radky"]:
        if r["styl"] and r["sirka"] >= a.min_sirka:
            radky.append(r)
radky.sort(key=lambda r: (r["snimek"], r["strana"], r["y"]))
if len(radky) < BLOK * MIN_BLOKU * 2:
    raise SystemExit("málo řádků na dělení podle písařů")

V = np.array([r["styl"] for r in radky], float)
V /= np.linalg.norm(V, axis=1, keepdims=True)
strana = np.array([r["strana"] for r in radky])
for sd in ("L", "R"):  # levá a pravá strana dvojstrany se liší fotografií, ne rukou
    if (strana == sd).any():
        V[strana == sd] -= V[strana == sd].mean(axis=0)
V = (V - V.mean(axis=0)) / (V.std(axis=0) + 1e-9)

bloky, start = [], 0
for i in range(1, len(radky) + 1):
    if (i == len(radky) or (radky[i]["snimek"], radky[i]["strana"]) != (radky[start]["snimek"], radky[start]["strana"])
            or i - start == BLOK):
        bloky.append((start, i))
        start = i
n = len(bloky)
cnt = np.array([b - x for x, b in bloky], float)
C1 = np.vstack([np.zeros(V.shape[1]), np.cumsum([V[x:b].sum(axis=0) for x, b in bloky], axis=0)])
C2 = np.concatenate([[0], np.cumsum([(V[x:b] ** 2).sum() for x, b in bloky])])
CN = np.concatenate([[0], np.cumsum(cnt)])

F = np.full(n + 1, np.inf)
F[0] = -a.lam
prev = np.zeros(n + 1, int)
for j in range(MIN_BLOKU, n + 1):
    i = np.arange(0, j - MIN_BLOKU + 1)
    i = i[np.isfinite(F[i])]
    d1 = C1[j] - C1[i]
    cost = (C2[j] - C2[i]) - (d1 ** 2).sum(axis=1) / (CN[j] - CN[i])
    tot = F[i] + cost + a.lam
    k = int(np.argmin(tot))
    F[j], prev[j] = tot[k], i[k]
seg, j = [], n
while j > 0:
    seg.append((prev[j], j))
    j = prev[j]
seg = seg[::-1]
mu = np.array([(C1[b] - C1[x]) / (CN[b] - CN[x]) for x, b in seg])
skupina = (fcluster(linkage(mu, method="average", metric="cosine"), PRAH_RUKY, criterion="distance")
           if len(seg) > 1 else np.array([1]))

useky = []
for (x, b), g in zip(seg, skupina):
    r0, r1 = radky[bloky[x][0]], radky[bloky[b - 1][1] - 1]
    rr = [y for s in range(r0["snimek"], r1["snimek"] + 1) for y in roky.get(s, [])]
    useky.append({"od": r0["id"], "do": r1["id"], "skupina": int(g), "radku": int(CN[b] - CN[x]),
                  "roky": f"{min(rr)}–{max(rr)}" if rr else "", "_od": r0, "_do": r1})

# jméno ruky: první rok jejího prvního úseku, jinak číslo skupiny
jmena, pouzite = {}, set()
for u in useky:
    g = u["skupina"]
    if g in jmena:
        continue
    zaklad = f"r{u['roky'][:4]}" if u["roky"] else f"r{g}"
    jm, k = zaklad, 2
    while jm in pouzite:
        jm, k = f"{zaklad}{chr(96 + k)}", k + 1
    jmena[g] = jm
    pouzite.add(jm)
celkem = collections.Counter()
for u in useky:
    u["ruka"] = jmena[u["skupina"]]
    celkem[u["ruka"]] += u["radku"]

tsv = prace / "useky.tsv"
with open(tsv, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["usek", "ruka", "od", "do", "radku", "roky", "ladit"])
    for k, u in enumerate(useky, 1):
        w.writerow([k, u["ruka"], u["od"], u["do"], u["radku"], u["roky"],
                    "ano" if celkem[u["ruka"]] >= a.min_radku else "ne"])


def obr(rid, vyska=46):
    sn = int(rid[:4])
    g = cv2.imread(str(prace / "radky" / f"{sn:04d}" / f"{rid}.png"), cv2.IMREAD_GRAYSCALE)
    if g is None:
        return ""
    g = cv2.resize(g, (max(1, int(g.shape[1] * vyska / g.shape[0])), vyska))[:, :900]
    ok, buf = cv2.imencode(".jpg", g, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return f'<img src="data:image/jpeg;base64,{base64.b64encode(buf).decode()}" alt="{rid}">'


poradi = {r["id"]: i for i, r in enumerate(radky)}
html = ["<!doctype html><meta charset='utf-8'><title>Úseky písařů</title><style>"
        "body{font-family:sans-serif;margin:16px;max-width:1000px}img{display:block;margin:2px 0}"
        "td,th{padding:2px 8px;text-align:left}.l{color:#777;font-size:12px}h3{margin-top:28px}</style>",
        "<h1>Úseky podle stylu písma</h1><p>Zkontrolujte, jestli na hranici opravdu začíná jiná ruka a jestli úseky "
        "se stejnou rukou patří k sobě. Opravy se píšou do <code>useky.tsv</code> (sloupce ruka, od, do, ladit).</p>",
        "<table><tr><th>úsek</th><th>ruka</th><th>od</th><th>do</th><th>řádků</th><th>roky</th></tr>"]
for k, u in enumerate(useky, 1):
    html.append(f"<tr><td>{k}</td><td>{u['ruka']}</td><td>{u['od']}</td><td>{u['do']}</td>"
                f"<td>{u['radku']}</td><td>{u['roky']}</td></tr>")
html.append("</table><h2>Hranice</h2>")
for k in range(1, len(useky)):
    i = poradi[useky[k]["od"]]
    html.append(f"<h3>{useky[k - 1]['ruka']} → {useky[k]['ruka']} (úsek {k} → {k + 1})</h3>")
    for r in radky[max(0, i - 3):i]:
        html.append(f"<div class=l>{r['id']}</div>{obr(r['id'])}")
    html.append("<hr>")
    for r in radky[i:i + 3]:
        html.append(f"<div class=l>{r['id']}</div>{obr(r['id'])}")
html.append("<h2>Ukázky rukou</h2>")
for jm in dict.fromkeys(u["ruka"] for u in useky):
    nej = max((u for u in useky if u["ruka"] == jm), key=lambda u: u["radku"])
    i = (poradi[nej["od"]] + poradi[nej["do"]]) // 2
    html.append(f"<h3>{jm} ({celkem[jm]} řádků)</h3>")
    for r in radky[i:i + 4]:
        html.append(f"<div class=l>{r['id']}</div>{obr(r['id'])}")
(prace / "useky.html").write_text("\n".join(html), encoding="utf-8")


def pruh(r, ruka, sirka=1300, vyska=60):
    g = cv2.imread(str(prace / "radky" / f"{r['snimek']:04d}" / f"{r['id']}.png"), cv2.IMREAD_GRAYSCALE)
    if g is None:
        g = np.full((vyska, 1), 255, np.uint8)
    g = cv2.resize(g, (max(1, int(g.shape[1] * vyska / g.shape[0])), vyska))[:, :sirka]
    g = np.hstack([g, np.full((vyska, sirka - g.shape[1]), 255, np.uint8)])
    stitek = np.full((vyska, 230), 255, np.uint8)
    cv2.putText(stitek, f"{ruka} {r['id']}", (4, vyska // 2 + 7), cv2.FONT_HERSHEY_SIMPLEX, 0.55, 0, 2)
    return np.hstack([stitek, g])


# Totéž pro Clauda jako obrázky: dvě hranice na obrázek, nad černou čarou konec úseku, pod ní začátek dalšího.
slozka = prace / "hranice"
slozka.mkdir(exist_ok=True)
for f in slozka.glob("hranice_*.jpg"):
    f.unlink()
casti = []
for k in range(1, len(useky)):
    i = poradi[useky[k]["od"]]
    casti += [pruh(r, useky[k - 1]["ruka"]) for r in radky[max(0, i - 3):i]]
    casti.append(np.zeros((6, 1530), np.uint8))
    casti += [pruh(r, useky[k]["ruka"]) for r in radky[i:i + 3]]
    casti.append(np.full((30, 1530), 255, np.uint8))
    if k % 2 == 0 or k == len(useky) - 1:
        cv2.imwrite(str(slozka / f"hranice_{k - 1 if k % 2 == 0 else k:02d}.jpg"), np.vstack(casti),
                    [cv2.IMWRITE_JPEG_QUALITY, 80])
        casti = []

print(f"úseků {len(useky)}, rukou {len(jmena)}; k doladění: "
      + ", ".join(f"{jm} ({celkem[jm]} ř.)" for jm in jmena.values() if celkem[jm] >= a.min_radku))
for k, u in enumerate(useky, 1):
    print(f"  {k:2} {u['ruka']:8} {u['od']} – {u['do']}  řádků {u['radku']:5}  {u['roky']}")
