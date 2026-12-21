---
name: setup-jira
description: "Use quando o tracker do projeto for Jira (Atlassian) e o MCP Server do Jira não estiver configurado para a ferramenta de IA em uso (Claude Code, Cursor, Codex, VSCode/Copilot, etc.). Alternativa ao setup-azure-mcp para times que usam Jira."
---

# Setup Jira (Atlassian) MCP

Configura o acesso a **Jira** (e, de quebra, **Confluence**) via MCP, para que o assistente crie/atualize issues, faça transições, vincule itens e consulte via JQL — o equivalente Jira do `setup-azure-mcp`. Escolha **uma** das opções.

> **Por que importa:** com o MCP do Jira, as skills `create-work-item` e `start-workflow` passam a criar/mover issues no Jira em vez de work items no Azure DevOps. Se você usa Confluence para documentação, o mesmo MCP oficial (Opção A) cobre o destino de docs externo — ver [`docs-target.md`](docs-target.md). Para código e PRs no **Bitbucket Cloud**, o mesmo provedor oficial (Atlassian Rovo MCP) também cobre o Bitbucket Cloud, hoje numa entrada própria no mesmo `/v2/mcp` — ver [`setup-bitbucket-mcp.md`](setup-bitbucket-mcp.md).

## Opção A — Atlassian Remote MCP (oficial, OAuth) — recomendado para Cloud

Servidor hospedado pela Atlassian (Rovo MCP), cobre **Jira + Confluence**, autenticação OAuth (sem token em arquivo).

- **Endpoint Streamable HTTP (v2):** `https://mcp.atlassian.com/v2/mcp`
- **Claude Code:**
  ```bash
  claude mcp add --transport http atlassian https://mcp.atlassian.com/v2/mcp
  # depois rode /mcp e autentique no navegador (OAuth)
  ```
- **Cursor / Codex / Copilot:** registre o mesmo endpoint Streamable HTTP na configuração de MCP da ferramenta e autentique via OAuth.
- **`.mcp.json` (genérico):**
  ```json
  { "mcpServers": { "atlassian": { "type": "http", "url": "https://mcp.atlassian.com/v2/mcp" } } }
  ```
- **Antigravity (`~/.gemini/config/mcp_config.json`):** usa `serverUrl` para Streamable HTTP:
  ```json
  { "mcpServers": { "atlassian": { "serverUrl": "https://mcp.atlassian.com/v2/mcp" } } }
  ```

> **Ferramentas no `/v2/mcp`:** as mais usadas, como `createJiraIssue` e `searchJiraIssuesUsingJql`, são chamadas direto. As demais são achadas com `discover` e chamadas com `executeRead`, `executeWrite` ou `executeDestructive`. Quem já tem uma entrada em `/v1/sse` ou `/v1/mcp` troca o endereço pelo `/v2/mcp` e autentica de novo, porque a credencial do v1 não vale no v2.

## Opção B — `mcp-atlassian` (community, API token) — Cloud ou Server/Data Center

Servidor local (roda via `uvx`/Docker), usa **API token**. Útil para Jira Server/Data Center on-premise ou quando OAuth não é viável.

1. Gere um **API token**: https://id.atlassian.com/manage-profile/security/api-tokens (Cloud) ou um Personal Access Token (Server/DC).
2. Variáveis de ambiente (NUNCA hardcode o token):
   ```bash
   JIRA_URL=https://<SEU_SITE>.atlassian.net      # ou a URL do seu Jira Server/DC
   JIRA_USERNAME=<seu-email>                       # Cloud
   JIRA_API_TOKEN=<seu-token>                      # do ambiente/secret manager
   # Confluence (opcional): CONFLUENCE_URL, CONFLUENCE_USERNAME, CONFLUENCE_API_TOKEN
   ```
3. `.mcp.json` (genérico, via Docker):
   ```json
   { "mcpServers": { "jira": {
       "command": "docker",
       "args": ["run","-i","--rm",
         "-e","JIRA_URL","-e","JIRA_USERNAME","-e","JIRA_API_TOKEN",
         "ghcr.io/sooperset/mcp-atlassian:latest"]
   } } }
   ```
   (ou `uvx mcp-atlassian` conforme a doc do projeto). Passe as variáveis pelo ambiente do processo.

## Verificação

Peça ao assistente para listar projetos/issues (ex.: "liste meus issues abertos no projeto X"). Se responder com dados reais do Jira, está configurado. No Claude Code, `/mcp` mostra o servidor `atlassian`/`jira` como conectado.

## Mapeamento de operações (Azure DevOps → Jira)

Use ao adaptar `create-work-item`/`start-workflow` (ver `ai-tools-matrix.md` e `GUIA-DE-EXPANSAO.md`):

| Operação | Azure DevOps (MCP) | Jira (MCP / equivalente) |
|---|---|---|
| Criar item | `wit_work_item_write` (`action: "create"`) | criar issue (`createJiraIssue` / `jira_create_issue`) |
| Atualizar item | `wit_work_item_write` (`action: "update"`) | editar issue (`editJiraIssue` / `jira_update_issue`) |
| Mover de coluna/estado | update `System.BoardColumn` | **transição** (`transitionJiraIssue`) — Jira usa workflow/transitions, não coluna livre |
| Vincular pai-filho | `wit_work_item_link_write` (`action: "link"`, tipo `parent`) | campo `parent` (chave do pai) em `createJiraIssue`, ao criar; em item já criado, REST `PUT /issue/{key}` com `parent`. `createJiraIssueLink` (via `discover`) só liga dois itens, sem hierarquia |
| Consultar | `wit_query` (`action: "wiql"`, WIQL) | **JQL** (`searchJiraIssuesUsingJql`) |
| Comentar | `wit_work_item_comment_write` (`action: "add"`) | `addOrEditJiraIssueComment` |

> No Jira, a movimentação usa uma **transição de workflow** que pode ter condições e validações. Registre a transição de revisão que o time já usa, conforme [o procedimento de integração](integrar.md#21-tracker-de-work-items).

## Próximos passos

- Atualize a `ai-tools-matrix.md` (seção de tool-calls do tracker) com os nomes reais do MCP do Jira na sua ferramenta.
- Rode `simbiose` se ainda não rodou. Ele troca `setup-azure-mcp` por `setup-jira` e ajusta os fluxos.
