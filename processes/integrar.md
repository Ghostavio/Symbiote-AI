---
name: integrar
description: "Depreciado. Use simbiose para aplicar o Symbiote-AI a um projeto existente."
---

# Integrar — Adaptar o Symbiote-AI ao projeto host

> A invocação direta de `/integrar` foi depreciada. Use [`/simbiose`](simbiose.md) como entrada principal. Este procedimento continua sendo o caminho de integração para projetos existentes.

Esta skill **especializa o kit genérico** para o projeto onde ele foi solto. O kit foi montado com uma arquitetura de indireção — **processos canônicos tool-neutral** (`processes/*.md`), **wrappers finos por ferramenta** (`.agents/skills/`, `.claude/skills/`, `.cursor/rules/`, `AGENTS.md`, `GEMINI.md`, `.github/copilot-instructions.md`) e a **`ai-tools-matrix.md`** — e usa **placeholders** (`<AZURE_ORG>`, `<PROJECT_KEY>`, …). O `integrar` detecta o contexto, mapeia os placeholders para valores reais e reescreve os arquivos.

## Modo de operação: interativo (detectar → plano → aplicar)

**Antes de gravar qualquer arquivo, apresente o plano e espere a confirmação explícita do usuário.** A integração reescreve arquivos que já são do projeto, e é no plano que o usuário vê o que vai mudar.

Trabalhe em um repositório com git limpo (ou faça um commit antes, conforme a política de automação; no padrão do kit, com a confirmação do usuário). É pelo diff do git que a mudança se revisa e se reverte.

## Passo 1 — Detectar o contexto do projeto

Inspecione o repositório host (sem alterar nada ainda):

