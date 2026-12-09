"""Návrhy přepisu řádků ze zápisů, které už jsou v precteno.tsv knihy.

Zápis s doslovným `text` (konce řádků `|`) se rozdělí na řádky a každý se přiřadí k nejpodobnějšímu řádku TužkyOCR
na téže straně, v pořadí shora dolů. Zápis bez `text`, jen s doslovným citátem „…“ v `ostatni`, se páruje přibližně:
řádek TužkyOCR k nejpodobnějšímu úseku citátu. Návrh je jen podklad ke kontrole: citáty bývají zčásti v dnešním
pravopisu a opakované formule („Mž. geho. Kmotrowe“) se mohou přiřadit k cizímu řádku.

    from navrhy import navrhy, napovedy
"""
import csv
import re
from pathlib import Path

# Spřežky a záměny starého pravopisu, které TužkaOCR i čtenáři píšou různě; jen pro párování, do návrhu nejdou.
ZAMENY = {"w": "v", "y": "i", "j": "i", "ſ": "s", "ß": "ss"}
MIN_SHODA_TEXT = 0.45
MIN_SHODA_CITAT = 0.55
SNIMEK = re.compile(r"^0*(\d+)([LR]?)$")
CITAT = re.compile(r"„([^“]{40,})“")


def klic(s):
    return [ZAMENY.get(c, c) for c in s.lower()]


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def shoda(a, b):
    a, b = klic(a), klic(b)
    return 1 - lev(a, b) / max(len(a), len(b), 1)


def usek(o, e):
    """Nejbližší úsek e k řádku o: (shoda, od, do)."""
    o2, e2 = klic(o), klic(e)
    prev, start = [0] * (len(e2) + 1), list(range(len(e2) + 1))
    for i in range(1, len(o2) + 1):
        cur, cst = [i] + [0] * len(e2), [0] * (len(e2) + 1)
        for j in range(1, len(e2) + 1):
            moznosti = ((prev[j - 1] + (o2[i - 1] != e2[j - 1]), start[j - 1]), (prev[j] + 1, start[j]),
                        (cur[j - 1] + 1, cst[j - 1]))
            cur[j], cst[j] = min(moznosti)
        prev, start = cur, cst
    j = min(range(len(e2) + 1), key=lambda k: prev[k])
    return 1 - prev[j] / max(len(o2), 1), start[j], j


def k_mezere(e, i, smer):
    # okraj úseku do 3 znaků od mezery posunout na ni; dál je to nejspíš slovo rozdělené na dva řádky
    for d in range(4):
        j = i + smer * d
        if j <= 0 or j >= len(e) or e[j] == " " or (smer < 0 and e[j - 1] == " "):
            return max(0, min(len(e), j))
    return i


def pouzitelny(t):
    return t and not any(z in t for z in ("[", "]", "…", "?"))


def strana_zapisu(snimek):
    m = SNIMEK.match(snimek.strip())
    return (int(m[1]), m[2]) if m else None


