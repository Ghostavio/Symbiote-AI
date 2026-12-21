---
name: simbiose
description: "Use para aplicar o Symbiote-AI a um projeto existente ou iniciar um projeto novo com o kit."
---

# Simbiose — Aplicar o Symbiote-AI

Use primeiro a intenção explícita do usuário. Na ausência dela, inspecione o diretório **de destino** indicado no pedido, ou o diretório atual como contexto. Faça essa inspeção sem alterar arquivos. Se dois sinais apontarem para caminhos diferentes, dê preferência ao pedido explícito.

- **Projeto existente:** quando o usuário quiser adotar o kit em um projeto existente ou o destino tiver sinais claros de um projeto, como código, manifestos de dependências ou configuração de build, siga [o procedimento de integração](integrar.md) no destino. Se o kit ainda estiver em outro diretório, inclua no plano de integração o plano do instalador do kit (ver o Passo 3), que mostra os arquivos novos, os que já existem iguais, os conflitos e as fusões pendentes. Rode o instalador com `--aplicar` só depois da aprovação do plano.
- **Projeto que já tem o kit:** quando o destino já tiver o registro de instalação `.symbiote-ai/instalacao.json` ou os processos do kit em `processes/`, e o usuário quiser trazer uma versão nova do kit, siga [Atualizar um projeto que já tem o kit](integrar.md#atualizar-um-projeto-que-já-tem-o-kit), no `integrar`. O plano do instalador com `--atualizar` mostra o que o projeto não mexeu e pode ser trocado; rode `--atualizar --aplicar` só depois da aprovação do plano.
- **Projeto novo:** quando o usuário pedir para criar um projeto, ou já tiver indicado um destino vazio ou ainda inexistente para a criação, siga os passos abaixo. Uma chamada pelo alias legado `scaffold` indica criação de um projeto novo, salvo instrução em contrário.
- **Contexto ambíguo:** um diretório que contém só `.git`, um README ou os arquivos do próprio kit pode ser um projeto começado ou um ponto de partida. Se a intenção e os sinais disponíveis não resolverem a dúvida, pergunte: “Você quer aplicar o Symbiote-AI a um projeto existente ou iniciar um projeto novo?” Aguarde a resposta antes de alterar arquivos.

Nos dois caminhos, use as regras de [integração com o board](integrar.md#21-tracker-de-work-items): adapte o kit ao fluxo existente ou apresente um fluxo simples para aprovação se o time ainda não tiver um. Também é possível trabalhar sem board.

## Criar um projeto novo

**Antes de gerar qualquer coisa, confirme com o usuário todas as escolhas (stack, nome, local) e mostre o plano.** Num diretório que não está vazio, gere só com a confirmação explícita dele, porque o gerador pode escrever por cima do que já existe. Rode `git init` cedo, para que tudo possa ser revisado e revertido.

## Passo 1 — Coletar o básico (uma pergunta por vez)

1. **Nome do projeto** e diretório destino.
2. **Tipo/stack:** ex.: Frontend (Angular / React+Vite / Next.js / Vue), Backend (.NET / Spring / NestJS / FastAPI / Go), Mobile, CLI, lib. Ofereça opções comuns; aceite "outro".
3. **Gerenciador de pacotes** preferido (yarn/npm/pnpm/bun, maven/gradle, uv/poetry…).
4. **Host Git, revisão e CI**, **tracker e fluxo do board**, **time tracking** e **destino de docs**. Para o host Git (GitHub, GitLab.com/Self-Managed, Bitbucket Cloud, Azure Repos ou outro), indique a skill de setup correspondente (`setup-gitlab-mcp`, `setup-bitbucket-mcp`, `setup-azure-mcp`) ou a CLI `gh` no GitHub. Se o projeto novo já pertencer a um time com board (ex.: Azure DevOps, Jira, Linear ou GitHub Projects/Issues), confirme se deve reaproveitar o fluxo e quais skills de setup manter (`setup-azure-mcp`, `setup-jira`, `setup-linear` ou `setup-github-projects`). No GitHub, confirme separadamente se o time usa só GitHub Issues ou também GitHub Projects v2 (com campos e status próprios). Caso contrário, inclua a proposta do `integrar` no plano ou registre a escolha de trabalhar sem board.
5. **Ferramentas de IA** que o time usa (Claude Code / Cursor / Codex / Antigravity / Copilot / Gemini) → quais wrappers manter.
6. **Adaptadores opcionais** (`adapters/` — ver `adapters/README.md` no kit): verifique se existem adaptadores compatíveis de stack, cloud ou observabilidade (ex.: `adapters/stacks/angular/`, `adapters/stacks/react/`, `adapters/stacks/laravel/`, `adapters/stacks/svelte/`, `adapters/stacks/dotnet/`, `adapters/cloud/cloudflare/`, `adapters/cloud/aws/`, `adapters/observability/opentelemetry/`) e confirme quais acoplar ao projeto.
7. **Idioma do projeto:** idioma padrão para UI, documentação e mensagens de commit (`pt-BR` por padrão, ou `en`, `es`, etc. conforme o time). Os processos canônicos em `processes/` permanecem em `pt-BR` como fonte única de verdade; os agentes entregam no idioma configurado do projeto.
8. **Política de automação:** quem faz commit, push, PR ou MR, merge, deploy, apagar, mudar o estado de itens no board e registrar horas. Mostre a tabela da [política de automação](../templates/project-reference.template.md#política-de-automação), com os padrões do kit, e pergunte o que muda, uma linha por vez, conforme o [passo 2.9 do `integrar`](integrar.md#29-política-de-automação). O `integrar` registra a resposta na referência do projeto. Diga que cada valor pode ser ajustado depois, à mão ou com um pedido ao agente, como em [Como ajustar um valor](../templates/project-reference.template.md#como-ajustar-um-valor).

## Passo 2 — Gerar o esqueleto da aplicação (use o scaffolder do ecossistema)

Não reinvente: chame o gerador oficial do stack escolhido. Exemplos:

| Stack | Comando de scaffold |
|---|---|
| Angular | `npx @angular/cli new <nome> --commit=false` |
| React + Vite | `npm create vite@latest <nome> -- --template react-ts` |
| Next.js | `npx create-next-app@latest <nome> --disable-git` |
| Vue | `npm create vue@latest <nome>` |
| NestJS | `npx @nestjs/cli new <nome>` |
| .NET API | `dotnet new webapi -n <nome>` |
| Spring | `spring init --dependencies=web <nome>` (ou start.spring.io) |
| FastAPI | `uv init <nome>` + deps |
| Go | `go mod init <módulo>` |

Confirme o comando com o usuário antes de rodar. Se ele já tem um boilerplate/template próprio, use-o em vez do gerador padrão.

Alguns geradores criam o repositório git e já fazem um commit inicial, antes de a política de automação estar registrada. O Angular CLI faz esse commit por padrão, e o `--commit=false` o desliga. O `create-next-app` também faz, e o `--disable-git` desliga o repositório git dele: nesse caso, crie o repositório com `git init`. Para outro gerador, confira na ajuda dele (`--help`) se ele faz commit e desligue isso. O primeiro commit do projeto é o do Passo 5.

## Passo 3 — Instalar o kit no projeto novo

Use o instalador do kit, `scripts/install-kit.py`. Ele fica no repositório do kit e roda com Python 3. Nunca apaga arquivos e, sem `--atualizar`, não troca nenhum arquivo do projeto: só copia os novos e grava o próprio registro. Troque `<kit>` pela pasta do kit e `<projeto>` pela pasta do projeto recém-criado. Quando este procedimento é lido direto do kit, num clone, num ZIP extraído ou no plugin do Claude Code, a pasta do kit é a que contém esta pasta `processes/`. Primeiro, o plano, que não grava nada:

```bash
python3 <kit>/scripts/install-kit.py <projeto>
```

Para cada adaptador aprovado no Passo 1, acrescente `--adaptador <categoria>/<id>` (ex.: `--adaptador stacks/angular`). Sem essa opção, nenhum adaptador entra.

Mostre o plano ao usuário. Ele lista, pelo nome, os arquivos novos, os que já existem iguais, os conflitos e as fusões pendentes. Com a aprovação, rode o mesmo comando com `--aplicar`, que copia só os arquivos novos e grava o registro de instalação, `.symbiote-ai/instalacao.json`. O registro entra no primeiro commit: com ele, o modo de atualizar do instalador traz depois as versões novas do kit sem trocar o que o projeto mexeu e sem trazer de volta o que o projeto tirou. Para atualizar, use um clone do kit com histórico, no commit do registro ou num mais novo: num kit baixado em zip, o registro sozinho não troca nenhum arquivo, e um kit mais antigo ou de outro ramo que o do registro não grava nada. O instalador não leva `.env` nem os arquivos do próprio kit (README, guias de contribuição e de segurança, licença, NOTICE, CHANGELOG, `.gitignore`, os manifestos do plugin do Claude Code em `.claude-plugin/`, CI, testes, `i18n/`, identidade visual, as páginas do Wiki em `wiki/` e o conferidor delas, validador, o próprio instalador, o `install.sh` e a lista de instalação). Um conflito ou uma fusão pendente, como o `.gitignore` criado pelo scaffolder, fica como está e segue para o Passo 4.

Garanta que o `.gitignore` do projeto ignore `.env` e segredos, junto com as entradas do stack geradas pelo scaffolder.

## Passo 4 — Especializar com `integrar`

Aplique [o procedimento de integração](integrar.md) ao projeto recém-criado, reaproveitando as escolhas do Passo 1. Ele:
- resolve, com a aprovação do usuário, os conflitos e as fusões pendentes que o plano do instalador listou;
- substitui os placeholders (`<PROJECT_KEY>`, `<TEST_CMD>`, `<src>`, …) pelos valores reais do projeto recém-criado;
- acopla os adaptadores selecionados seguindo os caminhos declarados em cada `adapter.json` (`files.conventions` em `.claude/PROJECT_REFERENCE.md`, `files.review_checks` em `phase-code-review`, `files.editor_settings` quando presente e aprovado, e eventuais `files.skills` instaladas como canônicos em `processes/` + wrappers finos após checar colisões de nome);
- mantém só os wrappers das ferramentas de IA escolhidas;
- configura os MCPs (tracker, qualidade, docs, Figma, Playwright);
- preenche `templates/project-reference.template.md` → `.claude/PROJECT_REFERENCE.md`;
- registra nela a política de automação escolhida no Passo 1;
- ajusta o idioma alvo do projeto (UI, docs e commits) em `.claude/PROJECT_REFERENCE.md`, `AGENTS.md` e `.github/copilot-instructions.md` (quando mantido), mantendo `processes/` em `pt-BR` sem duplicação;
- ajusta o time tracking e o destino de docs.

## Passo 5 — Baseline + primeiro commit

1. Convenções: confirme lint/format/test configurados (o scaffolder normalmente já traz).
2. (Opcional) Stub de CI apontando para `<TEST_CMD>`/`<LINT_CMD>`/`<BUILD_CMD>`.
3. (Opcional) Crie o **épico/feature inicial** no tracker (skill `create-work-item`).
4. Rode `git status` e confira que nenhum `.env`, arquivo com token ou clone de terceiro aparece na lista e que o registro de instalação, `.symbiote-ai/instalacao.json`, aparece. Depois, faça o primeiro commit conforme a política de automação registrada no Passo 4. Ele é feito no próprio ramo principal e segue a linha de commit, não a de mesclar: no padrão do kit, depois da confirmação do usuário. Use `git add -A && git commit` com a mensagem inicial (sem `Co-Authored-By`).

## Passo 6 — Próximos passos

- Rode `full-setup` para instalar ferramentas de sistema e plugins na máquina.
- Rode os `setup-*` necessários (`setup-azure-mcp`/`setup-jira`/`setup-linear`/`setup-github-projects`, `setup-bitbucket-mcp`/`setup-gitlab-mcp`, `setup-sonarqube-mcp`, `setup-7pace`) e autentique os MCPs/CLIs.
- Comece a desenvolver com `start-workflow` (use o **Fluxo Express** para as primeiras mudanças pequenas).
- Para trazer depois uma versão nova do kit, siga [Atualizar um projeto que já tem o kit](integrar.md#atualizar-um-projeto-que-já-tem-o-kit).

> **Segredos:** nada de token em arquivo versionado — preencha `.env` a partir do `.env.example` e confirme que o `.gitignore` cobre `.env`.
