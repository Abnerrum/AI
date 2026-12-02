import sys, json, io
import pymupdf
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

pdf, saida = sys.argv[1], sys.argv[2]
ocr = RapidOCR()
d = pymupdf.open(pdf)
res = []
for i, p in enumerate(d):
    pix = p.get_pixmap(dpi=150)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    out, _ = ocr(np.array(img))
    itens = []
    for box, txt, conf in (out or []):
        xs = [pt[0] for pt in box]; ys = [pt[1] for pt in box]
        itens.append({"x": min(xs), "y": sum(ys) / 4, "t": txt, "c": float(conf)})
    # agrupa em linhas (tolerancia 12 px) e ordena por x
    itens.sort(key=lambda r: r["y"])
    linhas = []
    for it in itens:
        if linhas and abs(linhas[-1][0] - it["y"]) < 12:
            linhas[-1][1].append(it)
        else:
            linhas.append([it["y"], [it]])
    txt_linhas = [" ".join(z["t"] for z in sorted(l[1], key=lambda r: r["x"])) for l in linhas]
    res.append({"pagina": i + 1, "linhas": txt_linhas})
    if (i + 1) % 10 == 0:
        print("pag", i + 1, flush=True)
json.dump(res, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
print("fim", len(res))
