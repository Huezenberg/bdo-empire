# BDO Empire (Windows)

Um programa só, com tudo dentro: Python, o otimizador, os dados do jogo e o Workerman.
Não precisa instalar mais nada.

## Instalar

Baixe `bdo-empire-instalador.exe` na página de versões do GitHub e abra. Ele sugere
instalar em `C:\Program Files\BDO Empire`, cria atalhos no Menu Iniciar e, se quiser,
na Área de Trabalho, e aparece em "Apps instalados" para desinstalar.

O instalador não tem assinatura digital, então o Windows pode mostrar
"O Windows protegeu o computador": clique em **Mais informações** e depois em
**Executar assim mesmo**.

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

## Onde ficam os arquivos

- `planos`: metas (`goals.json`), império (`optimized_empire.json`), lista de compras e logs.
- `bdo-empire-data`: dados do jogo, preços e caches baixados.

Ao desinstalar, a pasta `planos` é mantida.
