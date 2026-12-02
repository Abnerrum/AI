// painel.js - conversa com o Claude: texto, anexos (colar/arrastar/escolher) e audio.
const $ = id => document.getElementById(id);
const conversa = $('conversa'), texto = $('texto'), previas = $('previas'), statusEl = $('status');
const agenteSelect = $('agente');
let agenteAtual = 'operacional';
let perfilAtual = 'admin';
let pendentes = [];          // arquivos a enviar
let fonte = null;            // EventSource da resposta em andamento
let viva = null;             // bolha da resposta em andamento
let limiteAtingido = false, enviando = false;
let gravador = null, pedacos = [], inicioGravacao = 0, relogio = null;

// ------------------------------------------------------------ markdown simples
function esc(s) { return s.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function inline(s) {
  return s
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\((\/relatorios\/(?:frotas|financeiro|operacional|administrativo)\/[A-Za-z0-9_-]+\.html)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
}
function md(fonteTexto) {
  const blocos = [];
  let s = esc(fonteTexto || '').replace(/```\w*\n?([\s\S]*?)```/g, (_, c) => `\u0000${blocos.push(c) - 1}\u0000`);
  const linhas = s.split('\n'), out = [];
  let i = 0;
  const celulas = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()));
  while (i < linhas.length) {
    const l = linhas[i];
    if (/^\u0000\d+\u0000$/.test(l.trim())) { out.push(`<pre><code>${blocos[+l.trim().slice(1, -1)]}</code></pre>`); i++; continue; }
    if (/^#{1,6}\s/.test(l)) { out.push(`<h3>${inline(l.replace(/^#+\s/, ''))}</h3>`); i++; continue; }
    if (l.trim().startsWith('|') && /^\s*\|?[\s:|-]+\|?\s*$/.test(linhas[i + 1] || '')) {
      let t = '<table><tr>' + celulas(l).map(c => `<th>${c}</th>`).join('') + '</tr>';
      i += 2;
      while (i < linhas.length && linhas[i].trim().startsWith('|')) { t += '<tr>' + celulas(linhas[i]).map(c => `<td>${c}</td>`).join('') + '</tr>'; i++; }
      out.push(t + '</table>'); continue;
    }
    if (/^\s*([-*]|\d+[.)])\s+/.test(l)) {
      const ordenada = /^\s*\d/.test(l), itens = [];
      while (i < linhas.length && /^\s*([-*]|\d+[.)])\s+/.test(linhas[i])) { itens.push(`<li>${inline(linhas[i].replace(/^\s*([-*]|\d+[.)])\s+/, ''))}</li>`); i++; }
      out.push(ordenada ? `<ol>${itens.join('')}</ol>` : `<ul>${itens.join('')}</ul>`); continue;
    }
    if (!l.trim()) { i++; continue; }
    const par = [];
    while (i < linhas.length && linhas[i].trim() && !/^(#{1,6}\s|\s*([-*]|\d+[.)])\s+|\s*\||\u0000)/.test(linhas[i])) { par.push(inline(linhas[i])); i++; }
    if (par.length) out.push(`<p>${par.join('<br>')}</p>`); else { out.push(`<p>${inline(l)}</p>`); i++; }
  }
  return out.join('').replace(/\u0000(\d+)\u0000/g, (_, n) => `<code>${blocos[+n]}</code>`);
}

// ------------------------------------------------------------ util
async function api(caminho, opcoes = {}) {
  opcoes.headers = Object.assign({'X-Painel': '1'}, opcoes.headers || {});
  const r = await fetch(caminho, opcoes);
  if (r.status === 401) { location.href = '/login'; throw new Error('sessao'); }
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(dados.erro || `Erro ${r.status}`);
  return dados;
}
function perto() { return conversa.scrollHeight - conversa.scrollTop - conversa.clientHeight < 120; }
function rolar(forcar) { if (forcar || perto()) conversa.scrollTop = conversa.scrollHeight; }
function aviso(msg) { statusEl.textContent = msg || ''; }
function erroAcessoRh(erro) {
  return erro.message === 'Erro 404'
    ? 'O servidor precisa ser reiniciado para carregar o acesso separado do RH. Feche o painel e abra novamente pelo INICIAR.bat.'
    : erro.message;
}
function el(tag, classe, html) { const e = document.createElement(tag); if (classe) e.className = classe; if (html != null) e.innerHTML = html; return e; }
function urlAgente(caminho) {
  return `${caminho}${caminho.includes('?') ? '&' : '?'}agente=${encodeURIComponent(agenteAtual)}`;
}
function atualizarUsoClaude(uso) {
  const bloqueado = uso.bloqueado;
  limiteAtingido = bloqueado;
  $('uso-claude').textContent = uso.habilitado
    ? `Claude hoje: ${uso.mensagens}/${uso.limite}`
    : `Trava desligada · ${uso.mensagens} hoje`;
  $('uso-claude').classList.toggle('bloqueado', bloqueado);
  $('trava-claude').textContent = uso.habilitado ? 'Destravar' : 'Ativar trava';
  $('trava-claude').title = uso.habilitado
    ? 'Desativar o limite diário de mensagens'
    : 'Reativar o limite diário de mensagens';
  $('enviar').disabled = bloqueado || enviando;
  $('texto').disabled = bloqueado;
  $('anexar').disabled = bloqueado;
  $('microfone').disabled = bloqueado;
  $('arquivo').disabled = bloqueado;
  if (bloqueado) {
    aviso(`Limite de ${uso.limite} mensagens hoje atingido. Use Destravar se precisar continuar.`);
  } else if (statusEl.textContent.startsWith('Limite de ')) {
    aviso('');
  }
}

// ------------------------------------------------------------ conversa
function anexosHtml(lista) {
  if (!lista || !lista.length) return '';
  return '<div class="anexos-msg">' + lista.map(a => {
    const url = '/anexos/' + a.split('/').map(encodeURIComponent).join('/');
    const nome = esc(a.split('/').pop().replace(/^\d{6}_[0-9a-f]{4}_/, ''));
    return /\.(png|jpe?g|gif|webp)$/i.test(a) ? `<a href="${url}" target="_blank"><img src="${url}" alt="${nome}"></a>`
                                               : `<a class="arquivo" href="${url}" target="_blank">📎 ${nome}</a>`;
  }).join('') + '</div>';
}
function telaUrl(a) { return '/anexos/' + a.split('/').map(encodeURIComponent).join('/'); }
function telasHtml(lista) {
  if (!lista || !lista.length) return '';
  return '<div class="telas-msg">' + lista.map(a =>
    `<a href="${telaUrl(a)}" target="_blank" title="Abrir em tamanho real"><img src="${telaUrl(a)}" alt="Tela do navegador" loading="lazy"></a>`
  ).join('') + '</div>';
}
function bolha(m) {
  const b = el('div', 'msg ' + m.papel);
  let html = m.papel === 'usuario' ? anexosHtml(m.anexos) + (m.texto ? `<p>${esc(m.texto).replace(/\n/g, '<br>')}</p>` : '')
                                   : md(m.texto || '_(sem texto)_') + telasHtml(m.telas);
  if (m.acoes && m.acoes.length) html += `<details class="acoes"><summary>${m.acoes.length} ${m.acoes.length === 1 ? 'ação' : 'ações'}</summary><ul>${m.acoes.map(a => `<li>${esc(a)}</li>`).join('')}</ul></details>`;
  b.innerHTML = html + `<div class="hora">${esc(m.hora || '')}</div>`;
  botoesCompartilhamento(b);
  return b;
}
function botoesCompartilhamento(container) {
  if (perfilAtual !== 'admin') return;
  container.querySelectorAll('a[href^="/relatorios/"]').forEach(link => {
    if (link.nextElementSibling?.classList.contains('compartilhar-relatorio')) return;
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.className = 'compartilhar-relatorio';
    botao.textContent = 'Compartilhar';
    botao.dataset.relatorio = link.getAttribute('href');
    link.insertAdjacentElement('afterend', botao);
  });
}
async function carregar() {
  const solicitado = agenteAtual;
  const dados = await api(urlAgente('/api/conversa'));
  if (solicitado !== agenteAtual) return;
  if (fonte) { fonte.close(); fonte = null; }
  conversa.innerHTML = '';
  const vazia = !dados.mensagens.length && !dados.rodando;
  $('app').classList.toggle('inicio', vazia);
  $('sugestoes-inicio')?.remove();
  if (vazia) {
    const agenteSelecionado = agenteSelect.selectedOptions[0]?.textContent || 'o agente';
    conversa.appendChild(el('div', 'vazio', `<span class="boas-vindas-etiqueta">${esc(agenteSelecionado)}</span><h2>Por onde começamos?</h2>`));
    const sugestoes = el('div', 'sugestoes', '<button type="button" data-sugestao="Abra o COS">Abrir o COS</button><button type="button" data-sugestao="Me ajude a organizar minhas tarefas de hoje">Organizar minhas tarefas</button><button type="button" data-sugestao="Quero ensinar um processo deste departamento">Ensinar um processo</button><button type="button" data-sugestao="Me ajude a criar um relatório">Criar um relatório</button>');
    sugestoes.id = 'sugestoes-inicio';
    $('compositor').querySelector('.linha').insertAdjacentElement('afterend', sugestoes);
    sugestoes.querySelectorAll('[data-sugestao]').forEach(botao => {
      botao.addEventListener('click', () => {
        texto.value = botao.dataset.sugestao;
        ajustar();
        texto.focus();
      });
    });
  }
  dados.mensagens.forEach(m => conversa.appendChild(bolha(m)));
  rolar(true);
  if (dados.rodando) acompanhar();
  else { ocupado(false); viva = null; }
  atualizarUsoClaude(dados.uso_claude);
}

// ------------------------------------------------------------ resposta ao vivo
function ocupado(sim) {
  $('enviar').hidden = sim; $('parar').hidden = !sim;
  if (!sim) aviso('');
}
function acompanhar() {
  ocupado(true);
  viva = el('div', 'msg claude');
  viva.appendChild(el('div', 'pensando', 'Trabalhando'));
  conversa.appendChild(viva);
  rolar(true);
  if (fonte) fonte.close();
  fonte = new EventSource(urlAgente('/api/eventos?desde=0'));
  fonte.onmessage = e => tratar(JSON.parse(e.data));
  fonte.onerror = () => aviso('Conexão instável, tentando de novo...');
}
function tratar(ev) {
  aviso('');
  const pensando = viva.querySelector('.pensando');
  if (ev.tipo === 'texto') {
    const t = el('div', 'parte', md(ev.texto));
    botoesCompartilhamento(t);
    viva.insertBefore(t, pensando);
  } else if (ev.tipo === 'ferramenta') {
    viva.insertBefore(el('div', 'chip', esc(ev.texto)), pensando);
    if (pensando) pensando.textContent = ev.texto;
  } else if (ev.tipo === 'tela') {
    viva.insertBefore(el('div', 'parte', telasHtml([ev.arquivo])), pensando);
  } else if (ev.tipo === 'erro') {
    viva.insertBefore(el('p', 'erro', esc(ev.texto)), pensando);
  } else if (ev.tipo === 'permissao') {
    const c = el('div', 'pedido', `<strong>O Claude pede autorização:</strong><div>${esc(ev.texto)}</div><details><summary>detalhes</summary><pre>${esc(ev.detalhe || '')}</pre></details><div class="botoes"><button class="permitir">Permitir</button><button class="negar">Negar</button></div>`);
    c.id = 'p-' + ev.id;
    c.querySelector('.permitir').onclick = () => responder(ev.id, {permitir: true}, c);
    c.querySelector('.negar').onclick = () => responder(ev.id, {permitir: false}, c);
    conversa.appendChild(c);
  } else if (ev.tipo === 'pergunta') {
    const c = el('div', 'pedido'); c.id = 'p-' + ev.id;
    const respostas = {};
    (ev.perguntas || []).forEach(q => {
      c.appendChild(el('strong', '', esc(q.question || '')));
      const botoes = el('div', 'botoes');
      (q.options || []).forEach(o => {
        const b = el('button', 'opcao', `${esc(o.label)}${o.description ? `<small>${esc(o.description)}</small>` : ''}`);
        b.onclick = () => {
          botoes.querySelectorAll('button').forEach(x => x.style.outline = '');
          b.style.outline = '2px solid var(--destaque)';
          respostas[q.question] = o.label;
          if (Object.keys(respostas).length === ev.perguntas.length) responder(ev.id, {respostas}, c);
        };
        botoes.appendChild(b);
      });
      const outra = el('button', 'opcao', 'Outra resposta (escrever)');
      outra.onclick = () => { const r = prompt(q.question); if (r) { respostas[q.question] = r; if (Object.keys(respostas).length === ev.perguntas.length) responder(ev.id, {respostas}, c); } };
      botoes.appendChild(outra);
      c.appendChild(botoes);
    });
    const cancelar = el('button', 'negar', 'Não responder'); cancelar.onclick = () => responder(ev.id, {permitir: false}, c);
    c.appendChild(cancelar);
    conversa.appendChild(c);
  } else if (ev.tipo === 'respondido') {
    const c = $('p-' + ev.id); if (c) c.classList.add('feito');
  } else if (ev.tipo === 'fim') {
    if (fonte) { fonte.close(); fonte = null; }
    carregar();
    return;
  }
  rolar();
}
async function responder(id, resposta, cartao) {
  cartao.classList.add('feito');
  try { await api('/api/responder', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(Object.assign({id, agente: agenteAtual}, resposta))}); }
  catch (e) { aviso(e.message); }
}

