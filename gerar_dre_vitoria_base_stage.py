"""Prepara a base por VENCIMENTO do DRE da Vitoria (TXM VITORIA + AXT VITORIA), mesmo processo de Goias.

Uso: python -I gerar_dre_vitoria_base_stage.py <dre_vit_old.pkl> <venc_vit.pkl> <stage_saida.xlsx> <DRE Vitoria atual.xlsx (para o DePara)>
  dre_vit_old.pkl  linhas do BD-DRE atual da Vitoria (linha da planilha + colunas A:N)
  venc_vit.pkl     {empresa: (cabecalho, linhas)} do relatorio de despesas por vencimento (Conta Azul)
Regras (iguais as de Goias):
  * competencia = data de vencimento; despesas antigas saem, receitas ficam como estao
  * saem: transferencia entre empresas (categoria ou descricao), contas de aplicacao, pagamento da fatura Clara/Banco do Brasil
    (fatura Santander fica; compras no cartao Clara ficam com o vencimento da fatura)
  * folha (2.01.01.01 Salarios) vem do Conta Azul por enquanto e fica sinalizada na aba FOLHA_CA ate haver folha por colaborador
  * lancamentos que citam TXL sao so sinalizados (aba TXL)
Abas: BD (A:M), DEL (linhas antigas de despesa), EXCLUIDAS, RESUMO, FOLHA_CA, TXL, DEPARA_NOVAS (categorias sem grupo no DeParaCategorias)
"""
import sys, pickle, collections, unicodedata, datetime, warnings
import openpyxl
warnings.simplefilter("ignore")
old_pkl, venc_pkl, saida, dre_atual = sys.argv[1:5]
old = pickle.load(open(old_pkl, "rb"))   # (linha, A..N)
venc = pickle.load(open(venc_pkl, "rb"))


def norm(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()


def eh_dre(x):  # "2.04 DRE - Nucleo Service" / "2.01 DRE - Relatorio Samsung..."
    return " DRE - " in str(x or "")


# ---- despesas antigas (para excluir)
del_rows = [r for r in old if r[4] == "Despesas"]

# ---- despesas novas
novas, excl, folha, txl = [], [], [], []
for emp, (cab, data) in venc.items():
    for s in data:
        comp, vct, conta, sup_d, forn, cat, cc, banco, desc, valor, tipo, sup_l = s[:12]
        obs, cat2 = (sup_d, sup_l) if eh_dre(sup_d) else (sup_l, sup_d)
        linha = [emp, vct, None, conta, obs, forn, cat, cc, banco, desc, valor, tipo, cat2]
        n_cat, n_desc, n_forn, n_conta = norm(cat), norm(desc), norm(forn), norm(conta)
        motivo = None
        if "TRANSFERENCIA ENTRE EMPRESAS" in n_cat or n_cat in ("TRANSFERENCIA DE ENTRADA", "TRANSFERENCIA DE SAIDA"):
            motivo = "TRANSFERENCIA (categoria)"
        elif "APLICACAO" in n_conta:
            motivo = "CONTA DE APLICACAO"
        elif "FATURA" in n_cat and ("CLARA" in n_desc or "CLARA" in n_forn or "BANCO DO BRASIL" in n_desc):
            motivo = "FATURA CARTAO (Clara / Banco do Brasil) - pagamento da fatura"
        elif "TRANSFERENCIA ENTRE EMPRESAS" in n_desc and "ANTECIPACAO DE LUCROS" not in n_cat:
            motivo = "TRANSFERENCIA (descricao)"
        if "TXL" in (n_cat + " " + n_desc + " " + n_forn):
            txl.append([emp, vct, conta, cat, desc, valor, motivo or "fica no DRE (conferir se e antecipacao de lucro)"])
        if motivo:
            excl.append([motivo, emp, vct, conta, forn, cat, desc, valor])
            continue
        novas.append(linha)
        if str(cat).startswith("2.01.01.01"):
            folha.append([emp, vct, conta, desc, valor])

wb = openpyxl.Workbook()
w = wb.active; w.title = "BD"
w.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
          "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2"])
for l in sorted(novas, key=lambda x: (x[0], x[1])):
    w.append(l)
