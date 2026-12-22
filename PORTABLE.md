# BDO Empire (Windows)

Um programa só, com tudo dentro: Python, o otimizador, os dados do jogo e o Workerman.
Não precisa instalar mais nada.

## Instalar

Baixe `bdo-empire-instalador.exe` na página de versões do GitHub e abra. Ele sugere
instalar em `C:\Program Files\BDO Empire`, cria atalhos no Menu Iniciar e, se quiser,
na Área de Trabalho, e aparece em "Apps instalados" para desinstalar.

O instalador não tem assinatura digital, então o Windows ou o antivírus pode avisar.
O [guia de instalação](https://github.com/Huezenberg/bdo-empire/blob/main/INSTALAR.md)
mostra o que fazer em cada caso.

## O programa

Tudo fica em uma janela só, com o menu à esquerda:

- **Início**: por onde começar, ajuda, contato e créditos.
- **Meu personagem**: pontos de contribuição, energia, servidor, peso, fada, impostos e vidas.
  Preencha uma vez. A jornada usa os seus CP, servidor, imposto e nível de comércio.
- **Lucro líquido**: quanto sobra de uma venda depois do imposto e do custo.
- **Jornadas**: monta impérios com o Blight, em uma janela ao lado. Você pode ter várias.
- **Workerman**: o mapa. Escolha uma jornada e clique em **Carregar** para ver o império dela.
- **Guia de missões**: o que fazer no jogo, com as missões marcadas salvas.

A janela usa o WebView2 da Microsoft, que já vem no Windows 11. Se faltar no Windows 10,
o instalador o adiciona. Na versão portátil sem WebView2, as telas abrem no navegador.

O Workerman desta janela começa sem as configurações que você fez no navegador. Para trazê-las,
exporte em **Settings** no Workerman antigo e importe no novo.

## A jornada

Em **Jornadas**, clique em **Nova jornada**, dê um nome e siga as 7 etapas:

1. **Mochila**: o que você quer produzir.
2. **Ritmo**: quanto dos nodes de cada material, de pouco até todos.
3. **Caravana**: caixas de comércio mais rentáveis para o seu nível.
4. **Compras** (opcional): lista de compras e custo do crafting.
5. **Império**: seus CP, servidor, imposto do mercado e tempo de cálculo.
6. **Otimizar**: o cálculo pesado. Pode levar vários minutos.
7. **Resultado**: o império pronto, com botão para abrir no Workerman já carregado.

Sempre que o programa estiver baixando ou calculando, aparece uma faixa laranja
**AGUARDE · NÃO FECHE O PROGRAMA** com um relógio. Espere ela sumir.

O resultado abre no Workerman, dentro da janela do BDO Empire.

## Continuar de onde parou

O programa salva cada jornada sozinho. Em **Jornadas**, clique em **Continuar**
para voltar à mesma etapa, com as mesmas escolhas. Um cálculo interrompido recomeça.

O **Guia de missões** abre direto na próxima missão. Na primeira vez,
escolha o arquivo `questline_imperio.html`. Se já marcou missões nele, clique em
**Exportar** no arquivo antigo e em **Importar** no guia aberto pelo programa.
Deixe o BDO Empire aberto enquanto usa o guia.

## Onde ficam os arquivos

- `bdo-empire-data`: dados do jogo, preços e caches baixados.
- `%APPDATA%\BDO Empire\progresso`: personagem, jornadas e missões do guia. Cada jornada tem a
  própria pasta em `jornadas`, com escolhas, metas, império e lista de compras. **Exportar**
  junta tudo em um arquivo `.zip`, que outra pessoa pode **Importar**. Fica fora do
  programa, então atualizar ou mudar o programa de lugar não apaga nada. A subpasta
  `copias` guarda as 10 versões anteriores mais recentes de cada arquivo.

Ao desinstalar, a pasta `progresso` é mantida.
