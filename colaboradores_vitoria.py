"""Lista os colaboradores de Vitoria (AXT VITORIA Matriz/Filial e TXM VITORIA) a partir dos PDFs de folha de outubro.

Uso: python -I colaboradores_vitoria.py <pasta dos PDFs de outubro> <saida.xlsx> [planilhas com CPF (xlsx) ...]
Colunas: empresa do vinculo, nome completo, CPF, funcao (cargo), data de admissao, salario.
O PDF de folha nao traz CPF: ele e preenchido quando o nome aparece em alguma planilha de cadastro informada.
"""
import sys, os, re, zlib, datetime, unicodedata, warnings
import openpyxl
from openpyxl.styles import Font, PatternFill
warnings.filterwarnings("ignore")

pasta, saida, *cadastros = sys.argv[1:]
EXTRATOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extrair_folha_pdf.py")
VINCULOS = [("AXT VITORIA FILIAL.pdf", "AXT VITORIA - FILIAL"),
            ("AXT VITORIA MATRIZ.pdf", "AXT VITORIA - MATRIZ"),
            ("TXM VITORIA.pdf", "TXM VITORIA")]


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


def num(s):
    return float(s.replace(".", "").replace(",", "."))


# funcoes de leitura do PDF (paginas / linhas) reaproveitadas do extrator
fonte = open(EXTRATOR, encoding="utf-8").read().split("registros = []")[0]
fonte = fonte.replace("pdf, saida = sys.argv[1], sys.argv[2]", "pdf = PDF_ATUAL")

# CPF: procura em planilhas de cadastro (coluna 'CPF' ao lado de 'Nome')
cpf_por_nome = {}
for c in cadastros:
    try:
        wb = openpyxl.load_workbook(c, read_only=True, data_only=True)
    except Exception:
        continue
    for ws in wb:
        linhas = list(ws.iter_rows(values_only=True))
        if not linhas:
            continue
        cab = [norm(x) for x in linhas[0]]
        if "NOME" in cab and "CPF" in cab:
            i_n, i_c = cab.index("NOME"), cab.index("CPF")
            for r in linhas[1:]:
                if r[i_n] and r[i_c]:
                    cpf_por_nome[norm(r[i_n])] = str(r[i_c]).strip()

linhas_saida = []
for arq, vinculo in VINCULOS:
    ns = {"__name__": "x", "PDF_ATUAL": os.path.join(pasta, arq)}
    sys.argv = [sys.argv[0], "x", "y"]
    exec(fonte, ns)
    pagina_linhas = []
    for d in ns["paginas"](ns["data"]):
        pagina_linhas += ns["linhas_da_pagina"](d)
    atual = None
    for ln in pagina_linhas:
        m = re.match(r"Func:\s*(\d+)\s+(.*?)\s+Adm\s+(\d{2}/\d{2}/\d{4})\s+Dem\s*(\d{2}/\d{2}/\d{4})?", ln)
        if m:
            atual = {"vinculo": vinculo, "nome": m.group(2).strip(),
                     "adm": datetime.datetime.strptime(m.group(3), "%d/%m/%Y"), "cargo": "", "salario": None,
                     "situacao": "", "organograma": ""}
            if m.group(4):
                atual["situacao"] = "Demitido em " + m.group(4)
            linhas_saida.append(atual)
            continue
        if atual is None:
            continue
        m = re.match(r"Cargo:\s*(.*?)\s+C\.H\.M:.*?Sal.rio:\s*([\d.,]+)", ln)
        if m:
            atual["cargo"], atual["salario"] = m.group(1).strip(), num(m.group(2))
        # a situacao pode vir na mesma linha ou na linha seguinte (quando o cargo quebra a linha)
        m = re.search(r"Situa..o:\s*(.*)$", ln)
        if m and not atual["situacao"]:
            atual["situacao"] = m.group(1).strip() or "(em branco no PDF)"
        if re.match(r"Cargo:", ln):
            continue
        m = re.match(r"Filial:.*?Organograma:\s*(.*)$", ln)
        if m:
            atual["organograma"] = m.group(1).strip()

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Colaboradores Vitoria"
ws.append(["Empresa do vínculo", "Nome completo", "CPF", "Função", "Data de admissão", "Salário (R$)", "Situação",
           "Organograma (PDF)", "Centro de custo (preencher)"])
sem_cpf = 0
for r in sorted(linhas_saida, key=lambda r: (r["vinculo"], r["nome"])):
    cpf = cpf_por_nome.get(norm(r["nome"]), "")
    sem_cpf += 0 if cpf else 1
    ws.append([r["vinculo"], r["nome"], cpf, r["cargo"], r["adm"], r["salario"], r["situacao"], r["organograma"], ""])
for row in ws.iter_rows(min_row=2):
    row[4].number_format = "dd/mm/yyyy"
    row[5].number_format = "#,##0.00"
for cell in ws[1]:
    cell.font = Font(bold=True)
    cell.fill = PatternFill("solid", fgColor="D9D9D9")
for col in ws.columns:
    ws.column_dimensions[col[0].column_letter].width = min(48, max(12, max(len(str(x.value or "")) for x in col) + 2))
ws.freeze_panes = "A2"
wb.save(saida)
por = {}
for r in linhas_saida:
    por[r["vinculo"]] = por.get(r["vinculo"], 0) + 1
print("colaboradores:", len(linhas_saida), por, "| sem CPF:", sem_cpf, "| cadastros com CPF lidos:", len(cpf_por_nome))
