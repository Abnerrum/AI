// content.js - so envia algo quando a gravacao estiver ligada no popup.
// Senhas, codigos e dados de cartao nunca saem da pagina: viram [oculto].
(() => {
  if (window.__awExtensao) return;
  window.__awExtensao = true;
  let gravando = false;
  chrome.storage.local.get('gravando', r => { gravando = r.gravando === true; });
  chrome.storage.onChanged.addListener((m, area) => {
    if (area === 'local' && m.gravando) gravando = m.gravando.newValue === true;
  });

  const SENSIVEL = /senha|password|passwd|pwd|cvv|cvc|cart[aã]o|card|token|otp|c[oó]digo|2fa|pin\b|secret|segredo/i;
  const limpa = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  function rotulo(e) {
    if (e.id) {
      try {
        const l = document.querySelector('label[for="' + CSS.escape(e.id) + '"]');
        if (l) return limpa(l.innerText);
      } catch (_) {}
    }
    const pai = e.closest('label');
    if (pai) return limpa(pai.innerText);
    const ref = e.getAttribute('aria-labelledby');
    if (ref) { const r = document.getElementById(ref.split(' ')[0]); if (r) return limpa(r.innerText); }
    return limpa(e.getAttribute('aria-label') || e.placeholder || e.title || e.name || '');
  }
  function sensivel(e) {
    const t = (e.getAttribute('type') || '').toLowerCase();
    const ac = (e.getAttribute('autocomplete') || '').toLowerCase();
    if (t === 'password' || ac.includes('password') || ac.startsWith('cc-') || ac === 'one-time-code') return true;
    return SENSIVEL.test([e.name, e.id, e.placeholder, e.getAttribute('aria-label'), rotulo(e)].join(' '));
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
    let texto = ['input', 'select', 'textarea'].includes(tag) ? rotulo(e)
      : limpa(e.innerText || e.getAttribute('aria-label') || e.title || e.value || e.alt || '');
    if (!texto && e.querySelector) {
      const img = e.querySelector('img[alt], svg[aria-label]');
      if (img) texto = limpa(img.getAttribute('alt') || img.getAttribute('aria-label'));
    }
    return {tag, tipo: e.getAttribute('type') || e.getAttribute('role') || '', texto, seletor: seletor(e)};
  }
  function enviar(dados) {
    if (!gravando) return;
    try {
      chrome.runtime.sendMessage({tipo: 'passo', passo: Object.assign({url: location.href, titulo: document.title}, dados)});
    } catch (_) { /* extensao recarregada */ }
  }
  const CLICAVEL = 'a, button, input[type=button], input[type=submit], input[type=checkbox], input[type=radio], [role=button], [role=link], [role=tab], [role=menuitem], [role=option], [onclick], summary, label, li, td';
  document.addEventListener('click', ev => {
    if (!gravando || !(ev.target instanceof Element)) return;
    const e = ev.target.closest(CLICAVEL) || ev.target;
    const d = descrever(e);
    if (e.matches('input[type=checkbox], input[type=radio]')) d.marcado = e.checked;
    enviar(Object.assign({acao: 'clique'}, d));
  }, true);
  document.addEventListener('change', ev => {
    const e = ev.target;
    if (!gravando || !(e instanceof Element) || !e.matches('input, select, textarea')) return;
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
    if (!gravando || ev.key !== 'Enter' || !(ev.target instanceof Element) || ev.target.tagName === 'TEXTAREA') return;
    enviar(Object.assign({acao: 'tecla', tecla: 'Enter'}, descrever(ev.target)));
  }, true);
})();
