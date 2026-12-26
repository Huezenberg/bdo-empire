'use strict';
const $ = (s, el = document) => el.querySelector(s);
const TELAS = ['inicio', 'personagem', 'jornada', 'cercas', 'workerman', 'guia', 'lucro', 'compras', 'culinaria'];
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

async function api(nome, dados, tipo = 'application/json', extra = {}) {
  const r = await fetch('/api/' + nome, dados === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': tipo, ...extra },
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

function numero(caminho, rotulo, { dica, exemplo, valor, oculto, vazio } = {}) {
  const id = 'c-' + caminho.replace(/\./g, '-');
  const input = el('input', {
    id, 'data-campo': caminho, inputmode: 'decimal', placeholder: exemplo ? 'ex.: ' + exemplo : vazio,
    value: valor == null ? '' : nf(valor, 2), 'aria-describedby': id + '-falha' + (dica ? ` ${id}-dica` : ''),
    'aria-label': oculto ? rotulo : undefined,
  });
  const falha = el('p', { class: 'falha', id: id + '-falha', hidden: true });
  if (oculto) return [input, falha];
  const deve = OP.obrigatorios.includes(caminho);
  if (deve) input.setAttribute('aria-required', 'true');
  return el('div', { class: 'campo' }, el('label', { for: id }, rotulo, deve ? marca() : null), input,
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
const marca = () => el('span', { class: 'obrigatorio', title: 'Obrigatório' }, ' *');
function grupo(titulo, ...filhos) {
  return el('fieldset', {}, el('legend', {}, titulo), ...filhos);
}

function desenhar() {
  const vidas = OP.vidas.map(v => {
    const s = P.vidas[v.id], tempo = { culinaria: 'tempo_culinaria', alquimia: 'tempo_alquimia' }[v.id];
    return el('tr', {},
      el('th', { scope: 'row' }, v.nome, OP.obrigatorios.includes('vidas.' + v.id) ? marca() : null),
      el('td', {}, lista({ 'data-grau': v.id, 'aria-label': `Grau de ${v.nome}`, 'aria-required': String(OP.obrigatorios.includes('vidas.' + v.id)) },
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
        marcar('pacote_valor', 'Tenho o Pacote Econômico'),
        marcar('anel_comerciante', 'Tenho o Anel de Comerciante Rico')),
      opcoes('fama', 'Bônus da Fama Familiar', OP.famas.map(f => [f, nf(f, 1) + '%']), P.fama,
        'Aumenta com a fama: 0,5% a partir de 1.000, 1% a partir de 4.000 e 1,5% a partir de 7.000.'))),
    grupo('Peso', el('div', { class: 'campos' },
      numero('peso_total', 'Peso total (LT)', { valor: P.peso_total, exemplo: '2.500', dica: 'O limite que o jogo mostra, sem a fada.' }),
      numero('peso_usado', 'Peso utilizado (LT)', { valor: P.peso_usado, exemplo: '600', dica: 'O que você carrega sempre, como equipamentos.' }),
      opcoes('passos_leves', 'Passos Leves da fada', Array.from({ length: OP.fada.niveis + 1 }, (_, n) => [n, n ? `Nível ${n}` : 'Não tenho']), P.passos_leves))),
    grupo('Vidas', el('table', {},
      el('thead', {}, el('tr', {}, ...['Vida', 'Grau', 'Nível', 'Maestria', 'Segundos por preparo'].map(t => el('th', { scope: 'col' }, t)))),
      el('tbody', {}, ...vidas))),
    alojamentos(), espacos());
  travarNiveis();
  travarEspacos();
}
/** Beds bought for each town: they cost no CP, so the empire has to know about them. */
const COMPRAS = { alojamentos: 'Pérolas', alojamentos_milhagem: 'Milhagem', alojamentos_legacy: 'Legacy' };
const FONTES = {
  sa: 'https://x.com/BDO_SA_BR/status/1918771344956662180',
  2025: 'https://www.inven.co.kr/board/black/4123/16057',
  2026: 'https://www.inven.co.kr/board/black/4123/16907',
};
const fonte = (qual, texto) => el('a', { href: FONTES[qual], target: '_blank', rel: 'noopener' }, texto);
const cidades = () => OP.alojamentos.flatMap(r => r.cidades);
function alojamentos() {
  const g = grupo('Alojamentos comprados',
    el('p', { class: 'dica' }, 'Vagas extras para trabalhadores. Não gastam CP, então mudam o melhor império. Não conte a vaga grátis da cidade nem as das casas.'),
    el('div', { class: 'acoes folga' },
      encher('Tenho todas de pérola', c => ({ alojamentos: c.perolas })),
      encher('Limpar tudo', () => ({ alojamentos: '', alojamentos_milhagem: '', alojamentos_legacy: '' })),
      passarParaLegacy()),
    el('p', { class: 'dica' }, '“Tenho todas de pérola” põe 5 em cada cidade, o limite da loja por família. Se você tem outro número, digite.'),
    legacy(),
    el('dl', { class: 'soma-vagas', role: 'status' },
      ...[...Object.entries(COMPRAS), ['total', 'Total']].map(([k, t]) => el('div', {}, el('dt', {}, t), el('dd', { 'data-soma': k })))),
    el('div', { class: 'regioes' }, ...OP.alojamentos.map(r => el('table', { class: 'vagas' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, r.regiao), ...[...Object.values(COMPRAS), 'Total'].map(t => el('th', { scope: 'col' }, t)))),
      el('tbody', {}, ...r.cidades.map(c => el('tr', {},
        el('th', { scope: 'row' }, c.nome),
        ...Object.entries(COMPRAS).map(([k, t]) => el('td', {}, ...numero(`${k}.${c.id}`, `${c.nome}, ${t}`, { valor: P[k][c.id], vazio: '0', oculto: true }))),
        el('td', { 'data-soma-cidade': c.id }))))))));
  g.id = 'alojamentos';
  return g;
}
/** Warehouse slots bought with pearls. They cost no CP either. */
function espacos() {
  const g = grupo('Espaços de armazém comprados',
    el('p', { class: 'dica' }, 'Se o armazém já está no máximo, marque “Já tem os 192 espaços” e não precisa contar nada. Nos outros, digite só os espaços comprados com pérolas, sem os iniciais, os das casas nem os do Pacote Econômico. O Porto Interior de Ancado só recebe itens quando o império tem trabalhadores lá.'),
    el('div', { class: 'acoes folga' }, completar('Todos já têm 192', true), completar('Desmarcar todos', false)),
    el('div', { class: 'regioes' }, ...OP.armazens.map(r => el('table', { class: 'vagas espacos' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, r.regiao), el('th', { scope: 'col' }, 'Já tem os 192'), el('th', { scope: 'col' }, 'Comprados'))),
      el('tbody', {}, ...r.cidades.map(c => el('tr', {}, el('th', { scope: 'row' }, c.nome),
        el('td', {}, el('input', { type: 'checkbox', 'data-completo': c.id, checked: P.armazens_max.includes(c.id), 'aria-label': `${c.nome} já tem os 192 espaços` })),
        el('td', {}, ...numero(`armazens.${c.id}`, `${c.nome}, espaços de armazém`, { valor: P.armazens[c.id], vazio: '0', oculto: true })))))))));
  g.id = 'espacos';
  return g;
}
function completar(texto, sim) {
  const b = el('button', { type: 'button' }, texto);
  b.addEventListener('click', () => {
    for (const c of document.querySelectorAll('[data-completo]')) c.checked = sim;
    $('#espacos input').dispatchEvent(new Event('input', { bubbles: true }));
  });
  return b;
}
/** A complete warehouse has nothing to count. */
function travarEspacos() {
  for (const c of document.querySelectorAll('[data-completo]')) {
    const i = $(`[data-campo="armazens.${c.dataset.completo}"]`);
    i.disabled = c.checked;
    i.placeholder = c.checked ? '192' : '0';
    if (c.checked) i.value = '';
  }
}
/** What the Legacy column is for, and what is known about the yearly change of the shop. */
function legacy() {
  return el('details', { class: 'explica' }, el('summary', {}, 'O que é Legacy e o que muda em 31/12'),
    el('p', {}, el('strong', {}, 'Milhagem'), ' é o que você comprou na loja da temporada atual, de 2026. ', el('strong', {}, 'Legacy'), ' é o que comprou com milhagem em temporadas que já fecharam. As vagas compradas continuam suas, e a soma é a mesma nas duas colunas.'),
    el('p', {}, el('strong', {}, 'Virada de 31/12/2025: '), 'a primeira temporada foi de 30/04/2025 a 31/12/2025, e a milhagem não usada foi zerada (', fonte('sa', 'aviso do BDO SA'), ', ', fonte(2025, 'nota coreana de 2025'), '). Na loja de 2026, a caixa que escolhe um alojamento passou de 1 para 2 por família. O alojamento avulso de cada cidade continuou em 1, e quem comprou antes da reformulação da loja não compra de novo (', fonte(2026, 'nota coreana de 2026'), ').'),
    el('p', {}, el('strong', {}, 'Virada de 31/12/2026: '), 'a nota de 2026 diz que a milhagem zera todo ano. Ainda não há anúncio dos limites de 2027. Depois da virada, clique em “Passar milhagem para Legacy” e use a coluna Milhagem só para o que comprar em 2027.'));
}
/** After the shop's yearly change: what was this season's becomes Legacy. */
function passarParaLegacy() {
  const b = el('button', { type: 'button' }, 'Passar milhagem para Legacy');
  b.addEventListener('click', () => {
    for (const c of cidades()) {
      const [de, para] = ['milhagem', 'legacy'].map(k => $(`[data-campo="alojamentos_${k}.${c.id}"]`)), n = ler(de.value), ja = ler(para.value);
      if (!n || Number.isNaN(ja)) continue; // blank, zero or not a number: stays where it is
      para.value = nf(n + (ja || 0));
      de.value = '';
    }
    $('#alojamentos input').dispatchEvent(new Event('input', { bubbles: true }));
  });
  return b;
}
function encher(texto, quantas) {
  const b = el('button', { type: 'button' }, texto);
  b.addEventListener('click', () => {
    for (const c of cidades()) for (const [k, n] of Object.entries(quantas(c))) $(`[data-campo="${k}.${c.id}"]`).value = n;
    $('#alojamentos input').dispatchEvent(new Event('input', { bubbles: true }));
  });
  return b;
}
function somarVagas(d) {
  const somas = Object.fromEntries(Object.keys(COMPRAS).map(k => [k, vagas(d[k])]));
  somas.total = vagas(somas);
  for (const e of document.querySelectorAll('[data-soma]')) e.textContent = nf(somas[e.dataset.soma]);
  for (const e of document.querySelectorAll('[data-soma-cidade]')) {
    const n = vagas(Object.keys(COMPRAS).map(k => d[k][e.dataset.somaCidade]));
    e.textContent = nf(n);
    e.classList.toggle('tem', n > 0);
  }
}
const vagas = a => Object.values(a || {}).reduce((s, n) => s + (Number.isInteger(n) ? n : 0), 0);
const dizerVagas = n => `${nf(n)} ${n === 1 ? 'vaga' : 'vagas'}`;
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
  for (const c of [...Object.keys(COMPRAS), 'armazens']) for (const [k, n] of Object.entries(novo[c])) if (!n) delete novo[c][k]; // as it is saved
  for (const s of document.querySelectorAll('[data-grau]')) novo.vidas[s.dataset.grau].grau = s.value || null;
  novo.armazens_max = [...document.querySelectorAll('[data-completo]:checked')].map(c => c.dataset.completo);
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
  const d = colher();
  somarVagas(d);
  if (d.peso_total) {
    const limite = d.peso_total * (1 + OP.fada.passo * d.passos_leves), livre = limite - (d.peso_usado || 0);
    $('#conta-peso').replaceChildren(
      linha('Peso total', nf(d.peso_total, 2) + ' LT'),
      ...(d.passos_leves ? [linha('Passos Leves', '+' + nf(limite - d.peso_total, 2) + ' LT', 'ganho')] : []),
      ...(d.peso_usado ? [linha('Peso utilizado', '−' + nf(d.peso_usado, 2) + ' LT', 'perda')] : []),
      linha('Livre', nf(livre, 2) + ' LT', 'total'));
  } else $('#conta-peso').replaceChildren(el('p', { class: 'vazio' }, 'Informe o peso total para ver quanto sobra.'));
}

