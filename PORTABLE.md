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
  Preencha uma vez, porque as outras telas usam estes dados. Os campos com * são obrigatórios.
- **Jornadas**: monta impérios com o Blight. Você pode ter várias.
- **Cercas**: diz o que plantar em cada cerca, em que cidade, e desenha como montar.
- **Workerman**: o mapa. Escolha uma jornada e clique em **Carregar** para ver o império dela.
- **Guia de missões**: o que fazer no jogo, com as missões marcadas salvas.

E, em **Utilidades**:

- **Lucro líquido**: quanto sobra de uma venda depois do imposto e do custo.
- **Lista de compras**: os ingredientes de cada receita, com o preço do NPC ou do mercado.
- **Ciclos de culinária**: divide a durabilidade do utensílio em ciclos que cabem no seu peso.

A janela usa o WebView2 da Microsoft, que já vem no Windows 11. Se faltar no Windows 10,
o instalador o adiciona. Na versão portátil sem WebView2, as telas abrem no navegador.

O Workerman desta janela começa sem as configurações que você fez no navegador. Para trazê-las,
exporte em **Settings** no Workerman antigo e importe no novo.

## A jornada

Em **Jornadas**, clique em **Nova jornada**, dê um nome e siga as 6 etapas:

1. **Mochila**: escolha o foco (culinária, alquimia, misto ou 100% prata) e os itens.
   As duas escolhas se somam: o império produz para o foco **e** para os itens que você marcar.
2. **Ritmo**: quanto dos nodes de cada item, de pouco até TODOS.
3. **Caravana** (opcional): caixas de comércio mais rentáveis para o seu nível.
4. **Império**: quantos pontos de contribuição usar e o tempo de cálculo.
5. **Otimizar**: o cálculo pesado. Leva vários minutos. Não feche o programa.
6. **Resultado**: o império, as metas e os nodes que ficaram de fora.

Com **Só nodes que valem o CP** ligado, os itens marcados em TODOS deixam de fora os nodes
caros demais, contando o caminho até eles:

- Item que falta no mercado: sai o node em que cada unidade custa mais de 2 vezes o CP típico
  do item. Dá para mudar para 1,5 ou 3 vezes.
- Item que o mercado vende: sai o node que rende menos de 70% da prata que o mesmo CP
  renderia em outro.

O relatório da jornada mostra cada node cortado e o motivo. Se quiser um deles mesmo assim,
marque no resultado e calcule de novo.

### Processador ou GPU

O cálculo roda no processador em qualquer computador. Quem tem placa **NVIDIA** pode escolher
**Processador + GPU NVIDIA**: a placa ajuda a procurar, só com o driver que ela já tem.
Em outras marcas a opção fica desligada. A precisão é a mesma, porque o processador confere
cada império no modelo exato.

A placa usa um algoritmo próprio: uma passada pelo mapa avalia todos os nodes para todas as
cidades de uma vez. Num Ryzen 7 9800X3D com uma RTX 4060 Ti livre, ela fez cerca de 2 vezes
mais dessas passadas por segundo do que o processador. Com o jogo ocupando a placa, ela faz
menos do que o processador. Por isso a opção compensa mais com o jogo fechado ou minimizado.

O resultado diz a qualidade provada. Com as metas cumpridas, "No mínimo 99%" quer dizer que
nenhum império com essas metas e esse CP rende mais de 1% de prata além dele. Com metas ainda
incompletas, a conta junta tudo, e as metas pesam muito mais do que a prata. O programa
considera, para cada node, as 6 cidades que melhor pagam e as 7 mais próximas.

## Cercas

Partimos da premissa de que toda cerca tem um trabalhador. O programa planta primeiro o que
as suas receitas usam e o mercado não tem. O cultivo leva 20, 21 ou 22 horas, conforme a
temperatura do lugar. As colheitas são médias medidas pela comunidade.

O que um NPC vende não ocupa cerca, nem o que ele pode substituir na receita. As colheitas de
alta qualidade e especiais contam pelo que valem na receita, ou pelas trocas do vendedor de
sementes, conforme a tabela de substituição da comunidade.

## Continuar de onde parou

O programa salva cada jornada sozinho. Em **Jornadas**, clique em **Continuar**
para voltar à mesma etapa, com as mesmas escolhas. Um cálculo interrompido recomeça.

O **Guia de missões** é criado a partir do império de uma jornada e abre na próxima missão.
Quem já tem um guia em arquivo `.html` pode abri-lo na mesma tela.

## Onde ficam os arquivos

- `bdo-empire-data`: dados do jogo, preços e caches baixados.
- `%APPDATA%\BDO Empire\progresso`: personagem, jornadas e missões do guia. Cada jornada tem a
  própria pasta em `jornadas`, com escolhas, metas, império, relatório e guia. **Exportar**
  junta tudo em um arquivo `.zip`, que outra pessoa pode **Importar**. Fica fora do
  programa, então atualizar ou mudar o programa de lugar não apaga nada. A subpasta
  `copias` guarda as 10 versões anteriores mais recentes de cada arquivo.

Ao desinstalar, a pasta `progresso` é mantida.
