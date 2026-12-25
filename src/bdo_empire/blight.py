# blight.py
"""Blight, the raccoon: his lines for each stage of a journey and his reactions.

Tone: acid, dark humour, passive-aggressive. He helps, but he wants you to know
it is a favour.
"""

STAGE_LINES = {
    "Mochila": [
        "Escolha o que quer produzir. Sem pressa. Seus trabalhadores só estão parados comendo cerveja de graça enquanto você decide.",
        "Clique nos itens para pôr na mochila. É clicar. Eu acredito em você. Mais ou menos.",
    ],
    "Ritmo": [
        "Quanto do mapa você quer? Barra no máximo é TODOS os nodes. Deixe o check ligado e eu barro os que custam uma fortuna em CP para dar três migalhas.",
    ],
    "Caravana": [
        "Caixas de comércio. Diz seu nível que eu ranqueio por lucro, digo onde fazer e onde entregar. Você só precisa não morrer no caminho. Pode pular. Desistir combina com você.",
    ],
    "Império": [
        "Agora o seu tamanho real: quanto CP você tem. Mentir aqui só engana a planilha. E você.",
    ],
    "Otimizar": [
        "Hora da matemática pesada. Clique em calcular. Eu faço as contas que você teria errado à mão.",
    ],
    "Armazéns": [
        "Agora diga onde guardar tudo isso. Eu conto os espaços, porque você claramente ia parar em 'cabe mais um'.",
        "Um lugar para cada coisa. Conceito novo para quem guarda minério junto com peixe.",
    ],
    "Resultado": [
        "Pronto, seu império. O que eu cortei está ali embaixo, com o motivo. De nada, por mais uma vez.",
    ],
}

REACTIONS = {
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
    "error": [
        "Deu ruim. Não fui eu. Provavelmente a internet. Ou você.",
    ],
    "optimize_start": [
        "Começando. Vai demorar. Não feche o programa, respire fundo e vá pescar.",
    ],
    "optimize_done": [
        "Terminei. Seu império existe, pelo menos no papel.",
    ],
}
