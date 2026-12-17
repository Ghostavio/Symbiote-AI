# GitHub Copilot Instructions - <PROJECT_NAME>

This repository supports AI-assisted development across multiple tools. The processes below are **tool-neutral** and live as canonical markdown in `processes/`. See `ai-tools-matrix.md` for cross-tool conventions.

## Project context

- **Project:** `<PROJECT_NAME>` — stack, arquitetura e comandos definidos pela skill `simbiose` e documentados em `.claude/PROJECT_REFERENCE.md`
- **Repository:** `<ORG>/<PROJECT_KEY>`
- **Tracker:** Azure DevOps nos exemplos; para Jira use `setup-jira`, para Linear use `setup-linear`, para GitHub Projects/Issues use `setup-github-projects`
- **Architecture overview:** `.claude/PROJECT_REFERENCE.md` (preenchido pela skill `simbiose` a partir de `templates/project-reference.template.md`)
- **Codebase snapshot for discovery:** `docs/discovery.md` (template to fill in)
- **Workflow with AI:** `docs/workflow.md`
- **E2E testing conventions:** `docs/e2e.md`
- **Work-items process:** `docs/processo-work-items.md`
- **Política de automação:** antes de um commit, um push, um PR ou MR, um merge, um deploy, de apagar algo, de mudar o estado de um item no board ou de registrar horas, siga a seção Política de automação de `.claude/PROJECT_REFERENCE.md`. Sem ela, vale o padrão do kit, em `templates/project-reference.template.md`. Um pedido para mudar quem faz uma dessas ações segue a parte Como ajustar um valor, na mesma seção.

## Tool-call examples in canonicals

Most processes use Claude Code MCP names (e.g., `mcp__azure-devops__wit_create_work_item`, `mcp__sonarqube__analyze_code_snippet`) as concrete examples. In VSCode + Copilot, use the equivalent MCP tools registered in your `settings.json` under `github.copilot.chat.mcp.servers` — typically the same MCP servers (Azure DevOps, SonarQube), just invoked through Copilot's tool layer. See `ai-tools-matrix.md` for the mapping table.

## Available processes

When the user requests one of these by name, open the corresponding canonical and follow it.

| Process                   | Canonical                                                                                  | Resumo                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- |
| `start-workflow`          | [processes/start-workflow.md](../processes/start-workflow.md) | Ponto de entrada para nova sessão de desenvolvimento                                    |
| `create-work-item`        | [processes/create-work-item.md](../processes/create-work-item.md) | Criar ou vincular um item no board configurado no projeto |
| `spec-builder`            | [processes/spec-builder.md](../processes/spec-builder.md)     | Construir especificação de feature                                                       |
| `phase-code-review`  | [processes/phase-code-review.md](../processes/phase-code-review.md) | Revisão proporcional ao risco, com verificações locais e correções quando autorizadas                                  |
| `timesync`                | [processes/timesync.md](../processes/timesync.md)             | Registrar horas em uma ou mais ferramentas de controle de tempo configuradas no projeto |
| `setup-azure-mcp`         | [processes/setup-azure-mcp.md](../processes/setup-azure-mcp.md) | Configurar MCP do Azure DevOps                                                           |
| `setup-sonarqube-mcp`     | [processes/setup-sonarqube-mcp.md](../processes/setup-sonarqube-mcp.md) | Configurar MCP do SonarQube (via Docker)                                                |
| `setup-7pace`             | [processes/setup-7pace.md](../processes/setup-7pace.md)       | Configurar integração com 7pace Timetracker                                             |
| `full-setup`              | [processes/full-setup.md](../processes/full-setup.md)         | Setup completo do ambiente em uma nova máquina                                          |
| `simbiose`                | [processes/simbiose.md](../processes/simbiose.md)             | Aplicar o Symbiote-AI a um projeto existente ou iniciar um novo |
| `scaffold` *(depreciado)*      | [processes/simbiose.md](../processes/simbiose.md)             | Use `simbiose` para iniciar um projeto novo                                                     |
| `integrar` *(depreciado)*                | [processes/integrar.md](../processes/integrar.md)             | Procedimento de integração para projetos existentes, acionado por `simbiose`         |
| `figma-requirements`      | [processes/figma-requirements.md](../processes/figma-requirements.md) | Levantar requisitos a partir de um design no Figma (MCP local ou online)        |
| `setup-jira`              | [processes/setup-jira.md](../processes/setup-jira.md)         | Configurar MCP do Jira (Atlassian) — alternativa ao `setup-azure-mcp`                    |
| `setup-linear`            | [processes/setup-linear.md](../processes/setup-linear.md)     | Configurar MCP oficial do Linear (OAuth) e API — alternativa para times no Linear       |
| `setup-github-projects`   | [processes/setup-github-projects.md](../processes/setup-github-projects.md) | Configurar GitHub Projects v2 e GitHub Issues via `gh`/GraphQL, separando issue e board |
| `setup-bitbucket-mcp`     | [processes/setup-bitbucket-mcp.md](../processes/setup-bitbucket-mcp.md) | Configurar Bitbucket Cloud (Git, PRs e Pipelines) via Atlassian Rovo MCP ou REST        |
| `setup-gitlab-mcp`        | [processes/setup-gitlab-mcp.md](../processes/setup-gitlab-mcp.md) | Configurar GitLab.com ou Self-Managed (Git, MRs e CI) via MCP oficial, `glab` ou REST   |
| `docs-target`             | [processes/docs-target.md](../processes/docs-target.md)       | Destino da documentação: repo ou plataforma externa (Confluence/Outline/Notion)         |
| `dotnet-gen-entity`       | [processes/dotnet-gen-entity.md](../processes/dotnet-gen-entity.md) | Gerar Entity, View, DbContext e Model .NET com split EF Core vs Dapper parametrizado |
| `dotnet-gen-service`      | [processes/dotnet-gen-service.md](../processes/dotnet-gen-service.md) | Implementar Service .NET com FluentValidation, EnumErrosApi, Response contracts e Cache-Aside |
| `dotnet-gen-controller`   | [processes/dotnet-gen-controller.md](../processes/dotnet-gen-controller.md) | Gerar Controller Web API .NET fino, DTOs de Request/Response, interface e stub de Service |
| `dotnet-gen-test`         | [processes/dotnet-gen-test.md](../processes/dotnet-gen-test.md) | Gerar testes xUnit de Controller e Service .NET com cobertura de retornos e ITestOutputHelper |

## Idioma e convenções de código

- **Idioma canônico do kit:** Português brasileiro (`pt-BR`, Brazil-first) em `processes/`. Projetos em outros idiomas (`en`, `es`, etc.) configuram o idioma alvo via `simbiose` abaixo e em `.claude/PROJECT_REFERENCE.md` — o agente lê os processos canônicos e entrega no idioma do projeto.
- **Idioma da UI, docs e mensagens:** Português brasileiro (`pt-BR`) por padrão (ajuste conforme o projeto)
- **Commit messages:** idioma configurado para o projeto (Português brasileiro `pt-BR` por padrão na ausência de escolha)
- **Sem `Co-Authored-By` em commits**
- **Padrões da stack e testes:** siga a arquitetura, os linters e o framework de testes documentados em `.claude/PROJECT_REFERENCE.md` e `docs/discovery.md` (configurados pela skill `simbiose`)