// ------------------------------------------------------------ envio
function mostrarPrevias() {
  previas.innerHTML = '';
  pendentes.forEach((f, i) => {
    const p = el('div', 'previa');
    if (f.type.startsWith('image/')) { const img = el('img'); img.src = URL.createObjectURL(f); p.appendChild(img); }
    p.appendChild(el('span', '', esc(f.name)));
    const x = el('button', '', '×'); x.title = 'Remover'; x.onclick = () => { pendentes.splice(i, 1); mostrarPrevias(); };
    p.appendChild(x);
    previas.appendChild(p);
  });
}
function adicionar(arquivos) {
  for (const f of arquivos) {
    if (!f) continue;
    const nome = f.name && f.name !== 'image.png' ? f.name : `print_${new Date().toISOString().slice(11, 19).replace(/:/g, '')}.png`;
    pendentes.push(f.name === nome ? f : new File([f], nome, {type: f.type}));
  }
  mostrarPrevias();
}
async function enviar() {
  if (enviando || limiteAtingido) return;
  const t = texto.value.trim();
  if (!t && !pendentes.length) return;
  const dados = new FormData();
  dados.append('agente', agenteAtual);
  dados.append('texto', t);
  dados.append('ensinar', $('ensinar').checked ? '1' : '0');
  pendentes.forEach(f => dados.append('arquivos', f, f.name));
  enviando = true;
  $('enviar').disabled = true;
  aviso(pendentes.length ? 'Enviando anexos...' : '');
  try {
    await api('/api/mensagem', {method: 'POST', body: dados});
    texto.value = ''; pendentes = []; mostrarPrevias(); ajustar();
    await carregar();
  } catch (e) {
    aviso(e.message);
    if (e.message.includes('Limite diario')) {
      try {
        const uso = await api(urlAgente('/api/conversa'));
        atualizarUsoClaude(uso.uso_claude);
      } catch (atualizacao) { aviso(atualizacao.message); }
    }
  } finally {
    enviando = false;
    $('enviar').disabled = limiteAtingido;
  }
}