- **Stack & linguagem:** `package.json`, `composer.json`, `pom.xml`/`build.gradle`, `go.mod`, `*.csproj` (verifique também o atributo `Sdk` do `<Project>`, ex.: `Microsoft.NET.Sdk.Web`, os `<PackageReference>` como `Microsoft.AspNetCore.OpenApi` e se o projeto adota `Controllers/` via `AddControllers()`/`MapControllers()` ou Minimal APIs em `Program.cs`), `pyproject.toml`/`requirements.txt`, `Cargo.toml`, etc.
- **Gerenciador de pacotes:** yarn/npm/pnpm/bun, composer, maven/gradle, pip/poetry/uv, cargo…
- **Comandos:** test, lint, typecheck, build, e2e — leia `scripts` do `package.json`/Makefile/CI.
- **Layout:** monorepo? onde fica o código-fonte (`src/`), os testes, os e2e? convenção de módulos?
- **Framework de teste:** Vitest/Jest/Playwright/Cypress, JUnit, pytest, go test, xUnit…
- **Host Git, revisão e CI:** identifique o remoto de destino, o serviço de PR/MR e a configuração de CI. Use a [matriz de integrações](../docs/integracoes.md) para confirmar as operações disponíveis no cliente de IA: para **Bitbucket Cloud**, registre a skill [`setup-bitbucket-mcp`](setup-bitbucket-mcp.md) (Atlassian Rovo MCP v2 em entrada própria, mesmo provedor de Jira e Confluence; distinto de Bitbucket Data Center); para **GitLab**, registre a skill [`setup-gitlab-mcp`](setup-gitlab-mcp.md) anotando separadamente se é **GitLab.com** ou **GitLab Self-Managed** (versão, plano, disponibilidade de `/api/v4/mcp` HTTP 18.6+, `glab` ou API REST). O host Git informa onde está o código e pode ser diferente dos serviços de board, CI e documentação.
- **Board e fluxo de trabalho:** procure links de itens e boards, templates de issues, instruções do time e automações de PR/MR. Se já houver uma integração autorizada, consulte o board em modo de leitura para identificar tipos, campos, estados e transições reais. O host Git é só um indício: um repositório no GitHub pode usar um board externo. Pergunte se houver conflito entre os sinais ou se o board não estiver acessível.
- **Time tracking:** há scripts/menções a 7pace, Clockify, Toggl, Harvest? (default: perguntar).
- **Qualidade de código:** `sonar-project.properties` → SonarQube; ESLint/etc.
- **Plataforma de docs:** wiki do repo, Confluence, Outline, Notion? (ver Passo 2.4).
- **Instruções de IA existentes:** já há `CLAUDE.md`/`AGENTS.md`/`.cursor/rules`/`.github/copilot-instructions.md`? (fundir, não sobrescrever cegamente).
- **Kit já instalado:** há o registro de instalação `.symbiote-ai/instalacao.json` ou os processos do kit em `processes/`? Se o pedido é trazer uma versão nova do kit, siga [Atualizar um projeto que já tem o kit](#atualizar-um-projeto-que-já-tem-o-kit) em vez da integração inteira.
- **Adaptadores compatíveis:** compare arquivos e dependências detectados com os sinais `detect` nos manifestos `adapters/*/*/adapter.json` disponíveis no kit (ver `adapters/README.md`) para sugerir adaptadores de stack, cloud e observabilidade.
- **Regras sobre ações que não se desfazem:** o que as instruções do projeto (`CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md` e afins) já dizem sobre commit, push, PR/MR, merge, deploy, apagar, estado de itens no board e registro de horas.
- **Idioma do projeto:** verifique o idioma predominante em README, documentação, textos de UI, histórico de commits e configuração de i18n (`pt-BR` é o padrão canônico do kit, ajustável para `en`, `es` ou outro idioma do time).

Resuma o que detectou e o que ficou incerto.

## Passo 2 — Mapear dimensões de adaptação (perguntar uma por vez o que não foi detectado)

### 2.1 Tracker de work items

Confirme o tracker e o board quando ainda estiverem indefinidos. Exemplos de escolha incluem Azure DevOps, Jira, GitHub Projects/Issues, Linear, GitLab, outro tracker ou nenhum. Use o conector disponível para o projeto (MCP, CLI ou API):

- **Azure DevOps:** `setup-azure-mcp`
- **Jira:** `setup-jira`
- **Linear:** [`setup-linear`](setup-linear.md) (MCP oficial `https://mcp.linear.app/mcp` ou `/mcp/readonly` na configuração HTTP nativa do cliente; registre workspace, time, projeto/iniciativa, estados via `list_issue_statuses` e convenção de vínculo com PR)
- **GitHub Projects v2 e/ou GitHub Issues:** [`setup-github-projects`](setup-github-projects.md) (registre o modo adotado — somente Issues, somente Projects v2 com `DraftIssue`, ou combinado — separando o repositório das Issues dos campos/status e dos built-in workflows do Project v2; um projeto pode usar GitHub Projects mesmo com o código em outro repositório ou host Git)
- **Outro board:** siga o [contrato de integração](../docs/integracoes.md#contrato-de-integração); se faltar uma integração, indique a operação manual no plano.

- **Fluxo existente:** preserve os tipos de item, vínculos, campos de aceite, estados e regras do time. Mapeie os eventos de desenvolvimento (início, PR/MR aberto para revisão, merge e encerramento) às transições que já existem. Registre quais ações o agente pode executar e quais já são feitas por automação ou dependem de uma pessoa. Esse registro detalha a linha de mudar estado da política de automação (passo 2.9). Um PR/MR aberto como rascunho só entra em revisão quando o fluxo do time indicar.
- **Sem fluxo definido:** proponha **A fazer → Em andamento → Em revisão → Concluído**. Para trabalho com PR/MR, vincule o item ao pedido de revisão, mova para **Em revisão** quando estiver pronto para review e proponha **Concluído** após merge e verificação dos critérios de aceite. Para trabalho sem PR/MR, proponha revisão ou validação conforme o risco. Ajuste a proposta ao tamanho da equipe e peça confirmação antes de aplicar. Quem faz cada transição segue a linha de mudar estado da política de automação (passo 2.9).
- **Sem board:** mantenha a tarefa e a evidência no plano ou diário local. Registre no plano de adaptação que os fluxos do projeto pulam `create-work-item` e a sincronização com o board. Se o time optar por remover a skill da instalação, ajuste também os wrappers e as referências ao processo.

### 2.2 Time tracking
**7pace** · **Clockify** · **Toggl Track** · **Harvest** · 7pace+Clockify · nenhum.
→ O kit traz `scripts/sync-7pace.sh` (7pace, baseado em work item do Azure) e `.claude/integrations/timetracking/` (wrapper + Clockify). Para outras ferramentas, gere o script análogo a partir do modelo (ver "Adaptando o time tracking" abaixo) e ajuste `processes/timesync.md` + matrix. Se "nenhum", remova `timesync`/`setup-7pace` dos wrappers e a referência nos fluxos.

### 2.3 Qualidade de código
**SonarQube** (via MCP) · nenhum · outro.
→ Mantém ou remove, no passo 8 do `phase-code-review`, só o bloco do SonarQube MCP (a análise estática local continua), e a skill `setup-sonarqube-mcp`. Ajuste `projectKey` (`<PROJECT_KEY>`) e registre a escolha em Integrações por Capacidade, que o `full-setup` lê.

### 2.4 Destino da documentação
**Repositório** (in-repo, default) · **Confluence** · **Outline** · **Notion** · outro.
→ Ver [`docs-target.md`](docs-target.md). Se externo, os fluxos publicam discovery/design/diário/post-mortem na plataforma e referenciam a URL no work item/PR (PRs ficam limpos). Configure o MCP/credenciais correspondentes.

### 2.5 Stack, adaptadores e comandos
Confirme os comandos reais: `<TEST_CMD>`, `<LINT_CMD>`, `<TYPECHECK_CMD>`, `<BUILD_CMD>`, `<E2E_CMD>`, e os caminhos `<src>`, `<e2e-dir>`. Se houver adaptadores compatíveis em `adapters/` (ex.: `adapters/stacks/angular/`), confirme quais acoplar para compor `.claude/PROJECT_REFERENCE.md`, fornecer checks específicos ao `phase-code-review` e sugerir comandos/presets de editor opcionais. Sem adaptador pronto para a stack, adapte os checks do `phase-code-review §2` diretamente aos padrões detectados.

### 2.6 Ferramentas de IA em uso
Claude Code · Antigravity · Gemini CLI · Codex · Cursor · Copilot · outras.
→ Mantenha apenas os wrappers das ferramentas usadas (os demais podem ficar como referência). Garanta que cada um aponte para `processes/*.md`. **Atenção:** `.agents/skills/` é compartilhado por Antigravity, Gemini CLI e Codex, e `GEMINI.md` depende de `AGENTS.md` — em projetos Gemini-only ou Antigravity-only, **preserve `AGENTS.md` e `.agents/skills/`** ao remover wrappers de outras ferramentas. Preserve também `.claude/PROJECT_REFERENCE.md` e `.claude/integrations/` mesmo sem Claude Code: a referência do projeto vale para todas as ferramentas (o `AGENTS.md`, a regra do Cursor e as instruções do Copilot apontam para ela), e o registro de horas no Clockify ou em dois provedores usa `.claude/integrations/timetracking/`. Sem Claude Code, só `.claude/skills/` e `.claude/settings.json` podem sair.

Ao configurar as ferramentas de IA, ofereça o [registro opcional de tokens](../docs/workflow.md#74-registro-de-tokens). Se o usuário quiser ativar, confirme a fonte na [matriz de ferramentas](../ai-tools-matrix.md#fontes-de-consumo-de-tokens) e registre a escolha no plano de integração e na seção **Registro de Tokens** da referência do projeto. Preserve uma preferência existente e use o padrão desativado na ausência de escolha.

### 2.7 Pack de domínio (opcional)
Além dos adaptadores reutilizáveis em `adapters/`, pergunte se o usuário quer **gerar um domain pack** específico do negócio/domínio do projeto (skills de domínio: API, componentes, testes, convenções) a partir do `templates/project-reference.template.md` preenchido.

### 2.8 Idioma do projeto (UI, docs e commits)
**pt-BR** *(padrão canônico do kit)* · **en** · **es** · outro.
→ Os processos canônicos em `processes/` permanecem em `pt-BR` como fonte única de verdade (sem duplicação); registre o idioma escolhido do projeto em `.claude/PROJECT_REFERENCE.md`, `AGENTS.md` e `.github/copilot-instructions.md` (quando mantido) para que os agentes escrevam UI, specs, documentação, revisões e mensagens de commit nesse idioma. A pasta `i18n/` pertence apenas ao repositório do kit e não precisa ser copiada para o projeto host.

### 2.9 Política de automação
Commit · push · abrir PR ou MR · mesclar · publicar ou fazer deploy · apagar · mudar o estado de itens no board · registrar horas.
→ Mostre a tabela da [política de automação](../templates/project-reference.template.md#política-de-automação), com os padrões do kit, ao lado do que o Passo 1 encontrou nas instruções do projeto. Pergunte, uma linha por vez, se o time quer outro valor: só a pessoa, o agente depois de confirmação ou o agente sozinho. O agente sozinho só entra numa linha quando o usuário o escolhe para ela. Uma regra do projeto mais restrita que o padrão vale e entra na tabela. A linha de mudar estado precisa bater com o fluxo do board do passo 2.1. Até a referência ser gravada, vale o padrão do kit. Diga ao usuário que cada valor pode ser ajustado depois, editando a tabela à mão ou pedindo ao agente na conversa, como em [Como ajustar um valor](../templates/project-reference.template.md#como-ajustar-um-valor).

## Passo 3 — Apresentar o PLANO de adaptação

Mostre, e peça aprovação explícita:

1. **Mapa de placeholders → valores** (tabela): `<AZURE_ORG>`→…, `<PROJECT_KEY>`→…, `<TEST_CMD>`→…, etc.
2. **Adaptadores a acoplar:** lista de adaptadores selecionados (stack/cloud/observabilidade), usando os caminhos declarados em cada `adapter.json` (`files.conventions`, `files.review_checks` e, quando presentes, `files.editor_settings` e `files.skills`). Antes de propor qualquer gravação, compare os nomes (`name`) de todas as skills em `files.skills` **entre si** e com os processos já existentes em `processes/<name>.md`: se duas skills apontarem para o mesmo `processes/<name>.md` ou se esse destino já existir, destaque a colisão no plano e preserve os arquivos existentes até o usuário decidir como seguir (renomear, pular ou substituir).
3. **Arquivos a reescrever:** processos, wrappers (por ferramenta de IA), `ai-tools-matrix.md`, scripts.
4. **Skills a manter / remover / adicionar** (ex.: manter só os setups dos provedores escolhidos — tracker `setup-azure-mcp`, `setup-jira`, `setup-linear` ou `setup-github-projects`, e host Git `setup-bitbucket-mcp` ou `setup-gitlab-mcp`; remover `timesync` se sem time tracking).
5. **Integrações por operação:** indique os provedores, destinos, clientes, conectores e permissões conforme o [contrato de integração](../docs/integracoes.md#contrato-de-integração). Mostre a alternativa quando uma operação não estiver disponível e quais conexões precisam ser configuradas.
6. **Onde a documentação vai morar** (repo vs externo).
7. **Fluxo do board:** mostre o mapeamento detectado ou sugerido, onde ficam os critérios de aceite e quem executa cada transição. Se depender de mudanças no board, liste-as separadamente para aprovação.
8. **Idioma do projeto:** idioma configurado para UI, documentação e mensagens de commit em `.claude/PROJECT_REFERENCE.md`, `AGENTS.md` e `.github/copilot-instructions.md` (quando mantido).
9. **Plano do instalador:** quando o projeto já tiver o kit, use o plano com `--atualizar`, como em [Atualizar um projeto que já tem o kit](#atualizar-um-projeto-que-já-tem-o-kit). Quando os arquivos do kit ainda não estiverem no projeto, rode `python3 <kit>/scripts/install-kit.py <projeto>`, com um `--adaptador <categoria>/<id>` para cada adaptador do item 2 (troque `<kit>` e `<projeto>` pelas pastas). O comando só mostra o plano e não grava nada; com `--json`, a saída é estruturada. Inclua no plano de adaptação a lista dele: arquivos novos, iguais, em conflito e com fusão pendente. Para cada conflito, proponha manter o arquivo do projeto ou fundir à mão o conteúdo do kit. As fusões pendentes (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.claude/settings.json`, `.cursor/settings.json` e `.gitignore`) entram no item 3, com a proposta de fusão de cada arquivo.
10. **Política de automação:** a tabela com o valor de cada ação, do passo 2.9, e a regra do projeto que motivou cada valor diferente do padrão.

## Passo 4 — Aplicar (após aprovação)

Se o plano incluiu o instalador, comece rodando o mesmo comando com `--aplicar`, sem atualizar a pasta do kit entre o plano e o `--aplicar`. Ele copia só os arquivos novos, grava o registro de instalação `.symbiote-ai/instalacao.json`, que entra no commit com o resto, e não toca nos conflitos nem nas fusões pendentes, que você resolve no item 1, conforme o plano aprovado.

1. Resolver os conflitos e as fusões pendentes do plano do instalador, como foram aprovados: fundir à mão, trecho a trecho, sem trocar o arquivo do projeto inteiro, e deixar como está o arquivo do projeto quando essa foi a escolha. No `.gitignore`, só acrescentar as linhas de `.env` que faltarem (`.env`, `.env.*` e `!.env.example`).
2. Substituir placeholders em `processes/`, wrappers, `ai-tools-matrix.md`, scripts (use busca/substituição consistente; valide que nenhum `<PLACEHOLDER>` ficou para trás onde deveria ter valor). Ajustar também `.cursor/settings.json` conforme formatador, linter e extensões do projeto (mesclando o arquivo declarado em `files.editor_settings` de cada adaptador apenas quando presente e aprovado).
3. Acoplar os adaptadores selecionados usando os caminhos declarados no `adapter.json` de cada um: copiar apenas as pastas aprovadas para `adapters/` do projeto host (o instalador faz isso com `--adaptador`, sem carregar adaptadores de outras stacks), compor o arquivo de `files.conventions` em `.claude/PROJECT_REFERENCE.md`, referenciar o arquivo de `files.review_checks` no `phase-code-review` e, quando o adaptador declarar `files.skills` (respeitando a resolução aprovada pelo usuário para eventuais colisões), copiar o conteúdo de cada `SKILL.md` como processo canônico em `processes/<name>.md` (convertendo eventuais links relativos internos a `skills/` para referências por nome `` `<name>` `` ou links irmãos `<name>.md` apenas para skills efetivamente selecionadas) e gerar os wrappers finos correspondentes (`.agents/skills/<name>/SKILL.md`, `.claude/skills/<name>/SKILL.md`, `.cursor/rules/<name>.mdc`, `AGENTS.md` e `.github/copilot-instructions.md`) apontando para `processes/<name>.md` (ver Receita F de `GUIA-DE-EXPANSAO.md`).
4. Renomear/remover skills conforme o plano e ajustar todos os conjuntos de wrappers mantidos (`.agents/skills/`, `.claude/skills/`, `.cursor/rules/`, `AGENTS.md`, `GEMINI.md`, `.github/copilot-instructions.md`) + a `ai-tools-matrix.md` coerentemente — preservando `AGENTS.md` e `.agents/skills/` sempre que Antigravity, Gemini CLI ou Codex estiverem em uso.
5. Configurar os conectores MCP, CLI ou API aprovados no formato dos clientes escolhidos. Use `.mcp.json` para clientes que adotem esse arquivo. Preserve as configurações existentes e mantenha credenciais fora dos arquivos versionados.
6. Configurar o time tracking escolhido (script + chaves no `.env.example`).
7. Configurar o destino de documentação (in-repo vs MCP externo).
8. Preencher `templates/project-reference.template.md` → `.claude/PROJECT_REFERENCE.md` com a arquitetura, as convenções, o idioma alvo do projeto (atualizando também a seção de idioma em `AGENTS.md` e `.github/copilot-instructions.md`, quando mantidos), o mapeamento aprovado do board, as integrações por operação e, na seção **Política de automação**, os valores aprovados no passo 2.9. Aponte para a documentação existente do time quando ela já definir o fluxo. Use a `ai-tools-matrix.md` para os nomes de chamadas por cliente. Configure o board apenas se isso fizer parte do plano aprovado.
9. (Opcional) Gerar o domain pack para o stack.

## Passo 5 — Verificar e resumir

- `git status` / `git diff` — apresente um resumo do que mudou (rede de segurança).
- Liste os **próximos passos manuais**: preencher `.env` (a partir do `.env.example`), rodar `full-setup`/`setup-*`, autenticar MCPs.
- Aponte qualquer placeholder que **propositalmente** ficou para o usuário preencher.

## Atualizar um projeto que já tem o kit

Para trazer uma versão nova do kit a um projeto que já o tem, não repita a integração inteira. A regra do início deste processo vale aqui: plano primeiro, aprovação explícita antes de gravar e git do projeto limpo, para que a troca de cada arquivo apareça no diff e possa ser revista.

1. **Kit na versão desejada.** Confirme com o usuário a pasta do kit e a versão que ele quer trazer, que precisa ser a do registro ou uma mais nova. Use um clone completo do kit: o histórico dele confere o registro de instalação e, num projeto sem registro, prova os arquivos que o projeto não mexeu. Num kit baixado em zip ou num clone raso ou parcial, o registro sozinho não troca nenhum arquivo, e o que difere fica como conflito. A opção `--confiar-no-registro` aceita o registro como única prova; use-a só com a aprovação explícita do usuário, depois de conferir o registro pelo histórico do git do projeto, e repita-a no `--aplicar`. Se o instalador falhar ao listar os arquivos rastreados do checkout, ele sai com código 2 antes de montar o plano. Confira com o usuário a causa indicada, como Git fora do PATH ou um clone de outro dono, e rode o plano de novo. Se a listagem funcionar mas a consulta posterior ao histórico falhar, a opção `--confiar-no-registro` não vale. Se o plano avisar que o kit é mais antigo ou de outro ramo que o que gravou o registro, pare: com esse kit, o `--aplicar` não grava nada. Peça ao usuário um kit que tenha o commit do registro e rode o plano de novo. Se o usuário disser que esse commit foi reescrito, por um amend, um rebase ou um squash, e não existe em kit nenhum, mostre a saída de "O kit diante do registro", no `scripts/README.md` do kit, e só a siga com a aprovação explícita dele. Se o plano avisar que não há como saber se o kit é mais novo, confira a versão com o usuário antes de seguir: o registro mantém o commit dele e anota à parte o kit desta aplicação. Se o plano disser que o registro cita caminhos que este instalador não aceita mais, mostre-os ao usuário: o registro seguinte sai sem eles, e os arquivos ficam no projeto como estão.
2. **Plano da atualização.** Rode `python3 <kit>/scripts/install-kit.py <projeto> --atualizar` (troque `<kit>` e `<projeto>` pelas pastas). O comando só mostra o plano e não grava nada; com `--json`, a saída é estruturada. Os adaptadores são os do registro; mude-os só se o usuário pedir, listando com `--adaptador` todos os que o projeto deve ter e acrescentando `--trocar-adaptadores`. Sem registro, o instalador não escolhe sozinho os adaptadores que o projeto já tem: o plano os mostra, e você acrescenta um `--adaptador <categoria>/<id>` para cada um que o projeto continua usando. Com registro, o plano mostra também um adaptador que o projeto tem e que o registro não escolhe; para incluí-lo, siga a regra de mudar os adaptadores, acima.
3. **Apresentar o plano** e pedir aprovação explícita, arquivo por arquivo:
   - **atualizáveis:** o projeto não mexeu, e o kit tem versão nova; o `--aplicar` os troca;
   - **novos:** o `--aplicar` os copia. Sem registro, um arquivo que o projeto apagou de propósito, como um invólucro de uma ferramenta que o time não usa, também aparece aqui e volta; inclua no plano tirá-lo de novo depois do `--aplicar`;
   - **conflitos:** o projeto mexeu, ou não há como provar que não mexeu. Para cada um, proponha manter o arquivo do projeto ou trazer para ele, trecho a trecho, as mudanças da versão nova do kit. Quando o motivo diz que só o registro prova, sem o histórico do kit, ofereça também as duas saídas do motivo: um clone do kit com histórico ou `--confiar-no-registro`;
   - **fusões pendentes:** instruções e configurações que o projeto personaliza (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.claude/settings.json`, `.cursor/settings.json` e `.gitignore`). Nunca são trocadas. Quando o motivo diz que o kit mudou o arquivo, proponha a fusão da versão nova;
   - **personalizados e removidos pelo projeto:** ficam como estão. Um removido pelo projeto não volta, nem quando o caminho sai do kit e volta numa versão seguinte. O de um adaptador volta como novo só se o usuário tirar o adaptador com `--trocar-adaptadores` e escolhê-lo de novo; o plano lista as marcas que saem do registro com o adaptador. O adaptador escolhido de novo traz como novos todos os arquivos dele que faltam no projeto, inclusive os que o usuário apagou depois de tirá-lo;
   - **bloqueados:** nada é gravado neles. Mostre o motivo de cada um. Um caminho que o registro de instalação recusa, como um nome com dois pontos, precisa mudar de nome no kit;
   - **saíram do kit:** o registro diz que o kit os instalou, o kit não os traz mais, e o instalador não os apaga. Proponha tirar só os que o motivo diz que o projeto não mexeu e que você reconhece como arquivos do kit, como um processo ou um invólucro; mantenha os demais. Quando o motivo diz que o kit nunca publicou o caminho, o arquivo é do projeto e fica. Sem o histórico do kit, o plano não confere isso: na dúvida, mantenha.
4. **Aplicar, depois da aprovação.** Rode o mesmo comando com `--aplicar`. Ele copia os novos, troca os atualizáveis e grava o registro. O `--aplicar` monta o plano de novo: não atualize a pasta do kit nem mude o projeto entre o plano e o `--aplicar`. Em seguida, confira o resumo do `--aplicar` com o plano aprovado: a versão do kit e os arquivos copiados, trocados e em conflito precisam ser os mesmos. Se algo diferir, pare e mostre a diferença ao usuário; o git do projeto, limpo antes, permite desfazer. Depois, faça só o que foi aprovado: as fusões, trecho a trecho, como no item 1 do Passo 4; os placeholders dos arquivos novos, como no item 2; e a retirada dos arquivos que o plano mandou tirar, que segue a Política de automação da referência do projeto.
5. **Verificar e resumir** como no Passo 5. O commit, com o registro de instalação e os arquivos trocados, segue a linha de commit da Política de automação.

---

## Adaptando o time tracking (modelos)

O contrato comum dos scripts: `--description`, `--start` (ISO 8601), `--end`, `--work-item-id` (quando aplicável), `--dry-run`. Para cada ferramenta, gere um `scripts/sync-<tool>.sh` que lê credenciais de variáveis de ambiente (NUNCA hardcode token) e faz o POST. Referência de API por ferramenta:

| Ferramenta | Auth | Endpoint de criação de entrada | Chaves no `.env` |
|---|---|---|---|
| **7pace** | `Authorization: Bearer` | `POST {base}/api/rest/workLogs?api-version=3.2` (vincula a work item) | `SEVENPACE_API_TOKEN`, `SEVENPACE_BASE_URL` |
| **Clockify** | `X-Api-Key` | `POST https://api.clockify.me/api/v1/workspaces/{wsId}/time-entries` | `CLOCKIFY_API_TOKEN`, `CLOCKIFY_WORKSPACE_ID`, `CLOCKIFY_PROJECT_ID` |
| **Toggl Track** | Basic (`{token}:api_token`) | `POST https://api.track.toggl.com/api/v9/workspaces/{wsId}/time_entries` | `TOGGL_API_TOKEN`, `TOGGL_WORKSPACE_ID`, `TOGGL_PROJECT_ID` |
| **Harvest** | `Authorization: Bearer` + `Harvest-Account-Id` | `POST https://api.harvestapp.com/v2/time_entries` | `HARVEST_API_TOKEN`, `HARVEST_ACCOUNT_ID`, `HARVEST_PROJECT_ID`, `HARVEST_TASK_ID` |

- O kit já inclui 7pace (`scripts/sync-7pace.sh`) e Clockify (`.claude/integrations/timetracking/`) como referência. Use-os como molde para Toggl/Harvest (mesma estrutura: parse de args → monta JSON → `curl` → trata HTTP code).
- Atualize `processes/timesync.md` com os exemplos da ferramenta escolhida e a `ai-tools-matrix.md` se houver tool-call de MCP associado.
- Fuso horário: os scripts de referência usam `scripts/time-entry-interval.py` para exigir timestamps ISO 8601 com fuso explícito (`Z` ou offset `±HH:MM`), calcular a duração em UTC e normalizar os envios para UTC (`Z`), sem conversões fixas nem dependência do timezone da máquina.

## Referência de placeholders do kit

`<AZURE_ORG>` · `<AZURE_PROJECT>` · `<AREA_PATH>` · `<ORG>` · `<PROJECT_NAME>` · `<PROJECT_KEY>` · `<PROJECT_ROOT>` · `<APP_DIR>` · `<DAILY_WI>` · `<TEST_WI>` · `<SEVENPACE_ORG>` · `<7PACE_ACTIVITY_ID_*>` · `<CLOCKIFY_WORKSPACE_ID>` · `<CLOCKIFY_PROJECT_ID>` · `<CLOCKIFY_PROJECT_NAME>` · `<SONARQUBE_URL>` · `<TEST_CMD>` · `<LINT_CMD>` · `<TYPECHECK_CMD>` · `<BUILD_CMD>` · `<E2E_CMD>` · `<DEV_CMD>` · `<DEV_URL>` · `<src>` · `<e2e-dir>`.

Alguns exemplos usam também marcadores locais, explicados no próprio texto (ex.: `<SEU_SITE>`, `<US_ID>`, `<nome>`, `<SPACE>`, `<COLLECTION>` e `<PAGE>` em `docs-target.md`, `<OTHER_PROJECT>` em `templates/project-reference.template.md`).
