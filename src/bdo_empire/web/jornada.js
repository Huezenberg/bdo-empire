'use strict';
/* A journey, from the backpack to the result, inside the Jornadas screen. */
const ETAPAS = ['Mochila', 'Ritmo', 'Caravana', 'Império', 'Otimizar', 'Armazéns', 'Resultado'];
const PRONTAS = ['Armazéns', 'Resultado']; // these need a calculated empire
const ROMANOS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'];
let J = null; // the open journey: its name, plano, and what the server sent with it
let salvando = Promise.resolve(), esperaSalvar;

/* ---------- pieces that other screens use too ---------- */
// the 2: windows of the first versions kept "there is no icon" for a week, under the old address
const enderecoIcone = item => `/icone/${item}.webp?2`;
function icone(item) {
  const i = el('img', { src: enderecoIcone(item), alt: '', width: '40', height: '40', loading: 'lazy' });
  i.addEventListener('error', () => { i.style.visibility = 'hidden'; });
  return i;
}
function itemBotao(c, marcado, fazer) {
  const b = el('button', { type: 'button', class: 'item g' + c.grau, 'aria-pressed': String(marcado), 'data-item': String(c.item) },
    icone(c.item), el('span', {}, el('strong', {}, c.nome), c.dica ? el('small', {}, c.dica) : null));
  b.addEventListener('click', () => fazer(c, b));
  return b;
}
/** A search over the game's items. `marcado(id)` says which are chosen, `escolher(card)` toggles. */
function buscador(alvo, { id, marcado, escolher, categorias = { '': 'Tudo', culinaria: 'Culinária', alquimia: 'Alquimia', materiais: 'Materiais de node' } }) {
  const campo = el('input', { id, type: 'search', placeholder: 'ex.: valência' });
  const tipo = el('select', { 'aria-label': 'Tipo de item' }, ...Object.entries(categorias).map(([v, t]) => el('option', { value: v }, t)));
  const saida = el('div', { class: 'itens' }), aviso = el('p', { class: 'dica', role: 'status' });
  let vez = 0, demora;
  async function procurar() {
    const minha = ++vez, texto = campo.value.trim();
    if (!texto && !tipo.value) { saida.replaceChildren(); aviso.textContent = ''; return; }
    aviso.textContent = 'Procurando...';
    try {
      const { itens } = await api('busca', { texto, categoria: tipo.value });
      if (minha !== vez) return;
      aviso.textContent = itens.length ? '' : 'Nenhum item com esse nome.';
      saida.replaceChildren(...itens.map(c => itemBotao(c, marcado(c.item), async (item, b) => {
        await escolher(item);
        b.setAttribute('aria-pressed', String(marcado(item.item)));
      })));
    } catch (e) { if (minha === vez) aviso.textContent = frase(e); }
  }
  campo.addEventListener('input', () => { clearTimeout(demora); demora = setTimeout(procurar, 250); });
  tipo.addEventListener('change', procurar);
  alvo.replaceChildren(el('div', { class: 'busca' },
    el('div', { class: 'campo' }, el('label', { for: id }, 'Buscar item'), campo), tipo), aviso, saida);
}
function caixa(nome, texto, marcada, mudar, dica) {
  const c = el('input', { type: 'checkbox', name: nome, checked: marcada });
  c.addEventListener('change', () => mudar(c.checked));
  return el('div', { class: 'caixa' }, el('label', { class: 'marcar' }, c, texto), dica ? el('p', { class: 'dica' }, dica) : null);
}
function acao(texto, fazer, props = {}) {
  const b = el('button', { type: 'button', ...props }, texto);
  b.addEventListener('click', () => fazer(b));
  return b;
}
function tabela(cabecas, linhas, classe = '') {
  const num = c => typeof c === 'object' && c !== null && 'n' in c;
  return el('div', { class: 'quadro-tabela' }, el('table', { class: 'dados ' + classe },
    el('thead', {}, el('tr', {}, ...cabecas.map((c, i) => el('th', { scope: 'col', class: linhas[0] && num(linhas[0][i]) ? 'num' : undefined }, c)))),
    el('tbody', {}, ...linhas.map(l => el('tr', {}, ...l.map(c => num(c) ? el('td', { class: 'num' }, c.n) : el('td', {}, c)))))));
}

