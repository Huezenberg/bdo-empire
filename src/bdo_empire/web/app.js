'use strict';
const $ = (s, el = document) => el.querySelector(s);
const TELAS = ['personagem', 'jornada', 'workerman', 'guia'];
const SERVIDORES = {
  sa: 'América do Sul', na: 'América do Norte', eu: 'Europa', sea: 'Sudeste Asiático', kr: 'Coreia',
  jp: 'Japão', tw: 'Taiwan', th: 'Tailândia', mena: 'Oriente Médio e Turquia', ru: 'Rússia',
};

const nf = (n, casas = 0) => n.toLocaleString('pt-BR', { maximumFractionDigits: casas });
/** "8.000,5", "8000.5" and "8.000" as a person means them; NaN when it is no number. */
function ler(texto) {
  let t = texto.trim().replace(/\s/g, '');
  if (!t) return null;
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, '');
  return /^\d*\.?\d+$|^\d+\.$/.test(t) ? Number(t) : NaN;
}
/** Small DOM builder: el('p', {class: 'x'}, 'text', child). */
function el(nome, props = {}, ...filhos) {
  const e = document.createElement(nome);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === false) continue;
    if (k in e && typeof v !== 'string') e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...filhos.filter(f => f != null));
  return e;
}

async function api(nome, dados, tipo = 'application/json') {
  const r = await fetch('/api/' + nome, dados === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': tipo },
    body: tipo === 'application/json' ? JSON.stringify(dados) : dados,
  });
  const corpo = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(corpo.erro || 'o programa não respondeu como esperado'), corpo);
  return corpo;
}
function avisar(id, texto, erro = false) {
  const p = $(id);
  p.textContent = texto;
  p.classList.toggle('erro', erro);
}

/* ---------- Meu personagem ---------- */
let P, OP; // the profile and the options that came with it
const LIDO = {}; // fields whose text is not a number yet

function numero(caminho, rotulo, { dica, exemplo, valor, oculto } = {}) {
  const id = 'c-' + caminho.replace(/\./g, '-');
  const input = el('input', {
    id, 'data-campo': caminho, inputmode: 'decimal', placeholder: exemplo ? 'ex.: ' + exemplo : undefined,
    value: valor == null ? '' : nf(valor, 2), 'aria-describedby': id + '-falha' + (dica ? ` ${id}-dica` : ''),
    'aria-label': oculto ? rotulo : undefined,
  });
  const falha = el('p', { class: 'falha', id: id + '-falha', hidden: true });
  if (oculto) return [input, falha];
  return el('div', { class: 'campo' }, el('label', { for: id }, rotulo), input,
    dica ? el('p', { class: 'dica', id: id + '-dica' }, dica) : null, falha);
}
function opcoes(nome, rotulo, lista, atual, dica) {
  return el('div', { class: 'campo largo', role: 'radiogroup', 'aria-label': rotulo },
    el('span', { class: 'rotulo' }, rotulo),
    el('div', { class: 'opcoes' }, ...lista.map(([v, texto]) =>
      el('label', {}, el('input', { type: 'radio', name: nome, value: String(v), checked: v === atual }), el('span', {}, texto)))),
    dica ? el('p', { class: 'dica' }, dica) : null);
}
function marcar(nome, texto) {
  return el('label', { class: 'marcar' }, el('input', { type: 'checkbox', name: nome, checked: P[nome] }), texto);
}
function lista(props, itens, atual) {
  return el('select', props, ...itens.map(([v, t]) => el('option', { value: v, selected: v === (atual ?? '') }, t)));
}
function grupo(titulo, ...filhos) {
  return el('fieldset', {}, el('legend', {}, titulo), ...filhos);
}