w = wb.create_sheet("DEL"); w.append(["linha"])
for r in sorted(del_rows, key=lambda r: r[0]):
    w.append([r[0]])
w = wb.create_sheet("EXCLUIDAS"); w.append(["Motivo", "Empresa", "Vencimento", "Conta financeira", "Fornecedor", "Categoria", "Descrição", "R$"])
for e in sorted(excl, key=lambda e: (e[0], e[1], e[2])):
    w.append(e)
w = wb.create_sheet("FOLHA_CA"); w.append(["Empresa", "Vencimento", "Conta financeira", "Descrição", "R$"])
for f in sorted(folha, key=lambda f: (f[0], f[1])):
    w.append(f)
w = wb.create_sheet("TXL"); w.append(["Empresa", "Vencimento", "Conta financeira", "Categoria", "Descrição", "R$", "Situação"])
for t in sorted(txl, key=lambda t: (t[0], t[1])):
    w.append(t)
# resumo
w = wb.create_sheet("RESUMO")
w.append(["Empresa", "Despesas ANTIGAS no DRE - linhas", "R$", "Despesas NOVAS (vencimento) - linhas", "R$", "Diferença R$ (nova - antiga)",
          "Excluídas da base nova - linhas", "R$", "Folha CA mantida (2.01.01.01) - linhas", "R$"])
for emp in venc:
    a = [r for r in del_rows if r[1] == emp]; n = [l for l in novas if l[0] == emp]
    e = [x for x in excl if x[1] == emp]; f = [x for x in folha if x[0] == emp]
    sa, sn = sum(r[11] for r in a), sum(l[10] for l in n)
    w.append([emp, len(a), round(sa, 2), len(n), round(sn, 2), round(sn - sa, 2), len(e), round(sum(x[7] for x in e), 2), len(f), round(sum(x[4] for x in f), 2)])
w.append([])
w.append(["Exclusões da base nova (motivo)", "Linhas", "R$"])
mt = collections.defaultdict(lambda: [0, 0.0])
for e in excl:
    mt[e[0]][0] += 1; mt[e[0]][1] += e[7]
for k, v in mt.items():
    w.append([k, v[0], round(v[1], 2)])
# mensal
w.append([])
w.append(["Mês (vencimento)", "Despesas novas R$ (TXM+AXT)", "Despesas antigas R$ (competência)"])
mn = collections.defaultdict(lambda: [0.0, 0.0])
for l in novas: mn[l[1].month][0] += l[10]
for r in del_rows: mn[r[2].month][1] += r[11]
for k in sorted(mn): w.append([k, round(mn[k][0], 2), round(mn[k][1], 2)])
# categorias que ainda nao existem no DeParaCategorias (despesas novas e receitas mantidas) + grupo proposto
dp = {r[0]: r[1] for r in openpyxl.load_workbook(dre_atual, read_only=True, data_only=True)["DeParaCategorias"].iter_rows(values_only=True) if r[0]}
vistas = collections.Counter(l[6] for l in novas)
for r in old:
    if r[4] == "Receitas":
        vistas[r[7]] += 0
PROPOSTA = [("2.01.01.", "(-) Despesas Com Pessoal"), ("2.04.13.02", None), ("13)", "(-) Despesas Operacionais"),
            ("1.02.03", "(+) Receitas e Rendimentos Financeiros"), ("2.04.08.03", "(-) Impostos")]
custas = [v for k, v in dp.items() if str(k).startswith("2.04.13.02")]
w = wb.create_sheet("DEPARA_NOVAS"); w.append(["Categoria do Conta Azul", "Grupo de Contas (proposto)", "Linhas"])
for cat in sorted(vistas, key=str):
    if cat is None or cat in dp:
        continue
    grupo = None
    for pref, g in PROPOSTA:
        if str(cat).startswith(pref):
            grupo = g if g else (custas[0] if custas else None)
    w.append([cat, grupo, vistas[cat]])
wb.save(saida)
print("novas", len(novas), "| excluidas", len(excl), "| antigas a apagar", len(del_rows))
for r in wb["RESUMO"].iter_rows(values_only=True): print(r)
print("TXL:", len(txl), "| folha CA:", len(folha))


