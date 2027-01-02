'use strict';
/* Loaded last: ties the pages to their buttons and shows the first screen. */
window.BDO = { mostrar, etapa: irPara };

addEventListener('hashchange', () => mostrar(location.hash.slice(1)));
// a link to the screen already open changes no hash
for (const a of document.querySelectorAll('a[href="#jornada"]')) a.addEventListener('click', () => { if (location.hash === '#jornada') mostrar('jornada'); });
$('#recolher').addEventListener('click', () => recolher(!document.body.classList.contains('fechado')));
$('#carregar-imperio').addEventListener('click', () => carregarImperio($('#qual-imperio').value));
$('#campos-venda').addEventListener('input', contaVenda);
$('#campos-venda').addEventListener('submit', e => e.preventDefault());
$('#campos-venda').addEventListener('change', e => { const v = ler(e.target.value); if (v) e.target.value = nf(v); });
$('#seguir').addEventListener('click', seguir);
$('#voltar-jornadas').addEventListener('click', () => mostrar('jornada'));
$('#etapa-anterior').addEventListener('click', () => irPara(ETAPAS[ETAPAS.indexOf(J.plano.etapa) - 1]));
$('#etapa-proxima').addEventListener('click', () => irPara(ETAPAS[ETAPAS.indexOf(J.plano.etapa) + 1]));
$('#calcular-compras').addEventListener('click', calcularCompras);
$('#campos-cercas').addEventListener('submit', e => { e.preventDefault(); planejarCercas(); });
$('#qual-guia').addEventListener('change', e => abrirGuia(e.target.value));
$('#escolha-nao').addEventListener('click', () => $('#escolha').close());
for (const b of document.querySelectorAll('.criar-guia')) b.addEventListener('click', escolherParaGuia);
$('#copiar-discord').addEventListener('click', copiarDiscord);
$('#pergunta-nao').addEventListener('click', () => $('#pergunta').close());
for (const b of document.querySelectorAll('.nova-jornada')) b.addEventListener('click', () => novaJornada().catch(e => avisar('#jornada-aviso', frase(e), true)));
for (const b of document.querySelectorAll('.importar-jornada')) b.addEventListener('click', () => $('#arquivo-jornada').click());
$('#arquivo-jornada').addEventListener('change', e => { if (e.target.files[0]) importarJornada(e.target.files[0]); e.target.value = ''; });
for (const b of document.querySelectorAll('.escolher-guia')) b.addEventListener('click', () => $('#arquivo-guia').click());
$('#arquivo-guia').addEventListener('change', e => { if (e.target.files[0]) instalarGuia(e.target.files[0]); e.target.value = ''; });
recolher(localStorage.getItem('bdo-menu') === 'fechado');
$('#procurar-versao').addEventListener('click', () => procurarVersao());
$('#baixar-versao').addEventListener('click', baixarVersao);
$('#tem-nova a').addEventListener('click', async e => { e.preventDefault(); await mostrar('inicio'); $('#versao').scrollIntoView(); });
const aberta = JSON.parse(localStorage.getItem('bdo-aberta') || 'null'), pedida = location.hash.slice(1);
// also after the page reloads on a journey; the guide's screen reopens its guide by itself
if (aberta && (!pedida || pedida === 'inicio' || (pedida === 'jornada' && aberta.tela === 'jornada'))) retomando = { aberto: false };
mostrar(pedida || 'inicio').then(() => { if (retomando) retomar(aberta); });
ligarBase();
procurarVersao(true);
setTimeout(procurarBaseQuieto, 4000); // after the first screen is there
