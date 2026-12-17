# AI Agent Instructions - <PROJECT_NAME>

This repository supports AI-assisted development across multiple tools (Claude Code, Cursor, Codex, Antigravity, VSCode + Copilot). The processes below are **tool-neutral** and live as canonical markdown in `processes/`. Each AI tool has thin wrappers that point to these canonicals — see `ai-tools-matrix.md` for how each tool discovers and invokes them.

## Conventions

- **Source of truth:** `processes/<name>.md` (this is what every wrapper points to)
- **Wrappers per tool** (committed to the repo, no setup needed):
  - Claude Code: `.claude/skills/<name>/SKILL.md`
  - Antigravity / Gemini CLI / Codex: `.agents/skills/<name>/SKILL.md` + `AGENTS.md` / `GEMINI.md`
  - Cursor: `.cursor/rules/<name>.mdc`
  - VSCode + Copilot: `.github/copilot-instructions.md`

- **Tool-call examples in canonicals**: most procedures use Claude Code MCP names (e.g., `mcp__azure-devops__wit_create_work_item`, `mcp__sonarqube__analyze_code_snippet`) as concrete examples. When working in Codex/Antigravity, use the equivalent tools from your stack:
  - For Azure DevOps: the Azure DevOps MCP from Microsoft (same MCP, different invocation per tool — see `setup-azure-mcp` and the official docs at https://github.com/microsoft/azure-devops-mcp/blob/main/docs/GETTINGSTARTED.md), or Azure CLI (`az boards`, `az repos`)
  - For SonarQube: the SonarQube MCP (Docker `mcp/sonarqube`) — see `setup-sonarqube-mcp`
  - Mapping table in `ai-tools-matrix.md`

- **Sub-agents**: when a process suggests "delegate to a sub-agent", adapt to your tool's mechanism (sub-tasks, background agents, worktree dispatching). If unavailable, execute in the main session. The exception is the spec's cold review in `spec-builder`, which needs a reader without the conversation's history and never runs in the main session.

## Project context

- **Project:** `<PROJECT_NAME>` — stack, arquitetura e comandos definidos pela skill `simbiose` e documentados em `.claude/PROJECT_REFERENCE.md`
- **Repository:** `<ORG>/<PROJECT_KEY>`
- **Tracker:** Azure DevOps por padrão nos exemplos; para Jira use `setup-jira`, para Linear use `setup-linear`, para GitHub Projects/Issues use `setup-github-projects` (ver `ai-tools-matrix.md` e `docs/integracoes.md`)
- **Architecture overview:** `.claude/PROJECT_REFERENCE.md` (preenchido pela skill `simbiose` a partir de `templates/project-reference.template.md`)
- **Codebase snapshot for discovery:** `docs/discovery.md` (template to fill in)
- **Workflow with AI:** `docs/workflow.md`
- **E2E testing conventions:** `docs/e2e.md`
- **Work-items process:** `docs/processo-work-items.md`
- **Política de automação:** antes de um commit, um push, um PR ou MR, um merge, um deploy, de apagar algo, de mudar o estado de um item no board ou de registrar horas, siga a seção Política de automação de `.claude/PROJECT_REFERENCE.md`. Sem ela, vale o padrão do kit, em `templates/project-reference.template.md`. Um pedido para mudar quem faz uma dessas ações segue a parte Como ajustar um valor, na mesma seção.

## Available processes

When the user requests one of these by name (e.g., "rode o `phase-code-review`"), open the corresponding canonical and follow it.

| Process                   | Canonical                                                                                  | Resumo                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| `start-workflow`          | [processes/start-workflow.md](processes/start-workflow.md) | Ponto de entrada para nova sessão de desenvolvimento (feature/bug/refactor/freestyle)   |
| `create-work-item`        | [processes/create-work-item.md](processes/create-work-item.md) | Criar ou vincular um item no board configurado no projeto |
| `spec-builder`            | [processes/spec-builder.md](processes/spec-builder.md)     | Construir especificação de feature a partir do template padrão                          |
| `phase-code-review`  | [processes/phase-code-review.md](processes/phase-code-review.md) | Code review com lint + typecheck + análise estática e testes, com correções quando autorizadas |
| `timesync`                | [processes/timesync.md](processes/timesync.md)             | Registrar horas em uma ou mais ferramentas de controle de tempo configuradas no projeto |
| `setup-azure-mcp`         | [processes/setup-azure-mcp.md](processes/setup-azure-mcp.md) | Configurar MCP do Azure DevOps na ferramenta de AI em uso                                |
| `setup-sonarqube-mcp`     | [processes/setup-sonarqube-mcp.md](processes/setup-sonarqube-mcp.md) | Configurar MCP do SonarQube (via Docker)                                                |
| `setup-7pace`             | [processes/setup-7pace.md](processes/setup-7pace.md)       | Configurar integração com 7pace Timetracker (token + .env)                              |
| `full-setup`              | [processes/full-setup.md](processes/full-setup.md)         | Setup completo do ambiente em uma nova máquina                                          |
| `simbiose`                | [processes/simbiose.md](processes/simbiose.md)             | Aplicar o Symbiote-AI a um projeto existente ou iniciar um novo |
| `scaffold` *(depreciado)*      | [processes/simbiose.md](processes/simbiose.md)             | Use `simbiose` para iniciar um projeto novo                                                     |
| `integrar` *(depreciado)*                | [processes/integrar.md](processes/integrar.md)             | Procedimento de integração para projetos existentes, acionado por `simbiose`         |
| `figma-requirements`      | [processes/figma-requirements.md](processes/figma-requirements.md) | Levantar requisitos a partir de um design no Figma (MCP local ou online)                |
| `setup-jira`              | [processes/setup-jira.md](processes/setup-jira.md)         | Configurar MCP do Jira (Atlassian) — alternativa ao `setup-azure-mcp`                    |
| `setup-linear`            | [processes/setup-linear.md](processes/setup-linear.md)     | Configurar MCP oficial do Linear (OAuth) e API — alternativa para times no Linear       |
| `setup-github-projects`   | [processes/setup-github-projects.md](processes/setup-github-projects.md) | Configurar GitHub Projects v2 e GitHub Issues via `gh`/GraphQL, separando issue e board |
| `setup-bitbucket-mcp`     | [processes/setup-bitbucket-mcp.md](processes/setup-bitbucket-mcp.md) | Configurar Bitbucket Cloud (Git, PRs e Pipelines) via Atlassian Rovo MCP ou REST        |
| `setup-gitlab-mcp`        | [processes/setup-gitlab-mcp.md](processes/setup-gitlab-mcp.md) | Configurar GitLab.com ou Self-Managed (Git, MRs e CI) via MCP oficial, `glab` ou REST   |
| `docs-target`             | [processes/docs-target.md](processes/docs-target.md)       | Destino da documentação: repo ou plataforma externa (Confluence/Outline/Notion)         |
| `dotnet-gen-entity`       | [processes/dotnet-gen-entity.md](processes/dotnet-gen-entity.md) | Gerar Entity, View, DbContext e Model .NET com split EF Core vs Dapper parametrizado |
| `dotnet-gen-service`      | [processes/dotnet-gen-service.md](processes/dotnet-gen-service.md) | Implementar Service .NET com FluentValidation, EnumErrosApi, Response contracts e Cache-Aside |
| `dotnet-gen-controller`   | [processes/dotnet-gen-controller.md](processes/dotnet-gen-controller.md) | Gerar Controller Web API .NET fino, DTOs de Request/Response, interface e stub de Service |
| `dotnet-gen-test`         | [processes/dotnet-gen-test.md](processes/dotnet-gen-test.md) | Gerar testes xUnit de Controller e Service .NET com cobertura de retornos e ITestOutputHelper |

## Idioma e convenções de código

- **Idioma canônico do kit:** Português brasileiro (`pt-BR`, Brazil-first) em `processes/`. Projetos em outros idiomas (`en`, `es`, etc.) configuram o idioma alvo via `simbiose` abaixo e em `.claude/PROJECT_REFERENCE.md` — os agentes leem os processos canônicos e entregam no idioma do projeto.
- **Idioma da UI, docs e mensagens:** Português brasileiro (`pt-BR`) por padrão (ajuste conforme o projeto)
- **Commit messages:** Português brasileiro por padrão (ajuste ao idioma do projeto)
- **Sem `Co-Authored-By` em commits**
- **Padrões da stack e testes:** siga a arquitetura, os linters e o framework de testes documentados em `.claude/PROJECT_REFERENCE.md` e `docs/discovery.md` (configurados pela skill `simbiose`)

## Updates

Quando os canonicais em `processes/` mudam, esta `AGENTS.md` continua atual automaticamente — só os links são fixos, o conteúdo dos processos é lido em tempo real.

Quando um novo processo é adicionado, atualizar (Receita F do `GUIA-DE-EXPANSAO.md`):
1. Criar canonical em `processes/<name>.md`
2. Adicionar wrappers correspondentes em `.agents/skills/<name>/SKILL.md`, `.claude/skills/<name>/SKILL.md` e `.cursor/rules/<name>.mdc`
3. Adicionar nova linha à tabela acima neste arquivo e em `.github/copilot-instructions.md`
4. Se o processo usa um MCP, documentar os tool-calls em `ai-tools-matrix.md`