let carregando;
function carregarPerfil() {
  carregando ??= api('personagem').then(r => { P = r.personagem; OP = r.opcoes; }, e => { carregando = null; throw e; });
  return carregando;
}
async function abrirPersonagem() {
  if ($('#campos').children.length) return;
  await carregarPerfil();
  desenhar();
  contas();
  conferir();
  $('#seguir').hidden = false;
  const mudou = e => { e.target.classList.remove('falta'); travarNiveis(); travarEspacos(); contas(); conferir(); clearTimeout(espera); espera = setTimeout(gravar, 500); };
  $('#campos').addEventListener('input', mudou);
  $('#campos').addEventListener('submit', e => e.preventDefault());
}
// a change typed just before closing is still sent
addEventListener('pagehide', () => {
  if (!$('#campos').children.length) return;
  const dados = colher();
  if (!Object.keys(LIDO).length && JSON.stringify(dados) !== JSON.stringify(P)) {
    fetch('/api/personagem', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) });
  }
});

/* the end of the page: what is still missing, and on to the next step */
const NOMES = { cp: 'Pontos de contribuição', peso_total: 'Peso total', peso_usado: 'Peso utilizado' };
function campoDe(caminho) {
  return caminho.startsWith('vidas.') ? $(`[data-grau=${caminho.slice(6)}]`) : $(`[data-campo=${caminho}]`);
}
function faltando() {
  return OP.obrigatorios.filter(c => {
    const campo = campoDe(c);
    return c.startsWith('vidas.') ? !campo.value : ler(campo.value) == null || Number.isNaN(ler(campo.value));
  });
}
function conferir() {
  const faltam = faltando();
  $('#conferencia').replaceChildren(...(faltam.length ? [
    el('p', {}, `${faltam.length === 1 ? 'Falta 1 campo obrigatório' : `Faltam ${faltam.length} campos obrigatórios`}:`),
    el('ul', {}, ...faltam.map(c => {
      const b = el('button', { type: 'button', class: 'ligacao' }, NOMES[c] || 'Grau de ' + OP.vidas.find(v => 'vidas.' + v.id === c).nome);
      b.addEventListener('click', () => campoDe(c).focus());
      return el('li', {}, b);
    }))] : [el('p', { class: 'ganho' }, 'Tudo o que é obrigatório está preenchido.')]));
  if (!faltam.length) for (const c of OP.obrigatorios) campoDe(c).classList.remove('falta');
  return faltam;
}
async function seguir() {
  const faltam = conferir();
  for (const c of OP.obrigatorios) campoDe(c).classList.toggle('falta', faltam.includes(c));
  if (faltam.length) { campoDe(faltam[0]).focus(); return; }
  await gravarPendente();
  if ($('#campos [aria-invalid=true]')) { $('#campos [aria-invalid=true]').focus(); return; }
  mostrar('jornada');
}