// ------------------------------------------------------------ audio
async function microfone() {
  if (gravador) { gravador.stop(); return; }
  if (!window.isSecureContext || !navigator.mediaDevices) {
    aviso('Microfone só funciona em https ou no próprio PC (localhost). Use o link de internet ou anexe um arquivo de áudio.');
    return;
  }
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
  catch (e) {
    aviso(e.name === 'NotFoundError' || e.name === 'OverconstrainedError'
      ? 'Nenhum microfone encontrado neste aparelho. Conecte um fone com microfone, use o celular (opção 6) ou anexe um arquivo de áudio pelo 📎.'
      : e.name === 'NotReadableError'
        ? 'O microfone está em uso por outro programa (Teams, WhatsApp...). Feche-o e tente de novo.'
        : 'Microfone bloqueado: clique no ícone à esquerda do endereço, em Microfone escolha Permitir e recarregue a página.');
    return;
  }
  const tipo = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find(t => MediaRecorder.isTypeSupported(t)) || '';
  gravador = new MediaRecorder(stream, tipo ? {mimeType: tipo} : undefined);
  pedacos = [];
  gravador.ondataavailable = e => e.data.size && pedacos.push(e.data);
  gravador.onstop = async () => {
    stream.getTracks().forEach(t => t.stop());
    clearInterval(relogio);
    $('microfone').classList.remove('gravando');
    const mime = gravador.mimeType || 'audio/webm';
    gravador = null;
    const ext = mime.includes('mp4') ? 'm4a' : mime.includes('ogg') ? 'ogg' : 'webm';
    const dados = new FormData();
    dados.append('audio', new Blob(pedacos, {type: mime}), `audio.${ext}`);
    aviso('Transcrevendo áudio... (a primeira vez demora mais)');
    try {
      const r = await api('/api/transcrever', {method: 'POST', body: dados});
      texto.value = (texto.value ? texto.value + ' ' : '') + r.texto;
      ajustar(); texto.focus();
      aviso('Áudio transcrito. Confira o texto e envie.');
    } catch (e) { aviso(e.message); }
  };
  gravador.start();
  inicioGravacao = Date.now();
  $('microfone').classList.add('gravando');
  relogio = setInterval(() => aviso(`Gravando ${Math.round((Date.now() - inicioGravacao) / 1000)}s - toque no microfone para parar`), 500);
}

