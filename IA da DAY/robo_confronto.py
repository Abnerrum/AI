"""
robo_confronto.py - Robo da rotina "Confronto valor pago x orcamento + venda GSPN" no COS.

Roda a lista inteira sozinho, sem o Claude e sem prints: usa o Edge/Chrome conectado
(atalho "Edge - Assistente", porta 9222, ou "Chrome - Assistente", 9223) ja logado no COS e
chama as proprias funcoes das telas do COS (newItem, saveQuotation, AdicionarLinhaPecaVenda,
GerarNovaVendaGSPN, LiberarProduto). Alertas do navegador sao lidos e respondidos sozinhos.

Regras (skill confronto-venda-gspn-cos):
- cancelada/entregue/status que nao salva -> nao_aplicavel
- sem pagamento -> erro_pagamento; pago != Valor do orcamento -> divergencia_valor
- peca usada fora do cadastro -> peca_nao_cadastrada
- insere TODAS as pecas usadas (com quantidade); total menor que o pago -> servico
  PELICULA ANTI REFLEXO FOSCO; maior -> desconto (max 60% do subtotal, senao divergencia_desconto)
- salva rascunho; venda GSPN com TODOS os IDs (so se ainda nao tem OS fabricante); libera
- erro na venda que nao e de pagamento -> libera mesmo assim e anota erro_venda

Uso:
  python robo_confronto.py --lista anexos/2026-12-02/os_venda_contigo_88.txt [--simular] [--os 379758] [--limite 5]
"""

import argparse
import csv
import glob
import json
import math
import os
import re
import sys
import time
import traceback
from datetime import datetime

PASTA = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(PASTA, "painel_dados")
STATUS = os.path.join(DADOS, "robo_confronto_status.json")
PARAR = os.path.join(DADOS, "robo_confronto_parar")
ULTIMA_LISTA = os.path.join(DADOS, "robo_confronto_lista.txt")
BASE = "http://192.168.25.131:8080/COS_CSO/"
PORTAS = (9222, 9223)
DESCONTO_MAX = 0.60
SERVICO_COMPLETAR = "PELICULA ANTI REFLEXO FOSCO"
COLUNAS = ["OS", "categoria", "OS_fabricante", "cliente", "modelo", "status_COS", "pecas_usadas",
           "valor_orcamento", "itens_orcamento", "pagamento", "pago", "restante", "mensagem_erro", "observacao"]
FINAIS = ("ok", "nao aplicavel", "nao_aplicavel")   # nao refaz