/* ---------- Lucro líquido ---------- */
function contaVenda() {
  const imp = OP.imposto, preco = ler($('#venda').value), n = ler($('#quantidade').value), custo = ler($('#custo').value);
  const errado = [[preco, '#venda'], [n, '#quantidade'], [custo ?? 0, '#custo']].filter(([v]) => Number.isNaN(v) || v < 0);
  for (const id of ['#venda', '#quantidade', '#custo']) $(id).setAttribute('aria-invalid', String(errado.some(e => e[1] === id)));
  if (errado.length || !preco || !n) {
    $('#conta-venda').replaceChildren(el('p', { class: 'vazio' }, errado.length ? 'Use só números nos campos marcados.' : 'Digite preço e quantidade para ver a conta.'));
    return;
  }
  const bruto = preco * n, parte = f => Math.round(bruto * imp.base * f);
  const recebe = Math.round(bruto * imp.base * (1 + (P.pacote_valor ? imp.pacote : 0) + (P.anel_comerciante ? imp.anel : 0) + P.fama / 100));
  const linhas = [linha('Valor bruto', nf(bruto)), linha('Imposto de 35%', '−' + nf(bruto - parte(1)), 'perda')];
  if (P.pacote_valor) linhas.push(linha('Pacote Econômico', '+' + nf(parte(imp.pacote)), 'ganho'));
  if (P.anel_comerciante) linhas.push(linha('Anel de Comerciante Rico', '+' + nf(parte(imp.anel)), 'ganho'));
  if (P.fama) linhas.push(linha('Fama Familiar', '+' + nf(parte(P.fama / 100)), 'ganho'));
  linhas.push(linha(`Você recebe ${nf(recebe / bruto * 100, 3)}%`, nf(recebe), 'total'));
  if (custo) {
    const gasto = Math.round(custo * n), sobra = recebe - gasto;
    linhas.push(linha('Custo', '−' + nf(gasto), 'perda'), linha(sobra < 0 ? 'Prejuízo' : 'Lucro', nf(sobra), sobra < 0 ? 'total negativo' : 'total'));
  }
  $('#conta-venda').replaceChildren(...linhas);
}
async function abrirLucro() {
  await carregarPerfil();
  const tem = [P.pacote_valor && 'Pacote Econômico', P.anel_comerciante && 'Anel de Comerciante Rico', P.fama && `Fama Familiar de ${nf(P.fama, 1)}%`].filter(Boolean);
  $('#bonus-venda').textContent = tem.length ? `Usando os seus bônus: ${tem.join(', ')}.` : 'Você não marcou nenhum bônus de imposto.';
  contaVenda();
}