/* ---------- open, save, move ---------- */
function falar(tipo, humor) {
  const falas = J.falas[tipo];
  if (!falas) return;
  $('#fala-blight').textContent = falas[Math.floor(Math.random() * falas.length)];
  $('#blight').src = `arte/${humor || 'normal'}.png`;
}
function mudou() {
  clearTimeout(esperaSalvar);
  esperaSalvar = setTimeout(salvarJornada, 500);
}
function salvarJornada() {
  clearTimeout(esperaSalvar);
  if (!J) return salvando;
  const nome = J.nome, plano = structuredClone(J.plano);
  salvando = salvando.then(() => api('jornada-salvar', { nome, plano })).then(
    () => avisar('#etapa-aviso', ''),
    e => avisar('#etapa-aviso', `Não consegui salvar: ${e.message}`, true));
  return salvando;
}
let entrada = 0; // leaving, or opening another, gives up on the one still opening
async function entrarNaJornada(nome) {
  const minha = ++entrada;
  await salvarJornada();
  if (minha !== entrada) return;
  J = null;
  $('#lista-jornadas').hidden = true;
  $('#jornada-aberta').hidden = false;
  $('#nome-jornada').textContent = nome;
  $('#etapas').replaceChildren();
  $('#fala-blight').textContent = 'Abrindo a jornada. Na primeira vez eu baixo a lista de itens do jogo, e isso leva cerca de um minuto.';
  $('#etapa').replaceChildren();
  $('.passo').hidden = true;
  let r;
  try { r = await api('jornada-abrir', { nome }); } catch (e) {
    if (minha !== entrada) return;
    sairDaJornada();
    throw e;
  }
  if (minha !== entrada) return;
  J = { nome, ...r, cartoes: new Map(r.itens.map(c => [c.item, c])) };
  $('.passo').hidden = false;
  const { calculando } = await api('estado');
  if (minha !== entrada) return;
  let etapa = calculando === nome ? 'Otimizar' : J.plano.etapa;
  if (PRONTAS.includes(etapa) && !J.resultado) etapa = 'Otimizar';
  irPara(etapa);
  lembrar();
}
function sairDaJornada() {
  entrada++;
  salvarJornada();
  J = null;
  $('#jornada-aberta').hidden = true;
  $('#lista-jornadas').hidden = false;
}
function irPara(etapa) {
  if (!J) return;
  if (PRONTAS.includes(etapa) && !J.resultado) return;
  J.plano.etapa = etapa;
  const n = ETAPAS.indexOf(etapa);
  $('#etapas').replaceChildren(...ETAPAS.map((e, i) => el('li', {}, acao('', () => irPara(e), {
    'aria-current': e === etapa ? 'step' : undefined, disabled: PRONTAS.includes(e) && !J.resultado,
  }))));
  $('#etapas').querySelectorAll('button').forEach((b, i) => b.append(el('span', { 'aria-hidden': 'true' }, ROMANOS[i]), ETAPAS[i]));
  const volta = $('#etapa-anterior'), vai = $('#etapa-proxima');
  volta.hidden = n === 0;
  vai.hidden = n >= ETAPAS.length - 1 || (etapa === 'Otimizar' && !J.resultado);
  vai.textContent = n < ETAPAS.length - 1 ? 'Continuar: ' + ETAPAS[n + 1] : '';
  avisar('#etapa-aviso', '');
  falar(etapa);
  $('#etapa').replaceChildren(...DESENHO[etapa]());
  $('#tela-jornada').scrollTop = 0;
  mudou();
}

/* ---------- I Mochila ---------- */
const FOCOS = {
  culinaria: ['Culinária', 'Prefere os materiais que mais receitas de culinária usam.'],
  alquimia: ['Alquimia', 'Prefere os materiais que mais elixires, óleos e reagentes usam.'],
  misto: ['Misto', 'Prefere os materiais das duas profissões.'],
  prata: ['100% prata', 'Só o que rende mais prata, sem itens.'],
};
const NOME_FOCO = { culinaria: 'Culinária', alquimia: 'Alquimia', misto: 'Culinária e Alquimia' };
/** Clicking the focus again takes it off. Only 100% prata touches the backpack, and gives it back. */
function focar(foco) {
  const p = J.plano, novo = foco === p.foco ? null : foco;
  if (p.foco === 'prata' && J.guardado) { Object.assign(p, J.guardado); J.guardado = null; }
  if (novo === 'prata') {
    J.guardado = { backpack: p.backpack, crates: p.crates, extra: p.extra };
    Object.assign(p, { backpack: {}, crates: {}, extra: {} });
  }
  p.foco = novo;
  irPara('Mochila');
}
function alternar(c) {
  const p = J.plano;
  J.cartoes.set(c.item, c);
  if (c.item in p.backpack) {
    delete p.backpack[c.item];
    p.buy = p.buy.filter(i => i !== c.item);
    falar('remove', 'judge');
  } else {
    if (p.foco === 'prata') { p.foco = null; marcarFoco(); }
    p.backpack[c.item] = 0.5;
    falar('add', 'happy');
  }
  desenharMochila();
  mudou();
}
/** "Morango e Pimentão (Milano Belucci, em Calpheon); ..." */
const vendedores = lista => lista.map(v => `${juntar(v.itens)}${v.quem ? ` (${v.quem})` : ''}`).join('; ');
const juntar = nomes => nomes.length > 1 ? `${nomes.slice(0, -1).join(', ')} e ${nomes.at(-1)}` : nomes[0] || '';
const nomeDe = i => J.cartoes.get(Number(i))?.nome || `Item ${i}`;
function marcarFoco() {
  for (const b of document.querySelectorAll('#etapa .foco')) b.setAttribute('aria-pressed', String(b.dataset.foco === J.plano.foco));
}
function desenharMochila() {
  const p = J.plano, ids = Object.keys(p.backpack);
  $('#etapa .na-mochila').replaceChildren(...(ids.length ? ids.map(i => el('li', {}, icone(i), el('span', {}, nomeDe(i)),
    acao('Tirar', () => alternar(J.cartoes.get(Number(i)) || { item: Number(i) }), { 'aria-label': `Tirar ${nomeDe(i)}` })))
    : [el('li', { class: 'vazio' }, p.foco === 'prata' ? 'Vazia, porque o foco é 100% prata.' : 'Nenhum item garantido. Escolha uma sugestão ou busque um item.')]));
  const nome = NOME_FOCO[p.foco], resto = nome ? `O CP que sobrar prefere materiais de ${nome}, sem deixar a prata de lado.` : 'O CP que sobrar vai para os nodes que mais rendem prata.';
  $('#resumo-mochila').textContent = p.foco === 'prata' ? 'Todo o CP vai para os nodes que mais rendem prata. Somar um item desliga este foco.'
    : ids.length ? `${ids.length > 1 ? `Os ${ids.length} itens juntos, não um ou outro. ` : ''}${resto}` : resto.replace('O CP que sobrar', 'Todo o CP');
  const favorece = { culinaria: ['culinaria'], alquimia: ['alquimia'], misto: ['culinaria', 'alquimia'] }[p.foco] || [];
  $('#favorece').replaceChildren(...favorece.flatMap(k => [
    el('p', { class: 'dica' }, `De node, os mais usados em ${NOME_FOCO[k]}: ${J.favorece[k].join(', ')}.`),
    el('p', { class: 'dica' }, `Compre no NPC, sem gastar CP: ${vendedores(J.npc[k])}.`)]));
  for (const b of document.querySelectorAll('#etapa .item')) b.setAttribute('aria-pressed', String(b.dataset.item in p.backpack));
}
function mochila() {
  const p = J.plano, tem = i => i in p.backpack;
  const focos = Object.entries(FOCOS).map(([id, [nome, texto]]) => {
    const b = acao('', () => focar(id), { class: 'foco', 'data-foco': id, 'aria-pressed': String(p.foco === id) });
    b.append(el('strong', {}, nome), el('span', {}, texto));
    return b;
  });
  const busca = el('div');
  buscador(busca, { id: 'busca-mochila', marcado: tem, escolher: alternar });
  queueMicrotask(desenharMochila);
  return [
    el('h2', {}, 'Qual profissão favorecer?'),
    el('p', { class: 'dica' }, 'O foco vale para a profissão inteira: na dúvida entre dois nodes, o cálculo prefere o que dá materiais usados em mais receitas. Clique de novo para tirar.'),
    el('div', { class: 'focos' }, ...focos),
    el('div', { class: 'mochila' },
      el('div', {},
        el('h2', {}, 'O que você quer de verdade?'), el('p', { class: 'dica' }, 'Os itens daqui viram metas e vêm antes do foco. Clique de novo para tirar.'), el('div', { class: 'itens' }, ...J.sugestoes.map(c => itemBotao(c, tem(c.item), alternar))),
        el('h3', {}, 'Buscar qualquer item'), busca),
      el('section', { class: 'placa', 'aria-label': 'Na mochila' }, el('h2', {}, 'O império vai produzir'), el('ul', { class: 'na-mochila' }), el('p', { class: 'dica', id: 'resumo-mochila' }), el('div', { id: 'favorece' }))),
  ];
}

