---
name: conselho
description: "Use quando a pessoa pedir um conselho, um debate ou uma segunda opinião entre modelos, ou quando uma decisão difícil de desfazer tiver duas ou mais opções defensáveis e nenhum teste, medida ou documento resolver. Reúne respostas independentes, faz uma volta de debate e entrega uma recomendação ou a divergência clara para a pessoa."
---

# Conselho

Ajuda a decidir quando há mais de um caminho bom. Cada conselheiro responde sozinho, depois todos debatem só o que divergiu. O resultado é uma recomendação com os riscos, ou uma divergência bem explicada.

O conselho custa várias leituras do mesmo problema. Use pouco.

## Passo 1: Conferir se é caso de conselho

| Situação | O que fazer |
| --- | --- |
| Um teste, uma medida ou a documentação responde | Rode, meça ou leia. Não abra conselho |
| Dá para desfazer em minutos | Escolha o mais simples e siga |
| O projeto já decidiu, numa regra ou num registro | Siga a decisão. Para mudar, leve à pessoa |
| Difícil de desfazer, com duas ou mais opções defensáveis | Abra o conselho |
| Produto, preço, gasto, texto que o usuário lê, risco de segurança aceito, segredo ou publicação | O conselho só **aconselha**. A pessoa decide |

Exemplos que cabem: o formato de um dado que vai ser gravado, a fronteira entre dois serviços, a ordem de uma migração, o que fazer quando uma dependência falha no meio de um pagamento.

## Passo 2: Escrever a pergunta

Uma tela, igual para todos:

1. **A decisão**, numa frase.
2. **O que já se sabe**, com arquivo e linha.
3. **As opções**, numeradas. Uma delas é "não fazer agora", se for possível. Outra é "nenhuma destas": peça uma opção que você não viu.
4. **O que pesa:** até três critérios, em ordem.
5. **O que não pode mudar.**

Não diga qual opção você prefere.

## Passo 3: Chamar os conselheiros

De dois a quatro, ao mesmo tempo. Quem pergunta pode ser um deles, desde que grave a própria resposta antes de ler as outras, num arquivo que elas não vejam. Se a pessoa disser quais modelos quer, use esses. Eles só leem: ninguém edita nada. Nenhum vê a resposta do outro.

- **Com uma [equipe de agentes](equipe-de-agentes.md):** agentes de fornecedores diferentes, pelo canal.
- **Com uma ferramenta só:** subagentes com contexto limpo. Vozes do mesmo modelo tendem a errar juntas: dê menos peso ao acordo entre elas. Todas recebem a mesma pergunta. Se faltar prova depois, dê a cada uma uma verificação diferente, como reproduzir um caso ou conferir a premissa na fonte.

Cada um confere na fonte a premissa principal da pergunta, antes de escolher, e responde:

- a premissa confere? onde leu;
- a opção escolhida e o motivo principal;
- *rodei*, *li* ou *inferi*, em cada afirmação que sustenta a escolha;
- o maior risco da opção escolhida, com um caso concreto em que ela falha;
- **o que o faria mudar de ideia**.

## Passo 4: Comparar

- **Todos na mesma opção:** desconfie antes de fechar. Peça a um dos conselheiros um contraexemplo para a premissa principal. Todos podem ter partido do mesmo engano, que veio na pergunta. Sem prova, registre a incerteza. Se a premissa resiste e nenhum risco ficou sem resposta, vá ao Passo 6.
- **Divergência sobre um fato:** ninguém debate fato. Rode, meça ou leia, e volte com o resultado.
- **Divergência sobre o peso das coisas:** vá ao Passo 5.

Não conte votos. Um só conselheiro com um risco comprovado vale mais que três sem ele.

## Passo 5: Debater, uma vez só

Mande a todos os pontos em que divergiram, com os argumentos e **sem dizer de quem são**. Cada um:

1. escreve o argumento mais forte **contra** a própria escolha;
2. mantém ou muda, e diz o que o convenceu.

Com dois conselheiros não há anonimato: cada um reconhece o que não escreveu. Vale mais, então, o argumento contra a própria escolha.

Mudar só porque os outros são maioria não conta. Se ainda houver divergência, pare e vá ao Passo 6. Só um fato novo reabre o debate.

## Passo 6: Fechar

- **Convergiu, e a decisão é técnica:** mostre a recomendação à pessoa e espere o sim. Se ela já liberou o conselho para esse tipo de decisão, siga e conte depois. A [política de automação](../templates/project-reference.template.md#política-de-automação) vale nos dois casos.
- **Convergiu, e a decisão é da pessoa:** leve a recomendação, com o que se perde ao escolhê-la.
- **Não convergiu:** leve as duas melhores opções, o ponto exato da divergência e a sua recomendação. A pessoa decide.

## Passo 7: Registrar

Mostre à pessoa quem escolheu o quê, antes e depois do debate:

| Conselheiro | Primeira resposta | Depois do debate | O que o convenceu |
| --- | --- | --- | --- |
| | | | |

Se alguém não respondeu, escreva `sem resposta`. Nunca preencha por ele.

Guarde a decisão onde o projeto registra decisões. No kit, é o diário de implementação ou, antes da spec, o arquivo de decisões do brainstorm (veja [`docs/workflow.md`](../docs/workflow.md)). Sem nenhum dos dois, use a spec ou o PR da mudança:

```markdown
**Decisão:** <a opção, numa frase> · <data> · <conselho ou pessoa>
**Por quê:** <até três linhas, com a opção recusada>
**Risco ou divergência que ficou:** <argumento, ou "nenhum">
**Rever se:** <o fato que mudaria a decisão>
```

O campo **Rever se** evita reabrir a conversa sem fato novo, e avisa quando vale reabrir.

## De onde vêm estas ideias

Parte deste processo adapta, com texto próprio, a skill [`council`](https://github.com/t3dotgg/tstack/blob/main/skills/council/SKILL.md), do repositório `t3dotgg/tstack` (MIT): modelos de fornecedores diferentes, conselheiros que só leem, modelos à escolha da pessoa, a tabela por conselheiro e nunca inventar a resposta que faltou. As três regras do Passo 5 da [`equipe-de-agentes`](equipe-de-agentes.md) também partem dela.