// ------------------------------------------------------------ ensinar pelo Edge
let vigiaGravacao = null;
function mostrarGravacao(status) {
  const ativo = !!(status && status.ativo);
  $('barra-gravacao').hidden = !ativo;
  $('gravar-edge').hidden = ativo;
  if (!ativo) { clearInterval(vigiaGravacao); vigiaGravacao = null; return; }
  $('gravacao-titulo').textContent = `Gravando no Edge · ${status.passos} ${status.passos === 1 ? 'passo' : 'passos'} · desde ${status.inicio}`;
  $('gravacao-detalhe').textContent = status.ultimo
    ? `Último: ${status.ultimo}`
    : 'Faça o processo no Edge. Se quiser, explique no campo de mensagem o que ele faz.';
  if (!vigiaGravacao) vigiaGravacao = setInterval(atualizarGravacao, 2000);
}
async function atualizarGravacao() {
  try {
    const status = await api(urlAgente('/api/gravacao'));
    if (!status.ativo && status.agente === agenteAtual && status.passos > 0) {
      // O Edge foi fechado pelo usuario: oferece enviar o que foi gravado.
      mostrarGravacao(null);
      $('barra-gravacao').hidden = false;
      $('gravar-edge').hidden = true;
      $('gravacao-titulo').textContent = 'Gravação encerrada (Edge fechado)';
      $('gravacao-detalhe').textContent = 'Clique em "Parar e ensinar" para enviar ao agente ou em "Descartar".';
      return;
    }
    mostrarGravacao(status);
  } catch (e) { aviso(e.message); }
}
$('gravar-edge').onclick = async () => {
  const url = prompt('Endereço do site para abrir no Edge (deixe vazio para começar numa aba em branco):', '');
  if (url === null) return;
  $('gravar-edge').disabled = true;
  aviso('Abrindo o Edge...');
  try {
    const status = await api('/api/gravacao/iniciar', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({agente: agenteAtual, url})
    });
    $('ensinar').checked = true;
    aviso('Edge aberto. Faça o processo normalmente; senhas não são gravadas.');
    mostrarGravacao(status);
  } catch (e) { aviso(e.message); }
  finally { $('gravar-edge').disabled = false; }
};
$('parar-gravacao').onclick = async () => {
  $('parar-gravacao').disabled = true;
  aviso('Enviando a gravação para o agente aprender...');
  try {
    await api('/api/gravacao/parar', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({agente: agenteAtual, observacao: texto.value})
    });
    texto.value = ''; ajustar();
    mostrarGravacao(null);
    $('barra-gravacao').hidden = true; $('gravar-edge').hidden = false;
    await carregar();
  } catch (e) { aviso(e.message); }
  finally { $('parar-gravacao').disabled = false; }
};
$('descartar-gravacao').onclick = async () => {
  if (!confirm('Descartar esta gravação? Os passos e prints serão apagados.')) return;
  try {
    await api('/api/gravacao/parar', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({agente: agenteAtual, descartar: true})
    });
  } catch (e) { aviso(e.message); }
  mostrarGravacao(null);
  $('barra-gravacao').hidden = true; $('gravar-edge').hidden = false;
};