/* ---------- II Ritmo ---------- */
const parte = s => s <= 0 ? 'Nenhum' : s >= 1 ? 'TODOS os nodes' : `${Math.round(s * 100)}% dos nodes`;
function ritmo() {
  const p = J.plano, ids = Object.keys(p.backpack), v = p.viavel;
  if (!ids.length) {
    return [el('p', { class: 'vazio' }, p.foco === 'prata' ? 'Com foco em prata não há ritmo para definir. Continue para a Caravana.' : NOME_FOCO[p.foco] ? `Sem itens na mochila não há ritmo para definir. O foco em ${NOME_FOCO[p.foco]} já vale. Continue para a Caravana.` : 'A mochila está vazia. Volte e escolha um item, ou continue para usar todo o CP em prata.')];
  }
  const linhas = ids.map(i => {
    const texto = el('output', { for: 'r-' + i }, parte(p.backpack[i])), mats = el('p', { class: 'dica', 'data-mats': i }, 'Vendo os materiais...');
    const barra = el('input', { type: 'range', id: 'r-' + i, min: '0', max: '100', step: '5', value: String(p.backpack[i] * 100) });
    const por = s => {
      const antes = p.backpack[i];
      p.backpack[i] = s; barra.value = s * 100; texto.textContent = parte(s);
      texto.classList.toggle('todos', s >= 1);
      if (s >= 1 && antes < 1) falar('huge', 'wow'); else if (s > 0 && s <= 0.15 && antes > 0.15) falar('tiny', 'judge');
      mudou();
    };
    texto.classList.toggle('todos', p.backpack[i] >= 1);
    barra.addEventListener('input', () => por(Number(barra.value) / 100));
    const linhaRitmo = el('li', { class: 'ritmo' }, icone(i),
      el('div', {}, el('label', { for: 'r-' + i }, nomeDe(i)), mats),
      el('div', { class: 'barra-ritmo' }, texto, barra, acao('TODOS', () => por(1), { class: 'botao', 'aria-label': `Pegar todos os nodes para ${nomeDe(i)}` })),
      caixa('comprar', 'Vou comprar pronto', p.buy.includes(Number(i)), sim => {
        p.buy = p.buy.filter(x => x !== Number(i));
        if (sim) { p.buy.push(Number(i)); falar('buy', 'wink'); }
        linhaRitmo.classList.toggle('comprado', sim);
        verMateriais();
        mudou();
      }));
    linhaRitmo.classList.toggle('comprado', p.buy.includes(Number(i)));
    return linhaRitmo;
  });
  const fator = el('select', { id: 'fator', disabled: !v.ligado }, ...J.fatores.map(f => el('option', { value: String(f), selected: f === v.fator },
    `Até ${nf(f, 1)} vezes o custo típico${f === 2 ? ' (recomendado)' : ''}`)));
  fator.addEventListener('change', () => { v.fator = Number(fator.value); mudou(); });
  queueMicrotask(verMateriais);
  return [
    el('section', { class: 'placa viavel' },
      caixa('viavel', 'Só nodes que valem o CP', v.ligado, sim => { v.ligado = sim; fator.disabled = !sim; mudou(); },
        'Vale para os itens marcados em TODOS. Antes de calcular, o programa mede quanto CP cada node custa, contando o caminho até ele, e deixa de fora os caros demais. No fim, um relatório mostra quais foram e por quê.'),
      el('div', { class: 'campo' }, el('label', { for: 'fator' }, 'Limite para itens que faltam no mercado'), fator,
        el('p', { class: 'dica' }, 'O custo típico é o CP por unidade do node do meio da lista. Itens que o mercado vende saem quando rendem menos de 70% da prata que o mesmo CP renderia em outro node.'))),
    el('ul', { class: 'ritmos' }, ...linhas),
  ];
}
async function verMateriais() {
  const alvo = document.querySelectorAll('[data-mats]');
  try {
    const todos = await api('materiais', { itens: Object.keys(J.plano.backpack), comprar: [] });
    for (const m of alvo) {
      const { nodes: mats = [], npc = [], saber = '' } = todos[m.dataset.mats] || {};
      const compra = npc.length ? ` Compre no NPC: ${vendedores(npc)}.` : '';
      const nomes = mats.slice(0, 4).map(x => `${x.nome} (${x.nodes})`).join(', ');
      m.textContent = J.plano.buy.includes(Number(m.dataset.mats)) ? 'Comprado pronto, não ocupa nodes.'
        : mats.length ? `${mats.length === 1 ? 'Material' : `${mats.length} materiais`} de node: ${nomes}${mats.length > 4 ? ` e mais ${mats.length - 4}` : ''}.${compra}`
        : compra ? `Não precisa de node.${compra}` : 'Nenhum node dá esse item nem os materiais dele.';
      if (saber && !J.plano.buy.includes(Number(m.dataset.mats))) m.textContent += ' ' + saber;
    }
  } catch (e) { for (const m of alvo) m.textContent = frase(e); }
}

