"""Gera o BD-DRE para o Google Sheets do painel (mesmo formato do '2026-03-31 BD DRE BI.xlsx').

Uso: python -I gerar_bd_painel.py <DRE Nucleo xlsx> <saida.xlsx> [--com-nomes]
 * aba 'BD-DRE', cabecalho na linha 1, 14 colunas A:N, datas como data, Conta DRE como valor (sem formula)
 * base por vencimento (DRE com 15 colunas): a coluna D do painel recebe Despesas/Receitas, que no DRE fica na coluna O
 * por padrao tira o nome de colaboradores das linhas do grupo '(-) Despesas Com Pessoal'
   (Cliente/Fornecedor vira 'COLABORADOR' e a descricao perde o nome); --com-nomes mantem tudo.
"""
import sys, re, datetime, warnings
import openpyxl
warnings.filterwarnings("ignore")

origem, saida = sys.argv[1], sys.argv[2]
com_nomes = "--com-nomes" in sys.argv

wb = openpyxl.load_workbook(origem, read_only=True, data_only=True)
ws = wb["BD-DRE"]
CAB = ["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
       "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2", "Conta DRE"]

out = openpyxl.Workbook(write_only=True)
o = out.create_sheet("BD-DRE")
o.append(CAB)
n = anon = sem_dre = 0
soma = {}
for r in ws.iter_rows(min_row=4, values_only=True):
    if not r[0]:
        continue
    r = list(r[:15])
    if r[14] in ("Despesas", "Receitas"):  # base por vencimento: tipo na coluna O; D guarda a conta financeira original
        r[3] = r[14]
    r = r[:14]
    for i in (1, 2):
        if isinstance(r[i], datetime.datetime):
            r[i] = r[i].date()
    if r[13] is None or (isinstance(r[13], str) and r[13].startswith("#")):
        sem_dre += 1
    if not com_nomes and r[13] == "(-) Despesas Com Pessoal":
        r[5] = "COLABORADOR"
        r[9] = f"{r[6]} - {r[7]}" if r[7] and r[7] != "(em branco)" else str(r[6])
        anon += 1
    o.append(r)
    n += 1
    if isinstance(r[1], datetime.date):
        k = (r[1].strftime("%Y-%m"), r[3])
        soma[k] = soma.get(k, 0) + (r[10] or 0)
out.save(saida)
print("linhas:", n, "| linhas de pessoal sem nome:", anon, "| sem Conta DRE:", sem_dre)
for k in sorted(soma):
    if k[0] >= "2026-09":
        print(" ", k, round(soma[k], 2))