/* ---------- Jornadas ---------- */
/** Ask for a name, or only for a confirmation. `fazer` runs on OK; its error stays on screen. */
function perguntar({ titulo, texto = '', nome, sim, nao = 'Cancelar', fazer }) {
  const d = $('#pergunta'), campo = $('#pergunta-nome');
  if (d.open) d.close();
  $('#pergunta-nao').textContent = nao;
  $('#pergunta-titulo').textContent = titulo;
  $('#pergunta-texto').textContent = texto;
  $('#pergunta-campo').hidden = nome === undefined;
  $('#pergunta-falha').textContent = '';
  $('#pergunta-sim').textContent = sim;
  campo.value = nome ?? '';
  $('form', d).onsubmit = async e => {
    e.preventDefault();
    $('#pergunta-sim').disabled = true;
    try { await fazer(campo.value); d.close(); } catch (erro) { $('#pergunta-falha').textContent = frase(erro); }
    $('#pergunta-sim').disabled = false;
  };
  d.showModal();
  if (nome !== undefined) campo.select();
}
const frase = e => e.message.charAt(0).toUpperCase() + e.message.slice(1) + '.';

function cartao(j, calculando) {
  const ocupada = calculando === j.nome;
  const parou = ocupada ? 'Calculando o império agora.'
    : j.parou ? `Parou em ${j.parou.nome}${j.parou.salvo_em ? `, em ${j.parou.salvo_em}` : ''}.` : 'Ainda não começou.';
  const botao = (texto, fazer, props = {}) => {
    const b = el('button', { type: 'button', 'aria-label': `${texto}: ${j.nome}`, ...props }, texto);
    b.addEventListener('click', fazer);
    return b;
  };
  return el('li', { class: 'placa jornada' },
    el('div', {},
      el('h2', {}, j.nome),
      el('p', {}, parou),
      j.imperio ? el('p', {}, `Império calculado em ${j.imperio}.`) : null),
    el('div', { class: 'acoes' },
      botao(j.parou ? 'Continuar' : 'Começar', () => iniciarJornada(j.nome), { class: 'cheio' }),
      j.imperio ? botao('Ver no Workerman', () => carregarImperio(j.nome)) : null,
      el('a', { class: 'botao', href: '/api/jornada-exportar?nome=' + encodeURIComponent(j.nome), download: j.nome + '.zip', 'aria-label': `Exportar: ${j.nome}` }, 'Exportar'),
      botao('Renomear', () => perguntar({
        titulo: 'Renomear jornada', nome: j.nome, sim: 'Renomear',
        fazer: async novo => { await salvando; await api('jornada-renomear', { nome: j.nome, novo }); await listarJornadas(); },
      }), { disabled: ocupada }),
      botao('Excluir', () => perguntar({
        titulo: `Excluir ${j.nome}?`, texto: 'Ela sai da lista e vai para a pasta jornadas-excluidas, dentro da pasta do progresso.', sim: 'Excluir',
        fazer: async () => { await salvando; await api('jornada-excluir', { nome: j.nome }); await listarJornadas(); },
      }), { disabled: ocupada })));
}
async function listarJornadas() {
  const { jornadas, calculando } = await api('estado');
  $('#jornadas').replaceChildren(...jornadas.map(j => cartao(j, calculando)));
  $('#sem-jornada').hidden = jornadas.length > 0;
  $('#acoes-jornada').hidden = !jornadas.length;
}
/** The screen always opens on the list: the player picks a journey to go on with, or a new one. */
async function abrirJornada(nome) {
  if (nome) return iniciarJornada(nome);
  avisar('#jornada-aviso', '');
  sairDaJornada();
  await salvando;
  await listarJornadas();
}
async function novaJornada() {
  const { jornadas } = await api('estado'), usados = jornadas.map(j => j.nome.toLowerCase());
  let nome = 'Minha jornada';
  for (let n = 2; usados.includes(nome.toLowerCase()); n++) nome = `Minha jornada ${n}`;
  perguntar({
    titulo: 'Nova jornada', texto: 'As outras jornadas continuam guardadas.', nome, sim: 'Criar',
    fazer: async escolhido => {
      const criada = (await api('jornada-criar', { nome: escolhido })).nome;
      await iniciarJornada(criada);
    },
  });
}
async function iniciarJornada(nome) {
  avisar('#jornada-aviso', '');
  try {
    await gravarPendente();
    await entrarNaJornada(nome);
  } catch (e) {
    await listarJornadas().catch(() => {});
    avisar('#jornada-aviso', `Não consegui abrir a jornada: ${e.message}.`, true);
  }
}
async function importarJornada(arquivo) {
  try {
    const { nome } = await api('jornada-importar', await arquivo.arrayBuffer(), 'application/zip', { 'X-Nome': encodeURIComponent(arquivo.name) });
    await listarJornadas();
    avisar('#jornada-aviso', `Jornada importada: ${nome}.`);
  } catch (e) {
    avisar('#jornada-aviso', `Não consegui importar: ${e.message}.`, true);
  }
}
/** The journey reads the profile when it opens, so what was just typed goes first. */
async function gravarPendente() {
  if (!$('#campos').children.length) return;
  clearTimeout(espera);
  await gravar();
}

