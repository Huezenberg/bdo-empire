'use strict';
/* Cercas and Lista de compras. Both ask for recipes and how many of each. */

/** The list of chosen recipes with an amount each. `dados.receitas` is {item: amount}. */
function listaQuantos(ul, dados, cartoes, rotulo, mudou) {
  const ids = Object.keys(dados.receitas);
  ul.replaceChildren(...ids.map(i => {
    const nome = cartoes.get(Number(i))?.nome || `Item ${i}`, id = `${ul.id}-${i}`;
    const campo = el('input', { id, inputmode: 'decimal', value: nf(dados.receitas[i], 2) });
    campo.addEventListener('input', () => {
      const n = ler(campo.value), bom = n > 0;
      campo.setAttribute('aria-invalid', String(!bom));
      if (bom) { dados.receitas[i] = n; mudou(); }
    });
    return el('li', {}, icone(i), el('label', { for: id }, nome), campo, el('span', { class: 'dica' }, rotulo),
      acao('Tirar', () => { delete dados.receitas[i]; listaQuantos(ul, dados, cartoes, rotulo, mudou); mudou(); }, { 'aria-label': `Tirar ${nome}` }));
  }));
}

/* ---------- Cercas ---------- */
let C, esperaCercas, vezCercas = 0;
const REFEICOES = { 9601: 300, 9609: 100, 1407: 20 }; // a day's worth to start from
async function abrirCercas() {
  if (C) return;
  const r = await api('cercas');
  C = { dados: { cercas: r.cercas, receitas: r.receitas, semente: r.semente, cidade: r.cidade }, op: r.opcoes, cartoes: new Map(r.itens.map(c => [c.item, c])) };
  $('#tipos-cerca').replaceChildren(...C.op.tipos.map(t => {
    const campo = el('input', { id: 'cerca-' + t.id, type: 'number', min: '0', max: String(t.max), value: String(C.dados.cercas[t.id]) });
    campo.addEventListener('input', () => { C.dados.cercas[t.id] = Math.min(Math.max(Math.trunc(Number(campo.value)) || 0, 0), t.max); mudouCercas(); });
    campo.addEventListener('change', () => { campo.value = C.dados.cercas[t.id]; });
    return el('div', { class: 'tipo-cerca' }, el('label', { for: campo.id }, t.nome, el('small', {}, `${t.espacos} espaços, ${t.nota}${t.max === 1 ? ', só uma' : ''}`)), campo);
  }));
  const escolher = (id, rotulo, itens, chave, ler_, dica) => {
    const s = el('select', { id }, ...itens.map(([v, t]) => el('option', { value: String(v), selected: v === (C.dados[chave] ?? '') }, t)));
    s.addEventListener('change', () => { C.dados[chave] = ler_(s.value); mudouCercas(); });
    return el('div', { class: 'campo' }, el('label', { for: id }, rotulo), s, el('p', { class: 'dica' }, dica));
  };
  $('#cercas-gostos').replaceChildren(
    escolher('cerca-semente', 'Semente', [['auto', 'A que rende mais'], ...C.op.sementes.map(s => [s.id, s.nome])], 'semente', v => v, 'Mude se você só tem um tipo.'),
    escolher('cerca-cidade', 'Cidade preferida', [['', 'Tanto faz'], ...C.op.cidades.map(c => [c.id, c.nome])], 'cidade', v => v ? Number(v) : null, 'Usada quando o clima dela é ideal para o cultivo.'));
  buscador($('#cercas-busca'), { id: 'busca-cerca', categorias: { '': 'Tudo', culinaria: 'Culinária', alquimia: 'Alquimia' }, marcado: i => i in C.dados.receitas, escolher: alternarCerca });
  desenharReceitasCerca();
  mudouCercas();
}
function alternarCerca(c) {
  C.cartoes.set(c.item, c);
  if (c.item in C.dados.receitas) delete C.dados.receitas[c.item]; else C.dados.receitas[c.item] = REFEICOES[c.item] || 100;
  desenharReceitasCerca();
  mudouCercas();
}
function desenharReceitasCerca() {
  listaQuantos($('#cercas-receitas'), C.dados, C.cartoes, 'por dia', () => { atalhosCerca(); mudouCercas(); });
  atalhosCerca();
}
function atalhosCerca() {
  const nomes = { 9601: 'Refeição de Balenos', 9609: 'Refeição de Valência', 1407: 'Harmonia de Edania' };
  $('#cercas-atalhos').replaceChildren(...Object.entries(nomes).filter(([i]) => !(i in C.dados.receitas))
    .map(([i, nome]) => acao('+ ' + nome, () => alternarCerca({ item: Number(i), nome, grau: 0 }), { class: 'botao' })));
}
function mudouCercas() {
  const n = Object.values(C.dados.cercas).reduce((a, b) => a + b, 0), demais = n > C.op.max;
  avisoEm($('#total-cercas'), demais ? `São ${n} cercas, e o jogo deixa ter até ${C.op.max} ao mesmo tempo.` : `${n} de ${C.op.max} cercas.`, demais);
  clearTimeout(esperaCercas);
  if (!demais) esperaCercas = setTimeout(planejarCercas, 600);
}
async function planejarCercas() {
  const minha = ++vezCercas, alvo = $('#plano-cercas'), n = Object.values(C.dados.cercas).some(Boolean), r = Object.keys(C.dados.receitas).length;
  try {
    const { custo } = await api('cercas', C.dados);
    if (J) J.cercas_cp = custo;
    if (!n || !r) {
      alvo.replaceChildren(el('div', { class: 'placa' }, el('h2', {}, 'Seu plano aparece aqui'), el('p', { class: 'vazio' }, !n ? 'Diga quantas cercas você tem de cada tipo.' : 'Escolha pelo menos um item para produzir.')));
      return;
    }
    if (!alvo.children.length || $('.vazio', alvo)) alvo.replaceChildren(el('p', { class: 'vazio' }, 'Calculando o plano...'));
    const p = await api('cercas-plano', C.dados);
    if (minha === vezCercas) alvo.replaceChildren(...desenharPlano(p));
  } catch (e) { if (minha === vezCercas) alvo.replaceChildren(el('p', { class: 'falha' }, frase(e))); }
}
const SVG = 'http://www.w3.org/2000/svg';
function forma(nome, props, ...filhos) {
  const e = document.createElementNS(SVG, nome);
  for (const [k, v] of Object.entries(props)) e.setAttribute(k, v);
  e.append(...filhos);
  return e;
}
const SEMENTES = { magica: 'Mágica', especial: 'Especial', alta: 'Alta qualidade', comum: 'Comum' };
/** The fence from above: five slots a row, each seed drawn over the slots it takes. */
function desenhoCerca(c) {
  const lado = 40, colunas = 5, linhas = Math.ceil(c.espacos / colunas), largura = Math.min(c.espacos, colunas) * lado, altura = linhas * lado;
  const svg = forma('svg', { viewBox: `-9 -9 ${largura + 18} ${altura + 18}`, width: largura + 18, height: altura + 18, class: 'cerca', role: 'img',
    'aria-label': `${c.tipo} com ${c.plantas.length} sementes de ${c.nome}` });
  svg.append(forma('rect', { x: -5, y: -5, width: largura + 10, height: altura + 10, class: 'moldura' }));
  for (let x = 0; x <= largura; x += lado / 2) for (const y of [-5, altura + 5]) svg.append(forma('rect', { x: x - 2, y: y - 4, width: 4, height: 8, class: 'estaca' }));
  let vaga = 0;
  for (const p of c.plantas) {
    const x = (vaga % colunas) * lado, y = Math.floor(vaga / colunas) * lado, w = Math.min(p.ocupa, colunas) * lado, m = p.ocupa > 1 ? 30 : 26;
    svg.append(forma('rect', { x: x + 2, y: y + 2, width: w - 4, height: lado - 4, class: 'canteiro ' + p.semente }),
      forma('image', { href: `/icone/${c.item}.webp`, x: x + w / 2 - m / 2, y: y + lado / 2 - m / 2, width: m, height: m }));
    vaga += p.ocupa;
  }
  return svg;
}
function desenharPlano(p) {
  if (!p.cultivos.length && !p.npc.length) return [el('div', { class: 'placa' }, el('h2', {}, 'Nada para plantar'), el('p', { class: 'vazio' }, 'Nenhum ingrediente dessas receitas dá para cultivar em cerca.'))];
  const cidades = new Map();
  for (const c of p.cercas) {
    const grupos = cidades.get(c.cidade) || cidades.set(c.cidade, new Map()).get(c.cidade);
    const chave = `${c.nome}/${c.espacos}/${c.colhe.map(x => x.nome).join()}`;
    (grupos.get(chave) || grupos.set(chave, []).get(chave)).push(c);
  }
  const partes = [...cidades].map(([cidade, grupos]) => el('section', { class: 'cidade' },
    el('h2', {}, `Perto de ${cidade}`),
    el('div', { class: 'cercas' }, ...[...grupos.values()].map(g => {
      const c = g[0], contas = {};
      for (const x of c.plantas) contas[x.semente] = (contas[x.semente] || 0) + 1;
      return el('article', {},
        el('h3', {}, `${g.length} ${g.length === 1 ? 'cerca' : 'cercas'} de ${c.nome}`),
        desenhoCerca(c),
        el('p', {}, `Em cada uma: ${Object.entries(contas).map(([s, n]) => `${n} ${n === 1 ? 'semente' : 'sementes'} ${{ magica: n === 1 ? 'mágica' : 'mágicas', especial: n === 1 ? 'especial' : 'especiais', alta: 'de alta qualidade', comum: n === 1 ? 'comum' : 'comuns' }[s]}`).join(' e ')}.`),
        el('p', { class: 'dica' }, `${[...new Set(g.map(x => x.tipo))].join(', ')}. Pronta em ${c.horas} horas.`),
        el('p', { class: 'dica' }, `Colheita de ${c.colhe.map(x => `${nf(x.por_dia * g.length)} ${x.nome}`).join(' e ')}.`),
        ...c.uso.map(u => el('p', { class: 'troca' }, u)));
    }))));
  const sobra = p.cultivos.filter(c => c.dias > 2).sort((a, b) => b.dias - a.dias);
  let troca = 0;
  const linhas = p.cultivos.map(c => {
    let texto;
    if (c.dias) texto = c.dias >= 1.05 ? `Uma colheita dura ${nf(c.dias, c.dias < 10 ? 1 : 0)} dias` : `Cobre ${nf(Math.min(c.dias, 1) * 100)}% do dia`;
    else if (c.ordem === 2) texto = `Compre ${c.compre}`;
    else if (sobra.length) texto = `Plante no lugar de ${sobra[troca++ % sobra.length].nome} em dias alternados`;
    else texto = c.de_node ? 'Pegue nos nodes' : 'Falta cerca para este';
    const h = c.cidades, bom = h.filter(x => x.horas === h[0].horas).slice(0, 3).map(x => x.nome).join(', ');
    return [el('span', {}, el('strong', {}, c.nome), c.no_lugar_de.length ? el('small', { class: 'dica' }, ` no lugar de ${c.no_lugar_de.join(' e ')}`) : null), { n: nf(c.precisa) }, c.mercado_dias == null ? 'Não sei' : !c.mercado_dias ? 'Em falta' : c.falta ? 'Não dá para um dia' : c.mercado_dias > 99 ? 'Tem de sobra' : `Dá para ${nf(c.mercado_dias)} ${Math.floor(c.mercado_dias) === 1 ? 'dia' : 'dias'}`, texto, `${bom}: ${h[0].horas} h`];
  });
  return [
    ...partes,
    p.mercado ? null : el('p', { class: 'aviso erro' }, 'O mercado não respondeu, então tratei tudo como se faltasse.'),
    p.cultivos.length ? el('section', { class: 'cidade' }, el('h2', {}, 'Cada ingrediente que dá para plantar'),
      tabela(['Ingrediente', 'Precisa por dia', 'Mercado', 'O que fazer', 'Melhores lugares'], linhas),
      el('p', { class: 'dica' }, 'Primeiro entram os que não se compra nem vêm de node. O cultivo leva 20, 21 ou 22 horas conforme a temperatura do lugar. As colheitas são médias medidas pela comunidade (BDFoundry), e as suas podem variar.'),
      el('p', { class: 'dica' }, 'As trocas seguem a tabela de substituição da comunidade: um especial ou de alta qualidade vale vários comuns na mesma receita, e o que passar do pedido se perde. A conta é feita por preparo.')) : null,
    p.npc.length ? el('section', { class: 'cidade' }, el('h2', {}, 'Compre no NPC, não plante'),
      tabela(['A receita pede', 'Precisa por dia', 'Compre', 'Preço de cada'], p.npc.map(n => [n.nome, { n: nf(n.precisa) }, n.compre, { n: n.preco ? nf(n.preco) : '–' }])),
      el('p', { class: 'dica' }, 'Na mesma receita, um legume serve no lugar de outro. O mesmo vale para frutas, flores e grãos.')) : null,
    p.npc_sem_resposta?.length ? el('p', { class: 'aviso' }, `Não consegui conferir se algum NPC vende: ${p.npc_sem_resposta.join(', ')}. Confira no jogo antes de plantar.`) : null,
    p.custo.cp ? el('p', { class: 'dica' }, `Estas cercas usam ${p.custo.cp} CP: ${p.custo.aluguel} de aluguel e ${p.custo.trabalhadores} para alojar os trabalhadores. A jornada desconta isso.`) : null,
  ].filter(Boolean);
}