/* ---------- III Caravana ---------- */
const TRABALHO = [['Fácil', 'ganho'], ['Médio', 'medio'], ['Trabalhoso', 'perda']];
function caravana() {
  const nivel = J.personagem.comercio;
  const lista = el('ul', { class: 'caixas' }), busca = el('input', { type: 'search', id: 'busca-caixa', placeholder: 'ex.: madeira' });
  const aviso = el('p', { class: 'aviso', role: 'status' });
  const desenhar = () => {
    const semAcento = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(), q = semAcento(busca.value.trim());
    const vistas = J.caixas.filter(c => q ? semAcento(c.nome).includes(q) : c.lucro > 0 || c.receita in J.plano.crates).slice(0, 40);
    lista.replaceChildren(...(vistas.length ? vistas.map(linhaCaixa) : [el('li', { class: 'vazio' }, 'Nenhuma caixa encontrada.')]));
  };
  const calcular = acao('Calcular o lucro das caixas', async () => {
    calcular.disabled = true;
    avisoEm(aviso, '');
    andamento.hidden = false;
    const minha = J, inicio = Date.now();
    const olhar = setInterval(async () => {
      const p = await api('caixas-progresso').catch(() => ({}));
      if (p.total) barra.value = p.feito / p.total; else barra.removeAttribute('value');
      passo.textContent = `${p.texto || 'Começando'}${p.total ? `, ${nf(p.feito)} de ${nf(p.total)}` : ''}`;
      tempo.textContent = relogio((Date.now() - inicio) / 1000);
    }, 500);
    try {
      minha.caixas = (await api('caixas', { plano: minha.plano })).caixas;
      if (J !== minha) return;
      avisoEm(aviso, `${minha.caixas.filter(c => c.lucro > 0).length} caixas dão lucro.`);
      falar('rank', 'judge');
      calcular.hidden = true;
      campoBusca.hidden = false;
      desenhar();
    } catch (e) { avisoEm(aviso, frase(e), true); }
    clearInterval(olhar);
    andamento.hidden = true;
    calcular.disabled = false;
  }, { class: 'botao' });
  const barra = el('progress', { max: '1', 'aria-label': 'Andamento do cálculo das caixas' }), passo = el('span', { role: 'status' }, 'Começando'), tempo = el('span', {}, '0:00');
  const andamento = el('div', { class: 'andamento', hidden: true }, el('div', {}, passo, tempo), barra);
  const campoBusca = el('div', { class: 'campo', hidden: !J.caixas }, el('label', { for: 'busca-caixa' }, 'Buscar caixa'), busca);
  busca.addEventListener('input', desenhar);
  calcular.hidden = !!J.caixas;
  if (J.caixas) desenhar();
  return [
    el('p', {}, 'Se quiser também fazer caixas de comércio, escolha aqui. Esta etapa é opcional.'),
    el('details', { class: 'placa' }, el('summary', {}, 'Como funciona uma caixa de comércio?'),
      el('ol', {},
        el('li', {}, 'Junte os materiais brutos: os de node chegam pelos trabalhadores, e o resto você compra.'),
        el('li', {}, 'Processe na tela de Processamento. Madeira bruta, por exemplo, passa pelo Corte até virar compensado.'),
        el('li', {}, 'Alugue com CP uma oficina na cidade indicada e deixe os materiais prontos e o Pó de Pedra Negra no armazém dela. Um trabalhador da cidade monta as caixas.'),
        el('li', {}, 'Leve as caixas até o comerciante da cidade de entrega. Quanto mais longe, maior o bônus, desde que as duas cidades estejam ligadas pelos seus nodes.')),
      el('p', { class: 'dica' }, 'O CP da oficina, a cama do trabalhador e o caminho até a cidade de entrega não entram na conta do lucro nem no cálculo do império.')),
    el('p', { class: 'dica' }, nivel ? `Usando o seu Comércio: ${nivel}. ` : 'Você não informou o nível de Comércio, então a conta usa Guru 1. ', el('a', { href: '#personagem' }, 'Mudar em Meu personagem')),
    calcular, andamento, aviso, campoBusca, lista,
  ];
}
function avisoEm(p, texto, erro = false) { p.textContent = texto; p.classList.toggle('erro', erro); }
function linhaCaixa(c) {
  const [texto, classe] = TRABALHO[c.trabalho];
  return el('li', {}, icone(c.item),
    el('div', {}, el('strong', {}, `${c.lugar}. ${c.nome}`),
      el('p', { class: 'dica' }, `Fazer em ${c.fazer} e entregar em ${c.entregar}, +${nf(c.bonus * 100)}% pela distância.`),
      el('p', { class: 'dica' }, el('span', { class: classe }, texto), `: ${plural(c.materiais, 'material de node', 'materiais de node')}, ${plural(c.etapas, 'etapa', 'etapas')} de processamento e ${plural(c.comprar, 'item comprado', 'itens comprados')}.`),
      comoFazer(c)),
    el('div', { class: 'lucro-caixa' }, el('strong', { class: c.lucro > 0 ? 'ganho' : 'perda' }, nf(c.lucro)), el('span', {}, 'prata por caixa')),
    caixa('caixa', 'Nas metas', c.receita in J.plano.crates, sim => {
      const p = J.plano;
      if (sim) {
        if (p.foco === 'prata') p.foco = null;
        p.crates[c.receita] = 0.5; p.crate_materials[c.receita] = c.mats; falar('crate', 'wink');
      } else { delete p.crates[c.receita]; delete p.crate_materials[c.receita]; falar('remove', 'judge'); }
      mudou();
    }));
}