/* ---------- Workerman and guide, each in a frame that stays loaded ---------- */
function quadro(tela, url, titulo) {
  let f = $(`#tela-${tela} iframe`);
  if (!f) {
    f = el('iframe', { title: titulo });
    f.addEventListener('load', () => escolherAqui(f.contentWindow));
    $(`#tela-${tela}`).append(f);
  }
  if (url) f.src = url;
  return f;
}
async function abrirWorkerman(jornada) {
  const primeiro = !$('#tela-workerman iframe');
  if (jornada) {
    const arquivo = `imports/${encodeURIComponent(jornada)}/optimized_empire.json`;
    quadro('workerman', `/workerman/?import=${encodeURIComponent(arquivo)}&t=${Date.now()}`, 'Workerman');
    $('#imperio-texto').textContent = `Carregado: ${jornada}.`;
  } else if (primeiro) quadro('workerman', '/workerman/', 'Workerman');
  const prontos = (await api('estado')).jornadas.filter(j => j.imperio), s = $('#qual-imperio');
  const escolhido = jornada || s.value;
  s.replaceChildren(...prontos.map(j => el('option', { value: j.nome, selected: j.nome === escolhido }, `${j.nome}, ${j.imperio}`)));
  $('#barra-workerman').hidden = !prontos.length;
}
function carregarImperio(jornada) {
  perguntar({
    titulo: 'Carregar este império?', texto: `O império de ${jornada} substitui o que está agora no Workerman.`, sim: 'Carregar',
    fazer: () => mostrar('workerman', jornada),
  });
}
const enderecoGuia = nome => nome ? `/guia/${encodeURIComponent(nome)}/` : '/guia/';
async function abrirGuia(qual) {
  const { guia, jornadas } = await api('estado'), s = $('#qual-guia');
  const lista = [...(guia ? [['', 'O meu arquivo']] : []), ...jornadas.filter(j => j.guia).map(j => [j.nome, j.nome])];
  $('#sem-guia').hidden = lista.length > 0;
  $('#barra-guia').hidden = !lista.length;
  if (!lista.length) { $('#tela-guia iframe')?.remove(); return; }
  const nomes = lista.map(l => l[0]), lembrado = localStorage.getItem('bdo-guia');
  const nome = [qual, $('#tela-guia iframe') && s.value, lembrado].find(n => typeof n === 'string' && nomes.includes(n)) ?? nomes[0];
  s.replaceChildren(...lista.map(([v, t]) => el('option', { value: v, selected: v === nome }, t)));
  localStorage.setItem('bdo-guia', nome);
  const url = enderecoGuia(nome), f = $('#tela-guia iframe');
  if (!f || qual != null || !f.src.endsWith(url)) quadro('guia', url, 'Guia de missões');
}
async function instalarGuia(arquivo) {
  avisar('#guia-aviso', '');
  try {
    await api('guia', await arquivo.arrayBuffer(), 'text/html');
    await abrirGuia('');
  } catch (e) {
    avisar('#guia-aviso', `Não consegui usar esse arquivo: ${e.message}.`, true);
  }
}
/** Which journey the guide comes from, when it wasn't said. */
async function escolherParaGuia() {
  const prontas = (await api('estado')).jornadas.filter(j => j.imperio), d = $('#escolha');
  $('#escolha-titulo').textContent = 'Criar o guia de qual jornada?';
  $('#escolha-texto').textContent = prontas.length ? '' : 'Nenhuma jornada tem um império calculado ainda. Calcule um em Jornadas.';
  $('#escolha-lista').replaceChildren(...prontas.map(j => el('li', {}, acao(j.nome, () => { d.close(); criarGuia(j.nome); }, { class: 'botao' }))));
  d.showModal();
}
function criarGuia(nome) {
  perguntar({
    titulo: `Criar o guia de ${nome}?`, texto: 'O império desta jornada substitui o que está agora no Workerman, porque é ele que escolhe as casas e os caminhos. As missões que você já marcou neste guia continuam marcadas.', sim: 'Criar guia',
    fazer: async () => {
      $('#pergunta-texto').textContent = 'Montando o império no Workerman e lendo casas, caminhos e trabalhadores. Leva até 2 minutos.';
      await abrirWorkerman(nome);
      await api('guia-criar', { nome, dados: await lerWorkerman() });
      await mostrar('guia', nome);
    },
  });
}
const dorme = ms => new Promise(r => setTimeout(r, ms));
/** Everything the guide needs, read from the open Workerman once it has finished its routes. */
async function lerWorkerman() {
  const f = $('#tela-workerman iframe'), limite = Date.now() + 150000;
  const lojas = () => {
    const pinia = f.contentDocument?.querySelector('#app')?.__vue_app__?.config.globalProperties.$pinia;
    return pinia && ['game', 'user', 'routing', 'market'].every(n => pinia._s.get(n)) ? Object.fromEntries(['game', 'user', 'routing', 'market'].map(n => [n, pinia._s.get(n)])) : null;
  };
  await new Promise(r => { f.addEventListener('load', r, { once: true }); setTimeout(r, 30000); });
  while (!lojas()?.game.ready) {
    if (Date.now() > limite) throw new Error('o Workerman demorou demais para responder, tente de novo');
    await dorme(500);
  }
  // prices only order the missions of each town: without them the guide is still right
  await dorme(3000);
  while (!lojas().market.ready && lojas().market.apiFetching && Date.now() < limite) await dorme(500);
  await dorme(2000);
  const { game: g, user: u, routing: r } = lojas(), rota = r.routing, nodes = {}, towns = {};
  const tenta = fazer => { try { return fazer(); } catch { return null; } };
  const workers = u.userWorkers.filter(w => g.jobIsPz(w.job)).map(w => {
    const pzk = w.job.pzk, caminho = (rota.pzWsJobs.pz[pzk]?.usedPath || []).map(Number), st = tenta(() => g.workerStatsOnPlantzone(w));
    for (const n of caminho) nodes[n] = { cp: g.nodes[n]?.CP ?? 0 };
    return { pzk, tnk: w.tnk, tk: g.tnk2tk(w.tnk), charkey: Number(w.charkey), charName: g.uloc.char[w.charkey], skills: (w.skills || []).map(String),
      storageTk: g.tnk2tk(w.job.storage), path: caminho, income: tenta(() => u.workerIncome(w)), stats: st && { wspd: st.wspd, mspd: st.mspd, luck: st.luck } };
  });
  for (const [tk, i] of Object.entries(u.townsInfra)) {
    towns[tk] = { tnk: g.tk2tnk(tk), name: g.uloc.town[tk], wantLodging: i.wantLodging, wantStorage: i.wantStorage, lodging: i.lodging, storage: i.storage, success: i.success,
      p2wLodging: u.lodgingP2W[tk] || 0, houses: (i.indices || []).map((hk, n) => ({ hk, state: i.states[n], name: g.uloc.char[hk], cp: g.houseInfo[hk]?.CP, need: g.houseInfo[hk]?.needHouseKey, lodging: g.houseLodging(hk), storage: g.houseStorage(hk) })) };
  }
  return { settings: { region: u.selectedRegion }, totals: { cp: u.totalCP, lodgage: u.lodgage, nodesCP: rota.autotakenNodesCP, profit: u.allJobsTotalDailyProfit },
    autotaken: [...rota.autotakenNodes].map(Number), workers, nodes, towns };
}

