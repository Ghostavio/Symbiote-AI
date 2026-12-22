---
name: setup-7pace
description: "Use quando a integração com 7pace Timetracker não estiver configurada no ambiente, ou quando o script `sync-7pace.sh` falhar por falta de token."
---

# Setup 7pace Timetracker

Configura o token do 7pace como variável de ambiente, sem que ele passe pela conversa com a IA. O script `scripts/sync-7pace.sh` lê o token dessa variável. A seção abaixo diz o que isso garante e o que não garante.

## ⚠️ Regra crítica de segurança

**O usuário NUNCA deve colar o token na conversa com o AI.** Toda manipulação do token acontece no terminal do usuário. A IA orienta os passos, e o valor do token você digita ou cola só no seu terminal, rumo ao destino final (Keychain, secret manager ou arquivo de configuração).

Se em qualquer momento o usuário oferecer colar o token na conversa, **recusar** e redirecioná-lo a fazer no próprio terminal seguindo os passos abaixo.

## O que este setup garante e o que não garante

Garante:

- O token não passa pela conversa. Você o cola num prompt do terminal ou no app do gerenciador de senhas. O `setup-7pace.sh` e o `setup-7pace.ps1` escondem o que você digita, e o `security ... -w`, com o `-w` por último, pergunta o valor. Nesses caminhos o token não fica no histórico do shell.
- Os comandos que a IA roda citam a variável pelo nome (`$SEVENPACE_API_TOKEN`). O valor não aparece no texto do comando nem na saída dos scripts do kit.
- O `sync-7pace.sh` entrega o cabeçalho com o token ao `curl` pela entrada padrão, então o token não aparece nos argumentos do `curl`, que são o que o `ps` lista. Ele continua no ambiente do processo (ver abaixo).
- No modo arquivo, o `~/.7pace` é criado com permissão 600, e só o seu usuário o lê.

Não garante:

