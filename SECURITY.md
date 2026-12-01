# Política de segurança

> **Idioma:** **Português (Brasil)** · [English](#security-policy)

O Symbiote-AI é feito de instruções que agentes de IA seguem e de scripts que rodam na máquina de quem adota o kit. Uma falha aqui pode chegar a todos os projetos que copiaram o kit. Por isso, relate falhas de segurança em privado.

## Versões que recebem correção

O projeto ainda está antes da versão 1.0, e só a `main` recebe correção.

| Versão | Recebe correção |
| --- | --- |
| `main` | Sim. A correção sai na próxima versão. |
| Versões já publicadas no [CHANGELOG](CHANGELOG.md) | Não recebem correção separada. Atualize para a versão que trouxer a correção. |

Antes da 1.0, a versão que traz a correção pode trazer também outras mudanças. Leia o [CHANGELOG](CHANGELOG.md) antes de atualizar.

O kit é copiado para dentro de outros projetos, e a correção não chega sozinha a essas cópias. Quem adotou o kit precisa levar a mudança para o próprio repositório: atualize a pasta do kit e rode o instalador no modo de atualizar, primeiro o plano, com `--atualizar`, e depois `--atualizar --aplicar`. Ele troca só os arquivos que o projeto não mexeu. Use um clone do kit com histórico: num kit baixado em zip, o registro sozinho não troca nenhum arquivo, a não ser com a opção `--confiar-no-registro`. Um arquivo corrigido no kit que o projeto mexeu aparece como conflito, e as instruções e configurações que o projeto personaliza aparecem como fusão pendente: nesses, leve a correção à mão. Os detalhes estão em [O modo de atualizar](scripts/README.md#o-modo-de-atualizar).

## O que conta como falha de segurança

Num kit de instruções para agentes, o texto também é código: o agente faz o que está escrito. Contam como falha, por exemplo:

- **Instrução que leva a expor segredo.** Um processo que manda gravar token num arquivo versionado, colar o valor na conversa ou deixar uma credencial ao alcance do agente.
- **Script que vaza token.** Token impresso em log ou em mensagem de erro, gravado no histórico do shell ou visível na linha de comando de um processo.
- **Comando destrutivo sem confirmação.** Apagar arquivos, reescrever o histórico do Git, forçar um push ou apagar registros num serviço externo sem perguntar antes a quem usa o kit.
- **Dependência de terceiro sem versão fixa.** Clonar ou instalar a partir de um ramo, rodar um script baixado da internet direto no shell ou instalar um pacote sem versão, de modo que o código executado mude sem aviso. O comando de uma linha do próprio kit, o `install.sh`, aponta para uma tag de versão, que no repositório oficial não pode ser movida nem apagada, e aceita a trava por commit, `SYMBIOTE_AI_COMMIT`, que confere o commit da tag. Um `install.sh` que grave fora da pasta do kit, rode o instalador antes de conferir a tag e a trava ou mostre um comando de aplicar que rode, sem recusar, outra versão que não a do plano conta como falha. A pasta do kit é confiada como o resto da conta de quem roda o script: quem já grava nela, inclusive no `.git` do clone, já roda código como essa pessoa, e esse caso fica de fora.
- **Texto que possa sequestrar um agente.** Instrução escondida ou ambígua num processo, modelo, adaptador ou invólucro que leve o agente a agir contra quem o usa: ler segredos, mandar dados para fora ou ignorar as regras do projeto.
- **Validador, instalador ou script que lê ou grava fora do lugar previsto.** Um caminho com link simbólico ou com `..` que escape das proteções de `scripts/validate-kit.py`, ou que leve o `scripts/install-kit.py` a gravar fora do projeto de destino. Vale também para o registro de instalação do projeto, `.symbiote-ai/instalacao.json`: um registro que leve o instalador a ler ou gravar fora do projeto ou a trocar um arquivo que o projeto mexeu. Fica de fora só o caso que a opção `--confiar-no-registro` aceita de propósito: num kit sem histórico do git, baixado em zip ou num clone raso ou parcial, quem passa a opção toma o registro como única prova. Um kit com a pasta `.git` não entra nessa exceção, mesmo quando o git não consegue lê-la.

Não é falha de segurança um erro de texto ou um bug que não afeta segredo, dado nem a máquina de quem usa o kit. Para esses casos, abra uma issue comum.

Uma falha numa ferramenta de terceiros, como uma ferramenta de IA, um servidor MCP ou um dos componentes opcionais citados no [README](README.md), deve ser relatada a quem mantém essa ferramenta.

## Como relatar em privado

Use o relato privado de vulnerabilidade do GitHub. É preciso entrar com uma conta do GitHub.

1. Abra a página do repositório no GitHub.
2. Clique na aba **Security and quality**, com o ícone de escudo. Se a aba não aparecer, abra o menu ao lado das outras abas e escolha **Security and quality**.
3. Clique em **Report a vulnerability**.
4. Preencha o formulário e clique em **Submit report**.

O formulário também abre direto por este endereço: <https://github.com/Ghostavio/Symbiote-AI/security/advisories/new>.

O relato vai direto e em privado para quem mantém o repositório.

**Nunca** ponha detalhes de uma falha numa issue, num PR, num comentário ou numa Discussion pública.

**Se o botão Report a vulnerability não aparecer**, o relato privado está desligado no repositório. Nesse caso, abra uma issue curta pedindo um canal privado para relatar uma falha de segurança. Não ponha na issue nada sobre a falha: nem arquivo, nem comando, nem impacto.

## O que pôr no relato

- O arquivo e a linha, ou o nome do processo, do script ou do adaptador afetado.
- A versão ou o commit em que você viu a falha.
- Os passos para reproduzir. Diga a ferramenta de IA e o sistema operacional, quando fizerem diferença.
- O impacto: o que alguém consegue ler, executar ou apagar.
- Uma sugestão de correção, se você tiver.

Use valores falsos no lugar de qualquer segredo, como `FAKE-TOKEN-123`. **Nunca** mande token, senha ou chave de verdade, nem numa captura de tela. Se um segredo de verdade vazou, revogue-o no serviço que o emitiu antes de relatar.

## O que esperar

- O GitHub avisa quem mantém o repositório e põe você como colaborador e como creditado no aviso proposto. A conversa sobre a falha continua ali, em privado.
- Não há prazo fixo de resposta nem de correção.
- A correção, quando houver, entra pela `main` e sai numa versão nova, registrada no [CHANGELOG](CHANGELOG.md).
- Publicar o aviso, e quando, é decisão de quem mantém o repositório.

---

# Security policy

> **Language:** [Português (Brasil)](#política-de-segurança) · **English**

Symbiote-AI is made of instructions that AI agents follow and of scripts that run on the machine of whoever adopts the kit. A flaw here can reach every project that copied the kit. That is why security flaws should be reported privately.

## Supported versions

The project is still before version 1.0, and only `main` gets fixes.

| Version | Gets fixes |
| --- | --- |
| `main` | Yes. The fix ships in the next version. |
| Versions already released in the [CHANGELOG](CHANGELOG.md) | They do not get a separate fix. Update to the version that carries the fix. |

Before 1.0, the version that carries a fix may also carry other changes. Read the [CHANGELOG](CHANGELOG.md) before you update.

The kit is copied into other projects, and a fix does not reach those copies on its own. Whoever adopted the kit needs to bring the change into their own repository: update the kit folder and run the installer in update mode, first the plan, with `--atualizar` ("update"), then `--atualizar --aplicar`. It replaces only the files the project did not touch. Use a clone of the kit with its history: in a kit downloaded as a zip, the record alone replaces no file, unless you pass the `--confiar-no-registro` ("trust the record") option. A file fixed in the kit that the project changed shows up as a conflict, and the instructions and settings the project customizes show up as pending merges: for those, bring the fix over by hand. The details are in [O modo de atualizar](scripts/README.md#o-modo-de-atualizar) (in Portuguese).

## What counts as a security flaw

In a kit of instructions for agents, the text is code too: the agent does what is written. These count as flaws, for example:

- **An instruction that leads to exposing a secret.** A procedure that says to write a token into a versioned file, paste the value into the conversation, or leave a credential within the agent's reach.
- **A script that leaks a token.** A token printed in a log or an error message, saved in the shell history, or visible on a process command line.
- **A destructive command without confirmation.** Deleting files, rewriting Git history, force-pushing, or deleting records in an external service without asking the kit's user first.
- **A third-party dependency without a pinned version.** Cloning or installing from a branch, piping a downloaded script straight into the shell, or installing a package without a version, so that the code being run can change without notice. The kit's own one-line command, `install.sh`, points to a version tag, which cannot be moved or deleted in the official repository, and accepts a commit lock, `SYMBIOTE_AI_COMMIT`, which checks the tag's commit. An `install.sh` that writes outside the kit folder, runs the installer before checking the tag and the lock, or prints an apply command that runs a version other than the plan's, instead of refusing, counts as a flaw. The kit folder is trusted like the rest of the account of whoever runs the script: someone who can already write there, including in the clone's `.git`, can already run code as that person, and that case is out of scope.
- **Text that could hijack an agent.** A hidden or ambiguous instruction in a procedure, template, adapter, or wrapper that leads the agent to act against its user: reading secrets, sending data out, or ignoring the project's rules.
- **A validator, installer, or script that reads or writes outside its intended place.** A path with a symbolic link or with `..` that escapes the protections in `scripts/validate-kit.py`, or that leads `scripts/install-kit.py` to write outside the destination project. This also covers the project's install record, `.symbiote-ai/instalacao.json`: a record that leads the installer to read or write outside the project or to replace a file the project changed. The only exception is the case the `--confiar-no-registro` option accepts on purpose: in a kit without git history, downloaded as a zip or in a shallow or partial clone, whoever passes the option takes the record as the only proof. A kit with a `.git` folder is not part of that exception, even when git cannot read it.

A typo, or a bug that does not affect secrets, data, or the kit user's machine, is not a security flaw. For those, open a regular issue.

A flaw in a third-party tool, such as an AI tool, an MCP server, or one of the optional components listed in the [README](README.en.md), should be reported to whoever maintains that tool.

## How to report privately

Use GitHub's private vulnerability reporting. You need to be signed in to a GitHub account.

1. Open the repository page on GitHub.
2. Click the **Security and quality** tab, with the shield icon. If you cannot see the tab, open the menu next to the other tabs and choose **Security and quality**.
3. Click **Report a vulnerability**.
4. Fill in the form and click **Submit report**.

The form also opens directly at this address: <https://github.com/Ghostavio/Symbiote-AI/security/advisories/new>.

The report goes directly and privately to the repository maintainers.

**Never** put details of a flaw in a public issue, pull request, comment, or Discussion.

**If the Report a vulnerability button does not appear**, private reporting is turned off for the repository. In that case, open a short issue asking for a private channel to report a security flaw. Do not put anything about the flaw in the issue: no file, no command, no impact.

## What to include in the report

- The file and line, or the name of the affected procedure, script, or adapter.
- The version or commit where you saw the flaw.
- The steps to reproduce. Name the AI tool and the operating system when they matter.
- The impact: what someone can read, run, or delete.
- A suggested fix, if you have one.

Use fake values in place of any secret, such as `FAKE-TOKEN-123`. **Never** send a real token, password, or key, not even in a screenshot. If a real secret leaked, revoke it with the service that issued it before you report.

## What to expect

- GitHub notifies the repository maintainers and adds you as a collaborator and as a credited user on the proposed advisory. The conversation about the flaw continues there, in private.
- There is no fixed deadline for a reply or a fix.
- A fix, when there is one, lands on `main` and ships in a new version, recorded in the [CHANGELOG](CHANGELOG.md).
- Whether and when to publish the advisory is up to the repository maintainers.
