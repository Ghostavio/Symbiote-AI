# Integração Clockify — Wrapper para timetracking duplo

Integração **opcional** para quem registra horas no **Clockify**, sozinho ou junto com o **7pace**. O wrapper `sync.sh` chama o `scripts/sync-7pace.sh` e o `sync-clockify.sh` local numa única invocação.

> **Não commite o `.env`.** Cada dev preenche o seu com as próprias credenciais. O `.env` está fora do pacote por segurança. Use o `.env.example` desta pasta (as mesmas chaves da seção 2 abaixo) como base, ou exporte as variáveis no shell.

## Arquivos desta pasta

```
.claude/integrations/timetracking/
  .env.example      ← modelo do .env (copie para .env e preencha)
  .env              ← opcional: completa o que não estiver exportado no shell
  sync.sh           ← wrapper: registra em 7pace + Clockify
  sync-clockify.sh  ← registra no Clockify (chamado pelo wrapper)
  README.md         ← este arquivo
```

## Setup (5 minutos)

### 1. (Opcional) MCP do Clockify, para uso direto pelo assistente de IA

**Se você seguiu a versão anterior deste guia**, faça isto antes dos passos abaixo. Ela mandava gravar o token literal no `~/.claude.json` ou no `.mcp.json` do projeto e clonar o servidor em `.claude/integrations/clockify-mcp`.

