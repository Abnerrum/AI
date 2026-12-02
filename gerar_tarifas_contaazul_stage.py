"""Troca, no DRE, as tarifas de cartao de NUCLEO MATRIZ e AXT FILIAL pelo relatorio Contas a pagar do Conta Azul.

Uso: python -I gerar_tarifas_contaazul_stage.py <dre.xlsx (BD-DRE)> <cap_nucleo.xlsx> <cap_axt_filial.xlsx> <stage_saida.xlsx>
Vencimento ate 31/10/2026; competencia = vencimento; Banco = "Conta Azul". Antecipacao dentro de 2.04.09.04 vai para 2.04.06.06.
Abas do stage: BD (A:M), DEL (linhas a excluir), EXCLUIDAS, RESUMO.
"""
import sys, datetime, collections, unicodedata, warnings
import openpyxl
warnings.simplefilter("ignore")
dre_f, f_nm, f_axt, saida = sys.argv[1:5]
LIMITE = datetime.datetime(2026, 10, 31)
EMP = {"NUCLEO MATRIZ": (f_nm, ("2.04.09.04", "2.04.06.06", "2.04.06.07", "2.04.06.05")),
       "AXT FILIAL": (f_axt, ("2.04.09.04", "2.04.06.06", "2.04.06.04"))}


def norm(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()


ws = openpyxl.load_workbook(dre_f, read_only=True, data_only=True)["BD-DRE"]
dre = [(i,) + tuple(r) for i, r in enumerate(ws.iter_rows(min_row=4, max_col=15, values_only=True), start=4) if r[0]]
ref = {}
for r in dre:  # (linha, A..O): categoria em r[7], categoria2 em r[13]
    if r[7] and str(r[7])[:10] in ("2.04.09.04", "2.04.06.06") and str(r[7])[:10] not in ref:
        ref[str(r[7])[:10]] = (r[7], r[13])
tipo_e = [r[5] for r in dre if r[7] and str(r[7]).startswith("2.04.09.04")][0]
cat_ant, cat2_ant = ref["2.04.06.06"]

wb = openpyxl.Workbook()
bd = wb.active; bd.title = "BD"
bd.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
           "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2"])
dl = wb.create_sheet("DEL"); dl.append(["linha"])
ex = wb.create_sheet("EXCLUIDAS"); ex.append(["linha v2", "Empresa", "Competência", "Conta Financeira", "Banco", "Categoria", "description", "R$"])
res = collections.defaultdict(lambda: [0, 0.0, 0, 0.0])
for emp, (f, codes) in EMP.items():
    for r in dre:
        if r[1] == emp and r[7] and str(r[7])[:10] in codes:
            dl.append([r[0]]); ex.append([r[0], emp, r[2], r[5], r[9], r[7], r[10], r[11]])
            k = (emp, r[2].month); res[k][0] += 1; res[k][1] += r[11]
    rows = list(openpyxl.load_workbook(f, data_only=True).active.iter_rows(min_row=2, values_only=True))
    for r in rows:
        if not r[3]:
            continue
        venc = datetime.datetime.strptime(r[4], "%d/%m/%Y")
        if venc > LIMITE:
            continue
        cat = r[28]; code = cat[:10]
        if code == "2.04.09.04" and "ANTECIP" in norm(r[8]):
            cat, cat2 = cat_ant, cat2_ant
        elif code in ref:
            cat2 = [x for x in dre if x[7] and str(x[7]).startswith(code)][0][13]
        else:
            cat2 = cat2_ant  # 2.04.06.xx -> 2.04.06 Despesas Bancarias
        baixa = datetime.datetime.strptime(r[25], "%d/%m/%Y") if r[25] else venc
        bd.append([emp, venc, baixa, r[24], tipo_e, r[1] or "(em branco)", cat, "(em branco)", "Conta Azul", r[8], r[29], "Contas a pagar", cat2])
        k = (emp, venc.month); res[k][2] += 1; res[k][3] += r[29]
rs = wb.create_sheet("RESUMO")
rs.append(["Empresa", "Mês", "Excluído R$", "Linhas excluídas", "Conta Azul R$", "Linhas novas", "Diferença (novo - excluído)"])
for k in sorted(res):
    a = res[k]; rs.append([k[0], k[1], round(a[1], 2), a[0], round(a[3], 2), a[2], round(a[3] - a[1], 2)])
wb.save(saida)
print("novas", bd.max_row - 1, "| excluir", dl.max_row - 1)
for k in sorted(res): print(k, round(res[k][1], 2), res[k][0], round(res[k][3], 2), res[k][2])
print("cat novas", collections.Counter(r[6] for r in bd.iter_rows(min_row=2, values_only=True)))
