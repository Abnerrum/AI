"""Prepara a troca da conta 2.04.09.04 (tarifas de maquina de cartao) pelos relatorios Cielo e Getnet.

Uso: python -I gerar_tarifas_cartao_stage.py <dre_rows.pkl> <pasta 03 EXTRATO CIELO-GETNET> <stage_saida.xlsx>
Abas do stage: BD (linhas novas, A:M), DEL (linhas do BD-DRE a excluir), ANT (linhas de antecipacao a recategorizar),
RESUMO (empresa x mes: excluido x novo), EXCLUIDAS (detalhe do que sai).
Linhas novas: uma por dia da venda, operadora e empresa (soma de Taxa/tarifa do relatorio).
"""
import sys, os, glob, pickle, datetime, collections, unicodedata, warnings
import openpyxl
warnings.simplefilter("ignore")

pkl, base, saida = sys.argv[1], sys.argv[2], sys.argv[3]
rows = pickle.load(open(pkl, "rb"))[1:]

CNPJ_EMP = {
    "09.239.487/0001-34": "NUCLEO MATRIZ", "09.239.487/0003-04": "NUCLEO FILIAL",
    "37.914.170/0001-91": "AXT ANAPOLIS", "38.288.821/0001-48": "AXT MATRIZ",
    "38.288.821/0002-29": "AXT BURITI", "38.288.821/0003-00": "AXT FILIAL",
    "05.306.706/0001-08": "AXT VIA",
}
GETNET_ARQ = {"NUCLEO Matriz": "NUCLEO MATRIZ", "AXT Goiania Matriz": "AXT MATRIZ", "AXT Goiania Filial": "AXT FILIAL",
              "AXT Anapolis": "AXT ANAPOLIS", "AXT VIA": "AXT VIA"}


def norm(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()


def pdata(s):
    if isinstance(s, datetime.datetime):
        return s
    return datetime.datetime.strptime(str(s)[:10], "%d/%m/%Y")


# ---- relatorios: (empresa, operadora, data) -> [soma taxa, qtd vendas com taxa]
novo = collections.defaultdict(lambda: [0.0, 0])
for f in glob.glob(os.path.join(base, "EXTRATO GET NET 2026", "Vendas Getnet - * - 2026.xlsx")):
    nome = os.path.basename(f)[len("Vendas Getnet - "):-len(" - 2026.xlsx")]
    if nome not in GETNET_ARQ:
        continue
    emp = GETNET_ARQ[nome]
    ws = openpyxl.load_workbook(f, data_only=True).worksheets[0]  # aba CARTOES (a aba PIX tem taxa zero)
    lin = list(ws.iter_rows(values_only=True))
    hi = [i for i, r in enumerate(lin) if r and r[0] == "ESTABELECIMENTO COMERCIAL"][0]
    h = lin[hi]
    ci, ti = h.index("DATA/HORA DA VENDA"), h.index("VALOR TAXA")
    for r in lin[hi + 1:]:
        if r[0] is None or not r[ti]:
            continue
        k = (emp, "Getnet", pdata(r[ci]).replace(hour=0, minute=0))
        novo[k][0] += r[ti]; novo[k][1] += 1
for f in glob.glob(os.path.join(base, "EXTRATO CIELO 2026", "*.xlsx")):
    ws = openpyxl.load_workbook(f, data_only=True).active
    lin = list(ws.iter_rows(values_only=True))
    hi = [i for i, r in enumerate(lin) if r and r[0] and str(r[0]).startswith("Data da venda")][0]
    for r in lin[hi + 1:]:
        if not r[0] or not r[8]:
            continue
        k = (CNPJ_EMP[r[3]], "Cielo", pdata(r[0]))
        novo[k][0] += r[8]; novo[k][1] += 1

# ---- linhas atuais da conta 2.04.09.04
sel = [r for r in rows if r[7] and str(r[7]).startswith("2.04.09.04")]
cat_ant = [r[7] for r in rows if r[7] and str(r[7]).startswith("2.04.06.06")][0]
cat2_ant = [r[13] for r in rows if r[7] and str(r[7]).startswith("2.04.06.06")][0]
cat_tar, cat2_tar = sel[0][7], sel[0][13]
tipo_e, cc, forn = sel[0][5], sel[0][8], sel[0][6]
emps = {r[1] for r in sel}


def operadora(r):
    t = norm(r[10]) + " " + norm(r[6]) + " " + norm(r[5])
    return "Getnet" if "GETNET" in t else ("Cielo" if "CIELO" in t else None)


dele = [r for r in sel if "ANTECIP" not in norm(r[10]) + norm(r[6])]
ant = [r for r in sel if "ANTECIP" in norm(r[10]) + norm(r[6])]

wb = openpyxl.Workbook()
w = wb.active; w.title = "BD"
w.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
          "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2"])
nl = 0
for (emp, op, d), (v, q) in sorted(novo.items(), key=lambda x: (x[0][0], x[0][1], x[0][2])):
    if emp not in emps or abs(v) < 0.005:
        continue
    desc = "Tarifa %s - vendas de %s (%d %s)" % (op, d.strftime("%d/%m/%Y"), q, "venda" if q == 1 else "vendas")
    w.append([emp, d, d, "Relatório " + op, tipo_e, forn, cat_tar, cc, op, desc, round(v, 2), "Contas a pagar", cat2_tar])
    nl += 1
w = wb.create_sheet("DEL"); w.append(["linha"])
for r in sorted(dele, key=lambda r: r[0]): w.append([r[0]])
w = wb.create_sheet("ANT"); w.append(["linha", "Categoria", "Categoria2", "Banco"])
for r in sorted(ant, key=lambda r: r[0]): w.append([r[0], cat_ant, cat2_ant, operadora(r) or r[9]])
w = wb.create_sheet("EXCLUIDAS")
w.append(["linha BD-DRE", "Empresa", "Competência", "Conta Financeira", "Banco", "description", "R$"])
for r in sorted(dele, key=lambda r: r[0]): w.append([r[0], r[1], r[2], r[4], r[9], r[10], r[11]])
# resumo empresa x mes
res = collections.defaultdict(lambda: [0.0, 0, 0.0, 0])
for r in dele:
    k = (r[1], r[2].month); res[k][0] += r[11]; res[k][1] += 1
for (emp, op, d), (v, q) in novo.items():
    if emp in emps and abs(v) >= 0.005:
        k = (emp, d.month); res[k][2] += v; res[k][3] += 1
w = wb.create_sheet("RESUMO")
w.append(["Empresa", "Mês", "Excluído R$", "Linhas excluídas", "Novo R$", "Linhas novas", "Diferença (novo - excluído)"])
for k in sorted(res):
    a = res[k]; w.append([k[0], k[1], round(a[0], 2), a[1], round(a[2], 2), a[3], round(a[2] - a[0], 2)])
wb.save(saida)
print("novas", nl, "| excluir", len(dele), round(sum(r[11] for r in dele), 2), "| antecipacao", len(ant), round(sum(r[11] for r in ant), 2))
print("novas soma", round(sum(v for (e, o, d), (v, q) in novo.items() if e in emps), 2))
tot = collections.defaultdict(lambda: [0, 0])
for k in sorted(res):
    print(k, round(res[k][0], 2), res[k][1], round(res[k][2], 2), res[k][3])
print("ant por banco", collections.Counter(operadora(r) for r in ant))