/* ---------- Ciclos de culinária ---------- */
async function abrirCulinaria() {
  await gravarPendente(); // drawn again each time, so what changed in Meu personagem is there
  quadro('culinaria', '/culinaria/', 'Ciclos de culinária');
}

/* ---------- choosing files ---------- */
// As administrator, WebView2 opens no file picker. In the app's window every file field, also
// those inside Workerman and the guide, asks the program for the file instead.
const janela = api('estado').then(e => e.janela, () => false);
let nativo = false;
janela.then(v => { nativo = v; });
function escolherAqui(w) {
  w.document.addEventListener('click', e => {
    const campo = e.target;
    if (!nativo || !(campo instanceof w.HTMLInputElement) || campo.type !== 'file') return;
    e.preventDefault();
    pedirArquivo(w, campo);
  }, true);
}
async function pedirArquivo(w, campo) {
  let r;
  try {
    r = await api('escolher-arquivo', { aceita: campo.accept.split(',').map(t => t.trim().toLowerCase()).filter(t => t.startsWith('.')) });
  } catch (e) {
    perguntar({ titulo: 'Não consegui abrir o arquivo', texto: frase(e), sim: 'Fechar', fazer: async () => {} });
    return;
  }
  if (!r.nome) return;
  const dados = new w.DataTransfer();
  dados.items.add(new w.File([Uint8Array.from(atob(r.conteudo), c => c.charCodeAt(0))], r.nome));
  campo.files = dados.files;
  for (const tipo of ['input', 'change']) campo.dispatchEvent(new w.Event(tipo, { bubbles: true }));
}
escolherAqui(window);

