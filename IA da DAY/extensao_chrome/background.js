// background.js - guarda os passos da gravacao, tira prints e envia ao painel.
const MAX_PASSOS = 400;
const MAX_PRINTS = 30;
let fila = Promise.resolve();   // serializa as gravacoes no storage
let ultimoPrint = 0;

// A gravacao (com prints) fica no storage.session, que as paginas nao enxergam.
// As paginas so recebem a marca pequena "gravando" no storage.local.
const ler = chave => chave === 'gravacao'
  ? chrome.storage.session.get(chave).then(v => v[chave])
  : new Promise(r => chrome.storage.local.get(chave, v => r(v[chave])));
const gravar = async obj => {
  if ('gravacao' in obj) {
    await chrome.storage.session.set({gravacao: obj.gravacao});
    const ativa = !!(obj.gravacao && obj.gravacao.ativa);
    const atual = await new Promise(r => chrome.storage.local.get('gravando', v => r(v.gravando)));
    if (atual !== ativa) await chrome.storage.local.set({gravando: ativa});
  }
};
const esperar = ms => new Promise(r => setTimeout(r, ms));

function emSerie(tarefa) {
  fila = fila.then(tarefa).catch(e => console.warn('Assistente:', e));
  return fila;
}

async function registrar(passo, tab) {
  const g = await ler('gravacao');
  if (!g || !g.ativa || g.passos.length >= MAX_PASSOS) return null;
  const anterior = g.passos[g.passos.length - 1];
  if (anterior && ['preencher', 'selecionar'].includes(passo.acao) && anterior.acao === passo.acao && anterior.seletor === passo.seletor) {
    Object.assign(anterior, passo);
  } else if (anterior && passo.acao === 'abriu_pagina' && anterior.acao === 'abriu_pagina' && anterior.url === passo.url) {
    return null;
  } else {
    passo.n = g.passos.length + 1;
    g.passos.push(passo);
  }
  await gravar({gravacao: g});
  atualizarSelo(g);
  return ['clique', 'tecla', 'abriu_pagina'].includes(passo.acao) && tab ? passo.n : null;
}

async function tirarPrint(n, windowId) {
  const g = await ler('gravacao');
  if (!g || !g.ativa || g.prints.length >= MAX_PRINTS) return;
  // O Chrome limita a ~2 capturas por segundo.
  const agora = Date.now();
  if (agora - ultimoPrint < 600) await esperar(600 - (agora - ultimoPrint));
  ultimoPrint = Date.now();
  try {
    const dados = await chrome.tabs.captureVisibleTab(windowId, {format: 'jpeg', quality: 50});
    const atual = await ler('gravacao');
    if (!atual || !atual.ativa) return;
    atual.prints.push({n, dados});
    await gravar({gravacao: atual});
  } catch (e) { /* aba sem permissao de captura (ex.: pagina do navegador) */ }
}

function atualizarSelo(g) {
  const ativa = g && g.ativa;
  chrome.action.setBadgeBackgroundColor({color: '#c0394b'});
  chrome.action.setBadgeText({text: ativa ? String(g.passos.length || 'REC') : ''});
}

chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  if (msg.tipo === 'passo' && sender.tab) {
    const tab = sender.tab;
    emSerie(async () => {
      const n = await registrar(msg.passo, tab);
      if (n) { await esperar(500); await tirarPrint(n, tab.windowId); }
    });
    return false;
  }
  if (msg.tipo === 'iniciar') {
    emSerie(async () => {
      const g = {ativa: true, inicio: Date.now(), passos: [], prints: []};
      await gravar({gravacao: g});
      atualizarSelo(g);
      const [aba] = await chrome.tabs.query({active: true, currentWindow: true});
      if (aba && /^https?:/.test(aba.url || '')) {
        const n = await registrar({acao: 'abriu_pagina', url: aba.url, titulo: aba.title}, aba);
        if (n) await tirarPrint(n, aba.windowId);
      }
    }).then(() => responder({ok: true}));
    return true;
  }
  if (msg.tipo === 'descartar') {
    emSerie(async () => { await gravar({gravacao: null}); atualizarSelo(null); }).then(() => responder({ok: true}));
    return true;
  }
  if (msg.tipo === 'enviar') {
    emSerie(() => enviar(msg.agente, msg.observacao)).then(responder);
    return true;
  }
  return false;
});

// Paginas novas durante a gravacao viram passos "abriu a pagina".
chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status !== 'complete' || !/^https?:/.test(tab.url || '')) return;
  emSerie(async () => {
    const g = await ler('gravacao');
    if (!g || !g.ativa) return;
    const n = await registrar({acao: 'abriu_pagina', url: tab.url, titulo: tab.title}, tab);
    if (n && tab.active) await tirarPrint(n, tab.windowId);
  });
});

async function enviar(agente, observacao) {
  const cfg = (await ler('config')) || {};
  if (!cfg.servidor || !cfg.token) return {erro: 'Configure o endereço do painel e a chave primeiro.'};
  const g = await ler('gravacao');
  if (!g || !g.passos.length) return {erro: 'Nenhum passo gravado.'};
  g.ativa = false;
  await gravar({gravacao: g});
  atualizarSelo(null);
  try {
    const r = await fetch(cfg.servidor.replace(/\/+$/, '') + '/api/extensao/ensinar', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Painel': '1', 'X-Extensao-Token': cfg.token},
      body: JSON.stringify({
        agente, observacao: observacao || '',
        duracao: Math.round((Date.now() - g.inicio) / 1000),
        passos: g.passos, prints: g.prints
      })
    });
    const dados = await r.json().catch(() => ({}));
    if (!r.ok) return {erro: dados.erro || `Erro ${r.status} no painel.`};
    await gravar({gravacao: null});
    return {ok: true, passos: dados.passos};
  } catch (e) {
    return {erro: 'Não consegui falar com o painel. Ele está aberto? (' + e.message + ')'};
  }
}

// Ao reabrir o navegador o storage.session esta vazio: zera a marca das paginas.
chrome.runtime.onStartup.addListener(async () => {
  const g = await ler('gravacao');
  if (!g) await gravar({gravacao: null});
  atualizarSelo(g);
});
