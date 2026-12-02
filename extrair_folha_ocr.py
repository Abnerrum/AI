"""Le a folha (Relacao de Calculo) quando o PDF usa fonte Type 3 (texto nao extraivel), a partir das palavras do OCR do Windows.

Uso: python -I extrair_folha_ocr.py <pasta com p01.txt, p02.txt... (x,y,w,h,texto por palavra)> <csv de saida>
Por colaborador: nome, matricula, cargo, organograma, situacao, proventos, descontos; liquido = proventos - descontos (o numero do
liquido nem sempre sai no OCR, mas proventos e descontos sim). Confere a soma com a pagina 'Total Empresa'.
Gerar as palavras: ocr_pdf (PowerShell, Windows.Data.Pdf + Windows.Media.Ocr).
"""
import sys, os, re, csv, glob

pasta, saida = sys.argv[1], sys.argv[2]


def num(t):
    t = t.replace("o", "0").replace("O", "0").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})*,\d{2}", t):
        return float(t.replace(".", "").replace(",", "."))
    return None


def paginas():
    for f in sorted(glob.glob(os.path.join(pasta, "p*.txt"))):
        ws = []
        for l in open(f, encoding="utf-8-sig"):
            p = l.rstrip("\n").split("\t")
            if len(p) >= 5:
                ws.append((int(p[0]), int(p[1]), int(p[2]), int(p[3]), "\t".join(p[4:])))
        yield os.path.basename(f), ws


def linha(ws, y, x0, x1, tol=18):
    return sorted([w for w in ws if abs(w[1] - y) <= tol and x0 <= w[0] <= x1], key=lambda w: w[0])


def valor_a_direita(ws, rotulo, x0, x1):
    y = rotulo[1]
    for w in linha(ws, y, x0, x1):
        v = num(w[4])
        if v is not None:
            return v
    return None


regs, totais = [], []
for nome, ws in paginas():
    funcs = sorted([w for w in ws if w[4].lower().startswith("func") and w[0] < 100], key=lambda w: w[1])
    blocos = [(f, (funcs[i + 1][1] - 15) if i + 1 < len(funcs) else 10 ** 6) for i, f in enumerate(funcs)]
    for f, fim in blocos:
        bl = [w for w in ws if f[1] - 20 <= w[1] < fim]
        cab = " ".join(w[4] for w in linha(bl, f[1], 100, 1300))
        m = re.search(r"(\d{3,6})\s+(.+?)(?:\s+Adm|$)", cab)
        if not m:
            cab2 = " ".join(w[4] for w in sorted([w for w in bl if f[1] < w[1] <= f[1] + 60 and w[0] > 100], key=lambda w: (w[1] // 12, w[0])))
            m = re.search(r"(\d{3,6})\s+([A-ZÀ-Ú][A-ZÀ-Ú ]+)", cab2)
        mat, nome_c = (m.group(1), m.group(2).strip()) if m else ("", cab)
        cargo = " ".join(w[4] for w in linha(bl, f[1] + 47, 100, 1000, 25)).replace("Cargo:", "").replace("cargo:", "").strip()
        org = ""
        for w in bl:
            if w[4].lower().startswith("organograma"):
                org = " ".join(x[4] for x in linha(bl, w[1], w[0], 2400)).replace(w[4], "").strip()
        sit = ""
        for w in bl:
            if w[4].lower().startswith("situa"):
                sit = " ".join(x[4] for x in linha(bl, w[1], w[0] + 1, 2400)).strip()
        prov = desc = None
        for w in bl:
            if w[4].startswith("Proventos"):
                prov = valor_a_direita(bl, w, w[0] + 60, 1250)
            if w[4].startswith("Descontos"):
                desc = valor_a_direita(bl, w, w[0] + 60, 1740)
        regs.append([nome, mat, nome_c, cargo, org, sit, prov, desc, round((prov or 0) - (desc or 0), 2) if prov is not None and desc is not None else None])
    if not funcs:  # pagina de totais
        for w in ws:
            if w[4].startswith("Proventos") and w[0] < 100 and w[1] < 1500:
                p = valor_a_direita(ws, w, w[0] + 60, 1250)
                d = None
                for w2 in ws:
                    if w2[4].startswith("Descontos") and abs(w2[1] - w[1]) < 20:
                        d = valor_a_direita(ws, w2, w2[0] + 60, 1740)
                totais.append((nome, p, d))

with open(saida, "w", encoding="utf-8-sig", newline="") as fh:
    cw = csv.writer(fh, delimiter=";")
    cw.writerow(["pagina", "matricula", "colaborador", "cargo", "organograma", "situacao", "proventos", "descontos", "liquido"])
    cw.writerows(regs)
ok = [r for r in regs if r[8] is not None]
print("colaboradores:", len(regs), "| com valores:", len(ok), "| sem valor:", [(r[0], r[1], r[2]) for r in regs if r[8] is None])
print("soma proventos: %.2f | soma descontos: %.2f | soma liquido: %.2f" % (sum(r[6] or 0 for r in regs), sum(r[7] or 0 for r in regs), sum(r[8] or 0 for r in regs)))
print("totais da empresa (paginas de resumo):", totais)
