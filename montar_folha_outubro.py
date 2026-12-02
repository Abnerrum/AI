"""Monta as linhas de folha de outubro por colaborador (regra de fev a set) para o DRE do grupo Nucleo.

Uso: python -I montar_folha_outubro.py <pasta csv dos PDFs> <conf xlsx Folha por Competencia> <plano de cargos xlsx> <saida xlsx>

Regras (iguais as de fevereiro a setembro):
  * uma linha por colaborador, valor = liquido do PDF (negativo), competencia 01/10/2026
  * pro-labore (socios/diretoria com Pro-Labore) fica de fora; liquido zero (afastado) nao gera linha
  * centro de custo: 1) classificacao ja usada (aba Classificacao), 2) planilha de cargos, 3) fallback
    por organograma/cargo do PDF, ou por loja (SHOPPING / VIA DIGITAL)
  * AXT GOIANIA FILIAL vai para Empresa 'AXT FILIAL'; AXT GOIANIA MATRIZ para 'AXT MATRIZ'
"""
import sys, csv, os, re, unicodedata, collections, datetime, warnings
import openpyxl
warnings.filterwarnings("ignore")

pasta_csv, conf, cargos, saida = sys.argv[1:5]

EMPRESAS = {  # arquivo do PDF -> Empresa no BD-DRE
    "AXT ANAPOLIS": "AXT ANAPOLIS",
    "AXT BURITI": "AXT BURITI",
    "AXT GOIANIA FILIAL": "AXT FILIAL",
    "AXT GOIANIA MATRIZ": "AXT MATRIZ",
    "NUCLEO MATRIZ": "NUCLEO MATRIZ",
}
# baixa herdada do lote original lancado no Conta Azul (06/11/2026); NUCLEO MATRIZ nao tem lote -> em branco
BAIXA = {"AXT ANAPOLIS": datetime.datetime(2026, 11, 6), "AXT BURITI": datetime.datetime(2026, 11, 6),
         "AXT FILIAL": datetime.datetime(2026, 11, 6), "AXT MATRIZ": datetime.datetime(2026, 11, 6),
         "NUCLEO MATRIZ": None}
LOJA = {"AXT ANAPOLIS": "SHOPPING", "AXT BURITI": "SHOPPING", "AXT MATRIZ": "SHOPPING", "NUCLEO FILIAL": "SHOPPING",
        "AXT VIA": "VIA DIGITAL"}
ORGANOGRAMA = {  # organograma do PDF -> centro de custo (mesmo mapeamento usado em set)
    "ATENDIMENTO": "ATENDIMENTO", "ADMINISTRATIVO": "APOIO ADMINISTRATIVO", "ADMISTRATIVO": "APOIO ADMINISTRATIVO",
    "IN HOME": "IN-HOME", "ESTOQUE": "ESTOQUE", "LABORATORIO": "LABORATÓRIO", "DIRETORIA": "DIRETORIA",
}


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.upper()).strip()


# 1) classificacao usada de fev a set
wb = openpyxl.load_workbook(conf, read_only=True, data_only=True)
classif = {}
for r in list(wb["Classificacao"].iter_rows(values_only=True))[1:]:
    if r[0]:
        classif[(norm(r[0]), norm(r[1]))] = (r[2], r[3])
# 2) planilha de cargos (centro de custo = LOCAL DE TRABALHO)
wb2 = openpyxl.load_workbook(cargos, read_only=True, data_only=True)
roster = {}
for r in list(wb2["BD Salario atual"].iter_rows(values_only=True))[1:]:
    if r[5]:
        roster[norm(r[5])] = str(r[4]).strip() if r[4] else None


# casos sem classificacao anterior (conferido com o PDF; os provisorios ficam sinalizados)
OVERRIDE = {
    ("AXT FILIAL", "ABIMAEL BONFIM RIBEIRO DE OLIVEIRA"): ("IN-HOME", "fallback: cargo (nome com grafia diferente em set)"),
    ("AXT FILIAL", "AMANDA BORGES LOPES"): ("APOIO ADMINISTRATIVO", "indicado pelo usuário"),
    ("AXT FILIAL", "CARLOS MAGNOS VAZ BOTELHO"): ("VIA DIGITAL", "mesmo centro de custo do Yhago (indicado pelo usuário)"),
    ("AXT FILIAL", "FRANCISCA DAS CHAGAS SOUSA MAGALHAES"): ("VIA DIGITAL", "mesmo centro de custo do Yhago (indicado pelo usuário)"),
}


