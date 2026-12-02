const $ = id => document.getElementById(id);
const ler = chave => chave === 'gravacao'
  ? chrome.storage.session.get(chave).then(v => v[chave])
  : new Promise(r => chrome.storage.local.get(chave, v => r(v[chave])));
const gravar = obj => new Promise(r => chrome.storage.local.set(obj, r));
const mandar = msg => new Promise(r => chrome.runtime.sendMessage(msg, r));
const status = t => { $('status').textContent = t || ''; };

async function telaConfig() {
  const cfg = (await ler('config')) || {};
  $('servidor').value = cfg.servidor || 'http://localhost:5050';
  $('token').value = cfg.token || '';
  $('tela-config').hidden = false;
  $('tela-principal').hidden = true;
}

async function carregarAgentes(cfg) {
  const r = await fetch(cfg.servidor.replace(/\/+$/, '') + '/api/extensao/agentes', {headers: {'X-Extensao-Token': cfg.token}});
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(dados.erro || `Erro ${r.status}`);
  const salvo = await ler('agente');
  $('agente').innerHTML = '';
  dados.agentes.forEach(a => {
    const o = document.createElement('option');
    o.value = a.id; o.textContent = a.nome;
    $('agente').appendChild(o);
  });
  if (salvo && dados.agentes.some(a => a.id === salvo)) $('agente').value = salvo;
}

async function atualizar() {
  const g = await ler('gravacao');
  const ativa = !!(g && g.ativa);
  $('parado').hidden = ativa;
  $('gravando').hidden = !ativa;
  if (ativa) {
    const seg = Math.round((Date.now() - g.inicio) / 1000);
    $('contagem').textContent = `Gravando · ${g.passos.length} passos · ${Math.floor(seg / 60)}min${String(seg % 60).padStart(2, '0')}s`;
  } else if (g && g.passos && g.passos.length) {
    // Envio anterior falhou: permite tentar de novo.
    $('parado').hidden = true;
    $('gravando').hidden = false;
    $('contagem').textContent = `Gravação parada · ${g.passos.length} passos (não enviada)`;
  }
}

async function iniciar() {
  const cfg = (await ler('config')) || {};
  if (!cfg.servidor || !cfg.token) { await telaConfig(); return; }
  $('tela-principal').hidden = false;
  try { await carregarAgentes(cfg); status(''); }
  catch (e) { status('Painel indisponível: ' + e.message); }
  await atualizar();
  setInterval(atualizar, 1000);
}

$('salvar-config').onclick = async () => {
  const servidor = $('servidor').value.trim().replace(/\/+$/, '');
  const token = $('token').value.trim();
  if (!/^https?:\/\//.test(servidor) || !token) { status('Preencha o endereço (http/https) e a chave.'); return; }
  await gravar({config: {servidor, token}});
  $('tela-config').hidden = true;
  await iniciar();
};
$('configurar').onclick = telaConfig;
$('agente').onchange = () => gravar({agente: $('agente').value});
$('abrir-painel').onclick = async () => {
  const cfg = (await ler('config')) || {};
  chrome.tabs.create({url: cfg.servidor || 'http://localhost:5050'});
};
$('iniciar').onclick = async () => {
  await gravar({agente: $('agente').value});
  await mandar({tipo: 'iniciar'});
  status('Gravando. Faça o processo; senhas não são gravadas.');
  atualizar();
};
$('descartar').onclick = async () => {
  await mandar({tipo: 'descartar'});
  status('Gravação descartada.');
  atualizar();
};
$('enviar').onclick = async () => {
  $('enviar').disabled = true;
  status('Enviando para o agente...');
  const r = await mandar({tipo: 'enviar', agente: $('agente').value, observacao: $('observacao').value});
  $('enviar').disabled = false;
  if (r && r.ok) {
    $('observacao').value = '';
    status(`Enviado! ${r.passos} passos. Veja a resposta no painel.`);
  } else {
    status((r && r.erro) || 'Falha ao enviar.');
  }
  atualizar();
};

iniciar();
