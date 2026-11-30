# Processo de Work Items

> Referência para criação e organização de itens de trabalho no board configurado no projeto. Humanos e agentes seguem as mesmas convenções (ver [create-work-item](../processes/create-work-item.md)).

---

## 1. Hierarquia

Use a estrutura abaixo como referência. Mapeie os níveis para os tipos e vínculos adotados no board do time. Quando a ferramenta não oferecer uma hierarquia equivalente, use os vínculos disponíveis ou referencie o item pai na descrição, conforme a convenção do projeto. Peça confirmação se o mapeamento estiver indefinido.

```
Feature              ← Ticket de alto nível, define o escopo geral
 └─ User Story       ← Casos de uso da Feature (entrega valor ao negócio)
     └─ Task         ← Esforço técnico granular para entregar a User Story
```

---

## 2. Ticket de Feature (Ponto de Partida)

Contextualização macro do problema, incluindo:

- Quem está sendo afetado
- Como pretendemos solucioná-lo

Não deve entrar em detalhes técnicos sobre a implementação. **Nunca** serve como diário do que aconteceu durante a implementação — é um ponto de partida explicando o problema e a proposta de solução.

---

## 3. Tickets de User Stories

Uma User Story descreve uma entrega que gera valor ao negócio. Vincule-a ao item que representa sua Feature quando essa hierarquia fizer parte do fluxo do time. Para correções, use o tipo ou a classificação de bug adotada no board.

### 3.1 Título

Siga a convenção de títulos registrada no campo **Convenções de itens** da referência do projeto. Sem convenção, use um título curto que descreva o resultado entregue, e não a tela nem a implementação (ex.: `Cancelamento de Pedido`). O [exemplo de convenções](../templates/convencoes-work-items.exemplo.md) mostra um padrão de título por tipo de item.

### 3.2 Formato da descrição

Use o template do board ou o formato registrado nas convenções do time. Sem template, use o formato sugerido abaixo:

```
DEMANDA

Eu, como [Stakeholder],
Necessito que [Descrição da necessidade],
Para que eu [Um breve contexto].

CONTEXTO

[Contexto mais detalhado e reflexo de indicadores, quando houver].

PROTÓTIPOS/LINKS IMPORTANTES:

[Quando houver].
```

### 3.2.1 Critérios de aceite

Use o campo dedicado de critérios de aceite quando ele estiver disponível para o tipo de item no board configurado. Siga o nome e o formato definidos pelo projeto. Na ausência desse campo, registre os critérios em uma seção **Critérios de aceite** na descrição ou no local previsto pelo template do board. Registre a lista uma única vez.

Listar critérios verificáveis, um por linha, em formato de lista. Exemplo:

```
- Dado [pré-condição], quando [ação], então [resultado esperado]
- O botão "Salvar" só fica habilitado quando todos os campos obrigatórios estão preenchidos
- Mensagem de erro X aparece quando o CPF é inválido
```

Boas práticas:

- Cada critério deve ser **verificável** (testável objetivamente).
- Evitar critérios vagos ("a tela deve funcionar bem"). Preferir métricas ou comportamentos específicos.
- Quando aplicável, usar o formato Gherkin (`Dado / Quando / Então`).

### 3.3 Diretrizes de redação (descrição e critérios de aceite)

- No formato sugerido, a parte `Eu, como [Stakeholder], necessito que [...], para que [...]` precisa ser o mais resumida e sucinta possível.
- No formato sugerido, a parte `CONTEXTO` deve ter o máximo de detalhes possíveis para que o time entenda o que precisa ser feito.
- Use os comentários do item para detalhes adicionais relevantes e o diário para registrar a implementação.
- Registre ações de trabalho como tarefas ou itens vinculados, conforme a convenção do board.

### 3.4 Comportamento conversacional ao montar uma User Story

Ao auxiliar na criação de uma US (humano ou AI):

- Siga as regras de redação registradas nas convenções do time, quando houver.
- Quando algum serviço, banco de dados, tabela ou algo parecido for citado, **pedir contexto** para saber como isso se encaixa na estória e se deve ou não ser alterado.
- É possível **sugerir** valores razoáveis (ex: stakeholder), mas sempre confirmar antes se de fato será usado.
- Se faltar detalhes nas informações fornecidas, **questionar**.
- Quando questionar algo, **enumerar** para facilitar a resposta.

