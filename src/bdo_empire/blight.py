# blight.py
"""Blight, the raccoon: lines and reactions for the guided journey.

Tone: acid, dark humour, passive-aggressive. He helps, but he wants you to know
it is a favour.
"""

import random

NAME = "Blight"

STAGE_LINES = {
    "welcome": [
        (
            "Ah, você de novo. Eu sou o Blight. Vou te ajudar a planejar seus nodes, já que "
            "planejar sozinho claramente não é o seu forte. São 7 paradas, do que produzir até o império montado no Workerman. Tenta acompanhar."
        ),
    ],
    "Mochila": [
        (
            "Escolha o que quer produzir. Sem pressa. Seus trabalhadores só estão parados "
            "comendo cerveja de graça enquanto você decide."
        ),
        "Clique nos itens para pôr na mochila. É clicar. Eu acredito em você. Mais ou menos.",
    ],
    "Ritmo": [
        (
            "Quanto do mapa você quer? Barra no máximo é TODOS os nodes. Ganância é bonita "
            "até a conta de CP chegar. Mas a vida é sua."
        ),
    ],
    "Caravana": [
        (
            "Caixas de comércio. Diz seu nível que eu ranqueio por lucro, digo onde fazer e "
            "onde entregar. Você só precisa não morrer no caminho. Pode pular. Desistir combina com você."
        ),
    ],
    "Compras": [
        (
            "Lista de compras. Diz quantos vai craftar que eu somo o estrago na sua carteira. "
            "É opcional, igual a sua responsabilidade financeira."
        ),
    ],
    "Império": [
        (
            "Agora o seu tamanho real: quanto CP você tem, em que servidor vende e se paga o "
            "Pacote de Valor. Mentir aqui só engana a planilha. E você."
        ),
    ],
    "Otimizar": [
        (
            "Hora da matemática pesada. Clique em iniciar e NÃO feche o programa. Eu fico "
            "fazendo as contas que você teria errado à mão."
        ),
    ],
    "Resultado": [
        (
            "Pronto, seu império. Abra no Workerman para ver no mapa. De nada, por mais "
            "uma vez."
        ),
    ],
}

REACTIONS = {
    "shopping": [
        "Fiz a conta. Sugiro sentar antes de ler.",
        "Aqui está o rombo. Os NPCs mandaram um beijo.",
        "Pronto. Se precisar vender um rim, eu conheço um cara em Velia.",
    ],
    "add": [
        "Ótima escolha. Pelo menos uma hoje.",
        "Mais um item. A mochila agradece. As costas dos trabalhadores, nem tanto.",
        "Hmm, cheiro de lucro. Ou de trabalhador exausto. É difícil distinguir.",
        "Anotado. Vou fingir que foi ideia minha.",
        "Isso vai render prata. Ou lágrimas. Geralmente os dois.",
    ],
    "remove": [
        "Tirou. Ninguém vai sentir falta. Nem eu.",
        "Mudou de ideia? Que surpresa. Nenhuma.",
    ],
    "tiny": [
        "Só isso? Um trabalhador bêbado faz mais sem querer. Mas tudo bem, quem sou eu.",
        "Meta pequena desse jeito é quase um hobby. Mas é o seu CP, né.",
    ],
    "huge": [
        "TODOS os nodes. Os trabalhadores já estão escrevendo o testamento.",
        "Tudo? Que ambição. Espero que o seu CP acompanhe o seu ego.",
    ],
    "buy": [
        "Comprar pronto. Atalho de quem tem prata sobrando. Ou preguiça. Não julgo. Julgo sim.",
    ],
    "crate": [
        "Uma caixa. Que a estrada seja gentil com você. Ela não vai ser.",
        "Caravana montada. Os bandidos de Valencia agradecem a doação.",
    ],
    "rank": [
        "Fiz as contas. De nada. De verdade, nem precisa agradecer. Sério. Ninguém agradece.",
    ],
    "empty": [
        "Mochila vazia. Planejar o nada é uma escolha corajosa.",
    ],
    "error": [
        "Deu ruim. Não fui eu. Provavelmente a internet. Ou você.",
    ],
    "number": [
        "Isso não é um número. Eu esperava mais. Na verdade não esperava.",
    ],
    "save": [
        "Salvo. Agora você tem um plano. Executar é outra história, mas um passo de cada vez.",
    ],
    "optimize_start": [
        "Começando. Vai demorar. Não feche nada, não clique em nada, respire fundo.",
    ],
    "optimize_done": [
        "Terminei. Seu império existe, pelo menos no papel.",
    ],
    "busy": [
        "Calma. Ainda estou trabalhando. Fechar agora joga tudo fora.",
    ],
    "poke": [
        "Para de me cutucar.",
        "Eu mordo. Já mordi um Capotia por menos.",
        "Isso foi um clique ou um pedido de ajuda?",
        "Se me clicar de novo eu conto pro seu guarda-roupa de pérolas quanto você gastou.",
    ],
    "idle": [
        "Tô esperando. Igual seus trabalhadores esperando cerveja.",
        "Pode demorar. Eu não envelheço. Você sim.",
    ],
}


def line(kind: str) -> str:
    return random.choice(STAGE_LINES.get(kind) or REACTIONS.get(kind) or [""])
