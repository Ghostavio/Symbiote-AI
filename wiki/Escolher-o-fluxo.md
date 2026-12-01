<!--
Modelo das páginas de processo. Abra com uma frase sobre a página e use, nesta
ordem: Para que serve, O que o agente faz, O que ele pergunta a você, as seções
próprias do assunto, O que fica registrado e Onde está o processo completo.
Cada frase se apoia no processo canônico. O que não está lá não entra.
-->

Como começa uma sessão de trabalho com o agente, e qual fluxo usar.

## Para que serve

O `start-workflow` é o ponto de entrada de uma sessão de desenvolvimento com IA. Ele ajuda a escolher o fluxo de trabalho pelo risco e pelo escopo da mudança. Para abrir uma sessão nova, chame o `start-workflow`, como em `/start-workflow`.

## O que o agente faz

- Se o pedido já diz o fluxo, o agente segue direto para ele.
- Faz o mesmo com uma mudança clara, fácil de verificar e de baixo risco.
- Se a intenção ainda não está clara, ele mostra o menu de fluxos.
- Usa o nível de esforço que você ou o projeto preferem. Sem preferência, usa `medium`, o padrão do kit.
- Quando o fluxo usa o tracker do projeto, vincula o trabalho a um item pelo `create-work-item`.
- Fora do Express, anota a hora de início da sessão no diário de implementação.
- Antes de um commit, um push, um PR, um merge, um deploy, de apagar algo, de mudar o estado de um item ou de registrar horas, segue a política de automação do projeto.
- No padrão do kit, faz commit, push, PR e registro de horas só depois da sua confirmação. Mesclar, publicar, apagar e mudar o estado de um item ficam com você.
- Um plano aprovado por você que liste a ação conta como confirmação.

## O que ele pergunta a você

Se o fluxo não está claro, a primeira pergunta é: "Qual tipo de trabalho você vai realizar nesta sessão?". Depois, cada fluxo tem as próprias perguntas.

- **Nova feature:** em qual módulo a feature entra, um que já existe ou um novo. Depois, a spec é montada com você.
- **Bug:** uma pergunta por vez. A área afetada, como reproduzir, o comportamento atual e o desejado, os anexos, os ambientes afetados e informações adicionais.
- **Follow-up / Polimento:** qual feature você está continuando e quais itens pendentes tratar.
- **Melhoria / Refatoração:** o que muda, a motivação, as áreas afetadas, o risco e as referências.
- **Testes:** unitários, E2E ou os dois, e o que você quer testar.
- **Freestyle:** o que você gostaria de fazer. No fim, se quer criar um PR, só fazer commit e push, ou encerrar sem ação.
- **Express:** só as dúvidas que mudam o resultado.

## Os fluxos

| Opção | Fluxo | Para quê |
| --- | --- | --- |
| (a) | Nova feature | spec, design, plano e implementação completa |
| (b) | Corrigir bug | investigação, reprodução, correção e post-mortem |
| (c) | Follow-up / Polimento | continuar uma feature que já existe e tratar os follow-ups documentados |
| (d) | Melhoria / Refatoração | migração incremental, refatoração de módulo ou melhoria técnica |
| (e) | Testes | adicionar ou melhorar testes unitários, E2E ou os dois |
| (f) | Freestyle | sessão livre, com todas as integrações disponíveis |
| (g) | Express | mudança pequena e direta, sem spec nem design formais |

Depois de uma feature, costuma vir uma sessão de Follow-up / Polimento antes do merge.

## Express ou completo

Escolha o porte do fluxo pelo risco, pelo escopo e pela facilidade de reverter. A quantidade de arquivos ajuda a estimar o esforço. Uma mudança pequena em autorização ou cobrança ainda pode pedir revisão independente.

| Sinais | Fluxo |
| --- | --- |
| Escopo claro, baixo risco, mudança fácil de verificar e de reverter | Express |
| Escopo ambíguo, dependências entre fases, alto impacto ou decisões de design | O fluxo completo do tipo de trabalho |
| Bug isolado e claro | Express ou Bug, conforme a complexidade |

No Express, o agente:

- implementa na própria sessão, sem spec nem design formais;
- mantém o diff focado no pedido;
- roda as verificações que valem para a mudança e diz o que não pôde verificar;
- pode trabalhar num projeto sem credenciais, MCPs ou setup global.

Se aparecer risco alto, dependência entre fases ou decisão de design em aberto, ele explica o motivo e passa para o fluxo adequado.

No fluxo completo de uma feature, o agente segue as etapas do `docs/workflow.md`: discovery, brainstorm com você, design técnico, plano, implementação em fases e code review a cada fase. O agente principal coordena. Subagentes implementam e revisam.

## O que fica registrado

- **Diário de implementação**, em `docs/diario-implementacao.md`. Fora do Express, ele recebe a hora de início da sessão e, a cada entrega, o início e o fim.
- **Nova feature:** a spec, o discovery em `docs/discovery.md`, as decisões do brainstorm em `docs/brainstorm/brainstorm-decisoes.md`, o design técnico em `docs/design/design-tecnico.md` e o plano em `docs/plano-implementacao.md`.
- **Bug:** o documento do bug em `docs/bugs/` e o post-mortem em `docs/post-mortem/`.
- **Melhoria / Refatoração:** o escopo, os módulos afetados, os testes e as métricas, em `docs/refatoracao/`.
- **Testes:** as métricas no diário.
- **Express:** o resumo da mudança, das verificações e dos limites.
- **Board e horas:** quando o projeto tem board ou registro de horas, o item e as horas acompanham cada entrega, dentro da política de automação. No padrão do kit, antes de enviar as horas, o agente mostra o `--dry-run` e espera a sua confirmação.

Fora do Express, ao encerrar, o agente anota no diário a hora de fim e um resumo da sessão.

## Onde está o processo completo

- [`processes/start-workflow.md`](https://github.com/Ghostavio/Symbiote-AI/blob/main/processes/start-workflow.md): o processo que o agente segue, com cada fluxo passo a passo.
- [`docs/workflow.md`](https://github.com/Ghostavio/Symbiote-AI/blob/main/docs/workflow.md): as etapas do fluxo completo, com subagentes, code review, diário e horas.
