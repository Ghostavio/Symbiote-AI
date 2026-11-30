# Symbiote-AI

> **Idioma:** **Português (Brasil)** *(canônico)* · [English](README.en.md) — veja [`i18n/`](i18n/README.md) para contribuir com outros idiomas.

![Identidade visual do Symbiote-AI. Ferrofluido preto envolve um núcleo facetado, e os espaços entre os dois sugerem um S na versão plana.](docs/brand/symbiote-ai.png)

O Symbiote-AI é um kit para equipes que desenvolvem software com agentes de IA. Ele faz o agente seguir o processo da equipe em cada tarefa, do pedido ao PR: pergunta o que você quer fazer, levanta os requisitos com você, escreve especificação, design e plano, conduz a implementação em fases com revisão e testes e mantém em dia o board, as horas e a documentação, dentro das regras de automação que a equipe definir. Serve a projetos novos ou existentes, se apoia no [Superpowers](https://github.com/obra/superpowers) e funciona nativamente com **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor** e **VSCode + Copilot**.

> O kit é um conjunto de processos em Markdown que o agente lê e segue, com invólucros finos para cada ferramenta de IA, um validador de consistência e scripts de apoio. O core é **neutro de stack**, os dados específicos de projeto usam **placeholders** (`<...>`) e especializações por tecnologia vivem como **adaptadores opcionais** em [`adapters/`](adapters/README.md).

## Do pedido ao PR

Em cada tarefa, o kit conduz o agente pelos passos abaixo. O caminho completo é o de uma feature nova. Uma mudança pequena pega o atalho do Fluxo Express.

```mermaid
flowchart TD
    pedido["Pedido"] --> fluxo{"Que tipo de trabalho?"}
    fluxo -->|"mudança pequena"| express["Fluxo Express<br/>implementa e verifica na sessão"]
    fluxo -->|"fluxo completo"| board["Item no board<br/>vincular, criar ou seguir sem"]
    board -->|"feature nova"| spec["Spec com perguntas<br/>e revisão fria"]
    spec --> brainstorm["Discovery e brainstorm"]
    brainstorm --> design["Design técnico e<br/>plano em fases"]
    design --> impl["Implementar a fase"]
    board -->|"bug, refatoração ou testes"| impl
    impl --> review["Revisar e corrigir"]
    review --> testes["Testar<br/>unitários, E2E e navegador"]
    testes --> registro["Diário, board e horas<br/>em dia"]
    registro --> mais{"Falta alguma fase?"}
    mais -->|"sim"| impl
    mais -->|"não"| pr["PR e item no board<br/>pela política da equipe"]
    mais -.->|"opcional"| polir["Polimento<br/>lacunas e dívida técnica"]
    polir --> pr
    express --> pr
```

1. **Escolher o fluxo.** O [`start-workflow`](processes/start-workflow.md) pergunta o tipo de trabalho: feature nova, bug, follow-up, refatoração, testes, Express ou sessão livre. Se o pedido já deixa isso claro, ele segue direto.
2. **Ligar a tarefa ao board.** O [`create-work-item`](processes/create-work-item.md) pergunta se já existe um item, se é para criar um no padrão da equipe ou se o trabalho segue só com o diário local.
3. **Especificar com você.** Numa feature nova, o [`spec-builder`](processes/spec-builder.md) faz uma pergunta por vez e preenche o [modelo de spec](templates/spec-template.md). Na revisão fria, um leitor sem o histórico da conversa lê só a spec e aponta lacunas antes do plano. Se houver design no Figma, o [`figma-requirements`](processes/figma-requirements.md) levanta os requisitos antes.
4. **Planejar.** O agente estuda o código (discovery), discute as decisões com você (brainstorm) e escreve o design técnico e o plano de implementação em fases. Cada tarefa do plano segue o [modelo de story](templates/story.template.md), pronta para entregar a um subagente, um agente auxiliar com contexto próprio. Detalhes em [`docs/workflow.md`](docs/workflow.md).
5. **Implementar em fases.** Subagentes implementam as tarefas, em paralelo quando os arquivos não se cruzam. A cada fase, o agente anota no diário de implementação as decisões, o início e o fim, e atualiza o item no board e as horas durante a entrega, não no fim.
6. **Revisar e testar cada fase.** O [`phase-code-review`](processes/phase-code-review.md) compara a entrega com a spec e o plano, confere se a mudança ficou nos arquivos que a tarefa previa e roda lint, checagem de tipos e testes. Ele corrige o que está no escopo autorizado e traz o resto para você decidir. Em projeto web, o agente usa o Playwright para abrir a página no navegador, reproduzir um bug e conferir o resultado na tela, e escreve testes de ponta a ponta (E2E) pelo guia [`docs/e2e.md`](docs/e2e.md).
7. **Polir, se você quiser.** No fluxo Follow-up / Polimento, o agente retoma o que o relatório final deixou pendente, como lacunas, bugs, melhorias e dívida técnica, antes do PR.
8. **Abrir o PR.** O agente abre o PR com o link do item, segue o fluxo de revisão que a equipe registrou e lança as horas pelo [`timesync`](processes/timesync.md), que já traz 7pace e Clockify.

Commit, push, PR, merge, mudança de estado no board e registro de horas seguem a [política de automação](templates/project-reference.template.md#política-de-automação) do projeto. Para cada ação, ela diz quem faz: só a pessoa, o agente depois de confirmação ou o agente sozinho. No padrão do kit, o agente pede o seu sim antes de commit, push, PR e horas, e deixa com você o merge e a mudança de estado dos itens. A equipe ajusta cada linha.

No Fluxo Express, para uma mudança pequena e de baixo risco, o agente pula spec, design e plano: trabalha na própria sessão, roda as verificações e resume o que fez e o que não conseguiu verificar. Num bug, em vez de spec e design, o agente coleta informações, reproduz o problema, corrige com um teste que cobre o caso e escreve o post-mortem.

## O que a equipe ganha

- **Requisitos antes do código.** A spec, o design e o plano ficam escritos, no repositório ou na plataforma de documentação da equipe, pelo [`docs-target`](processes/docs-target.md). A revisão fria encontra lacunas antes da implementação.
- **"Pronto" com evidência.** Cada fase passa por revisão e testes, e o agente diz quais verificações rodou e quais não pôde rodar. Em projeto web, ele confere o resultado no navegador em vez de só escrever o código.
- **Histórico do trabalho.** O diário de implementação, o post-mortem de cada bug, o relatório final e os aprendizados guardam o que se decidiu e por quê.
- **Board e horas sem reconstrução.** O agente atualiza itens e horas durante a entrega, com os horários do diário, em vez de remontá-los de memória no fim.
- **O mesmo processo em qualquer ferramenta.** Os processos são arquivos Markdown que todas as ferramentas suportadas leem, e trocar de ferramenta não muda o fluxo. Ver [Filosofia](#filosofia-por-que-isto-é-portátil).

## Quanto custa em tokens

O Symbiote-AI consome bem mais tokens do que pedir o código direto ao agente. Antes da primeira linha de código, o agente lê o projeto e escreve discovery, brainstorm, spec, design técnico e plano. Cada subagente relê os documentos de referência, e cada fase passa por revisão e testes. O kit não mede esse consumo nem o registra por tarefa.

Para dosar o gasto:

- **Fluxo Express para mudança pequena.** Sem spec, design e plano formais e sem subagentes. Escolha pelo risco, pelo escopo e pela facilidade de reverter, não só pelo número de arquivos ([`start-workflow`](processes/start-workflow.md#express-vs-completo--como-escolher)).
- **Esforço e modelo pela tarefa.** O kit usa quatro níveis de esforço (`low`, `medium`, `high`, `max`), com `medium` como padrão, e só sugere subir quando o risco justifica. Um modelo mais econômico pode fazer a primeira passagem, e um mais capaz revisa e refina ([Passo 1.5](processes/start-workflow.md#passo-15--esforço-e-seleção-de-modelo)).
- **Revisão do tamanho do risco.** Uma mudança pequena e reversível se revisa na própria sessão. A revisão independente fica para o que tem alto impacto ([`phase-code-review`](processes/phase-code-review.md)).
- **Menos releitura.** Agrupe tarefas relacionadas num subagente só, cole o texto da tarefa no prompt em vez de mandar ler o plano inteiro e mantenha o discovery atualizado ([`docs/workflow.md`](docs/workflow.md#92-trade-off-de-tokens)).
- **Verificações rápidas primeiro.** Lint e checagem de tipos antes da suíte longa encurtam as idas e voltas de um subagente.

Numa mudança clara, fácil de verificar e de reverter, o Express basta. O fluxo completo é para escopo ambíguo, dependências entre fases, alto impacto ou decisões de design em aberto. Mais sobre essas escolhas em [Princípios](#princípios).

## Filosofia (por que isto é portátil)

- **Processos canônicos tool-neutral** em [`processes/`](processes/) — a fonte de verdade, independente de ferramenta.
- **Wrappers finos por ferramenta** que só apontam para os canônicos:
  - Antigravity / Gemini CLI / Codex → `.agents/skills/<name>/SKILL.md` + `AGENTS.md` / `GEMINI.md`
  - Claude Code → `.claude/skills/<name>/SKILL.md`
  - Cursor → `.cursor/rules/<name>.mdc`
  - VSCode + Copilot → `.github/copilot-instructions.md`
- **`ai-tools-matrix.md`** mapeia os nomes de tool-call de MCP entre as ferramentas.
- A [matriz de integrações](docs/integracoes.md) documenta como combinar provedores de board, repositório e outros serviços e quais operações foram verificadas.
- **Adaptadores opcionais** em [`adapters/`](adapters/README.md) isolam especializações de stack (`angular`, `react`), cloud (`cloudflare`, `aws`) e observabilidade (`opentelemetry`) fora do core neutro, acoplados seletivamente pela skill `simbiose`.
- **Placeholders** (`<AZURE_ORG>`, `<PROJECT_KEY>`, `<TEST_CMD>`, …) marcam tudo que é específico de projeto. A skill `simbiose` os preenche.

Ao trocar de ferramenta de IA ou de tracker, atualize os wrappers e a configuração do projeto conforme a integração escolhida.

## Começando

### Contribuir com uma mudança pequena

Abra um checkout do Symbiote-AI e peça à sua ferramenta de IA: "Use `start-workflow` no Fluxo Express para corrigir [problema]". Em seguida, revise o diff e rode a [validação local](#validação-local). O fluxo local usa Git, Python 3 e Bash e pode ser concluído sem configurar credenciais de projeto, integrações MCP ou arquivos `.env`. Antes de abrir um PR, leia o [`CONTRIBUTING.md`](CONTRIBUTING.md).

### Aplicar o kit a um projeto

Com o kit disponível na ferramenta de IA, invoque a skill **`simbiose`** (ex.: **`$simbiose`** no Codex, **`/simbiose`** no Claude Code, ou peça *"Use a skill simbiose"* no Antigravity e no Gemini CLI — no Gemini CLI, use `/skills list` para conferir se ela foi descoberta). Se estiver trabalhando em outro diretório, informe o caminho de destino. A skill detecta um projeto existente e propõe a adaptação (incluindo adaptadores compatíveis em `adapters/`), ou prepara a criação de um projeto novo. Quando o contexto for ambíguo, ela pergunta antes de começar.

Para disponibilizar as skills diretamente em um repositório existente, use o instalador do kit, que roda com Python 3 e mostra o plano antes de gravar. Na pasta do kit, rode:

```bash
python3 scripts/install-kit.py /caminho/do/projeto            # plano: não grava nada
python3 scripts/install-kit.py /caminho/do/projeto --aplicar  # copia só os arquivos novos
```

O plano lista, pelo nome, os arquivos novos, os que já existem iguais, os conflitos e as fusões pendentes. Com `--aplicar`, o instalador copia só os novos. Ele nunca sobrescreve nem apaga e não atualiza um kit já instalado. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, as instruções do Copilot, as configurações das ferramentas e o `.gitignore` do projeto ficam como estão, marcados para a fusão que o `simbiose` faz pelo procedimento `integrar`, com a sua aprovação. Os arquivos do próprio kit (README, guias de contribuição e de segurança, licença, NOTICE, CHANGELOG, `.gitignore`, CI, testes, `i18n/`, identidade visual e validador) não são instalados, e os adaptadores só entram quando escolhidos com `--adaptador`, por exemplo `--adaptador stacks/react`. Se a ferramenta de IA não conseguir gravar no projeto, rode o instalador você mesmo, num terminal, ou abra a ferramenta na pasta do projeto. Mais detalhes em [`scripts/README.md`](scripts/README.md).

Configure as integrações à medida que precisar delas. Para as que usam arquivos `.env`, parta dos `.env.example` e mantenha os segredos fora do Git. Use a skill de setup correspondente, como `setup-azure-mcp`, `setup-jira`, `setup-7pace` ou `setup-sonarqube-mcp`. Numa máquina nova, o `full-setup` instala ferramentas e plugins e configura só as integrações que o projeto declarou na referência do projeto. Quando nada estiver declarado, ele pergunta.

Comece a trabalhar com `start-workflow` e use o Fluxo Express para mudanças pequenas.

## Skills

| Skill | O que faz |
|---|---|
| `simbiose` | Aplica o kit a um projeto existente ou cria um projeto novo já integrado |
| `start-workflow` | Ponto de entrada de uma sessão: Feature, Bug, Follow-up, Refatoração, Testes, **Express**, Freestyle |
| `figma-requirements` | Levanta requisitos a partir de um design no **Figma** (MCP local ou online) |
| `spec-builder` | Constrói a especificação de uma feature a partir do template |
| `create-work-item` | Cria ou vincula item no board configurado no projeto |
| `phase-code-review` | Code review com análise e testes proporcionais ao risco, com correções quando autorizadas |
| `timesync` | Registra horas em uma ou mais ferramentas de controle de tempo configuradas no projeto |
| `docs-target` | Define se a doc vai pro repo ou pra plataforma externa (Confluence/Outline/Notion) |
| `setup-azure-mcp` / `setup-jira` | Configura o MCP do tracker (Azure DevOps ou Jira/Atlassian) |
| `setup-sonarqube-mcp` | Configura o MCP do SonarQube (via Docker) |
| `setup-7pace` | Configura a integração com 7pace |
| `full-setup` | Setup completo do ambiente numa máquina nova |

## Layout

```
Symbiote-AI/
├── README.md                     ← este arquivo (canônico pt-BR)
├── README.en.md                  ← versão em inglês do README
├── CHANGELOG.md                  ← histórico de versões e releases
├── SECURITY.md                   ← versões com correção e como relatar falha de segurança em privado
├── CONTRIBUTING.md               ← como contribuir com o kit: conversa, organização, verificação e revisão
├── LICENSE                       ← texto da Apache License 2.0
├── NOTICE                        ← aviso de copyright e licença
├── .gitignore                    ← deixa os .env fora do git (mantém os .env.example)
├── GUIA-DE-EXPANSAO.md           ← como trocar ferramentas e criar skills ou adaptadores
├── ai-tools-matrix.md            ← mapeamento de tool-calls por ferramenta de IA
├── AGENTS.md                     ← catálogo e instruções para Codex / Antigravity / Gemini CLI
├── GEMINI.md                     ← ponto de entrada enxuto para Gemini CLI / Antigravity
├── .agents/
│   └── skills/<skill>/SKILL.md   ← padrão aberto Agent Skills (Antigravity, Gemini CLI, Codex)
├── .github/
│   ├── copilot-instructions.md   ← wrapper VSCode + Copilot
│   └── workflows/ci.yml          ← validação automática em Linux e macOS
├── .claude/                      ← Claude Code: skills, integrações, settings
│   ├── PROJECT_REFERENCE.md      ← referência do projeto (modelo a preencher)
│   ├── settings.json             ← permissões
│   ├── skills/<skill>/SKILL.md
│   └── integrations/
│       └── timetracking/         ← wrapper 7pace+Clockify (com .env.example, sem .env)
├── .cursor/
│   ├── settings.json             ← preferências mínimas do editor (formatação/lint ficam a cargo do projeto)
│   └── rules/<skill>.mdc         ← wrappers Cursor (+ PROJECT-REFERENCE-md.mdc)
├── processes/                    ← PROCESSOS CANÔNICOS (fonte de verdade)
├── adapters/                     ← adaptadores opcionais (stacks/angular, stacks/react, cloud/cloudflare, cloud/aws, observability/opentelemetry)
├── i18n/                         ← manifesto multilíngue (i18n.json) e guias traduzidos (ex.: en/)
├── templates/                    ← spec-template, story.template, project-reference (template), convencoes-work-items.exemplo
├── docs/                         ← workflow, discovery (modelo a preencher), e2e, integracoes, processo-work-items, aprendizados
├── scripts/                      ← validador (`validate-kit.py`), instalador (`install-kit.py` e `install-manifest.json`), checagem de escopo (`check-scope.py`) e timesync (`time-entry-interval.py`, `sync-7pace.sh`, `setup-7pace.*`)
└── tests/                        ← testes automatizados do validador, do instalador, da checagem de escopo, dos adaptadores, do i18n e dos scripts de timesync
```

## Ferramentas e integrações

- **Ferramentas de IA:** suporte nativo para **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor** e **VSCode + Copilot** (via wrappers + `ai-tools-matrix.md`). Outras ferramentas entram pela Receita E do `GUIA-DE-EXPANSAO.md`.
- **Tracker / Board:** Azure DevOps, Jira/Atlassian (`setup-jira`) ou o board configurado em `.claude/PROJECT_REFERENCE.md` (ver [`docs/integracoes.md`](docs/integracoes.md); projetos sem board podem operar localmente via diário).
- **Qualidade:** análise estática local, como [SonarJS via ESLint](https://github.com/SonarSource/SonarJS/blob/master/packages/analysis/src/jsts/rules/README.md) em JS/TS, com SonarQube via MCP quando já configurado.
- **Time tracking:** 7pace e Clockify (timestamps ISO 8601 com fuso explícito normalizados para UTC), adaptável a **Toggl/Harvest** conforme as instruções do `GUIA-DE-EXPANSAO.md`.
- **Documentação:** no repo **ou** externa (Confluence/Outline/Notion) via `docs-target` — para PRs limpos.
- **Design:** Figma via MCP (local Dev Mode ou hospedado) na `figma-requirements`.
- **Browser/visual:** Playwright MCP (validação visual e E2E).
- **Superpowers** (https://github.com/obra/superpowers): pacote multi-plataforma de skills de processo (brainstorming, TDD, debugging, code review) usado pelos canônicos.

## Validação local

Para validar paridade de wrappers, links internos, scripts shell, adaptadores, contagem de H2/links recíprocos em `i18n/`, a classificação de cada arquivo na lista de instalação (`scripts/install-manifest.json`) e testes unitários:

```bash
python3 -B scripts/validate-kit.py
python3 -B -m unittest discover -s tests -v
```

## Segurança

Para relatar uma falha de segurança em privado, siga o [`SECURITY.md`](SECURITY.md). Não ponha detalhes da falha numa issue pública.

- **Nenhum segredo** vai no kit. Tokens vêm de variáveis de ambiente / secret managers; os `.env` ficam fora do pacote — use os `.env.example`.
- O kit não traz hook de segredos. Se quiser bloquear a leitura de arquivos com segredos detectados, instale o hook do CLI da SonarSource no seu projeto (ver *Componentes opcionais de terceiros*).
- Os scripts de timesync leem o token de variáveis de ambiente, carregadas do Keychain, de um gerenciador de senhas (1Password, Bitwarden ou outro) ou de um arquivo local (ver `setup-7pace`), e não o mostram na saída. O token fica no ambiente que a ferramenta de IA herda: ver "O que este setup garante e o que não garante" no `setup-7pace`.

## Princípios

O kit embute lições de desenvolvimento assistido por IA "agressivo" — ver [`docs/aprendizados.md`](docs/aprendizados.md) e a seção *Princípios* em [`processes/start-workflow.md`](processes/start-workflow.md). Resumo: editar docs via orquestrador; esforço configurável (`low`/`medium`/`high`/`max`) e combinação de modelos por complexidade; revisão proporcional ao risco, com correções autorizadas; isolar execuções/revisões concorrentes nos mesmos arquivos; verificações rápidas antes de suítes longas; porte do fluxo conforme risco e escopo; tracker e diário proporcionais à entrega.

## Expandindo

Para trocar Azure DevOps por Jira, 7pace por Toggl, repo por Confluence, adicionar uma nova ferramenta de IA, criar um adaptador de stack/cloud/observabilidade ou contribuir com um novo idioma: ver [`GUIA-DE-EXPANSAO.md`](GUIA-DE-EXPANSAO.md), [`adapters/README.md`](adapters/README.md) e [`i18n/README.md`](i18n/README.md). A skill `simbiose` automatiza a maior parte dessas escolhas.

## Metodologias relacionadas (prior art)

Este kit é uma síntese leve e neutra de ferramenta. Ele se inspira em — e combina bem com — métodos maiores:

- **[Superpowers](https://github.com/obra/superpowers)** — pacote multi-plataforma de skills de processo (brainstorming, TDD, debugging, planning, code review). Os processos canônicos invocam `superpowers:*` diretamente.
- **[BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)** (MIT) — framework agêntico de dev ágil com planejamento *scale-adaptive* e agentes especializados. O kit já incorpora seus pilares: porte de fluxo por complexidade (Express vs Completo + roteamento de esforço/modelo) e **task com contexto embutido** ([`templates/story.template.md`](templates/story.template.md), inspirado no *story-file* do BMAD). Combinação útil: faça o planejamento pesado nas *web bundles* do BMAD (Gemini/ChatGPT) e traga os artefatos para o `spec-builder`.
- **Spec-workflow (kfc)**: fluxo de spec orientado a documentos (requirements, design, tasks), com subagentes da extensão Kiro for Claude Code. Não vem no kit; ver *Componentes opcionais de terceiros*.

> O kit reúne procedimentos em Markdown, adaptadores opcionais e scripts, adaptáveis via `simbiose`. Ver também [`CHANGELOG.md`](CHANGELOG.md).

## Componentes opcionais de terceiros (não incluídos)

Estes componentes não vêm no kit, porque têm licença própria. Instale à parte se quiser usá-los:

- **Kiro for Claude Code** (https://github.com/notdp/kiro-for-cc), licença AGPL-3.0: traz os agentes de spec "kfc" e o fluxo de spec orientado a documentos.
- **Hook de segredos do CLI da SonarSource** (https://github.com/SonarSource/sonarqube-cli), licença LGPL-3.0: bloqueia a leitura de arquivos com segredos detectados. Para ter o hook, rode no seu projeto o comando de integração do CLI `sonar` (ver a documentação do repositório).

## Agradecimentos

Quatro ideias do kit foram vistas reunidas no projeto [chassi](https://github.com/luizreverso/chassi): o instalador que não sobrescreve arquivo existente, a revisão fria da spec, a política de automação explícita e a checagem de desvio de escopo do diff. A revisão fria e a checagem de desvio de escopo vêm, por sua vez, do padrão Elephant-Goldfish, publicado em [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model). Tudo no Symbiote-AI foi escrito do zero, sem copiar código nem texto desses projetos.

## Licença

Apache License 2.0. Ver [`LICENSE`](LICENSE) e [`NOTICE`](NOTICE).