// ------------------------------------------------------------ extensao do navegador
async function mostrarChaveExtensao(nova) {
  try {
    const dados = await api('/api/extensao/token', nova
      ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}
      : {});
    $('extensao-servidor').value = dados.servidor;
    $('extensao-token').value = dados.token;
    if (nova) $('status-extensao').textContent = 'Nova chave gerada. Atualize a chave na extensão.';
  } catch (e) { $('status-extensao').textContent = e.message; }
}
$('extensao').onclick = () => { $('modal-extensao').showModal(); mostrarChaveExtensao(false); };
$('fechar-extensao').onclick = () => $('modal-extensao').close();
$('nova-chave-extensao').onclick = () => {
  if (confirm('Gerar uma nova chave? A extensão vai parar de funcionar até você colar a chave nova.')) mostrarChaveExtensao(true);
};
$('copiar-chave-extensao').onclick = async () => {
  try { await navigator.clipboard.writeText($('extensao-token').value); $('status-extensao').textContent = 'Chave copiada.'; }
  catch (e) { $('extensao-token').select(); $('status-extensao').textContent = 'Selecione e copie a chave com Ctrl+C.'; }
};

// ------------------------------------------------------------ eventos da tela
function ajustar() { texto.style.height = 'auto'; texto.style.height = Math.min(texto.scrollHeight, 180) + 'px'; }
texto.addEventListener('input', ajustar);
texto.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !matchMedia('(pointer: coarse)').matches) { e.preventDefault(); enviar(); } });
texto.addEventListener('paste', e => {
  const arquivos = [...(e.clipboardData?.items || [])].filter(i => i.kind === 'file').map(i => i.getAsFile());
  if (arquivos.length) { e.preventDefault(); adicionar(arquivos); }
});
$('anexar').onclick = () => $('arquivo').click();
$('arquivo').onchange = e => { adicionar(e.target.files); e.target.value = ''; };
$('enviar').onclick = enviar;
$('parar').onclick = () => api('/api/parar', {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({agente: agenteAtual})
}).catch(e => aviso(e.message));
$('agente').onchange = async () => {
  agenteAtual = agenteSelect.value;
  $('agente-descricao').textContent = agenteSelect.selectedOptions[0]?.dataset.descricao || 'Seu assistente especializado';
  $('barra-titulo').textContent = agenteSelect.selectedOptions[0]?.textContent || 'Assistente Núcleo';
  if (telaPequena()) lateral(false);
  try { localStorage.setItem('agente-departamento', agenteAtual); }
  catch (e) { console.warn('Nao foi possivel salvar o departamento selecionado.', e); }
  pendentes = [];
  mostrarPrevias();
  $('ensinar').checked = false;
  try { await carregar(); await atualizarGravacao(); } catch (e) { aviso(e.message); }
};
$('microfone').onclick = microfone;
$('compartilhamentos').onclick = abrirCompartilhamentos;
$('fechar-compartilhamentos').onclick = () => $('modal-compartilhamentos').close();
conversa.addEventListener('click', async e => {
  const botao = e.target.closest('.compartilhar-relatorio');
  if (!botao) return;
  const relatorio = botao.dataset.relatorio.match(
    /^\/relatorios\/(frotas|financeiro|operacional|administrativo)\/([A-Za-z0-9_-]+\.html)$/
  );
  if (!relatorio) { aviso('O endereço deste relatório não é válido para compartilhamento.'); return; }
  if (!confirm('Este link será público: qualquer pessoa que o receber poderá ver o relatório. Ele permanecerá ativo até ser revogado. Para acesso pela internet, deixe a opção 6 ou 7 ativa. Continuar?')) return;
  botao.disabled = true;
  try {
    const compartilhamento = await api('/api/compartilhamentos', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({agente: relatorio[1], nome: relatorio[2]})
    });
    const hostname = new URL(compartilhamento.url).hostname;
    const enderecoLocal = hostname === 'localhost' || hostname === '[::1]' ||
      /^(127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(hostname);
    const dicaTunel = enderecoLocal
      ? ' Para acesso fora da rede local, inicie a opção 6 ou 7.'
      : '';
    try {
      await navigator.clipboard.writeText(compartilhamento.url);
      aviso(`Link público copiado.${dicaTunel} Você pode revogá-lo em “Links públicos”.`);
    } catch (e) {
      window.prompt('Copie o link público do relatório:', compartilhamento.url);
      aviso(`Link criado.${dicaTunel} Você pode revogá-lo em “Links públicos”.`);
    }
  } catch (e) { aviso(e.message); }
  finally { botao.disabled = false; }
});
async function abrirCompartilhamentos() {
  const lista = $('lista-compartilhamentos');
  lista.replaceChildren(el('p', '', 'Carregando links...'));
  $('modal-compartilhamentos').showModal();
  try {
    const dados = await api('/api/compartilhamentos');
    lista.replaceChildren();
    if (!dados.compartilhamentos.length) {
      lista.appendChild(el('p', '', 'Ainda não há relatórios compartilhados.'));
      return;
    }
    dados.compartilhamentos.forEach(compartilhamento => {
      const item = el('div', 'item-compartilhamento');
      const info = document.createElement('div');
      const nome = document.createElement('strong');
      nome.textContent = `${compartilhamento.agente} · ${compartilhamento.nome}`;
      const link = document.createElement('a');
      link.href = compartilhamento.url;
      link.target = '_blank';
      link.rel = 'noopener';
      link.textContent = compartilhamento.url;
      const criado = document.createElement('small');
      criado.textContent = `Criado em ${compartilhamento.criado || 'data desconhecida'}`;
      info.append(nome, document.createElement('br'), link, document.createElement('br'), criado);
      const revogar = el('button', 'botao-revogar', 'Revogar');
      revogar.type = 'button';
      revogar.onclick = async () => {
        if (!confirm(`Revogar o link público de "${compartilhamento.nome}"?`)) return;
        revogar.disabled = true;
        try {
          await api('/api/compartilhamentos', {
            method: 'DELETE',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({token: compartilhamento.token})
          });
          item.remove();
          if (!lista.querySelector('.item-compartilhamento')) {
            lista.appendChild(el('p', '', 'Ainda não há relatórios compartilhados.'));
          }
        } catch (e) {
          aviso(e.message);
          revogar.disabled = false;
        }
      };
      item.append(info, revogar);
      lista.appendChild(item);
    });
  } catch (e) {
    lista.replaceChildren(el('p', 'erro', e.message));
  }
}
$('trava-claude').onclick = async () => {
  try {
    const atual = await api('/api/limite');
    const habilitado = !atual.habilitado;
    const confirmacao = habilitado
      ? 'Reativar o limite diário de mensagens?'
      : 'Destravar o limite diário? O painel poderá enviar mensagens sem esse teto e consumir mais créditos.';
    if (!confirm(confirmacao)) return;
    const uso = await api('/api/limite', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({habilitado})
    });
    atualizarUsoClaude(uso);
  } catch (e) { aviso(e.message); }
};
$('conhecimentos').onclick = async () => {
  try {
    const dados = await api(urlAgente('/api/conhecimentos'));
    const editor = $('texto-conhecimentos');
    editor.value = dados.conteudo;
    editor.dataset.original = dados.conteudo;
    $('status-conhecimentos').textContent = '';
    $('modal-conhecimentos').showModal();
  } catch (e) { aviso(e.message); }
};
$('acesso-rh').onclick = async () => {
  try {
    const acesso = await api('/api/acesso-rh');
    $('usuario-rh').value = acesso.usuario || '';
    $('senha-rh').value = '';
    $('repetir-senha-rh').value = '';
    $('status-acesso-rh').textContent = acesso.configurado
      ? 'Acesso configurado. Preencha uma nova senha para atualizar.'
      : 'Ainda não há um login separado configurado para RH.';
    $('modal-acesso-rh').showModal();
  } catch (e) { aviso(erroAcessoRh(e)); }
};
async function verificarContaClaudeRh(abrir = false) {
  if (abrir) {
    $('status-login-claude-rh').textContent = '';
    $('modal-claude-rh').showModal();
  }
  try {
    const status = await api('/api/claude-rh');
    $('status-claude-rh').textContent = status.conectado
      ? `Conectado à conta ${status.email_conectado}.`
      : status.email_conectado
        ? `Conectada outra conta (${status.email_conectado}). Conecte a conta correta do RH.`
        : status.instalado
          ? `A conta ${status.email_esperado} ainda não foi conectada neste computador.`
          : 'Claude Code não está instalado neste computador.';
  } catch (e) { $('status-claude-rh').textContent = erroAcessoRh(e); }
}
$('conta-claude-rh').onclick = () => verificarContaClaudeRh(true);
$('fechar-claude-rh').onclick = () => $('modal-claude-rh').close();
$('verificar-claude-rh').onclick = () => verificarContaClaudeRh();
$('login-claude-rh').onclick = async () => {
  const botao = $('login-claude-rh');
  botao.disabled = true;
  $('status-login-claude-rh').textContent = 'Abrindo o login oficial no computador do painel...';
  try {
    const resultado = await api('/api/claude-rh/login', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: '{}'
    });
    $('status-login-claude-rh').textContent = resultado.conectado
      ? 'A conta Claude do RH já está conectada.'
      : resultado.iniciado
        ? 'Janela de login aberta neste computador. Conclua o acesso e clique em “Verificar conexão”.'
        : 'A janela de login já está aberta. Conclua o acesso e depois verifique a conexão.';
  } catch (e) { $('status-login-claude-rh').textContent = erroAcessoRh(e); }
  finally { botao.disabled = false; }
};
$('fechar-acesso-rh').onclick = () => $('modal-acesso-rh').close();
$('salvar-acesso-rh').onclick = async () => {
  const botao = $('salvar-acesso-rh');
  botao.disabled = true;
  $('status-acesso-rh').textContent = 'Salvando acesso...';
  try {
    const dados = await api('/api/acesso-rh', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        usuario: $('usuario-rh').value,
        senha: $('senha-rh').value,
        repetir: $('repetir-senha-rh').value
      })
    });
    $('senha-rh').value = '';
    $('repetir-senha-rh').value = '';
    $('status-acesso-rh').textContent = `Acesso RH configurado para "${dados.usuario}". A senha fica protegida no cofre do Windows.`;
  } catch (e) { $('status-acesso-rh').textContent = erroAcessoRh(e); }
  finally { botao.disabled = false; }
};
$('fechar-conhecimentos').onclick = () => {
  const editor = $('texto-conhecimentos');
  if (editor.value !== editor.dataset.original && !confirm('Descartar as alteracoes nao salvas?')) return;
  $('modal-conhecimentos').close();
};
$('salvar-conhecimentos').onclick = async () => {
  const botao = $('salvar-conhecimentos');
  botao.disabled = true;
  $('status-conhecimentos').textContent = 'Salvando...';
  try {
    const conteudo = $('texto-conhecimentos').value;
    const dados = await api('/api/conhecimentos', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({conteudo, agente: agenteAtual})
    });
    $('texto-conhecimentos').dataset.original = conteudo;
    $('status-conhecimentos').textContent = `${dados.caracteres} caracteres salvos neste computador.`;
  } catch (e) { $('status-conhecimentos').textContent = e.message; }
  finally { botao.disabled = false; }
};
$('nova').onclick = async () => {
  if (!confirm('Começar uma conversa nova? A atual fica guardada no histórico.')) return;
  try {
    await api('/api/nova', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({agente: agenteAtual})
    });
    carregar();
  } catch (e) { aviso(e.message); }
};
// ------------------------------------------------------------ modo direto (sem perguntar)
function mostrarModoDireto(ligado) {
  $('modo-direto-texto').textContent = `Executar direto: ${ligado ? 'LIGADO' : 'desligado'}`;
  $('modo-direto').dataset.ligado = ligado ? '1' : '0';
  $('modo-direto').style.fontWeight = ligado ? '600' : '';
}
async function carregarModoDireto() {
  try { mostrarModoDireto((await api('/api/modo-direto')).ligado); } catch (e) { /* perfil RH */ }
}
$('modo-direto').onclick = async () => {
  const ligar = $('modo-direto').dataset.ligado !== '1';
  if (!ligar && !confirm('Desligar? O agente volta a pedir confirmação antes de pagar, emitir, enviar, aprovar ou excluir.')) return;
  try {
    mostrarModoDireto((await api('/api/modo-direto', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ligado: ligar})})).ligado);
    aviso(ligar ? 'Executar direto ligado: vale a partir da próxima mensagem.' : 'Executar direto desligado.');
  } catch (e) { aviso(e.message); }
};

