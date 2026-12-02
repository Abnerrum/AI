"""
rotina_confronto.py - Relatorio Excel da rotina "Confronto valor pago x orcamento + venda GSPN".

Le os resultado_confronto_AAAA-MM-DD.csv que o agente grava a cada OS e monta o Excel
sem usar o Claude, em qualquer dia. Com data=None junta todas as datas e fica com a
situacao mais recente de cada OS.
"""

import csv
import glob
import os
import re
import shutil
from datetime import datetime

PASTA = os.path.dirname(os.path.abspath(__file__))
PADRAO = "resultado_confronto_*.csv"

TEXTO_ROTINA = (
    "Rode a rotina de confronto valor pago x orcamento + venda GSPN no COS seguindo a skill "
    "confronto-venda-gspn-cos. {lista} Rode a lista inteira sem parar para perguntar "
    "(autorizado: salvar rascunho, criar venda GSPN e liberar as OS que conferirem), gravando "
    "cada OS no CSV de resultado de hoje. No fim gere o Excel e me mostre o resumo."
)


def listar_datas() -> list[str]:
    datas = []
    for caminho in glob.glob(os.path.join(PASTA, PADRAO)):
        m = re.search(r"(\d{4}-\d{2}-\d{2})\.csv$", caminho)
        if m:
            datas.append(m.group(1))
    return sorted(datas, reverse=True)


def _ler(data: str) -> list[dict]:
    caminho = os.path.join(PASTA, f"resultado_confronto_{data}.csv")
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    for linha in linhas:
        linha["data"] = data
        # CSV antigo (13/11) usava "situacao;detalhe".
        if "categoria" not in linha and "situacao" in linha:
            linha["categoria"] = linha.pop("situacao")
            linha["observacao"] = linha.pop("detalhe", "")
    return [l for l in linhas if (l.get("OS") or "").strip()]


def classificar(categoria: str) -> str:
    c = (categoria or "").casefold()
    if c.startswith("ok") or "liberada" in c and "erro" not in c:
        return "ok"
    if "venda" in c and "erro" in c or "liberar" in c or "travou" in c:
        return "erro_venda"
    return "divergencia"


COLUNAS = ["data", "OS", "categoria", "OS_fabricante", "cliente", "modelo", "status_COS", "pecas_usadas",
           "valor_orcamento", "itens_orcamento", "pagamento", "pago", "restante", "mensagem_erro", "observacao"]


def gerar(data: str | None) -> str:
    """Gera o Excel e devolve o caminho em relatorios/operacional/."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    datas = listar_datas()
    if not datas:
        raise ValueError("Ainda nao ha resultado da rotina de confronto.")
    if data:
        if data not in datas:
            raise ValueError("Nao ha resultado da rotina nessa data.")
        usadas = [data]
    else:
        usadas = sorted(datas)
    por_os: dict[str, dict] = {}
    for d in usadas:                       # datas em ordem: a mais recente sobrescreve
        for linha in _ler(d):
            por_os[linha["OS"].strip()] = linha
    linhas = sorted(por_os.values(), key=lambda l: l["OS"])
    grupos = {"ok": [], "divergencia": [], "erro_venda": []}
    for linha in linhas:
        grupos[classificar(linha.get("categoria", ""))].append(linha)

    wb = Workbook()
    resumo = wb.active
    resumo.title = "Resumo"
    titulo = f"Confronto valor pago x orcamento - {'data ' + data if data else 'todas as datas'}"
    resumo.append([titulo])
    resumo["A1"].font = Font(bold=True, size=13)
    resumo.append([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}"])
    resumo.append([])
    resumo.append(["Situacao", "Quantidade"])
    contagem: dict[str, int] = {}
    for linha in linhas:
        contagem[linha.get("categoria") or "(sem categoria)"] = contagem.get(linha.get("categoria") or "(sem categoria)", 0) + 1
    for cat, qtd in sorted(contagem.items(), key=lambda x: -x[1]):
        resumo.append([cat, qtd])
    resumo.append(["TOTAL", len(linhas)])
    resumo.append([])
    resumo.append(["OS OK (venda criada e liberada)"])
    for linha in grupos["ok"]:
        resumo.append([linha["OS"], linha.get("cliente", "")])
    resumo.column_dimensions["A"].width = 45
    resumo.column_dimensions["B"].width = 30

    cabecalho = PatternFill("solid", fgColor="DDE3F0")
    for nome, chave in (("Divergencias", "divergencia"), ("Erros venda GSPN", "erro_venda"), ("Todas", None)):
        ws = wb.create_sheet(nome)
        ws.append(COLUNAS)
        for celula in ws[1]:
            celula.font = Font(bold=True)
            celula.fill = cabecalho
        for linha in (linhas if chave is None else grupos[chave]):
            ws.append([linha.get(c, "") for c in COLUNAS])
        for i, c in enumerate(COLUNAS, 1):
            ws.column_dimensions[get_column_letter(i)].width = 14 if c in ("data", "OS", "pago", "restante") else 32
        for row in ws.iter_rows(min_row=2):
            for celula in row:
                celula.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "C2"

    destino = os.path.join(PASTA, "relatorios", "operacional")
    os.makedirs(destino, exist_ok=True)
    nome = f"confronto_venda_gspn_{data or 'todas'}_{datetime.now():%Y%m%d_%H%M}.xlsx"
    caminho = os.path.join(destino, nome)
    wb.save(caminho)
    try:   # copia para Downloads\Operacional (pedido do usuario)
        downloads = os.path.join(os.path.expanduser("~"), "Downloads", "Operacional")
        os.makedirs(downloads, exist_ok=True)
        shutil.copy2(caminho, downloads)
    except OSError:
        pass
    return caminho
