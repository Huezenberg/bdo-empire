# Como instalar o BDO Empire

O BDO Empire é gratuito e tem o [código aberto](https://github.com/Huezenberg/bdo-empire).
Ele não tem assinatura digital, que é paga. Por isso o Windows pode mostrar um aviso,
e o antivírus pode bloquear o arquivo por engano.

## Instalação normal

1. Baixe **bdo-empire-instalador.exe** somente na
   [página oficial de versões](https://github.com/Huezenberg/bdo-empire/releases/tag/latest).
2. Abra o arquivo e siga o instalador.
3. Se aparecer **"O Windows protegeu o computador"**, clique em **Mais informações** e
   depois em **Executar assim mesmo**. Esse aviso só diz que o programa é pouco conhecido.

Se funcionou, pare aqui: você não precisa de nenhuma exceção.

## Se o antivírus bloquear

Uma exceção faz o antivírus parar de olhar aquele lugar. Crie-a só para as pastas abaixo,
nunca para `Downloads` ou para o disco inteiro, e não desligue o antivírus.

### 1. Crie uma pasta só para o instalador

Crie a pasta `C:\BDO-Instalador`.

### 2. Adicione a exceção no Windows

1. Abra o menu Iniciar, digite **Segurança do Windows** e abra.
2. Entre em **Proteção contra vírus e ameaças**.
3. Em **Configurações de proteção contra vírus e ameaças**, clique em **Gerenciar configurações**.
4. Desça até **Exclusões** e clique em **Adicionar ou remover exclusões**.
5. Clique em **Adicionar uma exclusão**, depois em **Pasta**, e escolha `C:\BDO-Instalador`.

Não use a opção **Permitir no dispositivo** do histórico de proteção: ela libera a ameaça
pelo nome, e outro arquivo perigoso com o mesmo nome também passaria.

### 3. Baixe o instalador para essa pasta e confira

Baixe de novo pela página oficial e salve em `C:\BDO-Instalador`. Para ter certeza de que
é o arquivo original, abra o PowerShell e cole:

```powershell
(Get-FileHash C:\BDO-Instalador\bdo-empire-instalador.exe).Hash
```

O resultado deve ser igual ao código **SHA256** da página de versões (maiúsculas e
minúsculas não importam). Se for diferente, **não abra** e apague o arquivo.

### 4. Instale e desfaça a exceção

Instale e abra o programa. Depois volte em **Exclusões**, remova `C:\BDO-Instalador` e
apague a pasta.

Se o antivírus bloquear também o programa já instalado, adicione a pasta
`C:\Program Files\BDO Empire` do mesmo jeito. Essa exceção precisa continuar enquanto
você usar o programa.

## Outro antivírus

Avast, Kaspersky, Norton e outros têm a própria lista, com o nome **Exceções** ou
**Exclusões**, nas configurações. Use as mesmas pastas.