/* ---------- Início ---------- */
async function copiarDiscord() {
  try {
    await navigator.clipboard.writeText('huezenberg');
    $('#copiado').textContent = 'Copiado';
  } catch { $('#copiado').textContent = 'Não consegui copiar. O usuário é huezenberg.'; }
}

/* ---------- new versions ---------- */
let V = null; // what the last look at GitHub found
async function procurarVersao(quieto = false) {
  const b = $('#procurar-versao');
  b.disabled = true;
  if (!quieto) avisar('#versao-texto', 'Procurando no GitHub...');
  try {
    V = await api('atualizacao-procurar', {});
    avisar('#versao-texto', !V.atual ? `Este programa roda direto do código. A versão publicada é a ${V.publicada}.`
      : !V.nova ? `Você tem a versão ${V.atual}, a mais nova. A publicada no GitHub é a ${V.publicada}.`
        : `A versão ${V.publicada} está disponível. Você tem a ${V.atual}. ${V.instalado ? 'As suas jornadas e os seus dados continuam guardados.' : 'Esta é a versão portátil: baixe o .zip novo e use a pasta nova. Os seus dados continuam guardados.'}`);
    $('#tem-nova').hidden = !V.nova;
    const baixar = $('#baixar-versao');
    baixar.hidden = !(V.nova && V.instalado);
    baixar.textContent = `Baixar e atualizar (${V.mb} MB)`;
    $('#pagina-versao').hidden = !V.nova || V.instalado;
  } catch (e) { if (!quieto) avisar('#versao-texto', frase(e), true); }
  b.disabled = false;
}
async function baixarVersao() {
  const b = $('#baixar-versao'), procurar = $('#procurar-versao');
  b.disabled = procurar.disabled = true;
  try {
    let s = await api('atualizacao');
    if (s.estado !== 'pronto') s = await api('atualizacao-baixar', {});
    while (s.estado === 'baixando') {
      avisar('#versao-texto', `Baixando a versão ${s.versao}: ${nf(s.total ? Math.min(100, s.feito / s.total * 100) : 0)}%.`);
      await dorme(500);
      s = await api('atualizacao');
    }
    if (s.estado !== 'pronto') throw new Error(s.erro);
    avisar('#versao-texto', 'Download conferido.');
    perguntar({
      titulo: `Instalar a versão ${s.versao}?`, texto: 'O programa vai fechar e o instalador vai abrir. As suas jornadas e os seus dados continuam guardados.', sim: 'Fechar e instalar', nao: 'Agora não',
      fazer: async () => { await gravarPendente(); await salvarJornada(); await api('atualizacao-instalar', {}); },
    });
  } catch (e) { avisar('#versao-texto', frase(e), true); }
  b.disabled = procurar.disabled = false;
}

