---
name: setup-sonarqube-mcp
description: "Use quando o MCP Server do SonarQube não estiver configurado, ou quando precisar de análise de qualidade de código (code smells, bugs, vulnerabilidades) e o MCP não responder."
---

# Setup SonarQube MCP

Configura o MCP Server oficial do SonarQube para que a ferramenta de AI em uso possa analisar qualidade de código durante o code review. O token chega ao MCP por variável de ambiente, sem passar pela conversa com a IA. A seção abaixo diz o que isso garante e o que não garante.

## ⚠️ Regra crítica de segurança

**O usuário NUNCA deve colar o token na conversa com o AI.** Você digita ou cola o token só no seu terminal, rumo ao destino final (Keychain, secret manager ou arquivo de configuração do shell). Na config do MCP, você troca o marcador do token por uma referência à variável `SONARQUBE_TOKEN`, sem o valor (Passo 5).

Se em qualquer momento o usuário oferecer colar o token na conversa, **recusar** e redirecioná-lo a fazer no próprio terminal.

## O que este setup garante e o que não garante

Garante:

- O token não passa pela conversa. Você o cola num prompt do terminal (`security ... -w`, com o `-w` por último), no app do gerenciador de senhas ou no seu rc.
- Se você trocou o marcador do gerador pela referência à variável e passou na conferência do Passo 5, a config do MCP guarda só o nome da variável, não o valor.

Não garante:

- Que a IA não tenha acesso ao token. Por desenho, a ferramenta de IA precisa herdar `SONARQUBE_TOKEN` do shell para repassá-lo ao MCP (Passo 6). Qualquer comando que ela rode pode ler o valor, por exemplo com `printenv`.
- Que a config fique sem o token se você pular o Passo 5. O gerador oficial não põe a referência à variável: no campo em branco, ele deixa o marcador `<YourSonarQubeUserToken>`, e quem cola o token no lugar dele grava o valor na config.
- No comando que o gerador dá para o Claude Code, sem o ajuste descrito no Passo 5, o valor vai como argumento do `docker` (`-e SONARQUBE_TOKEN=...`) quando o servidor inicia, e o `ps` mostra os argumentos dos processos enquanto o servidor roda.
- Na opção 4, o token fica em texto puro no rc, que qualquer processo do seu usuário lê.
- No Keychain, o item criado pelo `security` deixa o próprio `security` lê-lo sem aviso (ver `man security`), então qualquer processo do seu usuário que rode `security find-generic-password` também lê o token.
- No 1Password (opção 2), no macOS e no Linux, a autorização da CLI dada num terminal vale também para os processos abertos nele, segundo a [documentação do 1Password](https://www.1password.dev/cli/app-integration-security/). A ferramenta de IA aberta desse terminal pode rodar `op` e ler outros itens da conta sem novo pedido, até a autorização expirar (10 minutos sem uso, 12 horas no máximo) ou até você travar o app do 1Password.

Para reduzir o risco:

- Gere o token com a validade mais curta que for prática (campo **Expires in** no Passo 1) e, se der, com um usuário que só enxergue os projetos de que você precisa. Revogue o token quando parar de usar e troque-o se ele aparecer numa conversa, num log ou num arquivo versionado.
- Prefira o Keychain ou um gerenciador de senhas ao texto puro. Se o token ficar no rc, deixe o rc com permissão 600 (`chmod 600 ~/.zshrc`).
- No 1Password, trave o app depois que o shell carregar o token e antes de abrir a ferramenta de IA (opção 2, item 5).
- Não rode `env`, `printenv`, `set -x` nem `bash -x` com o token carregado, e não peça à IA que abra o rc.

## Pré-requisitos

- Acesso ao SonarQube on-premise do time (`https://<SONARQUBE_URL>`) — pode requerer VPN

## Passo 1 — Gerar token do SonarQube

Apresente ao usuário:

> Você precisa gerar um token no SonarQube:
>
> 1. Acesse: https://<SONARQUBE_URL>/account/security
> 2. Em **Generate Tokens**, preencha:
>    - **Name:** `<sua-ferramenta-de-ai>` (ex: "Claude Code SonarQube MCP")
>    - **Type:** User Token
>    - **Expires in:** escolha a menor duração que for prática
> 3. Clique em **Generate** e copie o token (formato: `squ_` seguido de 40 caracteres hex)
>
> **Não cole o token nesta conversa.** Você vai colá-lo no seu terminal nos próximos passos.

## Passo 2 — Escolher onde armazenar o token

Perguntar ao usuário:

> Onde você quer armazenar o token? Numere a opção:
>
> 1. **macOS Keychain** — encrypted at rest, integrado ao OS (recomendado para macOS)
> 2. **1Password CLI (`op`)**
> 3. **Bitwarden CLI (`bw`)**
> 4. **Direto em `~/.zshrc`**: token em texto puro no rc. Não passa pela conversa, mas abrir o rc num editor com IA mostra o valor
> 5. **Outro secret manager** — me diga qual

Aguardar resposta e prosseguir apenas com a opção escolhida.

## Passo 3 — Configurar conforme escolha

### Opção 1: macOS Keychain

> Cole estes comandos no seu terminal. O primeiro vai pedir o token interativamente:
>
> ```bash
> # Salvar no Keychain (-w sem valor faz prompt silencioso)
> security add-generic-password -s 'sonarqube-api-token' -a "$USER" -w
> ```
>
> Adicione ao `~/.zshrc`:
>
> ```bash
> # SonarQube MCP — token via macOS Keychain
> export SONARQUBE_TOKEN=$(security find-generic-password -s 'sonarqube-api-token' -w 2>/dev/null)
> export SONARQUBE_URL='https://<SONARQUBE_URL>'
> ```
>
> Recarregue: `source ~/.zshrc`

### Opção 2: 1Password CLI

> 1. No app do 1Password, crie um item do tipo **API Credential** com o título `SonarQube` e cole o token no campo da credencial.
>
>    Não crie o item com `op item create` e o token na linha de comando: a documentação do 1Password avisa que argumentos de comando ficam no histórico do shell e podem ser vistos por outros processos da máquina. Se precisar criar pelo terminal, use um template JSON (`op item create --template <arquivo>`) e apague o arquivo depois.
>
> 2. Com a integração do app com a CLI ligada, abra o item e use **Copy Secret Reference** no campo da credencial. A referência tem o formato `op://<cofre>/<item>/<campo>`.
>
> 3. Confira que a CLI está autenticada:
>
> ```bash
> op whoami || op signin
> ```
>
> 4. Adicione ao `~/.zshrc` (troque `<REFERENCIA_COPIADA>` pela referência do passo 2):
>
> ```bash
> # SonarQube MCP — token via 1Password
> export SONARQUBE_TOKEN=$(op read '<REFERENCIA_COPIADA>' 2>/dev/null)
> export SONARQUBE_URL='https://<SONARQUBE_URL>'
> ```
>
> Recarregue: `source ~/.zshrc`
>
> 5. Depois que o shell carregar o token e antes de abrir a ferramenta de IA, trave o app do 1Password. Pela [documentação do 1Password](https://www.1password.dev/cli/app-integration-security/), travar o app revoga as autorizações da CLI, e cada `op` novo pede autorização de novo. O token já exportado continua no ambiente. Se, com a ferramenta de IA aberta, o 1Password pedir uma autorização que você não pediu, negue.

### Opção 3: Bitwarden CLI

> 1. No app ou no cofre web do Bitwarden, crie um item do tipo **Login** com o nome `SonarQube` e cole o token no campo de senha. Use um nome que nenhum outro item tenha: o `bw get` dá erro quando mais de um item bate com a busca.
>
> 2. No seu terminal, e não no terminal da ferramenta de IA, entre na conta (só na primeira vez) e trave o cofre em seguida. O `bw login` mostra uma chave de sessão, que vale até um `bw lock` ou `bw logout`:
>
> ```bash
> bw login
> bw lock
> ```
>
> 3. Adicione ao `~/.zshrc` a função abaixo. Ela não lê nada ao abrir o shell: você a chama quando precisar do token.
>
> ```bash
> # SonarQube MCP: token via Bitwarden, carregado sob demanda
> carregar_sonarqube() {
>   local sessao token
>   sessao="$(bw unlock --raw)" || return 1
>   BW_SESSION="$sessao" bw sync >/dev/null
>   if ! token="$(BW_SESSION="$sessao" bw get password 'SonarQube')" || [ -z "$token" ]; then
>     echo "carregar_sonarqube: não consegui ler o item 'SonarQube'" >&2
>     bw lock >/dev/null
>     return 1
>   fi
>   export SONARQUBE_TOKEN="$token"
>   export SONARQUBE_URL='https://<SONARQUBE_URL>'
>   bw lock >/dev/null
> }
> ```
>
> 4. Recarregue (`source ~/.zshrc`) e, antes de abrir a ferramenta de IA, rode `carregar_sonarqube` no mesmo terminal. Ela pede a senha mestra, traz o cofre (`bw sync`), lê o item e trava o cofre de novo (`bw lock`). Se o item não existir, se mais de um item bater com o nome ou se a senha vier vazia, ela avisa, trava o cofre, não exporta nada e termina com erro. A chave de sessão do cofre fica só numa variável local da função e não é exportada. Assim, a ferramenta de IA herda o token do SonarQube, mas não uma sessão que abre o cofre inteiro.
>
> Não ponha `export BW_SESSION=...` no rc: todo processo aberto daquele shell, inclusive a ferramenta de IA, herdaria uma sessão que lê qualquer item do cofre.
>
> Os comandos seguem a [documentação do Bitwarden CLI](https://bitwarden.com/help/cli/) (`login`, `unlock --raw`, `BW_SESSION`, `sync`, `get password`, `lock`). O kit não os executou contra um cofre real.

### Opção 4: Direto em `~/.zshrc`

> Edite `~/.zshrc` adicionando (substitua `cole-o-token-aqui` pelo seu token):
>
> ```bash
> # SonarQube MCP
> export SONARQUBE_TOKEN='cole-o-token-aqui'
> export SONARQUBE_URL='https://<SONARQUBE_URL>'
> ```
>
> Deixe o rc legível só por você e recarregue:
>
> ```bash
> chmod 600 ~/.zshrc
> source ~/.zshrc
> ```
>
> **Para Windows (PowerShell):** edite `$PROFILE` usando `$env:SONARQUBE_TOKEN = '...'`.

### Opção 5: Outro secret manager

Padrão geral: armazenar na ferramenta sem expor na conversa, depois exportar via comando da ferramenta no `~/.zshrc`:

```bash
export SONARQUBE_TOKEN=$(<comando-da-ferramenta>)
export SONARQUBE_URL='https://<SONARQUBE_URL>'
```

## Passo 4 — Validar env vars (sem revelar token)

Após o usuário recarregar o shell:

```bash
[[ -n "${SONARQUBE_TOKEN}" ]] && echo "✓ SONARQUBE_TOKEN configurado" || echo "✗ SONARQUBE_TOKEN NÃO visível"
[[ -n "${SONARQUBE_URL}" ]] && echo "✓ SONARQUBE_URL: $SONARQUBE_URL" || echo "✗ SONARQUBE_URL NÃO visível"
```

> **Importante:** este comando só revela "set"/"not set", nunca o valor.

## Passo 5 — Gerar config do MCP via ferramenta oficial

A SonarQube mantém um **gerador oficial de configuração** que cobre vários clientes (Claude Code, Cursor, VSCode + Copilot, Codex, etc.). Ele não escreve a referência à variável de ambiente: você troca o marcador do token por ela, na sintaxe da sua ferramenta.

**🔗 https://mcp.sonarqube.com/config-generator.html**

Apresente ao usuário:

> Para gerar a configuração do MCP server específica para a sua ferramenta de AI:
>
> 1. Abra o gerador oficial: https://mcp.sonarqube.com/config-generator.html
> 2. **Target AI client:** selecione a ferramenta que você usa (Claude Code, Cursor, VSCode, etc.)
> 3. **SonarQube platform type:** "Self-Hosted (Server)"
> 4. **Instance URL:** `https://<SONARQUBE_URL>`
> 5. **Authentication / User token:** **deixe em branco.** O gerador põe no lugar o marcador `<YourSonarQubeUserToken>`, e não uma referência à variável. Você troca o marcador logo abaixo.
> 6. **Transport mode:** stdio (default — mais simples)
> 7. (Opcional) **Default project key:** `<PROJECT_KEY>` — facilita análises sem precisar especificar projeto
> 8. (Opcional) **Workspace mount path:** caminho absoluto do projeto (ex: `<PROJECT_ROOT>`) se a ferramenta usa Docker
> 9. Clique em "Generate" e copie o output
>
> Troque `<YourSonarQubeUserToken>` pela referência à variável, na sintaxe da sua ferramenta, e grave a config num lugar que não seja versionado. Nunca cole o token no lugar do marcador.
>
> - **Claude Code:** o gerador dá um comando `claude mcp add`. Troque o marcador por `${SONARQUBE_TOKEN}` dentro das aspas simples, que impedem o shell de trocar a referência pelo valor, e rode o comando no seu terminal, na pasta do projeto. Sem `--scope`, o servidor fica no escopo local, no `~/.claude.json`, só para você e só neste projeto. Não use `--scope project`, que grava no `.mcp.json` do projeto, versionado. A [documentação de MCP do Claude Code](https://code.claude.com/docs/en/mcp) descreve a expansão de `${VAR}` em `command`, `args`, `env`, `url` e `headers`.
>
>   O comando gerado passa o valor como argumento do `docker` (ver "Não garante"). Para tirá-lo dos argumentos, troque `'-e' 'SONARQUBE_TOKEN=<YourSonarQubeUserToken>'` por `'-e' 'SONARQUBE_TOKEN'` e acrescente `--env 'SONARQUBE_TOKEN=${SONARQUBE_TOKEN}'` logo depois de `claude mcp add`. Pela documentação do Docker, o `docker run -e` com só o nome copia o valor do ambiente do próprio `docker`.
> - **Cursor:** troque o marcador por `${env:SONARQUBE_TOKEN}`, a sintaxe da [documentação de MCP do Cursor](https://cursor.com/docs/context/mcp), e grave no `~/.cursor/mcp.json` (global). Não grave no `.cursor/mcp.json` do projeto, que fica no repositório.
> - **VSCode + Copilot:** a sintaxe da referência depende do formato do arquivo. Confira na [referência de configuração de MCP do VS Code](https://code.visualstudio.com/docs/copilot/reference/mcp-configuration) e prefira o `mcp.json` do perfil do usuário ao `.vscode/mcp.json` do workspace, que costuma ser versionado.
> - **Outras ferramentas:** confira na documentação da ferramenta como o arquivo de MCP lê variável de ambiente e qual arquivo é versionado. Se ela não ler variável de ambiente, não grave o token no arquivo.
>
> Depois de gravar, confira o arquivo sem mostrar o conteúdo (os comandos só contam linhas). Troque o caminho pelo arquivo da sua ferramenta (`~/.claude.json` no Claude Code, `~/.cursor/mcp.json` no Cursor) e a referência pela que você usou:
>
> ```bash
> grep -cF '${SONARQUBE_TOKEN}' ~/.claude.json   # precisa dar 1 ou mais
> grep -c 'squ_' ~/.claude.json                  # precisa dar 0
> ```
>
> Se a referência não estiver lá ou se aparecer `squ_`, remova o servidor, grave de novo com a referência e gere um token novo no SonarQube, porque o antigo ficou gravado em arquivo.
>
> ⚠️ A página do gerador avisa: "Do not share the generated configuration if it contains your SonarQube user token." Só trate a config como livre do token depois que a conferência acima passar.

## Passo 6 — Reiniciar a ferramenta de AI e testar

> Configuração salva. **Feche e reabra** a ferramenta de AI a partir de um terminal que tenha as env vars já exportadas (após `source ~/.zshrc` ou abrindo terminal novo).
>
> A ferramenta de AI precisa **herdar `SONARQUBE_TOKEN` do shell que a iniciou** para passar ao MCP server. Se você abriu a ferramenta antes de exportar a var, feche e reabra.

Após reiniciar, validar com duas operações de leitura:

1. **Listar projetos acessíveis**: deve retornar `<PROJECT_KEY>`
2. **Analisar arquivo conhecido** (ex.: um arquivo de código do projeto, como `<caminho/do/arquivo>`): deve retornar análise, mesmo sem issues

## Passo 7 — Confirmar

Se ambos os testes passaram:

> Setup do SonarQube MCP concluído.
>
> **Onde está o token:** [Keychain / 1Password / Bitwarden / ~/.zshrc]
> **Env vars:** `SONARQUBE_TOKEN`, `SONARQUBE_URL`
> **Config MCP:** gerada via ferramenta oficial, com o marcador trocado pela referência à variável `SONARQUBE_TOKEN` e conferida no Passo 5 (sem valor literal)
> **O token não passou pela conversa.** Ele fica exportado no ambiente da ferramenta de IA, que o repassa ao MCP e pode lê-lo. Veja "O que este setup garante e o que não garante" para reduzir o risco.
>
> O processo `phase-code-review` agora pode analisar arquivos modificados via SonarQube.

## Diagnóstico de erros comuns

| Sintoma                                  | Causa provável                                           | Solução                                                                                          |
| ---------------------------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `401 Unauthorized`                       | Token inválido/expirado, env var não chegou ao MCP ou a config ficou com o marcador `<YourSonarQubeUserToken>` | `[[ -n "$SONARQUBE_TOKEN" ]]` no terminal; conferência do Passo 5; gerar novo token se necessário; reiniciar ferramenta de AI |
| `403 Forbidden`                          | Permissões insuficientes                                 | Verificar permissões do usuário no SonarQube                                                     |
| MCP tools `mcp__sonarqube__*` ausentes   | Ferramenta de AI não foi reiniciada / env não passou     | Fechar e reabrir a partir de terminal com env vars; conferir com o teste do Passo 4 (o `printenv` mostraria o token) |
| `Connection refused`                     | Sem acesso ao on-premise                                 | VPN do time pode ser necessária                                                                  |

## Capacidades cobertas

O MCP do SonarQube cobre (nomes exatos das tools variam por ferramenta de AI):

- Analisar arquivo individual (snippet ou path)
- Buscar issues existentes em projetos
- Métricas de cobertura, complexidade, etc.
- Status do quality gate
- Buscar hotspots de segurança

## Referência rápida

- **Server:** `https://<SONARQUBE_URL>` (on-premise do time)
- **Project Key:** `<PROJECT_KEY>`
- **Token format:** `squ_` + 40 hex chars
- **Token settings:** https://<SONARQUBE_URL>/account/security
- **Gerador oficial de config MCP:** https://mcp.sonarqube.com/config-generator.html

## Nota sobre `sonar verify` (CLI)

O comando `sonar verify` da CLI `sonarqube-cli` requer **SonarQube Cloud** e **não funciona** com o servidor on-premise do time. Sempre usar o MCP para análise automatizada.

## Opcional: hook de segredos do CLI `sonar`

O kit não inclui hook de detecção de segredos. Se você quiser que a ferramenta de AI seja bloqueada ao ler arquivos com segredos detectados, instale o CLI `sonar` da SonarSource (https://github.com/SonarSource/sonarqube-cli) e rode, no próprio projeto, o comando de integração do CLI com a sua ferramenta de AI, conforme a documentação do CLI. É o CLI que gera e registra o hook no projeto.

Este passo é opcional. O restante deste setup não depende dele.
