"""
gravador_edge.py - Grava uma demonstracao feita pelo usuario no Microsoft Edge.

O painel abre o Edge (perfil proprio do assistente, que guarda os logins entre uma
gravacao e outra). O usuario faz o processo normalmente; cada clique, campo preenchido,
tecla Enter e troca de pagina vira um passo, com print da tela apos os cliques.
Senhas, codigos e dados de cartao nunca sao gravados (aparecem como [oculto]).
"""

from __future__ import annotations

import os
import queue
import re
import threading
import time
from datetime import datetime

PERFIL_EDGE = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "AssistenteNucleo", "Edge-ensino",
)
MAX_PASSOS = 400
MAX_PRINTS = 40

# Roda em cada pagina/frame. Manda passos para o Python via window.__awPasso.
_SCRIPT = r"""
(() => {
  if (window.__awGravando) return;
  window.__awGravando = true;
  const SENSIVEL = /senha|password|passwd|pwd|cvv|cvc|cart[aã]o|card|token|otp|c[oó]digo|2fa|pin\b|secret|segredo/i;
  const limpa = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const sensivel = e => {
    const t = (e.getAttribute('type') || '').toLowerCase();
    const ac = (e.getAttribute('autocomplete') || '').toLowerCase();
    if (t === 'password' || ac.includes('password') || ac.startsWith('cc-') || ac === 'one-time-code') return true;
    return SENSIVEL.test([e.name, e.id, e.placeholder, e.getAttribute('aria-label'), rotulo(e)].join(' '));
  };
  function rotulo(e) {
    if (e.id) {
      const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]');
      if (l) return limpa(l.innerText);
    }
    const pai = e.closest('label');
    if (pai) return limpa(pai.innerText);
    const ref = e.getAttribute('aria-labelledby');
    if (ref) {
      const r = document.getElementById(ref.split(' ')[0]);
      if (r) return limpa(r.innerText);
    }
    return limpa(e.getAttribute('aria-label') || e.placeholder || e.title || e.name || '');
  }
  function seletor(e) {
    if (e.id && !/\d{4,}/.test(e.id)) return '#' + CSS.escape(e.id);
    for (const a of ['data-testid', 'name', 'aria-label']) {
      const v = e.getAttribute(a);
      if (v) return e.tagName.toLowerCase() + '[' + a + '="' + v.replace(/"/g, '\\"') + '"]';
    }
    const partes = [];
    let atual = e;
    while (atual && atual.nodeType === 1 && partes.length < 4) {
      let p = atual.tagName.toLowerCase();
      const irmaos = atual.parentElement ? [...atual.parentElement.children].filter(x => x.tagName === atual.tagName) : [];
      if (irmaos.length > 1) p += ':nth-of-type(' + (irmaos.indexOf(atual) + 1) + ')';
      partes.unshift(p);
      atual = atual.parentElement;
    }
    return partes.join(' > ');
  }
  function descrever(e) {
    const tag = e.tagName.toLowerCase();
    let texto = tag === 'input' || tag === 'select' || tag === 'textarea' ? rotulo(e)
      : limpa(e.innerText || e.getAttribute('aria-label') || e.title || e.value || e.alt || '');
    if (!texto) { const img = e.querySelector && e.querySelector('img[alt], svg[aria-label]'); if (img) texto = limpa(img.getAttribute('alt') || img.getAttribute('aria-label')); }
    return {tag, tipo: e.getAttribute('type') || e.getAttribute('role') || '', texto, seletor: seletor(e)};
  }
  const enviar = d => { try { window.__awPasso(Object.assign({url: location.href, titulo: document.title}, d)); } catch (_) {} };
  const CLICAVEL = 'a, button, input[type=button], input[type=submit], input[type=checkbox], input[type=radio], [role=button], [role=link], [role=tab], [role=menuitem], [role=option], [onclick], summary, label, li, td';
  document.addEventListener('click', ev => {
    const e = ev.target.closest(CLICAVEL) || ev.target;
    if (!(e instanceof Element)) return;
    const d = descrever(e);
    if (e.matches('input[type=checkbox], input[type=radio]')) d.marcado = e.checked;
    enviar(Object.assign({acao: 'clique'}, d));
  }, true);
  document.addEventListener('change', ev => {
    const e = ev.target;
    if (!(e instanceof Element) || !e.matches('input, select, textarea')) return;
    const t = (e.getAttribute('type') || '').toLowerCase();
    if (['checkbox', 'radio', 'button', 'submit'].includes(t)) return;
    let valor;
    if (sensivel(e)) valor = '[oculto]';
    else if (e.tagName === 'SELECT') valor = limpa(e.options[e.selectedIndex] ? e.options[e.selectedIndex].text : e.value);
    else if (t === 'file') valor = [...(e.files || [])].map(f => f.name).join(', ');
    else valor = (e.value || '').slice(0, 200);
    enviar(Object.assign({acao: e.tagName === 'SELECT' ? 'selecionar' : 'preencher', valor}, descrever(e)));
  }, true);
  document.addEventListener('keydown', ev => {
    if (ev.key !== 'Enter' || !(ev.target instanceof Element)) return;
    if (ev.target.tagName === 'TEXTAREA') return;
    enviar(Object.assign({acao: 'tecla', tecla: 'Enter'}, descrever(ev.target)));
  }, true);
})();
"""