/* ---------- go on from where the program was closed ---------- */
let retomando = null; // the question on screen since the start; what is remembered waits for it
/** Keep which journey or guide is open, for the next time the program starts. */
function lembrar() {
  if (retomando) return;
  const guia = atual === 'guia' && $('#tela-guia iframe') ? { tela: 'guia', nome: $('#qual-guia').value } : null;
  const aberta = guia || (J && { tela: 'jornada', nome: J.nome });
  if (aberta) localStorage.setItem('bdo-aberta', JSON.stringify(aberta)); else localStorage.removeItem('bdo-aberta');
}
async function retomar(aberta) {
  const inicio = atual;
  try {
    const { jornadas, guia } = await api('estado'), j = jornadas.find(x => x.nome === aberta.nome);
    const existe = aberta.tela === 'guia' ? (aberta.nome ? j?.guia : guia) : j;
    if (!existe || atual !== inicio) { retomando = null; lembrar(); return; }
    const onde = aberta.tela === 'guia' ? (aberta.nome ? `com o guia de missões de ${aberta.nome} aberto` : 'com o seu guia de missões aberto')
      : `com a jornada ${aberta.nome} aberta${j.parou ? `, na etapa ${j.parou.nome}` : ''}`;
    perguntar({
      titulo: 'Continuar de onde parou?', texto: `Você fechou o programa ${onde}.`, sim: 'Continuar', nao: 'Agora não',
      fazer: () => { retomando = { aberto: true }; mostrar(aberta.tela, aberta.nome); },
    });
    $('#pergunta').addEventListener('close', () => { if (!retomando?.aberto) { retomando = null; lembrar(); } else retomando = null; }, { once: true });
  } catch { retomando = null; }
}

/* ---------- menu ---------- */
const ABRIR = {
  inicio: () => {}, personagem: abrirPersonagem, jornada: abrirJornada, cercas: () => abrirCercas(), workerman: abrirWorkerman, guia: abrirGuia,
  lucro: abrirLucro, compras: () => abrirCompras(), culinaria: abrirCulinaria,
};
let atual;
async function mostrar(tela, jornada = null) {
  if (!TELAS.includes(tela)) tela = 'inicio';
  atual = tela;
  avisar('#geral', '');
  if (location.hash !== '#' + tela) history.replaceState(null, '', '#' + tela);
  if (retomando && !retomando.aberto) $('#pergunta').close(); // another screen was asked for
  for (const t of TELAS) $(`#tela-${t}`).hidden = t !== tela;
  for (const a of document.querySelectorAll('.menu a')) {
    if (a.hash === '#' + tela) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  try { if (tela === 'lucro') await gravarPendente(); await ABRIR[tela](jornada); } catch (e) { console.error(e); avisar('#geral', `Não consegui abrir esta tela: ${e.message}.`, true); }
  lembrar();
}
function recolher(fechado) {
  document.body.classList.toggle('fechado', fechado);
  $('#recolher').setAttribute('aria-expanded', String(!fechado));
  localStorage.setItem('bdo-menu', fechado ? 'fechado' : 'aberto');
}
