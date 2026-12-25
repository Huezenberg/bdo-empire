'use strict';
/* The Armazéns step: where each worker delivers. The server counts slots and points; this draws. */
let A = null; // what the server last said about the open journey's warehouses
let vezA = 0; // only the answer to the last change is drawn
const organiza = e => e.modo === 'modelo' || e.modo === 'manual';
const espacosDe = n => `${nf(n)} ${n === 1 ? 'espaço' : 'espaços'}`;
const porDia = n => n == null ? '' : `${nf(n, n < 10 ? 1 : 0)} por dia`;

function armazens() {
  const lugar = el('div', { class: 'guarda' }, el('p', { class: 'dica' }, 'Contando os itens...'));
  const minha = J, vez = ++vezA;
  api('armazens', { nome: J.nome }).then(r => { if (J === minha && vez === vezA) { A = r; desenharArmazens(); } },
    e => lugar.replaceChildren(el('p', { class: 'aviso erro' }, frase(e))));
  return [lugar];
}
/** Save the choices with this change, and draw what they give. */
async function guardar(mudanca) {
  const minha = J, vez = ++vezA;
  Object.assign(A.escolha, mudanca);
  try {
    const r = await api('armazens-salvar', { nome: J.nome, escolha: A.escolha });
    if (J !== minha) return;
    J.resultado = r.resultado;
    if (vez !== vezA) return;
    A = r;
    desenharArmazens();
  } catch (e) { avisar('#etapa-aviso', frase(e), true); }
}
function desenharArmazens() {
  const lugar = $('#etapa .guarda');
  if (!lugar) return;
  const foco = document.activeElement?.id, abertos = new Set([...lugar.querySelectorAll('details[open]')].map(d => d.id));
  const rolagem = $('#tela-jornada').scrollTop, listas = Object.fromEntries([...lugar.querySelectorAll('.lista-longa')].map(l => [l.id, l.scrollTop]));
  const e = A.escolha;
  lugar.replaceChildren(...[
    fraseUnicos(A.unicos),
    el('h2', {}, 'O que fazer com os armazéns?'),
    caminhos(),
    A.faltam ? avisoCP() : null,
    A.ajuste ? ajustado() : null,
    ...(e.modo === 'ignorar' ? ignorado() : organiza(e) ? esquema() : [el('p', { class: 'dica' }, 'Por enquanto, cada trabalhador entrega onde há espaço sem gastar CP. Escolha um caminho acima para mudar, ou continue assim.')]),
    ...(e.modo === 'ignorar' ? [] : estantes()),
    ...(e.modo === 'manual' ? porItem() : []),
  ].filter(Boolean));
  for (const d of lugar.querySelectorAll('details')) if (abertos.has(d.id)) d.open = true;
  for (const [id, y] of Object.entries(listas)) { const l = document.getElementById(id); if (l) l.scrollTop = y; }
  $('#tela-jornada').scrollTop = rolagem;
  if (foco) document.getElementById(foco)?.focus({ preventScroll: true });
}
function fraseUnicos(u) {
  return el('div', {}, el('p', { class: 'unicos' }, 'Com este plano, você vai obter ', el('strong', {}, `${nf(u.total)} itens únicos`), ` dos nodes, dos ${nf(u.existem)} que existem.`),
    el('p', { class: 'dica' }, u.grupos.map(g => `${g.nome}: ${nf(g.itens)}`).join(' · ')));
}
const CAMINHOS = {
  modelo: ['Usar um modelo', 'Escolha um esquema pronto, ou um que você salvou.'],
  manual: ['Configurar manualmente', 'Escolha o armazém de cada grupo, item ou trabalhador.'],
  ignorar: ['Ignorar armazéns e focar só nos recursos', 'Nenhum CP vai para armazém. O espaço no jogo fica por sua conta.'],
};
function caminhos() {
  return el('div', { class: 'focos' }, ...Object.entries(CAMINHOS).map(([id, [nome, texto]]) => {
    const b = acao('', () => guardar({ modo: A.escolha.modo === id ? null : id }), { class: 'foco', id: 'caminho-' + id, 'aria-pressed': String(A.escolha.modo === id) });
    b.append(el('strong', {}, nome), el('span', {}, texto));
    return b;
  }));
}
/** A select with every warehouse, by territory. `vazio` names the choice of none. */
function cidade(id, rotulo, atual, vazio, mudar) {
  const s = el('select', { id, 'aria-label': rotulo }, el('option', { value: '' }, vazio),
    ...A.cidades.map(r => el('optgroup', { label: r.regiao }, ...r.cidades.map(c => el('option', { value: c.id, selected: c.id === atual }, c.nome)))));
  s.addEventListener('change', () => mudar(s.value));
  return s;
}
function quantidade(id, rotulo, valor, mudar) {
  const i = el('input', { id, inputmode: 'numeric', placeholder: '0', value: valor ? nf(valor) : '', 'aria-label': rotulo });
  i.addEventListener('change', () => {
    const n = ler(i.value) || 0;
    if (Number.isInteger(n) && n >= 0) mudar(n); else i.setAttribute('aria-invalid', 'true');
  });
  return i;
}

