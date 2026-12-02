"""Prepara as linhas de outubro para colar no BD-DRE (Nucleo e Vitoria).

Uso: python -I gerar_dre_outubro_stage.py <pasta BD\\10 Outubro> <pasta de saida>
Gera stage_nucleo.xlsx e stage_vitoria.xlsx com as abas:
  BD      linhas a colar (14 colunas, sem Conta DRE)
  TRANSF  transferencias entre empresas excluidas do DRE
  TXL     lancamentos que citam TXL (ficam no DRE, so sinalizados)
  DEPARA  categorias de outubro que nao existem no DeParaCategorias (proposta de grupo)
"""
import sys, os, glob, unicodedata, datetime
import openpyxl
from openpyxl.styles import Font, PatternFill

pasta, saida = sys.argv[1], sys.argv[2]

GRUPOS = {
    "nucleo": [
        ("01", "02", "AXT FILIAL"),
        ("03", "04", "AXT MATRIZ"),
        ("05", "06", "NUCLEO MATRIZ"),
        ("07", "08", "NUCLEO FILIAL"),
        ("11", "12", "AXT BURITI"),
        ("13", "14", "AXT ANAPOLIS"),
        ("15", "16", "AXT VIA"),
    ],
    "vitoria": [
        ("09", "10", "AXT VITORIA"),
        ("17", "18", "TXM VITORIA"),
    ],
}

# grupo DRE proposto para categorias que ainda nao estao no DeParaCategorias
PROPOSTA = {
    "2.04.02.03 Custos Judiciais": "(-) Despesas Operacionais",
    "2.04.06.03 Tarifa Maquina de Cartão": "(-) Despesas Financeiras",
    "FORA DE GARANTIA": "(+) Receita Fora da Garantia de Produtos e Serviços",
    "2.04.09.05 Taxa da máquina MDR": "(-) Despesas Financeiras",
    "2.04.06.06 Tarifa de Antecipação": "(-) Despesas Financeiras",
    "2.04.06.07  TARIFA MÁQUINA DE CARTÃO": "(-) Despesas Financeiras",
    "2.01.22.04 Lavagem Veículo": "(-) Custo dos Serviços Prestados",
    "Receitas a Identificar": "(+) Outras Receitas Não Operacionais",
    "2.04.07.02 Impostos sobre Aplicações": "(-) Despesas Financeiras",
    "2.04.06.03 Tarifa de Antecipação": "(-) Despesas Financeiras",
    "Tarifa de Antecipação": "(-) Despesas Financeiras",
    "2.04.07.07 Descontos Financeiros Concedidos": "(-) Despesas Financeiras",
    "2.04.08.03 Impostos Retidos em Vendas": "(-) Impostos",
    "1.03.06 Receitas a Identificar": "(+) Outras Receitas Não Operacionais",
}


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return t.upper()


def eh_transf_categoria(cat):
    c = norm(cat)
    return "TRANSFERENCIA ENTRE EMPRESAS" in c or c in ("TRANSFERENCIA DE ENTRADA", "TRANSFERENCIA DE SAIDA")


def eh_transf_descricao(desc):
    return "TRANSFERENCIA ENTRE EMPRESAS" in norm(desc)


def ler(caminho):
    ws = openpyxl.load_workbook(caminho, read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    cab = [str(x) for x in rows[0]]
    return cab, [r for r in rows[2:] if r[0] is not None]


for nome, empresas in GRUPOS.items():
    bd, transf, txl, cats_vistas = [], [], [], {}
    resumo = []
    for fd, fr, emp in empresas:
        for num, tipo, sufixo in ((fd, "Despesas", "DESPESAS"), (fr, "Receitas", "RECEITAS")):
            alvo = glob.glob(os.path.join(pasta, f"{num}_*_{sufixo}_OUT2026.xlsx"))
            assert len(alvo) == 1, (num, alvo)
            cab, linhas = ler(alvo[0])
            col2_vencimento = "vencimento" in cab[1].lower()
            n_ok = n_tr = 0
            for s in linhas:
                (comp, baixa, conta, sup1, nome_cf, cat, cc, banco, desc, valor, tipo_conta, sup2) = s[:12]
                if col2_vencimento:
                    baixa = None  # a coluna 2 deste relatorio e vencimento, nao baixa
                linha = [emp, comp, baixa, tipo, sup1, nome_cf, cat, cc, banco, desc, valor, tipo_conta, sup2]
                motivo = None
                if eh_transf_categoria(cat):
                    motivo = "Transferência entre empresas / movimentação interna"
                elif eh_transf_descricao(desc):
                    motivo = "Descrição de transferência entre empresas com categoria divergente (%s)" % cat
                if motivo:
                    transf.append([emp, tipo, comp, baixa, nome_cf, cat, desc, valor, conta, motivo])
                    n_tr += 1
                    continue
                bd.append(linha)
                n_ok += 1
                cats_vistas[cat] = cats_vistas.get(cat, 0) + 1
                if "TXL" in norm(" ".join(str(x) for x in (nome_cf, cat, desc))):
                    txl.append([emp, tipo, comp, baixa, nome_cf, cat, desc, valor,
                                "Fica no DRE; conferir se é antecipação de lucro para os sócios"])
            resumo.append((emp, tipo, len(linhas), n_ok, n_tr, col2_vencimento))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BD"
    ws.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor",
               "Categoria", "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2"])
    for l in bd:
        ws.append(l)
    for nome_aba, cab, dados in (
        ("TRANSF", ["Empresa", "Tipo", "Data Competência", "Data Baixa", "Cliente / Fornecedor", "Categoria",
                    "Descrição", "R$", "Conta financeira", "Motivo da exclusão"], transf),
        ("TXL", ["Empresa", "Tipo", "Data Competência", "Data Baixa", "Cliente / Fornecedor", "Categoria",
                 "Descrição", "R$", "Observação"], txl),
    ):
        w = wb.create_sheet(nome_aba)
        w.append(cab)
        for l in dados:
            w.append(l)
    w = wb.create_sheet("DEPARA")
    w.append(["Categoria do Conta Azul", "Grupo de Contas (proposto)", "Linhas em outubro"])
    for cat, qtd in sorted(cats_vistas.items(), key=lambda x: str(x[0])):
        w.append([cat, PROPOSTA.get(cat), qtd])
    wb.save(os.path.join(saida, f"stage_{nome}.xlsx"))

    print("=====", nome, "BD:", len(bd), "TRANSF:", len(transf), "TXL:", len(txl))
    for r in resumo:
        print("  ", r)