// ------------------------------------------------------------ rotina: confronto venda GSPN
let textoConfronto = '';
function dataBr(d) { const [a, m, dia] = d.split('-'); return `${dia}/${m}/${a}`; }
$('rotina-confronto').onclick = async () => {
  $('status-confronto').textContent = '';
  $('status-relatorio-confronto').textContent = '';
  $('confronto-lista').value = '';
  const sel = $('confronto-data');
  sel.innerHTML = '<option value="">Todas as datas (situação mais recente de cada OS)</option>';
  $('modal-confronto').showModal();
  try {
    const dados = await api('/api/rotinas/confronto');
    textoConfronto = dados.texto;
    dados.datas.forEach(d => { const o = document.createElement('option'); o.value = d; o.textContent = dataBr(d); sel.appendChild(o); });
    if (dados.datas.length) sel.value = dados.datas[0];
  } catch (e) { $('status-relatorio-confronto').textContent = e.message; }
};
$('fechar-confronto').onclick = () => $('modal-confronto').close();
let relogioRobo = null;
function mostrarRobo(st) {
  const caixa = $('robo-progresso');
  if (!st || (!st.rodando && !st.fim && !st.erro)) { caixa.hidden = true; return; }
  caixa.hidden = false;
  $('robo-barra').max = st.total || 1;
  $('robo-barra').value = st.feitos || 0;
  const cont = Object.entries(st.contagem || {}).map(([k, v]) => `${k}: ${v}`).join(' · ');
  $('robo-texto').innerHTML = esc(
    (st.rodando ? `Robô rodando${st.simular ? ' (simulação)' : ''}: ${st.feitos || 0} de ${st.total || 0}` + (st.atual ? ` — OS ${st.atual}` : '')
                : `Robô terminou${st.fim ? ' em ' + st.fim : ''}: ${st.feitos || 0} de ${st.total || 0}`) +
    (cont ? `\n${cont}` : '') + (st.erro ? `\nErro: ${st.erro}` : '') + (st.ultimo ? `\nÚltima: ${st.ultimo}` : '')
  ).replace(/\n/g, '<br>');
  $('parar-robo').hidden = !st.rodando;
  $('iniciar-robo').disabled = !!st.rodando;
}
async function acompanharRobo() {
  clearInterval(relogioRobo);
  const passo = async () => {
    try {
      const st = await api('/api/rotinas/confronto/robo');
      mostrarRobo(st);
      if (!st.rodando) clearInterval(relogioRobo);
    } catch (e) { clearInterval(relogioRobo); }
  };
  await passo();
  relogioRobo = setInterval(() => { if ($('modal-confronto').open) passo(); else clearInterval(relogioRobo); }, 3000);
}
$('rotina-confronto').addEventListener('click', acompanharRobo);
$('iniciar-robo').onclick = async () => {
  const dados = new FormData();
  const arquivo = $('confronto-lista').files[0];
  if (arquivo) dados.append('lista', arquivo, arquivo.name);
  $('status-confronto').textContent = 'Iniciando o robô...';
  try {
    await api('/api/rotinas/confronto/robo', {method: 'POST', body: dados});
    $('status-confronto').textContent = '';
    acompanharRobo();
  } catch (e) { $('status-confronto').textContent = e.message; }
};
$('parar-robo').onclick = async () => {
  try { await api('/api/rotinas/confronto/robo/parar', {method: 'POST'}); $('status-confronto').textContent = 'Parando depois da OS atual...'; }
  catch (e) { $('status-confronto').textContent = e.message; }
};
$('iniciar-confronto').onclick = async () => {
  if (enviando) return;
  const arquivo = $('confronto-lista').files[0];
  const lista = arquivo
    ? 'A lista de OS e o arquivo anexado: use exatamente essas OS, sem filtrar.'
    : 'Sem lista nova: continue a ultima lista usada, pulando as OS ja registradas no CSV.';
  const btn = $('iniciar-confronto');
  btn.disabled = true;
  $('status-confronto').textContent = 'Iniciando...';
  try {
    if (agenteAtual !== 'operacional' && [...agenteSelect.options].some(o => o.value === 'operacional')) {
      agenteSelect.value = 'operacional';
      await $('agente').onchange();
    }
    const dados = new FormData();
    dados.append('agente', 'operacional');
    dados.append('texto', (textoConfronto || '').replace('{lista}', lista));
    dados.append('ensinar', '0');
    if (arquivo) dados.append('arquivos', arquivo, arquivo.name);
    enviando = true;
    await api('/api/mensagem', {method: 'POST', body: dados});
    $('modal-confronto').close();
    await carregar();
  } catch (e) { $('status-confronto').textContent = e.message; }
  finally { enviando = false; btn.disabled = false; }
};
$('gerar-relatorio-confronto').onclick = async () => {
  const st = $('status-relatorio-confronto');
  st.textContent = 'Gerando...';
  try {
    const r = await api('/api/rotinas/confronto/relatorio', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({data: $('confronto-data').value || null})
    });
    st.innerHTML = `Pronto: <a href="${esc(r.url)}" download>${esc(r.nome)}</a> (cópia em Downloads\\Operacional)`;
    location.href = r.url;
  } catch (e) { st.textContent = e.message; }
};