/* ---------- not enough points ---------- */
function saida(titulo, texto, ...acoes) {
  return el('div', { class: 'saida' }, el('h3', {}, titulo), el('p', { class: 'dica' }, texto), el('div', { class: 'acoes' }, ...acoes));
}
function avisoCP() {
  const s = A.saidas, p = s?.perolas;
  if (!s) return null;
  const outra = cidade('saida-cidade', 'Cidade que recebe o que não couber', A.escolha.reserva || s.cidades[0]?.id, 'A mais barata', () => {});
  return el('section', { class: 'placa', id: 'aviso-cp', role: 'alert' },
    el('h2', {}, `Faltam ${nf(A.faltam)} CP para estes armazéns`),
    el('p', {}, `O império já usa os seus pontos em nodes e alojamentos. Com esta organização, ele precisaria de ${nf(A.cp.total)} CP, e você pediu ${nf(A.limite)}. Nada muda até você decidir: enquanto isso, o Workerman e o guia continuam com as entregas do cálculo.`),
    saida('Guardar em outra cidade', `Quando os espaços grátis acabarem, o resto vai para a cidade escolhida. Não gasta CP. Cidades com mais espaço livre: ${s.cidades.map(c => `${c.nome} (${nf(c.livres)})`).join(', ')}.`,
      outra, acao('Guardar o resto lá', () => guardar({ reserva: outra.value, gratis: true }), { class: 'cheio' })),
    saida('Resolver com pérolas', p ? `Para manter tudo como está, compre ${p.cidades.map(c => `${espacosDe(c.espacos)} em ${c.nome}`).join(' e ')}. Você também pode ignorar os armazéns e cuidar do espaço no jogo.` : 'Nem com pérolas esta organização cabe. Você pode ignorar os armazéns e cuidar do espaço no jogo.',
      p ? acao(`Vou comprar ${espacosDe(p.espacos)}`, () => guardar({ perolas: p.limite })) : null, acao('Ignorar armazéns', () => guardar({ modo: 'ignorar' }))),
    saida('Tirar nodes do império', 'O programa tira os nodes que rendem menos até liberar o CP que falta. É a saída que custa prata, então compare com as outras antes.',
      acao('Ver o que sairia', async b => {
        b.disabled = true;
        try { mostrarPrevia((await api('armazens-ajustar', { nome: J.nome })).previa); } catch (e) { $('#previa').replaceChildren(el('p', { class: 'aviso erro' }, frase(e))); }
        b.disabled = false;
      }, { disabled: !A.sabe }), A.sabe ? null : el('span', { class: 'dica' }, 'Este império é de uma versão anterior. Calcule de novo para usar esta saída.')),
    el('div', { id: 'previa', role: 'status' }));
}
function perdas(a) {
  return [el('ul', {}, ...a.nodes.map(n => el('li', {}, `${n.nome}: ${nf(n.prata)} de prata por dia`))),
    a.itens.length ? el('p', {}, `Você deixa de receber: ${a.itens.join(', ')}.`) : el('p', {}, 'Nenhum item deixa de vir: outros nodes trazem os mesmos.'),
    a.metas.length ? el('p', { class: 'perda' }, `Metas que deixam de ser cumpridas: ${a.metas.join(', ')}.`) : null].filter(Boolean);
}
function mostrarPrevia(a) {
  $('#previa').replaceChildren(el('h3', {}, `${a.nodes.length === 1 ? 'Sai 1 node' : `Saem ${nf(a.nodes.length)} nodes`} e ${nf(a.prata)} de prata por dia (${nf(a.parte * 100, 1)}%)`), ...perdas(a),
    el('div', { class: 'acoes' }, acao('Tirar estes nodes', async b => {
      b.disabled = true;
      try {
        await api('armazens-ajustar', { nome: J.nome, confirmar: true });
        A.escolha.ajuste = true; // the server keeps its own list
        await guardar({});
      } catch (e) { b.disabled = false; avisar('#etapa-aviso', frase(e), true); }
    }), acao('Deixar como está', () => $('#previa').replaceChildren())));
}
function ajustado() {
  const a = A.ajuste;
  return el('section', { class: 'placa' }, el('h2', {}, `Império ajustado: ${a.nodes.length === 1 ? '1 node saiu' : `${nf(a.nodes.length)} nodes saíram`}`),
    el('p', {}, `Rende ${nf(a.prata)} de prata a menos por dia (${nf(a.parte * 100, 1)}%).`), ...perdas(a),
    el('div', { class: 'acoes' }, acao('Desfazer o ajuste', () => guardar({ ajuste: null }))));
}
function ignorado() {
  return [el('p', {}, 'O programa não conta mais os espaços. No Workerman, os armazéns aparecem com o espaço que for preciso, sem gastar CP.'),
    A.guardou ? el('p', { class: 'dica' }, `Este cálculo tinha guardado ${nf(A.guardou)} CP para armazéns. Calcule de novo se quiser usar em nodes. `, acao('Ir para Otimizar', () => irPara('Otimizar'), { class: 'ligacao' })) : null].filter(Boolean);
}