function desenhar() {
  const vidas = OP.vidas.map(v => {
    const s = P.vidas[v.id], tempo = { culinaria: 'tempo_culinaria', alquimia: 'tempo_alquimia' }[v.id];
    return el('tr', {},
      el('th', { scope: 'row' }, v.nome),
      el('td', {}, lista({ 'data-grau': v.id, 'aria-label': `Grau de ${v.nome}` },
        [['', 'Escolher'], ...OP.graus.map(g => [g.id, g.nome])], s.grau)),
      el('td', {}, ...numero(`vidas.${v.id}.nivel`, `Nível de ${v.nome}`, { valor: s.nivel, oculto: true })),
      el('td', {}, ...(v.maestria ? numero(`vidas.${v.id}.maestria`, `Maestria de ${v.nome}`, { valor: s.maestria, oculto: true })
        : [el('span', { class: 'sem' }, 'Sem maestria')])),
      el('td', {}, ...(tempo ? numero(tempo, `Segundos por preparo de ${v.nome}`, { valor: P[tempo], exemplo: '1,2', oculto: true }) : [])));
  });
  $('#campos').replaceChildren(
    grupo('Conta', el('div', { class: 'campos' },
      numero('cp', 'Pontos de contribuição', { valor: P.cp, exemplo: '300', dica: 'O total que você já ganhou.' }),
      numero('energia', 'Energia', { valor: P.energia, exemplo: '400', dica: 'Fica guardada para as funções de coleta.' }),
      el('div', { class: 'campo' }, el('label', { for: 'servidor' }, 'Servidor'),
        lista({ id: 'servidor' }, OP.servidores.map(s => [s, SERVIDORES[s]]), P.servidor)))),
    grupo('Mercado', el('div', { class: 'campos' },
      el('div', { class: 'largo marcacoes' },
        marcar('pacote_valor', 'Tenho o Pacote de Valor'),
        marcar('anel_comerciante', 'Tenho o Anel do Comerciante')),
      opcoes('fama', 'Bônus da Fama Familiar', OP.famas.map(f => [f, nf(f, 1) + '%']), P.fama,
        'Aumenta com a fama: 0,5% a partir de 1.000, 1% a partir de 4.000 e 1,5% a partir de 7.000.'))),
    grupo('Peso', el('div', { class: 'campos' },
      numero('peso_total', 'Peso total (LT)', { valor: P.peso_total, exemplo: '2.500', dica: 'O limite que o jogo mostra, sem a fada.' }),
      numero('peso_usado', 'Peso utilizado (LT)', { valor: P.peso_usado, exemplo: '600', dica: 'O que você carrega sempre, como equipamentos.' }),
      opcoes('passos_leves', 'Passos Leves da fada', Array.from({ length: OP.fada.niveis + 1 }, (_, n) => [n, n ? `Nível ${n}` : 'Não tenho']), P.passos_leves))),
    grupo('Vidas', el('table', {},
      el('thead', {}, el('tr', {}, ...['Vida', 'Grau', 'Nível', 'Maestria', 'Segundos por preparo'].map(t => el('th', { scope: 'col' }, t)))),
      el('tbody', {}, ...vidas))));
  travarNiveis();
}
/** A level only makes sense with a grade chosen. */
function travarNiveis() {
  for (const s of document.querySelectorAll('[data-grau]')) {
    const n = document.getElementById(`c-vidas-${s.dataset.grau}-nivel`);
    n.disabled = !s.value;
    n.placeholder = s.value ? '1 a ' + OP.graus.find(g => g.id === s.value).max : '';
    if (!s.value) n.value = '';
    else if (!n.value) n.value = '1';
  }
}

function colher() {
  const novo = structuredClone(P);
  for (const k of Object.keys(LIDO)) delete LIDO[k];
  for (const i of document.querySelectorAll('[data-campo]')) {
    const v = ler(i.value), partes = i.dataset.campo.split('.');
    if (Number.isNaN(v)) LIDO[i.dataset.campo] = 'Digite um número.';
    const alvo = partes.slice(0, -1).reduce((o, k) => o[k], novo);
    alvo[partes.at(-1)] = Number.isNaN(v) ? null : v;
  }
  for (const s of document.querySelectorAll('[data-grau]')) novo.vidas[s.dataset.grau].grau = s.value || null;
  novo.servidor = $('#servidor').value;
  for (const k of ['pacote_valor', 'anel_comerciante']) novo[k] = $(`[name=${k}]`).checked;
  for (const k of ['fama', 'passos_leves']) novo[k] = Number($(`[name=${k}]:checked`).value);
  return novo;
}
function mostrarFalhas(erros) {
  for (const i of document.querySelectorAll('[data-campo]')) {
    const campo = i.dataset.campo, vida = campo.split('.').slice(0, 2).join('.');
    // the server refuses a life skill as a whole: point at the field out of range
    const texto = erros[campo] || (campo.startsWith('vidas.') && erros[vida] && foraDaFaixa(i) ? erros[vida] : '');
    const p = document.getElementById(i.id + '-falha');
    i.setAttribute('aria-invalid', String(!!texto));
    p.textContent = texto;
    p.hidden = !texto;
  }
}
function foraDaFaixa(i) {
  const [, vida, qual] = i.dataset.campo.split('.'), v = ler(i.value);
  if (v == null) return false;
  if (!Number.isInteger(v)) return true;
  if (qual === 'maestria') return v > 5000;
  const grau = OP.graus.find(g => g.id === $(`[data-grau=${vida}]`).value);
  return !!grau && (v < 1 || v > grau.max);
}

