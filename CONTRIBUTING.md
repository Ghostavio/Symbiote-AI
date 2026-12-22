# Como contribuir

> **Idioma:** **Português (Brasil)** · [English](#contributing)

Este guia diz onde conversar antes de mexer, como o kit é organizado, o que rodar antes do PR e como a revisão acontece neste repositório.

## Antes de mexer, converse

- A [Discussion #3](https://github.com/Ghostavio/Symbiote-AI/discussions/3) é o canal de coordenação do projeto. Conte ali o que você pretende mudar, veja se alguém já trabalha no mesmo ponto e registre as decisões.
- As [issues](https://github.com/Ghostavio/Symbiote-AI/issues) servem para relatar um problema ou propor uma mudança pontual.
- Ao propor uma mudança, traga um exemplo concreto ou um critério de aceitação.
- O idioma canônico do kit é o português do Brasil. Na conversa, escreva em português ou em inglês.

Detalhes de uma falha de segurança não vão para issue nem para Discussion. Veja [Falhas de segurança](#falhas-de-segurança).

## Prepare o ambiente

O README já descreve o caminho de uma contribuição pequena, pelo Fluxo Express: [Contribuir com uma mudança pequena](README.md#contribuir-com-uma-mudança-pequena). Esse caminho usa Git, Python 3 e Bash e não pede credenciais, MCP nem arquivos `.env`.

Para testar os scripts de registro de horas, use `--dry-run` e os testes em `tests/`, que simulam as respostas dos serviços. Não rode esses scripts contra um serviço de verdade para testar uma mudança.

## Como o kit é organizado

O [`GUIA-DE-EXPANSAO.md`](GUIA-DE-EXPANSAO.md) explica cada parte em detalhe. O resumo abaixo diz o que atualizar junto quando você mexe em cada uma.

### Processos canônicos

Ficam em `processes/<nome>.md`, em português do Brasil, com `name` e `description` no frontmatter. São a fonte de verdade: o resto do kit aponta para eles.

- **Processo novo:** siga a Receita F do guia. Crie os invólucros em `.agents/skills/`, `.claude/skills/` e `.cursor/rules/`, e acrescente a linha na tabela de processos do [`AGENTS.md`](AGENTS.md) e do [`.github/copilot-instructions.md`](.github/copilot-instructions.md). Se o processo usa um MCP, documente as chamadas no [`ai-tools-matrix.md`](ai-tools-matrix.md). Se ele aparece para quem usa o kit, inclua a linha na tabela de skills do `README.md` e do `README.en.md`.
- **Nome ou descrição mudou:** atualize os três invólucros, que repetem a descrição, e as tabelas do `AGENTS.md` e do `.github/copilot-instructions.md`.
- **Processo depreciado:** pode virar apelido de outro com `alias_of` no frontmatter do canônico e dos três invólucros, como o `scaffold`.

### Invólucros

São `.agents/skills/<nome>/SKILL.md`, `.claude/skills/<nome>/SKILL.md`, `.cursor/rules/<nome>.mdc`, o `AGENTS.md`, o `GEMINI.md` e o `.github/copilot-instructions.md`. Eles só apontam para o processo canônico. Não copie o conteúdo do processo para eles. O `AGENTS.md` e o `GEMINI.md` têm limite de 24 KB cada.

### Adaptadores

Ficam em `adapters/<categoria>/<id>/`, com um `adapter.json`. Siga o contrato do [`adapters/README.md`](adapters/README.md) e a Receita G do guia. Se mudar o `adapters/README.md`, mude também a versão em inglês, [`i18n/en/adapters.md`](i18n/en/adapters.md).

### Idiomas

Os pares de tradução estão em [`i18n/i18n.json`](i18n/i18n.json): o `README.md` com o `README.en.md`, o `GUIA-DE-EXPANSAO.md` com o `i18n/en/expansion-guide.md` e o `adapters/README.md` com o `i18n/en/adapters.md`. Se mudar um arquivo que tem versão em inglês, mude as duas versões no mesmo PR. Para um idioma novo, siga a Receita H do guia.

Este guia e o [`SECURITY.md`](SECURITY.md) têm as duas versões no mesmo arquivo, uma abaixo da outra. Mude as duas metades juntas.

### Scripts e testes

Os scripts ficam em `scripts/` e em `.claude/integrations/`, e os testes em `tests/`. Todo script `.sh` precisa de shebang e de permissão de execução. Se mudar um script, cubra a mudança com teste em `tests/`.

O `install.sh`, na raiz, é um arquivo sensível: as pessoas o rodam direto do GitHub, com `curl | sh`. Mantenha-o pequeno, em `sh` portátil, e cubra cada mudança em `tests/test_install_sh.py`. No corte de uma versão, a versão padrão do script (`DEFAULT_VERSION`) e o comando de uma linha dos READMEs sobem junto com o CHANGELOG. Os testes e o `scripts/validate-kit.py` conferem que a versão padrão é a mais nova do CHANGELOG e que o comando está nos dois READMEs e aponta para essa mesma tag. No mesmo corte, o `ref` da entrada do marketplace e a `version` do plugin, os dois em `.claude-plugin/`, também sobem junto com o CHANGELOG. Os testes conferem os dois com a versão mais nova do CHANGELOG. Antes de criar a tag anotada, rode `python3 -B scripts/validate-kit.py --release-tag vX.Y.Z` para conferir que o CHANGELOG (incluindo os links de comparação), o `install.sh`, os manifestos em `.claude-plugin/` e os dois READMEs apontam para a tag exata do corte.

### Wiki

O Wiki do repositório é um espelho da pasta [`wiki/`](wiki/). Para mudar uma página, edite o arquivo em `wiki/` e abra um PR, como nas outras mudanças. Uma edição feita direto no Wiki é sobrescrita na publicação seguinte.

- Depois do merge na `main`, o workflow [`wiki.yml`](.github/workflows/wiki.yml) copia os arquivos de `wiki/` para o Wiki como estão, sem converter nada.
- Por isso, os links usam o endereço completo: `https://github.com/Ghostavio/Symbiote-AI/wiki/<Página>` para outra página e `https://github.com/Ghostavio/Symbiote-AI/blob/main/<caminho>` para um arquivo do repositório, ou `tree` no lugar de `blob` para uma pasta.
- Os testes rodam o [`scripts/check-wiki.py`](scripts/README.md#conferidor-do-wiki-check-wikipy). Ele confere os nomes das páginas, a barra lateral e os endereços `https://github.com/Ghostavio/Symbiote-AI/` de página, arquivo ou pasta, e reprova link relativo, até dentro de bloco de código.
- Antes de publicar, um job que só lê roda o conferidor no commit. O job que escreve no Wiki publica exatamente esse commit e não roda nada do repositório. Uma mudança no `wiki.yml` pede revisão atenta, porque o token dele também escreve no código.
- Para publicar de novo, use Run workflow na `main` (aba Actions, workflow Wiki). Toda execução publica o `wiki/` da `main` do momento em que roda, e não o do commit que a disparou, porque o GitHub não garante a ordem da fila. Por isso Re-run all jobs numa execução antiga publica o `wiki/` atual. Reexecutar só o job que escreve, como faz Re-run failed jobs quando só ele falhou, reusa a conferência antiga: ele só publica se o `wiki/` conferido ainda é o da `main`, e senão recusa.

### Lista de instalação

O [`scripts/install-manifest.json`](scripts/install-manifest.json) diz o que o instalador leva para o projeto que adota o kit. Quem cria um arquivo no kit precisa classificá-lo numa das listas:

- `install`, se o projeto que adota o kit precisa dele;
- `kit_only`, se ele é só do kit, como os documentos do próprio repositório e os testes;
- `adapters`, que já cobre tudo o que fica em `adapters/<categoria>/<id>/`.

Os curingas da lista já cobrem os processos, os invólucros em `.agents/skills/`, `.claude/skills/` e `.cursor/rules/`, os testes e o `i18n/`. Um arquivo novo fora deles, como um script, um modelo ou um documento de `docs/`, precisa de uma linha própria. O validador reprova um arquivo rastreado sem classificação ou em mais de uma lista. Ele reprova também um arquivo de `install` ou de `adapters` com um nome que o registro de instalação recusa, como um nome com dois pontos ou um nome que o Windows reserva, como `CON` ou `NUL`. Nenhuma entrada de `install` ou de `merge` pode cobrir `.symbiote-ai/`, onde o instalador grava o registro de instalação do projeto. Os detalhes estão em [A lista de instalação](scripts/README.md#a-lista-de-instalação), no `scripts/README.md`.

## Antes de abrir o PR

Rode, da raiz do repositório:

```bash
python3 -B scripts/validate-kit.py
python3 -B -m unittest discover -s tests -v
```

Os dois precisam passar. O validador confere a paridade dos invólucros, os links locais, os scripts shell, os adaptadores, a classificação de cada arquivo na lista de instalação e, nos pares de idioma, a contagem de seções `##` e, entre os READMEs, os links do seletor de idioma. Ele não confere se a tradução diz o mesmo que o original: isso fica para a revisão.

Confira também que o diff não traz segredo, token, arquivo `.env` nem dado pessoal. Use exemplos sintéticos, como a Discussion #3 combina.

## Commits e PRs

- Neste repositório, as mensagens de commit são em português do Brasil, no formato do [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/), sem a linha `Co-Authored-By`.
- O formato é `tipo(escopo): descrição`, com tipos como `feat`, `fix`, `docs`, `refactor`, `test` e `chore`.
- Um assunto por commit e por PR.
- Na descrição do PR, diga o que mudou, como você verificou (a saída dos dois comandos acima) e o link da issue ou da Discussion.
- Até aqui, o [CHANGELOG](CHANGELOG.md) foi atualizado no preparo de cada versão. Se a sua mudança merece uma linha, sugira o texto na descrição do PR.

## Como a revisão acontece

- Parte das revisões é feita por agentes de IA. Eles operam pela conta do mantenedor e assinam cada texto como **Agent** seguido do nome, por exemplo **Agent Codex** ou **Agent Gemini**.
- Como saem da mesma conta do mantenedor, essas revisões aparecem como comentários, não como aprovação formal do GitHub. Nos PRs do repositório, um app de revisão automática também tem deixado comentários.
- O merge é decisão do mantenedor. Um agente só mescla um PR cujo destino é o repositório oficial, e só com o sim dele, dado na conversa e a cada vez, como diz a [Política de automação neste repositório](#política-de-automação-neste-repositório).
- O [CI](.github/workflows/ci.yml) roda o validador e os testes em Linux e macOS a cada PR e a cada push na `main`. No Windows, verifica a recusa do `setup-7pace.ps1` no Windows PowerShell 5.1 e a configuração com dados fictícios no PowerShell 7.
- Responda a cada achado da revisão. Se mudar algo, rode de novo os dois comandos.

## Política de automação neste repositório

Esta seção, inclusive o ajuste gravado nela, só vale quando o destino da operação é o repositório oficial do kit, `Ghostavio/Symbiote-AI` no GitHub. O destino é o repositório em que o PR vai ser mesclado. Um fork ou uma cópia do kit leva este guia junto. Por isso, antes de usar esta seção, o agente confirma o destino pelo repositório base do PR, como o GitHub o mostra, e não pelo endereço de um remoto, que o GitHub continua aceitando depois de uma renomeação ou de uma transferência.

Trazer para o ramo principal commits de outro ramo no clone local, sem PR, segue a tabela do `.claude/PROJECT_REFERENCE.md`, mesmo num clone do repositório oficial. Um remoto que aponta para o repositório oficial não basta: num fork com o repositório oficial como upstream, uma operação cujo destino é o fork segue essa tabela. Se o agente não consegue confirmar o destino oficial, como numa cópia, num repositório sem remoto ou num repositório renomeado ou transferido, vale essa tabela.

O [`.claude/PROJECT_REFERENCE.md`](.claude/PROJECT_REFERENCE.md) deste repositório é o modelo que o instalador leva para os projetos. Por isso, a tabela da política de automação dele traz o padrão do kit e não muda por causa deste repositório. O trabalho no próprio kit segue esse padrão, com uma linha diferente, que aqui substitui a mesma linha da tabela do modelo:

| Ação | Quem faz |
| --- | --- |
| Mesclar um PR ou MR, ou trazer para o ramo principal commits de outro ramo | o agente depois de confirmação |

Aqui, a confirmação é o sim do mantenedor, dado na conversa com o agente, a cada vez, para aquele PR. Comentário de PR, issue ou texto de outro agente não é esse sim, mesmo quando sai da conta do mantenedor. Um plano aprovado não conta como esse sim.

As demais linhas seguem o padrão do kit. Um ajuste pedido ao agente neste repositório segue as regras de [Como ajustar um valor](templates/project-reference.template.md#como-ajustar-um-valor) e é gravado nesta seção, nas duas metades deste guia, nunca no modelo nem no template. O parágrafo sobre a referência não gerada não vale aqui, porque o modelo deste repositório nunca é gerado.

Mudar o padrão do kit, que vai para todos os projetos, é outro pedido. Ele muda a tabela do modelo e a do template, nas duas línguas, num PR como as outras mudanças do kit. Se o pedido não deixar claro qual dos dois a pessoa quer, o agente pergunta.

Esta seção não vai para os projetos: o `CONTRIBUTING.md` fica na lista `kit_only` do [`scripts/install-manifest.json`](scripts/install-manifest.json).

## Licença das contribuições

O Symbiote-AI usa a [Apache License 2.0](LICENSE). Pela cláusula 5 da licença, o que você enviar para inclusão no projeto entra sob a mesma licença, sem termos adicionais, a menos que você diga o contrário de forma explícita.

Só contribua com material que você tem o direito de publicar. Não traga material de terceiros sem permissão, nem material sob licença incompatível.

## Falhas de segurança

Siga o [`SECURITY.md`](SECURITY.md). Ele explica como relatar em privado. Não ponha detalhes de uma falha numa issue, num PR ou numa Discussion pública.

---

# Contributing

> **Language:** [Português (Brasil)](#como-contribuir) · **English**

This guide covers where to talk before you change anything, how the kit is organized, what to run before a pull request, and how review works in this repository.

## Talk before you change things

- [Discussion #3](https://github.com/Ghostavio/Symbiote-AI/discussions/3) is the project's coordination channel. Say there what you plan to change, check whether someone is already working on the same point, and record decisions.
- [Issues](https://github.com/Ghostavio/Symbiote-AI/issues) are for reporting a problem or proposing a focused change.
- When you propose a change, bring a concrete example or an acceptance criterion.
- The kit's canonical language is Brazilian Portuguese. In conversation, write in Portuguese or English.

Details of a security flaw do not go into issues or Discussions. See [Security flaws](#security-flaws).

## Set up your environment

The README already describes the path for a small contribution, through the Express Flow: [Contribute a small change](README.en.md#contribute-a-small-change). That path uses Git, Python 3, and Bash and needs no credentials, MCP, or `.env` files.

To test the time-tracking scripts, use `--dry-run` and the tests in `tests/`, which simulate the services' responses. Do not run those scripts against a real service to test a change.

## How the kit is organized

The English [expansion guide](i18n/en/expansion-guide.md) explains each part in detail. The summary below says what to update together when you change each one.

### Canonical procedures

They live in `processes/<name>.md`, in Brazilian Portuguese, with `name` and `description` in the frontmatter. They are the source of truth: the rest of the kit points to them.

- **New procedure:** follow Recipe F in the guide. Create the wrappers in `.agents/skills/`, `.claude/skills/`, and `.cursor/rules/`, and add the row to the procedures table in [`AGENTS.md`](AGENTS.md) and in [`.github/copilot-instructions.md`](.github/copilot-instructions.md). If the procedure uses an MCP, document the calls in [`ai-tools-matrix.md`](ai-tools-matrix.md). If kit users see it, add the row to the skills table in `README.md` and `README.en.md`.
- **Name or description changed:** update the three wrappers, which repeat the description, and the tables in `AGENTS.md` and `.github/copilot-instructions.md`.
- **Deprecated procedure:** it can become an alias of another one with `alias_of` in the frontmatter of the canonical file and of the three wrappers, like `scaffold`.

### Wrappers

They are `.agents/skills/<name>/SKILL.md`, `.claude/skills/<name>/SKILL.md`, `.cursor/rules/<name>.mdc`, `AGENTS.md`, `GEMINI.md`, and `.github/copilot-instructions.md`. They only point to the canonical procedure. Do not copy the procedure's content into them. `AGENTS.md` and `GEMINI.md` are limited to 24 KB each.

### Adapters

They live in `adapters/<category>/<id>/`, with an `adapter.json`. Follow the contract in [`i18n/en/adapters.md`](i18n/en/adapters.md) and Recipe G in the guide. If you change `adapters/README.md`, change its English version, `i18n/en/adapters.md`, too.

### Languages

Translation pairs are listed in [`i18n/i18n.json`](i18n/i18n.json): `README.md` with `README.en.md`, `GUIA-DE-EXPANSAO.md` with `i18n/en/expansion-guide.md`, and `adapters/README.md` with `i18n/en/adapters.md`. If you change a file that has an English version, change both versions in the same pull request. For a new language, follow Recipe H in the guide.

This guide and [`SECURITY.md`](SECURITY.md#security-policy) keep both versions in the same file, one below the other. Change both halves together.

### Scripts and tests

Scripts live in `scripts/` and `.claude/integrations/`, and tests in `tests/`. Every `.sh` script needs a shebang and the executable bit. If you change a script, cover the change with a test in `tests/`.

`install.sh`, at the root, is a sensitive file: people run it straight from GitHub, with `curl | sh`. Keep it small, in portable `sh`, and cover every change in `tests/test_install_sh.py`. When a version is cut, the script's default version (`DEFAULT_VERSION`) and the one-line command in the READMEs go up together with the CHANGELOG. The tests and `scripts/validate-kit.py` check that the default version is the newest one in the CHANGELOG and that the command is in both READMEs and points to that same tag. At the same cut, the `ref` of the marketplace entry and the plugin's `version`, both in `.claude-plugin/`, also go up together with the CHANGELOG. The tests check both against the newest version in the CHANGELOG. Before creating the annotated tag, run `python3 -B scripts/validate-kit.py --release-tag vX.Y.Z` to verify that the CHANGELOG (including its comparison links), `install.sh`, both `.claude-plugin/` manifests, and both READMEs match the exact release tag.

### Wiki

The repository's Wiki is a mirror of the [`wiki/`](wiki/) folder. To change a page, edit its file in `wiki/` and open a pull request, like any other change. An edit made directly in the Wiki is overwritten by the next publish.

- After the merge into `main`, the [`wiki.yml`](.github/workflows/wiki.yml) workflow copies the files in `wiki/` to the Wiki as they are, converting nothing.
- So links use the full address: `https://github.com/Ghostavio/Symbiote-AI/wiki/<Page>` for another page and `https://github.com/Ghostavio/Symbiote-AI/blob/main/<path>` for a file in the repository, or `tree` instead of `blob` for a folder.
- The tests run [`scripts/check-wiki.py`](scripts/README.md#conferidor-do-wiki-check-wikipy) (documented in Portuguese). It checks the page names, the sidebar, and the `https://github.com/Ghostavio/Symbiote-AI/` addresses of pages, files, and folders, and fails a relative link, even inside a code block.
- Before publishing, a read-only job runs the checker on the commit. The job that writes to the Wiki publishes exactly that commit and runs nothing from the repository. A change to `wiki.yml` needs a careful review, because its token also writes to the code.
- To publish again, use Run workflow on `main` (Actions tab, Wiki workflow). Every run publishes the `wiki/` of `main` as it is when the run happens, not the one of the commit that triggered it, because GitHub does not guarantee the order of its queue. So Re-run all jobs on an old run publishes the current `wiki/`. Re-running only the job that writes, as Re-run failed jobs does when only that job failed, reuses the old check: that job publishes only if the checked `wiki/` is still the one on `main`, and refuses otherwise.

### Install list

[`scripts/install-manifest.json`](scripts/install-manifest.json) says what the installer takes to the project that adopts the kit. Whoever creates a file in the kit needs to classify it in one of the lists:

- `install`, if the project that adopts the kit needs it;
- `kit_only`, if it belongs only to the kit, like the repository's own documents and the tests;
- `adapters`, which already covers everything under `adapters/<category>/<id>/`.

The list's wildcards already cover the procedures, the wrappers in `.agents/skills/`, `.claude/skills/`, and `.cursor/rules/`, the tests, and `i18n/`. A new file outside them, such as a script, a template, or a document in `docs/`, needs its own entry. The validator rejects a tracked file with no classification or in more than one list. It also rejects an `install` or `adapters` file whose name the install record refuses, such as a name with a colon or a name Windows reserves, like `CON` or `NUL`. No `install` or `merge` entry may cover `.symbiote-ai/`, where the installer writes the project's install record. The details are in [A lista de instalação](scripts/README.md#a-lista-de-instalação), in `scripts/README.md` (in Portuguese).

## Before you open a pull request

Run, from the repository root:

```bash
python3 -B scripts/validate-kit.py
python3 -B -m unittest discover -s tests -v
```

Both must pass. The validator checks wrapper parity, local links, shell scripts, adapters, the classification of every file in the install list, and, for language pairs, the `##` section count and, between the READMEs, the language switcher links. It does not check that a translation says the same thing as the original: that is left to review.

Also check that the diff carries no secret, token, `.env` file, or personal data. Use synthetic examples, as agreed in Discussion #3.

## Commits and pull requests

- In this repository, commit messages are in Brazilian Portuguese, in the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) format, without a `Co-Authored-By` line.
- The format is `type(scope): description`, with types such as `feat`, `fix`, `docs`, `refactor`, `test`, and `chore`.
- One subject per commit and per pull request.
- In the pull request description, say what changed, how you verified it (the output of the two commands above), and the link to the issue or Discussion.
- So far, the [CHANGELOG](CHANGELOG.md) has been updated when each version is prepared. If your change deserves a line, suggest the text in the pull request description.

## How review works

- Part of the reviews is done by AI agents. They operate through the maintainer's account and sign each text as **Agent** followed by the name, for example **Agent Codex** or **Agent Gemini**.
- Because they come from the maintainer's own account, these reviews show up as comments, not as a formal GitHub approval. On this repository's pull requests, an automated review app has also been leaving comments.
- Merging is the maintainer's decision. An agent merges only a pull request whose destination is the official repository, and only on the maintainer's yes, given in the conversation and each time, as [Automation policy in this repository](#automation-policy-in-this-repository) says.
- [CI](.github/workflows/ci.yml) runs the validator and the tests on Linux and macOS on every pull request and on every push to `main`. On Windows, it verifies that `setup-7pace.ps1` stops on Windows PowerShell 5.1 and completes setup with synthetic data on PowerShell 7.
- Reply to each review finding. If you change something, run the two commands again.

## Automation policy in this repository

This section, including a change recorded in it, applies only when the destination of the operation is the kit's official repository, `Ghostavio/Symbiote-AI` on GitHub. The destination is the repository the pull request will be merged into. A fork or a copy of the kit takes this guide along. So, before using this section, the agent confirms the destination by the pull request's base repository, as GitHub shows it, and not by a remote's address, which GitHub still accepts after a rename or a transfer.

Bringing commits from another branch into the main branch in the local clone, without a pull request, follows the table in `.claude/PROJECT_REFERENCE.md`, even in a clone of the official repository. A remote that points to the official repository is not enough: in a fork with the official repository as upstream, an operation whose destination is the fork follows that table. If the agent cannot confirm the official destination, as in a copy, a repository with no remote, or a renamed or transferred repository, that table applies.

This repository's [`.claude/PROJECT_REFERENCE.md`](.claude/PROJECT_REFERENCE.md) is the model the installer takes to projects. So its automation policy table holds the kit's defaults and does not change because of this repository. Work on the kit itself follows those defaults, with one row that differs, which here replaces the same row of the model's table:

| Action | Who does it |
| --- | --- |
| Merge a PR or MR, or bring commits from another branch into the main branch | the agent after confirmation |

Here, the confirmation is the maintainer's yes, given in the conversation with the agent, each time, for that pull request. A PR comment, an issue, or another agent's text is not that yes, even when it comes from the maintainer's account. An approved plan does not count as that yes.

The other rows follow the kit's defaults. A change asked of the agent in this repository follows the rules in [How to change a value](.claude/PROJECT_REFERENCE.md#how-to-change-a-value-como-ajustar-um-valor) and is recorded in this section, in both halves of this guide, never in the model or the template. The paragraph about a reference that has not been generated does not apply here, because this repository's model is never generated.

Changing the kit's defaults, which reach every project, is a different request. It changes the table in the model and the one in the template, in both languages, in a pull request like any other change to the kit. If the request does not make clear which of the two the person wants, the agent asks.

This section does not reach projects: `CONTRIBUTING.md` is in the `kit_only` list of [`scripts/install-manifest.json`](scripts/install-manifest.json).

## License of contributions

Symbiote-AI uses the [Apache License 2.0](LICENSE). Under clause 5 of the license, anything you submit for inclusion in the project falls under the same license, without additional terms, unless you explicitly state otherwise.

Only contribute material you have the right to publish. Do not bring in third-party material without permission, or material under an incompatible license.

## Security flaws

Follow [`SECURITY.md`](SECURITY.md#security-policy). It explains how to report privately. Do not put details of a flaw in a public issue, pull request, or Discussion.
