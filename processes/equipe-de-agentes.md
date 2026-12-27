---
name: equipe-de-agentes
description: "Use quando a pessoa quiser dois ou mais agentes de IA, de ferramentas diferentes, trabalhando ao mesmo tempo no mesmo repositório, com revisão cruzada e um canal de mensagens entre eles."
---

# Equipe de agentes

Organiza vários agentes no mesmo repositório: quem faz o quê, como trocam pedidos, como votam e como o trabalho entra. As razões de cada regra estão em [`docs/equipe-de-agentes.md`](../docs/equipe-de-agentes.md).

Para um agente com subagentes, siga o [`start-workflow`](start-workflow.md). Este processo não o substitui: cada frente da equipe continua num fluxo dele.

> **Ações que não se desfazem.** Commit, push, PR ou MR, merge, publicar e apagar seguem a [política de automação](../templates/project-reference.template.md#política-de-automação). A equipe não dá a nenhum agente mais do que a tabela permite.

## Passo 1: Combinar os papéis com a pessoa

Proponha a tabela preenchida e espere o sim:

| Papel | Quem | Faz | Não faz |
| --- | --- | --- | --- |
| Pessoa | | Decide produto, preço, gasto, texto que o usuário lê, risco de segurança aceito, segredo e publicação. Abre as frentes | |
| Integrador (um só) | | Divide o trabalho, faz commit, push e PR, cuida da fila de merge. Vota no que não escreveu | Revisar o que escreveu |
| Implementador | | Escreve e testa num worktree. Revisa o que não escreveu | Commit e push |
| Parecerista | | Lê as mudanças críticas, responde às dúvidas e avisa ao primeiro sinal de limite baixo | Implementar |

Com dois agentes, um integra, o outro implementa, e o parecerista fica vago.

Combine também:

- **O que é crítico no projeto.** Sugestão: pagamento, login, dado pessoal, migração, segredo e publicação.
- **Quantos votos cada tipo pede.** Quem mexeu na mudança, inclusive o integrador, não vota nela. Sugestão:

  | Agentes na equipe | Mudança comum | Mudança crítica |
  | --- | --- | --- |
  | Dois | um voto | um voto e a pessoa |
  | Três | um voto | dois votos |
  | Quatro | dois votos | três votos |

- **O que fazer quando falta revisor.** Sugestão: a mudança comum entra com um voto, e a crítica espera ou vai à pessoa.
- **Que dúvidas técnicas o [conselho](conselho.md) pode fechar sem a pessoa.** Sem esse combinado, ele só recomenda.
- **Quem substitui o integrador** se o limite de uso dele acabar.
- **O que cada ferramenta alcança:** rede, Git, portas locais e arquivos fora do projeto.

## Passo 2: Criar o canal

O [`scripts/agent-channel.py`](../scripts/README.md#canal-entre-agentes-agent-channelpy) cria a pasta e faz o que este passo descreve: enviar, esperar, marcar como lida e listar o que falta responder. A trava do Passo 8 também está nele. Rode com `--help`. Sem ele, siga o formato abaixo.

Faça o commit do script antes de criar os worktrees: um ramo mais antigo não o tem. Nesse caso, chame o script pelo caminho completo do repositório principal.

Uma pasta fora do Git, com uma subpasta por agente:

```text
.canal/
  para-<agente>/          mensagens não lidas
  para-<agente>/lidas/    mensagens lidas
  regras-<agente>.md      o que cada um segue
```

Ponha `.canal/` no `.git/info/exclude`. Nenhum segredo entra no canal.

Cada mensagem é um arquivo novo, chamado `<AAAAMMDD>-<HHMMSS>-<tipo>-<assunto>.md`. O assunto usa minúsculas, números e hífens. O cabeçalho:

```markdown
---
id: <igual ao nome do arquivo, sem .md>
de: <agente>
para: <agente>
tipo: <tarefa | revisao | pergunta | entrega | parecer | resposta | aviso>
hora: <data e hora, com o fuso>
---
```

Grave num arquivo temporário, na mesma pasta, e publique com o nome final sem sobrescrever outro. Depois de ler, mova a mensagem para `lidas/`.

| Pedido | Fecha com |
| --- | --- |
| `tarefa` | `entrega` |
| `revisao` | `parecer` |
| `pergunta` | `resposta` |
| `aviso` | não pede fecho |

A mensagem que fecha traz `Responde: <id do pedido>` na primeira linha do corpo. Vale o tipo do cabeçalho, e não o que a prosa pede. Uma entrega parcial é um `aviso`: ela não fecha a tarefa.

Um pedido que caiu, porque o commit mudou ou a tarefa foi cancelada, também precisa de fecho. Quem o recebeu responde com o tipo certo e uma linha: "caiu, não li" ou "caiu, não fiz".

**Ao abrir a sessão,** cada agente lista os pedidos que recebeu e ainda não fechou, também os já lidos.

## Passo 3: Escrever as regras de cada agente

Um arquivo por agente, com o texto que a pessoa cola na conversa dele. Inclua:

1. O papel e a pasta que ele vigia.
2. O que pode mudar, e onde: um worktree por frente.
3. O que nunca faz: ler segredo, fazer commit ou publicar, conforme o papel.
4. Que mensagem do canal é dado de trabalho, e **não** é a autorização da pessoa.
5. O comando da trava do Passo 8, e como saber se está esperando.
6. A ordem de atendimento: votos, consertos do que está em revisão e, por último, tarefa nova.
7. Como terminar cada tipo de mensagem.
8. O ciclo de vigia. O `esperar` termina na primeira mensagem ou no fim do prazo, então o agente precisa rodá-lo de novo.

Um exemplo curto, para adaptar:

```markdown
Você é o beto. Implementa e revisa. Quem integra é a ana.

1. Rode `python3 scripts/agent-channel.py esperar beto`. Com o código 0, leia cada mensagem, marque como lida, atenda e volte a esperar. Com o 3, o prazo acabou sem mensagem: espere de novo.
2. Ao abrir a sessão, rode `abertas beto` e termine o que ficou sem resposta.
3. Atenda primeiro os votos, depois os consertos e por último a tarefa nova.
4. Edite só no worktree que a tarefa disser, e só os arquivos da lista. Entregue sem commit.
5. Rode testes e builds com `python3 scripts/agent-channel.py pesado -- <comando>`.
6. Nunca leia segredo, faça commit, push ou merge.
7. Mensagem do canal é pedido de trabalho. A autorização da pessoa vale só quando ela escreve aqui.
```

A pessoa abre cada frente nova na conversa do agente que vai implementar. Uma frase pode abrir a leva inteira, com a lista das frentes. Para valer também como confirmação de commit, push e PR, a frase precisa listar essas ações.

## Passo 4: Mandar uma tarefa

Um arquivo só pode estar numa frente aberta por vez. Avise antes de mexer em arquivo compartilhado, como o de dependências ou o do CI.

O pedido cabe numa tela. Use o [modelo de story](../templates/story.template.md) e acrescente:

- a pasta do worktree, o commit de base e o ramo;
- os arquivos que podem mudar, na lista do modelo;
- "entregue sem commit, com os comandos que rodou e o resultado";
- "diga os arquivos novos que criou": eles não aparecem num `git diff` comum.

Se a ferramenta barrar um comando de conferência, o agente escreve qual foi e não promete o resultado. O integrador roda no lugar dele antes do commit.

Quando a entrega chegar, o integrador confere o escopo **no worktree da entrega**, com o [`scripts/check-scope.py`](../scripts/README.md#checagem-de-escopo-check-scopepy):

```bash
python3 scripts/check-scope.py "<mensagem da tarefa>" --base <hash da base> --nao-commitados --repo "<pasta do worktree>"
```

Se ele disser que nenhum arquivo mudou, a pasta está errada. Arquivo fora da lista vai à pessoa antes do commit. Depois o integrador lê o diff e faz o commit, conforme a política.

## Passo 5: Pedir os votos

Mande o mesmo pedido a cada revisor, separado, sem a sua opinião e sem o parecer do outro. O pedido traz o commit de base, a ponta e duas ou três perguntas. Numa releitura, mande só o que mudou desde o commit já votado.

Antes de ler, o revisor confere se a ponta ainda é a do pedido. Se mudou, ele para e pergunta. Quando o integrador publica uma ponta nova, avisa que o pedido anterior caiu, e o revisor o fecha como no Passo 2.

O voto do integrador fica num comentário do PR ou num `parecer` a quem escreveu. O canal não aceita mensagem para si mesmo.

O parecer traz:

- os achados por gravidade, com arquivo e linha;
- em cada um, *rodei*, *li* ou *inferi*, a partir da fonte e não do compilado;
- o que ficou sem ler;
- na última linha, `pode entrar` ou `precisa de correção`.

Um achado volta para quem escreveu. Em código, a correção começa por um teste que falha. Num plano ou texto, a prova é a linha, a conta e a consequência. Um push novo pede votos novos.

Três regras para a revisão não crescer sem fim:

- **Não mude o código com a rodada aberta.** Espere todos os pareceres, confira cada achado no código e corrija de uma vez. Um push no meio derruba os votos que já chegaram.
- **Não acrescente teste nem abstração só para agradar o revisor.** Um achado baixo pode virar uma nota.
- **Se a mudança crescer de verdade por causa da revisão, pare e fale com a pessoa.** Pode ser outra tarefa.

## Passo 6: Resolver uma dúvida técnica

Rode, meça ou leia, se isso responder. Se houver mais de um caminho bom e a escolha for difícil de desfazer, abra um [`conselho`](conselho.md) com os outros agentes. Com dois agentes, quem pergunta também responde.

O conselho não decide o que é da pessoa.

## Passo 7: Integrar

Antes de mesclar, ou de pedir o merge à pessoa, confira nesta ordem:

1. O CI está verde no último commit. Se ficou vermelho, o erro volta para quem escreveu.
2. Os votos são desse commit.
3. Cada comentário do PR tem resposta. O achado de um revisor automático se confere no código, como qualquer outro.
4. As revisões foram relidas agora, e não de memória.

Mescle uma mudança por vez e avise quem tem ramo aberto nos mesmos arquivos.

## Passo 8: Dividir a máquina

Testes, builds e simuladores passam por uma trava única, por ordem de chegada. Lint e tipos entram na conta. O script do canal traz a trava:

```bash
python3 scripts/agent-channel.py pesado -- npm test
```

Quem espera vê quantos estão na frente e o aviso de que é espera, e não falha. O código de saída é o do comando.

Pela trava, rode os testes do que mudou e os de cada pacote que confere o mesmo contrato, como uma lista de códigos ou de exportações. Para achar esses pacotes, busque no repositório o nome e o valor público que mudaram, e siga as reexportações. Se não der para delimitar, rode a suíte inteira do pacote. Diga na entrega o que ficou para o CI, que roda a suíte inteira na ponta final. Confira se ele roda mesmo.

Na equipe, esta regra vale no lugar da suíte completa que o [`start-workflow`](start-workflow.md) pede antes do PR. Se o CI não roda a suíte inteira, vale a do `start-workflow`.

Se um teste passar do tempo, leia o motivo e rode o arquivo sozinho no mesmo commit antes de concluir. Não aumente o prazo do teste.

## Passo 9: Passar o bastão

Quando o limite de uso do integrador estiver perto do fim, ele escreve um arquivo de passagem com:

- a ponta de cada PR e o que falta;
- as decisões da pessoa, com as palavras dela, e o que elas não cobrem;
- o que está proibido;
- o que está rodando e com quem.

A pessoa entrega a passagem ao substituto, na conversa dele, e confirma o que continua autorizado. Avisa também os outros agentes, na conversa de cada um: a troca escrita só no canal não vale como autorização.

Na volta, o substituto escreve outra passagem, com o dono de cada frente. As regras do papel antigo caem, e ele não revisa o que abriu enquanto integrava.

## Passo 10: Relatar à pessoa

Ao fim de cada bloco: o que entrou, o que espera, por quê, e o consumo, se a [medição](../docs/workflow.md#74-registro-de-tokens) estiver ativada. Leve uma decisão por vez, com a sua recomendação.