def zapisy(precteno):
    """[(strana, popis, druh, text)] zápisů s doslovným textem; druh = "text" (konce řádků |) nebo "citat"."""
    vysl = []
    if not precteno or not Path(precteno).exists():
        return vysl
    with open(precteno, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            s = strana_zapisu(r.get("snimek") or "")
            if s is None:
                continue
            popis = f"zápis {r['snimek']} {r.get('datum') or ''}".strip()
            text = (r.get("text") or "").strip()
            if "|" in text:
                vysl.append((s, popis, "text", text))
            else:
                vysl += [(s, popis, "citat", q) for q in CITAT.findall(r.get("ostatni") or "")]
    return vysl


def _pro_text(segmenty, radky):
    """Segmenty zápisu v pořadí k řádkům strany v pořadí (každý řádek nejvýš jednou); [(radek, segment)]."""
    n, m = len(segmenty), len(radky)
    skore = [[shoda(s, t) if 0.6 <= len(t) / max(len(s), 1) <= 1.6 else 0 for _, t in radky] for s in segmenty]
    # nej[i][j] = nejlepší součet pro prvních i segmentů a prvních j řádků
    nej = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = skore[i - 1][j - 1]
            nej[i][j] = max(nej[i - 1][j], nej[i][j - 1], nej[i - 1][j - 1] + (s if s >= MIN_SHODA_TEXT else 0))
    pary, i, j = [], n, m
    while i and j:
        s = skore[i - 1][j - 1]
        if s >= MIN_SHODA_TEXT and nej[i][j] == nej[i - 1][j - 1] + s:
            pary.append((radky[j - 1][0], segmenty[i - 1]))
            i, j = i - 1, j - 1
        elif nej[i][j] == nej[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return pary[::-1]


def _pro_citat(citat, radky):
    prijate = []
    for rid, t in radky:
        if len(t) >= 10:
            s, od, do = usek(t, citat)
            if s >= MIN_SHODA_CITAT:
                prijate.append([rid, t, s, od, do])
    prijate.sort(key=lambda p: p[3])
    # sousední řádky citátu: dělicí místo hledat společně
    for a, b in zip(prijate, prijate[1:]):
        if abs(b[3] - a[4]) > 15:
            continue
        rozsah = range(max(min(a[4], b[3]) - 10, a[3] + 1), min(max(a[4], b[3]) + 10, b[4] - 1) + 1)
        if rozsah:
            d = min(rozsah, key=lambda k: lev(klic(a[1]), klic(citat[a[3]:k])) + lev(klic(b[1]), klic(citat[k:b[4]])))
            a[4] = b[3] = d
    # řádky, jejichž úseky se překrývají, jsou nejspíš opakovaná formule: nechá se jen lepší
    vysl = []
    for p in prijate:
        if vysl and p[3] < vysl[-1][4] - 3:
            if p[2] > vysl[-1][2]:
                vysl[-1] = p
            continue
        vysl.append(p)
    pary = [(rid, t, citat[k_mezere(citat, od, -1):k_mezere(citat, do, 1)].strip()) for rid, t, _, od, do in vysl]
    # krátký kus nebo délka hodně jiná než řádek TužkyOCR = zlomek řádku nebo formule z jiného zápisu
    return [(rid, n) for rid, t, n in pary if len(n) >= 10 and 0.6 <= len(n) / max(len(t), 1) <= 1.6]


def navrhy(prace, precteno, radky_ruky):
    """{id řádku: (návrh textu, odkud)} pro řádky ruky (seznam záznamů z radky.json)."""
    po_stranach = {}
    for r in radky_ruky:
        po_stranach.setdefault((r["snimek"], r["strana"]), []).append(r)
    vysl = {}
    for strana, popis, druh, text in zapisy(precteno):
        if strana not in po_stranach:
            continue
        radky = []
        for r in sorted(po_stranach[strana], key=lambda r: r["y"]):
            tz = Path(prace) / "radky" / f"{r['snimek']:04d}" / f"{r['id']}.tz.txt"
            radky.append((r["id"], tz.read_text(encoding="utf-8").strip() if tz.exists() else ""))
        pary = (_pro_text([s.strip() for s in text.split("|")], radky) if druh == "text"
                else _pro_citat(text, radky))
        for rid, t in pary:
            if pouzitelny(t) and rid not in vysl:
                vysl[rid] = (t, f"{popis} ({'doslovný text' if druh == 'text' else 'citát, přibližně'})")
    return vysl


def napovedy(precteno, strany):
    """[(snimek, datum, osoby)] zápisů z precteno.tsv na daných stranách {(číslo, L/R)}: jména jako nápověda."""
    vysl = []
    if not precteno or not Path(precteno).exists():
        return vysl
    with open(precteno, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if strana_zapisu(r.get("snimek") or "") in strany and (r.get("osoby") or "").strip():
                vysl.append((r["snimek"], r.get("datum") or "", r["osoby"]))
    return vysl
