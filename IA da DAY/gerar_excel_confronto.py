import sys, csv, io, os
from collections import OrderedDict
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

src, saida = sys.argv[1], sys.argv[2]
rows = OrderedDict()
with open(src, encoding="utf-8-sig", newline="") as f:
    rd = csv.reader(f, delimiter=";")
    hdr = next(rd)
    for r in rd:
        r += [""] * (len(hdr) - len(r))
        rows[r[0]] = dict(zip(hdr, r))  # ultima linha de cada OS vence

def cat(c):
    c = c.lower().replace("_", " ")
    if c.startswith("ok"): return "ok"
    if "pagamento" in c: return "pagamento"
    if "divergencia" in c or "sem orcamento" in c: return "divergencia"
    if "peca nao cadastrada" in c: return "peca"
    if "venda" in c or "pendente" in c or "aguarda" in c: return "venda"
    if "nao aplicavel" in c: return "naoaplicavel"
    return "outros"

grupos = {k: [] for k in ["pagamento", "divergencia", "peca", "venda", "naoaplicavel", "outros", "ok"]}
for os_, d in rows.items():
    grupos[cat(d["categoria"])].append(d)

COLS = ["OS", "categoria", "OS_fabricante", "cliente", "modelo", "status_COS", "pecas_usadas", "valor_orcamento",
        "itens_orcamento", "pagamento", "pago", "restante", "mensagem_erro", "observacao"]
TIT = ["OS", "Situacao", "OS fabricante", "Cliente", "Modelo", "Status da OS", "Pecas usadas (codigo | ID | delivery)",
       "Valor do orcamento (R$)", "Itens / servicos / desconto", "Pagamento", "Pago (R$)", "Restante (R$)",
       "Mensagem de erro", "Observacao"]
LARG = [9, 24, 14, 26, 16, 30, 40, 14, 44, 38, 11, 12, 40, 56]
thin = Side(style="thin", color="BBBBBB")
B = Border(top=thin, bottom=thin, left=thin, right=thin)

wb = Workbook()
rs = wb.active; rs.title = "Resumo"
rs["A1"] = "Confronto valor pago x orcamento e venda GSPN - 88 OS (Venda/Contigo)"
rs["A1"].font = Font(bold=True, size=14)
rs["A2"] = "Gerado em " + datetime.now().strftime("%d/%m/%Y %H:%M") + " - relatorio PARCIAL: OS ja analisadas ate agora."
rs["A2"].font = Font(italic=True)
analisadas = len(rows)
lin = [("Situacao", "OS"),
       ("Liberadas sem erro (OK)", len(grupos["ok"])),
       ("Erro de pagamento (sem pagamento / orcamento vazio)", len(grupos["pagamento"])),
       ("Divergencia de valor / desconto", len(grupos["divergencia"])),
       ("Peca nao cadastrada no COS", len(grupos["peca"])),
       ("Venda GSPN pendente / erro de venda", len(grupos["venda"])),
       ("Nao aplicavel (cancelada)", len(grupos["naoaplicavel"])),
       ("Outras", len(grupos["outros"])),
       ("TOTAL analisadas", analisadas),
       ("Total da lista", 88),
       ("Ainda nao analisadas", 88 - analisadas)]
for i, (a, b) in enumerate(lin, 4):
    rs.cell(row=i, column=1, value=a).border = B
    rs.cell(row=i, column=2, value=b).border = B
for c in (rs["A4"], rs["B4"]):
    c.fill = PatternFill("solid", fgColor="1F4E78"); c.font = Font(bold=True, color="FFFFFF")
rs.column_dimensions["A"].width = 56; rs.column_dimensions["B"].width = 10

def aba(nome, lista, cor):
    ws = wb.create_sheet(nome)
    for i, (t, w) in enumerate(zip(TIT, LARG), 1):
        c = ws.cell(row=1, column=i, value=t)
        c.fill = PatternFill("solid", fgColor=cor); c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center"); c.border = B
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[1].height = 36
    for r, d in enumerate(lista, 2):
        for i, k in enumerate(COLS, 1):
            c = ws.cell(row=r, column=i, value=d.get(k, ""))
            c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = B
    ws.freeze_panes = "B2"
    if lista: ws.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(COLS)), 1 + len(lista))

aba("Erro de pagamento", grupos["pagamento"], "C00000")
aba("Divergencias", grupos["divergencia"], "C55A11")
aba("Peca nao cadastrada", grupos["peca"], "7F6000")
aba("Venda GSPN pendente", grupos["venda"], "7030A0")
aba("Nao aplicavel", grupos["naoaplicavel"], "595959")
aba("OK (liberadas)", grupos["ok"], "548235")

os.makedirs(os.path.dirname(saida), exist_ok=True)
wb.save(saida)
print("ok", saida, {k: len(v) for k, v in grupos.items()})