def _sem_acento(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").upper()


def _brl(v) -> str:
    return f"{float(v or 0):.2f}".replace(".", ",")


# ------------------------------------------------------------------ lista e resultado

def ler_lista(caminho: str) -> list[str]:
    ext = os.path.splitext(caminho)[1].lower()
    numeros = []
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(caminho, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for v in row:
                    if v is not None:
                        numeros += re.findall(r"\b\d{6}\b", str(v).split(".")[0])
                        break
    else:
        with open(caminho, encoding="utf-8-sig", errors="ignore") as f:
            texto = f.read()
        if ext == ".csv":
            linhas = list(csv.reader(texto.splitlines(), delimiter=";" if texto.count(";") >= texto.count(",") else ","))
            cab = [c.strip().upper() for c in (linhas[0] if linhas else [])]
            col = cab.index("OS") if "OS" in cab else 0
            for l in linhas[1 if "OS" in cab else 0:]:
                if len(l) > col:
                    numeros += re.findall(r"\b\d{6}\b", l[col])
        else:
            numeros = re.findall(r"\b\d{6}\b", texto)
    vistos, saida = set(), []
    for n in numeros:
        if n not in vistos:
            vistos.add(n)
            saida.append(n)
    return saida


class Resultado:
    def __init__(self, data: str):
        self.caminho = os.path.join(PASTA, f"resultado_confronto_{data}.csv")
        self.linhas: dict[str, dict] = {}
        self.anteriores: dict[str, dict] = {}
        for arq in sorted(glob.glob(os.path.join(PASTA, "resultado_confronto_*.csv"))):
            if "simulacao" in arq and arq != self.caminho:
                continue
            for l in self._ler(arq):
                self.anteriores[l["OS"]] = l
                if arq == self.caminho:
                    self.linhas[l["OS"]] = l

    @staticmethod
    def _ler(arq):
        try:
            with open(arq, encoding="utf-8-sig", newline="") as f:
                return [l for l in csv.DictReader(f, delimiter=";") if (l.get("OS") or "").strip()]
        except OSError:
            return []

    def ja_concluida(self, os_: str) -> bool:
        cat = (self.anteriores.get(os_, {}).get("categoria") or "").strip().casefold()
        return cat.startswith(FINAIS)

    def gravar(self, linha: dict):
        self.linhas[linha["OS"]] = linha
        self.anteriores[linha["OS"]] = linha
        tmp = self.caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUNAS, delimiter=";", extrasaction="ignore")
            w.writeheader()
            for l in self.linhas.values():
                w.writerow({c: str(l.get(c, "") or "").replace("\n", " ") for c in COLUNAS})
        os.replace(tmp, self.caminho)


def gravar_status(**campos):
    try:
        with open(STATUS, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st.update(campos, atualizado=datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    tmp = STATUS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATUS)


# ------------------------------------------------------------------ COS

JS_MONTAR = r"""([pecas, servicoNome, maxDesc, simular]) => {
  const un = sel => { const v = $(sel).maskMoney('unmasked')[0]; return isNaN(v) ? 0 : +v; };
  const norm = s => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase();
  const totais = () => ({subtotal: un('#subtotal'), desconto: un('#overallDiscount'), total: un('#total'),
                         pago: un('#paid'), restante: un('#remaining')});
  const linhas = tipo => [...document.querySelectorAll(`[name='${tipo}Id']`)].map(e => +e.id.replace(tipo + 'Id', ''))
      .filter(i => document.getElementById(tipo + 'Id' + i).value);
  const acoes = [];
  let mudou = false;
  // 1) todas as pecas usadas no orcamento, com a quantidade
  for (const [codigo, qtd] of Object.entries(pecas)) {
    const p = partList.find(x => (x.partCode || '').toUpperCase() === codigo.toUpperCase());
    if (!p) return {erro: 'peca_nao_cadastrada', detalhe: codigo};
    let linha = linhas('prd').find(i => document.getElementById('prdId' + i).value == p.id);
    if (linha === undefined) {
      newItem('prd', p.id);
      linha = productIdIndex - 1;
      acoes.push(`inseriu ${codigo} x${qtd} a R$ ${(+p.amount).toFixed(2)}`);
      mudou = true;
    }
    const q = document.getElementById('prdQty' + linha);
    if (+q.value < qtd) { q.value = qtd; refreshQuotationValue('prd', linha); acoes.push(`quantidade ${codigo} = ${qtd}`); mudou = true; }
  }
  refreshQuotationValue('ttl', 0);
  let t = totais();
  if (t.pago <= 0) return {erro: 'erro_pagamento', detalhe: 'sem pagamento valido', t};
  // 2) fecha o total no valor pago
  if (Math.abs(t.total - t.pago) > 0.009) {
    // zera descontos e recalcula do zero
    for (const tipo of ['prd', 'svc']) for (const i of linhas(tipo)) {
      const d = $('#' + tipo + 'Descount' + i);
      if (d.maskMoney('unmasked')[0]) { d.maskMoney('mask', 0); refreshQuotationValue(tipo, i); }
    }
    $('#discount').maskMoney('mask', 0); refreshQuotationValue('ttl', 0);
    t = totais();
    if (t.subtotal < t.pago - 0.009) {
      const s = serviceList.find(x => norm(x.desc).includes(servicoNome));
      if (!s) return {erro: 'divergencia_valor', detalhe: 'servico ' + servicoNome + ' nao encontrado', t};
      let linha = linhas('svc').find(i => document.getElementById('svcId' + i).value == s.id);
      const falta = t.pago - t.subtotal;
      const nova = linha === undefined;
      if (nova) { newItem('svc', s.id); linha = serviceIdIndex - 1; }
      const q = document.getElementById('svcQty' + linha);
      const qtd = (nova ? 0 : (+q.value || 0)) + Math.ceil(falta / s.serviceAmount - 1e-9);
      q.value = qtd; refreshQuotationValue('svc', linha);
      acoes.push(`servico ${s.desc} x${qtd} (R$ ${s.serviceAmount.toFixed(2)})`);
      t = totais();
    }
    if (t.total > t.pago + 0.009) {
      const desc = +(t.total - t.pago).toFixed(2);
      $('#discount').maskMoney('mask', desc); refreshQuotationValue('ttl', 0);
      acoes.push(`desconto R$ ${desc.toFixed(2)}`);
    }
    mudou = true;
    t = totais();
  }
  const pct = t.subtotal ? t.desconto / t.subtotal : 0;
  t.pct = +(pct * 100).toFixed(1);
  if (Math.abs(t.restante) > 0.009) return {erro: 'divergencia_valor', detalhe: 'nao fechou: restante ' + t.restante.toFixed(2), t, acoes};
  if (pct > maxDesc + 1e-6) return {erro: 'divergencia_desconto', detalhe: `desconto ${t.pct}% passa de ${maxDesc*100}%`, t, acoes};
  const itens = [...linhas('prd').map(i => `${document.getElementById('prdDesc' + i).value.split(' - ')[0]} x${document.getElementById('prdQty' + i).value}`),
                 ...linhas('svc').map(i => `${document.getElementById('svcDesc' + i).value} x${document.getElementById('svcQty' + i).value}`)];
  return {ok: true, mudou, acoes, itens, t};
}"""


class Robo:
    def __init__(self, simular: bool):
        from playwright.sync_api import sync_playwright
        self.simular = simular
        self._pw = sync_playwright().start()
        self.browser = None
        for porta in PORTAS:
            try:
                self.browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{porta}", timeout=5000)
                break
            except Exception:
                continue
        if not self.browser:
            raise RuntimeError("Nenhum navegador conectado. Abra pelo atalho 'Edge - Assistente' e faca login no COS.")
        self.ctx = self.browser.contexts[0]
        self.dialogos: list[str] = []
        self.pg = None
        self._nova_aba()

    def _nova_aba(self):
        try:
            if self.pg:
                self.pg.close()
        except Exception:
            pass
        self.pg = self.ctx.new_page()

        def tratar(d):
            self.dialogos.append(d.message)
            # "Liberar mesmo assim?" e outros confirm: nao forca; alert: OK
            try:
                d.dismiss() if d.type == "confirm" else d.accept()
            except Exception:
                pass
        self.pg.on("dialog", tratar)
        self.pg.goto(BASE + "new/so/Quotation.jsp?so=0", wait_until="domcontentloaded", timeout=60000)

    def fechar(self):
        try:
            self.pg.close()
        except Exception:
            pass
        self._pw.stop()   # so desconecta; o navegador do usuario continua aberto

    def json(self, caminho: str):
        txt = self.pg.evaluate("u => fetch(u, {credentials: 'include'}).then(r => r.text())", BASE + caminho)
        try:
            return json.loads(txt)
        except ValueError:
            if "Entrar" in txt or "login" in txt.lower():
                raise RuntimeError("O COS saiu do login. Entre de novo no Edge - Assistente e rode o robo outra vez.")
            raise RuntimeError("Resposta inesperada do COS: " + txt[:150])

    def dados(self, os_: str):
        o = self.json(f"ControleOrdemServico?Acao=BuscarOSEdicao&NumeroOSBusca={os_}&IDUsuario=1018&IP=")
        q = self.json(f"QuotationControl?&cmd=getQuotationData&so={os_}&modelCodeId=null&userId=1018&ip=")
        p = self.json(f"ControleEstoque?Acao=BuscarPecaInseridaNaOS&NumeroOS={os_}")
        return o.get("OrdemServicoEdicao") or {}, (q.get("info") or {}), (p.get("DadosPeca") or [])

    def _ir(self, url: str, pronto: str, timeout=60000):
        self.dialogos.clear()
        self.pg.goto(BASE + url, wait_until="domcontentloaded", timeout=timeout)
        self.pg.wait_for_function(pronto, timeout=timeout)

    # ---------------------------------------------------------- uma OS
    def processar(self, os_: str) -> dict:
        o, q, pecas = self.dados(os_)
        if not o:
            return {"OS": os_, "categoria": "nao_aplicavel", "observacao": "OS nao encontrada no COS"}
        so = q.get("so") or {}
        pags = q.get("paymentItens") or []
        pago = sum(p["paymentAmount"] for p in pags if p["paymentType"]["id"] == "PAG") - \
            sum(p["paymentAmount"] for p in pags if p["paymentType"]["id"] == "EST")
        valor = float(o.get("ValorOrcamento") or 0)
        linha = {
            "OS": os_, "OS_fabricante": so.get("manufacturerSo", ""),
            "cliente": f"{o.get('PrimeiroNome', '')} {o.get('UltimoNome', '')}".strip(),
            "modelo": o.get("CodigoModelo", ""),
            "status_COS": f"{o.get('DescricaoStatus', '')} / {o.get('DescricaoMotivo', '')}",
            "pecas_usadas": "; ".join(f"{p['CodigoPeca']} ID {p['IDPecaEstoque']}" for p in pecas),
            "valor_orcamento": _brl(valor),
            "pagamento": "; ".join(f"{p['paymentType']['id']} {p['paymentWay']['id']} R$ {_brl(p['paymentAmount'])} {p.get('date', '')}" for p in pags),
            "pago": _brl(pago),
        }
        status = _sem_acento(o.get("DescricaoStatus", "") + " " + o.get("DescricaoMotivo", ""))
        if "CANCEL" in status:
            return linha | {"categoria": "nao_aplicavel", "observacao": "OS cancelada"}
        if "ENTREG" in status:
            return linha | {"categoria": "nao_aplicavel", "observacao": "OS ja entregue/liberada"}
        if not (q.get("updateOptions") or {}).get("draft"):
            return linha | {"categoria": "nao_aplicavel", "observacao": "status da OS nao permite salvar o orcamento"}
        if pago <= 0:
            return linha | {"categoria": "erro_pagamento", "observacao": "sem pagamento valido (ou estornado)"}
        if abs(pago - valor) > 0.009:
            return linha | {"categoria": "divergencia_valor",
                            "observacao": f"pago R$ {_brl(pago)} diferente do Valor do orcamento R$ {_brl(valor)}"}
        if not pecas:
            return linha | {"categoria": "sem_pecas_usadas", "observacao": "nenhuma peca usada na OS para inserir/criar venda"}
        qtd: dict[str, int] = {}
        for p in pecas:
            qtd[p["CodigoPeca"]] = qtd.get(p["CodigoPeca"], 0) + 1

        # ---- orcamento
        self._ir(f"new/so/Quotation.jsp?so={os_}",
                 "() => typeof partList !== 'undefined' && partList && typeof quotationId !== 'undefined'")
        r = self.pg.evaluate(JS_MONTAR, [qtd, SERVICO_COMPLETAR, DESCONTO_MAX, self.simular])
        t = r.get("t") or {}
        linha["itens_orcamento"] = "; ".join(r.get("itens") or r.get("acoes") or [])
        linha["restante"] = _brl(t.get("restante", 0))
        obs = list(r.get("acoes") or [])
        if t:
            obs.append(f"subtotal {_brl(t.get('subtotal'))} desconto {_brl(t.get('desconto'))} ({t.get('pct', 0)}%) total {_brl(t.get('total'))}")
        if not r.get("ok"):
            return linha | {"categoria": r["erro"], "mensagem_erro": r.get("detalhe", ""), "observacao": "; ".join(obs) + "; nao salvo"}
        salvar = r["mudou"] or not q.get("quotationItens")
        if self.simular:
            obs.append("SIMULACAO: " + ("salvaria rascunho" if salvar else "orcamento ja estava certo"))
        elif salvar:
            self.dialogos.clear()
            with self.pg.expect_navigation(timeout=60000):
                self.pg.evaluate("() => saveQuotation('DRAFT')")
            q2 = self.json(f"QuotationControl?&cmd=getQuotationData&so={os_}&modelCodeId=null&userId=1018&ip=").get("info") or {}
            itens = q2.get("quotationItens") or []
            total = sum(i["itemAmount"] * i["qty"] - i["discount"] for i in itens) - float((q2.get("quotation") or {}).get("totalDiscount") or 0)
            if abs(total - pago) > 0.009:
                return linha | {"categoria": "erro_salvar", "mensagem_erro": f"apos salvar o total ficou R$ {_brl(total)}",
                                "observacao": "; ".join(obs)}
            obs.append("rascunho salvo")
        else:
            obs.append("orcamento ja estava certo")

        # ---- venda GSPN (todas as pecas)
        categoria, msg_erro = "ok", ""
        if not so.get("manufacturerSo"):
            ids = [p["IDPecaEstoque"] for p in pecas]
            if self.simular:
                obs.append("SIMULACAO: criaria venda GSPN com IDs " + ", ".join(ids))
            else:
                self._ir(f"EditarOrdemServico.jsp?NumeroOSBusca={os_}",
                         "() => typeof AdicionarLinhaPecaVenda === 'function' && document.getElementById('TBCriarVendaGSPN') && document.getElementById('DataAtualAlteracaoOS')")
                # 1) informa cada ID de peca usada (Enter no campo "ID peca"). O COS so aceita essa
                #    saida para venda feita no dia; se recusar, a linha sai e a venda e criada
                #    pelas pecas da OS (igual a digitar o ID e clicar em Criar Venda GSPN).
                avisos_id, falhas = [], []
                for id_ in ids:
                    n = self.pg.evaluate("id => { AdicionarLinhaPecaVenda(String(id)); return document.getElementById('TBCriarVendaGSPN').rows.length; }", id_)
                    self.pg.wait_for_function(f"() => (document.getElementById('ResultadoOS{n}')||{{}}).innerText", timeout=90000)
                    res = self.pg.evaluate(f"() => [document.getElementById('StatusSaidaVenda{n}').value, document.getElementById('ResultadoOS{n}').innerText]")
                    if res[0] != "S":
                        avisos_id.append(f"ID {id_}: {res[1].strip()}")
                if avisos_id:
                    if re.search(r"pagamento", " ".join(avisos_id), re.I):
                        falhas += avisos_id
                    else:
                        obs.append("saida por ID recusada (" + "; ".join(avisos_id)[:200] + "): venda criada pelas pecas da OS")
                    self.pg.evaluate("""() => Array.prototype.slice.call(document.getElementsByName('StatusSaidaVenda'))
                                          .filter(e => e.value == 'E').forEach(e => { const tr = e.closest('tr'); if (tr) tr.remove(); })""")
                # 2) Criar Venda GSPN
                if not falhas:
                    self.dialogos.clear()
                    try:
                        with self.pg.expect_navigation(timeout=90000):
                            self.pg.evaluate("() => GerarNovaVendaGSPN()")
                    except Exception:
                        pass
                    fab = (self.json(f"QuotationControl?&cmd=getQuotationData&so={os_}&modelCodeId=null&userId=1018&ip=").get("info") or {}).get("so", {}).get("manufacturerSo", "")
                    if fab:
                        linha["OS_fabricante"] = fab
                        obs.append(f"venda GSPN criada ({fab}); IDs {', '.join(ids)}")
                    else:
                        falhas.append("Criar Venda GSPN: " + (" | ".join(self.dialogos) or "sem resposta"))
                if falhas:
                    msg_erro = " | ".join(falhas)
                    if re.search(r"pagamento", msg_erro, re.I):
                        return linha | {"categoria": "erro_venda_pagamento", "mensagem_erro": msg_erro,
                                        "observacao": "; ".join(obs) + "; nao liberada (erro de pagamento na venda)"}
                    categoria = "erro_venda"
                    obs.append("erro ao criar venda (nao e de pagamento): segue para liberar")
        else:
            obs.append(f"venda ja existia ({so.get('manufacturerSo')})")

        # ---- liberar
        resultado = self._liberar(os_, linha, obs, categoria, msg_erro)
        if resultado["categoria"] == "erro_liberar" and msg_erro:
            resultado["mensagem_erro"] = f"VENDA: {msg_erro} || LIBERAR: {resultado.get('mensagem_erro', '')}"
        return resultado

    def _liberar(self, os_, linha, obs, categoria, msg_erro):
        if self.simular:
            obs.append("SIMULACAO: liberaria a OS")
            return linha | {"categoria": "simulado_" + categoria, "mensagem_erro": msg_erro, "observacao": "; ".join(obs)}
        self._ir(f"EditarOrdemServico.jsp?NumeroOSBusca={os_}",
                 "() => typeof LiberarProduto === 'function' && document.getElementById('CodigoMotivoAtual')")
        self.pg.evaluate("() => LiberarProduto()")
        try:
            self.pg.wait_for_function(
                "() => $('#DialogAlertarConferenciaSerialeAcessorios').is(':visible') || /pronto|hipótese/.test(document.getElementById('TblLiberarProduto').innerText)",
                timeout=20000)
        except Exception:
            pass
        bloqueio = self.pg.evaluate("() => document.getElementById('TblLiberarProduto').innerText.trim()")
        if not self.pg.evaluate("() => $('#DialogAlertarConferenciaSerialeAcessorios').is(':visible')"):
            return linha | {"categoria": "erro_liberar", "mensagem_erro": (bloqueio or " | ".join(self.dialogos) or "janela de liberacao nao abriu")[:300],
                            "observacao": "; ".join(obs)}
        if self.pg.evaluate("() => (document.getElementById('HashObrigatorio')||{}).value") == "S":
            return linha | {"categoria": "erro_liberar", "mensagem_erro": "COS exige o codigo de liberacao do cliente",
                            "observacao": "; ".join(obs)}
        self.dialogos.clear()
        # jQuery 1.8 da tela da OS nao e iteravel: procura o botao pelo DOM.
        achou = self.pg.evaluate("""() => { const d = document.getElementById('DialogAlertarConferenciaSerialeAcessorios').closest('.ui-dialog');
            const b = d && Array.prototype.slice.call(d.querySelectorAll('button')).find(x => /Confirmar/.test(x.innerText));
            return !!b; }""")
        if not achou:
            return linha | {"categoria": "erro_liberar", "mensagem_erro": "botao Confirmar da liberacao nao encontrado",
                            "observacao": "; ".join(obs)}
        try:
            with self.pg.expect_navigation(timeout=60000):
                self.pg.evaluate("""() => Array.prototype.slice.call(document.getElementById('DialogAlertarConferenciaSerialeAcessorios')
                                      .closest('.ui-dialog').querySelectorAll('button')).find(x => /Confirmar/.test(x.innerText)).click()""")
        except Exception as e:
            self.dialogos.append("sem recarregar: " + str(e).splitlines()[0][:120])
        o2 = self.json(f"ControleOrdemServico?Acao=BuscarOSEdicao&NumeroOSBusca={os_}&IDUsuario=1018&IP=").get("OrdemServicoEdicao") or {}
        linha["status_COS"] = f"{o2.get('DescricaoStatus', '')} / {o2.get('DescricaoMotivo', '')}"
        if "ENTREG" not in _sem_acento(linha["status_COS"]):
            try:
                aviso = self.pg.evaluate("() => (document.getElementById('MensagemDialogAlertarConferenciaSerialeAcessorios')||{}).innerText || ''")
            except Exception:
                aviso = ""
            return linha | {"categoria": "erro_liberar", "mensagem_erro": ((aviso or "") + " " + " | ".join(self.dialogos)).strip()[:300] or "nao liberou",
                            "observacao": "; ".join(obs)}
        obs.append("liberada")
        return linha | {"categoria": categoria, "mensagem_erro": msg_erro, "observacao": "; ".join(obs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista")
    ap.add_argument("--os", nargs="*")
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--refazer", action="store_true", help="processa tambem as OS ja concluidas")
    a = ap.parse_args()
    os.makedirs(DADOS, exist_ok=True)
    try:
        os.remove(PARAR)
    except OSError:
        pass
    if a.os:
        lista = a.os
    else:
        caminho = a.lista
        if not caminho:
            with open(ULTIMA_LISTA, encoding="utf-8") as f:
                caminho = f.read().strip()
        caminho = os.path.join(PASTA, caminho) if not os.path.isabs(caminho) else caminho
        lista = ler_lista(caminho)
        with open(ULTIMA_LISTA, "w", encoding="utf-8") as f:
            f.write(os.path.relpath(caminho, PASTA))
    hoje = datetime.now().strftime("%Y-%m-%d")
    res = Resultado(hoje if not a.simular else hoje + "_simulacao")
    fila = [o for o in lista if a.refazer or a.os or not res.ja_concluida(o)]
    if a.limite:
        fila = fila[:a.limite]
    contagem: dict[str, int] = {}
    gravar_status(rodando=True, pid=os.getpid(), simular=a.simular, inicio=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                  total_lista=len(lista), total=len(fila), feitos=0, atual="", ultimo="", contagem={}, erro="",
                  arquivo=os.path.basename(res.caminho))
    print(f"{len(lista)} OS na lista, {len(fila)} para processar{' (SIMULACAO)' if a.simular else ''}", flush=True)
    robo = None
    try:
        robo = Robo(a.simular)
        for i, os_ in enumerate(fila, 1):
            if os.path.exists(PARAR):
                print("Parado pelo usuario.", flush=True)
                break
            gravar_status(atual=os_, feitos=i - 1)
            inicio = time.time()
            linha = None
            for tentativa in (1, 2):
                try:
                    linha = robo.processar(os_)
                    break
                except Exception as e:
                    erro = str(e).splitlines()[0][:250]
                    if "saiu do login" in erro:
                        raise
                    print(f"  {os_} tentativa {tentativa} falhou: {erro}", flush=True)
                    robo._nova_aba()
                    linha = {"OS": os_, "categoria": "cos_travou", "mensagem_erro": erro}
            res.gravar(linha)
            contagem[linha["categoria"]] = contagem.get(linha["categoria"], 0) + 1
            resumo = f"{os_}: {linha['categoria']} ({time.time() - inicio:.0f}s) {linha.get('mensagem_erro') or ''}".strip()
            print(resumo, flush=True)
            gravar_status(feitos=i, ultimo=resumo, contagem=contagem)
        gravar_status(rodando=False, atual="", fim=datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    except Exception as e:
        traceback.print_exc()
        gravar_status(rodando=False, atual="", erro=str(e)[:300])
        sys.exit(1)
    finally:
        if robo:
            robo.fechar()


if __name__ == "__main__":
    main()