/* ---------- the scheme ---------- */
const JUNTO = { oficina: '1420', culinaria: '32', alquimia: '735', resto: '77' };
const NADA = { itens: {}, nodes: {}, reserva: '', gratis: false };
function modelos() {
  const onde = cidade('modelo-cidade', 'Armazém para tudo', '1420', 'Escolher', () => {});
  const nomes = Object.keys(A.modelos);
  const usar = m => guardar({ ...structuredClone(NADA), ...structuredClone(m) });
  return el('div', { class: 'guarda' },
    el('div', { class: 'acoes' }, acao('Tudo num armazém', () => { if (onde.value) usar({ grupos: Object.fromEntries(A.grupos.map(g => [g.id, onde.value])) }); }), onde),
    el('div', { class: 'acoes' }, acao('Um armazém por grupo', () => usar({ grupos: { ...JUNTO } })), acao('Onde for mais barato', () => usar({ grupos: Object.fromEntries(A.grupos.map(g => [g.id, ''])) }))),
    nomes.length ? el('div', { class: 'acoes' }, el('span', { class: 'dica' }, 'Salvos por você:'), ...nomes.flatMap(n => [acao(n, () => usar(A.modelos[n])),
      acao('Excluir', () => salvarModelo(n, null), { 'aria-label': `Excluir o modelo ${n}` })])) : null);
}
async function salvarModelo(nome, modelo) {
  try {
    A.modelos = (await api('armazens-modelo', { nome, modelo })).modelos;
    desenharArmazens();
    avisar('#etapa-aviso', modelo ? 'Modelo salvo. Ele aparece em todas as jornadas.' : 'Modelo excluído.');
  } catch (e) { avisar('#etapa-aviso', frase(e), true); }
}
const DICAS = {
  oficina: 'Cristais, pós, fios, algodão e arroz. A Oficina Real só usa o armazém da Avenida Yukjo.',
  culinaria: 'Materiais das receitas de culinária.',
  alquimia: 'Materiais das receitas de alquimia.',
  resto: 'Madeiras, minérios e o que as outras não usam.',
};
function esquema() {
  const e = A.escolha, ordem = [...e.ordem, 'resto'], nomes = Object.fromEntries(A.grupos.map(g => [g.id, g.nome]));
  const linhas = ordem.map((g, i) => el('tr', {},
    el('td', { class: 'subir' }, i && g !== 'resto' ? acao('↑', () => {
      const nova = [...e.ordem];
      nova.splice(i - 1, 2, nova[i], nova[i - 1]);
      guardar({ ordem: nova });
    }, { 'aria-label': `Dar prioridade a ${nomes[g]}`, title: 'Dar prioridade', class: 'botao' }) : null),
    el('th', { scope: 'row' }, nomes[g], el('small', {}, DICAS[g])),
    el('td', {}, cidade('grupo-' + g, `Armazém de ${nomes[g]}`, e.grupos[g], 'Onde for mais barato', v => guardar({ grupos: { ...e.grupos, [g]: v } })))));
  const nome = el('input', { id: 'nome-modelo', placeholder: 'ex.: Tudo em Yukjo', maxlength: '40', 'aria-label': 'Nome do modelo' });
  const sem = A.sem_perolas, comprar = A.armazens.filter(a => a.comprar);
  return [
    e.modo === 'modelo' ? modelos() : null,
    el('h2', {}, 'Cada grupo no seu armazém'),
    el('div', { class: 'duas-colunas' },
      el('div', {}, el('table', { class: 'grupos-itens' }, el('tbody', {}, ...linhas)),
        el('p', { class: 'dica' }, 'Um item usado em dois grupos fica com o que está mais acima. Cada trabalhador entrega tudo num armazém só: ele vai para o do item que mais traz.')),
      el('div', { class: 'guarda' },
        el('div', { class: 'campo' }, el('label', { for: 'reserva' }, 'Quando não couber, mandar para'), cidade('reserva', 'Segunda cidade', e.reserva, 'Onde for mais barato', v => guardar({ reserva: v }))),
        caixa('gratis', 'Usar só espaços que não gastam CP', e.gratis, v => guardar({ gratis: v }), 'Em vez de alugar casas, o que não couber vai para a segunda cidade.'),
        el('div', { class: 'campo' }, el('label', { for: 'perolas' }, 'Você quer gastar pérolas para aumentar armazéns?'), quantidade('perolas', 'Espaços que aceita comprar', e.perolas, n => guardar({ perolas: Math.min(n, 2000) })),
          el('p', { class: 'dica' }, 'Digite quantos espaços aceita comprar. Em branco, o programa não conta com pérolas.'),
          sem ? el('p', { class: 'dica' }, `Com pérolas: ${comprar.length ? comprar.map(a => `${espacosDe(a.comprar)} em ${a.nome}`).join(', ') : 'não precisa comprar nada'}, e ${nf(A.cp.armazens)} CP em armazéns. Sem pérolas: ${nf(sem.cp)} CP${sem.desviados ? `, e ${nf(sem.desviados)} trabalhadores entregariam em outra cidade` : ''}.`) : null))),
    A.desviados.length ? el('details', { id: 'd-desviados' }, el('summary', {}, `${A.desviados.length === 1 ? '1 trabalhador não coube' : `${nf(A.desviados.length)} trabalhadores não couberam`} no armazém escolhido`),
      A.caberia.length ? el('p', { class: 'dica' }, `Para caber tudo, faltam ${A.caberia.map(c => `${espacosDe(c.espacos)} em ${c.nome}`).join(' e ')}.`) : null,
      el('div', { class: 'lista-longa', id: 'l-desviados' }, tabela(['Node', 'Iria para', 'Vai para'], A.desviados.map(d => [d.nome, d.queria, d.em])))) : null,
    el('div', { class: 'acoes' }, nome, acao('Salvar como modelo', () => { if (nome.value.trim()) salvarModelo(nome.value, A.escolha); else nome.focus(); })),
  ].filter(Boolean);
}

