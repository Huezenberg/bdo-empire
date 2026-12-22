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

## A jornada

Abra **BDO Empire** e siga as 7 etapas:

1. **Mochila**: o que você quer produzir.
2. **Ritmo**: quanto dos nodes de cada material, de pouco até todos.
3. **Caravana**: caixas de comércio mais rentáveis para o seu nível.
4. **Compras** (opcional): lista de compras e custo do crafting.
5. **Império**: seus CP, servidor, imposto do mercado e tempo de cálculo.
6. **Otimizar**: o cálculo pesado. Pode levar vários minutos.
7. **Resultado**: o império pronto, com botão para abrir no Workerman já carregado.

Sempre que o programa estiver baixando ou calculando, aparece uma faixa laranja
**AGUARDE · NÃO FECHE O PROGRAMA** com um relógio. Espere ela sumir.

O Workerman abre no seu navegador e funciona enquanto o BDO Empire estiver aberto.

## Continuar de onde parou

O programa salva a jornada sozinho. Ao abrir de novo, clique em **Continuar a jornada**
para voltar à mesma etapa, com as mesmas escolhas. Um cálculo interrompido recomeça.

O **Guia de missões** abre pelo programa, direto na próxima missão. Na primeira vez,
escolha o arquivo `questline_imperio.html`. Se já marcou missões nele, clique em
**Exportar** no arquivo antigo e em **Importar** no guia aberto pelo programa.
Deixe o BDO Empire aberto enquanto usa o guia.

## Onde ficam os arquivos

- `planos`: metas (`goals.json`), império (`optimized_empire.json`), lista de compras e logs.
- `bdo-empire-data`: dados do jogo, preços e caches baixados.
- `%APPDATA%\BDO Empire\progresso`: jornada, resultado e missões do guia. Fica fora do
  programa, então atualizar ou mudar o programa de lugar não apaga nada. A subpasta
  `copias` guarda as 10 versões anteriores mais recentes de cada arquivo.

Ao desinstalar, as pastas `planos` e `progresso` são mantidas.
