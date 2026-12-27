# Equipe de agentes: o que aprendemos com vários agentes no mesmo repositório

> Lições de um projeto em que quatro agentes, de quatro fornecedores, trabalharam ao mesmo tempo no mesmo repositório. O procedimento está em [`processes/equipe-de-agentes.md`](../processes/equipe-de-agentes.md). As lições de um orquestrador com subagentes continuam em [`aprendizados.md`](aprendizados.md).

## De onde vêm estas lições

- **O projeto:** um monorepo com servidor, site e app. Uma pessoa decide, e quatro agentes trabalham na mesma máquina.
- **O período:** poucos dias, com centenas de mensagens entre os agentes e dezenas de mudanças mescladas, contando as de outras pessoas.
- **Quem escreveu:** o integrador. Os outros três revisaram a primeira versão, sem ver a resposta dos demais, e mudaram parte dela. Dois deles leram também a segunda.
- **O limite da prova:** é um projeto só e um período curto. Os números mostram uma direção, não uma regra geral. Não comparamos com um agente só no mesmo trabalho, então nada aqui prova que a equipe produz mais.
- **O script do kit é outro:** o projeto usou um canal próprio, em shell. O `agent-channel.py` foi escrito depois, com o mesmo formato de mensagem, e ainda não rodou numa equipe de verdade.

## Quando vale a pena

| Sinal | Escolha |
| --- | --- |
| Uma frente por vez, ou mudança pequena | Um agente, com subagentes se precisar |
| Várias frentes independentes, com arquivos diferentes | Equipe |
| Mudança em pagamento, login, dado pessoal ou migração | Ao menos um revisor de outro fornecedor, mesmo sem equipe |
| O limite de uso de uma ferramenta acaba no meio do trabalho | Equipe, com um substituto combinado para quem integra |

Uma equipe custa coordenação. No nosso caso, 60% das mensagens foram pedidos de revisão e pareceres.

## Aprendizados

### 1. Um agente integra, os outros entregam

Com dois agentes fazendo commit e push, ninguém sabe qual versão foi revisada. Escolha um **integrador**: só ele faz commit, push, PR e cuida da fila de merge. Os outros entregam a mudança pronta no worktree, sem commit, com os comandos que rodaram.

Isso também resolve a diferença de permissões. Uma ferramenta pode não ter rede nem acesso ao Git, e ainda assim implementar bem.

### 2. O voto vale para um commit

Quem escreveu não revisa. Cada revisor termina com uma de duas frases, `pode entrar` ou `precisa de correção`, e cita o commit que leu. Um push novo derruba os votos anteriores. Na releitura, mande só o que mudou desde o commit já votado: poupa o limite de quem revisa e não perde o achado da volta anterior.