// ------------------------------------------------------------ menu lateral
const telaPequena = () => window.matchMedia('(max-width: 860px)').matches;
function lateral(abrir) {
  const app = $('app');
  if (telaPequena()) {
    app.classList.toggle('lateral-aberta', abrir);
    $('fundo-lateral').hidden = !abrir;
  } else {
    app.classList.toggle('lateral-fechada', !abrir);
    try { localStorage.setItem('lateral-fechada', abrir ? '0' : '1'); } catch (e) { /* sem armazenamento */ }
  }
}
$('abrir-lateral').onclick = () => lateral(true);
$('fechar-lateral').onclick = () => lateral(false);
$('fundo-lateral').onclick = () => lateral(false);
$('lateral').addEventListener('click', e => {
  if (telaPequena() && e.target.closest('button.item-lateral')) lateral(false);
});
try { if (localStorage.getItem('lateral-fechada') === '1' && !telaPequena()) $('app').classList.add('lateral-fechada'); }
catch (e) { /* sem armazenamento */ }
['dragover', 'dragenter'].forEach(t => document.addEventListener(t, e => { e.preventDefault(); document.body.classList.add('soltar'); }));
['dragleave', 'drop'].forEach(t => document.addEventListener(t, e => { e.preventDefault(); document.body.classList.remove('soltar'); }));
document.addEventListener('drop', e => adicionar(e.dataTransfer.files));

