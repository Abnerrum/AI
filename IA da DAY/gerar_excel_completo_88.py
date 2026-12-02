import csv, sys, os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

orig_csv, res_csv, saida = sys.argv[1], sys.argv[2], sys.argv[3]

orig = {}
with open(orig_csv, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f, delimiter=";"):
        orig[r["OS"].strip()] = r
lista88 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anexos", "2026-12-02", "os_venda_contigo_88.txt")
with open(lista88, encoding="utf-8-sig") as f:
    nums = ["".join(ch for ch in ln if ch.isdigit()) for ln in f]
nums = [n for n in nums if n]
for n in nums:
    orig.setdefault(n, {"OS": n})
ordem = nums

res = {}
with open(res_csv, encoding="utf-8-sig", newline="") as f:
    rd = csv.reader(f, delimiter=";")
    hdr = next(rd)
    for r in rd:
        if not r or not r[0].strip():
            continue
        r += [""] * (len(hdr) - len(r))
        res[r[0].strip()] = dict(zip(hdr, r[:len(hdr)]))


def grupo(c):
    c = c.lower().replace("_", " ")
    if c.startswith("ok"): return "OK (liberada)"
    if "pagamento" in c: return "Erro de pagamento"
    if "divergencia" in c or "sem orcamento" in c: return "Divergencia de valor/desconto"
    if "peca nao cadastrada" in c: return "Peca nao cadastrada"
    if "nao aplicavel" in c: return "Nao aplicavel"
    return "Outros / pendente"


COR = {"OK (liberada)": "548235", "Erro de pagamento": "C00000", "Divergencia de valor/desconto": "C55A11",
       "Peca nao cadastrada": "7F6000", "Nao aplicavel": "595959", "Outros / pendente": "7030A0"}
thin = Side(style="thin", color="BBBBBB")
B = Border(top=thin, bottom=thin, left=thin, right=thin)

COLS = [("OS", 9), ("Atendimento (lista)", 12), ("Tipo (lista)", 11), ("Status na lista", 11),
        ("Situacao do confronto", 26), ("Grupo", 24), ("OS fabricante", 14), ("Cliente", 26), ("Modelo", 16),
        ("Status da OS no COS", 32), ("Pecas usadas (codigo | ID | delivery)", 42), ("Valor do orcamento (R$)", 14),
        ("Itens / servicos / desconto lancados", 46), ("Pagamento (forma | valor | data | autorizacao)", 40),
        ("Pago (R$)", 11), ("Restante (R$)", 12), ("Mensagem de erro", 40), ("Observacao / o que foi feito", 60)]

linhas = []
for os_ in ordem:
    o = orig[os_]
    d = res.get(os_)
    if d:
        g = grupo(d.get("categoria", ""))
        linhas.append([os_, o.get("Atendimento", ""), o.get("Tipo", ""), o.get("Status OS", ""),
                       d.get("categoria", "").replace("_", " "), g, d.get("OS_fabricante", ""), d.get("cliente", ""),
                       d.get("modelo", ""), d.get("status_COS", ""), d.get("pecas_usadas", ""),
                       d.get("valor_orcamento", ""), d.get("itens_orcamento", ""), d.get("pagamento", ""),
                       d.get("pago", ""), d.get("restante", ""), d.get("mensagem_erro", ""), d.get("observacao", "")])
    else:
        linhas.append([os_, o.get("Atendimento", ""), o.get("Tipo", ""), o.get("Status OS", ""),
                       "nao analisada", "Nao analisada", "", "", "", "", "", "", "", "", "", "", "", ""])
COR["Nao analisada"] = "000000"

