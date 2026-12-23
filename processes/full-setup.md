---
name: full-setup
description: "Use quando o usuário precisar preparar uma máquina nova para o projeto, ou quando faltarem ferramentas, plugins ou as integrações que o projeto declarou (board, análise estática, registro de horas, documentação)."
---

# Full Setup: Ambiente de Desenvolvimento

Prepara a máquina para o fluxo do kit: ferramentas do sistema, plugins da ferramenta de IA e as integrações que o projeto declarou. O setup roda só o que o projeto usa. Host Git, board, análise estática, registro de horas e destino da documentação seguem o [contrato de integrações por capacidade](../docs/integracoes.md).

## Regras do setup

- Leia o que o projeto declarou (Passo 1) antes de configurar qualquer integração.
- Configure só as integrações declaradas pelo projeto ou confirmadas pelo usuário. Não configure provedor que o projeto não usa.
- Pergunte ao usuário antes de instalar qualquer ferramenta do sistema, porque a instalação muda a máquina dele, não só o projeto.
- Siga os passos em ordem. Pule só o que não se aplica e registre o motivo no resumo final.
- Se uma etapa falhar, diagnostique antes de prosseguir, porque as seguintes podem depender dela.

## Fluxo

```
Ler o que o projeto declarou
       |
       v
Detectar OS e gerenciador de pacotes
       |
       v
Ferramentas do sistema (gh, fzf, etc.)
       |
       v
Plugins da ferramenta de IA
       |
       v
Integrações declaradas: host Git, board, análise estática, horas, documentação
       |
       v
Ferramentas opcionais de produtividade (padrão: nenhuma)
       |
       v
Verificação final
```

---

### Passo 1: Ler o que o projeto declarou

Leia `.claude/PROJECT_REFERENCE.md`, nas seções **Integrações por Capacidade**, **Board e Fluxo de Trabalho** e **Registro de Horas**, e a linha **Linting / Formatação** do **Stack Tecnológico**. A skill `simbiose` preenche parte dessas seções a partir do [modelo da referência do projeto](../templates/project-reference.template.md). O que faltar é perguntado aqui ou pelos processos que usam o campo (ex.: `create-work-item` e `timesync`).

Se a referência não existir, avise o usuário e sugira rodar a skill `simbiose` antes. Se ele preferir seguir, faça as perguntas abaixo e use as respostas só nesta execução. Não crie a referência só com essa seção.

Monte a lista de provedores por capacidade: host Git, board, análise estática, registro de horas e documentação. Uma capacidade pode ter um provedor, mais de um (ex.: 7pace e Clockify) ou nenhum. O CI roda no serviço do projeto e não tem passo neste setup. Quando o CI é do próprio host Git (ex.: GitHub Actions), a consulta de checks usa o mesmo conector ou a mesma CLI.

Se a referência ainda for o modelo sem preencher, ou se uma capacidade não estiver declarada, pergunte ao usuário. Faça uma pergunta por vez:

1. Onde fica o repositório do código? (GitHub, GitLab.com, GitLab Self-Managed, Azure Repos, Bitbucket Cloud, Bitbucket Data Center ou outro)
2. Qual board o projeto usa? (Azure DevOps, Jira, GitHub Projects ou GitHub Issues, outro ou nenhum)
3. Além do linter local, o projeto usa uma análise centralizada? (SonarQube, outra ou nenhuma)
4. Onde o time registra horas? (7pace, Clockify, outro ou nenhum)
5. Onde fica a documentação de processo? (repositório, Confluence, Outline, Notion ou outro)

Não deduza o provedor pelos exemplos do kit. Os processos usam Azure DevOps, SonarQube e 7pace como ilustração, não como padrão. Quando a referência existir, ofereça registrar as respostas na seção **Integrações por Capacidade**, para que a próxima máquina não repita as perguntas. Grave só com a confirmação do usuário.

Use a tabela abaixo para decidir o que o Passo 5 vai rodar:

| Capacidade | Provedor declarado | O que rodar no Passo 5 |
| --- | --- | --- |
| Host Git | GitHub | `gh` (Passo 3), autenticado no GitHub |
| Host Git | GitLab (GitLab.com ou Self-Managed) | Skill [`setup-gitlab-mcp`](setup-gitlab-mcp.md) (MCP oficial `/api/v4/mcp` no GitLab.com e Self-Managed 18.6+; CLI `glab` no Passo 3 ou API REST v4 como alternativa) |
| Host Git | Azure Repos | Skill `setup-azure-mcp`, que também cobre repositórios e PRs |
| Host Git | Bitbucket Cloud | Skill [`setup-bitbucket-mcp`](setup-bitbucket-mcp.md) (Atlassian Rovo MCP v2 em entrada própria, mesmo provedor de Jira e Confluence; API REST 2.0 como alternativa) |
| Host Git | Outro (ex.: Bitbucket Data Center) | Nenhum setup no kit (Bitbucket Data Center tem servidor MCP próprio a partir da 10.5+, fora do escopo do kit). Siga o [contrato de integração](../docs/integracoes.md#contrato-de-integração) e registre a alternativa |
| Board | Azure DevOps | Skill `setup-azure-mcp` |
| Board | Jira | Skill `setup-jira` |
| Board | Linear | Skill `setup-linear` |
| Board | GitHub Projects ou GitHub Issues | Skill `setup-github-projects` (`gh` autenticado no GitHub, com escopo `project` para Projects v2) |
| Board | Outro (ex.: GitLab, Trello, ClickUp) | Nenhum setup no kit. Siga o [contrato de integração](../docs/integracoes.md#contrato-de-integração) e registre a alternativa |
| Board | Nenhum | Nada. O trabalho segue pelo diário local |
| Análise estática | Linter local da stack | Nada a instalar aqui. Confira o comando de lint na referência do projeto |
| Análise estática | SonarQube | Skill `setup-sonarqube-mcp` (requer Docker), além do linter local |
| Análise estática | Outra análise centralizada | Nenhum setup no kit. Siga o contrato de integração e a Receita D do guia de expansão |
| Registro de horas | 7pace | Skill `setup-7pace` |
| Registro de horas | Clockify | [Integração Clockify](../.claude/integrations/timetracking/README.md) |
| Registro de horas | 7pace e Clockify | Skill `setup-7pace` e integração Clockify |
| Registro de horas | Toggl, Harvest ou outro | Adaptador próprio, conforme a Receita B do [guia de expansão](../GUIA-DE-EXPANSAO.md). O kit não traz esse adaptador pronto |
| Registro de horas | Nenhum | Nada |
| Documentação | Repositório | Nada |
| Documentação | Confluence, Outline ou Notion | Skill `docs-target` |

---

### Passo 2: Detectar ambiente

Detectar OS e gerenciador de pacotes disponível:

```bash
uname -s 2>/dev/null || echo "Windows"  # Darwin (macOS), Linux, ou Windows
```

No Windows, também verificar via PowerShell:
```powershell
$env:OS  # Windows_NT
```

Identificar o gerenciador de pacotes:
- **macOS:** `brew` (Homebrew), verificar com `which brew`
- **Windows:** `winget` (App Installer), verificar com `winget --version`
- **Windows (alternativa):** `choco` (Chocolatey), verificar com `choco --version`
- **Windows (alternativa):** `scoop`, verificar com `scoop --version`
- **Linux (Debian/Ubuntu):** `apt`, verificar com `which apt`
- **Linux (Fedora/RHEL):** `dnf`, verificar com `which dnf`
- **Linux (Arch):** `pacman`, verificar com `which pacman`

Se nenhum gerenciador for encontrado:
- **macOS:** Orientar instalação do Homebrew:
  ```bash
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  ```
- **Windows:** `winget` vem pré-instalado no Windows 10 1709+ e Windows 11. Se não estiver disponível, orientar instalar o [App Installer](https://apps.microsoft.com/detail/9nblggh4nns1) pela Microsoft Store.

Verificar também:
- `git --version`
- `node --version` e o gerenciador de pacotes do projeto (ex.: `npm --version`), quando o projeto ou uma integração declarada usar Node.js (ex.: MCPs iniciados com `npx`)
- `docker --version`, só quando o projeto declarar SonarQube (o `setup-sonarqube-mcp` roda o MCP em Docker)

---

### Passo 3: Ferramentas do sistema

Apresentar ao usuário a lista de ferramentas recomendadas e perguntar quais deseja instalar:

> **Ferramentas recomendadas para o workflow do projeto:**
>
> | Ferramenta | Descrição | Status |
> |------------|-----------|--------|
> | `gh` | GitHub CLI: PRs, issues, code review e GitHub Projects (quando o host Git ou o board declarado no Passo 1 for GitHub) | [instalado/não instalado] |
> | `fzf` | Fuzzy finder: busca rápida em arquivos e histórico | [instalado/não instalado] |
> | `jq` | Processador JSON: útil para scripts e debugging de API | [instalado/não instalado] |
> | `tsx` | TypeScript executor: útil para MCP servers locais | [instalado/não instalado] |
> | `docker` | Container runtime: só quando o projeto declarar SonarQube | [instalado/não instalado] |
>
> Quais você gostaria de instalar? (ex: "todas", "gh e fzf", "nenhuma")

Quando o host Git for GitLab, inclua na lista a CLI `glab`. O kit não traz o comando de instalação dela: siga a [instalação do `glab`](https://gitlab.com/gitlab-org/cli/#installation), que traz o comando de cada sistema.

Para cada ferramenta que o usuário aceitar, instalar com o gerenciador detectado:

**macOS (Homebrew):**
```bash
brew install gh fzf jq
npm install -g tsx
```

**Windows (winget):**
```powershell
winget install --id GitHub.cli -e
winget install --id junegunn.fzf -e
winget install --id jqlang.jq -e
npm install -g tsx
```

**Windows (Chocolatey):**
```powershell
choco install gh fzf jq -y
npm install -g tsx
```

**Windows (Scoop):**
```powershell
scoop install gh fzf jq
npm install -g tsx
```

**Linux (apt):**
```bash
sudo apt update && sudo apt install -y gh fzf jq
npm install -g tsx
```

**Linux (dnf):**
```bash
sudo dnf install -y gh fzf jq
npm install -g tsx
```

**Linux (pacman):**
```bash
sudo pacman -S --noconfirm github-cli fzf jq
npm install -g tsx
```

Após instalar, verificar cada uma:
```bash
gh --version
fzf --version
jq --version
tsx --version
```

> **Nota Windows:** Se estiver usando PowerShell e algum comando não for reconhecido após a instalação, fechar e reabrir o terminal para atualizar o PATH.

---

### Passo 4: Plugins e extensões da ferramenta de IA

#### Superpowers (multi-plataforma)

O **Superpowers** (https://github.com/obra/superpowers) é o conjunto de skills de workflow (brainstorming, planning, code review, TDD, debugging, executing-plans, etc.) usado neste projeto. Suporta múltiplas ferramentas:

| Ferramenta              | Comando de instalação                                                        |
| ----------------------- | ---------------------------------------------------------------------------- |
| **Claude Code**         | `/plugin install superpowers@claude-plugins-official` (marketplace oficial)  |
| **Antigravity**         | `agy plugin install https://github.com/obra/superpowers`                     |
| **Cursor**              | `/add-plugin superpowers` no Agent chat (ou via plugin marketplace)          |
| **OpenAI Codex**        | Buscar "Superpowers" via interface `/plugins`                                |
| **GitHub Copilot CLI**  | Registrar marketplace, depois `copilot plugin install`                       |
| **Gemini CLI**          | `gemini extensions install` direto do repo                                   |
| **OpenCode**            | Seguir instruções no arquivo de config do projeto                            |

Consultar https://github.com/obra/superpowers/blob/main/README.md para detalhes atualizados.

#### Outras integrações

| Capacidade                | Claude Code                              | Cursor                                | VSCode + Copilot                                  | Codex / Antigravity                  |
| ------------------------- | ---------------------------------------- | ------------------------------------- | ------------------------------------------------- | ------------------------------------ |
| Browser automation (E2E)  | `playwright@claude-plugins-official`     | Playwright MCP via `.cursor/mcp.json` | Playwright MCP via `MCP: Add Server`              | Playwright MCP                       |
| Language Server (LSP)     | Plugin LSP da stack (ex.: `typescript-lsp@claude-plugins-official`) | Built-in / extensão da stack          | Built-in / extensão da stack                      | Tool-dependent                       |

#### Comandos de instalação por ferramenta (Claude Code)

A primeira sessão interativa do Claude Code já registra o marketplace oficial (`claude-plugins-official`). Numa máquina onde ainda não houve sessão interativa, registre o marketplace antes de instalar, como indica a [documentação de plugins do Claude Code](https://code.claude.com/docs/en/discover-plugins):

```bash
# Só numa máquina sem sessão interativa anterior do Claude Code:
claude plugin marketplace add anthropics/claude-plugins-official

claude plugin install superpowers@claude-plugins-official
claude plugin install playwright@claude-plugins-official

# Opcional: instale apenas o plugin LSP correspondente à stack do projeto
# Exemplo para TypeScript/JavaScript:
# claude plugin install typescript-lsp@claude-plugins-official
```

Se algum plugin falhar:
1. Verificar se o marketplace oficial aparece em `claude plugin marketplace list`
2. Se não aparecer, pedir ao usuário para executar `! claude plugin marketplace add anthropics/claude-plugins-official` (o `!` executa na sessão)
3. Tentar novamente a instalação
4. Se persistir, pedir ao usuário para reiniciar a sessão ou executar `/reload-plugins`

#### Para outras ferramentas

- **Cursor:** Playwright MCP em `.cursor/mcp.json`. Superpowers via `/add-plugin superpowers`.
- **VSCode + Copilot:** Playwright MCP pelo comando `MCP: Add Server` (ver a [referência de configuração de MCP do VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)). Superpowers via Copilot CLI.
- **Codex:** Superpowers via `/plugins`. Playwright MCP conforme doc da ferramenta.
- **Antigravity:** Superpowers via `agy plugin install https://github.com/obra/superpowers`. Playwright MCP conforme doc da ferramenta.
- **Gemini CLI:** `gemini extensions install` direto do repo do Superpowers.

Após instalar/configurar, informar:

> **Capacidades configuradas:**
> - **Superpowers**: brainstorming, planning, code review, TDD, debugging, executing-plans, etc.
> - **Playwright MCP**: automação de browser (testes E2E, validação visual)
> - **Language Server (LSP) da stack**: análise e navegação de código

---

### Passo 5: Integrações declaradas

Rode, na ordem abaixo, só os itens que o Passo 1 marcou. Para os demais, anote "não usado" no resumo.

#### 5.1 Host Git

- **GitHub:** confirme o login com `gh auth status`. Sem login, rode `gh auth login`.
- **GitLab (GitLab.com ou Self-Managed):** invoque a skill [`setup-gitlab-mcp`](setup-gitlab-mcp.md). Ela configura o MCP oficial (`/api/v4/mcp`, Streamable HTTP a partir da 18.6) quando disponível na edição/versão da instância ou orienta a alternativa via `glab` (`glab auth status` / `glab auth login`, com `--hostname <host>` em Self-Managed) ou API REST v4.
- **Azure Repos:** invoque a skill `setup-azure-mcp`. Se o board também for Azure DevOps, rode a skill uma vez só, no item 5.2.
- **Bitbucket Cloud:** invoque a skill [`setup-bitbucket-mcp`](setup-bitbucket-mcp.md) (Atlassian Rovo MCP v2 em entrada própria — mesmo provedor de Jira e Confluence em `setup-jira` e `docs-target`; ou API REST 2.0 como alternativa). Em **Antigravity + Atlassian Cloud**, quem optar pelo plugin **Atlassian Teamwork Graph CLI (`atlassian-twg-cli`)** configura `/twg-setup` (Opção C em [`setup-jira.md`](setup-jira.md#opção-c--atlassian-teamwork-graph-cli-twg--antigravity-e-atlassian-cloud)) para Jira/Confluence e roda `twg setup bitbucket` (que configura um token separado do Bitbucket), mantendo linhas separadas por capacidade na referência do projeto. **Bitbucket Data Center** não é coberto pelo Rovo MCP nem pelo `twg` (possui servidor MCP próprio na 10.5+, fora do escopo do kit).
- **Outro host Git (ex.: Bitbucket Data Center):** siga o [contrato de integração](../docs/integracoes.md#contrato-de-integração) e registre na referência do projeto o caminho disponível (MCP, CLI, API ou operação manual).

#### 5.2 Board

- **Azure DevOps:** invoque a skill `setup-azure-mcp`. Ela configura o MCP do Azure DevOps na ferramenta de IA em uso, conforme o guia oficial, autentica pelo navegador e testa a conexão.
- **Jira:** invoque a skill `setup-jira` (Rovo MCP `/v2/mcp`, `mcp-atlassian`, ou — em **Antigravity + Atlassian Cloud** — o plugin `atlassian-twg-cli` via `/twg-setup`; se já concluiu o `/twg-setup` no item 5.1, não precisa repetir o login OAuth de Jira/Confluence).
- **Linear:** invoque a skill [`setup-linear`](setup-linear.md). Ela configura o Linear Remote MCP (`https://mcp.linear.app/mcp` ou `/mcp/readonly`) no formato nativo da ferramenta em uso, autentica via OAuth 2.1 e valida a leitura do roadmap e dos estados.
- **GitHub Projects ou GitHub Issues:** invoque a skill [`setup-github-projects`](setup-github-projects.md). Confirme o login com `gh auth status` mesmo quando o host Git não for GitHub (o item 5.1 só faz esse login quando o host é GitHub) e siga apenas o modo declarado na referência do projeto (somente Issues, somente Projects v2 com escopo `project`/`read:project`, ou combinado).
- **Outro board:** siga o [contrato de integração](../docs/integracoes.md#contrato-de-integração) e registre na referência do projeto o caminho disponível (MCP, CLI, API ou operação manual).

#### 5.3 Análise estática

A análise estática local vale para qualquer projeto e não depende do SonarQube. Confira o comando de lint registrado na referência do projeto. Em JavaScript e TypeScript com ESLint, o [`phase-code-review`](phase-code-review.md) recomenda o `eslint-plugin-sonarjs` (passo 8). Não instale dependências do projeto neste setup sem pedido do usuário.

Se o projeto declarou SonarQube, verifique se o Docker está rodando:

```bash
docker info > /dev/null 2>&1 && echo "Docker OK" || echo "Docker NÃO está rodando"
```

Se Docker não estiver rodando:
> O SonarQube MCP requer Docker. Deseja pular este passo e configurar depois? (s/n)
> Se sim, você pode executar `/setup-sonarqube-mcp` a qualquer momento.

Se Docker estiver disponível, invocar a skill `setup-sonarqube-mcp`:

> Agora vamos configurar a análise de qualidade de código via SonarQube.

Seguir o fluxo da skill `setup-sonarqube-mcp` (gerar token, configurar MCP com Docker, testar análise).

Opcional: o hook que bloqueia a leitura de arquivos com segredos não vem no kit. Quem quiser roda, no próprio projeto, o comando de integração do CLI `sonar` (ver a seção "Opcional: hook de segredos do CLI `sonar`" no `setup-sonarqube-mcp`).

#### 5.4 Registro de horas

- **7pace:** Seguir o fluxo da skill `setup-7pace` (gerar token, guardar o token sem passar pela conversa com a IA e exportar `SEVENPACE_API_TOKEN` e `SEVENPACE_BASE_URL`, testar criação/deleção de worklog).
- **Clockify:** siga a [integração Clockify](../.claude/integrations/timetracking/README.md).
- **7pace e Clockify:** faça os dois itens acima. O wrapper da integração Clockify registra nos dois provedores.
- **Outro provedor:** confira se o adaptador do projeto existe. Se não existir, registre a pendência no resumo e aponte a Receita B do [guia de expansão](../GUIA-DE-EXPANSAO.md).

Jornada, rituais, tipos de atividade e horas faturáveis não fazem parte do setup. O [`timesync`](timesync.md) lê esses valores da referência do projeto.

#### 5.5 Documentação

- **Repositório:** nada a configurar.
- **Confluence, Outline ou Notion:** invoque a skill `docs-target` (para **Confluence Cloud**, quem já configurou o Rovo MCP ou concluiu o OAuth de `/twg-setup` nos itens 5.1–5.2 reutiliza a mesma autenticação e apenas valida o espaço e as permissões de escrita).

---

### Passo 6: Ferramentas opcionais de produtividade

RTK e SCM Breeze são preferências pessoais. O fluxo do kit funciona sem eles, e o setup não os instala por padrão. Pergunte uma vez se o usuário quer algum deles, com "nenhum" como resposta padrão. Antes de instalar, avise o efeito de cada um fora do projeto:

| Ferramenta | O que faz | Efeito fora do projeto |
| --- | --- | --- |
| `rtk` | [RTK](https://github.com/rtk-ai/rtk): proxy de CLI que comprime a saída dos comandos antes de ela chegar ao contexto da IA | Nos agentes com hook, o `-g` instala um hook global que reescreve os comandos de shell do agente em todos os projetos da máquina. Nos agentes com arquivo de regras, o RTK grava instruções num arquivo do projeto atual, sem hook |
| `scm_breeze` | [SCM Breeze](https://github.com/scmbreeze/scm_breeze): atalhos de git e de shell | O instalador acrescenta uma linha ao `.bashrc` ou ao `.zshrc` |

#### RTK

Segundo o [INSTALL.md do repositório do RTK](https://github.com/rtk-ai/rtk/blob/master/INSTALL.md), no Claude Code o `rtk init -g` pede confirmação, guarda uma cópia em `~/.claude/settings.json.bak` e registra o hook `PreToolUse` em `~/.claude/settings.json`. Ele também cria `~/.claude/RTK.md` e acrescenta `@RTK.md` ao `~/.claude/CLAUDE.md`. Sem `-g`, o `rtk init` vale só para o projeto atual e não instala hook. Para remover o hook global, use `rtk init -g --uninstall`.

Instale com versão fixa. O script oficial lê a variável `RTK_VERSION` e, antes de instalar, confere o SHA-256 do pacote baixado contra o `checksums.txt` da release. A variável `RTK_SKIP_CHECKSUM=1` desliga essa conferência: não a use. Escolha a tag na [página de releases](https://github.com/rtk-ai/rtk/releases), baixe o script e revise-o antes de rodar:

```bash
curl -fsSLo rtk-install.sh https://raw.githubusercontent.com/rtk-ai/rtk/refs/heads/master/install.sh
# revise rtk-install.sh antes de executar
RTK_VERSION=vX.Y.Z sh rtk-install.sh
```

O README do RTK também documenta `brew install rtk` (macOS e Linux com Homebrew) e `winget install rtk-ai.rtk` (Windows). Esses dois instalam a versão atual do pacote.

Para ativar, use o comando da ferramenta de IA em uso, conforme o README do RTK:

```bash
# Agentes com hook (com -g, o hook vale para todos os projetos da máquina)
rtk init -g                     # Claude Code
rtk init -g --copilot           # GitHub Copilot (VS Code e CLI)
rtk init -g --agent cursor      # Cursor
rtk init -g --gemini            # Gemini CLI
rtk init -g --codex             # Codex

# Agentes com arquivo de regras (sem hook; o arquivo fica no projeto atual)
rtk init -g --agent windsurf    # Windsurf: cria .windsurfrules no projeto atual, mesmo com -g
rtk init --agent cline          # Cline / Roo Code
rtk init --agent kilocode       # Kilo Code
```

No Google Antigravity, as fontes do RTK divergem. O README lista `rtk init --agent antigravity` como arquivo de regras, e a página [Supported Agents](https://www.rtk-ai.app/docs/getting-started/supported-agents/) descreve um plugin com hook, no projeto sem `-g` e na máquina inteira com `-g`. Confira essa página antes de instalar.

No Claude Code, `rtk init -g --no-patch` mostra as instruções para configurar o hook à mão, sem alterar o `settings.json`. Depois de ativar, reinicie a ferramenta de IA. Para conferir a economia, use `rtk gain --history`.

Com o RTK ativo, rode as verificações críticas sem compressão antes de declarar o resultado ou abrir o PR (ex.: `rtk bypass <cmd>`; em versões antigas do RTK, `rtk proxy <cmd>`), como pedem o `phase-code-review` e a validação pré-PR do `start-workflow`.

#### SCM Breeze

```bash
git clone https://github.com/scmbreeze/scm_breeze.git ~/.scm_breeze
~/.scm_breeze/install.sh
```

O README do SCM Breeze não lista versões publicadas. Para fixar uma, faça checkout de um commit conhecido em `~/.scm_breeze` antes de rodar o instalador. Para remover, use `~/.scm_breeze/uninstall.sh`, que tira a linha do `.bashrc` ou do `.zshrc`.

---

### Passo 7: Verificação final

Apresentar resumo do que foi configurado:

> ## Setup completo!
>
> | Item | Provedor | Status |
> |------|----------|--------|
> | **Ferramentas do sistema** | | [lista do que foi instalado] |
> | **Superpowers** (multi-plataforma) | | [OK / não instalado] |
> | **Playwright MCP / plugin** | | [OK / não instalado] |
> | **Language server da stack** | | [OK / não instalado] |
> | **Host Git** | [provedor] | [OK / pulado] |
> | **Board** | [provedor ou nenhum] | [OK / pulado / não usado] |
> | **Análise estática** | [linter local e, quando declarado, SonarQube] | [OK / pulado] |
> | **Registro de horas** | [provedores ou nenhum] | [OK / pulado / não usado] |
> | **Documentação** | [repositório ou plataforma] | [OK / pulado] |
> | **Ferramentas opcionais** | [RTK, SCM Breeze ou nenhuma] | [OK / não instaladas; hook global ativo?] |
>
> **Próximos passos:**
> - Leia `.claude/PROJECT_REFERENCE.md` (ou `templates/project-reference.template.md`, enquanto a referência não existir)
> - Use `/spec-builder` para criar especificações de novas features
> - Use o workflow documentado em `docs/workflow.md` como referência
> - Para itens pulados, execute a skill de setup correspondente quando precisar (ex.: `/setup-azure-mcp`, `/setup-jira`, `/setup-linear`, `/setup-github-projects`, `/setup-bitbucket-mcp`, `/setup-gitlab-mcp`, `/setup-sonarqube-mcp`, `/setup-7pace`, `/docs-target`)

---

## Notas

- Este setup é idempotente: rodar novamente não causa problemas (ferramentas já instaladas são detectadas e puladas)
- Cada skill de setup pode ser executada individualmente a qualquer momento
- As credenciais ficam fora do git. A configuração de MCP fica no arquivo da ferramenta de IA em uso, fora do projeto (ex.: `~/.claude.json` no Claude Code, `~/.cursor/mcp.json` no Cursor), e guarda o token só como referência a uma variável de ambiente, nunca o valor. O token de cada provedor de horas fica no local escolhido no setup dele (no 7pace, Keychain, 1Password, Bitwarden ou `~/.7pace`, conforme o `setup-7pace`)