/* ---------- the count ---------- */
function linhaDeItem(i) {
  return `${i.nome}${i.dia ? `, ${porDia(i.dia)}` : ''}${i.deveria ? ` (deveria ir para ${i.deveria})` : ''}`;
}
function tabelaDeArmazens(lista, ocupados) {
  return el('div', { class: 'estantes' }, tabela(['Armazém', 'Espaços usados', ...(ocupados ? ['Já tem os 192', 'Já ocupados por você'] : []), 'CP', 'Comprar', 'O que chega'], lista.map(a => [
    el('strong', {}, a.nome),
    el('span', {}, `${nf(a.usados)} de ${nf(a.espacos)}`, el('meter', { min: '0', max: String(a.espacos), value: String(a.usados), 'aria-label': `${a.nome}: ${a.usados} de ${a.espacos} espaços` })),
    ...(ocupados ? [completo(a), quantidade('ocupado-' + a.id, `Espaços já ocupados em ${a.nome}`, A.escolha.ocupados[a.id], n => guardar({ ocupados: { ...A.escolha.ocupados, [a.id]: Math.min(n, 192) } }))] : []),
    { n: nf(a.cp) }, { n: a.comprar ? nf(a.comprar) : '' },
    el('details', { id: 'd-armazem-' + a.id }, el('summary', {}, `${nf(a.tipos)} ${a.tipos === 1 ? 'item' : 'itens'}${a.itens.some(i => i.deveria) ? `, ${nf(a.itens.filter(i => i.deveria).length)} fora do lugar` : ''}`), el('ul', {}, ...a.itens.map(i => el('li', {}, linhaDeItem(i))))),
  ])));
}
/** The same mark as in Meu personagem, so it holds for every journey. */
function completo(a) {
  const c = el('input', { type: 'checkbox', id: 'completo-' + a.id, checked: A.completos.includes(a.id), 'aria-label': `${a.nome} já tem os 192 espaços` });
  c.addEventListener('change', async () => {
    try {
      await api('armazens-completo', { nome: J.nome, cidade: a.id, sim: c.checked });
      const la = $(`[data-completo="${a.id}"]`); // Meu personagem may be drawn already, and saves what it shows
      if (la) { la.checked = c.checked; travarEspacos(); }
      if (P) P.armazens_max = c.checked ? [...P.armazens_max, a.id] : P.armazens_max.filter(i => i !== a.id);
      await guardar({});
    } catch (e) { avisar('#etapa-aviso', frase(e), true); }
  });
  return c;
}
function estantes() {
  return [el('h2', {}, 'Contagem dos armazéns'),
    el('p', { class: 'dica' }, `CP usado: ${nf(A.cp.total)} de ${nf(A.limite)}, sendo ${nf(A.cp.armazens)} em armazéns. Uma cidade tem no máximo 192 espaços. Um item que já está no armazém não ocupa outro, e a conta deixa sempre 1 espaço livre.`),
    tabelaDeArmazens(A.armazens, organiza(A.escolha))];
}