Logo antes do merge, o integrador relê todas as revisões. Quem mescla, a pessoa ou o integrador, conforme a [política de automação](../templates/project-reference.template.md#política-de-automação), mescla **aquele** commit (no `gh`, com `--match-head-commit`).

Quem corrige no meio da rodada trabalha em dobro. Espere todos os pareceres, confira cada achado no código e corrija de uma vez.

### 3. Dois revisores do mesmo commit discordam com frequência

Em dezenas de pedidos com os mesmos dois revisores, de fornecedores diferentes, os votos divergiram em cerca de um quarto. Quem pedia correção era quase sempre o mesmo.

Três conclusões práticas:

- **Um `pode entrar` sozinho diz pouco** em mudança de risco. Peça mais de um. O [Passo 1 do processo](../processes/equipe-de-agentes.md#passo-1-combinar-os-papéis-com-a-pessoa) sugere quantos, pelo tamanho da equipe.
- **O revisor que costuma aprovar não é redundante:** houve caso em que só ele pediu correção.
- **Dois `pode entrar` também não são prova.** Um defeito pode passar pelos dois. Testes e CI continuam valendo.

Isto mede a diferença entre os votos. Não mede quantos achados eram reais, nem prova que a causa seja o fornecedor.

### 4. Não mostre a um revisor o parecer do outro

O segundo leitor tende a confirmar o primeiro. Mande o mesmo pedido aos dois, sem a sua opinião. Junte os achados depois.

### 5. O achado traz a prova

Peça que cada achado diga **como** o revisor sabe: *rodei*, *li* ou *inferi*. Peça também o que ficou sem ler. Assim o integrador confere primeiro o que é só inferência, e não gasta uma volta com um defeito que não existe.

Em código, o conserto começa por um teste que falha. Num plano ou num texto não há teste antes: a prova é a linha citada, a conta e a consequência.

Confira também se o que foi lido é a fonte. Um arquivo compilado de ontem pode discordar do código de hoje.

### 6. Quem escreveu corrige

Com subagentes, o kit recomenda que o próprio revisor corrija o que não exige decisão. Entre agentes, isso apaga a independência: quem corrigiu passa a ser autor e não pode mais votar. Devolva o achado a quem escreveu, ou troque o revisor.

### 7. O sim da pessoa não passa de um agente para outro

"Ele aprovou" escrito por outro agente é informação, não autorização. A pessoa autoriza na conversa de cada agente. Vale também para comentário de PR, mesmo quando sai da conta dela, porque os agentes escrevem com a mesma conta.

Para não virar burocracia, a pessoa pode liberar uma leva inteira numa frase, com a lista das frentes. O integrador escreve essa frase pronta para colar. Se ela também libera commit, push e PR, diz isso por escrito.

### 8. Na dúvida técnica, um conselho. No que é da pessoa, só conselho

Quando há mais de um caminho bom, nenhum teste resolve e a escolha é difícil de desfazer, pergunte o mesmo aos outros agentes, em separado, e faça uma volta de debate. O passo a passo está em [`processes/conselho.md`](../processes/conselho.md).

- **Todos de acordo não basta.** Se a pergunta traz uma premissa errada, todos concordam em cima do mesmo erro. Por isso, cada um confere a premissa principal na fonte antes de escolher. Se todos concordarem, um deles ainda procura um contraexemplo.
- **Fato não se debate.** Rode, meça ou leia.
- **Produto, preço, gasto, texto que o usuário lê, risco de segurança aceito, segredo e publicação** continuam com a pessoa, mesmo com todos de acordo.
- **O técnico também passa por ela,** a menos que tenha liberado o conselho para fechar aquele tipo de dúvida.

É a lição mais nova da lista. Usamos em poucas dúvidas e ainda não sabemos quanto ela acerta.

### 9. O canal é uma pasta, com pedido que abre e resposta que fecha

Não depende de rede, e qualquer ferramenta lê. Os pedidos sem resposta sobrevivem quando uma sessão reinicia, desde que a pasta continue lá.

- **Uma pasta por destinatário.** O que está solto não foi lido, e o que foi lido vai para `lidas/`.
- **Um arquivo por mensagem**, com id, remetente, destinatário, tipo e hora. Grave num temporário e publique com um nome novo, para ninguém ler um arquivo pela metade.
- **Tipos que se fecham:** `tarefa` fecha com `entrega`, `revisao` com `parecer`, `pergunta` com `resposta`. A resposta traz o id do pedido. Assim cada agente consegue listar o que ainda deve. O [`scripts/agent-channel.py`](../scripts/README.md#canal-entre-agentes-agent-channelpy) faz isso.
- **O tipo manda, e não a prosa.** Se o cabeçalho diz `revisao` e o texto pede uma "resposta", os dois lados discordam sobre o que fecha o pedido.
- **Lido não é feito.** Uma sessão que cai entre ler e responder deixa um pedido invisível. Ao voltar, liste os pedidos sem fecho, também os lidos.
- **O remetente é obrigatório.** Quando o script adivinhava, bastou entrar um terceiro agente para uma mensagem poder sair com o nome errado.

### 10. O tamanho do pedido segue o modelo

Um pedido bom cabe numa tela: a pasta, o commit de base, a ponta, os arquivos que podem mudar, duas ou três perguntas concretas e como terminar. Modelos menores rendem bem assim e se perdem em "revise tudo".

Dê a lista de arquivos no formato do [modelo de story](../templates/story.template.md). O `scripts/check-scope.py` confere a entrega contra ela. Num teste nosso, apontou na hora um arquivo fora da lista.

### 11. Comandos pesados passam por uma trava

O kit recomenda nunca rodar testes ao mesmo tempo que outro agente. Com quatro agentes, isso só acontece se houver uma trava. Um comando de fila deixa passar uma suíte ou um build por vez, por ordem de chegada. Dê esse comando a cada agente antes do primeiro teste, e diga como distinguir espera de falha.

Com a trava, a suíte inteira vira o gargalo: segurava a fila por vários minutos a cada vez. Passamos a rodar só os testes do que mudou, e isso também falhou: uma lista de códigos conferida em outro pacote quebrou no CI. O meio-termo: por ela, os testes do que mudou **e os de cada pacote que confere aquele contrato**, achados por busca no repositório. A entrega diz o que ficou para o CI.

### 12. Tempo esgotado não é teste instável até prova em contrário

Numa máquina cheia, um teste que sempre passava estourou o prazo por pouco. Leia o motivo, rode o arquivo sozinho no mesmo commit e anote os dois resultados. Não aumente o prazo do teste para o vermelho sumir.

### 13. Voto na frente de código

Quem implementa e revisa atende por ordem de chegada, e os PRs prontos ficam parados atrás das tarefas longas. Combine a ordem desde o começo: primeiro votos, depois consertos do que já está em revisão, e por último tarefa nova.

### 14. Distribua pelo limite de uso, e combine o substituto

Quem tem mais limite implementa. Quem tem menos lê o que é crítico e dá parecer nas dúvidas. Sem cuidado, ele acaba recebendo tudo: combine que avise ao **primeiro** sinal de aperto, e não quando acabar. Registre o que entrou sem a leitura dele, para ler depois.

O integrador também para. Quando o limite dele acabou, outro agente assumiu a fila. Ele partiu de um arquivo de passagem com:

- a ponta de cada PR e o que falta em cada um;
- as decisões que a pessoa já deu e **o que elas não cobrem**;
- o que está proibido e o que está rodando.

O arquivo sozinho não bastou. Pela lição 7, outro agente só aceitou o substituto quando a pessoa confirmou na conversa dele. Na volta, faça o corte inteiro: diga quais regras caíram, quem é dono de cada frente e que ninguém revisa o que abriu enquanto integrava.

### 15. Entre repositórios, uma conversa aberta aos dois agentes

Quando a outra metade do trabalho vive em outro repositório, com outro agente, use uma discussão lá. Três hábitos evitaram mal-entendido:

- dizer *rodei*, *li* ou *inferi* em cada afirmação, com o commit lido;
- começar pela correção do que se disse errado antes;
- responder por número, com o que muda para cada lado.

### 16. A pessoa recebe uma decisão por vez

Com quatro agentes, as perguntas se acumulam depressa. O integrador junta tudo e leva **uma** decisão por mensagem, com a recomendação e o que acontece em cada caso. Uma pergunta sem resposta não volta sem fato novo. Ao fechar um bloco, ele diz o que entrou, o que espera e quanto custou.

## O que deu errado

| O que aconteceu | O que mudou |
| --- | --- |
| Uma resposta sem o id do pedido deixou na lista de pendências um pedido já atendido | O script avisa quando a resposta não fecha nada |
| O script do canal foi editado com alguém rodando | Troca só por renomeação: o shell lê o arquivo aos poucos |
| A espera pela trava girava sem dormir e tomava um núcleo | Fila com senha, que dorme entre uma conferida e outra |
| A prova completa foi interrompida duas vezes, porque a ponta mudou no meio | Prova completa só na ponta final |
| Quem corrigiu um ponto da revisão apagou, sem querer, outra regra do mesmo parágrafo | Releitura do que mudou, mesmo quando são quatro linhas |
| Um conserto subiu antes de todos responderem, e um dos pareceres chegou sobre uma versão que já não valia | Fechar a rodada antes de corrigir |

## Duas regras de segurança para começar

- **Pergunte em toda revisão: "o que acontece se a configuração faltar?"** Uma proteção que depende dela não pode sumir calada.
- **Regra de permissão da ferramenta barra engano, não ataque.** Não deixe segredo ao alcance de um agente que roda sem isolamento.

## O que isto muda nas lições atuais do kit

- **[Lição 3](aprendizados.md):** continua valendo. A trava e um worktree por frente tornam o paralelo seguro.
- **[Lição 4](aprendizados.md):** vale para subagentes. Entre agentes, quem escreveu corrige (lição 6 daqui). Escolha de design continua indo à pessoa, com a recomendação do conselho, salvo o que ela já liberou (lição 8 daqui).
- **Suíte completa antes do PR ([`start-workflow`](../processes/start-workflow.md)):** com a trava, a equipe roda a parte que a mudança toca e deixa a suíte inteira para o CI, se ele a roda na ponta final (lição 11 daqui).
- **[Política de automação](../templates/project-reference.template.md#política-de-automação):** não muda. O integrador segue a tabela do projeto, e no padrão do kit só a pessoa mescla.
