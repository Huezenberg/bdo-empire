# bdo-empire portátil (Windows)

Tudo fica dentro desta pasta. Não precisa instalar Python nem nada.

## Instalador (para passar aos amigos)

Na página de versões do GitHub, baixe `bdo-empire-instalador.exe` e abra.
Ele instala só para o seu usuário (sem pedir administrador), cria atalhos no
Menu Iniciar e, se quiser, na Área de Trabalho, e aparece em "Adicionar ou remover
programas" para desinstalar. O instalador não tem assinatura digital, então o
Windows pode mostrar "O Windows protegeu o computador": clique em
**Mais informações** e depois em **Executar assim mesmo**.

## Uso

- **Assistente de Metas (comece por aqui):** dê dois cliques em `bdo-goals-wizard.exe`.
  Ele guia você na escolha dos itens, quantidades e caixas de comércio e salva o
  `goals.json` na pasta `planos`. Na primeira vez ele baixa nomes e ícones (alguns minutos).

- **Otimizador (janela):** dê dois cliques em `bdo-empire.exe`.
- **Metas de crafting:** abra o PowerShell nesta pasta e rode
  `.\bdo-empire.exe craft_goals metas.json goals.json`
- **Ranking de caixas:** `.\bdo-empire.exe trade_crates rank --level 91 --region sa --out ranking.json`
- **Verificar a instalação:** `.\bdo-empire.exe selftest`

## Onde ficam os arquivos

Na primeira execução é criada a pasta `bdo-empire-data` ao lado do .exe.
Os dados do jogo, as receitas baixadas e os caches ficam nela.

## Remover

Apague esta pasta inteira (o .exe e `bdo-empire-data`). Nada é gravado no registro
nem em outras pastas. O Windows só usa uma pasta temporária enquanto o programa
está aberto e a apaga ao fechar.