/* ---------- one by one ---------- */
const fixos = o => { const n = Object.keys(o).length; return n ? `(${nf(n)} ${n === 1 ? 'fixado' : 'fixados'})` : ''; };
function porItem() {
  const e = A.escolha, fixar = (campo, chave, v) => {
    const novo = { ...e[campo] };
    if (v) novo[chave] = v; else delete novo[chave];
    guardar({ [campo]: novo });
  };
  const itens = el('details', { id: 'd-itens' }, el('summary', {}, `Escolher por item ${fixos(e.itens)}`));
  const gente = el('details', { id: 'd-trabalhadores' }, el('summary', {}, `Escolher por trabalhador ${fixos(e.nodes)}`));
  // hundreds of lists: drawn only when opened
  const aoAbrir = (d, desenhar) => d.addEventListener('toggle', () => { if (d.open && d.children.length === 1) d.append(...desenhar()); });
  aoAbrir(itens, () => [el('p', { class: 'dica' }, 'O trabalhador que traz um item fixado vai para o armazém dele, com tudo o que traz.'),
    el('div', { class: 'lista-longa', id: 'l-itens' }, tabela(['Item', 'Por dia', 'Está indo para', 'Fixar em'], A.itens.map(i => [i.nome, { n: i.dia == null ? '' : nf(i.dia, i.dia < 10 ? 1 : 0) }, i.em.join(', '),
      cidade('item-' + i.item, `Armazém de ${i.nome}`, e.itens[i.item], 'Seguir o grupo', v => fixar('itens', i.item, v))])))]);
  aoAbrir(gente, () => [el('div', { class: 'lista-longa', id: 'l-trabalhadores' }, tabela(['Node', 'Traz', 'Está indo para', 'Fixar em'], A.trabalhadores.map(t => [el('span', {}, t.nome, el('small', { class: 'dica' }, ` de ${t.cidade}`)), t.itens.join(', '), t.em,
    cidade('node-' + t.node, `Armazém de ${t.nome}`, e.nodes[t.node], 'Seguir os itens', v => fixar('nodes', t.node, v))])))]);
  return [el('h2', {}, 'Um por um'), itens, gente];
}

/* ---------- in the result ---------- */
function itensEArmazens(a) {
  if (!a) return [];
  return [el('h2', {}, 'Itens e armazéns'), fraseUnicos(a.unicos),
    a.pendente ? el('p', { class: 'perda' }, `Os armazéns que você escolheu passam ${nf(a.pendente)} CP do limite. Até você resolver, o império segue com as entregas do cálculo. `, acao('Resolver em Armazéns', () => irPara('Armazéns'), { class: 'ligacao' })) : null,
    a.modo === 'ignorar' ? el('p', { class: 'dica' }, 'Você escolheu ignorar os armazéns: o espaço no jogo fica por sua conta.') : tabelaDeArmazens(a.armazens, false)].filter(Boolean);
}
