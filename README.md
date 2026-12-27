# Symbiote-AI

> **Idioma:** **Português (Brasil)** *(canônico)* · [English](README.en.md) — veja [`i18n/`](i18n/README.md) para contribuir com outros idiomas.

![Identidade visual do Symbiote-AI. Ferrofluido preto envolve um núcleo facetado, e os espaços entre os dois sugerem um S na versão plana.](docs/brand/symbiote-ai.png)

O Symbiote-AI é um kit para equipes que programam com agentes de IA. Ele faz o agente cuidar também do que fica em volta do código: levantar requisitos com você, documentar, revisar, testar, manter o board e as horas em dia e abrir o PR, sempre pelas regras de automação da sua equipe.

Funciona em projetos novos ou existentes, nativamente com **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor** e **VSCode + Copilot**, e usa o [Superpowers](https://github.com/obra/superpowers), um pacote de skills instalado à parte. O fluxo completo gasta bem mais tokens do que pedir o código direto ([custo](#quanto-custa-em-tokens)). Para testar, vá a [Experimente](#experimente).

> O kit é um conjunto de processos em Markdown que o agente lê e segue, com invólucros finos para cada ferramenta de IA, um validador de consistência e scripts de apoio. O core é **neutro de stack**, os dados específicos de projeto usam **placeholders** (`<...>`) e especializações por tecnologia vivem como **adaptadores opcionais** em [`adapters/`](adapters/README.md).

## O que a equipe ganha

- **"Pronto" com evidência.** O agente diz que terminou e, no teste, não funciona? Aqui cada fase passa por revisão e testes, e o agente mostra o que verificou e o que não pôde verificar.
- **Requisitos antes do código.** Spec, design e plano ficam escritos, e um leitor sem o histórico da conversa revisa a spec.
- **Histórico do trabalho.** Diário, post-mortem do fluxo de bug, relatório final e aprendizados guardam o porquê das decisões.
- **Board e horas em dia.** Quando o projeto usa, o agente cuida dos dois a cada fase, pela política de automação da equipe.

## Do pedido ao PR

Você chama só a skill `start-workflow` (`/start-workflow` no Claude Code), e ela aciona as outras.

```mermaid
flowchart TD
    pedido["Seu pedido"]
    tipo{"Que tipo de trabalho?"}
    express["Fluxo Express<br/>feito e verificado na própria sessão"]
    bug["Reproduzir, corrigir com teste<br/>e escrever post-mortem"]
    spec["Spec, design técnico e plano<br/>feitos com as suas respostas"]
    subgraph fases["Para cada fase do plano"]
        direction LR
        impl["Implementar"] --> revisar["Revisar e testar"] --> registro["Diário, board e horas"]
    end
    polir["Polimento<br/>em nova sessão"]
    pr["PR e item no board<br/>pela política da equipe"]
    pedido --> tipo
    tipo -->|"mudança pequena"| express
    tipo -->|"bug"| bug
    tipo -->|"feature nova"| spec
    tipo -->|"refatoração ou testes"| fases
    spec --> fases
    fases --> pr
    fases -.->|"opcional"| polir
    polir --> pr
    bug --> pr
    express -.->|"se houver PR"| pr
```

1. **Escolher o fluxo.** O [`start-workflow`](processes/start-workflow.md) define com você o tipo de trabalho. Mudança pequena e de baixo risco vai pelo Fluxo Express.
2. **Ligar a tarefa ao board.** O [`create-work-item`](processes/create-work-item.md) vincula um item existente, cria um novo ou segue sem item.
3. **Especificar com você.** Numa feature nova, o [`spec-builder`](processes/spec-builder.md) monta a spec, uma pergunta por vez. Num bug, o agente reproduz o problema, corrige com teste e escreve o post-mortem.
4. **Planejar.** O agente estuda o código (discovery), discute decisões com você (brainstorm) e escreve o design técnico e o [plano em fases](docs/workflow.md#3-etapas-do-processo).
5. **Implementar em fases.** [Subagentes](docs/workflow.md#4-implementação-com-subagentes), quando a ferramenta tem, implementam as tarefas, em paralelo quando possível. O agente atualiza o diário a cada fase.
6. **Revisar cada fase.** O [`phase-code-review`](processes/phase-code-review.md) roda lint e testes, corrige o que está no escopo e traz o resto para você. Em projeto web com o Playwright MCP, o agente confere no navegador as mudanças que aparecem na tela.
7. **Polir, se você quiser.** Numa sessão nova, o agente retoma o que o relatório final deixou pendente ([Follow-up / Polimento](processes/start-workflow.md#fluxo-c-follow-up--polimento)).
8. **Abrir o PR.** O agente abre o PR com o link do item. Se o projeto registra horas, o [`timesync`](processes/timesync.md) lança as que faltam.

Por padrão, o agente pede confirmação antes de commit, push, PR e lançamento de horas, e deixa com você mesclar, publicar, apagar e mudar o estado dos itens. A equipe ajusta isso na [política de automação](templates/project-reference.template.md#política-de-automação) do projeto.

## Quanto custa em tokens

Escrever spec, design e plano, e revisar e testar cada fase, gasta bem mais tokens do que pedir o código direto. O kit pode registrar, se você habilitar, os tokens que a ferramenta informa por fase e por tarefa. Quando não houver um número atribuível à tarefa, o registro fica como `não medido`, o que é comum em sessões interativas do Claude Code sem telemetria. Veja [como habilitar e registrar](docs/workflow.md#74-registro-de-tokens).

Para dosar o gasto:

- **Fluxo Express** para mudança pequena, de baixo risco e fácil de reverter ([como escolher](processes/start-workflow.md#express-vs-completo--como-escolher)).
- **Esforço pela tarefa:** `low` no trabalho mecânico, `high` ou `max` só quando o risco justifica ([Passo 1.5](processes/start-workflow.md#passo-15--esforço-e-seleção-de-modelo)).
- **Revisão independente** só no que tem alto impacto ([`phase-code-review`](processes/phase-code-review.md)).
- **Polimento** opcional, só quando faltar algo ([Follow-up / Polimento](processes/start-workflow.md#fluxo-c-follow-up--polimento)).
- **`ultracode`**, opcional e só no Claude Code, gasta muito mais tokens ([`start-workflow`](processes/start-workflow.md#claude-code--sugerir-ultracode-em-alta-complexidade)).

Os processos também orientam o agente a economizar tokens ([`docs/workflow.md`](docs/workflow.md#92-trade-off-de-tokens)).

## Experimente

1. Clone o kit: `git clone https://github.com/Ghostavio/Symbiote-AI.git`.
2. Abra a ferramenta na pasta do kit e chame a skill `simbiose` (`/simbiose` no Claude Code) com o caminho do seu projeto. Ela mostra o plano e só grava depois da sua aprovação.
3. Abra a ferramenta no seu projeto e comece por uma mudança pequena: "Use `start-workflow` no Fluxo Express para [mudança]". O Express roda sem credenciais, MCPs ou setup global.
4. Para os fluxos completos, instale o Superpowers na sua ferramenta de IA, porque eles usam as skills dele. No Claude Code, rode `/plugin install superpowers@claude-plugins-official`. Para as outras ferramentas, veja o [`full-setup`](processes/full-setup.md).

O passo a passo completo, com o instalador e as integrações, está em [Começando](#começando).

## Filosofia (por que isto é portátil)

- **Processos canônicos tool-neutral** em [`processes/`](processes/) — a fonte de verdade, independente de ferramenta.
- **Wrappers finos por ferramenta** que só apontam para os canônicos:
  - Antigravity / Gemini CLI / Codex → `.agents/skills/<name>/SKILL.md` + `AGENTS.md` / `GEMINI.md`
  - Claude Code → `.claude/skills/<name>/SKILL.md`
  - Cursor → `.cursor/rules/<name>.mdc`
  - VSCode + Copilot → `.github/copilot-instructions.md`
- **`ai-tools-matrix.md`** mapeia os nomes de tool-call de MCP entre as ferramentas.
- A [matriz de integrações](docs/integracoes.md) documenta como combinar provedores de board, repositório e outros serviços e quais operações foram verificadas.
- **Adaptadores opcionais** em [`adapters/`](adapters/README.md) isolam especializações de stack (`angular`, `react`, `laravel`, `svelte`, `dotnet`), cloud (`cloudflare`, `aws`) e observabilidade (`opentelemetry`) fora do core neutro, acoplados seletivamente pela skill `simbiose`.
- **Placeholders** (`<AZURE_ORG>`, `<PROJECT_KEY>`, `<TEST_CMD>`, …) marcam tudo que é específico de projeto. A skill `simbiose` os preenche.

Ao trocar de ferramenta de IA ou de tracker, atualize os wrappers e a configuração do projeto conforme a integração escolhida.

## Começando

### Contribuir com uma mudança pequena

Abra um checkout do Symbiote-AI e peça à sua ferramenta de IA: "Use `start-workflow` no Fluxo Express para corrigir [problema]". Em seguida, revise o diff e rode a [validação local](#validação-local). O fluxo local usa Git, Python 3 e Bash e pode ser concluído sem configurar credenciais de projeto, integrações MCP ou arquivos `.env`. Antes de abrir um PR, leia o [`CONTRIBUTING.md`](CONTRIBUTING.md).

### Aplicar o kit a um projeto

Com o kit disponível na ferramenta de IA, invoque a skill **`simbiose`** (ex.: **`$simbiose`** no Codex, **`/simbiose`** no Claude Code, ou peça *"Use a skill simbiose"* no Antigravity e no Gemini CLI — no Gemini CLI, use `/skills list` para conferir se ela foi descoberta). Se estiver trabalhando em outro diretório, informe o caminho de destino. A skill detecta um projeto existente e propõe a adaptação (incluindo adaptadores compatíveis em `adapters/`), ou prepara a criação de um projeto novo. Quando o contexto for ambíguo, ela pergunta antes de começar.

Para disponibilizar as skills diretamente em um repositório existente, use o instalador do kit, que roda com Python 3 e mostra o plano antes de gravar. Num kit clonado com Git, o instalador precisa do Git no PATH e de um clone que o comando `git ls-files` consiga ler. Num kit baixado em ZIP, basta o Python. Na pasta do kit, rode:

```bash
python3 scripts/install-kit.py /caminho/do/projeto            # plano: não grava nada
python3 scripts/install-kit.py /caminho/do/projeto --aplicar  # copia só os arquivos novos e grava o registro
```

O plano lista, pelo nome, os arquivos novos, os que já existem iguais, os conflitos e as fusões pendentes. Com `--aplicar`, o instalador copia só os novos e grava em `.symbiote-ai/instalacao.json` o registro do que instalou, com o hash de cada arquivo; versione esse arquivo com o projeto. Ele nunca apaga e, sem `--atualizar`, nunca troca um arquivo que já existe no projeto: fora o próprio registro, que ele regrava quando muda, só copia os novos. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, as instruções do Copilot, as configurações das ferramentas e o `.gitignore` do projeto ficam como estão, marcados para a fusão que o `simbiose` faz pelo procedimento `integrar`, com a sua aprovação. Os arquivos do próprio kit (README, guias de contribuição e de segurança, licença, NOTICE, CHANGELOG, `.gitignore`, os manifestos do plugin do Claude Code em `.claude-plugin/`, CI, testes, `i18n/`, identidade visual, as páginas do Wiki em `wiki/` e o conferidor delas, validador, o próprio instalador, o `install.sh` e a lista de instalação) não são instalados, e os adaptadores só entram quando escolhidos com `--adaptador`, por exemplo `--adaptador stacks/react`. Se a ferramenta de IA não conseguir gravar no projeto, rode o instalador você mesmo, num terminal, ou abra a ferramenta na pasta do projeto. Mais detalhes em [`scripts/README.md`](scripts/README.md).

Para não clonar o kit você mesmo, use a instalação de uma linha. Ela deixa uma versão lançada do kit na máquina e roda esse mesmo instalador no projeto. O script roda com `sh` em Linux e macOS e precisa do Git e do Python 3. O primeiro comando, o do bloco abaixo, só mostra o plano e não grava nada no projeto. Depois do plano, o script mostra o comando pronto para aplicar. O que o script faz e a trava por commit estão em [Instalação de uma linha (`install.sh`)](scripts/README.md#instalação-de-uma-linha-installsh).

```bash
# Plano: deixa o kit na máquina e mostra o que faria, sem gravar nada no projeto
curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh -s -- /caminho/do/projeto
```

Configure as integrações à medida que precisar delas. Para as que usam arquivos `.env`, parta dos `.env.example` e mantenha os segredos fora do Git. Use a skill de setup correspondente, como `setup-azure-mcp`, `setup-jira`, `setup-7pace` ou `setup-sonarqube-mcp`. Numa máquina nova, o `full-setup` instala ferramentas e plugins e configura só as integrações que o projeto declarou na referência do projeto. Quando nada estiver declarado, ele pergunta.

Comece a trabalhar com `start-workflow` e use o Fluxo Express para mudanças pequenas.

### Instalar pelo marketplace do Claude Code

No Claude Code, adicione o marketplace do próprio projeto e instale o plugin:

```text
/plugin marketplace add Ghostavio/Symbiote-AI
/plugin install symbiote-ai@symbiote-ai
```

Rode `/reload-plugins` para carregar o plugin. Ele traz uma skill só, `/symbiote-ai:simbiose`. Use-a no projeto de destino para planejar a integração com a cópia do kit que acompanha o plugin. A integração só grava no projeto depois da aprovação do plano.

O `/plugin install` deixa o plugin ativo em todos os projetos da máquina. Para instalar só num repositório, rode num terminal, na pasta dele, `claude plugin install symbiote-ai@symbiote-ai --scope project`. Com `--scope local` no lugar, a escolha fica só na sua máquina.

Depois da integração, o projeto tem as próprias skills, adaptadas a ele, e são elas que você usa. Nesse projeto, o plugin não é mais necessário. Se você o instalou só para esse repositório, tire-o com `claude plugin uninstall symbiote-ai@symbiote-ai --scope project`, na pasta dele, ou com `--scope local`, se foi essa a escolha. Instalado para todos os projetos, ele sai de todos com `claude plugin uninstall symbiote-ai@symbiote-ai`.

O marketplace aponta para a versão lançada mais nova do kit, uma tag de versão, como o `install.sh`, e não para a `main`. Uma versão nova chega ao plugin quando você atualiza o marketplace e o plugin, com os comandos a seguir. Por padrão, o Claude Code não atualiza sozinho um marketplace de terceiros como este. Para atualizar o plugin, rode `/plugin marketplace update symbiote-ai` no Claude Code e, em seguida, `claude plugin update symbiote-ai@symbiote-ai` num terminal. Reinicie o Claude Code para a atualização valer. A cópia do plugin que o Claude Code guarda tem o kit inteiro, mas não o histórico do Git. Por isso, para atualizar os arquivos de um projeto já integrado, use um clone do kit com histórico e siga [Atualizar um projeto que já tem o kit](#atualizar-um-projeto-que-já-tem-o-kit).

### Atualizar um projeto que já tem o kit

Para levar uma versão nova do kit a um projeto que já o tem, atualize a pasta do kit e, nela, rode:

```bash
python3 scripts/install-kit.py /caminho/do/projeto --atualizar            # plano da atualização: não grava nada
python3 scripts/install-kit.py /caminho/do/projeto --atualizar --aplicar  # copia os novos e troca o que o projeto não mexeu
```

O instalador troca só os arquivos que o projeto não mexeu, provados pelo registro, conferido com as versões que o kit publicou, ou, num projeto sem registro, por uma dessas versões, lidas no histórico do git do kit. Os que o projeto mexeu aparecem como conflito, e as instruções e configurações que o projeto personaliza continuam como fusão pendente: o `simbiose` os funde pelo procedimento `integrar`, com a sua aprovação. Nada é apagado. Um arquivo que o projeto tirou não volta, mesmo que saia do kit e volte numa versão seguinte. Use um clone do kit com histórico. Num kit baixado em zip ou num clone raso ou parcial, o registro não pode ser conferido e, sozinho, não troca nenhum arquivo: o que só ele prova fica como conflito. Se você conferiu o registro pelo histórico do git do projeto, `--confiar-no-registro` o aceita como única prova. Com um kit mais antigo ou de outro ramo que o que gravou o registro, o instalador não grava nada, com ou sem `--atualizar`: use um kit que tenha o commit do registro. Um kit sem histórico também não apaga esse commit do registro. Se esse commit foi reescrito e não existe em kit nenhum, veja a saída em [O kit diante do registro](scripts/README.md#o-kit-diante-do-registro). Com registro, a atualização usa os adaptadores dele. Sem registro, o instalador não os escolhe sozinho: o plano mostra os adaptadores do kit que o projeto já tem, e você acrescenta um `--adaptador` para cada um, como `--adaptador stacks/react`. Mais detalhes em [O modo de atualizar](scripts/README.md#o-modo-de-atualizar).

## Skills

| Skill | O que faz |
|---|---|
| `simbiose` | Aplica o kit a um projeto existente ou cria um projeto novo já integrado |
| `start-workflow` | Ponto de entrada de uma sessão: Feature, Bug, Follow-up, Refatoração, Testes, **Express**, Freestyle |
| `figma-requirements` | Levanta requisitos a partir de um design no **Figma** (MCP local ou online) |
| `spec-builder` | Constrói a especificação de uma feature a partir do template |
| `create-work-item` | Cria ou vincula item no board configurado no projeto |
| `phase-code-review` | Code review com análise e testes proporcionais ao risco, com correções quando autorizadas |
| `equipe-de-agentes` | Organiza vários agentes de IA no mesmo repositório: papéis, canal, votos e fila de merge |
| `conselho` | Compara caminhos técnicos: respostas independentes, uma volta de debate e registro da decisão |
| `timesync` | Registra horas em uma ou mais ferramentas de controle de tempo configuradas no projeto |
| `docs-target` | Define se a doc vai pro repo ou pra plataforma externa (Confluence/Outline/Notion) |
| `setup-azure-mcp` / `setup-jira` / `setup-linear` / `setup-github-projects` | Configura o tracker/board (Azure DevOps, Jira/Atlassian, Linear ou GitHub Projects/Issues) |
| `setup-bitbucket-mcp` / `setup-gitlab-mcp` | Configura host Git, revisão de PR/MR e CI no Bitbucket Cloud (Atlassian Rovo MCP) ou GitLab.com/Self-Managed (MCP oficial, `glab` ou REST) |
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
├── install.sh                    ← instalação de uma linha: deixa uma versão lançada do kit na máquina e roda o instalador
├── GUIA-DE-EXPANSAO.md           ← como trocar ferramentas e criar skills ou adaptadores
├── ai-tools-matrix.md            ← mapeamento de tool-calls por ferramenta de IA
├── AGENTS.md                     ← catálogo e instruções para Codex / Antigravity / Gemini CLI
├── GEMINI.md                     ← ponto de entrada enxuto para Gemini CLI / Antigravity
├── .agents/
│   └── skills/<skill>/SKILL.md   ← padrão aberto Agent Skills (Antigravity, Gemini CLI, Codex)
├── .github/
│   ├── copilot-instructions.md   ← wrapper VSCode + Copilot
│   ├── workflows/ci.yml          ← validação automática em Linux e macOS
│   └── workflows/wiki.yml        ← copia a pasta wiki/ para o Wiki do GitHub depois do merge na main
├── .claude/                      ← Claude Code: skills, integrações, settings
│   ├── PROJECT_REFERENCE.md      ← referência do projeto (modelo a preencher)
│   ├── settings.json             ← permissões
│   ├── skills/<skill>/SKILL.md
│   └── integrations/
│       └── timetracking/         ← wrapper 7pace+Clockify (com .env.example, sem .env)
├── .claude-plugin/               ← manifestos do plugin e do marketplace do Claude Code
├── .cursor/
│   ├── settings.json             ← preferências mínimas do editor (formatação/lint ficam a cargo do projeto)
│   └── rules/<skill>.mdc         ← wrappers Cursor (+ PROJECT-REFERENCE-md.mdc)
├── processes/                    ← PROCESSOS CANÔNICOS (fonte de verdade)
├── adapters/                     ← adaptadores opcionais (stacks/angular, stacks/react, stacks/laravel, stacks/svelte, stacks/dotnet, cloud/cloudflare, cloud/aws, observability/opentelemetry)
├── i18n/                         ← manifesto multilíngue (i18n.json) e guias traduzidos (ex.: en/)
├── templates/                    ← spec-template, story.template, project-reference (template), convencoes-work-items.exemplo
├── docs/                         ← workflow, discovery (modelo a preencher), e2e, integracoes, processo-work-items, aprendizados, equipe-de-agentes
├── wiki/                         ← fonte das páginas do Wiki do GitHub, revisadas por PR (o Wiki é só um espelho)
├── scripts/                      ← validador (`validate-kit.py`), instalador (`install-kit.py` e `install-manifest.json`), checagem de escopo (`check-scope.py`), canal entre agentes (`agent-channel.py`), conferidor do Wiki (`check-wiki.py`) e timesync (`time-entry-interval.py`, `sync-7pace.sh`, `setup-7pace.*`)
└── tests/                        ← testes automatizados do validador, do instalador, da checagem de escopo, do canal entre agentes, do conferidor e do workflow do Wiki, dos adaptadores, do i18n e dos scripts de timesync
```

## Ferramentas e integrações

- **Ferramentas de IA:** suporte nativo para **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor** e **VSCode + Copilot** (via wrappers + `ai-tools-matrix.md`). Outras ferramentas entram pela Receita E do `GUIA-DE-EXPANSAO.md`.
- **Git, revisão e CI:** GitHub (`gh`), Bitbucket Cloud (`setup-bitbucket-mcp` via Atlassian Rovo MCP v2, mesmo provedor de Jira e Confluence), GitLab.com e GitLab Self-Managed (`setup-gitlab-mcp` via MCP oficial, `glab` ou REST) e Azure Repos (`setup-azure-mcp`) — ver [`docs/integracoes.md`](docs/integracoes.md).
- **Tracker / Board:** Azure DevOps (`setup-azure-mcp`), Jira/Atlassian (`setup-jira`), Linear (`setup-linear`), GitHub Projects/Issues (`setup-github-projects`) ou outro board configurado em `.claude/PROJECT_REFERENCE.md` (ver [`docs/integracoes.md`](docs/integracoes.md); projetos sem board podem operar localmente via diário).
- **Qualidade:** análise estática local, como [SonarJS via ESLint](https://github.com/SonarSource/SonarJS/blob/master/packages/analysis/src/jsts/rules/README.md) em JS/TS, com SonarQube via MCP quando já configurado.
- **Time tracking:** 7pace e Clockify (timestamps ISO 8601 com fuso explícito normalizados para UTC), adaptável a **Toggl/Harvest** conforme as instruções do `GUIA-DE-EXPANSAO.md`.
- **Documentação:** no repo **ou** externa (Confluence/Outline/Notion) via `docs-target` — para PRs limpos.
- **Design:** Figma via MCP (local Dev Mode ou hospedado) na `figma-requirements`.
- **Browser/visual:** Playwright MCP (validação visual e E2E).
- **Superpowers** (https://github.com/obra/superpowers): pacote multi-plataforma de skills de processo (brainstorming, TDD, debugging, code review) usado pelos canônicos.

## Validação local

Para validar paridade de wrappers, links internos, scripts shell, adaptadores (incluindo a portabilidade de links em `files.skills`), contagem de H2/links recíprocos em `i18n/`, a classificação de cada arquivo na lista de instalação (`scripts/install-manifest.json`), a consistência de versão de release (`--release-tag vX.Y.Z`) e testes unitários:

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
- **[council](https://github.com/t3dotgg/tstack/blob/main/skills/council/SKILL.md)**, do repositório `t3dotgg/tstack` (MIT): skill em que três modelos de fornecedores diferentes revisam em rodadas. O processo [`conselho`](processes/conselho.md) adapta parte das ideias dela, com texto próprio.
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