def classificar(emp_bd, nome, cargo, organograma):
    k = (norm(emp_bd), norm(nome))
    if k in OVERRIDE:
        return OVERRIDE[k]
    if k in classif:
        return classif[k][0], "classificação fev–set"
    if norm(nome) in roster and roster[norm(nome)]:
        return roster[norm(nome)], "planilha de cargos"
    org = norm(re.sub(r"^\d+\s*-\s*", "", organograma or ""))
    org = org.replace("LABORATORIO - CELULAR", "LABORATORIO").replace("LABORATORIO - AUDIO E VIDEO", "LABORATORIO")
    for chave, cc in ORGANOGRAMA.items():
        if org.startswith(chave):
            if emp_bd in LOJA and emp_bd not in ("AXT FILIAL", "NUCLEO MATRIZ"):
                return LOJA[emp_bd], "fallback: loja " + LOJA[emp_bd].lower()
            return cc, "fallback: organograma " + chave.title()
    if emp_bd in LOJA:
        return LOJA[emp_bd], "fallback: loja " + LOJA[emp_bd].lower()
    return "A CLASSIFICAR", "sem classificação (conferir)"


linhas, resumo, nao_class = [], [], []
fontes = {}
for arq, emp_bd in EMPRESAS.items():
    p = os.path.join(pasta_csv, arq + ".csv")
    if arq == "AXT ANAPOLIS":
        # PDF de imagem: lido visualmente (nome, organograma, cargo, liquido)
        regs = [
            ("CARLOS ALEXANDRE COSTA SILVA", "TECNICO MX", "997 - Atendimento", 1560.57, False),
            ("ESTER DE SOUZA MATHIAS MOURA", "ATENDENTE", "997 - Atendimento", 1664.07, False),
            ("LIDIANE SILVA OLIVEIRA CAVALCANTE", "SOCIO", "996 - Admistrativo", 2937.00, True),
            ("LUYCK MATHEUS ALVES SANTOS", "Analista Administrativo", "996 - Admistrativo", 2535.00, False),
            ("SAMARA FERNANDES DA SILVA", "SERV GERAIS", "999 - Geral", 1003.90, False),
        ]
        regs = [{"nome": n, "cargo": c, "organograma": o, "liquido": l, "prolabore": pl, "situacao": "Trabalhando"}
                for n, c, o, l, pl in regs]
    else:
        regs = []
        with open(p, encoding="utf-8-sig") as f:
            for d in csv.DictReader(f, delimiter=";"):
                regs.append({"nome": d["nome"], "cargo": d["cargo"], "organograma": d["organograma"],
                             "liquido": float(d["liquido"]), "prolabore": d["prolabore"] == "1",
                             "situacao": d["situacao"]})
    soma = n = 0
    pl = zero = 0
    for r in regs:
        if r["prolabore"]:
            pl += 1; continue
        if r["liquido"] <= 0:
            zero += 1; continue
        cc, origem = classificar(emp_bd, r["nome"], r["cargo"], r["organograma"])
        if cc == "A CLASSIFICAR":
            nao_class.append((emp_bd, r["nome"]))
        nome_t = r["nome"].title()
        linhas.append([emp_bd, datetime.datetime(2026, 10, 1), BAIXA[emp_bd], "Despesas",
                       "2.01 DRE - Relatório Samsung: Variáveis ( Varialie Expenses )", r["nome"],
                       "2.01.01.01 Salários", cc, "Banco do Brasil", f"Folha de Pagamento 10/2026 - {nome_t}",
                       -round(r["liquido"], 2), "Contas a pagar", "01) Salários Incluindo Horas Extras (Salary & OT)",
                       origem, r["organograma"], r["cargo"]])
        soma += r["liquido"]; n += 1
    resumo.append((emp_bd, n, round(soma, 2), pl, zero))

wbo = openpyxl.Workbook()
ws = wbo.active
ws.title = "BD"
ws.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
           "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2",
           "Origem classificação", "Organograma PDF", "Cargo PDF"])
for l in linhas:
    ws.append(l)
wbo.save(saida)
print("linhas:", len(linhas))
for r in resumo:
    print("  ", r, "(empresa, colaboradores, soma liquido, pro-labore fora, liquido zero fora)")
print("sem classificar:", nao_class)
print("origens:", dict(collections.Counter(l[13] for l in linhas)))
