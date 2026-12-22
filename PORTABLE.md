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

- **Meu personagem**: pontos de contribuição, energia, servidor, peso, fada, impostos e vidas.
  Preencha uma vez. A jornada usa os seus CP, servidor, imposto e nível de comércio.
- **Jornada**: monta o império com o Blight, em uma janela ao lado.
- **Workerman**: o mapa. **Carregar meu império** traz o último império calculado.
- **Guia de missões**: o que fazer no jogo, com as missões marcadas salvas.

A janela usa o WebView2 da Microsoft, que já vem no Windows 11. Se faltar no Windows 10,
o instalador o adiciona. Na versão portátil sem WebView2, as telas abrem no navegador.

O Workerman desta janela começa sem as configurações que você fez no navegador. Para trazê-las,
exporte em **Settings** no Workerman antigo e importe no novo.

## A jornada

Clique em **Jornada** e siga as 7 etapas:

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

O programa salva a jornada sozinho. Ao abrir de novo, clique em **Continuar a jornada**
para voltar à mesma etapa, com as mesmas escolhas. Um cálculo interrompido recomeça.

O **Guia de missões** abre direto na próxima missão. Na primeira vez,
escolha o arquivo `questline_imperio.html`. Se já marcou missões nele, clique em
**Exportar** no arquivo antigo e em **Importar** no guia aberto pelo programa.
Deixe o BDO Empire aberto enquanto usa o guia.

## Onde ficam os arquivos

- `planos`: metas (`goals.json`), império (`optimized_empire.json`), lista de compras e logs.
- `bdo-empire-data`: dados do jogo, preços e caches baixados.
- `%APPDATA%\BDO Empire\progresso`: personagem, jornada, resultado e missões do guia. Fica fora do
  programa, então atualizar ou mudar o programa de lugar não apaga nada. A subpasta
  `copias` guarda as 10 versões anteriores mais recentes de cada arquivo.

Ao desinstalar, as pastas `planos` e `progresso` são mantidas.