/* ---------- Lista de compras ---------- */
let L;
async function abrirCompras() {
  if (!L) {
    const r = await api('compras');
    L = { receitas: r.receitas, lista: r.lista, jornada: r.jornada, cartoes: new Map(r.itens.map(c => [c.item, c])) };
    buscador($('#compras-busca'), {
      id: 'busca-compra', categorias: { '': 'Tudo', culinaria: 'Culinária', alquimia: 'Alquimia' }, marcado: i => i in L.receitas,
      escolher: c => {
        L.cartoes.set(c.item, c);
        if (c.item in L.receitas) delete L.receitas[c.item]; else L.receitas[c.item] = 100;
        quantosCompras();
      },
    });
    quantosCompras();
    if (L.lista) mostrarCompras();
  }
  const { jornadas } = await api('estado'), s = $('#compras-jornada'), antes = s.options.length ? s.value : L.jornada;
  s.replaceChildren(el('option', { value: '' }, 'Nenhuma'), ...jornadas.map(j => el('option', { value: j.nome, selected: j.nome === antes }, j.nome)));
}
function quantosCompras() { listaQuantos($('#compras-receitas'), L, L.cartoes, 'para fazer', () => {}); }
async function calcularCompras() {
  const b = $('#calcular-compras');
  b.disabled = true;
  avisar('#compras-aviso', 'Vendo os preços dos NPCs e do mercado...');
  try {
    L.jornada = $('#compras-jornada').value;
    L.lista = await api('compras', { receitas: L.receitas, jornada: L.jornada });
    avisar('#compras-aviso', '');
    mostrarCompras();
  } catch (e) { avisar('#compras-aviso', frase(e), true); }
  b.disabled = false;
}
const pouco = l => l.stock != null && l.stock < l.qty;
const ONDE = { npc: 'NPC', market: 'Mercado', unknown: 'Sem preço' };
function mostrarCompras() {
  const { buy, nodes, total } = L.lista, faltam = nodes.filter(n => !n.covered);
  const porNasMetas = acao(`Pôr os ${faltam.length} que faltam na jornada`, async () => {
    porNasMetas.disabled = true;
    try {
      const { plano } = J?.nome === L.jornada ? { plano: J.plano } : await api('jornada-abrir', { nome: L.jornada });
      for (const n of faltam) plano.extra[n.item] = 0.5;
      await api('jornada-salvar', { nome: L.jornada, plano });
      await calcularCompras();
      avisar('#compras-aviso', `Metade dos nodes desses materiais entrou na jornada ${L.jornada}. Calcule o império de novo.`);
    } catch (e) { avisar('#compras-aviso', frase(e), true); porNasMetas.disabled = false; }
  }, { class: 'botao' });
  $('#lista-compras').replaceChildren(
    el('section', {}, el('div', { class: 'com-acoes' }, el('h2', {}, 'Comprar'), el('div', { class: 'acoes' }, el('strong', { class: 'total-compras' }, `${nf(total)} de prata`), acao('Salvar em planilha', salvarPlanilha))),
      tabela(['Item', 'Quantidade', 'Onde', 'Preço de cada', 'Total'], buy.map(l => [l.nome, { n: nf(l.qty) }, pouco(l) ? el('span', { class: 'perda' }, l.stock ? `Mercado, só ${nf(l.stock)} à venda` : 'Mercado, em falta') : ONDE[l.source], { n: l.unit ? nf(l.unit) : '–' }, { n: l.unit ? nf(l.cost) : '–' }]))),
    ...(nodes.length ? [el('section', {}, el('h2', {}, 'Materiais que os nodes dão'),
      tabela(['Material', 'Quantidade', 'NPC vende', ...(L.jornada ? [`Em ${L.jornada}`] : [])], nodes.map(n => [n.nome, { n: nf(n.qty) }, n.npc_price ? `Sim, por ${nf(n.npc_price)}` : 'Não',
        ...(L.jornada ? [el('span', { class: n.covered ? 'ganho' : 'perda' }, n.covered ? 'Nas metas' : 'Fora das metas')] : [])])),
      L.jornada && faltam.length ? porNasMetas : null)] : []));
}
function salvarPlanilha() {
  const { buy, nodes, total } = L.lista, c = t => `"${String(t).replace(/"/g, '""')}"`;
  const linhas = [['Item', 'Quantidade', 'Onde', 'Preço de cada', 'Total'], ...buy.map(l => [l.nome, Math.round(l.qty), ONDE[l.source], l.unit || '', l.unit ? l.cost : '']),
    ['TOTAL', '', '', '', total], [], ['Material de node', 'Quantidade'], ...nodes.map(n => [n.nome, Math.round(n.qty)])];
  const a = el('a', { href: URL.createObjectURL(new Blob(['\ufeff' + linhas.map(l => l.map(c).join(';')).join('\r\n')], { type: 'text/csv' })), download: 'lista_de_compras.csv' });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
