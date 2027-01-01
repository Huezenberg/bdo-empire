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
const OBJETIVOS = {
  receitas: ['Abastecer minhas receitas', 'Planta o que as suas refeições e poções usam.'],
  contribuicao: ['Ganhar contribuição', 'Planta sementes mágicas para trocar por EXP de contribuição.'],
  ambos: ['Os dois', 'Primeiro as receitas. As cercas que sobram vão para contribuição.'],
};
async function abrirCercas() {
  if (C) return;
  const r = await api('cercas'), { opcoes, itens, custo, ...dados } = r;
  C = { dados, op: opcoes, cartoes: new Map(itens.map(c => [c.item, c])), feito: false };
  $('#tipos-cerca').replaceChildren(...C.op.tipos.map(t => {
    const campo = el('input', { id: 'cerca-' + t.id, type: 'number', min: '0', max: String(t.max), value: String(C.dados.cercas[t.id]) });
    campo.addEventListener('input', () => { C.dados.cercas[t.id] = Math.min(Math.max(Math.trunc(Number(campo.value)) || 0, 0), t.max); mudouCercas(); });
    campo.addEventListener('change', () => { campo.value = C.dados.cercas[t.id]; });
    return el('div', { class: 'tipo-cerca' }, icone(t.item), el('label', { for: campo.id }, t.nome, el('small', {}, `${t.espacos} espaços, ${t.nota}`)), campo);
  }));
  $('#cercas-objetivo').replaceChildren(...Object.entries(OBJETIVOS).map(([id, [nome, texto]]) => {
    const b = acao('', () => { C.dados.objetivo = id; desenharObjetivo(); mudouCercas(); }, { class: 'foco', 'data-objetivo': id });
    b.append(el('strong', {}, nome), el('span', {}, texto));
    return b;
  }));
  const escolher = (id, rotulo, itens, chave, ler_, dica) => {
    const s = el('select', { id }, ...itens.map(([v, t]) => el('option', { value: String(v), selected: v === (C.dados[chave] ?? '') }, t)));
    s.addEventListener('change', () => { C.dados[chave] = ler_(s.value); mudouCercas(); });
    return el('div', { class: 'campo', id: 'campo-' + id }, el('label', { for: id }, rotulo), s, el('p', { class: 'dica' }, dica));
  };
  $('#cercas-gostos').replaceChildren(
    escolher('cerca-magica', 'Semente para contribuição', C.op.magicas.map(s => [s.id, s.nome]), 'magica', Number, 'Conto as mesmas folhas para qualquer uma. Escolha a que você tem.'),
    escolher('cerca-semente', 'Semente para as receitas', [['auto', 'A que rende mais'], ...C.op.sementes.map(s => [s.id, s.nome])], 'semente', v => v, 'Mude se você só tem um tipo.'),
    escolher('cerca-cidade', 'Cidade preferida', [['', 'Tanto faz'], ...C.op.cidades.map(c => [c.id, c.nome])], 'cidade', v => v ? Number(v) : null, 'Usada quando o clima dela é ideal para o cultivo.'));
  $('#cercas-quanto').replaceChildren(caixa('sei-quanto', 'Quero dizer quantas faço por dia', C.dados.sei_quanto, sim => { C.dados.sei_quanto = sim; desenharReceitasCerca(); mudouCercas(); },
    'Sem isso, conto uma rotina comum para cada receita.'));
  buscador($('#cercas-busca'), { id: 'busca-cerca', categorias: { '': 'Tudo', culinaria: 'Culinária', alquimia: 'Alquimia' }, marcado: i => i in C.dados.receitas, escolher: alternarCerca });
  desenharObjetivo();
  desenharReceitasCerca();
  contarCercas();
  esperandoCalculo();
}
function desenharObjetivo() {
  const o = C.dados.objetivo;
  for (const b of document.querySelectorAll('#cercas-objetivo .foco')) b.setAttribute('aria-pressed', String(b.dataset.objetivo === o));
  $('#cercas-o-que').hidden = $('#cercas-quanto').hidden = $('#campo-cerca-semente').hidden = o === 'contribuicao';
  $('#campo-cerca-magica').hidden = o === 'receitas';
}
function alternarCerca(c) {
  C.cartoes.set(c.item, c);
  if (c.item in C.dados.receitas) delete C.dados.receitas[c.item]; else C.dados.receitas[c.item] = C.op.tipico[c.item] || C.op.tipico_outro;
  desenharReceitasCerca();
  mudouCercas();
}
function desenharReceitasCerca() {
  const ul = $('#cercas-receitas'), { receitas, sei_quanto } = C.dados;
  if (sei_quanto) listaQuantos(ul, C.dados, C.cartoes, 'por dia', () => { atalhosCerca(); mudouCercas(); });
  else ul.replaceChildren(...Object.keys(receitas).map(i => {
    const nome = C.cartoes.get(Number(i))?.nome || `Item ${i}`;
    return el('li', { class: 'so-nome' }, icone(i), el('span', {}, nome), acao('Tirar', () => { delete receitas[i]; desenharReceitasCerca(); mudouCercas(); }, { 'aria-label': `Tirar ${nome}` }));
  }));
  atalhosCerca();
}
function atalhosCerca() {
  const nomes = { 9601: 'Refeição de Balenos', 9609: 'Refeição de Valência', 1407: 'Harmonia de Edania' };
  $('#cercas-atalhos').replaceChildren(...Object.entries(nomes).filter(([i]) => !(i in C.dados.receitas))
    .map(([i, nome]) => acao('+ ' + nome, () => alternarCerca({ item: Number(i), nome, grau: 0 }), { class: 'botao' })));
}
/** How many fences there are, and whether the game allows them. */
function contarCercas() {
  const c = C.dados.cercas, n = Object.values(c).reduce((a, b) => a + b, 0), { tipos, max } = C.op.pagas, pagas = tipos.reduce((a, t) => a + c[t], 0);
  const erro = n > C.op.max ? `São ${n} cercas, e o jogo deixa ter até ${C.op.max} ao mesmo tempo.`
    : pagas > max ? `São ${pagas} cercas da Abundância, e o jogo deixa ter até ${max}, contando as Resistentes.` : '';
  avisoEm($('#total-cercas'), erro || `${n} de ${C.op.max} cercas.`, !!erro);
  return erro ? 0 : n;
}
/** What is missing before calculating, or ''. */
function faltaNasCercas() {
  if (!contarCercas()) return 'Diga quantas cercas você tem de cada tipo.';
  return C.dados.objetivo !== 'contribuicao' && !Object.keys(C.dados.receitas).length ? 'Escolha pelo menos um item para produzir.' : '';
}
function esperandoCalculo() {
  const falta = faltaNasCercas();
  avisoEm($('#cercas-aviso'), falta || (C.feito ? 'Você mudou algo. Clique em Calcular para atualizar o plano.' : ''));
  $('#calcular-cercas').disabled = !!falta;
  $('#plano-cercas').classList.toggle('velho', C.feito);
  if (!C.feito) $('#plano-cercas').replaceChildren(el('div', { class: 'placa' }, el('h2', {}, 'Seu plano aparece aqui'), el('p', { class: 'vazio' }, falta || 'Clique em Calcular quando terminar.')));
}
/** Choices are saved as they change; the plan waits for the button. */
function mudouCercas() {
  vezCercas++; // a plan still being made is for the old choices
  $('#calcular-cercas').textContent = 'Calcular';
  esperandoCalculo();
  clearTimeout(esperaCercas);
  if (contarCercas() || !Object.values(C.dados.cercas).some(Boolean)) esperaCercas = setTimeout(() => salvarCercas().catch(e => avisoEm($('#cercas-aviso'), frase(e), true)), 600);
}
async function salvarCercas() {
  clearTimeout(esperaCercas);
  const { custo } = await api('cercas', C.dados);
  if (J) J.cercas_cp = custo;
}
async function planejarCercas() {
  if (faltaNasCercas()) return esperandoCalculo();
  const minha = ++vezCercas, botao = $('#calcular-cercas'), alvo = $('#plano-cercas');
  botao.disabled = true;
  botao.textContent = 'Calculando...';
  avisoEm($('#cercas-aviso'), C.dados.objetivo === 'contribuicao' ? '' : 'Vendo os preços e o estoque do mercado. Leva alguns segundos.');
  try {
    await gravarPendente();
    await salvarCercas();
    const p = await api('cercas-plano', C.dados);
    if (minha !== vezCercas) return;
    C.feito = true;
    alvo.classList.remove('velho');
    alvo.replaceChildren(...desenharPlano(p));
    avisoEm($('#cercas-aviso'), '');
    alvo.scrollIntoView();
  } catch (e) { if (minha === vezCercas) avisoEm($('#cercas-aviso'), frase(e), true); }
  if (minha === vezCercas) { botao.disabled = false; botao.textContent = 'Calcular'; }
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
/** What the leaves bring, and what to do with them. */
function planoContribuicao(g) {
  if (!g.sementes) return el('div', { class: 'placa' }, el('h2', {}, 'Contribuição'), el('p', {}, g.pequenas ? 'As cercas que sobram são pequenas demais: cada semente mágica ocupa 5 espaços.' : 'As receitas usam todas as cercas, então não sobra nenhuma para contribuição.'));
  const pontos = g.exp_ponto && g.exp / g.exp_ponto;
  return el('div', { class: 'placa' },
    el('h2', {}, `Cerca de ${nf(g.exp)} de EXP de contribuição por colheita`),
    !g.cp ? el('p', {}, 'Preencha os seus CP em ', el('a', { href: '#personagem' }, 'Meu personagem'), ' para ver quantos pontos isso dá.')
      : !pontos ? null : el('p', {}, pontos >= 1 ? `Com os seus ${nf(g.cp)} CP, são uns ${nf(pontos, pontos < 10 ? 1 : 0)} pontos por colheita.` : `Com os seus ${nf(g.cp)} CP, 1 ponto leva umas ${nf(Math.ceil(1 / pontos))} colheitas.`),
    el('ol', { class: 'fazer' },
      el('li', {}, `Plante ${g.sementes} ${g.sementes === 1 ? 'unidade' : 'unidades'} de ${g.semente} perto de ${g.cidade}. Lá ela fica pronta em ${g.horas} horas, então dá para colher uma vez por dia.`),
      el('li', {}, el('strong', {}, 'Colha com F5, não com a colheita normal.'), ` São umas ${nf(g.folhas)} Folhas Rosas no total.`),
      el('li', {}, 'Guarde as sementes mágicas que voltarem e plante de novo.'),
      el('li', {}, `Troque as folhas com a NPC Liana, nas cidades: cada ${g.troca[0]} valem ${g.troca[1]} de EXP de contribuição.`)),
    el('p', { class: 'dica' }, `Outros lugares com ${g.horas} horas: ${g.cidades.filter(c => c !== g.cidade).join(', ')}.`),
    g.pequenas ? el('p', { class: 'dica' }, `Deixei de fora ${g.pequenas} ${g.pequenas === 1 ? 'cerca pequena' : 'cercas pequenas'}: cada semente mágica ocupa 5 espaços.`) : null,
    el('p', { class: 'dica' }, 'O número de folhas é uma média estimada com medidas da comunidade, e varia a cada colheita.'));
}
/** For how many of each recipe one round of harvests is enough. */
function planoReceitas(p) {
  const da = p.receitas.filter(r => r.colheita >= 1), faltou = p.cultivos.filter(c => c.ordem < 2 && !c.dias).map(c => c.nome);
  return el('div', { class: 'placa' },
    el('h2', {}, da.length ? 'O que uma colheita rende' : 'Plante em rodízio'),
    ...da.map(r => el('p', {}, el('strong', {}, `Cerca de ${nf(Number(r.colheita.toPrecision(2)))}`), ` ${r.nome}`)),
    da.length > 1 ? el('p', { class: 'dica' }, 'Dá para fazer todas essas quantidades, não uma ou outra.') : null,
    faltou.length ? el('p', {}, `Faltou cerca para: ${faltou.join(', ')}. Plante no próximo dia, no lugar de um que já rendeu bastante.`) : null,
    el('p', { class: 'dica' }, 'É a conta dos ingredientes de cerca mais difíceis de conseguir. O resto vem do mercado, de NPC ou dos nodes.'),
    C.dados.sei_quanto ? null : el('p', { class: 'dica' }, `Contei uma rotina de ${p.receitas.map(r => `${nf(r.por_dia)} ${r.nome}`).join(', ')} por dia. Para usar outra, abra Ajustes.`));
}
function desenharPlano(p) {
  if (!p.contribuicao && !p.cultivos.length && !p.npc.length) return [el('div', { class: 'placa' }, el('h2', {}, 'Nada para plantar'), el('p', { class: 'vazio' }, 'Nenhum ingrediente dessas receitas dá para cultivar em cerca.'))];
  const cidades = new Map();
  for (const c of p.cercas) {
    const grupos = cidades.get(c.cidade) || cidades.set(c.cidade, new Map()).get(c.cidade);
    const chave = `${!!c.contribuicao}/${c.nome}/${c.espacos}/${c.colhe.map(x => x.nome).join()}`;
    (grupos.get(chave) || grupos.set(chave, []).get(chave)).push(c);
  }
  const onde = new Map(p.cercas.filter(c => !c.contribuicao).map(c => [c.nome, c.cidade])), preferida = C.op.cidades.find(c => c.id === C.dados.cidade)?.nome;
  const partes = [...cidades].map(([cidade, grupos]) => el('section', { class: 'cidade' },
    el('h2', {}, `Perto de ${cidade}`),
    cidade === preferida ? el('p', { class: 'dica' }, 'É a sua cidade preferida, escolhida em Ajustes, e o tempo aqui é o melhor possível para estes cultivos. Outras cidades empatam: veja a tabela no fim.') : null,
    el('div', { class: 'cercas' }, ...[...grupos.values()].map(g => {
      const c = g[0], contas = {};
      for (const x of c.plantas) contas[x.semente] = (contas[x.semente] || 0) + 1;
      return el('article', {},
        el('h3', {}, `${g.length} ${g.length === 1 ? 'cerca' : 'cercas'} de ${c.nome}${c.contribuicao ? ' para contribuição' : ''}`),
        desenhoCerca(c),
        el('p', {}, `Em cada uma: ${Object.entries(contas).map(([s, n]) => `${n} ${n === 1 ? 'semente' : 'sementes'} ${{ magica: n === 1 ? 'mágica' : 'mágicas', especial: n === 1 ? 'especial' : 'especiais', alta: 'de alta qualidade', comum: n === 1 ? 'comum' : 'comuns' }[s]}`).join(' e ')}.`),
        el('p', { class: 'dica' }, `${[...new Set(g.map(x => x.tipo))].join(', ')}. Pronta em ${c.horas} horas.`),
        el('p', { class: 'dica' }, `${c.contribuicao ? 'Com F5: cerca de' : 'Colheita de'} ${c.colhe.map(x => `${nf(x.por_dia * g.length)} ${x.nome}`).join(' e ')}.`),
        ...c.uso.map(u => el('p', { class: 'troca' }, u)),
        c.motivo ? el('p', { class: 'dica' }, el('strong', {}, 'Por que esta semente? '), c.motivo) : null);
    }))));
  const sobra = p.cultivos.filter(c => c.dias > 2).sort((a, b) => b.dias - a.dias);
  let troca = 0;
  const linhas = p.cultivos.map(c => {
    let texto;
    if (c.dias) texto = c.dias >= 1.05 ? `Uma colheita dura ${nf(c.dias, c.dias < 10 ? 1 : 0)} dias` : `Cobre ${nf(Math.min(c.dias, 1) * 100)}% do dia`;
    else if (c.ordem === 2) texto = `Compre ${c.compre}`;
    else if (sobra.length) texto = `Plante no lugar de ${sobra[troca++ % sobra.length].nome} em dias alternados`;
    else texto = c.de_node ? 'Pegue nos nodes' : 'Falta cerca para este';
    const h = c.cidades, iguais = h.filter(x => x.horas === h[0].horas).map(x => x.nome), sua = onde.get(c.nome);
    // the city of the plan comes first: the others take just as long
    const lista = [...new Set([...(iguais.includes(sua) ? [sua] : []), ...iguais])], resto = lista.length - 3;
    const bom = lista.slice(0, 3).map(n => n === sua && n === preferida ? `${n} (sua preferida)` : n).join(', ') + (resto > 0 ? ` e mais ${resto}` : '');
    return [el('span', {}, el('strong', {}, c.nome), c.no_lugar_de.length ? el('small', { class: 'dica' }, ` no lugar de ${c.no_lugar_de.join(' e ')}`) : null), { n: nf(c.precisa) }, c.mercado_dias == null ? 'Não sei' : !c.mercado_dias ? 'Em falta' : c.falta ? 'Não dá para um dia' : c.mercado_dias > 99 ? 'Tem de sobra' : `Dá para ${nf(c.mercado_dias)} ${Math.floor(c.mercado_dias) === 1 ? 'dia' : 'dias'}`, texto, `${bom}: ${h[0].horas} h`];
  });
  return [
    p.cultivos.length ? planoReceitas(p) : null,
    p.contribuicao ? planoContribuicao(p.contribuicao) : null,
    ...partes,
    p.mercado ? null : el('p', { class: 'aviso erro' }, 'O mercado não respondeu, então tratei tudo como se faltasse.'),
    p.cultivos.length ? el('details', { class: 'cidade' }, el('summary', {}, 'Ver a conta de cada ingrediente'),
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
const onde = l => l.quem ? `${ONDE[l.source]} (${l.quem})` : ONDE[l.source];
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
      tabela(['Item', 'Quantidade', 'Onde', 'Preço de cada', 'Total'], buy.map(l => [l.nome, { n: nf(l.qty) }, pouco(l) ? el('span', { class: 'perda' }, l.stock ? `Mercado, só ${nf(l.stock)} à venda` : 'Mercado, em falta') : onde(l), { n: l.unit ? nf(l.unit) : '–' }, { n: l.unit ? nf(l.cost) : '–' }]))),
    ...(nodes.length ? [el('section', {}, el('h2', {}, 'Materiais que os nodes dão'),
      tabela(['Material', 'Quantidade', 'NPC vende', ...(L.jornada ? [`Em ${L.jornada}`] : [])], nodes.map(n => [n.nome, { n: nf(n.qty) }, n.npc_price ? `Sim, por ${nf(n.npc_price)}${n.quem ? ` (${n.quem})` : ''}` : 'Não',
        ...(L.jornada ? [el('span', { class: n.covered ? 'ganho' : 'perda' }, n.covered ? 'Nas metas' : 'Fora das metas')] : [])])),
      L.jornada && faltam.length ? porNasMetas : null)] : []));
}
function salvarPlanilha() {
  const { buy, nodes, total } = L.lista, c = t => `"${String(t).replace(/"/g, '""')}"`;
  const linhas = [['Item', 'Quantidade', 'Onde', 'Preço de cada', 'Total'], ...buy.map(l => [l.nome, Math.round(l.qty), onde(l), l.unit || '', l.unit ? l.cost : '']),
    ['TOTAL', '', '', '', total], [], ['Material de node', 'Quantidade'], ...nodes.map(n => [n.nome, Math.round(n.qty)])];
  const a = el('a', { href: URL.createObjectURL(new Blob(['\ufeff' + linhas.map(l => l.map(c).join(';')).join('\r\n')], { type: 'text/csv' })), download: 'lista_de_compras.csv' });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