const plural = (n, um, varios) => `${n || 'nenhum'} ${n === 1 || !n ? um : varios}`.replace('nenhum etapa', 'nenhuma etapa');
/** Every step of a crate, with the amounts for as many crates as the player wants. */
function comoFazer(c) {
  const r = c.receitas, d = el('details', { class: 'como-fazer' }, el('summary', {}, 'Ver como fazer'));
  d.addEventListener('toggle', () => {
    if (!d.open || d.children.length > 1) return;
    const quantas = el('input', { type: 'number', min: '1', max: '100000', value: '100', id: 'quantas-' + c.receita }), passos = el('ol');
    const contar = () => {
      const n = Math.min(Math.max(Math.round(Number(quantas.value)) || 1, 1), 100000);
      const q = m => `${nf(Math.ceil(m.quantos * n - 1e-6))} ${m.nome}`, todos = lista => juntar(lista.map(q));
      passos.replaceChildren(...[
        r.nodes.length ? ['Pegar nos nodes', todos(r.nodes)] : null,
        r.npc.length ? ['Comprar no NPC', juntar(r.npc.map(m => `${q(m)}${m.quem ? ` (${m.quem})` : ''}`))] : null,
        r.comprar.length ? ['Comprar no mercado ou produzir', todos(r.comprar)] : null,
        ...r.passos.map(p => [p.como, `${todos(p.usa)} viram ${q(p.faz)}`]),
        ['Montar na oficina', `Em ${c.fazer}${c.oficina ? `, numa ${c.oficina}` : ''}, o trabalhador usa ${todos(r.direto)} para fazer ${n === 1 ? '1 caixa' : `${nf(n)} caixas`}`],
        ['Entregar', `Leve ao comerciante de ${c.entregar} e receba +${nf(c.bonus * 100)}% pela distância`],
      ].filter(Boolean).map(([titulo, texto]) => el('li', {}, el('strong', {}, titulo + ': '), texto + '.')));
    };
    quantas.addEventListener('input', contar);
    contar();
    d.append(el('div', { class: 'campo' }, el('label', { for: quantas.id }, 'Quantas caixas'), quantas), passos,
      el('p', { class: 'dica' }, 'As quantidades do processamento são médias. O Pó de Pedra Negra também sai da Moagem de Pedra Negra.'));
  });
  return d;
}

/* ---------- IV Império ---------- */
function imperio() {
  const p = J.plano, eu = J.personagem, c = J.cercas_cp;
  const cp = el('input', { id: 'cp', inputmode: 'numeric', placeholder: 'ex.: 300', value: p.budget ?? eu.cp ?? '', 'aria-describedby': 'cp-dica' });
  const sobra = el('p', { class: 'dica', id: 'cp-dica' });
  const contar = () => {
    const n = ler(cp.value);
    p.budget = Number.isInteger(n) ? n : null;
    cp.setAttribute('aria-invalid', String(cp.value.trim() !== '' && !(n >= 10 && n <= 2000)));
    const livre = n - (p.cercas ? c.cp : 0);
    sobra.textContent = c.cercas && p.cercas && n ? `Menos ${c.cp} das cercas, sobram ${nf(livre)} para nodes, alojamentos e armazéns.` : 'De 10 a 2.000. Guarde uma parte se usa CP em outras coisas.';
  };
  cp.addEventListener('input', () => { contar(); mudou(); });
  const tempo = el('select', { id: 'tempo' }, ...J.tempos.map(t => el('option', { value: String(t.segundos), selected: t.segundos === p.time }, t.nome)));
  tempo.addEventListener('change', () => { p.time = Number(tempo.value); mudou(); });
  contar();
  return [
    el('div', { class: 'imperio' },
      el('div', { class: 'campo' }, el('label', { for: 'cp' }, 'Pontos de contribuição para o império'), cp, sobra),
      el('div', { class: 'campo' }, el('label', { for: 'tempo' }, 'Tempo para calcular'), tempo, el('p', { class: 'dica' }, 'Mais tempo pode achar um império um pouco melhor.')),
      c.cercas ? caixa('cercas', `Descontar as minhas ${c.cercas} cercas`, p.cercas, sim => { p.cercas = sim; contar(); mudou(); },
        `${c.aluguel} CP de aluguel e 1 CP para alojar cada trabalhador.`) : null,
      caixa('guardar', 'Não vou vender nada, quero guardar tudo', p.guardar, sim => { p.guardar = sim; mudou(); }, 'A prata é contada sem o imposto do mercado.')),
    el('p', { class: 'dica' }, vagas(eu.alojamentos) ? `Alojamentos comprados: ${dizerVagas(vagas(eu.alojamentos))}, sem gastar CP. ` : 'Você não informou alojamentos comprados. Se tem algum, preencha antes de calcular. ', el('a', { href: '#personagem' }, 'Mudar em Meu personagem')),
    el('p', { class: 'dica' }, `Servidor: ${SERVIDORES[eu.servidor]}. Você recebe ${nf(eu.recebe * 100, 3)}% do que vende. `, el('a', { href: '#personagem' }, 'Mudar em Meu personagem')),
  ];
}