### 3.5 Ciclo de vida e transições de estado/coluna

Use os estados, colunas e regras de transição do board do projeto. Algumas ferramentas tratam a coluna ou o campo do board separadamente do estado do item:

- **GitHub Projects v2 + GitHub Issues:** o estado da Issue no repositório (`OPEN`/`CLOSED` e eventual status nativo da issue) é distinto do campo `Status` do cartão no Project (e de `DraftIssue`, que só existe no Project), mas os dois podem estar acoplados por **built-in workflows** do Project (*Item closed* e *Pull request merged* vêm ligados por padrão em Projects novos, movendo `Status` para `Done`, e *Auto-close issue* fecha a issue quando `Status` vai para `Done`). Confira os workflows ativos antes de fechar uma issue ou propor transição (ver [`setup-github-projects`](../processes/setup-github-projects.md)).
- **Linear:** cada time define seus estados de workflow; consulte `list_issue_statuses` antes de propor ou aplicar uma mudança de estado (ver [`setup-linear`](../processes/setup-linear.md)).

Após confirmar a abertura do pull request ou merge request, vincule-o ao item. Aplique a transição de revisão quando as condições do time forem atendidas (por exemplo, quando o PR sair de rascunho) e o fluxo e a [política de automação](../templates/project-reference.template.md#política-de-automação) atribuírem a ação ao agente. No padrão do kit, mudar o estado fica com o usuário. Se a etapa estiver indefinida, registre o vínculo e confirme o destino antes de mover. Resolução e encerramento seguem a convenção do projeto e são manuais por padrão.

---

## 4. Tasks dentro dos tickets de User Story

Aqui devem ser colocadas as atividades que serão realizadas para que a User Story chegue em produção ou entregue valor ao negócio.

### 4.1 Diretrizes

- A descrição da Task é **opcional** (quando o título for suficiente, não é necessário descrição).
- Quando houver descrição, deve ser concisa e objetiva, tentando se limitar a um ou dois parágrafos.
- Idealmente as Tasks são **antecipadas durante a criação do próprio User Story**, mas também é aceitável que novas Tasks sejam adicionadas conforme o progresso da implementação revele necessidades não previstas inicialmente.

### 4.2 Formato do título

O título descreve a ação concreta, conforme a convenção do time (ex.: verbo no infinitivo, como `Criar endpoint de cancelamento`).

### 4.3 Tasks padrão

Use as tarefas padrão definidas na convenção do time, quando houver. Sem convenção, liste as ações concretas da entrega.

---

## 5. Protótipo e entrega de produção

Se o time separa o esforço de protótipo da entrega de produção em itens diferentes, registre a regra na referência do projeto e siga-a. Isso evita misturar exploração e entrega de produção num único item.

---

## 6. Componentes Compartilhados

Quando um componente compartilhado (ex.: tabela paginada genérica, header genérico) surgir durante uma feature, siga a convenção do time para o item pai. Sem convenção, confirme com o time onde vinculá-lo antes de mover.

---

## 7. Bugs

Para bugs, use o tipo nativo de defeito do board quando disponível. Caso contrário, use o tipo genérico com a classificação ou o rótulo de bug configurado pelo time. Tarefas padrão de bug, quando houver, seguem a convenção do time.

---

## 8. Resumo do que NÃO fazer

- Classificar correção de defeito como entrega de funcionalidade → use a classificação de bug do board
- Colocar contexto técnico extenso na descrição do Feature → manter macro
- Usar User Story como diário da implementação → use o diário e registre comentários ou tarefas adicionais quando necessário
- Ignorar as convenções de título e de tarefas registradas pelo time
- Aplicar uma convenção que o time não adotou, como as do exemplo, sem confirmar

---

## 9. Referências

- [Create Work Item](../processes/create-work-item.md): procedimento para criar ou vincular itens
- [Exemplo de convenções](../templates/convencoes-work-items.exemplo.md): convenções curtas que o time pode registrar na referência do projeto
- [Workflow](workflow.md): fluxo de implementação com agentes, incluindo sincronização com o board
