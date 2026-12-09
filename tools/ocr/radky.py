"""Rozdělí skeny knihy na řádky (rozložení TužkaOCR) a ke každému řádku uloží výřez, rámeček, čtení TužkouOCR a
vektor stylu písma (po úpravě kontrastu). Běží v prostředí s TužkaOCR; hotové snímky přeskočí.

    python radky.py <složka skenů> <složka řádků>

Výstup na snímek: <řádky>/<snímek>/<snímek><L|R>_<nn>.png (výška 80 px, vyrovnáno podle účaří), .tz.txt (TužkaOCR)
a radky.json (rámečky v pixelech skenu, styl). Strana L/R je podle středu řádku vůči středu skenu (dvojstrana).
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import tuzkaocr.pipeline as pl
from tuzkaocr import _models
from tuzkaocr.config import Config
from tuzkaocr.domains import DomainRegistry, build_domain_config
from tuzkaocr.ocr.recognizer import create_recognizer
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spolecne import cislo_snimku  # noqa: E402

VYSKA_VYREZU = 80
TMAVY_PRUH = 80
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
base = Config()
cfg = build_domain_config(base, DomainRegistry(base).resolve("handwritten"), explicit_overrides={})
proc = pl.PageProcessor(cfg)
styl_rec = proc.recognizer
hs = cfg.height_scale or 1.0
cteni = create_recognizer(str(_models.resolve("rec-I-v2.onnx")), vocab_path=str(_models.resolve("vocab.json")))
VYCHOZI_H = pl._TARGET_H


def vyrez(img, line, s, vyska, nasobek, okraj):
    pl._TARGET_H = vyska
    try:
        g, _ = pl._extract_crop(img, line.baseline, line.heights[0] * nasobek, line.heights[1] * nasobek, ds=s,
                                endpoint_ext=okraj)
    finally:
        pl._TARGET_H = VYCHOZI_H
    return g


def styl(gray):
    gray = pl._contrast_stretch(gray, *pl._contrast_stats(gray))
    gray = styl_rec._prepare_crop(gray)
    vec = styl_rec.style_session.run(None, {
        "image": gray.astype(np.float32)[None, None] / 255.0,
        "lengths": np.asarray([(gray.shape[1] + 1) // 2], dtype=np.int64),
    })[0].mean(axis=0)
    return vec, int(gray.shape[1])


def to40(g):
    return cv2.resize(g, (max(1, int(g.shape[1] * 40 / g.shape[0])), 40), interpolation=cv2.INTER_AREA)


skeny = sorted(p for p in src.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".tif", ".tiff")
               and not p.stem.endswith("_s"))  # _s = zmenšený náhled ze stahovacích skriptů
for img_path in skeny:
    sn = cislo_snimku(img_path.stem)
    if sn is None:
        print(f"{img_path.name}: v názvu není číslo snímku, přeskočeno", flush=True)
        continue
    out = dst / f"{sn:04d}"
    if (out / "radky.json").exists():
        continue
    out.mkdir(parents=True, exist_ok=True)
    img = cv2.imread(str(img_path))
    h, w = img.shape[:2]
    lp = proc._layout_pass(img)
    s = lp["img_scale"]
    strany = {"L": [], "R": []}
    for region in lp["regions"]:
        pl._pitch_calibrate(region.lines)
        for line in region.lines:
            g = vyrez(img, line, s, VYSKA_VYREZU, 1.15, 0.1)
            # světlé písmo na tmavém pruhu je štítek archivu na skenu (VČA: CZ_215000010_…_sign-…), ne zápis
            if g is None or np.median(g) < TMAVY_PRUH:
                continue
            xs = [x * s for x, _ in line.baseline]
            ys = [y * s for _, y in line.baseline]
            gs = vyrez(img, line, s, VYCHOZI_H, hs, cfg.crop_endpoint_ext)
            vec, sirka = styl(gs) if gs is not None else (None, 0)
            strana = "L" if (min(xs) + max(xs)) / 2 < w / 2 else "R"
            strany[strana].append({
                "y": round(float(np.mean(ys))), "x0": round(min(xs)), "x1": round(max(xs)),
                "top": round(max(0, min(ys) - line.heights[0] * 1.15 * s)),
                "bottom": round(min(h, max(ys) + line.heights[1] * 1.15 * s)),
                "sirka": sirka, "styl": None if vec is None else vec.round(5).tolist(), "_g": g})
    radky = []
    for strana, ls in strany.items():
        ls.sort(key=lambda r: (r["y"], r["x0"]))
        if not ls:
            continue
        texty = cteni.run_lines([to40(r["_g"]) for r in ls], workers=4)
        for i, (r, t) in enumerate(zip(ls, texty)):
            rid = f"{sn:04d}{strana}_{i:02d}"
            cv2.imwrite(str(out / f"{rid}.png"), r.pop("_g"))
            (out / f"{rid}.tz.txt").write_text(t[0].strip(), encoding="utf-8")
            radky.append({"id": rid, "snimek": sn, "strana": strana, **r})
    (out / "radky.json").write_text(json.dumps({"soubor": img_path.stem, "w": w, "h": h, "radky": radky}),
                                    encoding="utf-8")
    print(sn, len(strany["L"]), len(strany["R"]), flush=True)