/* ---------- V Otimizar ---------- */
const PASSOS = { prices: 'Ver os preços do mercado', values: 'Calcular quanto cada node rende em cada cidade', graph: 'Montar o mapa e separar os nodes caros demais', solve: 'Escolher a melhor combinação de nodes', export: 'Gerar o império para o Workerman' };
const relogio = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
let olhando;
function otimizar() {
  const passos = el('ol', { class: 'passos-calculo' }, ...Object.entries(PASSOS).map(([id, t]) => el('li', { 'data-passo': id }, t)));
  const aviso = el('p', { class: 'aviso', id: 'calculo', role: 'status' });
  const parar = acao('Parar e usar o melhor até agora', async () => {
    parar.disabled = true;
    await api('otimizar-parar', { nome: J.nome });
    avisoEm(aviso, 'Parando. O programa vai usar o melhor império que encontrou.');
  }, { class: 'botao', id: 'parar', hidden: true });
  const iniciar = acao(J.resultado ? 'Calcular de novo' : 'Calcular o império', async () => {
    iniciar.disabled = true;
    falar('optimize_start', 'judge');
    clearTimeout(esperaSalvar);
    await salvando;
    try {
      await api('otimizar', { nome: J.nome, plano: J.plano });
      acompanhar();
    } catch (e) { avisoEm(aviso, frase(e), true); iniciar.disabled = false; }
  }, { class: 'principal', id: 'iniciar' });
  queueMicrotask(acompanhar);
  return [
    el('p', {}, 'O cálculo leva alguns minutos e usa bastante o processador. Você pode usar as outras telas enquanto isso, só não feche o programa.'),
    passos, aviso, el('div', { class: 'acoes' }, iniciar, parar), el('div', { id: 'busca', hidden: true }),
  ];
}
/* The search as it happens. An empire that misses goals is worth points (goals first, then silver);
   one that meets them all is worth its silver. The ceiling is what the exact solver has proved. */
