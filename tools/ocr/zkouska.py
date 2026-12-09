"""Zkouška prostředí: přečte uměle vykreslený řádek textu modelem krakenu (zadaná cesta k modelu) nebo TužkouOCR
(--tuzka). Ověřuje jen, že nástroje běží; přesnost na vykresleném písmu nic neříká."""
import sys
import tempfile
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # konzole Windows neumí češtinu v cp1252

TEXT = "Pokrzten gest Jan Syn Waczlawa"

if "--tuzka" in sys.argv:
    import cv2
    import numpy as np
    from tuzkaocr import _models
    from tuzkaocr.ocr.recognizer import create_recognizer
    img = np.full((40, 620), 255, np.uint8)
    cv2.putText(img, TEXT, (6, 30), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.9, 0, 2)
    rec = create_recognizer(str(_models.resolve("rec-I-v2.onnx")), vocab_path=str(_models.resolve("vocab.json")))
    print("  TužkaOCR čte:", repr(rec.run_lines([img], workers=1)[0][0]))
else:
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    im = Image.new("L", (900, 96), 255)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 48)
    except OSError:
        font = ImageFont.load_default(size=48)
    ImageDraw.Draw(im).text((10, 20), TEXT, fill=0, font=font)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "zkouska.png"
        im.save(p)
        import subprocess
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("kraken_krok.py")), "cti", sys.argv[1], "z", d,
                            "--procesu", "1"])
        if r.returncode:
            sys.exit(r.returncode)
        print("  kraken čte:", repr((Path(d) / "zkouska.z.txt").read_text(encoding="utf-8")))
