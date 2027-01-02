'use strict';
/* Base de itens: what this computer has, compared with the published base. */
const LISTAS = [['novo', 'Novos'], ['mudou', 'Mudaram'], ['so_aqui', 'Só no seu PC'], ['mantidos', 'Mantidos por você'], ['ultima', 'Última atualização']];
const MODOS = [['automatico', 'Automático'], ['perguntar', 'Só avisar'], ['desligado', 'Desligado']];
const MODO_DICA = {
  automatico: 'Uma vez por dia, ao abrir, o programa pega o que é novo ou mudou. Nada é removido, e dá para desfazer.',
  perguntar: 'Uma vez por dia, ao abrir, o programa procura. O número aparece no menu, e você escolhe o que entra.',
  desligado: 'O programa só procura quando você clicar em Procurar agora.',
};
const B = { estado: null, lista: null, itens: [], total: 0, marcados: new Set(), vez: 0 };

const itensTxt = n => `${nf(n)} ${n === 1 ? 'item' : 'itens'}`;
const quando = t => t ? new Date(t).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : 'ainda não';
const contar = tipo => tipo === 'mantidos' ? B.estado.contagem.mantidos : tipo === 'ultima' ? B.estado.ultima.itens : B.estado.contagem[tipo].todos;

/** The number in the menu: only in the mode that leaves the choice to the player. */
function marcarBase() {
  const e = B.estado, n = e.modo === 'perguntar' ? e.contagem.novo.todos + e.contagem.mudou.todos : 0;
  $('#base-conta').textContent = n ? nf(n) : '';
  $('#base-conta').hidden = !n;
}
/** At the start: quiet, whatever happens. */
async function procurarBaseQuieto() {
  try {
    B.estado = await api('base-procurar', { quieto: true });
    marcarBase();
    if (atual === 'base') await desenharBase();
  } catch (e) { console.info('base de itens:', e.message); }
}
async function abrirBase() {
  B.estado = await api('base');
  await desenharBase(true);
}
/** `trocar`: show the first list that has something, instead of the one on screen. */
async function desenharBase(trocar = false) {
  const e = B.estado;
  marcarBase();
  $('#base-modos').replaceChildren(...MODOS.map(([v, t]) => {
    const campo = el('input', { type: 'radio', name: 'base-modo', value: v, checked: v === e.modo });
    campo.addEventListener('change', () => fazerBase('base-modo', { modo: v }));
    return el('label', {}, campo, el('span', {}, t));
  }));
  $('#base-modo-dica').textContent = MODO_DICA[e.modo];
  const linha = (t, d) => el('div', {}, el('dt', {}, t), el('dd', {}, d));
  $('#base-aqui').replaceChildren(linha('Itens', nf(e.aqui.itens)), linha('Itens com receita', nf(e.aqui.receitas)),
    linha('Última mudança', e.ultima.quando ? `${quando(e.ultima.quando)}, ${itensTxt(e.ultima.itens)}` : 'nenhuma'));
  $('#base-publicada').replaceChildren(...(e.publicada ? [linha('Itens', nf(e.publicada.itens)), linha('Itens com receita', nf(e.publicada.receitas)),
    linha('Conferida no BDO Codex', quando(e.conferida)), linha('Você procurou', quando(e.procurado))] : [el('p', { class: 'vazio' }, 'Clique em Procurar agora para comparar.')]));
  const falta = e.contagem.novo.todos + e.contagem.mudou.todos;
  $('#base-tudo').hidden = !falta;
  $('#base-tudo').textContent = `Atualizar tudo (${itensTxt(falta)})`;
  $('#base-desfazer').hidden = !e.desfazer;
  $('#base-comparar').hidden = !e.publicada;
  if (!e.publicada) return;
  if (trocar || !B.lista) B.lista = (LISTAS.find(([t]) => contar(t)) || LISTAS[0])[0];
  $('#base-listas').replaceChildren(...LISTAS.map(([t, nome]) => {
    const campo = el('input', { type: 'radio', name: 'base-lista', value: t, checked: t === B.lista });
    campo.addEventListener('change', () => { B.lista = t; listarBase(); });
    return el('label', {}, campo, el('span', {}, `${nome} (${nf(contar(t))})`));
  }));
  await listarBase();
}
async function listarBase(mais = false) {
  const minha = ++B.vez;
  if (!mais) { B.itens = []; B.marcados.clear(); }
  const r = await api('base-itens', { tipo: B.lista, texto: $('#base-busca').value.trim(), usados: $('#base-usados').checked, desde: B.itens.length })
    .catch(e => { avisar('#base-aviso', frase(e), true); });
  if (!r || minha !== B.vez) return;
  B.itens.push(...r.itens);
  B.total = r.total;
  const linhas = r.itens.map(linhaBase);
  if (mais) $('#base-itens').append(...linhas); else $('#base-itens').replaceChildren(...linhas);
  const outros = contar(B.lista) - r.total, filtrado = $('#base-usados').checked && !$('#base-busca').value.trim() && outros > 0;
  $('#base-quantos').textContent = !r.total ? (filtrado ? `Nenhum que o programa use. Há ${itensTxt(outros)} de outros tipos, como equipamentos e trajes.` : 'Nada nesta lista.')
    : `Mostrando ${nf(B.itens.length)} de ${nf(r.total)}.${filtrado ? ` Outros ${nf(outros)} são de tipos que nenhum cálculo usa.` : ''}`;
  $('#base-mais').hidden = B.itens.length >= r.total;
  acoesBase();
}
function linhaBase(c) {
  const podeMarcar = B.lista !== 'ultima';
  const marca = podeMarcar ? el('input', { type: 'checkbox', 'aria-label': `Escolher ${c.nome}` }) : null;
  marca?.addEventListener('change', () => { if (marca.checked) B.marcados.add(c.item); else B.marcados.delete(c.item); acoesBase(); });
  return el('li', { class: 'g' + c.grau }, marca, icone(c.item), el('div', {},
    el('a', { href: c.pagina, target: '_blank', rel: 'noopener', title: 'Abrir no BDO Codex' }, c.nome || `Item ${c.item}`),
    ...c.mudou.map(m => el('p', { class: 'dica' }, `${m.o_que}: `, el('s', {}, m.antes), ' ', el('span', { class: 'depois' }, m.depois)))));
}
function acoesBase() {
  const n = B.marcados.size, itens = [...B.marcados], alvo = $('#base-acoes');
  const todos = B.itens.length && B.lista !== 'ultima'
    ? acao(n === B.itens.length ? 'Desmarcar' : 'Marcar os mostrados', () => {
      const marcar = n !== B.itens.length;
      B.marcados = new Set(marcar ? B.itens.map(i => i.item) : []);
      for (const c of document.querySelectorAll('#base-itens input')) c.checked = marcar;
      acoesBase();
    }) : null;
  const com = (texto, rota, dados, props) => acao(`${texto} (${nf(n)})`, () => fazerBase(rota, { itens, ...dados }), { disabled: !n, ...props });
  const botoes = {
    novo: () => [com('Atualizar', 'base-atualizar', {}, { class: 'cheio' }), com('Não quero estes', 'base-manter', { manter: true })],
    mudou: () => [com('Atualizar', 'base-atualizar', {}, { class: 'cheio' }), com('Manter como está', 'base-manter', { manter: true })],
    so_aqui: () => [com('Manter', 'base-manter', { manter: true }), acao(`Remover (${nf(n)})`, () => perguntar({
      titulo: `Remover ${itensTxt(n)}?`, texto: 'Eles somem das buscas e dos cálculos. Dá para desfazer logo depois.', sim: 'Remover', fazer: () => fazerBase('base-remover', { itens }),
    }), { disabled: !n })],
    mantidos: () => [com('Voltar a acompanhar', 'base-manter', { manter: false })],
    ultima: () => [],
  }[B.lista]();
  alvo.replaceChildren(...[todos, ...(B.itens.length ? botoes : [])].filter(Boolean));
}
/** Ask the program for a change and show how things are after it. */
async function fazerBase(rota, dados, dizer) {
  const tela = $('#tela-base'), antes = B.estado;
  tela.inert = true;
  avisar('#base-aviso', rota === 'base-procurar' ? 'Procurando no GitHub...' : 'Atualizando...');
  try {
    const e = B.estado = await api(rota, dados);
    const mudou = e.ultima.quando !== antes.ultima.quando && e.ultima.quando;
    avisar('#base-aviso', mudou ? (rota === 'base-remover' ? `Pronto: ${itensTxt(e.ultima.itens)} a menos.` : `Pronto: ${itensTxt(e.ultima.itens)} com os dados atuais.`)
      : rota === 'base-desfazer' ? (e.contagem.mantidos > antes.contagem.mantidos ? 'Desfeito. Esses itens ficam em Mantidos por você, até você querer acompanhar de novo.' : 'Desfeito.')
        : rota === 'base-procurar' ? (e.contagem.novo.todos + e.contagem.mudou.todos ? `Há ${itensTxt(e.contagem.novo.todos + e.contagem.mudou.todos)} para você escolher.` : 'A sua base está igual à publicada.') : dizer || 'Salvo.');
    await desenharBase(rota === 'base-procurar');
  } catch (e) {
    avisar('#base-aviso', frase(e), true);
    await desenharBase();
  } finally { tela.inert = false; }
}
function ligarBase() {
  let demora;
  $('#base-procurar').addEventListener('click', () => fazerBase('base-procurar', {}));
  $('#base-tudo').addEventListener('click', () => fazerBase('base-atualizar', { tudo: true }));
  $('#base-desfazer').addEventListener('click', () => fazerBase('base-desfazer', {}));
  $('#base-mais').addEventListener('click', () => listarBase(true));
  $('#base-usados').addEventListener('change', () => listarBase());
  $('#base-busca').addEventListener('input', () => { clearTimeout(demora); demora = setTimeout(listarBase, 250); });
}
