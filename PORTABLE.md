# BDO Empire (Windows)

Um programa só, com tudo dentro: Python, o otimizador, os dados do jogo e o Workerman.
Não precisa instalar mais nada.

## Instalar

Baixe `bdo-empire-instalador.exe` na página de versões do GitHub e abra. Ele sugere
instalar em `C:\Program Files\BDO Empire`, cria atalhos no Menu Iniciar e, se quiser,
na Área de Trabalho, e aparece em "Apps instalados" para desinstalar.

Se havia uma cópia instalada em outra pasta, ela é removida, e só o programa sai de lá. Suas
jornadas e os dados do personagem ficam guardados no Windows e continuam.

O instalador não tem assinatura digital, então o Windows ou o antivírus pode avisar.
O [guia de instalação](https://github.com/Huezenberg/bdo-empire/blob/main/INSTALAR.md)
mostra o que fazer em cada caso.

## O programa

Tudo fica em uma janela só, com o menu à esquerda:

- **Início**: por onde começar, ajuda, contato e créditos.
- **Meu personagem**: pontos de contribuição, energia, servidor, peso, fada, impostos e vidas.
  Preencha uma vez, porque as outras telas usam estes dados. Os campos com * são obrigatórios.
- **Jornadas**: monta impérios com o Blight. Você pode ter várias.
- **Cercas**: diz o que plantar, para as suas receitas ou para ganhar contribuição, e onde.
- **Workerman**: o mapa. Escolha uma jornada e clique em **Carregar** para ver o império dela.
- **Guia de missões**: o que fazer no jogo, com as missões marcadas salvas.

E, em **Utilidades**:

- **Lucro líquido**: quanto sobra de uma venda depois do imposto e do custo.
- **Lista de compras**: os ingredientes de cada receita, com o preço do NPC ou do mercado.
  Molho e Pasta de Soja contam a partir da Soja, porque saem da oficina Jarro: o mesmo lote dá
  40 pastas e 20 molhos.
- **Ciclos de culinária**: divide a durabilidade do utensílio em ciclos que cabem no seu peso.
- **Base de itens**: compara os itens, receitas, ícones e preços de NPC do seu PC com os atuais.
  No modo Automático, o programa pega o que é novo uma vez por dia, ao abrir. Em Só avisar, você
  escolhe. Dá para manter um item como está, remover o que só existe no seu PC e desfazer.

A janela usa o WebView2 da Microsoft, que já vem no Windows 11. Se faltar no Windows 10,
o instalador o adiciona. Na versão portátil sem WebView2, as telas abrem no navegador.

O Workerman desta janela começa sem as configurações que você fez no navegador. Para trazê-las,
exporte em **Settings** no Workerman antigo e importe no novo.

## Alojamentos comprados

Em **Meu personagem**, diga quantas vagas de alojamento você comprou em cada cidade, com
pérolas e com milhagem. O programa soma as duas. Elas não gastam CP, então mudam o melhor império.
O limite da loja de milhagem não volta na virada do ano, então conte as vagas de todos os anos na
mesma coluna. O que estava em **Legacy** nas versões anteriores passa sozinho para **Milhagem**. O
cálculo, o Workerman e o guia usam o mesmo número. Se você mudar as vagas depois, o Resultado avisa que é preciso calcular de novo.

## Armazéns

Depois do cálculo, a etapa **Armazéns** tem três caminhos:

- **Usar um modelo**: tudo num armazém, um armazém por grupo ou um modelo que você salvou.
- **Configurar manualmente**: além dos grupos, você fixa um item ou um trabalhador num armazém.
- **Ignorar armazéns e focar só nos recursos**: nenhum CP vai para armazém.

Se um armazém já está no máximo, marque **Já tem os 192 espaços**, aqui ou em **Meu personagem**.
Assim o programa conta com todos os espaços e não gasta CP com casas nessa cidade.

Os grupos são Oficina Real, Culinária, Alquimia e o resto. Cada trabalhador entrega
tudo num armazém só, então ele vai para o do item que mais traz, e a lista mostra o que ficou fora
do lugar. A contagem usa os espaços iniciais, o Pacote Econômico, as casas e os espaços que você
comprou com pérolas (em **Meu personagem**), até 192 por cidade.

Se os armazéns pedirem mais CP do que você tem, um aviso mostra as saídas: guardar o resto em outra
cidade, comprar espaços com pérolas ou tirar os nodes que rendem menos. Nada muda sem você escolher.

## Atualizar

Ao abrir, o programa vê no GitHub se saiu uma versão nova, e o menu avisa. Em **Início**, o botão
**Baixar e atualizar** baixa o instalador, confere se ele é idêntico ao publicado, fecha o programa
e abre a instalação. Nada seu é enviado, e as jornadas e os dados continuam guardados. Na versão
portátil, baixe o `.zip` novo pela página de downloads.

## A jornada

Em **Jornadas**, clique em **Nova jornada**, dê um nome e siga as 7 etapas:

1. **Mochila**: escolha o foco (culinária, alquimia, misto ou 100% prata) e os itens.
   O foco vale para a profissão inteira: o cálculo prefere os materiais que mais receitas usam,
   sem garantir nenhum. Os itens que você marcar viram metas e vêm antes do foco.
2. **Ritmo**: quanto dos nodes de cada item, de pouco até TODOS.
   Nos Gukbaps, mostra também com quem pegar o conhecimento antes de cozinhar.
3. **Caravana** (opcional): caixas de comércio mais rentáveis para o seu nível.
4. **Império**: quantos pontos de contribuição usar e o tempo de cálculo. O limite vale para tudo:
   nodes, alojamentos e armazéns. O Workerman mostra o mesmo total.
5. **Otimizar**: o cálculo pesado. Leva vários minutos. Não feche o programa.
6. **Armazéns**: onde guardar o que os trabalhadores trazem, com a lista real de itens.
7. **Resultado**: o império, quantos itens únicos ele traz, as metas e os nodes que ficaram de fora.

Com **Só nodes que valem o CP** ligado, os itens marcados em TODOS deixam de fora os nodes
caros demais, contando o caminho até eles:

- Item que falta no mercado: sai o node em que cada unidade custa mais de 2 vezes o CP típico
  do item. Dá para mudar para 1,5 ou 3 vezes.
- Item que o mercado vende: sai o node que rende menos de 70% da prata que o mesmo CP
  renderia em outro.

O relatório da jornada mostra cada node cortado e o motivo. Se quiser um deles mesmo assim,
marque no resultado e calcule de novo.

### Qualidade do resultado

O resultado diz a qualidade provada. Com as metas cumpridas, "No mínimo 99%" quer dizer que
nenhum império com essas metas e esse CP rende mais de 1% de prata além dele. Com metas ainda
incompletas, a conta junta tudo, e as metas pesam muito mais do que a prata. O programa
considera, para cada node, as 6 cidades que melhor pagam e as 7 mais próximas.

## Cercas

Escolha o objetivo, diga quais cercas você tem e clique em **Calcular**. Você não precisa saber
quantas receitas quer por dia: escolha os itens, e o programa diz quantos uma colheita rende.

Para ganhar contribuição, o programa usa sementes mágicas. Colha com **F5**, guarde as sementes que
voltarem e troque as Folhas Rosas com a NPC Liana. O número de folhas é uma estimativa.

Partimos da premissa de que toda cerca tem um trabalhador. Para as receitas, o programa planta
primeiro o que elas usam e o mercado não tem. O cultivo leva 20, 21 ou 22 horas, conforme a
temperatura do lugar. As colheitas são médias medidas pela comunidade.

O que um NPC vende não ocupa cerca, nem o que ele pode substituir na receita. As colheitas de
alta qualidade e especiais contam pelo que valem na receita, conforme a tabela de substituição da
comunidade. O vendedor de sementes troca 1 especial por 2 de alta qualidade ou 4 comuns, mas só
para Alho, Cebola, Pimenta e Pimenta-do-Reino. Cada cerca mostra por que aquela semente foi escolhida.

## Continuar de onde parou

O programa salva cada jornada sozinho. Em **Jornadas**, clique em **Continuar**
para voltar à mesma etapa, com as mesmas escolhas. Se você fechar o programa com uma jornada ou um
guia aberto, ele pergunta na próxima vez se quer continuar. Um cálculo interrompido recomeça.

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
