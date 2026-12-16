# blight.py
"""Blight, the raccoon: lines, reactions, XP and achievements for the goals wizard.

Tone: acid, dark humour, passive-aggressive. He helps, but he wants you to know
it is a favour.
"""

import random

NAME = "Blight"

STAGE_LINES = {
    "welcome": [
        (
            "Ah, você de novo. Eu sou o Blight. Vou te ajudar a planejar seus nodes, já que "
            "planejar sozinho claramente não é o seu forte. São 5 paradas. Tenta acompanhar."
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
            "Quanto por dia? Lembrando que um node rende centenas. Pedir 2 por dia é tipo "
            "contratar um exército para regar uma planta. Mas a vida é sua."
        ),
    ],
    "Caravana": [
        (
            "Caixas de comércio. Eu calculo o lucro com o seu nível de comércio, você só "
            "precisa não morrer no caminho. Pode pular, claro. Desistir combina com você."
        ),
    ],
    "Mapa": [
        (
            "Abri todas as receitas até o osso. Isso é o que seus nodes precisam arrastar "
            "até você todo dia. Os trabalhadores mandaram dizer que tá tudo bem. Não tá."
        ),
    ],
    "Pergaminho": [
        (
            "Último passo. Salve o pergaminho e entregue o goals.json ao Optimizer no campo "
            "Item Goals. Se der errado, a culpa foi sua. Se der certo, foi minha."
        ),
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
        "Sério? Isso aí um node faz antes do café. Mas tudo bem, quem sou eu.",
        "Meta pequena desse jeito é desperdício de CP. Mas é o seu CP, né.",
    ],
    "huge": [
        "Modo indústria. Os trabalhadores já estão escrevendo o testamento.",
        "Que ambição. Espero que o seu CP acompanhe o seu ego.",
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
    "levelup": [
        "Subiu de nível. Os trabalhadores continuam sem aumento.",
        "Novo nível! Ainda não é o meu, mas tá chegando perto. Não tá.",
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

TITLES = [
    "Aprendiz de Lixeira",
    "Catador de Galhos",
    "Mercador de Esquina",
    "Contrabandista Amador",
    "Magnata de Cerveja",
    "Barão do Império",
    "Lenda de Calpheon",
]

XP_RULES = {
    "visit": 10,
    "category": 5,
    "add": 20,
    "crate": 25,
    "rank": 15,
    "buy": 5,
    "map": 15,
    "save": 50,
}

ACHIEVEMENTS = {
    "first_item": ("Primeira vítima", "Colocou o primeiro item na mochila."),
    "five_items": ("Acumulador", "Cinco itens. Sua mochila já tem CPF."),
    "first_crate": ("Caravana suicida", "Primeira caixa de comércio na estrada."),
    "rank": ("Olho de mercador", "Calculou o lucro das caixas."),
    "buy": ("Atalho de rico", "Marcou um item para comprar pronto."),
    "industry": ("Modo indústria", "Pediu 300 ou mais de algo por dia."),
    "poke": ("Cutucador profissional", "Clicou no Blight 5 vezes. Ele anotou."),
    "map": ("Cartógrafo", "Viu o mapa completo dos materiais."),
    "save": ("Império planejado", "Salvou o pergaminho. Milagres acontecem."),
}


def line(kind: str) -> str:
    return random.choice(STAGE_LINES.get(kind) or REACTIONS.get(kind) or [""])


class Progress:
    """XP, level and achievements, with events to show (toasts)."""

    def __init__(self):
        self.xp = 0
        self.unlocked: set[str] = set()
        self.seen: set[str] = set()
        self.pokes = 0

    @property
    def level(self) -> int:
        return self.xp // 100

    @property
    def title(self) -> str:
        return TITLES[min(self.level, len(TITLES) - 1)]

    def gain(self, rule: str, once_key: str | None = None) -> list[tuple[str, str]]:
        """Add XP for a rule; returns toasts [(kind, text)] for level ups."""
        if once_key is not None:
            if once_key in self.seen:
                return []
            self.seen.add(once_key)
        before = self.level
        self.xp += XP_RULES.get(rule, 0)
        if self.level > before:
            return [("level", f"▲ Nível {self.level + 1}: {self.title}")]
        return []

    def unlock(self, key: str) -> list[tuple[str, str]]:
        if key in self.unlocked or key not in ACHIEVEMENTS:
            return []
        self.unlocked.add(key)
        name, desc = ACHIEVEMENTS[key]
        return [("achievement", f"★ {name}: {desc}")]
