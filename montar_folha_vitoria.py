"""Monta a folha por colaborador da Vitoria (AXT VITORIA Filial+Matriz e TXM VITORIA) para o DRE, mesmas regras de Goias.

Uso: python -I montar_folha_vitoria.py <pasta csv (MM_AXTFIL/AXTMAT/TXM.csv)> <classificacao do usuario.xlsx> <folha SET conferida.xlsx>
                                      <vit_novo.xlsx (DRE atual da Vitoria)> <stage_saida.xlsx>
 * uma linha por colaborador, valor = liquido do PDF (negativo), competencia = dia 01 do mes da folha
 * pro-labore fora; liquido zero nao gera linha
 * centro de custo: 1) classificacao do usuario (por nome), 2) similar por organograma/cargo (marcado 'provisorio')
 * remove do DRE as linhas de Salarios (2.01.01.01) vindas do Conta Azul (pagas no mes seguinte ao da folha)
 * setembro: PDFs sem texto -> valores conferidos visualmente (planilha SET conferida)
"""
import sys, csv, glob, os, re, unicodedata, collections, datetime, warnings
import openpyxl
warnings.simplefilter("ignore")
pasta, f_cls, f_set, f_dre, saida = sys.argv[1:6]


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", t).strip()


EMP = {"AXTFIL": "AXT VITORIA", "AXTMAT": "AXT VITORIA", "TXM": "TXM VITORIA"}

# ---- classificacao do usuario
user = {}
for r in list(openpyxl.load_workbook(f_cls, data_only=True).active.iter_rows(values_only=True))[1:]:
    if r[1] and r[8]:
        cc = norm(r[8])
        cc = "BALCÃO" if cc.startswith("BAL") else cc
        user[norm(r[1])] = cc

# ---- registros: (mes, empresa, nome, cargo, organograma, liquido)
regs = []
for f in sorted(glob.glob(os.path.join(pasta, "*.csv"))):
    b = os.path.basename(f)[:-4]; mes, ent = int(b[:2]), b[3:]
    for d in csv.DictReader(open(f, encoding="utf-8-sig"), delimiter=";"):
        liq = float(d["liquido"])
        if b == "07_AXTMAT" and norm(d["nome"]) == "MATEUS SILVA ARCANJO" and liq == 0:
            liq = 1486.82  # bloco quebrado entre paginas no PDF; soma fecha com o total do PDF (2.973,64)
        regs.append((mes, EMP[ent], d["nome"], d["cargo"].strip(), d["organograma"], liq, d["prolabore"] == "1", ent))
# setembro (visual); cargo de quem so aparece em setembro (lido no PDF)
SET_CARGO = {"EDUARDO BUAIZ MACIEIRA DAHAN": ("Auxiliar tecnico", "006 - In Home")}
cargo_ref = {}
for mes, emp, nome, cargo, org, liq, pl, ent in regs:
    cargo_ref[norm(nome)] = (cargo, org)
wbs = openpyxl.load_workbook(f_set, data_only=True)
for ws in wbs.worksheets:
    if ws.title == "LEIA-ME":
        continue
    emp = "TXM VITORIA" if ws.title.startswith("TXM") else "AXT VITORIA"
    for r in list(ws.iter_rows(values_only=True))[1:]:
        if r[1] and r[1] != "TOTAL" and isinstance(r[5], (int, float)) and r[0] not in (None, ""):
            c, o = cargo_ref.get(norm(r[1]), SET_CARGO.get(norm(r[1]), ("", "")))
            regs.append((9, emp, r[1], c, o, float(r[5]), False, "SET"))


def classificar(nome, cargo, org):
    n = norm(nome)
    if n in user:
        return user[n], "classificação do usuário", False
    o, c = norm(re.sub(r"^\d+\s*-\s*", "", org or "")), norm(cargo)
    if "IN HOME" in o:
        return "IN HOME", "similar: organograma In Home", False
    if "LABORATORIO" in o:
        return "BALCÃO", "similar: laboratório = BALCÃO (como Pabulo/Soriedhem)", False
    if "ATENDIMENTO" in o:
        if re.search(r"VENDA|VENDEDOR|CONSULTOR", c):
            return "VENDAS", "similar: cargo de vendas", False
        return "BALCÃO", "similar: atendimento = BALCÃO", False
    if any(k in o for k in ("ESTOQUE", "UPC", "ADMINISTRATIVO", "RH", "OPERACIONAL")):
        if "TECNICO" in c:
            return "IN HOME", "similar: técnico externo/auxiliar de técnico", False
        return "ADMINISTRATIVO", "similar: estoque/administrativo", False
    # organograma Geral (999) ou vazio: pelo cargo
    if "TECNICO" in c:
        return "IN HOME", "similar: cargo técnico", False
    if "ESTOQUE" in c or "ANALISTA" in c:
        return "ADMINISTRATIVO", "similar: cargo analista/estoque", False
    if "ATENDENTE" in c or "CAIXA" in c:
        return "BALCÃO", "similar: cargo atendente", False
    return "BALCÃO", "PROVISÓRIO: cargo/organograma sem referência (auxiliar)", True


