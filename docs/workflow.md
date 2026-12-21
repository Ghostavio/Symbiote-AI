# Workflow de Implementação com AI

> Processo de desenvolvimento assistido por AI utilizado para implementar features no projeto com workflow Superpowers (multi-plataforma: Claude Code, Antigravity, Cursor, Codex, Copilot CLI, Gemini CLI, OpenCode) + subagent-driven-development.
> Este documento serve como referência para todas as novas implementações que adotem o mesmo padrão.

---

## 1. Visão Geral

```
Discovery → Brainstorm → Design → Plano → [Implementação → Code Review → Testes → Documentação] × N fases → Polimento → Relatório Final
```

O agente principal (orquestrador) coordena o trabalho, delegando implementação e reviews para subagentes dedicados. O orquestrador nunca implementa diretamente código extenso — sua função é planejar, despachar, revisar e documentar.

---

## 2. Esforço e seleção de modelo

Siga a [estratégia de esforço do workflow](../processes/start-workflow.md#passo-15--esforço-e-seleção-de-modelo). A preferência mais específica do usuário ou do projeto define o nível inicial. Use `medium` quando não houver preferência registrada e sugira um ajuste só quando o risco ou a complexidade justificar.

---

## 3. Etapas do Processo

### 3.1 Discovery (orquestrador)

Antes de qualquer produção de documentos, o orquestrador faz uma varredura do codebase:

1. Explorar arquitetura, padrões e convenções existentes (ver `docs/discovery.md`, modelo a preencher pelo projeto, como referência viva do codebase)
2. Produzir `docs/discovery.md` específico da feature contendo:
   - Lista de arquivos essenciais com caminhos completos
   - Trechos relevantes extraídos (ex.: pontos de entrada, rotas, serviços e um módulo de referência)
   - Padrões e convenções que devem ser seguidos
3. Este documento é passado como referência para todos os subagentes subsequentes

### 3.2 Brainstorm (orquestrador + usuário)

Perguntas de clarificação uma a uma, propostas de abordagem com trade-offs, decisões documentadas em `docs/brainstorm/brainstorm-decisoes.md`.

### 3.3 Design Técnico (subagente)

Documento detalhado delegado a um subagente que lê spec + discovery + brainstorm. Cobre o que se aplica ao projeto: estrutura de arquivos, modelos e contratos, camadas da arquitetura, pontos de entrada (rotas, telas, endpoints ou comandos), dados de exemplo e testes.

### 3.4 Plano de Implementação (subagente)

Tasks granulares organizadas em fases com dependências explícitas e notas de paralelismo. Cada task lista arquivos exatos, código completo, comandos de teste e mensagem de commit. A lista de arquivos usa o campo **Arquivos a criar/editar** do [modelo de story](../templates/story.template.md), que a checagem de escopo do `phase-code-review` lê. Quando o usuário aprova um plano que lista os commits, a aprovação conta como a confirmação que a [política de automação](../templates/project-reference.template.md#política-de-automação) pede para eles.

### 3.5 Implementação (subagentes em paralelo)

Ver seção 4 abaixo.

### 3.6 Polimento (iterativo, orquestrador + subagentes)

Ajustes visuais e de UX feitos iterativamente com feedback do usuário. Usar **Playwright MCP** para validação visual antes de commitar ajustes CSS.

> Se o time separa o protótipo da entrega de produção em itens diferentes, registre o polimento conforme a convenção da referência do projeto.

---

## 4. Implementação com Subagentes

### 4.1 Paralelismo com Worktrees

Para tasks independentes, despachar sub-agentes em paralelo com isolamento via git worktrees. Exemplo no Claude Code:

```
Agent({
  description: "FASE 1: Camada de domínio",
  model: "opus",
  isolation: "worktree",
  prompt: "..."
})
```

Em outras ferramentas, usar o mecanismo equivalente (subagentes do Cursor, do Codex e do Antigravity) e criar manualmente o worktree (`git worktree add`) se a ferramenta não fizer isolamento automático.

- Cada worktree é uma cópia isolada do repositório
- Sem conflitos de git entre sub-agentes
- Após conclusão, traga os commits para o ramo da feature (ex.: com cherry-pick), conforme a linha de commit da política de automação. Levar o trabalho ao ramo principal é mesclar e segue a linha de mesclar, que no padrão do kit fica com o usuário

**Regras:**

- Worktrees paralelas devem ter escopos **estritamente disjuntos** (sem arquivos em comum)
- Se houver dependências cruzadas, planejar um **passo de integração** depois de trazer as fases para o ramo da feature
- Nunca despachar múltiplas instâncias concorrentes do runner de testes (`<TEST_CMD>`) no mesmo workspace quando compartilharem cache, portas ou arquivos

### 4.2 Prompt do Subagente Implementador

Cada subagente recebe:

1. **Task completa:** texto colado no prompt (não path para ler)
2. **Contexto:** quais arquivos já existem, dependências disponíveis
3. **Referências:** paths para `docs/discovery.md`, design técnico, `.claude/PROJECT_REFERENCE.md` e adaptadores ativos em `adapters/`
4. **Regras:** convenções da stack documentadas em `.claude/PROJECT_REFERENCE.md` (e adaptadores acoplados), idioma do projeto (padrão pt-BR) e a política de atribuição de autoria em commits. Essa política vem do campo **Commits** da referência do projeto, que prevalece sobre o `AGENTS.md` quando os dois divergem. Sem o campo preenchido, siga o `AGENTS.md`
5. **Commit:** mensagem no idioma configurado para o projeto (português brasileiro `pt-BR` por padrão na ausência de escolha). O subagente só commita quando a política de automação permite e a confirmação já foi dada, por exemplo pelo plano aprovado

Se a medição estiver ativada, inclua a [solicitação de consumo](#74-registro-de-tokens) no prompt de implementação.

### 4.3 Agrupamento de Tasks

Agrupar tasks relacionadas em um único subagente ao invés de muitos pequenos:

- Reduz re-leitura de contexto (documentos de referência lidos uma vez)
- Ex.: uma fase inteira num único subagente costuma gastar menos contexto do que a mesma fase dividida em vários subagentes pequenos

### 4.4 Timetracking Automático via Diário

O orquestrador deve registrar **start time** e **end time** de cada fase diretamente no diário de implementação, usando timestamps reais para gerar timetracking preciso.

**Antes de despachar o subagente:**

1. Registrar a data e hora atual no diário como **start time** da fase:
   ```markdown
   ## FASE X: [nome]
   **Start:** 2026-01-14T14:00:00-03:00
   ```

**Após entrega + code review:**

2. Consultar o timestamp ISO 8601 do último commit do subagente via `git log -1 --format=%aI` para obter o **end time** real
3. Atualizar o diário com o end time e a duração calculada:
   ```markdown
   ## FASE X: [nome]
   **Start:** 2026-01-14T14:00:00-03:00
   **End:** 2026-01-14T16:00:00-03:00 (via git log)
   **Duração:** 2h 00min
   ```

**Por que:** Reconstruir timetracking retroativamente a partir de commits é trabalhoso e impreciso. Registrar start/end no momento da execução elimina esse problema e alimenta o registro de horas e o board configurados no projeto.

**Para fases paralelas:** Registrar start de todas as fases antes de despachar, e end de cada uma conforme concluem.

---

## 5. Code Review

### 5.1 O que o reviewer faz

Ao concluir uma fase de implementação, use [`phase-code-review`](../processes/phase-code-review.md) para comparar a entrega com os requisitos e verificar o diff com os comandos do projeto. Ajuste a profundidade ao risco e use revisão independente para mudanças de alto impacto quando disponível e autorizada.

Pedidos de avaliação recebem achados e evidências. Durante uma implementação, aplique as correções dentro do escopo autorizado. Inclua correções em commit quando a entrega já prevê commit e a política de automação permite.

### 5.2 Como invocar

```
Invoke a skill phase-code-review após completar [FASE X].
```

Use o roteiro da skill na sessão atual ou envie-o a um reviewer autorizado.

### 5.3 Após o review

1. Ler o relatório do reviewer
2. Resolver issues escalados (que precisam de decisão do usuário)
3. **Registrar end time** — consultar `git log -1 --format=%aI` para obter ISO 8601 com offset do último commit e atualizar o diário com end time + duração (ver seção 4.4)
4. **Atualizar o diário de implementação** (`docs/diario-implementacao.md`) com resultados do review e, se habilitado, com o [registro de tokens da fase](#74-registro-de-tokens)
5. **Sincronizar Board** (ver seção 5.4)
6. **Registrar horas** nos provedores configurados, quando houver (ver seção 5.5)
7. Prosseguir para a próxima fase

### 5.4 Sincronizar o board do projeto

Após a revisão e a atualização do diário, consulte o fluxo registrado na referência do projeto e sincronize pelo conector do board.

Use o campo **Item no board** da especificação, quando preenchido. Para specs anteriores com **Azure DevOps Feature ID**, use esse ID como referência de um item do Azure DevOps e confirme que ele corresponde ao board configurado. Quando o spec indicar vínculo adiado ou ausência de vínculo, siga pelo diário até o usuário optar por vincular o trabalho.

1. Atualize o item vinculado ou, quando necessário, crie um item pelo procedimento [create-work-item](../processes/create-work-item.md). Use os tipos e vínculos adotados pelo time.
2. Registre as ações como tarefas quando o fluxo do time pedir e vincule o PR ou MR quando houver.
3. Aplique a transição do evento ocorrido apenas quando ela estiver configurada para o agente e a política de automação deixar a mudança de estado com ele. Para transições manuais ou automáticas, registre a situação no diário.
4. Anote o ID ou URL do item no documento da fase.

Se o vínculo estiver indefinido e houver um board configurado, confirme se o time quer criar ou vincular um item. Para registrar horas, siga a configuração do provedor escolhido.

### 5.5 Registrar horas

Após atualizar o diário e o board, registre as horas pelo [`timesync`](../processes/timesync.md), nos provedores declarados na referência do projeto. Os timestamps vêm do diário (seção 4.4: start time registrado antes de despachar, end time via `git log`). O `timesync` traz o comando de cada provedor, o link para o setup das credenciais e as regras de jornada, rituais e tipos de atividade configuradas no projeto. Antes do envio real, siga a linha de registrar horas da política de automação: no padrão do kit, mostre o resultado do `--dry-run` e confirme com o usuário. Sem provedor de horas, o registro fica só no diário.

Exemplo de lançamento de uma fase:

| Campo | Valor |
| --- | --- |
| Descrição | `FASE X: [nome da fase]` |
| Início | start time ISO 8601 do diário |
| Fim | end time ISO 8601 do `git log` |
| Item vinculado | ID do item no board, quando o provedor vincula horas a itens |
| Tipo de atividade | um dos tipos registrados na referência do projeto |

**Se o provedor exige um item vinculado e ele ainda não existe** (ex.: a seção 5.4 foi pulada), perguntar ao usuário:
- (a) Criar o item agora pelo [create-work-item](../processes/create-work-item.md)
- (b) Informar o ID de um item já criado manualmente
- (c) Pular: registrar apenas no diário de implementação, sem enviar ao provedor

### 5.6 Regras da revisão

- **Revise cada fase com profundidade proporcional ao risco.**
- **Siga a política de automação** da referência do projeto para commit, push, PR ou MR, merge, deploy, apagar, mudar o estado de itens no board e registrar horas.
- **Nunca despachar reviewer em background** enquanto faz alterações nos mesmos arquivos — o reviewer pode reverter seu trabalho
- **Nunca rodar testes concorrentemente** com outro agente — causa timeouts e falhas espúrias
- **Aplique correções somente no escopo autorizado.**
- **Se o reviewer encontra algo que precisa de decisão** → escala ao orquestrador → orquestrador pergunta ao usuário
- **Priorize verificações rápidas do projeto** quando ajudarem a antecipar falhas.

---

## 6. Testes

### 6.1 Testes Unitários

- Use o framework e as convenções configuradas em `.claude/PROJECT_REFERENCE.md` (e no adaptador de stack em `adapters/`, quando acoplado — ex.: `adapters/stacks/angular/` para Angular/Vitest)
- Priorize `<LINT_CMD>` e `<TYPECHECK_CMD>` ANTES de rodar `<TEST_CMD>` para feedback mais rápido
- Evite rodar múltiplas instâncias concorrentes do runner no mesmo workspace

### 6.2 Testes E2E (quando aplicável)

Seguir o documento **`docs/e2e.md`** para convenções detalhadas:

- Padrão **Page Object Model** (POM)
- Seletores via **`data-testid`** (nunca classes CSS)
- Fixture de autenticação em todos os testes
- Validação visual via **Playwright MCP** para ajustes de CSS

---

## 7. Documentação Contínua

### 7.1 Diário de Implementação (`docs/diario-implementacao.md`)

Atualizar **imediatamente** após cada fase com:

- Decisões tomadas e justificativas
- Descobertas sobre o codebase
- Bugs encontrados e como foram resolvidos
- Métricas (arquivos, testes, tempo e, quando habilitado, [tokens](#74-registro-de-tokens))
- Lições aprendidas

### 7.2 Aprendizados (`docs/aprendizados.md`)

Quando algo inesperado acontece (bug, conflito, padrão novo), documentar como aprendizado com:

- **Problema** — o que aconteceu
- **Causa raiz** — por que
- **Solução** — como foi resolvido
- **Recomendação** — como evitar no futuro

### 7.3 Relatório Final (`docs/relatorio-implementacao-*.md`)

Ao final da implementação, consolidar:

- Implementado vs. Especificado (tabela completa)
- Decisões técnicas com justificativas
- Dificuldades e soluções
- Métricas finais, incluindo o [total de tokens da tarefa](#74-registro-de-tokens) quando habilitado
- Framework de follow-up (pendentes, bugs, melhorias, dívida técnica, checklist pré-produção)

---

### 7.4 Registro de tokens

A medição é opcional e independente do registro de horas. Ative **Registro de tokens por tarefa** na referência do projeto ou peça a medição só para a tarefa atual. Sem essa escolha, siga com o diário e o relatório habituais. Use a fonte declarada no projeto ou o [guia de fontes por ferramenta](../ai-tools-matrix.md#fontes-de-consumo-de-tokens).

**O que contar.** Use tokens processados como unidade: entrada, incluindo leituras e gravações de cache, mais saída, incluindo raciocínio quando fornecido separadamente. Some cada categoria uma vez, respeitando o que já está embutido no total da fonte. Registre a composição na coluna **Fonte**. Totais com composição diferente ou desconhecida ficam separados por ferramenta e métrica. Percentual de cota, valor em dinheiro e ocupação instantânea da janela de contexto não medem consumo acumulado. Um detalhamento cumulativo de entrada e saída pode servir se a fonte confirmar a composição e o escopo.

**Solicitação de consumo.** Em toda delegação, incluindo spec, design, plano, implementação, revisão, polimento e relatório, se a medição estiver ativada, peça no prompt os tokens atribuíveis à execução, a ferramenta, a fonte, a composição e a cobertura. Sem um valor verificável, o subagente responde `não medido`. O orquestrador confere se o contador principal já inclui essa execução.

1. **Delimite a tarefa antes do primeiro trabalho.** Registre etapas iniciais como spec, discovery, brainstorm, design e plano conforme ocorrerem, individualmente ou em um bloco com cobertura explícita. Use os nomes `FASE X: [nome]` do diário para as fases de implementação, com revisão e testes dentro da mesma fase. Se fizer polimento como parte da tarefa, registre-o também. Em fluxos sem fases planejadas, use as etapas reais do fluxo ou uma única linha para a tarefa inteira. Para Express sem diário, use o resumo da entrega.
2. **Meça cada intervalo atribuível.** Capture o valor inicial e o final do mesmo contador acumulado e use a diferença. Comece em zero apenas quando a fonte confirmar o início do contador ou fornecer um total exclusivo da execução. Ao retomar, derivar ou trocar de sessão, confira a base antes de subtrair e anote as duas leituras na coluna **Fonte**. Se o acumulado diminuir, trate o intervalo como `não medido`. Se habilitar depois do início, recupere os valores atribuíveis ou marque o trecho anterior como `não medido`. A pessoa pode fornecer os números se a interface só os exibir a ela. Inclua contribuições de subagentes e reexecuções, sem somar de novo o que o contador principal já inclui. Se fases da mesma tarefa em paralelo compartilham um contador indivisível, registre o intervalo conjunto uma vez e liste as fases cobertas. Se o contador misturar tarefas sem separação verificável, marque `não medido`.
3. **Feche cada linha no diário** com tarefa (ID, link ou título), etapa ou fase, ferramenta, fonte, tempo e tokens. Use `não medido` quando faltar um número confiável. Quando parte do intervalo for mensurável, use `não medido (subtotal conhecido: N)` na própria linha e diga na fonte o que ficou fora. Preserve zero quando a fonte o reportar como valor medido. Não estime.
4. **Consolide no relatório final** ou, quando o fluxo não gerar relatório, no resumo da entrega. Some valores compatíveis e sem sobreposição, usando o mesmo identificador ao retomar a tarefa. Se uma linha estiver parcial, uma etapa executada estiver ausente ou a composição não permitir uma soma, marque o total como `não medido` e indique o subtotal compatível ou os totais separados disponíveis.

| Tarefa | Etapa ou fase | Ferramenta | Fonte | Tempo | Tokens |
| --- | --- | --- | --- | --- | --- |
| ABC-12 | Spec e plano | Codex | Thread dedicada, entrada com cache + saída com raciocínio, 0 → 800 | 15 min | 800 |
| ABC-12 | FASE 1: implementação e revisão | Codex | Mesmo contador, 800 → 2.000. Revisão delegada em outra sessão sem medição | 25 min | não medido (subtotal conhecido: 1.200) |

Nesse exemplo, o relatório final registra **Total de tokens: não medido (subtotal conhecido: 2.000)**.

Grave as contagens e a identificação da fonte no destino de documentação do projeto, sem transcrições ou logs brutos. Os tokens ficam no diário e no relatório final, ou no resumo da entrega, e o `timesync` segue registrando tempo.

---

## 8. Edições em Documentos

**Sempre solicitar que o agente orquestrador realize as edições** ao invés de editar manualmente. Se a edição manual for inevitável, informar explicitamente o orquestrador sobre o que foi alterado e por quê.

Motivo: o orquestrador mantém uma representação interna dos documentos. Edições manuais não percebidas levam a "correções" que revertem mudanças legítimas.

---

## 9. Gestão de Contexto

### 9.1 Estratégia de Delegação

O orquestrador coordena, subagentes implementam. Isso:

- Evita acúmulo de contexto no agente principal
- Permite paralelismo real
- Mantém o orquestrador ágil para decisões de alto nível

### 9.2 Trade-off de Tokens

Cada subagente re-lê os documentos de referência. Para mitigar:

- Agrupar tasks em subagentes grandes (menos re-leitura)
- Colar texto relevante no prompt ao invés de mandar ler o plano inteiro
- O `discovery.md` é essencial — evita que cada subagente re-explore o codebase

### 9.3 Quando Trocar de Sessão

Trocar de sessão quando o contexto atingir ~80% de uso:

- O log da sessão é salvo automaticamente em `~/.claude/projects/`
- Os documentos de referência contêm todo o contexto necessário para retomar
- Nova sessão começa com prompt apontando para os documentos relevantes

---

## 10. Ferramentas

| Ferramenta                  | Uso                                                                                                         |
| --------------------------- | ----------------------------------------------------------------------------------------------------------- |
| **Testes unitários**        | Runner configurado na stack (`<TEST_CMD>`)                                                                  |
| **Testes E2E**              | Ex.: Playwright (`<E2E_CMD>`), quando aplicável                                                             |
| **Playwright MCP**          | Validação visual (screenshots, computed styles) para interfaces web                                         |
| **Análise estática local**  | Linter / analisador da stack (`<LINT_CMD>`, ex.: ESLint com `eslint-plugin-sonarjs` em JS/TS)               |
| **Typecheck / Build check** | Checagem estática de tipos ou compilação (`<TYPECHECK_CMD>`)                                                |
| **SonarQube MCP (opcional)**| Análise complementar via `mcp__sonarqube__analyze_code_snippet` (requer Docker) quando o projeto já usa     |
| **Mock server local**       | Dados mockados para desenvolvimento local (`<DEV_CMD>`), quando aplicável                                   |
| **Tracker / Board**         | Consulta, criação, vínculo, roadmap e status de itens (ex.: Azure DevOps `setup-azure-mcp`, Jira `setup-jira`, Linear `setup-linear` ou GitHub Projects/Issues `setup-github-projects`) |
| **Registro de horas**       | `timesync`, com os provedores declarados no projeto (7pace, Clockify ou outro adaptador), quando houver     |

---

## 11. Checklist por Fase

Antes de prosseguir para a próxima fase, verificar:

- [ ] Subagente implementador concluiu e, quando a política de automação permite, commitou
- [ ] Revisão proporcional executada, com as verificações aplicáveis da stack e registro dos achados e das correções autorizadas
- [ ] Issues que precisam de decisão do usuário resolvidos
- [ ] Diário de implementação atualizado (com start time, end time, duração e, quando habilitado, [tokens](#74-registro-de-tokens))
- [ ] Board sincronizado conforme o fluxo do time, quando aplicável
- [ ] Horas registradas nos provedores configurados (`timesync`), quando o projeto registrar horas
- [ ] Testes unitários passando (todos, não só os novos)
- [ ] Testes E2E passando (quando aplicável)
- [ ] Push para o remoto, conforme a política de automação (no padrão do kit, com a confirmação do usuário)

---

## 12. Referências Cruzadas

- **Processo de criação de work items:** `docs/processo-work-items.md` + skill `processes/create-work-item.md`
- **Discovery do codebase:** `docs/discovery.md` + `templates/project-reference.template.md`
- **Convenções de testes E2E:** `docs/e2e.md`
- **Skills disponíveis:** `processes/` (start-workflow, create-work-item, phase-code-review, setup-*, timesync, spec-builder)
