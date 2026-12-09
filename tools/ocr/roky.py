"""Rok a měsíc stran ze čtení TužkyOCR (radky.py, <id>.tz.txt): nápověda pro toho, kdo z přepsaných řádků skládá
celé zápisy, aby kvůli nadpisu roku nemusel otevírat sousední strany. Je to odhad ze strojového čtení, rozhoduje
obrázek; doklady jsou řádky, ze kterých odhad vzešel.

    from roky import zapis_roky
    zapis_roky(prace, {(snimek, strana), …}, cil / "roky.tsv", rozsah=(1756, 1784))
"""
import csv
import json
import re
from pathlib import Path

ROK = re.compile(r"(?<!\d)(1[5-8]\d\d)(?!\d)")
# Jen tvary, které se nepletou se jmény (Jan, Martin, Augustin, Julius): latinské pády, české a staročeské tvary,
# německé názvy a číslicové zkratky (7bris = září, Xbris = prosinec).
MESICE = [(n, re.compile(rf"(?<!\w)(?:{v})(?!\w)", re.I)) for n, v in [
    (1, r"januar\w*|jänner|ledna|leden"),
    (2, r"februar\w*|febr|hornung|února|únor|unora|wnora"),
    (3, r"martii|martio|martius|marty|martij|märz|března|březen|brzezna"),
    (4, r"aprili|aprilis|aprilj|april|dubna|duben"),
    (5, r"majo|maji|maij|maii|majus|mai|května|květen|kwietna"),
    (6, r"junio|junii|junij|juny|juni|června|červen|czerwna"),
    (7, r"julio|julii|julij|july|juli|července|červenec|czerwence"),
    (8, r"augusto|augusti|augustus|srpna|srpen"),
    (9, r"septemb\w*|7bris|7ber|září|zarzi|zarzy"),
    (10, r"octob\w*|oktob\w*|8bris|8ber|října|říjen|rzijna"),
    (11, r"novemb\w*|9bris|9ber|listopadu|listopad"),
    (12, r"decemb\w*|dezemb\w*|xbris|10bris|prosince|prosinec|prosynce"),
]]
ZPET = 30  # o kolik snímků nazpět se hledá rok a měsíc platný na začátku strany


def zapis_roky(prace, strany, cesta, rozsah=(1500, 1899)):
    """Pro každou stranu (snímek, L/R) rok a měsíc platné na jejím začátku a ty, které jsou na ní; zapíše roky.tsv.
    Letopočty mimo rozsah (roky knihy) se nepočítají: bývají to pozdější poznámky nebo špatně přečtená čísla."""
    prace, cache = Path(prace), {}

    def nalezy(sn):
        if sn not in cache:
            f = prace / "radky" / f"{sn:04d}" / "radky.json"
            cache[sn] = []
            for r in sorted(json.loads(f.read_text(encoding="utf-8"))["radky"] if f.exists() else [],
                            key=lambda r: (r["strana"], r["y"])):
                t = prace / "radky" / f"{sn:04d}" / f"{r['id']}.tz.txt"
                text = t.read_text(encoding="utf-8").strip() if t.exists() else ""
                roky = [int(x) for x in ROK.findall(text) if rozsah[0] <= int(x) <= rozsah[1]]
                mesice = [n for n, v in MESICE if v.search(text)]
                if roky or mesice:
                    cache[sn].append((r, text, roky, mesice))
        return cache[sn]

    def pred_stranou(sn, st):
        yield from reversed([x for x in nalezy(sn) if x[0]["strana"] < st])
        for k in range(sn - 1, max(0, sn - ZPET) - 1, -1):
            yield from reversed(nalezy(k))

    vysledek = []
    for sn, st in sorted(strany):
        na = [x for x in nalezy(sn) if x[0]["strana"] == st]
        rok = mesic = None
        for x in pred_stranou(sn, st):
            rok = rok or (x if x[2] else None)
            mesic = mesic or (x if x[3] else None)
            if rok and mesic:
                break
        doklady = []
        for x in [rok, mesic] + na[:4]:
            if x and all(x is not y for y in doklady):
                doklady.append(x)
        vysledek.append([f"{sn}{st}", rok[2][-1] if rok else "", ",".join(str(r) for x in na for r in x[2]),
                         mesic[3][-1] if mesic else "", ",".join(str(m) for x in na for m in x[3]),
                         " | ".join(f"{x[0]['id']}: {x[1]}" for x in doklady)])
    with open(cesta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["strana", "rok_na_zacatku", "roky_na_strane", "mesic_na_zacatku", "mesice_na_strane", "doklady"])
        w.writerows(vysledek)
    return vysledek
