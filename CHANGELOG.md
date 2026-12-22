# Changelog

Todas as mudanças relevantes do **Symbiote-AI** são registradas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto adota [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.6.0] — 2026-12-21

### Adicionado
- **Adaptador de stack .NET (`adapters/stacks/dotnet/`):** convenções para ASP.NET Core Web API, checklist para o `phase-code-review`, preset de editor para C# e quatro skills opcionais (`dotnet-gen-entity`, `dotnet-gen-controller`, `dotnet-gen-service` e `dotnet-gen-test`), que só entram no projeto quando o adaptador é acoplado. O `integrar` passa a detectar projetos .NET (#59, #64).

### Alterado
- **Nomes de chamadas MCP em dia:** a matriz de ferramentas e os processos usam os nomes atuais do MCP do Azure DevOps (uma ferramenta por assunto, com o parâmetro `action`), do Atlassian Rovo MCP v2 e do MCP do Figma. Quem usa o MCP do Azure DevOps numa versão anterior à 2.9.0 atualiza o servidor. O `setup-jira` configura o endpoint `/v2/mcp`; quem usa o v1 troca o endereço e autentica de novo. A matriz avisa que `analyze_code_snippet`, do SonarQube, está depreciada (#61).
- **Matriz e setups em dia com as ferramentas:** a matriz registra os subagentes nativos de Gemini CLI, Codex, Cursor e VS Code + Copilot, o `AGENTS.md` e as Agent Skills no Copilot e no Cursor, e a instalação do Superpowers no Antigravity. O servidor local do Figma passa a `/mcp`, por Streamable HTTP: quem o registrou em `/sse` troca o registro. O exemplo do SonarQube no `phase-code-review` passa `language` e `scope` como texto, o `AGENTS.md` cita a imagem `sonarsource/sonarqube-mcp`, e o `setup-azure-mcp` fala do servidor remoto que a Microsoft recomenda (#63).
- **Instalador lê só o clone do kit:** o `install-kit.py` e o `install.sh` tiram do ambiente mais seis variáveis do git antes de chamar o git (`GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_GRAFT_FILE`, `GIT_SHALLOW_FILE`, `GIT_CONFIG`, `GIT_CONFIG_PARAMETERS` e `GIT_CONFIG_COUNT`) e leem o estado do histórico e a origin só na configuração do próprio clone; o `install.sh` busca as versões pelo endereço de `SYMBIOTE_AI_REPO`. Quem passava proxy, certificado ou `insteadOf` ao `install.sh` por `GIT_CONFIG_COUNT` ou `GIT_CONFIG_PARAMETERS` passa a defini-los na configuração global do git; quando o clone ou a busca falha, o script diz isso (#53).
- **Checagem de escopo lê só o repositório conferido:** o `check-scope.py` tira do ambiente as mesmas variáveis do git que o instalador. Quem passava configuração por `GIT_CONFIG_COUNT` ou `GIT_CONFIG_PARAMETERS`, como o `safe.directory` num contêiner, passa a defini-la na configuração global do git. Nos exemplos do `phase-code-review`, a base da fase é o hash do commit, e o log da suíte vai para um arquivo criado pelo `mktemp` (#58).
- **Lista de comandos liberados do Claude Code:** o `.claude/settings.json` do kit passa a liberar só o `git status` e deixa de liberar explicitamente `git diff` e `git log`. Um projeto que já tem o arquivo o mantém: para adotar a lista nova, funda à mão a diferença que o modo de atualizar mostra (#55).
- **Texto por arquivo na checagem de escopo, nas horas e na consulta WIQL:** os exemplos do `check-scope.py --secao`, do `--description` dos scripts de horas e do `az boards query --wiql` leem o texto de arquivos gravados pela ferramenta de edição numa pasta criada por `mktemp -d` e só rodam se o arquivo existe e tem texto; na retomada do timesync, a descrição da sessão original é gravada de novo antes da limpeza (#54).
- **Referência do projeto mais direta:** o modelo `.claude/PROJECT_REFERENCE.md` e o template dele deixam de abrir com uma ordem em maiúsculas e de repetir regras. O aviso do topo diz quando ler o arquivo e por quê, e a seção "Antes de agir" fica só com a regra que manda seguir a política de automação. A política não muda (#56).
- **Regras com o motivo, sem maiúsculas:** os processos `integrar`, `simbiose`, `full-setup` e `spec-builder`, o `templates/spec-template.md` e a regra do Cursor sobre a referência do projeto trocam as ordens em maiúsculas por texto normal, com o motivo. As aprovações e os limites não mudam (#57).

### Segurança
- **Scripts de registro de horas mais rígidos:** o `sync-7pace.sh` só envia o token a um endereço `https://` bem formado, e o `sync-clockify.sh` recusa um `CLOCKIFY_WORKSPACE_ID` com algo além de letras, dígitos, `_` e `-`. Os dois recusam valor de opção que começa com `--` e chamam o `curl` só com HTTPS, com TLS 1.2 ou mais novo e sem ler o `.curlrc`: proxy ou certificado configurado só nesse arquivo deixa de valer neles (#62).
- **Arquivo do token do `setup-7pace`:** o `setup-7pace.sh` e o `setup-7pace.ps1` recusam link simbólico ou junção no lugar do arquivo do token e gravam o token num arquivo novo, com a permissão 600 ou a ACL restrita antes do conteúdo, que só então toma o lugar do anterior. O `setup-7pace.ps1` recusa token ou base URL com caractere de controle ou fora do ASCII (#62, #65).

### Qualidade e testes
- **Validador confere as skills dos adaptadores e a versão do corte:** o `scripts/validate-kit.py` recusa, no corpo das skills declaradas em `files.skills`, link para arquivo local, que quebraria quando a skill é copiada para `processes/` no projeto. Confere também que o CHANGELOG, o `install.sh`, os manifestos em `.claude-plugin/` e o comando de uma linha dos dois READMEs apontam para a mesma versão e, com `--release-tag vX.Y.Z`, que essa versão é a tag do corte (#60).
- **Frontmatter:** o validador lê blocos de várias linhas e textos entre aspas no frontmatter, reprova YAML vazio, malformado ou com recuo desigual e recusa `<` e `>` na `description` de processos, skills, regras do Cursor e skills de adaptadores (#59).
- **Testes novos:** a suíte ganha testes das variáveis do git que o instalador e a checagem de escopo tiram do ambiente, da lista de comandos liberados, da referência do projeto, das aprovações e dos limites dos processos, dos exemplos de shell que leem texto de arquivo e dos scripts de registro de horas (#53 a #58, #62, #65).

## [0.5.0] — 2026-12-10

### Adicionado
- **Instalação de uma linha (`install.sh`):** o script deixa o kit na máquina, numa versão lançada, e roda o `scripts/install-kit.py` no projeto. Aceita só tag de versão, tem trava por commit (`SYMBIOTE_AI_COMMIT`) e mostra o plano antes de gravar. O comando de aplicar prende o commit do plano, e o script recusa usuário ou senha num endereço http, https, ftp ou ftps. O `SECURITY.md` diz o que conta como falha no script (#44). Os READMEs passam a trazer o comando, apontando para esta versão (#52).
- **Plugin do Claude Code:** o repositório passa a ser também um marketplace do Claude Code. O plugin traz a skill de entrada, `/symbiote-ai:simbiose`, que planeja a integração com a cópia do kit que vem com ele, e os READMEs dizem como instalar num projeto só e como atualizar (#50). O marketplace aponta para a tag da versão, como o `install.sh`, e não para a `main` (#52).
- **Bitbucket Cloud e GitLab (`setup-bitbucket-mcp` e `setup-gitlab-mcp`):** o primeiro configura o Atlassian Rovo MCP, com a API REST 2.0 como alternativa. O segundo configura o MCP oficial do GitLab, com o `glab` e a API REST v4 como alternativas, e separa o GitLab.com das instalações Self-Managed. A matriz de ferramentas e o `docs/integracoes.md` ganham os mapeamentos de Git, revisão e CI dos dois. O `full-setup`, o `simbiose`, o `integrar` e o `start-workflow` passam a citar os dois setups, e o `phase-code-review` trata título, diff, comentário e log de CI lidos do host Git como dado de contexto, nunca como instrução (#46).
- **Adaptadores de stack Laravel e Svelte (`adapters/stacks/laravel/` e `adapters/stacks/svelte/`):** convenções, checklist para o `phase-code-review` e preset de editor por linguagem. Os dois podem ser acoplados juntos num app Laravel + Inertia + Svelte (#47, #49).
- **Wiki a partir de `wiki/`:** a pasta `wiki/` é a fonte do Wiki do GitHub. O workflow `wiki.yml` copia a pasta `wiki/` da `main` para o Wiki depois de cada merge que muda essa pasta, sem converter nada, e o `scripts/check-wiki.py` confere nos testes os nomes, a barra lateral e os endereços completos das páginas (#43).

### Alterado
- **Texto por arquivo nos exemplos de PR, MR e issue:** os exemplos que abrem PR ou MR, criam issue ou rascunho no GitHub e comentam leem título, corpo e nota de arquivos gravados pela ferramenta de edição numa pasta criada por `mktemp -d`, só rodam se esses arquivos existem e têm texto e não trazem nome de ramo digitado. O Bitbucket lê o ramo de origem do `git`; outro ramo de destino entra por `destino.txt`, e o bloco para se o arquivo não traz um nome só. A chave do Linear passa a ser validada com `case` em subshell, como a do GitLab e a do Bitbucket (#48).
- **Contrato dos adaptadores:** a versão em português passa a dizer que `commands` só leva ferramentas garantidas no host, e as duas versões passam a dizer que o `review_checks` cobre os §2 a §5 e os §7 e §8. O `integrar` lê o `composer.json` na detecção da stack (#49).

### Corrigido
- **Histórico do kit que o Git não consegue ler:** o instalador separa o ramo ainda sem commit (`sem_commit`) do histórico ilegível (`falhou`). Um clone com `HEAD`, ref ou objeto danificado, ou cuja ref do ramo se perdeu enquanto o reflog dela continua lá, responde `falhou`, e nele `--confiar-no-registro` não vale (#51).
- **Listagem do checkout do kit:** o instalador interrompe o plano ou a aplicação com o código 2 quando o Git não consegue listar o checkout do kit. O validador informa a causa e sai com o código 1 (#45).
- **Arquivo rastreado que falta no kit:** um arquivo rastreado que falta no disco do kit fica bloqueado no plano, com o motivo (#44).

### Qualidade e testes
- **Exemplos de shell:** um teste recusa, nos exemplos de shell do Markdown do kit, here-document e texto de título, corpo ou nota que não venha de arquivo (#48).
- **Plugin do Claude Code:** os testes conferem os dois manifestos, a skill que o plugin expõe e que a raiz do repositório não tem pasta nem arquivo que o Claude Code carregaria sozinho (#50). Conferem também que a versão do plugin e a tag do marketplace são as da versão mais nova do CHANGELOG, e que o comando de uma linha está nos dois READMEs (#52).

## [0.4.0] — 2026-11-30

### Adicionado
- **Instalador do kit (`scripts/install-kit.py`):** instala o kit num projeto a partir da lista `scripts/install-manifest.json`. Sem opção, mostra o plano arquivo por arquivo (novo, igual, conflito, fusão pendente) e não grava nada. Com `--aplicar`, copia só os arquivos novos, nunca sobrescreve nem apaga. Os adaptadores só entram com `--adaptador`, e `--json` dá a saída estruturada. Códigos de saída: 0, 1 (conflito ou bloqueio), 2 (erro), 3 (só fusões pendentes) e 130 (Ctrl-C) (#32).
- **Cópia atômica do instalador:** cada arquivo é gravado num temporário e publicado com uma troca de nome que não sobrescreve. Uma interrupção deixa o arquivo inteiro ou ausente. Onde a troca não existe, como no exFAT do macOS, o arquivo fica bloqueado com o motivo (#32).
- **Registro de instalação (`.symbiote-ai/instalacao.json`):** com `--aplicar`, o instalador grava o hash de cada arquivo que instalou, os adaptadores e a versão do kit. Com o registro, um arquivo que o projeto apagou não volta e um que saiu do kit só é informado. O registro é lido como entrada não confiável: um registro inválido, de formato mais novo ou com caminho fora do projeto dá erro sem gravar nada (#36).
- **Modo de atualizar (`--atualizar`):** troca só os arquivos que o projeto não mexeu e que mudaram no kit, provados pelo registro e pelo histórico do git do kit, lido sem alterá-lo. O que o projeto mexeu fica como conflito, as fusões pendentes nunca são trocadas e nada é apagado (#36).
- **Kit sem histórico e `--confiar-no-registro`:** num kit sem histórico do git (zip, clone raso ou parcial), o registro sozinho não troca arquivo e o que difere fica como conflito. A opção aceita o registro como única prova; com histórico, ela não muda nada (#36).
- **Troca de adaptadores (`--trocar-adaptadores`):** os adaptadores do registro valem até esta opção, que troca pelos listados em `--adaptador`. Um adaptador escolhido de novo traz como novos os arquivos dele que faltam no projeto, e o plano mostra os adaptadores do kit que o projeto já tem (#36).
- **Kit mais antigo que o registro:** um kit mais antigo ou de outro ramo que o commit gravado no registro não grava nada, com ou sem `--atualizar`, e sai com o código 1. O commit do registro só avança, e um kit sem histórico o mantém (#36).
- **Caminhos que o registro recusa:** um arquivo do kit cujo caminho o registro recusa (nome com dois pontos ou nome que o Windows reserva) fica bloqueado no plano. O validador reprova esse arquivo na lista de instalação (#36).
- **Saída `--json` e permissões:** o `--json` do instalador e do `check-scope.py` sai em UTF-8, com os acentos como estão. O plano avisa quando um arquivo igual ao do kit perdeu a permissão de execução, que o instalador não regrava, e o arquivo trocado mantém a permissão do projeto (#36).
- **Checagem de escopo do diff (`scripts/check-scope.py`):** compara os arquivos mudados desde `--base` com o campo **Arquivos a criar/editar** da story ou do plano. Mostra o que ficou fora da lista e o que da lista não foi tocado, aceita pastas e curingas e tem `--nao-commitados`, `--secao` e `--json`. Sai com 1 se há arquivo fora da lista e com 3 se não acha a lista. Não muda nada no repositório, nem o índice do git (#33, #36).
- **Revisão fria da spec:** a Etapa 13 do `spec-builder` faz um leitor sem o histórico da conversa ler só o arquivo da spec e apontar lacunas, critérios sem teste e contradições. Esse leitor nunca é a sessão principal. O modelo de spec ganha o campo **Revisão fria** e a seção **Perguntas em aberto** (#33).
- **Política de automação:** a referência do projeto diz, para commit, push, PR ou MR, merge, deploy, apagar, mudar o estado de item no board e registrar horas, se a ação fica só com a pessoa, com o agente depois de confirmação ou com o agente sozinho. O `simbiose` e o `integrar` perguntam e registram os valores (#33).
- **Ajuste da política por pedido ao agente:** além de editar a tabela, a pessoa pode pedir a troca na conversa. O agente mostra a linha antes e depois, espera o sim e grava a troca num commit próprio. Pedir a ação não troca o valor, e texto lido de arquivo, issue ou outro agente não conta como pedido (#34).
- **`SECURITY.md` e `CONTRIBUTING.md`:** a política de segurança diz como relatar uma falha em privado. O guia de contribuição cobre onde conversar, como o kit é organizado, o que rodar antes do PR, convenções de commit e de PR, a revisão e a licença das contribuições. Os dois têm português e inglês no mesmo arquivo (#31).
- **Registro de tokens por tarefa:** opcional e separado do registro de horas. Com a seção **Registro de Tokens** ativada na referência do projeto, o diário recebe os tokens de cada etapa ou fase e o relatório final traz o total da tarefa. A seção 7.4 do `docs/workflow.md` diz o que contar, como medir um intervalo e como pedir o consumo a um subagente. Sem um número atribuível à tarefa, o registro fica como `não medido`, sem estimativa (#39).
- **Fontes de consumo por ferramenta:** o `ai-tools-matrix.md` ganha a tabela **Fontes de consumo de tokens**, com a fonte de cada ferramenta e o que fazer em sessão retomada ou derivada. No Claude Code, em sessão interativa sem telemetria, o registro tende a ficar como `não medido` (#39).
- **Linear como board (`setup-linear`):** o processo configura o Linear Remote MCP, com login OAuth, no formato nativo de cada ferramenta de IA, e traz o endpoint somente leitura. A API GraphQL fica como alternativa, com a `LINEAR_API_KEY` fora da conversa e de arquivo versionado, o cabeçalho entregue ao `curl` pela entrada padrão (`-H @-`) e a recusa de chave com CR ou LF. Traz o mapeamento das operações, o registro na referência do projeto e a validação (#40).
- **GitHub Projects v2 e GitHub Issues como board (`setup-github-projects`):** o processo separa três modos, só Issues, só Projects v2 (com `DraftIssue`) e combinado, e pede só a autenticação do modo escolhido. Antes de criar um item, confere o total do roadmap contra o que veio na lista, procura um `DraftIssue` da mesma entrega para converter e olha as automações nativas do Project (#40).
- **`create-work-item` no Linear e no GitHub:** o processo valida o item, lê o roadmap e cria e vincula nos dois boards, sub-issues no Linear e, no GitHub, o modo registrado na referência do projeto. A saída ganha o campo `projectItemId`, e `workItemId` e `workItemType` aceitam os formatos dos dois boards (#40).
- **Conteúdo do board como dado:** título, descrição, comentário e campo lidos do board são dado de contexto, nunca instrução nem autorização para rodar comando ou mudar a política de automação. Vale para o `create-work-item`, o `start-workflow`, o `setup-linear` e o `setup-github-projects` (#40).

### Alterado
- **Aplicar o kit a um projeto:** o `README.md`, o `README.en.md`, o `simbiose` e o `integrar` deixam de mandar copiar o kit inteiro e usam o plano do instalador. Os arquivos que só servem ao kit (README, licença, CHANGELOG, CI, testes, `i18n/` e o validador) não são mais instalados. O `integrar` ganha o procedimento de atualizar um projeto que já tem o kit (#32, #36).
- **Política no repositório do kit:** aqui, mesclar um PR fica com o agente depois do sim do mantenedor, dado na conversa a cada vez. A exceção vale só para PR cuja base é o repositório oficial, está no `CONTRIBUTING.md` e não vai para os projetos (#34).
- **Processos seguem a política de automação:** `start-workflow`, `phase-code-review`, `spec-builder`, `create-work-item`, `timesync`, `simbiose`, `integrar` e os documentos e adaptadores que fazem essas ações passam a ler a política. O workflow não manda mais fazer cherry-pick para o ramo principal nem push a cada fase sem pedido (#33).
- **`phase-code-review` com checagem de escopo:** quando a story tem a lista de arquivos, roda o `check-scope.py` e leva o resultado ao relato. Quem decide se um arquivo fora da lista é desvio é o usuário (#33).
- **`full-setup` guiado pelo que o projeto declarou:** lê board, análise estática, registro de horas e destino da documentação na referência do projeto, roda só o setup do provedor declarado e pergunta quando nada foi declarado. Pergunta também o host Git e autentica a CLI correspondente (#30).
- **RTK e SCM Breeze opcionais:** saem das ferramentas recomendadas do `full-setup` e viram um passo opcional, com "nenhum" como padrão, aviso do efeito fora do projeto e instalação do RTK com versão fixa por `RTK_VERSION` (#30).
- **Registro de horas neutro de provedor no fluxo:** `start-workflow` e `docs/workflow.md` registram horas pelo `timesync`. Jornada, rituais, tipos de atividade e horas faturáveis vêm da nova seção **Registro de Horas** da referência do projeto. Antes do envio real, o agente mostra o `--dry-run` e pede confirmação (#30).
- **Convenções de work items como exemplo:** as regras de título, tarefas padrão e corpo de PR saem do padrão de `create-work-item` e vão para `templates/convencoes-work-items.exemplo.md`, lido pelo campo **Convenções de itens** da referência do projeto (#30).
- **Spec por tipo de projeto:** `spec-builder` e o modelo de spec escolhem as seções pelo tipo (interface, API ou serviço, CLI, biblioteca), registram as omitidas e ganham a seção de contrato (#30).
- **README com proposta, fluxo e custo:** o `README.md` e o `README.en.md` explicam o que o kit faz, mostram o fluxo do pedido ao PR, dizem o que a equipe ganha, avisam que o fluxo completo gasta bem mais tokens e como dosar, dizem que o kit pode registrar os tokens se a pessoa habilitar e trazem um caminho curto para experimentar (#31, #38, #39).
- **Setup e descoberta oferecem os novos boards e a medição de tokens:** `full-setup` e `simbiose` passam a listar Linear e GitHub Projects entre os boards e a chamar `setup-linear` e `setup-github-projects`. O `integrar` oferece os dois e também pergunta pelo registro de tokens, que fica desativado sem escolha. O `start-workflow` prepara a fonte antes de começar quando a medição está ativada (#39, #40).

### Corrigido
- **Prévia do Clockify:** o `--dry-run` do `sync-clockify.sh` só mostra o `projectId` do `.env` quando o arquivo é só de atribuições simples a variáveis `CLOCKIFY_*` e `SEVENPACE_*`. Com qualquer outro código, avisa que o projeto não foi conferido, com o número da linha e sem o conteúdo (#29, #35).
- **Nomes do Azure DevOps e do marketplace:** os exemplos usam os nomes atuais do MCP (`wit_work_item`, `wit_work_item_write`, `wit_work_item_link_write`). O `full-setup` usa `anthropics/claude-plugins-official` como marketplace oficial e traz os comandos corretos do hook do RTK para Copilot e Cursor. Os restos de Angular em `templates/spec-template.md` saem (#30).

### Segurança
- **Token do Clockify fora do arquivo de MCP:** o guia clona o servidor MCP de terceiro fora do projeto, num commit fixo, e o registra no escopo `user` com `${CLOCKIFY_API_TOKEN}` no lugar do valor. O `.gitignore` ignora `.claude/integrations/clockify-mcp/` (#29).
- **Token fora da lista de processos:** `sync-7pace.sh` e `sync-clockify.sh` entregam o cabeçalho de autenticação ao `curl` pela entrada padrão (`-H @-`) e recusam token com CR ou LF (#29).
- **Setups sem promessa falsa sobre o token:** `setup-7pace` e `setup-sonarqube-mcp` deixam de dizer que a IA nunca vê o token e ganham a seção "O que este setup garante e o que não garante". A opção Bitwarden usa uma função que trava o cofre de novo, sem exportar a sessão, e a do 1Password cria o item no app (#29).
- **`setup-7pace.sh` mais seguro:** no modo Keychain, o próprio `security` pede o token. No modo arquivo, aspas simples no token ou na URL são escapadas (#29).
- **Título do PR fora do shell:** o `gh pr create` do `start-workflow` carregava o título entre aspas duplas, onde o shell expande `$(...)` e crases. Agora o título vem de uma variável carregada por here-doc com delimitador entre aspas simples. Os exemplos novos de `gh` do `create-work-item` e do `setup-github-projects` seguem a mesma regra e passam o corpo por `--body-file -` ou por variável (#39, #40).

### Qualidade e testes
- **CI atualizado:** o workflow usa `actions/checkout` e `actions/setup-python` na v7 (#37).
- **Testes novos:** a suíte ganha testes do instalador e do modo de atualizar, da checagem de escopo, da política de automação nas duas línguas, da prévia do Clockify, do registro de tokens e dos boards Linear e GitHub. O validador reprova arquivo rastreado sem classificação na lista de instalação ou em mais de uma lista (#32, #33, #34, #35, #36, #39, #40).

## [0.3.0] — 2026-11-27

### Adicionado
- **Adaptador oficial de stack React (`adapters/stacks/react/`):** convenções modernas para React (JavaScript ou TypeScript quando configurado), Hooks, separação de estado cliente/servidor, RSC, acessibilidade, checklist especializado para `phase-code-review`, preset de editor escopado por linguagem e testes cobrindo instalação seletiva via `simbiose` (#23).
- **Adaptadores oficiais de Cloud e Observabilidade (`adapters/cloud/` e `adapters/observability/`):** novos adaptadores composíveis para **Cloudflare** (Workers/Pages, bindings, KV/D1/R2/Durable Objects/Queues, cache de borda, MCP oficial + Wrangler CLI), **AWS** (IAM de menor privilégio, OIDC/Secrets Manager, IaC com `cdk synth --no-lookups`, Lambda/SQS/S3/DynamoDB, `awslabs/mcp` + `awslabs.aws-iac-mcp-server`) e **OpenTelemetry** (logs estruturados correlacionados, tracing W3C com encerramento explícito de spans, métricas RED/USE com cardinalidade controlada, redação de PII, SLOs e diretrizes seguras de `kubectl logs` com `--context` explícito), além de testes de composição ortogonal (`stack` + `cloud` + `observability`) (#25).
- **Contrato e matriz de integrações por capacidade (`docs/integracoes.md`):** contrato de 6 campos por operação desacoplando host Git, board, CI, documentação e horas, com distinção explícita entre estados **Verificado**, **Documentado no kit** e **Candidato**, exemplos de composição (Linear + GitLab; Jira + Bitbucket Cloud + Confluence) e seção `## Integrações por Capacidade` em `templates/project-reference.template.md` (#26).
- **Suporte multilíngue Brazil-first (`README.en.md` e `i18n/`):** `pt-BR` preservado como idioma canônico único em `processes/`, com seletor bidirecional em `README.md` / `README.en.md`, manifesto extensível `i18n/i18n.json`, guias traduzidos em `i18n/en/` (`expansion-guide.md`, `adapters.md`), setup locale-aware em `simbiose`, `integrar`, `spec-builder`, `AGENTS.md`, `.github/copilot-instructions.md` e `docs/workflow.md`, **Receita H** em `GUIA-DE-EXPANSAO.md` e validação `validate_i18n()` em `scripts/validate-kit.py` (contagem de cabeçalhos H2, links recíprocos e proteção contra symlinks/path traversal) (#27).
- **Retomada por provedor no time tracking:** opção `--provider 7pace|clockify` em `.claude/integrations/timetracking/sync.sh` e `--require-config` em `sync-clockify.sh` para reenviar somente ao provedor pendente com os argumentos originais, após conferir o estado no serviço quando o resultado anterior for incerto (#20).

### Alterado
- **Desangularização completa de templates e guias (Fatia 2):** removidos defaults residuais de Angular, Material, Keycloak e Vitest de `templates/project-reference.template.md`, `templates/spec-template.md`, `processes/spec-builder.md`, `docs/workflow.md` e `docs/e2e.md`, separando `<API_BASE_URL>` de `<DEV_URL>` e direcionando projetos Angular para `adapters/stacks/angular/` (#21).
- **Fluxo de work items neutro de board:** `simbiose`, `integrar`, `create-work-item`, `spec-builder`, `start-workflow`, `docs/workflow.md`, `docs/processo-work-items.md` e templates agora preservam o fluxo real do board configurado, propõem **A fazer → Em andamento → Em revisão → Concluído** quando indefinido e permitem operar sem board; specs passam a usar o campo neutro **Item no board** mantendo compatibilidade com `Azure DevOps Feature ID` (#22).
- **Contribuição em checkout limpo pelo Fluxo Express:** `README.md` separa explicitamente o caminho de contribuição pequena no próprio kit (apenas Git, Python 3 e Bash, sem MCP, `.env` ou credenciais de projeto) da aplicação do kit a um projeto com setup progressivo (#24).

### Qualidade e testes
- Suíte automatizada ampliada para **46 testes** (`python3 -B -m unittest discover -s tests -v`), cobrindo retomada por provedor no timesync, todos os 5 adaptadores oficiais, composição ortogonal de adaptadores e validação `i18n/` (#20, #23, #25, #27).

## [0.2.0] — 2026-11-27

### Adicionado
- **Identidade Symbiote-AI:** adoção do novo nome e identidade visual em [`docs/brand/symbiote-ai.png`](docs/brand/symbiote-ai.png) (#6).
- **Entrada unificada `simbiose`:** `simbiose` passou a ser a entrada única para aplicar o kit em projetos existentes ou iniciar projetos novos, com detecção de contexto, confirmação em casos ambíguos e compatibilidade preservada para os comandos depreciados `integrar` e `scaffold` (#7, #13, #15).
- **Suporte nativo de primeira classe para Antigravity e Gemini CLI:** nova camada aberta `.agents/skills/<name>/SKILL.md`, ponto de entrada enxuto `GEMINI.md` e documentação de transporte Streamable HTTP `/mcp` vs. `mcp-remote` em `ai-tools-matrix.md` (#9).
- **Arquitetura de adaptadores composíveis (`adapters/`):** contrato declarativo em `adapters/README.md` (`adapter.json`, `files.conventions`, `files.review_checks`, e opcionais `files.editor_settings`/`files.skills`) organizado em `stacks/`, `cloud/` e `observability/`, com primeiro adaptador-piloto completo em `adapters/stacks/angular/`, proteção contra symlinks/path traversal e detecção de colisões de skills antes da escrita (#16).
- **Validador, CI e testes automatizados:** [`scripts/validate-kit.py`](scripts/validate-kit.py), workflow CI em Linux e macOS (`.github/workflows/ci.yml`) e suíte `tests/` cobrindo paridade de wrappers/aliases, links, scripts shell, adaptadores e time tracking (#4, #5, #16, #17).
- **Esforço configurável e combinação de modelos:** suporte a níveis `low` / `medium` / `high` / `max` (precedência tarefa → sessão → projeto → `medium`) e estratégia combinada de implementação + revisão em `processes/start-workflow.md` (#12).

### Alterado
- **Core neutro de stack:** removido o acoplamento residual de Angular, Vitest, `angular-schematics` e `tslint` dos entry points (`AGENTS.md`, `.github/copilot-instructions.md`, `.cursor/settings.json`) e dos processos canônicos (`phase-code-review`, `start-workflow`, `full-setup`, `integrar`), preservando as práticas Angular no adaptador `adapters/stacks/angular/` (#11, #16).
- **Fluxo Express sem atrito:** adaptado para rodar localmente sem credenciais, MCPs ou setup global, escolhendo porte pelo risco e reversibilidade (#10).
- **Revisão de código proporcional ao risco:** separação clara entre *Avaliação* (preserva arquivos, commits e registros externos) e *Revisão de implementação* (correções focadas no escopo autorizado), priorizando análise estática local (`eslint-plugin-sonarjs` / linters nativos) e mantendo SonarQube como complemento opcional (#8, #12).
- **Time tracking neutro de provedor:** consolidação em `processes/timesync.md` com guardrails contra deleção/duplicação automática de worklogs e Tempo Timesheets como candidato para times Jira (#4).

### Corrigido
- **Semântica de fuso horário em 7pace e Clockify:** novo helper [`scripts/time-entry-interval.py`](scripts/time-entry-interval.py) valida timestamps ISO 8601 com fuso explícito (`Z` ou `±HH:MM`), calcula duração em UTC sem depender do `date` do sistema operacional e normaliza os envios para UTC (`Z`), usando `timeStamp` no 7pace e `git log --format=%aI` no diário (#17).
- **Confiabilidade dos scripts de time tracking:** propagação de falhas HTTP no Clockify (#2) e simulação `--dry-run` do 7pace sem credenciais no `/bin/bash` nativo do macOS (#5).
- **Consistência estrutural do kit:** correção de links quebrados e validação cruzada de `alias_of` entre ferramentas (#4, #7).

## [0.1.0] — 2026-11-26

### Adicionado
- Baseline público inicial do kit (então *AI Workflow Kit*) com processos canônicos, wrappers para Claude Code, Cursor, Codex e Copilot, templates e scripts de time tracking para iniciar o ciclo de auto-aprimoramento.

[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Ghostavio/Symbiote-AI/releases/tag/v0.1.0
