# Aprendizados — Desenvolvimento Assistido por IA "Agressivo"

> Lições para desenvolvimento assistido por IA no fluxo brainstorm → spec → design → plano → subagent-driven development. Cada seção descreve um problema comum nesse tipo de trabalho e a recomendação para evitá-lo. Os números entre colchetes mapeiam para os **Princípios** em [`../processes/start-workflow.md`](../processes/start-workflow.md).

---

## 1. Edições manuais em documentos gerados pela IA causam retrabalho [P1]

Quando você edita à mão um documento que a IA produziu (spec, design, plano), o orquestrador ainda tem a versão anterior no contexto e interpreta sua mudança intencional como erro de um subagente, que ele então "reverte". Isso pode levar o orquestrador a renomear campos de volta, a recolocar seções removidas de propósito e a desfazer simplificações de URL.

**Recomendação:** peça ao orquestrador que faça a edição (assim ele atualiza sua representação interna e propaga para código, testes, plano, mock). Se a edição manual for inevitável, avise explicitamente o que mudou e por quê antes de prosseguir.

## 2. Higienize o codebase antes da implementação assistida [P2]

Código morto e artefatos não utilizados poluem discovery, design e implementação: a IA trata tudo que encontra como potencialmente relevante e propaga o ruído para documentos, planos e código. Um componente sem uso pode entrar no escopo, ser implementado e depois removido, o que é puro desperdício. Remova código morto **antes** de começar.

## 3. Subagente de review em paralelo e testes concorrentes brigam entre si [P3]

Despachar um reviewer em background enquanto o orquestrador edita os **mesmos** arquivos faz o reviewer reverter mudanças legítimas (trabalhou sobre a versão antiga). E muitos test runners (ex. Vitest) **não suportam instâncias concorrentes** no mesmo projeto — execuções simultâneas falham por timeout.

**Recomendação:** ou **sequencial** (termine, commite, depois revise), ou **paralelo com isolamento** — o prompt do reviewer lista os arquivos em edição e instrui a NÃO tocá-los e a NÃO rodar testes se outro agente puder estar rodando.

## 4. Code review por subagente dedicado é indispensável [P4]

O review feito pelo próprio orquestrador tende a ser superficial: ele lê poucos arquivos e declara "ok". Um subagente dedicado de review lê todos os arquivos, cruza com spec e design e encontra problemas que o orquestrador deixa passar.

**Recomendação:** review obrigatório por subagente dedicado **após cada fase**. O **mesmo** subagente deve corrigir o que não exige decisão do usuário (evita um round-trip). Só escale ao usuário o que depende de decisão (ambiguidade de spec, escolha de design/nome).

## 5. Após 2-3 tentativas falhas num ajuste visual, delegue [P5]

Um ajuste de CSS ou de foco pode passar por várias tentativas manuais sem sucesso. Um subagente com **validação visual via Playwright MCP** (navegar, focar, screenshot, inspecionar computed styles) vê o efeito de cada mudança e consegue chegar à causa raiz.

**Recomendação:** ao falhar 2-3 vezes num ajuste visual: pare de iterar, delegue a um subagente com Playwright MCP, exija validação por screenshot e **inclua o histórico de tentativas falhas** no prompt (para não repetir as mesmas abordagens).

## 6. Porte do fluxo conforme o tamanho da demanda [P6, P7]

Delegar produção de documentos/código a subagentes mantém o orquestrador ágil e permite paralelismo — mas custa **mais tokens** (cada subagente re-lê documentos de referência).

- **Trabalho grande (>50 arquivos):** subagentes compensam (contexto fresco, paralelismo).
- **Trabalho pequeno (<20 arquivos):** execução **inline** (Fluxo Express) economiza tokens e cerimônia.
- **Agrupe** tasks relacionadas num subagente grande em vez de muitos pequenos.
- **Cole o texto da task no prompt** do subagente em vez de mandá-lo abrir um plano gigante — ele lê o arquivo inteiro e desperdiça contexto.

## 7. Fases paralelas com dependências cruzadas precisam de integração explícita [P8]

Worktrees paralelas são cópias isoladas: TODOs de uma fase não se resolvem na outra. Por exemplo, botões ficam sem ação porque os diálogos existem, mas ninguém os ligou.

**Recomendação:** sempre planeje um **passo de integração** quando duas fases paralelas têm dependências cruzadas — ou execute a dependente em sequência. No plano, marque o que é "integração" vs. "implementação pura".

## 8. Dados mock devem passar nas regras de negócio [P9]

Dados de mock gerados arbitrariamente (ex.: CPFs com dígito verificador inválido) são rejeitados pelos validadores do projeto, tornando o fluxo intestável. Isso acontece quando o plano traz dados inválidos e o subagente os copia fielmente, sem que nenhum review cruze mock × validators.

**Recomendação:** dados de mock/fixtures devem ser válidos segundo as regras implementadas (CPF, CNPJ, email, telefone…). Cruze isso no code review.

## 9. Lint e typecheck antes da suíte de testes [P10]

Descobrir um erro de tipo rodando a suíte completa costuma levar bem mais tempo do que rodar `lint` + `typecheck`, que pegam o mesmo erro. **Ordem:** lint → typecheck → testes. Economiza ciclos longos de feedback e tokens quando um subagente itera.

## 10. Use o modelo mais capaz onde a decisão importa [P11]

Usar o modelo mais capaz na **orquestração, design e review** tende a dar implementações mais fiéis e menos retrabalho. Tasks mecânicas bem especificadas (entities, DTOs, mappers) podem usar modelos mais rápidos.

## 11. Diário de implementação incremental, não retroativo [P12]

Manter um `diario-implementacao.md` atualizado **a cada fase** documenta decisões que não cabem no código, registra métricas e captura lições no momento (antes do contexto se perder). Reconstruir tudo no fim é trabalhoso e impreciso. O orquestrador tende a pular a documentação — lembre proativamente.

## 12. Sincronize o tracker proativamente, não retroativamente [P13]

Popular o board (Azure DevOps / Jira / etc.) retroativamente a partir de commits e do diário é trabalhoso e gera estimativas imprecisas. O ideal é alimentar o tracker **durante** a implementação:

1. No discovery, pergunte o **ID do épico/feature** que será o parent dos work items.
2. Ao criar o plano, crie o **work item** de cada fase (filho do épico) e registre o ID no plano/diário.
3. Ao concluir cada fase (após review), atualize o work item: tasks, critérios aceitos, timetracking e, quando a [política de automação](../templates/project-reference.template.md#política-de-automação) deixa a mudança de estado com o agente, o estado.
4. Inclua o ID do tracker (ex.: `#1234`) junto à fase nos `.md` para rastreabilidade bidirecional documento ↔ tracker.

## 13. Testes E2E: Page Object Model + `data-testid`

E2E com seletores CSS diretos e lógica inline envelhece mal. Padrão recomendado: **Page Object Model** (classes que encapsulam seletores e ações por página) + **`data-testid`** como seletor principal (em vez de classes CSS). Ver [`e2e.md`](e2e.md).