const svg = (nome, props, texto) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', nome);
  for (const [k, v] of Object.entries(props)) e.setAttribute(k, v);
  if (texto != null) e.textContent = texto;
  return e;
};
const potencia = p => { const e = Math.floor(p); return ['10', el('sup', {}, nf(e))]; };
function quadroDaBusca(b) {
  const ultimo = b.imperios.at(-1), seg = Math.max(b.tempo, 1);
  const caixa = (t, valor, dica) => el('div', {}, el('dt', {}, t), el('dd', {}, ...[valor].flat()), el('dd', { class: 'dica' }, dica));
  const testando = !b.tetos.length && !b.trechos;
  return el('dl', { class: 'numeros-busca' },
    b.testadas ? caixa('Combinações testadas', nf(b.testadas), testando ? `cerca de ${nf(Number((b.testadas / seg).toPrecision(2)))} por segundo` : `e mais ${nf(b.trechos)} ${b.trechos === 1 ? 'trecho resolvido' : 'trechos resolvidos'} com exatidão`) : null,
    b.possiveis ? caixa('Combinações possíveis', potencia(b.possiveis), `${nf(b.mapa[0])} nodes em ${nf(b.mapa[1])} cidades, antes do limite de CP`) : null,
    caixa('Melhor até agora', ultimo ? `${nf(ultimo[3], 1)} mi` : 'Procurando', !ultimo ? 'o primeiro império já vem' : `de prata por dia${ultimo[4] ? '' : ', com metas incompletas'}`),
    caixa('Qualidade garantida', b.falta == null ? 'Aguarde' : `${nf(Math.floor(1000 - b.falta * 1000) / 10, 1)}%`, b.falta == null ? 'a prova começa depois dos testes' : 'do melhor império possível'));
}
function graficoDaBusca(b) {
  if (!b.imperios.length) return null;
  const prata = b.imperios.at(-1)[4], base = prata ? 0 : b.metas;
  const imperios = b.imperios.filter(p => !prata || p[4]).map(p => [p[0], p[1] + base]), tetos = b.tetos.map(([t, v]) => [t, v + base]);
  const L = 820, A = 240, esq = 64, dir = 176, topo = 14, pe = 30, T = Math.max(b.tempo, 10);
  const valores = [...imperios, ...tetos].map(p => p[1]), menor = Math.min(...valores), maior = Math.max(...valores);
  const bruto = Math.max(maior - menor, Math.abs(maior) * 0.01, 1) / 3, dez = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 5, 10].map(k => k * dez).find(k => k >= bruto), y0 = Math.floor(menor / passo) * passo, y1 = Math.max(Math.ceil(maior / passo) * passo, y0 + passo);
  const x = t => esq + Math.min(t / T, 1) * (L - esq - dir), y = v => topo + (y1 - v) / (y1 - y0) * (A - topo - pe);
  const linha = pontos => pontos.map(([t, v], i) => `${i ? `H${x(t)}V` : `M${x(t)} `}${y(v)}`).join('') + `H${x(T)}`;
  const g = svg('svg', { viewBox: `0 0 ${L} ${A}`, class: 'grafico-busca', role: 'img', 'aria-label': `Melhor império: ${nf(imperios.at(-1)[1], 1)}${tetos.length ? `. Teto provado: ${nf(tetos.at(-1)[1], 1)}` : ''}` });
  for (let v = y0; v <= y1 + passo / 2; v += passo) g.append(svg('line', { x1: esq, x2: L - dir, y1: y(v), y2: y(v), class: 'grade' }), svg('text', { x: esq - 10, y: y(v) + 5, 'text-anchor': 'end' }, nf(v, passo < 1 ? 1 : 0)));
  const salto = [5, 15, 30, 60, 120, 300, 600, 900, 1800, 3600].find(s => T / s <= 6) || 7200;
  for (let t = 0; t <= T; t += salto) g.append(svg('text', { x: x(t), y: A - 6, 'text-anchor': 'middle' }, relogio(t)));
  const ponta = (v, classe, yTexto, ...textos) => g.append(svg('circle', { cx: x(T), cy: y(v), r: 4.5, class: classe }), ...textos.map((t, i) => svg('text', { x: L - dir + 14, y: yTexto + i * 18, class: i ? '' : 'forte' }, t)));
  const meu = imperios.at(-1)[1], casas = passo < 10 ? 1 : 0;
  let yMeu = y(meu) + 5;
  if (tetos.length) {
    const teto = tetos.at(-1)[1], yTeto = Math.min(y(teto) + 2, A - pe - 44);
    yMeu = Math.max(yMeu, yTeto + 40); // the two names never touch
    g.append(svg('path', { d: linha(tetos), class: 'teto' }));
    ponta(teto, 'teto', yTeto, `${nf(teto, casas)} teto provado`, 'nenhum império passa');
  }
  g.append(svg('path', { d: linha(imperios), class: 'meu' }));
  ponta(meu, 'meu', yMeu, `${nf(meu, casas)} seu império`);
  return el('figure', {}, el('figcaption', {}, prata ? `Prata por dia${b.imperios.some(p => p[2] - p[3] > 0.01) ? ' mais o bônus do foco' : ''}, em milhões` : 'Pontos do império: primeiro as metas, depois a prata'), g,
    el('p', { class: 'dica' }, tetos.length ? 'O teto desce e o seu império sobe. Quando os dois se encontram, está provado que não existe nada melhor.'
      : 'Cada degrau é um império melhor que todos os anteriores. O teto aparece quando a prova começar.'));
}
function mostrarBusca(b) {
  const lugar = $('#busca');
  lugar.hidden = !b;
  if (b) lugar.replaceChildren(...[quadroDaBusca(b), graficoDaBusca(b)].filter(Boolean));
}
/** Follow the optimizer of the open journey, and show the result when it ends. */
async function acompanhar() {
  clearTimeout(olhando);
  const minha = J;
  if (!minha) return;
  let r;
  try { r = await api('otimizar-estado', { nome: minha.nome }); } catch { olhando = setTimeout(acompanhar, 3000); return; }
  if (J !== minha) return;
  const iniciar = $('#iniciar'), rodando = r.estado === 'rodando';
  if (r.estado === 'pronto' && minha.rodava) {
    minha.rodava = false;
    minha.resultado = r.resultado;
    irPara('Armazéns');
    falar('optimize_done', 'happy');
    return;
  }
  minha.rodava = rodando;
  if (rodando) olhando = setTimeout(acompanhar, 1000);
  if (!iniciar) return;
  iniciar.disabled = rodando;
  iniciar.hidden = rodando;
  $('#parar').hidden = !(rodando && r.passo === 'solve' && r.achados);
  const ordem = Object.keys(PASSOS), n = ordem.indexOf(r.passo);
  for (const li of document.querySelectorAll('[data-passo]')) {
    const i = ordem.indexOf(li.dataset.passo);
    li.className = !rodando ? '' : i < n ? 'feito' : i === n ? 'agora' : '';
  }
  mostrarBusca(rodando && r.passo === 'solve' ? r.busca : null);
  if (rodando) {
    const min = Math.floor((r.desde || 0) / 60), ha = min < 1 ? 'há menos de 1 minuto' : `há ${nf(min)} ${min === 1 ? 'minuto' : 'minutos'}`;
    const achou = !r.achados ? '' : r.achados === 1 ? ` Primeiro império pronto ${ha}. O programa continua testando combinações para superá-lo.`
      : ` O melhor império até agora apareceu ${ha}.`;
    if (!$('#parar').disabled) avisoEm($('#calculo'), `${relogio(r.segundos)}. ${r.texto || 'Começando...'}${achou}`);
  } else {
    $('#parar').disabled = false;
    avisoEm($('#calculo'), r.estado === 'falhou' ? `Não deu certo: ${r.erro}. O arquivo otimizacao.log, na pasta da jornada, tem os detalhes.` : '', r.estado === 'falhou');
    if (r.estado === 'falhou') falar('error', 'judge');
  }
}