- Que a IA não tenha acesso ao token. Ele fica exportado no ambiente do shell, e a ferramenta de IA aberta a partir desse shell herda a variável. Qualquer comando que ela rode pode ler o valor, por exemplo com `printenv`.
- No modo arquivo, o `~/.7pace` guarda o token em texto puro. A permissão 600 barra os outros usuários comuns da máquina, não os processos do seu usuário, e a ferramenta de IA roda como você.
- No Keychain, o `~/.7pace` guarda só o comando que lê o item, mas o valor lido vai para o ambiente do mesmo jeito. O item criado pelo `security` deixa o próprio `security` lê-lo sem aviso (ver `man security`), então qualquer processo do seu usuário que rode `security find-generic-password` também lê o token.
- Depuração com `bash -x` ou `set -x` imprime os comandos já expandidos, com o token.
- No 1Password (opção 2), no macOS e no Linux, a autorização da CLI dada num terminal vale também para os processos abertos nele, segundo a [documentação do 1Password](https://www.1password.dev/cli/app-integration-security/). A ferramenta de IA aberta desse terminal pode rodar `op` e ler outros itens da conta sem novo pedido, até a autorização expirar (10 minutos sem uso, 12 horas no máximo) ou até você travar o app do 1Password.

Para reduzir o risco:

- Gere o token com o menor privilégio e a validade mais curta que o 7pace permitir. Revogue o token quando parar de usar e troque-o se ele aparecer numa conversa, num log ou num arquivo versionado.
- Prefira o Keychain ou um gerenciador de senhas ao texto puro, e mantenha o `~/.7pace` com permissão 600.
- No 1Password, trave o app depois que o shell carregar o token e antes de abrir a ferramenta de IA (opção 2, item 5).
- Não rode `env`, `printenv`, `set -x` nem `bash -x` com o token carregado, e não peça à IA que abra o `~/.7pace`, o rc ou um `.env`.
- Depois de colar o token, copie outra coisa: a área de transferência pode ser lida por qualquer processo do seu usuário.

## Passo 1 — Gerar token

Apresentar ao usuário:

> Você precisa gerar um token de API no 7pace.
>
> 1. Acesse: https://<AZURE_ORG>.visualstudio.com/<AZURE_PROJECT>/_apps/hub/7pace.Timetracker.Configuration#apiSettings
> 2. Clique em **Create New Token**
> 3. Copie o token (mantenha aberto na clipboard temporariamente — você vai colá-lo no seu terminal no próximo passo, **não nesta conversa**)

## Passo 2 — Escolher onde armazenar

Perguntar ao usuário:

> Onde você quer armazenar o token? Numere a opção:
>
> 1. **macOS Keychain** — encrypted at rest, integrado ao OS (recomendado para macOS)
> 2. **1Password CLI (`op`)** — se você já tem conta 1Password
> 3. **Bitwarden CLI (`bw`)** — alternativa gratuita open-source
> 4. **Script de configuração**: grava o token em `~/.7pace` (ou, no macOS, no Keychain) e dá `source` desse arquivo no `~/.zshrc`/`~/.bashrc`. O rc não guarda o token, então abrir o rc num editor com IA não mostra o valor.
> 5. **Outro secret manager** — me diga qual e eu te oriento

Aguardar a resposta antes de prosseguir. Para o passo 3, seguir apenas a opção escolhida.

## Passo 3 — Configurar conforme escolha

### Opção 1: macOS Keychain

Apresentar ao usuário (para o usuário rodar no terminal dele):

> Cole estes comandos um a um no seu terminal. O primeiro vai pedir o token interativamente — cole quando solicitado:
>
> ```bash
> # Armazenar token no Keychain (-w sem valor faz prompt interativo silencioso)
> security add-generic-password -s '7pace-api-token' -a "$USER" -w
> ```
>
> Em seguida, edite seu `~/.zshrc` (ou `~/.bashrc` se usar bash) e adicione:
>
> ```bash
> # 7pace Timetracker — token via macOS Keychain
> export SEVENPACE_API_TOKEN=$(security find-generic-password -s '7pace-api-token' -w 2>/dev/null)
> export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
> ```
>
> Recarregue o shell:
>
> ```bash
> source ~/.zshrc
> ```

### Opção 2: 1Password CLI (`op`)

Apresentar ao usuário:

> 1. No app do 1Password, crie um item do tipo **API Credential** com o título `7pace Timetracker` e cole o token no campo da credencial.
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
> 4. Edite seu `~/.zshrc` adicionando (troque `<REFERENCIA_COPIADA>` pela referência do passo 2):
>
> ```bash
> # 7pace Timetracker — token via 1Password
> export SEVENPACE_API_TOKEN=$(op read '<REFERENCIA_COPIADA>' 2>/dev/null)
> export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
> ```
>
> Recarregue: `source ~/.zshrc`
>
> 5. Depois que o shell carregar o token e antes de abrir a ferramenta de IA, trave o app do 1Password. Pela [documentação do 1Password](https://www.1password.dev/cli/app-integration-security/), travar o app revoga as autorizações da CLI, e cada `op` novo pede autorização de novo. O token já exportado continua no ambiente. Se, com a ferramenta de IA aberta, o 1Password pedir uma autorização que você não pediu, negue.

### Opção 3: Bitwarden CLI (`bw`)

Apresentar ao usuário:

> 1. No app ou no cofre web do Bitwarden, crie um item do tipo **Login** com o nome `7pace Timetracker` e cole o token no campo de senha. Use um nome que nenhum outro item tenha: o `bw get` dá erro quando mais de um item bate com a busca.
>
> 2. No seu terminal, e não no terminal da ferramenta de IA, entre na conta (só na primeira vez) e trave o cofre em seguida. O `bw login` mostra uma chave de sessão, que vale até um `bw lock` ou `bw logout`:
>
> ```bash
> bw login
> bw lock
> ```
>
> 3. Edite seu `~/.zshrc` adicionando a função abaixo. Ela não lê nada ao abrir o shell: você a chama quando precisar do token.
>
> ```bash
> # 7pace Timetracker: token via Bitwarden, carregado sob demanda
> carregar_7pace() {
>   local sessao token
>   sessao="$(bw unlock --raw)" || return 1
>   BW_SESSION="$sessao" bw sync >/dev/null
>   if ! token="$(BW_SESSION="$sessao" bw get password '7pace Timetracker')" || [ -z "$token" ]; then
>     echo "carregar_7pace: não consegui ler o item '7pace Timetracker'" >&2
>     bw lock >/dev/null
>     return 1
>   fi
>   export SEVENPACE_API_TOKEN="$token"
>   export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
>   bw lock >/dev/null
> }
> ```
>
> 4. Recarregue (`source ~/.zshrc`) e, antes de abrir a ferramenta de IA, rode `carregar_7pace` no mesmo terminal. Ela pede a senha mestra, traz o cofre (`bw sync`), lê o item e trava o cofre de novo (`bw lock`). Se o item não existir, se mais de um item bater com o nome ou se a senha vier vazia, ela avisa, trava o cofre, não exporta nada e termina com erro. A chave de sessão do cofre fica só numa variável local da função e não é exportada. Assim, a ferramenta de IA herda o token do 7pace, mas não uma sessão que abre o cofre inteiro.
>
> Não ponha `export BW_SESSION=...` no rc: todo processo aberto daquele shell, inclusive a ferramenta de IA, herdaria uma sessão que lê qualquer item do cofre.
>
> Os comandos seguem a [documentação do Bitwarden CLI](https://bitwarden.com/help/cli/) (`login`, `unlock --raw`, `BW_SESSION`, `sync`, `get password`, `lock`). O kit não os executou contra um cofre real.

### Opção 4: Script de configuração

**macOS / Linux / WSL** (`scripts/setup-7pace.sh`):

> Rode no seu terminal (no diretório do repo):
>
> ```bash
> ./scripts/setup-7pace.sh
> ```
>
> O script vai:
> 1. Detectar seu OS e shell (zsh/bash) e o arquivo rc correto
> 2. **Em macOS**: oferecer escolha entre **(a) macOS Keychain** (recomendado,
>    encrypted at rest — `~/.7pace` contém apenas `security find-generic-password`,
>    não o token) ou **(b) arquivo plain-text em `~/.7pace`** (chmod 600).
>    **Em Linux/WSL**: usa direto o arquivo plain-text.
> 3. Pedir a base URL e o token. No Keychain, quem pede o token é o próprio
>    `security` (o `-w` vai por último, sem valor); no arquivo, o script pede com
>    input oculto. Nos dois casos o token não fica no histórico do shell.
> 4. Gravar conforme a escolha (Keychain ou `~/.7pace`), com aspas escapadas
> 5. Adicionar a linha `source ~/.7pace` no seu `~/.zshrc` ou `~/.bashrc`
>
> Depois do script, recarregue: `source ~/.zshrc` (ou abra novo terminal).

**Windows (PowerShell 7 ou mais novo)** (`scripts/setup-7pace.ps1`):

> Rode com o `pwsh`, no diretório do repo:
>
> ```powershell
> pwsh -File .\scripts\setup-7pace.ps1
> ```
>
> O script exige o PowerShell 7 ou mais novo. No Windows PowerShell 5.1, ele recusa
> logo no começo e não grava nada. Para instalar o PowerShell 7, veja a
> [página da Microsoft](https://learn.microsoft.com/powershell/scripting/install/installing-powershell-on-windows).
>
> Equivalente do `.sh`: pede o token via `Read-Host -AsSecureString` (input oculto),
> grava em `$HOME\.7pace.ps1` com ACL restrita ao seu usuário, e adiciona
> `. $HOME\.7pace.ps1` no `$PROFILE` do PowerShell 7. Para usar o token, abra um
> novo `pwsh`. Se a janela usa o mesmo perfil do `pwsh`, rode `. $PROFILE` nela.
> No console da extensão PowerShell do VS Code, que tem seu próprio perfil,
> abra um terminal `pwsh` ou rode `. $HOME\.7pace.ps1` para carregar o token
> só na sessão atual do PowerShell 7.
>
> O Windows PowerShell 5.1 usa outro perfil. Trabalhe no `pwsh` para carregar
> as variáveis `SEVENPACE_*` automaticamente.
>
> Se você usa WSL ao invés do PowerShell nativo, rode o `.sh` dentro do WSL.

**O que o arquivo separado muda (em qualquer OS):** o `~/.zshrc` e o `$PROFILE` não
guardam o token, então abrir esses arquivos num editor com IA não mostra o valor.
O arquivo separado (`~/.7pace` ou `$HOME\.7pace.ps1`) continua legível por qualquer
processo do seu usuário, inclusive a ferramenta de IA, e o token fica exportado no
ambiente do shell. Não peça à IA que abra esse arquivo. Ver "O que este setup
garante e o que não garante", no início desta página.

### Opção 5: Outro secret manager

Pedir ao usuário para descrever qual ferramenta usa. O padrão geral:

1. Armazenar token na ferramenta (sem expor na conversa)
2. No `~/.zshrc`, exportar a env var lendo da ferramenta:
   ```bash
   export SEVENPACE_API_TOKEN=$(<comando-da-ferramenta>)
   export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
   ```

## Passo 4 — Validar configuração (sem revelar token)

Após o usuário confirmar que recarregou o shell, validar via Bash tool:

```bash
[[ -n "${SEVENPACE_API_TOKEN}" ]] && echo "✓ SEVENPACE_API_TOKEN está configurado" || echo "✗ SEVENPACE_API_TOKEN NÃO está visível"
[[ -n "${SEVENPACE_BASE_URL}" ]] && echo "✓ SEVENPACE_BASE_URL: $SEVENPACE_BASE_URL" || echo "✗ SEVENPACE_BASE_URL NÃO está visível"
```

> **Importante:** este comando só revela "set"/"not set", nunca o valor do token.

Se algum sair como "NÃO está visível":
- Para Keychain/1Password/Bitwarden: o comando de leitura pode estar falhando (verificar autenticação no secret manager). No Bitwarden, confirme que você rodou `carregar_7pace` no mesmo terminal de onde abriu a ferramenta de IA
- Para `~/.zshrc` direto: confirmar que o usuário recarregou o shell (`source ~/.zshrc`) ou abriu novo terminal
- Reiniciar a aplicação de AI também pode ser necessário (ela herda env vars do shell que a iniciou — se foi iniciada antes do export, não tem)

## Passo 5 — Testar conexão

Validar que o token funciona contra a API do 7pace:

```bash
printf 'Authorization: Bearer %s\n' "$SEVENPACE_API_TOKEN" | \
  curl -q -s --proto =https --tlsv1.2 -g -o /dev/null -w "HTTP %{http_code}\n" -H @- \
  -- "$SEVENPACE_BASE_URL/api/odata/v3.2/workLogsOnly?\$top=1"
```

Esperado: `HTTP 200`. Se 401: token inválido (regenerar). Se 403: permissões. Se outro: VPN ou conectividade.

> **Nota:** o comando cita `$SEVENPACE_API_TOKEN` pelo nome, e o cabeçalho chega ao `curl` pela entrada padrão (`-H @-`). O valor não aparece no texto do comando, na saída nem nos argumentos do `curl`, que são o que o `ps` lista. Ele continua no ambiente da sessão (ver "O que este setup garante e o que não garante").

## Passo 6 — Teste end-to-end (criar + deletar worklog)

Para garantir que escrita funciona, criar uma entrada de teste e deletar em seguida.

O teste registra horas e apaga um lançamento, duas ações da [política de automação](../templates/project-reference.template.md#política-de-automação). No padrão do kit, registrar horas pede a confirmação do usuário, e apagar fica com ele: mostre o bloco abaixo, já com os valores, e peça que o usuário o rode no terminal dele. Se o projeto registrou outro valor para essas ações, siga o valor registrado.

Antes de rodar, identificar um **work item de teste** (`<TEST_WI>`):

1. Consultar o mecanismo de memória/contexto da ferramenta de AI por um work item container já registrado (o item que o time reserva para atividades sem item específico)
2. Se não encontrar, perguntar ao usuário:
   > Qual ID de work item o teste pode usar? Ele cria uma entrada de teste e a apaga em seguida, então não fica nenhum registro.

```bash
# Substitua <TEST_WI> pelo ID identificado acima
# e <7PACE_ACTIVITY_ID_DESENVOLVIMENTO> pelo GUID do seu tenant (ver Activity Types abaixo)
TEST_WI=<TEST_WI>

# Criar (timestamp ISO 8601 com fuso explícito, length em segundos)
# O cabeçalho com o token vai pela entrada padrão (-H @-), fora do ps
RESPONSE=$(printf 'Authorization: Bearer %s\n' "$SEVENPACE_API_TOKEN" | curl -q -s --proto =https --tlsv1.2 -g -X POST \
  -H @- \
  -H "Content-Type: application/json" \
  -d "{
    \"workItemId\": $TEST_WI,
    \"timeStamp\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",
    \"length\": 60,
    \"activityTypeId\": \"<7PACE_ACTIVITY_ID_DESENVOLVIMENTO>\",
    \"comment\": \"TESTE AUTOMATICO - deletar\"
  }" \
  -- "$SEVENPACE_BASE_URL/api/rest/workLogs?api-version=3.2")
ID=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('id',''))")
echo "Worklog criado: $ID"

# Deletar
printf 'Authorization: Bearer %s\n' "$SEVENPACE_API_TOKEN" | \
  curl -q -s --proto =https --tlsv1.2 -g -o /dev/null -w "Delete HTTP %{http_code}\n" -X DELETE -H @- \
  -- "$SEVENPACE_BASE_URL/api/rest/workLogs/$ID?api-version=3.2"
```

Esperado: ID retornado + `Delete HTTP 200`.

## Passo 7 — Confirmar

Se tudo passou:

> Setup do 7pace concluído.
>
> **Onde está o token:** [escolha do usuário: Keychain / 1Password / Bitwarden / ~/.7pace / ~/.zshrc]
> **Env vars exportadas:** `SEVENPACE_API_TOKEN`, `SEVENPACE_BASE_URL`
> **O token não passou pela conversa.** Ele fica exportado no ambiente do shell e da ferramenta de IA aberta a partir dele, que pode lê-lo. Veja "O que este setup garante e o que não garante" para reduzir o risco.
>
> Como usar: a descrição da atividade entra por arquivo, nunca no texto do comando. O Passo 2 do [`timesync`](timesync.md) cria a pasta (`<pasta>`), grava a descrição em `descricao.txt` e apaga os dois no fim:
> ```bash
> grep -q '[^[:space:]]' "<pasta>/descricao.txt" && scripts/sync-7pace.sh \
>   --description "$(cat "<pasta>/descricao.txt")" \
>   --start "2026-01-14T14:00:00-03:00" \
>   --end "2026-01-14T16:00:00-03:00" \
>   --work-item-id 1234
> ```

## Migração de `.env` legado

Se o projeto tem `.claude/integrations/timetracking/.env` antigo com as chaves `SEVENPACE_*`, o script `sync-7pace.sh` ainda funciona via fallback. Para migrar:

1. Configurar env vars seguindo este setup
2. Validar que funciona (Passo 5)
3. Tirar do `.env` só as linhas `SEVENPACE_*`. Apague o arquivo só se você não usa o Clockify: o `sync-clockify.sh` lê as chaves `CLOCKIFY_*` desse mesmo arquivo. Sem elas, e sem as mesmas variáveis exportadas no shell, o wrapper `sync.sh` pula o Clockify sem erro.

O `.env` fica fora do controle de versão. Tirar as linhas e apagar o arquivo seguem a linha de apagar da [política de automação](../templates/project-reference.template.md#política-de-automação): no padrão do kit, quem faz é o usuário, e o agente mostra o que tirar.

Não apague a pasta `.claude/integrations/timetracking/`: ela guarda o wrapper e o adaptador do Clockify.

## Referência rápida — Activity Types

Os GUIDs são do seu tenant do 7pace. Substitua os marcadores pelos valores de `GET /api/rest/activityTypes?api-version=3.2`.

| Nome              | ID                                     |
| ----------------- | -------------------------------------- |
| Desenvolvimento   | `<7PACE_ACTIVITY_ID_DESENVOLVIMENTO>`  |
| Operação          | `<7PACE_ACTIVITY_ID_OPERACAO>`         |
| Reunião           | `<7PACE_ACTIVITY_ID_REUNIAO>`          |
| Rituais Scrum     | `<7PACE_ACTIVITY_ID_RITUAIS_SCRUM>`    |
| Planejamento      | `<7PACE_ACTIVITY_ID_PLANEJAMENTO>`     |
| Homologação       | `<7PACE_ACTIVITY_ID_HOMOLOGACAO>`      |
| Treinamento       | `<7PACE_ACTIVITY_ID_TREINAMENTO>`      |

## Referência rápida — API

- **Base URL:** `https://<SEVENPACE_ORG>.timehub.7pace.com`
- **OData (leitura):** `GET /api/odata/v3.2/workLogsOnly`
- **REST (escrita):** `POST /api/rest/workLogs?api-version=3.2`
- **REST (atualização):** `PATCH /api/rest/workLogs/{id}?api-version=3.2`
- **REST (deleção):** `DELETE /api/rest/workLogs/{id}?api-version=3.2`
- **Auth:** `Authorization: Bearer {token}`
- **Campos obrigatórios (POST):** `workItemId`, `length` (segundos), `timeStamp` (ISO 8601)
- **Campos opcionais:** `comment`, `activityTypeId`
