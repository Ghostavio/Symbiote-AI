# Exemplo de convenções de itens de trabalho

> **Exemplo, não padrão do kit.** Este arquivo mostra convenções curtas que um time pode registrar na seção **Board e Fluxo de Trabalho** de `.claude/PROJECT_REFERENCE.md`. O kit não aplica nenhuma delas por conta própria. Copie só o que o time adotar e ajuste tipos, nomes e estados ao board real. O [`create-work-item`](../processes/create-work-item.md) e o [processo de work items](../docs/processo-work-items.md) leem as convenções registradas. Sem registro, eles usam um padrão mínimo e perguntam ao time.

## Títulos

| Tipo | Padrão | Exemplo |
| --- | --- | --- |
| Feature | o escopo, em poucas palavras | `Gerenciamento de Pedidos` |
| User Story | o resultado entregue, sem a tela nem a implementação | `Cancelamento de Pedido` |
| Task | a ação concreta, começando por um verbo | `Criar endpoint de cancelamento` |
| Bug | o problema observado | `Falha ao gerar relatório de pedidos` |

## Descrição

- **User Story:** quem precisa, o quê e para quê, mais o contexto que o time usa para fazer a entrega.
- **Bug:** como reproduzir, o comportamento atual e o esperado.
- **Task:** opcional quando o título basta.

## Critérios de aceite

Uma lista de critérios verificáveis, um por linha, no campo dedicado do board ou numa seção **Critérios de aceite** da descrição:

```text
- Dado um pedido em aberto, quando o cliente cancela, então o pedido aparece como cancelado
- Um pedido já entregue não mostra a opção de cancelar
```

## Estados

`A fazer` → `Em andamento` → `Em revisão` → `Concluído`

O item entra em andamento quando alguém começa o trabalho e em revisão quando o PR sai de rascunho. Uma pessoa o conclui depois do merge, ao confirmar a entrega.

## PR e item

O título do PR começa pelo ID do item, como `123 - Cancelamento de Pedido`, e a descrição traz o link do item. O merge não conclui o item sozinho.

## Como registrar

Escreva as regras por extenso na referência do projeto, sem apontar para este arquivo. Assim, uma versão nova do kit que mude o exemplo não muda a regra do time. Cada parte vai para o seu campo:

```markdown
- **Convenções de itens:** User Story com o resultado entregue no título; Task começando por verbo; Bug com o problema observado. User Story descreve quem precisa, o quê e para quê; Bug traz como reproduzir e o comportamento esperado.
- **Critérios de aceite:** lista verificável no campo dedicado do board.
- **Estados e transições:** A fazer, Em andamento, Em revisão (PR fora de rascunho) e Concluído.
- **Responsáveis pelas transições:** o agente move até Em revisão; uma pessoa conclui depois do merge.
- **Link do item em PR/MR:** ID do item no início do título e link do item na descrição.
```