wb = Workbook()
rs = wb.active
rs.title = "Resumo"
rs["A1"] = "Confronto valor pago x orcamento e venda GSPN - 88 OS (Venda / Contigo)"
rs["A1"].font = Font(bold=True, size=14)
rs["A2"] = "Gerado em " + datetime.now().strftime("%d/%m/%Y %H:%M") + ". Base: lista das 88 OS (Atendimento Venda + Tipo Contigo) + resultado de cada OS no COS."
rs["A2"].font = Font(italic=True)
cont = {}
for l in linhas:
    cont[l[5]] = cont.get(l[5], 0) + 1
rs.cell(row=4, column=1, value="Situacao").font = Font(bold=True, color="FFFFFF")
rs.cell(row=4, column=2, value="OS").font = Font(bold=True, color="FFFFFF")
rs.cell(row=4, column=3, value="Percentual").font = Font(bold=True, color="FFFFFF")
for c in (1, 2, 3):
    rs.cell(row=4, column=c).fill = PatternFill("solid", fgColor="1F4E78")
r = 5
for k in ["OK (liberada)", "Peca nao cadastrada", "Divergencia de valor/desconto", "Erro de pagamento",
          "Nao aplicavel", "Outros / pendente", "Nao analisada"]:
    if k in cont:
        rs.cell(row=r, column=1, value=k).border = B
        rs.cell(row=r, column=2, value=cont[k]).border = B
        rs.cell(row=r, column=3, value=f"{cont[k] / len(linhas):.0%}").border = B
        r += 1
rs.cell(row=r, column=1, value="TOTAL").font = Font(bold=True)
rs.cell(row=r, column=2, value=len(linhas)).font = Font(bold=True)
r += 2
notas = [
    "Regras aplicadas: pecas lancadas no Orcamento (todos os codigos); peca com valor maior que o pago -> Desconto (maximo 60% do subtotal);",
    "peca com valor menor que o pago -> divergencia (nao se inventa servico); sem pagamento/estornado -> erro de pagamento (nao mexe);",
    "peca fora do cadastro do COS -> so anotada; cancelada/entregue -> nao aplicavel.",
    "OK = rascunho salvo + venda GSPN (quando a OS nao tinha OS fabricante) + Liberar. Nas OS com OS fabricante a venda ja existia: foi direto para Liberar.",
    "Pendencia: OS com varias pecas e sem OS fabricante - qual ID usar na venda GSPN (aguarda orientacao).",
    "Observacao: parte das OS foi processada por outra sessao do agente; as informacoes vem do registro (CSV) de cada OS.",
]
for n in notas:
    rs.cell(row=r, column=1, value=n)
    r += 1
rs.column_dimensions["A"].width = 44
rs.column_dimensions["B"].width = 10
rs.column_dimensions["C"].width = 12


def aba(nome, lst, cor):
    ws = wb.create_sheet(nome[:31])
    for i, (t, w) in enumerate(COLS, 1):
        c = ws.cell(row=1, column=i, value=t)
        c.fill = PatternFill("solid", fgColor=cor)
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        c.border = B
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[1].height = 36
    for rr, l in enumerate(lst, 2):
        for i, v in enumerate(l, 1):
            c = ws.cell(row=rr, column=i, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = B
        ws.cell(row=rr, column=6).fill = PatternFill("solid", fgColor={"548235": "E2EFDA", "C00000": "F8CBAD", "C55A11": "FCE4D6", "7F6000": "FFF2CC", "595959": "EDEDED", "7030A0": "E4DFEC", "000000": "D9D9D9"}[COR[l[5]]])
    ws.freeze_panes = "B2"
    if lst:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{1 + len(lst)}"


aba("Todas as 88 OS", linhas, "1F4E78")
for k in ["Erro de pagamento", "Divergencia de valor/desconto", "Peca nao cadastrada", "Nao aplicavel", "Outros / pendente", "OK (liberada)"]:
    sub = [l for l in linhas if l[5] == k]
    if sub:
        aba(k.replace("/", "-"), sub, COR[k])

os.makedirs(os.path.dirname(saida), exist_ok=True)
wb.save(saida)
print("ok", saida, cont)