/* ---------- VII Resultado ---------- */
function qualidade(r) {
  if (r.armazens?.fora.length) return 'Ajustado para os armazéns. A prova do cálculo valia para o império de antes do ajuste';
  if (r.provado) return 'Provado: não existe império melhor com essas metas e esse CP';
  if (r.folga == null) return 'Sem prova: o cálculo parou cedo';
  const minimo = folga => `No mínimo ${nf(Math.floor(1000 - folga * 1000) / 10, 1)}%`;
  return r.folga_prata != null ? `${minimo(r.folga_prata)} ${r.foco ? 'do melhor possível, contando a prata e o foco' : 'da melhor prata possível'}${r.metas.length ? ', com as metas cumpridas' : ''}`
    : `${minimo(r.folga)} do melhor possível, contando as metas antes da prata`;
}
function resultado() {
  const r = J.resultado, v = r.viavel, p = J.plano;
  const fatos = [['Rende por dia', nf(r.prata) + ' de prata'], ['Trabalhadores em nodes', nf(r.nodes)],
    ...(r.cp_usado ? [['CP usado', `${nf(r.cp_usado.total)} de ${nf(r.cp)}`], ['Nodes, alojamentos e armazéns', `${nf(r.cp_usado.nodes)} + ${nf(r.cp_usado.alojamentos)} + ${nf(r.cp_usado.armazens)} CP`]] : r.cp ? [['CP para os nodes', nf(r.cp)]] : []),
    ['Alojamentos comprados', vagas(r.alojamentos) ? dizerVagas(vagas(r.alojamentos)) : 'Nenhum'],
    ...(r.busca?.testadas ? [['Combinações testadas', [nf(r.busca.testadas), ' de ', ...potencia(r.busca.possiveis), ' possíveis']]] : []),
    ['Qualidade', qualidade(r)]];
  const mudaram = [...new Set([...Object.keys(r.alojamentos || {}), ...Object.keys(J.personagem.alojamentos)])].some(k => (r.alojamentos?.[k] || 0) !== (J.personagem.alojamentos[k] || 0));
  const recalcular = acao('Calcular de novo com esses nodes', () => irPara('Otimizar'), { class: 'botao', hidden: true });
  const cortes = !v ? [el('p', { class: 'vazio' }, 'Nada foi cortado: o check "Só nodes que valem o CP" estava desligado, ou nenhum item pedia TODOS os nodes.')]
    : !v.cortados.length ? [el('p', { class: 'vazio' }, 'Todos os nodes dos itens em TODOS valem o CP que custam.')]
    : [tabela(['Node', 'O que dá por dia', 'CP a mais', 'Por que ficou de fora', ''], v.cortados.map(c => [
      el('strong', {}, c.nome), c.itens.map(i => `${i.nome}: ${nf(i.por_dia)}`).join(', '), { n: nf(c.cp) },
      c.motivo + (c.usado && !c.forcado ? ' Entrou mesmo assim, só pela prata.' : ''),
      caixa('forcar', 'Quero mesmo assim', p.viavel.forcados.includes(c.node), sim => {
        p.viavel.forcados = p.viavel.forcados.filter(n => n !== c.node);
        if (sim) p.viavel.forcados.push(c.node);
        recalcular.hidden = false;
        mudou();
      })])), recalcular];
  const semNode = v ? v.itens.filter(i => !i.mantidos).map(i => i.nome) : [];
  return [el('div', { class: 'resultado' },
    mudaram ? el('div', { class: 'placa mudou' }, el('p', {}, 'Os alojamentos em Meu personagem são diferentes dos que este império usou. Calcule de novo para ele servir para você.'), el('div', { class: 'acoes folga' }, acao('Calcular de novo', () => irPara('Otimizar'), { class: 'cheio' }))) : null,
    el('dl', { class: 'fatos' }, ...fatos.map(([k, x]) => el('div', {}, el('dt', {}, k), el('dd', {}, ...[x].flat())))),
    el('div', { class: 'acoes' },
      acao('Ver no Workerman', () => carregarImperio(J.nome), { class: 'cheio' }),
      acao('Criar guia de missões', () => criarGuia(J.nome)),
      el('a', { class: 'botao', href: '/relatorio/' + encodeURIComponent(J.nome), target: '_blank', rel: 'noopener' }, 'Abrir relatório'),
      acao('Abrir a pasta', () => api('jornada-pasta', { nome: J.nome }))),
    ...itensEArmazens(r.armazens),
    el('h2', {}, 'Metas'),
    r.metas.length ? tabela(['Material', 'Pedido por dia', 'Produz por dia', 'Meta'], r.metas.map(g => [el('span', {}, g.nome, g.escasso ? el('small', { class: 'dica' }, ' falta no mercado, tem prioridade') : null), { n: nf(g.pedido) }, { n: nf(g.produz) },
      el('span', { class: g.ok ? 'ganho' : 'perda' }, g.ok ? 'Atingida' : 'Faltou CP')]))
      : el('p', { class: 'vazio' }, r.foco ? 'Sem metas: todo o CP foi para o foco e para a prata.' : 'Sem metas: todo o CP foi para prata.'),
    ...(r.foco ? [el('h2', {}, `Materiais de ${NOME_FOCO[r.foco]}`), r.favorecidos.length ? tabela(['Material', 'Produz por dia', 'Receitas que usam'], r.favorecidos.map(m => [m.nome, { n: nf(m.por_dia) }, { n: nf(m.receitas) }]))
      : el('p', { class: 'vazio' }, 'Nenhum material dessa profissão entrou no império.')] : []),
    el('h2', {}, 'Nodes que ficaram de fora'),
    semNode.length ? el('p', {}, el('strong', {}, `Nenhum node vale a pena para: ${semNode.join(', ')}.`), ' Compre no mercado ou veja se dá para plantar em ', el('a', { href: '#cercas' }, 'Cercas'), '.') : null,
    ...cortes)];
}

const DESENHO = { Mochila: mochila, Ritmo: ritmo, Caravana: caravana, 'Império': imperio, Otimizar: otimizar, 'Armazéns': () => armazens(), Resultado: resultado };