def _edge_instalado() -> bool:
    caminhos = [
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    return any(os.path.isfile(c) for c in caminhos)


class Gravacao:
    """Uma gravacao em andamento. Toda a parte do Playwright roda numa thread propria."""

    def __init__(self, agente: str, pasta_destino: str, relativo: str, url: str | None = None):
        self.agente = agente
        self.pasta = pasta_destino          # anexos/AAAA-MM-DD/gravacao_HHMMSS
        self.relativo = relativo            # mesmo caminho relativo a anexos/
        self.url = url
        self.passos: list[dict] = []
        self.prints: list[str] = []         # relativos a anexos/
        self.erro: str | None = None
        self.iniciado = datetime.now()
        self.ativo = False
        self.encerrado = threading.Event()
        self._parar = threading.Event()
        self._pronto = threading.Event()
        self._fila_prints: queue.Queue = queue.Queue()
        self._trava = threading.Lock()
        self._thread = threading.Thread(target=self._rodar, daemon=True)

    # ------------------------------------------------------------ controle
    def iniciar(self, timeout: float = 60):
        os.makedirs(self.pasta, exist_ok=True)
        self._thread.start()
        if not self._pronto.wait(timeout):
            self._parar.set()
            raise RuntimeError("O Edge demorou demais para abrir.")
        if self.erro:
            raise RuntimeError(self.erro)

    def parar(self, timeout: float = 30):
        self._parar.set()
        self.encerrado.wait(timeout)

    def status(self) -> dict:
        with self._trava:
            ultimo = self.passos[-1] if self.passos else None
            return {
                "ativo": self.ativo,
                "agente": self.agente,
                "passos": len(self.passos),
                "prints": len(self.prints),
                "ultimo": _texto_passo(ultimo) if ultimo else "",
                "inicio": self.iniciado.strftime("%H:%M:%S"),
                "erro": self.erro,
            }

    # ------------------------------------------------------------ registro
    def _registrar(self, passo: dict, pagina=None):
        with self._trava:
            if len(self.passos) >= MAX_PASSOS:
                return
            anterior = self.passos[-1] if self.passos else None
            # Varios 'change' seguidos no mesmo campo viram um so passo.
            if (anterior and passo.get("acao") in ("preencher", "selecionar")
                    and anterior.get("acao") == passo.get("acao")
                    and anterior.get("seletor") == passo.get("seletor")):
                anterior.update(passo)
                return
            # Navegacao para a mesma URL repetida nao conta.
            if (anterior and passo.get("acao") == "abriu_pagina"
                    and anterior.get("acao") == "abriu_pagina" and anterior.get("url") == passo.get("url")):
                return
            passo["n"] = len(self.passos) + 1
            passo["hora"] = datetime.now().strftime("%H:%M:%S")
            self.passos.append(passo)
            numero = passo["n"]
        if pagina is not None and passo.get("acao") in ("clique", "tecla", "abriu_pagina"):
            self._fila_prints.put((pagina, numero))

    def _tirar_prints(self):
        while True:
            try:
                pagina, numero = self._fila_prints.get_nowait()
            except queue.Empty:
                return
            if len(self.prints) >= MAX_PRINTS:
                continue
            try:
                if pagina.is_closed():
                    continue
                nome = f"passo_{numero:03d}.jpg"
                pagina.screenshot(path=os.path.join(self.pasta, nome), type="jpeg", quality=60, timeout=5000)
                rel = f"{self.relativo}/{nome}"
                with self._trava:
                    self.prints.append(rel)
                    for p in self.passos:
                        if p["n"] == numero:
                            p["print"] = rel
            except Exception:
                pass

    # ------------------------------------------------------------ thread do Playwright
    def _rodar(self):
        pw = contexto = None
        try:
            from playwright.sync_api import sync_playwright, TimeoutError as PwTimeout
            if not _edge_instalado():
                raise RuntimeError("Microsoft Edge nao encontrado neste computador.")
            os.makedirs(PERFIL_EDGE, exist_ok=True)
            pw = sync_playwright().start()
            try:
                contexto = pw.chromium.launch_persistent_context(
                    PERFIL_EDGE, channel="msedge", headless=False, no_viewport=True,
                    args=["--start-maximized"],
                )
            except Exception as exc:
                texto = str(exc)
                if "user data directory is already in use" in texto.lower() or "ProcessSingleton" in texto:
                    raise RuntimeError("O Edge do assistente ja esta aberto. Feche aquela janela e tente de novo.")
                raise RuntimeError(f"Nao foi possivel abrir o Edge: {texto.splitlines()[0][:200]}")

            def ao_passo(fonte, dados):
                if not isinstance(dados, dict):
                    return
                permitido = {"acao", "url", "titulo", "tag", "tipo", "texto", "seletor", "valor", "marcado", "tecla"}
                passo = {k: (str(v)[:300] if isinstance(v, str) else v) for k, v in dados.items() if k in permitido}
                self._registrar(passo, fonte.get("page"))

            def ao_navegar(quadro):
                if quadro.parent_frame is not None:
                    return
                url = quadro.url
                if not url or url.startswith(("about:", "edge:", "chrome:", "data:")):
                    return
                self._registrar({"acao": "abriu_pagina", "url": url[:300]}, quadro.page)

            def nova_pagina(pagina):
                pagina.on("framenavigated", ao_navegar)

            contexto.expose_binding("__awPasso", ao_passo)
            contexto.add_init_script(_SCRIPT)
            contexto.on("page", nova_pagina)
            for pagina in contexto.pages:
                nova_pagina(pagina)
            pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
            if self.url:
                try:
                    pagina.goto(self.url, wait_until="domcontentloaded", timeout=30000)
                except Exception:
                    pass
            pagina.bring_to_front()
            self.ativo = True
            self._pronto.set()

            fechado = False
            self.motivo = "parado pelo painel"
            while not self._parar.is_set():
                try:
                    # Esperar um evento do proprio contexto faz o Playwright processar os eventos.
                    contexto.wait_for_event("close", timeout=400)
                    fechado = True
                    self.motivo = "Edge fechado"
                    break
                except PwTimeout:
                    pass
                self._tirar_prints()
                if not contexto.pages:
                    fechado = True
                    self.motivo = "todas as abas fechadas"
                    break
            self._tirar_prints()
            if not fechado:
                contexto.close()
            contexto = None
        except Exception as exc:
            self.erro = self.erro or str(exc)
            self._pronto.set()
        finally:
            self.ativo = False
            try:
                if contexto is not None:
                    contexto.close()
            except Exception:
                pass
            try:
                if pw is not None:
                    pw.stop()
            except Exception:
                pass
            self.encerrado.set()

    # ------------------------------------------------------------ resultado
    def roteiro(self) -> str:
        """Texto curto, um passo por linha, para o agente aprender."""
        with self._trava:
            passos = list(self.passos)
        return montar_roteiro(passos)


CAMPOS_PASSO = {"acao", "url", "titulo", "tag", "tipo", "texto", "seletor", "valor", "marcado", "tecla"}
ACOES_PASSO = {"clique", "preencher", "selecionar", "tecla", "abriu_pagina"}


def limpar_passos(brutos) -> list[dict]:
    """Valida passos vindos de fora (extensao): so campos conhecidos, textos curtos, numerados."""
    passos = []
    if not isinstance(brutos, list):
        return passos
    for bruto in brutos[:MAX_PASSOS]:
        if not isinstance(bruto, dict) or bruto.get("acao") not in ACOES_PASSO:
            continue
        passo = {}
        for chave in CAMPOS_PASSO:
            valor = bruto.get(chave)
            if isinstance(valor, bool) and chave == "marcado":
                passo[chave] = valor
            elif isinstance(valor, str):
                passo[chave] = valor[:300]
        passo["n"] = len(passos) + 1
        passos.append(passo)
    return passos


def montar_roteiro(passos: list[dict]) -> str:
    linhas = []
    for p in passos:
        linha = f"{p['n']}. {_texto_passo(p)}"
        if p.get("seletor") and p.get("acao") != "abriu_pagina":
            linha += f"  (seletor: {p['seletor']})"
        if p.get("print"):
            linha += f"  [print: anexos/{p['print']}]"
        linhas.append(linha)
    return "\n".join(linhas)


def _texto_passo(p: dict) -> str:
    acao = p.get("acao")
    alvo = p.get("texto") or p.get("seletor") or p.get("tag") or "elemento"
    if acao == "abriu_pagina":
        return f"Abriu a pagina {p.get('url')}"
    if acao == "clique":
        extra = ""
        if "marcado" in p:
            extra = " (marcou)" if p["marcado"] else " (desmarcou)"
        return f"Clicou em \"{alvo}\"{extra} - {p.get('titulo') or p.get('url', '')}"[:260]
    if acao == "preencher":
        return f"Preencheu \"{alvo}\" com \"{p.get('valor', '')}\""
    if acao == "selecionar":
        return f"Escolheu \"{p.get('valor', '')}\" em \"{alvo}\""
    if acao == "tecla":
        return f"Apertou {p.get('tecla', 'Enter')} em \"{alvo}\""
    return re.sub(r"\s+", " ", str(p))[:200]


# ---------------------------------------------------------------- gravacao unica do PC
_atual: Gravacao | None = None
_trava_global = threading.Lock()


def iniciar(agente: str, anexos_dir: str, url: str | None = None) -> Gravacao:
    global _atual
    with _trava_global:
        if _atual is not None and not _atual.encerrado.is_set():
            raise RuntimeError(
                f"Ja existe uma gravacao no Edge em andamento (departamento {_atual.agente})."
            )
        dia = datetime.now().strftime("%Y-%m-%d")
        relativo = f"{dia}/gravacao_{datetime.now().strftime('%H%M%S')}"
        gravacao = Gravacao(agente, os.path.join(anexos_dir, *relativo.split("/")), relativo, url)
        gravacao.iniciar()
        _atual = gravacao
        return gravacao


def atual() -> Gravacao | None:
    return _atual


def encerrar(agente: str) -> Gravacao:
    global _atual
    with _trava_global:
        gravacao = _atual
        if gravacao is None or gravacao.agente != agente:
            raise LookupError("Nenhuma gravacao no Edge para este departamento.")
        gravacao.parar()
        _atual = None
        return gravacao


def esperar(segundos: float):
    time.sleep(segundos)
