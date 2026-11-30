# Exemplo de convenções de itens de trabalho

> **Exemplo, não padrão do kit.** Este arquivo mostra um conjunto completo de convenções que um time pode adotar no board. O kit não aplica nenhuma delas por conta própria. Copie para o campo **Convenções de itens** da seção **Board e Fluxo de Trabalho** de `.claude/PROJECT_REFERENCE.md` só o que o time adotar, e ajuste nomes, limites e estados ao board real.
>
> O [`create-work-item`](../processes/create-work-item.md) e o [processo de work items](../docs/processo-work-items.md) leem as convenções registradas. Sem registro, eles usam um padrão mínimo e perguntam ao time.

---

## 1. Títulos

### User Story

User Stories representam **ações que entregam valor**. O título é a forma **nominal/substantivada** da ação. Mnemônico: pergunte "que ação eu vou fazer?" e substantive a resposta, sem verbo no infinitivo e sem o meio (tela/serviço).

| Pergunta                 | Resposta (verbo)           | Título da US (substantivo)        |
| ------------------------ | -------------------------- | --------------------------------- |
| "que ação eu vou fazer?" | "Vou visualizar histórico" | `Visualização de Histórico`       |
| "que ação eu vou fazer?" | "Vou enviar o relatório"   | `Envio de Relatório Mensal`       |
| "que ação eu vou fazer?" | "Vou cancelar o pedido"    | `Cancelamento de Pedido`          |
| "que ação eu vou fazer?" | "Vou buscar pedido"        | `Busca de Pedido`                 |
| "que ação eu vou fazer?" | "Vou notificar por SMS"    | `Notificação por SMS`             |

| Correto                  | Errado                            | Razão                                       |
| ------------------------ | --------------------------------- | ------------------------------------------- |
| `Busca de Pedido`        | `Buscar Pedido`                   | Não usar verbo no infinitivo no título      |
| `Busca de Pedido`        | `Tela de Busca de Pedido`         | Foco no objetivo (ação), não no meio (tela) |
| `Notificação por SMS`    | `Implementar Notificação por SMS` | Implementação é Task; US é o valor entregue |
| `Cancelamento de Pedido` | `Cancelar Pedido`                 | Sempre forma nominal/substantivada          |

Limite: **até 70 caracteres**. Se ultrapassar, decompor em mais de uma estória.

### Task

**Verbos no infinitivo**, descrevendo a ação. Exemplos:

- `Criar serviço xpto`;
- `Criar endpoint xyz`;
- `Prototipar/Implementar Tela xyz`;
- `Criar modelo DER`;
- `Realizar testes unitários`;
- `Criar/Abrir Pull Request`;
- `Gerar Evidências`;
- `Preparar GMUD` (registro de gestão de mudança, quando o time usa esse processo);
- `Publicar Estória`.

### Bug

Título descritivo do problema observado, com a camada afetada entre colchetes. Exemplo: `[APP][API] Falha ao gerar relatório de pedidos`.

---

## 2. Tarefas padrão

| Task                           | Quando usar                            |
| ------------------------------ | -------------------------------------- |
| `Analisar problema`            | **Apenas em Bugs**, como primeira Task |
| `Gerar evidência da estória`   | Última Task de toda User Story         |
| `Gerar evidências de correção` | Última Task de todo Bug                |

"Analisar problema" não se aplica a User Stories: elas começam direto pela primeira ação concreta de implementação.

Tarefas intermediárias: ações concretas no infinitivo, em quantidade proporcional à complexidade (típico: 6 a 14). Para bugs, por exemplo: revisar código, corrigir, testar, preparar GMUD e fazer o deploy.

---

## 3. Formatação de listas

Sempre que devolver instruções em lista:

- A introdução da lista deve começar com `:`;
- Itens da lista devem terminar com `;`, exceto o último;
- O último item da lista deve terminar com `.`.

---

## 4. Protótipo e entrega de produção

Quando o desenvolvimento envolve protótipo:

- **Implementação inicial:** registrada numa User Story de **prototipação**, mesmo se cobrir grande parte do escopo;
- **Polimento / produção:** depois do follow-up, o que deixa de ser protótipo vira uma **nova User Story**, que representa a entrega para produção;
- A User Story de prototipação fica `Resolved` quando o protótipo está pronto. A US de produção é criada na sequência para cobrir o polimento final.

Exemplo aplicado: `Prototipação de telas de Cadastro de pedidos` (US #1234) cobriu a implementação inicial; o polimento da tela de cadastro virou a US `Cadastro de Pedidos`.

Esse padrão evita misturar exploração visual e entrega de produção numa única estória.

---

## 5. Componentes compartilhados

Componentes shared (ex.: tabela paginada, header genérico) têm como pai uma **Feature de melhorias** (ex.: a Feature `Melhorias`), e não a Feature em curso, porque entregam valor ao projeto de modo geral. Confirmar com o time antes de mover.

---

## 6. Corpo do PR

Exemplo de corpo de PR de um time que usa Azure DevOps como board:

```markdown
### Contain
- [x] Bugfix
- [x] Tests
### Details
* Fix [descrição da correção]
* Add [testes adicionados]
### Task
Task [título](https://<AZURE_ORG>.visualstudio.com/<AZURE_PROJECT>/_workitems/edit/[ID])
## Post-Mortem
[resumo da causa raiz e correção]
```

---

## 7. Como registrar na referência do projeto

Copie as regras por extenso para a referência do projeto, sem apontar para as seções deste arquivo. Assim, uma versão nova do kit que mude o exemplo não muda a regra do time. Para adotar o corpo de PR da seção 6, copie-o para o template de PR/MR do projeto (ex.: `.github/pull_request_template.md`, no GitHub) e registre só o caminho.

Exemplo de preenchimento da seção **Board e Fluxo de Trabalho**:

```markdown
- **Convenções de itens:** títulos de User Story na forma nominal, sem verbo no infinitivo e com até 70 caracteres; títulos de Task com verbo no infinitivo; títulos de Bug com a camada afetada entre colchetes. Todo Bug começa pela Task `Analisar problema` e termina com `Gerar evidências de correção`; toda User Story termina com `Gerar evidência da estória`. Nas listas, a introdução termina com `:`, os itens com `;` e o último item com `.`. Protótipo e produção ficam em User Stories separadas: a de prototipação vai para `Resolved` quando o protótipo fica pronto, e a de produção cobre o polimento. Componentes compartilhados têm como pai a Feature `Melhorias`.
- **Link do item em PR/MR:** seção `### Task` com a URL do work item no Azure DevOps.
- **Template de PR/MR:** `.github/pull_request_template.md`
```