let espera, gravando = false, denovo = false;
async function gravar() {
  if (gravando) { denovo = true; return; }
  gravando = true;
  const dados = colher();
  try {
    if (Object.keys(LIDO).length) throw { erros: { ...LIDO } };
    P = (await api('personagem', dados)).personagem;
    mostrarFalhas({});
    avisar('#salvo', 'Salvo');
  } catch (e) {
    if (e.erros) {
      mostrarFalhas(e.erros);
      avisar('#salvo', 'Corrija os campos marcados para salvar.', true);
    } else avisar('#salvo', 'Não consegui salvar. Confira se o BDO Empire está aberto.', true);
  }
  gravando = false;
  if (denovo) { denovo = false; gravar(); }
}

function linha(rotulo, valor, classe = '') {
  return el('div', { class: classe }, el('dt', {}, rotulo), el('dd', { class: classe === 'total' ? '' : classe }, valor));
}
function contas() {
  const d = colher(), imp = OP.imposto, preco = ler($('#venda').value);
  if (preco) {
    const parte = f => Math.round(preco * imp.base * f);
    const recebe = Math.round(preco * imp.base * (1 + (d.pacote_valor ? imp.pacote : 0) + (d.anel_comerciante ? imp.anel : 0) + d.fama / 100));
    const linhas = [linha('Valor bruto', nf(preco)), linha('Imposto de 35%', '−' + nf(preco - parte(1)), 'perda')];
    if (d.pacote_valor) linhas.push(linha('Pacote de Valor', '+' + nf(parte(imp.pacote)), 'ganho'));
    if (d.anel_comerciante) linhas.push(linha('Anel do Comerciante', '+' + nf(parte(imp.anel)), 'ganho'));
    if (d.fama) linhas.push(linha('Fama Familiar', '+' + nf(parte(d.fama / 100)), 'ganho'));
    linhas.push(linha(`Você recebe ${nf(recebe / preco * 100, 3)}%`, nf(recebe), 'total'));
    $('#conta-venda').replaceChildren(...linhas);
  } else $('#conta-venda').replaceChildren(el('p', { class: 'vazio' }, 'Digite um preço para ver a conta.'));

  if (d.peso_total) {
    const limite = d.peso_total * (1 + OP.fada.passo * d.passos_leves), livre = limite - (d.peso_usado || 0);
    $('#conta-peso').replaceChildren(
      linha('Peso total', nf(d.peso_total, 2) + ' LT'),
      ...(d.passos_leves ? [linha('Passos Leves', '+' + nf(limite - d.peso_total, 2) + ' LT', 'ganho')] : []),
      ...(d.peso_usado ? [linha('Peso utilizado', '−' + nf(d.peso_usado, 2) + ' LT', 'perda')] : []),
      linha('Livre', nf(livre, 2) + ' LT', 'total'));
  } else $('#conta-peso').replaceChildren(el('p', { class: 'vazio' }, 'Informe o peso total para ver quanto sobra.'));
}

async function abrirPersonagem() {
  if (P) return;
  const r = await api('personagem');
  P = r.personagem; OP = r.opcoes;
  desenhar();
  contas();
  const mudou = () => { travarNiveis(); contas(); clearTimeout(espera); espera = setTimeout(gravar, 500); };
  $('#campos').addEventListener('input', mudou);
  $('#campos').addEventListener('submit', e => e.preventDefault());
  $('#venda').addEventListener('input', contas);
  $('#venda').addEventListener('change', e => { const v = ler(e.target.value); if (v) e.target.value = nf(v); });
}
// a change typed just before closing is still sent
addEventListener('pagehide', () => {
  if (!P) return;
  const dados = colher();
  if (!Object.keys(LIDO).length && JSON.stringify(dados) !== JSON.stringify(P)) {
    fetch('/api/personagem', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) });
  }
});