# colunas fixas copiadas de uma linha de Salarios do Conta Azul ja no DRE
wd = openpyxl.load_workbook(f_dre, read_only=True, data_only=True)["BD-DRE"]
dre = [(i,) + tuple(r) for i, r in enumerate(wd.iter_rows(min_row=4, max_col=15, values_only=True), start=4) if r[0]]
mod = [r for r in dre if r[7] and str(r[7]).startswith("2.01.01.01") and r[1] in ("TXM VITORIA", "AXT VITORIA")][0]
OBS, CAT, CAT2 = mod[5], mod[7], mod[13]
SAL_CA = [r for r in dre if r[7] and str(r[7]).startswith("2.01.01.01") and r[1] in ("TXM VITORIA", "AXT VITORIA") and r[15] == "Despesas"]
# ficam no DRE (nao fazem parte da folha mensal do PDF): CIEE (jovem aprendiz/estagiario), folha complementar/diferenca e o Pix sem identificacao
MANTER = re.compile(r"CIEE|COMPLEMENTAR|DIFEREN|VANDERLEI")
APAGAR = [r for r in SAL_CA if not MANTER.search(norm(r[10]))]
MANTIDAS = [r for r in SAL_CA if MANTER.search(norm(r[10]))]

linhas, clsf, resumo = [], {}, collections.defaultdict(lambda: [0, 0.0])
pl = zero = 0
for mes, emp, nome, cargo, org, liq, prolabore, ent in sorted(regs, key=lambda x: (x[1], x[0], norm(x[2]))):
    if prolabore:
        pl += 1; continue
    if liq <= 0:
        zero += 1; continue
    cc, origem, prov = classificar(nome, cargo, org)
    clsf.setdefault(norm(nome), (nome, emp, cargo, org, cc, origem, prov))
    linhas.append([emp, datetime.datetime(2026, mes, 1), None, "(folha por colaborador - arquivos de folha)", OBS, nome, CAT, cc,
                   "Banco do Brasil", f"Folha de Pagamento {mes:02d}/2026 - {nome.title()}", -round(liq, 2), "Contas a pagar", CAT2])
    resumo[(emp, mes)][0] += 1; resumo[(emp, mes)][1] += liq

wb = openpyxl.Workbook()
w = wb.active; w.title = "BD"
w.append(["Empresa", "Data Competência", "Data Baixa", "Conta Financeira", "Obs", "Cliente / Fornecedor", "Categoria",
          "Centro de Custo", "Banco", "description", "R$", "Tipo de conta financeira", "Categoria2"])
for l in linhas:
    w.append(l)
w = wb.create_sheet("DEL"); w.append(["linha"])
for r in APAGAR:
    w.append([r[0]])
w = wb.create_sheet("CLASSIFICACAO"); w.append(["Colaborador", "Empresa", "Cargo (PDF)", "Organograma (PDF)", "Centro de custo", "Origem", "Provisório?"])
for k in sorted(clsf):
    v = clsf[k]; w.append([v[0], v[1], v[2], v[3], v[4], v[5], "SIM" if v[6] else ""])
w = wb.create_sheet("RESUMO"); w.append(["Empresa", "Mês", "Colaboradores", "Líquido folha (PDF)", "Salários Conta Azul retirados (venc. mês seguinte)", "Diferença"])
ca = collections.defaultdict(float)
for r in APAGAR:
    ca[(r[1], r[2].month)] += r[11]
for (emp, mes) in sorted(resumo):
    q, s = resumo[(emp, mes)]
    w.append([emp, mes, q, round(s, 2), round(-ca.get((emp, mes + 1), 0), 2), round(s + ca.get((emp, mes + 1), 0), 2)])
wb.save(saida)
print("Salarios CA mantidos no DRE:", len(MANTIDAS), round(sum(r[11] for r in MANTIDAS), 2))
print("linhas novas:", len(linhas), "| pro-labore fora:", pl, "| liquido zero fora:", zero, "| a apagar (Conta Azul):", len(APAGAR), round(sum(r[11] for r in APAGAR), 2))
print("soma folha nova:", round(sum(l[10] for l in linhas), 2))
print("colaboradores:", len(clsf), "| provisorios:", [(v[0], v[2], v[3]) for v in clsf.values() if v[6]])
print("por origem:", collections.Counter(v[5].split(":")[0] for v in clsf.values()))
for (emp, mes) in sorted(resumo):
    pass


