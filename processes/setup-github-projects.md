---
name: setup-github-projects
description: "Use quando o board do projeto for GitHub Projects (v2) e/ou GitHub Issues e o acesso via GitHub CLI (gh) ou GraphQL ainda não estiver configurado ou mapeado na referência do projeto."
---

# Setup GitHub Projects (v2) e GitHub Issues

Configura e valida o uso de **GitHub Projects (v2)** junto com **GitHub Issues** nos processos do kit (`create-work-item`, `start-workflow`, `simbiose` e `full-setup`).

> **Política de automação:** no padrão do kit, mudar o estado de itens no board fica com a pessoa (`só a pessoa` em [Política de automação](../templates/project-reference.template.md#política-de-automação)). Consultas e leitura do roadmap são somente leitura; criação de issues/cartões e edição de campos/status seguem a política registrada na referência do projeto.

---

## 1. Distinção essencial: GitHub Issues vs. GitHub Projects (v2)

No GitHub, a **Issue** e o **cartão no Project** são objetos distintos, com escopos, IDs, estados e permissões separados. Misturar os dois leva a falhas silenciosas (como fechar uma issue achando que moveu a coluna, ou editar `Status` no Project sem atualizar a issue).

| Dimensão | GitHub Issues (`gh issue`) | GitHub Projects v2 (`gh project` / GraphQL `ProjectV2`) |
| --- | --- | --- |
| **Onde mora** | Em um repositório (`<dono>/<repositório>`) | Em um dono — organização ou usuário (`orgs/<dono>/projects/<N>` ou `users/<dono>/projects/<N>`) |
| **Identificador** | `#<número>` e URL da issue (ex.: `.../issues/42`) | Project ID (`PVT_...`), Item ID do cartão (`PVTI_...`), Field ID (`PVTSSF_...`) e Option ID |
| **Tipos de registro** | Issue de repositório | Cartão (`ProjectV2Item`) apontando para **Issue**, **Pull Request** ou **Draft Issue** (rascunho que só existe no Project, sem `#<número>` de repositório) |
| **Estado vs. campos** | Estado nativo binário: `OPEN` ou `CLOSED` (mais `labels`, `assignees`, `milestone`, sub-issues / task lists) | Campos customizados do board: `Status` (ex.: `Backlog`, `Ready`, `In progress`, `In review`, `Done`), `Priority`, `Owner`, `Iteration`, datas, texto, número |
| **Relação entre os dois** | Fechar uma issue (`CLOSED`) **não** move o campo `Status` do Project, salvo se o Project tiver uma automação built-in configurada para isso | Mover `Status` para `Done` no Project **não** fecha a issue no repositório |
| **Permissões / escopos** | Acesso ao repositório (Issues read/write); funciona mesmo sem escopo `project` | Exige escopo `project` no token do `gh` **e** permissão no Project (que pode pertencer a outra org/usuário ou acompanhar código hospedado fora do GitHub) |

---

## 2. Autenticação e escopos (`gh`)

Confirme o login mesmo quando o host Git do projeto não for GitHub (por exemplo, código no GitLab com board no GitHub Projects):

```bash
gh auth status
```

- **Sem login no GitHub (para GitHub Projects):**
  ```bash
  gh auth login --scopes project
  ```
- **Já autenticado no GitHub, mas sem o escopo `project` em `gh auth status`:**
  ```bash
  gh auth refresh -s project
  ```
  > O `gh auth refresh` só amplia um login que já existe; sem login prévio ele falha.
- **Somente GitHub Issues (sem Projects v2):** `gh auth login` já basta.

> **Credenciais:** nunca grave `GH_TOKEN` / PAT em arquivos versionados. O `gh auth login` armazena a credencial no keychain do sistema ou no armazenamento seguro do CLI.

---

## 3. Comandos por operação (Issues vs. Projects v2)

Use `<dono>` (login da org ou usuário) e `<número>` lidos da URL do Project (`https://github.com/orgs/<dono>/projects/<número>` ou `https://github.com/users/<dono>/projects/<número>`), e `<repo-dono>/<repositório>` para as issues do repositório.

### 3.1 Leitura do roadmap e descoberta de campos (somente leitura)

```bash
# Metadados do Project (retorna também o Project ID "PVT_...")
gh project view <número> --owner <dono> --format json

# Campos customizados e opções válidas (Status, Priority, Iteration, Field IDs e Option IDs)
gh project field-list <número> --owner <dono> --format json

# Itens do board / roadmap (Issue, PullRequest e DraftIssue), com filtro opcional
gh project item-list <número> --owner <dono> --limit 100 --format json
gh project item-list <número> --owner <dono> --query "-status:Done" --field "Status" --field "Priority"
```

Para consultar detalhes da issue no repositório (descrição completa, comentários, labels e PRs ligados):

```bash
gh issue view <issue-num> --repo <repo-dono>/<repositório> --json number,title,state,body,labels,url
gh issue list --repo <repo-dono>/<repositório> --state open
```

### 3.2 Criar item e vincular ao Project

1. **Criar a Issue no repositório** (recomendado para entregas rastreáveis com `#<número>` e fechamento automático em PR):
   ```bash
   gh issue create --repo <repo-dono>/<repositório> \
     --title "<título>" \
     --body "<descrição e critérios de aceite>"
   ```
2. **Adicionar a Issue (ou PR) como cartão no Project:**
   ```bash
   gh project item-add <número> --owner <dono> --url <url-da-issue-ou-pr> --format json
   ```
3. **Alternativa — Draft Issue (rascunho só no Project):** use quando o time mantém ideias de roadmap sem issue no repositório:
   ```bash
   gh project item-create <número> --owner <dono> --title "<título>" --body "<descrição>" --format json
   ```
4. **Vínculo com PR e hierarquia:**
   - No corpo do PR, referencie a issue do repositório (`Refs #<n>` para vincular sem fechar automaticamente, ou `Closes #<n>` quando a convenção do time fecha a issue no merge).
   - Se o Project também acompanha PRs como cartões, adicione o PR com `gh project item-add <número> --owner <dono> --url <url-do-pr>`.
   - Para hierarquia pai-filho no GitHub, use sub-issues (quando habilitadas na org/repositório) ou task list / link explícito (`Parent: #<feature>`) na descrição da issue.

### 3.3 Mover status e editar campos do Project (segue a Política de automação)

No padrão do kit (`Mudar o estado de itens no board = só a pessoa`), **prepare o comando abaixo, mostre ao usuário e pare**. Execute apenas quando a política de automação do projeto autorizar (e, se `o agente depois de confirmação`, somente após o sim explícito).

- **Por nome do campo e URL (para Issue ou PR já adicionada ao Project):**
  ```bash
  gh project item-edit <número> --owner <dono> \
    --url <url-da-issue-ou-pr> \
    --field "Status" \
    --value "<nome-exato-da-opção>"
  ```
- **Por node IDs (obrigatório para `DraftIssue`, ou útil em scripts/versões antigas do `gh`):** obtenha `project-id` (`PVT_...`), `field-id` (`PVTSSF_...`) e `single-select-option-id` com `gh project view` e `gh project field-list`, e `item-id` (`PVTI_...`) com `gh project item-list`:
  ```bash
  gh project item-edit \
    --id <PVTI_item_id> \
    --project-id <PVT_project_id> \
    --field-id <PVTSSF_field_id> \
    --single-select-option-id <option_id>
  ```
- **Limpar um campo:** troque o valor por `--clear`.
- **Fallback GraphQL (`gh api graphql`):** quando precisar ler ou atualizar estruturas não expostas pelo subcomando `gh project`, use a [API GraphQL de Projects](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects) (`updateProjectV2ItemFieldValue`).

---

## 4. Configuração de referência (`.claude/PROJECT_REFERENCE.md`)

Ao rodar [`simbiose`](simbiose.md) / [`integrar`](integrar.md) em um projeto que usa GitHub Projects + Issues, registre **Issues** e **Projects v2** explicitamente na referência do projeto:

### Em **Board e Fluxo de Trabalho**

- **Tracker e board:**
  - **Issues:** repositório `https://github.com/<repo-dono>/<repositório>/issues` via `gh issue`
  - **Project (board/roadmap):** `https://github.com/<orgs|users>/<dono>/projects/<número>` (`PVT_...`) via `gh project` / `gh api graphql`
- **Tipos e vínculos:** Feature / épico (Issue com label `epic` ou Draft Issue no roadmap) → User Story (Issue no repositório vinculada ao Project via `gh project item-add`) → Tasks (sub-issues ou checklist na Story); Bugs como Issue com label `bug`.
- **Critérios de aceite:** seção `## Critérios de aceite` no corpo da Issue (ou template em `.github/ISSUE_TEMPLATE/`).
- **Estados e transições:**
  - **Issue (repositório):** `OPEN` → `CLOSED` (fechamento manual ou via `Closes #<n>` no merge, conforme convenção do time)
  - **Project (campo `Status`):** listar as opções exatas de `gh project field-list` (ex.: `Backlog` → `Ready` → `In progress` → `In review` → `Done`) e demais campos relevantes (`Priority`, `Owner`, `Iteration`)
- **Responsáveis pelas transições:** conforme a linha **Mudar o estado de itens no board** da **Política de automação** (anotar também quais transições já são feitas por automações nativas do GitHub Projects, ex.: "Item closed → Status Done").
- **Link do item em PR/MR:** `Refs #<n>` ou `Closes #<n>` (ou URL completa da issue quando o PR estiver em outro repositório/host Git).

### Em **Integrações por Capacidade**

Registre **linhas separadas** para Issues e para Projects v2 (porque têm escopos e destinos diferentes):

| Capacidade / operação | Provedor, edição e destino | Cliente e conector | Autenticação e permissões | Alternativa | Estado e evidência |
| --- | --- | --- | --- | --- | --- |
| Board / consulta e criação de issues | GitHub Issues (GitHub.com), `<repo-dono>/<repositório>` | Cliente em uso + `gh issue` | `gh auth login` + escrita de Issues no repositório | Interface web / API REST | Registrar data, versão do `gh` e resultado |
| Board / leitura do roadmap e campos | GitHub Projects v2 (GitHub.com), `<dono>` / Project `#<número>` | Cliente em uso + `gh project` / `gh api graphql` | `gh auth` com escopo `project` + leitura no Project | Interface web | Registrar data, versão do `gh` e resultado |
| Board / adicionar cartões e mover status | GitHub Projects v2 (GitHub.com), `<dono>` / Project `#<número>` | Conforme Política de automação (`gh project item-add` / `item-edit`) | Escopo `project` + escrita no Project + autorização na Política | Interface web | Registrar data, versão do `gh` e resultado |

---

## 5. Validação na configuração de referência

Para validar a integração no projeto (leitura primeiro; escritas apenas com confirmação e dentro da Política de automação):

1. **Autenticação e escopo:** rode `gh auth status` e confirme a presença do escopo `project`.
2. **Leitura do roadmap e campos:** rode `gh project view <número> --owner <dono> --format json`, `gh project field-list <número> --owner <dono> --format json` e `gh project item-list <número> --owner <dono> --limit 30 --format json`. Confirme que campos (`Status`, `Priority`, etc.) e tipos de cartão (`Issue`, `DraftIssue`, `PullRequest`) aparecem corretamente.
3. **Consulta de issue no repositório:** rode `gh issue list --repo <repo-dono>/<repositório> --limit 10` e confirme acesso independente do Project.
4. **Criação, vínculo e movimentação de status (com autorização):** crie ou selecione uma issue de teste, vincule-a ao Project com `gh project item-add` e teste `gh project item-edit` no campo `Status` (ou confirme que o agente prepara o comando e para quando a política for `só a pessoa`).
5. **Evidência de referência do próprio kit:** os comandos de leitura (`gh project view`, `gh project field-list`, `gh project item-list` com `gh 2.103.3`) e operações de adição/edição de campos por `gh`/GraphQL foram exercitados no [Project #6](https://github.com/users/Ghostavio/projects/6) do repositório do Symbiote-AI (ver [`docs/integracoes.md`](../docs/integracoes.md#matriz-inicial)).

---

## Próximos passos

- Confira [`ai-tools-matrix.md`](../ai-tools-matrix.md#mapeamento-de-tool-calls--github-projects-v2-e-github-issues) para o mapeamento completo de comandos.
- Rode [`simbiose`](simbiose.md) se ainda não especializou o projeto: ele registra Issues e Projects v2 separadamente na referência do projeto e mantém `setup-github-projects` no lugar de `setup-azure-mcp`/`setup-jira`.