/* ---------- Jornada ---------- */
async function abrirJornada() {
  const { jornada: j, jornada_aberta: aberta } = await api('estado');
  $('#jornada-texto').textContent = j
    ? `Você parou em ${j.nome}, etapa ${j.etapa + 1} de 7${j.salvo_em ? `, em ${j.salvo_em}` : ''}.`
    : 'Escolha o que quer produzir, e o Blight monta o império com os seus pontos de contribuição.';
  $('#abrir-jornada').textContent = aberta ? 'Jornada aberta' : j ? 'Continuar a jornada' : 'Começar a jornada';
  $('#abrir-jornada').disabled = aberta;
  avisar('#jornada-aviso', aberta ? 'O Blight está na outra janela. O resultado aparece aqui, no Workerman.' : '');
}
async function iniciarJornada() {
  $('#abrir-jornada').disabled = true;
  avisar('#jornada-aviso', 'Abrindo a janela do Blight...');
  try {
    await gravarPendente();
    await api('jornada', {});
    await abrirJornada();
  } catch (e) {
    $('#abrir-jornada').disabled = false;
    avisar('#jornada-aviso', `Não consegui abrir a jornada: ${e.message}`, true);
  }
}
/** The journey reads the profile when it opens, so what was just typed goes first. */
async function gravarPendente() {
  if (!P) return;
  clearTimeout(espera);
  await gravar();
}

/* ---------- Workerman and guide, each in a frame that stays loaded ---------- */
function quadro(tela, url, titulo) {
  let f = $(`#tela-${tela} iframe`);
  if (!f) {
    f = el('iframe', { title: titulo });
    $(`#tela-${tela}`).append(f);
  }
  if (url) f.src = url;
  return f;
}
async function abrirWorkerman(importar) {
  const primeiro = !$('#tela-workerman iframe');
  if (importar) quadro('workerman', '/workerman/?import=imports/optimized_empire.json&t=' + Date.now(), 'Workerman');
  else if (primeiro) quadro('workerman', '/workerman/', 'Workerman');
  const { imperio } = await api('estado');
  $('#barra-workerman').hidden = !imperio;
  $('#imperio-texto').textContent = importar ? 'Seu império está carregado.' : `Seu último império foi calculado em ${imperio}.`;
}
function carregarImperio() {
  if (confirm('Carregar o último império calculado? Ele substitui o que está agora no Workerman.')) abrirWorkerman(true);
}
async function abrirGuia() {
  const { guia } = await api('estado');
  $('#sem-guia').hidden = guia;
  $('#barra-guia').hidden = !guia;
  if (guia && !$('#tela-guia iframe')) quadro('guia', '/guia/', 'Guia de missões');
}
async function instalarGuia(arquivo) {
  avisar('#guia-aviso', '');
  try {
    await api('guia', await arquivo.arrayBuffer(), 'text/html');
    $('#tela-guia iframe')?.remove();
    await abrirGuia();
  } catch (e) {
    avisar('#guia-aviso', `Não consegui usar esse arquivo: ${e.message}.`, true);
  }
}

/* ---------- menu ---------- */
const ABRIR = { personagem: abrirPersonagem, jornada: abrirJornada, workerman: abrirWorkerman, guia: abrirGuia };
let atual;
async function mostrar(tela, importar = false) {
  if (!TELAS.includes(tela)) tela = 'personagem';
  atual = tela;
  localStorage.setItem('bdo-tela', tela);
  if (location.hash !== '#' + tela) history.replaceState(null, '', '#' + tela);
  for (const t of TELAS) $(`#tela-${t}`).hidden = t !== tela;
  for (const a of document.querySelectorAll('.menu a')) {
    if (a.hash === '#' + tela) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  try { await ABRIR[tela](importar); } catch (e) { console.error(e); if (tela === 'personagem') avisar('#salvo', 'Não consegui carregar seus dados. Feche e abra o BDO Empire.', true); }
}
function recolher(fechado) {
  document.body.classList.toggle('fechado', fechado);
  $('#recolher').setAttribute('aria-expanded', String(!fechado));
  localStorage.setItem('bdo-menu', fechado ? 'fechado' : 'aberto');
}
window.BDO = { mostrar };

addEventListener('hashchange', () => mostrar(location.hash.slice(1)));
addEventListener('focus', () => { if (atual === 'jornada') abrirJornada().catch(() => {}); });
$('#recolher').addEventListener('click', () => recolher(!document.body.classList.contains('fechado')));
$('#abrir-jornada').addEventListener('click', iniciarJornada);
$('#carregar-imperio').addEventListener('click', carregarImperio);
for (const b of document.querySelectorAll('.escolher-guia')) b.addEventListener('click', () => $('#arquivo-guia').click());
$('#arquivo-guia').addEventListener('change', e => { if (e.target.files[0]) instalarGuia(e.target.files[0]); e.target.value = ''; });
recolher(localStorage.getItem('bdo-menu') === 'fechado');
mostrar(location.hash.slice(1) || localStorage.getItem('bdo-tela') || 'personagem');
