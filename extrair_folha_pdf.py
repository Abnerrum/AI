"""Extrai o liquido por colaborador do PDF 'Relacao de Calculo' (sistema de folha).

Uso: python -I extrair_folha_pdf.py <pdf> <csv de saida>
Os PDFs tem texto simples (WinAnsi, Tj com posicao x/y): agrupa por linha (y) e le os blocos
'Func: ... Cargo: ... Filial: ... Organograma: ... Proventos/Descontos/Liquido'.
Imprime so um resumo (qtde, soma do liquido, total do PDF) para nao estourar a saida.
"""
import re, sys, zlib, csv, collections

pdf, saida = sys.argv[1], sys.argv[2]
data = open(pdf, "rb").read()

ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}


def unescape(raw):
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i:i + 1]
        if c == b"\\":
            n = raw[i + 1:i + 2]
            if n in ESC:
                out += ESC[n]; i += 2; continue
            m = re.match(rb"[0-7]{1,3}", raw[i + 1:])
            if m:
                out.append(int(m.group(0), 8) & 0xFF); i += 1 + len(m.group(0)); continue
            i += 1; continue
        out += c; i += 1
    return out.decode("cp1252", "replace")


def paginas(data):
    pags = []
    for s in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            d = zlib.decompress(s)
        except Exception:
            # stream truncado/com lixo no fim: aproveita o que der para decodificar (paginas com muitos colaboradores)
            try:
                d = zlib.decompressobj().decompress(s)
            except Exception:
                continue
        if b"BT" in d and b"ET" in d and b"Tj" in d:
            pags.append(d)
    return pags


def linhas_da_pagina(d):
    itens = []
    # 'ET' so vale como operador no inicio da linha (nomes como DIRETOR/NETO contem 'ET')
    for m in re.finditer(rb"\nBT\s+([\d.\-]+)\s+([\d.\-]+)\s+Td\s*(.*?)\nET(?=\s)", d, re.S):
        x, y = float(m.group(1)), float(m.group(2))
        textos = re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", m.group(3), re.S)
        if textos:
            itens.append((round(y, 1), x, "".join(unescape(t) for t in textos)))
    por_y = collections.defaultdict(list)
    for y, x, t in itens:
        por_y[y].append((x, t))
    return [" ".join(t for x, t in sorted(por_y[y])) for y in sorted(por_y, reverse=True)]


def num(s):
    return float(s.replace(".", "").replace(",", "."))


registros = []
empresa = ""
total_pdf = None
tipos = []
atual = None
em_totais = False  # depois de 'Total Empresa:' a linha Proventos/Liquido e o total geral
for n, d in enumerate(paginas(data), 1):
    # o colaborador pode comecar numa pagina e terminar na seguinte: nao zerar 'atual' entre paginas
    for ln in linhas_da_pagina(d):
        if ln.startswith("Total Empresa"):
            em_totais = True
        m = re.match(r"Empresa:\s*(.*?)\s+\d{2}/\d{2}/\d{4}", ln)
        if m and not empresa:
            empresa = m.group(1)
        m = re.match(r"Func:\s*(\d+)\s+(.*?)\s+Adm\s+(\d{2}/\d{2}/\d{4})\s+Dem\s*(\d{2}/\d{2}/\d{4})?", ln)
        if m:
            atual = {"pagina": n, "func": m.group(1), "nome": m.group(2).strip(), "admissao": m.group(3),
                     "demissao": m.group(4) or "", "cargo": "", "filial": "", "organograma": "", "situacao": "",
                     "proventos": 0.0, "descontos": 0.0, "liquido": 0.0, "prolabore": False}
            registros.append(atual)
            continue
        if atual is not None:
            m = re.match(r"Cargo:\s*(.*?)\s+C\.H\.M:.*?Situa..o:\s*(.*)$", ln)
            if m:
                atual["cargo"], atual["situacao"] = m.group(1).strip(), m.group(2).strip()
                continue
            m = re.match(r"Filial:\s*(\d+).*?Organograma:\s*(.*)$", ln)
            if m:
                atual["filial"], atual["organograma"] = m.group(1), m.group(2).strip()
                continue
            if re.search(r"\bPro-Labore\b", ln, re.I):
                atual["prolabore"] = True
        m = re.match(r"Proventos:\s*([\d.,]+)\s+Vantagens:\s*([\d.,]+)\s+Descontos:\s*([\d.,]+)\s+L.quido:\s*([\d.,]+)", ln)
        if m:
            if not em_totais and atual is not None and not atual.get("fechado"):
                atual["proventos"], atual["descontos"], atual["liquido"] = num(m.group(1)), num(m.group(3)), num(m.group(4))
                atual["fechado"] = True
            elif em_totais:
                total_pdf = num(m.group(4))  # linha 'Totais' do resumo geral
            continue
        m = re.match(r"(\d) - (Empregado|Diretor|Estagi.rio|Aut.nomo|Aprendiz|[A-Za-z]+)\s+(\d+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)", ln)
        if m:
            tipos.append((m.group(2), int(m.group(3)), num(m.group(6))))

with open(saida, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["pagina", "func", "nome", "admissao", "demissao", "cargo", "situacao", "filial", "organograma",
                "proventos", "descontos", "liquido", "prolabore"])
    for r in registros:
        w.writerow([r["pagina"], r["func"], r["nome"], r["admissao"], r["demissao"], r["cargo"], r["situacao"],
                    r["filial"], r["organograma"], f"{r['proventos']:.2f}", f"{r['descontos']:.2f}",
                    f"{r['liquido']:.2f}", int(r["prolabore"])])

soma = sum(r["liquido"] for r in registros)
soma_sem_pl = sum(r["liquido"] for r in registros if not r["prolabore"])
print(f"{empresa} | paginas={len(paginas(data))} | colaboradores={len(registros)} | soma liquido={soma:.2f} | "
      f"sem pro-labore={soma_sem_pl:.2f} | total PDF={total_pdf} | tipos={tipos}")