async function iniciar() {
  try {
    const dados = await api('/api/agentes');
    perfilAtual = dados.perfil;
    agenteSelect.innerHTML = '';
    dados.agentes.forEach(item => {
      const opcao = document.createElement('option');
      opcao.value = item.id;
      opcao.textContent = item.nome;
      opcao.title = item.descricao;
      opcao.dataset.descricao = item.descricao;
      agenteSelect.appendChild(opcao);
    });
    const acessoRh = dados.perfil === 'rh';
    $('acesso-rh').hidden = acessoRh;
    $('conta-claude-rh').hidden = acessoRh;
    $('compartilhamentos').hidden = acessoRh;
    $('extensao').hidden = acessoRh;
    $('rotina-confronto').hidden = acessoRh;
    $('modo-direto').hidden = acessoRh;
    if (!acessoRh) carregarModoDireto();
    $('titulo-rotinas').hidden = acessoRh;
    $('trava-claude').hidden = acessoRh;
    $('agente').disabled = acessoRh;
    $('perfil-acesso').hidden = !acessoRh;
    $('perfil-acesso').textContent = acessoRh ? 'Acesso exclusivo do RH' : '';
    let salvo = null;
    try { salvo = localStorage.getItem('agente-departamento'); }
    catch (e) { console.warn('Nao foi possivel recuperar o departamento selecionado.', e); }
    agenteAtual = acessoRh ? 'rh' : dados.agentes.some(item => item.id === salvo) ? salvo : 'operacional';
    agenteSelect.value = agenteAtual;
    $('agente-descricao').textContent = agenteSelect.selectedOptions[0]?.dataset.descricao || 'Seu assistente especializado';
    $('barra-titulo').textContent = agenteSelect.selectedOptions[0]?.textContent || 'Assistente Núcleo';
    await carregar();
    await atualizarGravacao();
  } catch (e) { aviso(e.message); }
}

iniciar();