1. Remova o servidor antigo em cada escopo onde ele estiver: `claude mcp remove clockify --scope local`, `--scope project` e `--scope user`. No escopo `project`, confira também que a entrada `clockify` saiu do `.mcp.json`. Um servidor de mesmo nome no escopo local ou de projeto vale mais que o do escopo `user` (ver a [documentação de MCP do Claude Code](https://code.claude.com/docs/en/mcp)), e o registro antigo, com o token literal, continuaria em uso.
2. Troque a chave no Clockify: a antiga ficou gravada em arquivo. Se o `.mcp.json` foi commitado, ela continua no histórico do git, e só a troca a invalida.
3. Apague a pasta `.claude/integrations/clockify-mcp`, com o clone e o `node_modules`, e clone de novo fora do projeto, como abaixo. A pasta fica fora do controle de versão do projeto: apagá-la segue a linha de apagar da [política de automação](../../../templates/project-reference.template.md#política-de-automação), que no padrão do kit fica com você, não com o agente.

O servidor é de terceiro: [https-eduardo/clockify-mcp-server](https://github.com/https-eduardo/clockify-mcp-server). Clone fora do projeto, para não pôr outro repositório e `node_modules` dentro dele, e fixe um commit, para saber que código você roda:

```bash
git clone https://github.com/https-eduardo/clockify-mcp-server.git "$HOME/mcp-servers/clockify-mcp-server"
cd "$HOME/mcp-servers/clockify-mcp-server"
git checkout 81debd80a57ebe8df3351af6b53d6bc1bd0befde
npm ci
```

O repositório não publica tags. O commit acima era o mais recente da `main` em 29/11/2026. Antes de trocar por outro, leia o que mudou. O `npm ci` instala as versões do `package-lock.json` do repositório, inclusive o `tsx` usado abaixo.

O token vem do ambiente, nunca escrito em arquivo de configuração. Exporte `CLOCKIFY_API_TOKEN` no shell de onde você abre a ferramenta de IA (ver a seção 2). No Claude Code, registre o servidor só para você (escopo `user`, gravado no `~/.claude.json`), com uma referência à variável no lugar do valor:

```bash
claude mcp add --env 'CLOCKIFY_API_TOKEN=${CLOCKIFY_API_TOKEN}' --transport stdio --scope user \
  clockify -- "$HOME/mcp-servers/clockify-mcp-server/node_modules/.bin/tsx" \
  "$HOME/mcp-servers/clockify-mcp-server/src/index.ts" --local
```

As aspas simples impedem o shell de trocar `${CLOCKIFY_API_TOKEN}` pelo valor: a configuração guarda só o nome. A [documentação de MCP do Claude Code](https://code.claude.com/docs/en/mcp) descreve a expansão de `${VAR}` nos campos `command`, `args`, `env`, `url` e `headers` e diz que, se a variável não estiver no ambiente, `claude mcp list` mostra um aviso de variável ausente para o servidor. Depois de cada `claude mcp add`, confira que o arquivo guarda a referência e não o valor (o comando só conta as linhas, não mostra o conteúdo):

```bash
grep -cF '${CLOCKIFY_API_TOKEN}' ~/.claude.json
```

Resultado `0` quer dizer que a referência não está lá: remova o servidor com `claude mcp remove clockify`, registre de novo com o comando acima e troque o token no Clockify se ele chegou a ficar gravado.

Não registre o servidor no `.mcp.json` do projeto: esse arquivo é versionado, e o caminho do clone é da sua máquina. No Cursor, a sintaxe é outra: use `"CLOCKIFY_API_TOKEN": "${env:CLOCKIFY_API_TOKEN}"` no bloco `env` do servidor, no `~/.cursor/mcp.json` (global), e não no `.cursor/mcp.json` do projeto (ver a [documentação de MCP do Cursor](https://cursor.com/docs/context/mcp)). Em outra ferramenta de IA, confira na documentação dela como o arquivo de MCP lê variável de ambiente. Se ela não ler, não grave o token no arquivo: use só o `sync-clockify.sh`.

O servidor dá à ferramenta de IA o que a sua chave permite no Clockify, inclusive criar, editar e apagar entradas de tempo. Registrar e apagar horas por ele seguem a [política de automação](../../../templates/project-reference.template.md#política-de-automação) da referência do projeto, como pelos scripts.

### 2. Preencher credenciais

O `sync-clockify.sh` lê `CLOCKIFY_API_TOKEN`, `CLOCKIFY_WORKSPACE_ID` e `CLOCKIFY_PROJECT_ID` do ambiente. O recomendado é exportar o token no shell, lido do Keychain ou de um secret manager, do mesmo jeito que o `SEVENPACE_API_TOKEN` no [`setup-7pace`](../../../processes/setup-7pace.md) (troque o nome do item e da variável). Os ids não são segredo.

Exportado, o token fica no ambiente da ferramenta de IA aberta desse shell, que pode lê-lo. Veja "O que este setup garante e o que não garante" no [`setup-7pace`](../../../processes/setup-7pace.md): vale o mesmo para o Clockify. Troque a chave no Clockify se ela aparecer numa conversa, num log ou num arquivo versionado, e não rode `env`, `printenv` nem `bash -x` com ela carregada.

O `.env` desta pasta é opcional. Fora do `--dry-run`, e só quando falta alguma das três variáveis, ele completa o que não estiver exportado. O que está exportado no shell vale mais que o `.env`. Deixe nele só atribuições simples de valor literal a variáveis `CLOCKIFY_*` e `SEVENPACE_*`, como no modelo, para o `--dry-run` conseguir conferir o projeto (ver abaixo). Para usá-lo, copie o `.env.example` para `.env` e preencha só o que faltar (troque cada valor de exemplo pelo valor real):

```bash
# Clockify: https://app.clockify.me/user/preferences, aba API, Generate
CLOCKIFY_API_TOKEN=seu_token_aqui
CLOCKIFY_WORKSPACE_ID=seu_workspace_id_aqui
CLOCKIFY_PROJECT_ID=seu_project_id_aqui
# Opcional: só para listar entradas (o sync-clockify.sh não usa)
CLOCKIFY_USER_ID=seu_user_id_aqui
```

Se puser o token no `.env`, ele fica em texto puro dentro da pasta do projeto, onde a ferramenta de IA trabalha. Restrinja a permissão (`chmod 600 .claude/integrations/timetracking/.env`) e não peça à IA que abra o arquivo. Para o 7pace, use a skill [`setup-7pace`](../../../processes/setup-7pace.md): o `scripts/sync-7pace.sh` só lê este `.env` como fallback legado.

No `--dry-run`, o `sync-clockify.sh` não executa o `.env` nem chama a API. Com as três variáveis exportadas no shell, o envio real também não executa o `.env`, e a prévia mostra o `CLOCKIFY_PROJECT_ID` do ambiente. Se faltar alguma das três (exportada vazia conta como faltando), o envio real executa o `.env`, mesmo com o projeto exportado, e o código do arquivo pode trocar o projeto ou impedir o envio. Nesse caso, a prévia lê o `.env` como texto e só mostra um `projectId` no payload quando o arquivo inteiro é declarativo, isto é, quando cada linha é uma destas:

- vazia ou só com espaços e tabulações;
- um comentário, começado por `#`;
- uma atribuição simples de valor literal a uma variável `CLOCKIFY_*` ou `SEVENPACE_*`: `NOME=valor`, `NOME='valor'` ou `NOME="valor"`, com ou sem `export` antes e com um comentário opcional no fim, depois de um espaço ou tabulação. Sem aspas, o valor só tem letras sem acento, dígitos e `_ . , : / @ % + = -`. Entre aspas simples, vale qualquer caractere ASCII visível e o espaço, menos a aspa simples. Entre aspas duplas, o mesmo, menos `"`, `$`, `` ` ``, `\` e `!`.

Num arquivo declarativo, o projeto exportado vale mais, como no envio real. Sem ele, vale a última atribuição de `CLOCKIFY_PROJECT_ID` no arquivo, como no shell. Qualquer outra coisa, em qualquer linha, faz a prévia avisar que o projeto não foi conferido, com o número da linha e sem mostrar o conteúdo dela: um `if` ou um `case`, uma função, `source`, `;`, `&&`, um `$` ou uma crase fora de aspas simples, aspas que atravessam linhas, `return`, `exit`, `unset`, um heredoc, uma atribuição a uma variável de outro nome (como `PATH` ou `OUTRA`), e uma `\` no fim da linha ou um CR de arquivo salvo no Windows fora de um comentário. Dentro de um comentário, a `\` e o CR fazem parte dele e não mudam nada. O envio real executa o `.env`, e a linha de um ramo que não roda não vale para ele: a prévia não tem como saber o resultado sem executar o arquivo. O aviso diz quais das três variáveis faltam no ambiente. Para conferir o projeto, deixe o `.env` só com atribuições simples, ou exporte no shell as variáveis que faltam: com as três exportadas, o envio real deixa de executar o `.env`. Exportar só `CLOCKIFY_PROJECT_ID` não basta se o token ou o workspace ainda vierem do `.env`. O token do arquivo não entra no ambiente nem na saída.

**Como obter os IDs do Clockify** (com `CLOCKIFY_API_TOKEN` já exportado, para o token não ficar no histórico do shell; o cabeçalho vai ao `curl` pela entrada padrão, fora dos argumentos que o `ps` lista):
```bash
# Workspace ID
printf 'X-Api-Key: %s\n' "$CLOCKIFY_API_TOKEN" | curl -s -H @- \
  https://api.clockify.me/api/v1/workspaces \
  | python3 -c "import sys,json; [print(f'{w[\"id\"]}  {w[\"name\"]}') for w in json.load(sys.stdin)]"

# Project ID (substituir <CLOCKIFY_WORKSPACE_ID> e <CLOCKIFY_PROJECT_NAME>, o nome do projeto no Clockify)
printf 'X-Api-Key: %s\n' "$CLOCKIFY_API_TOKEN" | curl -s -H @- \
  "https://api.clockify.me/api/v1/workspaces/<CLOCKIFY_WORKSPACE_ID>/projects?name=<CLOCKIFY_PROJECT_NAME>" \
  | python3 -c "import sys,json; [print(f'{p[\"id\"]}  {p[\"name\"]}') for p in json.load(sys.stdin)]"
```

### 3. Usar

Use o wrapper `sync.sh` (nesta pasta) — registra no **7pace E no Clockify** de uma vez, com os mesmos argumentos do `sync-7pace.sh`.

A descrição entra por arquivo, nunca no texto do comando. Crie uma pasta temporária fora do repositório com `mktemp -d`, que mostra o caminho (`<pasta>` abaixo), e grave nela a descrição em `descricao.txt`, numa linha só, com a ferramenta de edição de arquivos (não pelo shell). O comando só roda se o arquivo existe e tem texto. O passo a passo, com a limpeza do arquivo e da pasta no fim, está no Passo 2 do [`timesync`](../../../processes/timesync.md).

```bash
grep -q '[^[:space:]]' "<pasta>/descricao.txt" && ./.claude/integrations/timetracking/sync.sh \
  --description "$(cat "<pasta>/descricao.txt")" \
  --start "2026-01-14T14:00:00-03:00" \
  --end "2026-01-14T16:00:00-03:00" \
  --work-item-id 1234

# Dry run (não envia nada)
grep -q '[^[:space:]]' "<pasta>/descricao.txt" && ./.claude/integrations/timetracking/sync.sh \
  --description "$(cat "<pasta>/descricao.txt")" \
  --start "2026-01-15T09:00:00-03:00" \
  --end "2026-01-15T10:00:00-03:00" \
  --work-item-id 1234 \
  --dry-run
```

Se você só registra no 7pace (sem Clockify), use `scripts/sync-7pace.sh` diretamente.

### Retomar após falha parcial

Se o `descricao.txt` já tem a descrição de outra sessão, grave nele de novo, com a ferramenta de edição de arquivos, a descrição da sessão original. Depois, reutilize os outros argumentos da sessão original e acrescente `--provider clockify` ou `--provider 7pace` para enviar somente ao provedor pendente. O wrapper mantém o prefixo do work item no Clockify e a exceção para `Daily`. Você pode combinar com `--dry-run` para conferir o payload antes do envio.

Se houve timeout, falha de rede ou resposta inconclusiva, confira no provedor se a entrada existe antes de retomar. Sem a opção `--provider`, o wrapper continua executando 7pace primeiro e só chama Clockify se o 7pace tiver sucesso. Uma retomada explícita para Clockify retorna erro se o token ou o workspace estiver ausente.

### 4. (Opcional) Automatizar com a memória do assistente

Salve uma preferência no seu assistente de IA indicando os provedores de controle de tempo ativos no projeto (ex.: somente Clockify via `sync-clockify.sh`, ou 7pace + Clockify via o wrapper `sync.sh`). A skill canônica [`timesync`](../../../processes/timesync.md) lê essa preferência automaticamente.

## Regras específicas do Clockify

1. **Prefixo `{WorkItemId}:` na descrição:** como o Clockify não tem vínculo nativo com o tracker, use `{WorkItemId}: {nome}` (ex.: `1234: Setup e Infraestrutura`). **Exceção:** a Daily é sempre apenas `Daily` (sem prefixo e sem "Scrum").
2. **Fuso explícito:** passe `--start` e `--end` com o offset local válido na data da sessão (por exemplo, `-03:00`) ou com `Z` para UTC. O script envia os instantes em UTC.
3. **`projectId`:** configure `CLOCKIFY_PROJECT_ID` (no shell ou no `.env`) para vincular as entradas ao projeto correto. Sem ele, o script envia a entrada sem projeto e não avisa.
4. **Endpoints essenciais da API v1** (`https://api.clockify.me/api/v1`, header `X-Api-Key`):
   - Criar: `POST /workspaces/{workspaceId}/time-entries`
   - Listar: `GET /workspaces/{workspaceId}/user/{userId}/time-entries?start=...&end=...`
   - Atualizar: `PUT /workspaces/{workspaceId}/time-entries/{id}`
   - Deletar: `DELETE /workspaces/{workspaceId}/time-entries/{id}`

### Checklist específico do Clockify

- [ ] Cada entrada vinculada a item do tracker tem prefixo `{WorkItemId}: ` (exceto `Daily`)
- [ ] Timestamps representam o fuso pretendido (`Z` para UTC ou offset local explícito)
- [ ] `projectId` preenchido corretamente em todas as entradas
- [ ] Dailies registradas como `Daily` (sem prefixo)
