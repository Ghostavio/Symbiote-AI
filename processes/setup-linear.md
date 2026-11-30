---
name: setup-linear
description: "Use quando o tracker do projeto for Linear e o MCP Server oficial do Linear não estiver configurado para a ferramenta de IA em uso (Claude Code, Antigravity, Gemini CLI, Codex, Cursor, VSCode/Copilot). Alternativa ao setup-azure-mcp e setup-jira para times que usam Linear."
---

# Setup Linear (MCP oficial e API)

Configura o acesso ao **Linear** (SaaS) para que o agente consulte issues e roadmap, crie e vincule itens, comente e — quando a política de automação do projeto permitir — mova estados de workflow. Escolha **uma** das opções abaixo.

> **Política de automação:** no padrão do kit, mudar o estado de itens no board fica com a pessoa (`só a pessoa` em [Política de automação](../templates/project-reference.template.md#política-de-automação)). Se o time quiser restringir o agente a leitura desde o conector, use o endpoint somente leitura (`/mcp/readonly`) da Opção A.

---

## Opção A — Linear Remote MCP (oficial, OAuth 2.1) — recomendado

Servidor hospedado oficialmente pelo Linear via **Streamable HTTP**, com autenticação **OAuth 2.1** (sem API key em arquivo) e possibilidade de limitar o acesso a times específicos durante a autorização.

- **Documentação oficial:** https://linear.app/docs/mcp
- **Endpoint leitura e escrita:** `https://mcp.linear.app/mcp`
- **Endpoint somente leitura:** `https://mcp.linear.app/mcp/readonly` (expõe apenas ferramentas de consulta — útil quando o time não delega escritas no Linear ao agente)

### Configuração por ferramenta de IA

- **Claude Code:**
  ```bash
  claude mcp add --transport http linear https://mcp.linear.app/mcp
  # para somente leitura: https://mcp.linear.app/mcp/readonly
  # depois rode /mcp na sessão e conclua o login OAuth no navegador
  ```
- **Codex:**
  ```bash
  codex mcp add linear --url https://mcp.linear.app/mcp
  codex mcp login linear
  ```
- **Antigravity / Gemini CLI (`~/.gemini/config/mcp_config.json`):** suporta Streamable HTTP (`/mcp`) nativamente; se o cliente exigir Stdio, use o bridge `mcp-remote`:
  ```json
  {
    "mcpServers": {
      "linear": {
        "command": "npx",
        "args": ["-y", "mcp-remote", "https://mcp.linear.app/mcp"]
      }
    }
  }
  ```
- **Cursor / VSCode + Copilot (`.mcp.json` ou configurações MCP da ferramenta):** registre o endpoint Streamable HTTP `https://mcp.linear.app/mcp` (ou o bloco `mcp-remote` acima quando o cliente só aceitar Stdio) e conclua o OAuth no navegador.

---

## Opção B — API GraphQL do Linear (fallback sem MCP / ambientes headless)

Use apenas quando o cliente de IA não suportar MCP remoto ou quando a equipe operar via scripts/automação.

- **Endpoint:** `https://api.linear.app/graphql`
- **Credencial:** gere uma Personal API Key nas configurações de segurança da conta no Linear e exporte no ambiente (`LINEAR_API_KEY`) usando cofre/secret manager ou `.env` fora do git (`chmod 600`). **Nunca** grave o token em arquivo versionado nem passe a chave em argumentos visíveis no `ps`.
- **Teste de leitura seguro** (cabeçalho via entrada padrão `-H @-`, fora dos argumentos do `curl`):
  ```bash
  printf 'Authorization: %s\n' "$LINEAR_API_KEY" | curl -sS \
    -X POST \
    -H @- \
    -H "Content-Type: application/json" \
    -d '{"query":"{ viewer { id name } teams { nodes { id key name } } }"}' \
    https://api.linear.app/graphql
  ```

---

## Mapeamento de operações (Linear MCP)

Os nomes abaixo seguem as ferramentas do servidor MCP oficial do Linear; confirme os nomes exatos listados pela sua ferramenta de IA (veja também [`ai-tools-matrix.md`](../ai-tools-matrix.md#mapeamento-de-tool-calls--linear-mcp)).

| Operação | Linear MCP (oficial) | Alternativa (GraphQL / manual) | Observação |
| --- | --- | --- | --- |
| Ler roadmap (projetos e ciclos) | `list_projects` / `list_issues` (por projeto/time) | Query `projects` / `issues` em `/graphql` | Permite descobrir iniciativas, marcos e prioridade antes de criar itens |
| Consultar item por ID | `get_issue` (ex.: `TEAM-123`) | Query `issue(id: ...)` | Traz título, estado, pai, projeto, labels e comentários |
| Descobrir estados de workflow | `list_issue_statuses` (por time) | Query `team { states { nodes { id name type } } }` | Rode antes de propor ou aplicar qualquer mudança de estado |
| Criar item | `save_issue` (sem `id`, com `team`, `title`, `description`) | Mutation `issueCreate` | Use `parentId` para sub-issues (Tasks) e `project` para vincular à Feature/Project |
| Vincular pai-filho ou projeto | `save_issue` (`id` + `parentId` e/ou `project`) | Mutation `issueUpdate` | Hierarquia: `Project` (iniciativa/feature) → `Issue` (story) → `Sub-issue` (task) |
| Mover estado | `save_issue` (`id` + `state`) | Mutation `issueUpdate(input: { stateId })` | Segue a [política de automação](../templates/project-reference.template.md#política-de-automação) (por padrão, `só a pessoa`) |
| Comentar | `save_comment` (`issueId` + `body`) | Mutation `commentCreate` | Use para notas curtas; esforço técnico vira sub-issue |

---

## Configuração de referência (`.claude/PROJECT_REFERENCE.md`)

Ao rodar [`simbiose`](simbiose.md) / [`integrar`](integrar.md) em um projeto que usa Linear, preencha as seções abaixo na referência do projeto com os valores reais do time:

### Em **Board e Fluxo de Trabalho**

- **Tracker e board:** Linear (SaaS) — workspace `<LINEAR_WORKSPACE>`, time `<LINEAR_TEAM_KEY>` (`https://linear.app/<LINEAR_WORKSPACE>/team/<LINEAR_TEAM_KEY>`) via Linear Remote MCP (`https://mcp.linear.app/mcp`).
- **Tipos e vínculos:** `Project` (Feature / entrega macro) → `Issue` (User Story) → `Sub-issue` via `parentId` (Task); Bugs como `Issue` com label `Bug` (ajuste conforme as labels do time).
- **Critérios de aceite:** seção `## Critérios de aceite` na descrição da Issue (o Linear não tem campo nativo separado de Acceptance Criteria).
- **Estados e transições:** listar os estados reais retornados por `list_issue_statuses` (ex.: `Backlog` → `Todo` → `In Progress` → `In Review` → `Done`).
- **Responsáveis pelas transições:** conforme a linha **Mudar o estado de itens no board** da **Política de automação** (por padrão, o agente prepara o comando/transição e a pessoa aplica; quando o Linear estiver integrado ao host Git, a automação nativa do Linear pode mover para `In Review` na abertura do PR e para `Done` no merge).
- **Link do item em PR/MR:** incluir o identificador `<LINEAR_TEAM_KEY>-<N>` no título/branch ou na descrição do PR (ex.: `Closes TEAM-123` ou URL da issue quando o host Git não tiver integração nativa com o Linear).

### Em **Integrações por Capacidade**

| Capacidade / operação | Provedor, edição e destino | Cliente e conector | Autenticação e permissões | Alternativa | Estado e evidência |
| --- | --- | --- | --- | --- | --- |
| Board / consulta e leitura do roadmap | Linear (SaaS), workspace `<LINEAR_WORKSPACE>`, time `<LINEAR_TEAM_KEY>` | Cliente em uso + Linear Remote MCP (`https://mcp.linear.app/mcp` ou `/readonly`) | OAuth 2.1 com escopo de leitura no time | GraphQL (`LINEAR_API_KEY`) ou interface web | Registrar data, cliente e resultado após validar abaixo |
| Board / criação, vínculo e comentários | Linear (SaaS), time `<LINEAR_TEAM_KEY>` | Cliente em uso + Linear Remote MCP (`https://mcp.linear.app/mcp`) | OAuth 2.1 com permissão de escrita no time | GraphQL (`LINEAR_API_KEY`) ou interface web | Registrar data, cliente e resultado após validar abaixo |
| Board / movimentação de status | Linear (SaaS), time `<LINEAR_TEAM_KEY>` | Conforme Política de automação (por padrão, pessoa na UI ou automação Git↔Linear) | OAuth 2.1 + autorização na Política de automação | Interface web do Linear | Registrar data, cliente e resultado após validar abaixo |

---

## Validação na configuração de referência

Execute esta sequência em um workspace autorizado (teste leitura primeiro e só exercite escritas em um time/projeto de teste ou com confirmação explícita do usuário):

1. **Leitura do roadmap e estados (somente leitura):** peça ao agente para listar projetos (`list_projects`), listar issues abertas do time (`list_issues`) e consultar os estados válidos (`list_issue_statuses`). Confirme se nomes e chaves (`TEAM-123`) batem com o workspace.
2. **Consulta de item:** peça `get_issue` em uma issue existente e confirme título, estado, projeto e sub-issues.
3. **Criação e vínculo (com confirmação):** crie uma issue de teste com `save_issue` vinculada a um projeto e adicione uma sub-issue via `parentId` (ou vincule a uma issue existente). Confirme a URL e o vínculo no Linear.
4. **Movimentação de status (dentro da política de automação):** com o nome exato obtido em `list_issue_statuses`, teste a transição (ou confirme que o agente prepara o pedido e para quando a política for `só a pessoa`).
5. **Registro de evidência:** anote na tabela **Integrações por Capacidade** de `.claude/PROJECT_REFERENCE.md` (e em [`docs/integracoes.md`](../docs/integracoes.md) se estiver validando o próprio kit) o cliente, o conector, a data, cada operação testada e o resultado.

---

## Próximos passos

- Confira [`ai-tools-matrix.md`](../ai-tools-matrix.md#mapeamento-de-tool-calls--linear-mcp) para os equivalentes de tool calls.
- Rode [`simbiose`](simbiose.md) se ainda não especializou o projeto: ele registra o Linear na referência do projeto e mantém `setup-linear` no lugar de `setup-azure-mcp`/`setup-jira`.
