# Scripts: registro de horas no 7pace, instalador do kit e checagem de escopo

## sync-7pace.sh

Registra entradas de tempo no [7pace Timetracker](https://www.7pace.com/) via REST API v3.2, integrado ao Azure DevOps Board.

O helper `time-entry-interval.py`, usado pelos adaptadores 7pace e Clockify, valida timestamps com fuso explícito e calcula o tempo decorrido sem depender do timezone do sistema operacional.

### Configuração rápida (via skill)

Se você usa uma ferramenta de AI compatível, invoque a skill **`/setup-7pace`**. Ela guia todo o processo escolhendo onde armazenar o token (macOS Keychain, 1Password, Bitwarden ou arquivo de configuração), de forma que **o token não passa pela conversa com a IA**.

O que o roteiro não garante: depois do setup, o token fica exportado no ambiente do shell, e a ferramenta de IA aberta a partir dele herda a variável e pode lê-la. O `sync-7pace.sh` entrega o cabeçalho ao `curl` pela entrada padrão, fora dos argumentos do `curl`, que são o que o `ps` lista, mas `bash -x` ou `set -x` imprimem o token. Os detalhes e a orientação para reduzir o risco (token de menor privilégio e validade curta, arquivo com permissão 600) estão em "O que este setup garante e o que não garante", no [`setup-7pace`](../processes/setup-7pace.md).

### Configuração manual

1. **Obter token do 7pace:** Settings > Reporting and API > Create New Token

2. **Configurar env vars** (recomendado: via secret manager para encryption-at-rest):

   **Opção A (macOS Keychain)**, recomendada para Mac:
   ```bash
   # Salvar (vai pedir o token interativamente — silent input)
   security add-generic-password -s '7pace-api-token' -a "$USER" -w
   # No ~/.zshrc:
   export SEVENPACE_API_TOKEN=$(security find-generic-password -s '7pace-api-token' -w 2>/dev/null)
   export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
   ```

   **Opção B (1Password ou Bitwarden)**: siga as opções 2 e 3 do [`setup-7pace`](../processes/setup-7pace.md). O item é criado no app do gerenciador, não com o token na linha de comando. No 1Password, trave o app depois que o shell carregar o token e antes de abrir a ferramenta de IA. No Bitwarden, uma função lê o token sob demanda e trava o cofre de novo, sem exportar a sessão do cofre (`BW_SESSION`) no rc.

   **Opção C (direto em `~/.zshrc`)**: token em texto puro num arquivo seu; deixe o rc com `chmod 600`.
   ```bash
   export SEVENPACE_API_TOKEN='seu-token'
   export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'
   ```

   **Opção D (`.env` legado)**, deprecada e mantida pra retrocompat:
   `.claude/integrations/timetracking/.env` ainda funciona como fallback, mas migrar para env vars exportados é recomendado. Ao migrar, tire do arquivo só as linhas `SEVENPACE_*`: as `CLOCKIFY_*` do mesmo arquivo continuam valendo para o Clockify (ver "Migração de `.env` legado" no [`setup-7pace`](../processes/setup-7pace.md)).

3. **Recarregar shell:** `source ~/.zshrc` (ou abra novo terminal)

### Uso

```bash
# Registrar tempo em um work item
./scripts/sync-7pace.sh \
  --description "FASE 1: Camada de domínio" \
  --start "2026-01-14T14:00:00-03:00" \
  --end "2026-01-14T16:00:00-03:00" \
  --work-item-id 1234 \
  --activity-type "Desenvolvimento"

# Dry run (mostra o que seria enviado, sem criar)
./scripts/sync-7pace.sh \
  --description "FASE 1: Camada de domínio" \
  --start "2026-01-14T14:00:00-03:00" \
  --end "2026-01-14T16:00:00-03:00" \
  --work-item-id 1234 \
  --dry-run
```

### Parâmetros

| Parâmetro         | Obrigatório | Descrição                                                   |
| ----------------- | ----------- | ----------------------------------------------------------- |
| `--description`   | Sim         | Descrição da atividade                                      |
| `--start`         | Sim         | Início ISO 8601 com fuso explícito (ex: `2026-01-14T14:00:00-03:00`) |
| `--end`           | Sim         | Fim ISO 8601 com fuso explícito                             |
| `--work-item-id`  | Sim         | ID do work item no Azure DevOps                             |
| `--activity-type` | Não         | Tipo de atividade (default: `Desenvolvimento`)              |
| `--dry-run`       | Não         | Mostra o JSON sem carregar credenciais nem chamar a API    |

### Activity Types disponíveis

Nomes de exemplo: ajuste à taxonomia do seu tenant e registre-os na seção Registro de Horas da referência do projeto.

| Nome              | Descrição                              |
| ----------------- | -------------------------------------- |
| `Desenvolvimento` | Implementação de código (default)      |
| `Operação`        | Documentação, configuração, evidências |
| `Reunião`         | Reuniões                               |
| `Rituais Scrum`   | Daily, planning, review, retro         |
| `Planejamento`    | Planejamento de tarefas                |
| `Homologação`     | Testes e validação                     |
| `Treinamento`     | Capacitação                            |

### Integração com workflow AI

O orquestrador chama este script durante o workflow de implementação (seções 4.4 e 5.5 do `docs/workflow.md`), conforme a linha de registrar horas da [política de automação](../templates/project-reference.template.md#política-de-automação) da referência do projeto. No padrão do kit, cada envio real espera a confirmação do usuário:

1. Antes de despachar subagente → registra start time no diário
2. Após entrega + code review → consulta `git log -1 --format=%aI` para end time ISO 8601 com offset
3. Roda o `--dry-run`, espera a confirmação quando a política a exige e chama `sync-7pace.sh` com os timestamps para registrar no 7pace

## Instalador do kit (`install-kit.py`)

O `install-kit.py` fica no repositório do kit e não é copiado para o projeto. Ele instala o kit num projeto a partir de uma lista única, o `install-manifest.json`, que também fica no kit. Roda com Python 3, só com a biblioteca padrão, em Linux, macOS e Windows (no Windows, use `py` no lugar de `python3` se o `python3` não existir).

### Uso

Os comandos abaixo rodam na pasta do kit. De outra pasta, use o caminho do script: `python3 <kit>/scripts/install-kit.py <projeto>`.

```bash
# Plano: mostra o que faria e não grava nada
python3 scripts/install-kit.py /caminho/do/projeto

# Com adaptadores (o padrão é nenhum)
python3 scripts/install-kit.py /caminho/do/projeto --adaptador stacks/react --adaptador cloud/aws

# Aplicar: copia só os arquivos novos
python3 scripts/install-kit.py /caminho/do/projeto --aplicar

# Saída estruturada, para scripts e agentes
python3 scripts/install-kit.py /caminho/do/projeto --json
```

Rode o plano primeiro e só aplique depois de ler a lista. No `simbiose`, o plano do instalador entra no plano que a pessoa aprova.

### O que o plano mostra

Cada arquivo aparece pelo nome, em uma destas situações:

| Situação | O que quer dizer | Com `--aplicar` |
| --- | --- | --- |
| novo | não existe no projeto | é copiado |
| igual | existe com o mesmo conteúdo | nada muda |
| conflito | existe com conteúdo diferente | fica como está |
| fusão pendente | arquivo de instrução ou de configuração que o projeto já tem | fica como está; o `integrar` funde com a sua aprovação |
| bloqueado | o caminho passa por um link simbólico, por uma pasta `.git` ou pela pasta do kit, o lugar já tem algo que não é arquivo, o instalador não conseguiu ler o lugar ou o arquivo do kit, ou o sistema de arquivos do projeto não permite publicar a cópia inteira sem risco de sobrescrever | nada é gravado |

A fusão pendente vale para `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.claude/settings.json`, `.cursor/settings.json` e o `.gitignore` do projeto. Esses arquivos nunca são sobrescritos.

### A lista de instalação

O `install-manifest.json` classifica cada arquivo rastreado do kit em uma, e só uma, destas listas:

- `install`: vai para o projeto (processos, invólucros das ferramentas, `AGENTS.md`, `GEMINI.md`, a referência do projeto, as configurações das ferramentas, os modelos, os documentos de `docs/`, os scripts de horas e a checagem de escopo);
- `kit_only`: fica só no kit (README, guias de contribuição e de segurança, licença, NOTICE, CHANGELOG, `.gitignore`, CI, testes, `i18n/`, identidade visual, o validador e o próprio instalador);
- `adapters`: os adaptadores, que só entram quando escolhidos com `--adaptador`.

A lista `merge` traz os caminhos que o plano marca como fusão pendente. O `validate-kit.py` reprova um arquivo rastreado que não esteja em nenhuma lista, ou que esteja em mais de uma, e uma entrada de `install` que não corresponda a nenhum arquivo. Ao criar um arquivo no kit, classifique-o.

Quando o kit é um checkout git, o instalador e o validador leem a mesma lista: os arquivos rastreados pelo git. Um arquivo local que não está no git, como um rascunho ou um `.dev.vars` dentro de um adaptador, não vai para o projeto. Fora do git, por exemplo num kit baixado em zip, a lista vem das pastas do kit, e o plano avisa. Nesse caso ficam de fora também `.dev.vars`, `.envrc`, `*.pem`, `credentials*.json` e `node_modules/`, mas um outro arquivo deixado nas pastas entra: confira os novos antes de aplicar.

O validador fica no kit porque confere a montagem do próprio kit. Num projeto que seguiu o `integrar`, sem os invólucros das ferramentas que não usa ou com `node_modules`, ele daria erros que não são do projeto.

### Garantias

- O destino precisa ser uma pasta existente. O próprio kit, uma pasta dentro dele e uma pasta `.git` são recusados.
- Nada é gravado fora do destino, e o instalador não segue link simbólico nem, no Windows, junction.
- Nunca sobrescreve e nunca apaga. Não existe opção de forçar.
- Não toca na pasta `.git`, não copia arquivo `.env` e não mexe em manifesto de pacote do projeto (`package.json`, `pyproject.toml` e afins).
- Rodar de novo dá o mesmo resultado: o que foi copiado aparece como igual.
- Cada arquivo é gravado num temporário da mesma pasta e só então publicado, com um hard link ou, num sistema de arquivos sem hard link, com uma troca de nome que falha se o arquivo já existir. Se o processo for morto no meio da cópia, o arquivo do kit fica inteiro ou não fica, e pode sobrar um `.install-kit-*.tmp`, que você apaga à mão. Num sistema de arquivos sem nenhum dos dois, como o exFAT no macOS, o arquivo fica bloqueado: copie à mão ou instale com o projeto num disco que aceite hard link. Com Ctrl-C, o instalador para, mostra o que já copiou e sai com o código 130; rode de novo para copiar o resto.
- Não oferece escolha por ferramenta de IA. Todos os invólucros entram, e o `integrar` retira os que o time não usa, preservando os arquivos neutros que ficam em `.claude/`.
- Não atualiza um kit já instalado. Depois do `integrar`, os arquivos do projeto mudam e aparecem como conflito; trazer uma versão nova do kit é trabalho de comparação, feito à mão.

### Códigos de saída

| Código | Quando |
| --- | --- |
| 0 | sem conflito, bloqueio nem fusão pendente; no plano, pode haver arquivos novos a copiar |
| 1 | há conflito ou arquivo bloqueado |
| 2 | erro de uso ou destino recusado; nada foi gravado |
| 3 | sem conflito, mas com fusão pendente |
| 130 | interrompido com Ctrl-C; o resumo mostra o que já foi copiado |

O código não diz quantos arquivos faltam copiar. Com `--json`, o `contagem.novo` do plano diz quantos o `--aplicar` copiaria. O código 3 continua depois da fusão, porque o instalador não sabe se ela foi feita: num projeto com `.gitignore`, ou com um `AGENTS.md` diferente do kit, ele aparece sempre. Um erro de uso com `--json` também sai em JSON, com o campo `erro`.

## Checagem de escopo (`check-scope.py`)

O `check-scope.py` compara os arquivos que mudaram com a lista de arquivos da story ou do plano. Ele mostra os arquivos mudados que estão fora da lista e os itens da lista que ninguém tocou. Vai para o projeto que adota o kit, e o [`phase-code-review`](../processes/phase-code-review.md) o roda quando a story tem a lista. Roda com Python 3, só com a biblioteca padrão, e precisa do git.

### Uso

Os comandos rodam na raiz do repositório do projeto. De outra pasta, acrescente `--repo <pasta do repositório>`.

```bash
# Os commits do ramo desde a base
python3 scripts/check-scope.py <story ou plano> --base main

# Também o que ainda não foi commitado
python3 scripts/check-scope.py <story ou plano> --base main --nao-commitados

# Só as listas das tasks de uma fase, num plano com todas as tasks
python3 scripts/check-scope.py docs/plano-implementacao.md --base <base da fase> --secao "Task 3" --secao "Task 4"

# Saída estruturada, para scripts e agentes
python3 scripts/check-scope.py <story ou plano> --base main --json
```

A `--base` é o ramo, a tag ou o commit de onde o trabalho saiu, e não tem padrão.

### A lista que o script lê

O script lê o campo **Arquivos a criar/editar:** do [modelo de story](../templates/story.template.md), com um item por caminho, entre crases, relativo à raiz do repositório:

```markdown
- **Arquivos a criar/editar:**
  - `src/pedidos/cancelar.py`
  - `src/pedidos/testes/`
  - `docs/**/*.md`
```

- Uma pasta termina em `/` e cobre tudo dentro dela. Um item sem curinga também cobre o que fica abaixo dele, sem olhar o disco: vale para uma pasta listada sem a barra, mesmo que ela tenha sido apagada no ramo. Um item com curinga cobre só o que ele casa; para cobrir o que fica abaixo, termine-o em `/`.
- `*` vale dentro de um trecho do caminho e não atravessa `/`, `?` vale um caractere e `**` vale qualquer número de pastas.
- Os colchetes valem como texto: `app/[slug]/page.tsx`, a rota dinâmica de vários frameworks, é o próprio arquivo.
- Só o primeiro trecho entre crases de cada item é o caminho. Se outro trecho do item parece um caminho, com `/` ou extensão e sem espaço, o script avisa. Um item sem crases, um marcador do modelo como `<caminho/do/arquivo>` e um caminho absoluto ou com `..` ficam de fora e aparecem nos avisos.
- Só os itens do primeiro nível abaixo do campo trazem caminhos. Um subitem com crases fica de fora e aparece nos avisos.
- Linhas em branco, linhas que continuam um item e blocos de código dentro da lista não a interrompem. A lista acaba no campo seguinte, num título ou num texto na indentação do campo. Se ainda houver itens indentados depois desse texto, o script avisa.
- Um campo dentro de um bloco de código, como um exemplo, não é lido.
- Num plano com várias listas, vale a união delas. Com `--secao <título>`, só valem as listas da seção cujo título começa com esse texto, até o título seguinte do mesmo nível ou acima. O título é a linha que começa com `#`; maiúsculas, espaços repetidos e os `#` do fim não contam, e `Task 1` não pega `Task 10`. Se o texto é o começo de mais de um título, como `Task 1` diante de `Task 1: API` e `Task 1: UI`, é erro de uso, e o script lista esses títulos com a linha de cada um; passe um começo que só um deles tenha. O título inteiro vale mesmo quando é o começo de outro, como `Task 3` diante de `Task 3.1`. Repita a opção para mais de uma seção. Uma seção que não existe é erro de uso.
- Maiúsculas e minúsculas contam. Os acentos valem nas duas formas do Unicode, compostos (NFC) ou decompostos (NFD), como alguns editores gravam.

Se o arquivo não tem o campo, ou o campo não tem nenhum caminho entre crases, o script diz qual dos dois aconteceu e sai com o código 3.

### O que conta como mudado

- Sem opção, os arquivos que mudaram entre o último commit em comum da base com o HEAD e o HEAD, como em `git diff --name-only <base>...HEAD`. O que mudou só na base, depois que o ramo saiu dela, não conta.
- Com `--nao-commitados`, também o que está no índice, o que mudou na árvore de trabalho e os arquivos novos que o `.gitignore` não ignora, como no `git status`. Um arquivo que só mudou de carimbo de tempo, sem mudar o conteúdo, não conta.
- Um arquivo renomeado conta pelos dois caminhos, o antigo e o novo.
- O próprio arquivo da story ou do plano, se mudou no ramo e não está na lista, aparece fora da lista.

### O que a saída mostra

| Seção | O que quer dizer |
| --- | --- |
| fora da lista | mudou e nenhum item da lista o cobre |
| da lista e não tocados | item da lista que não cobre nenhum arquivo mudado |
| na lista e mudados | mudou e algum item da lista o cobre |
| avisos | itens que o script não leu, com o motivo |

Um arquivo fora da lista pode ser desvio do escopo ou esquecimento da lista. Quem decide é a pessoa. O script só informa: não desfaz nada e não muda arquivo, índice nem ramo. O que não foi commitado vem do `git status`, rodado sem as travas opcionais (`GIT_OPTIONAL_LOCKS=0`), que assim não regrava o índice e não conta o arquivo que só mudou de carimbo de tempo. O script não usa o `git diff` da árvore de trabalho, que regrava o índice mesmo com essa variável.

### Códigos de saída

| Código | Quando |
| --- | --- |
| 0 | nenhum arquivo mudado fora da lista; pode haver item da lista não tocado |
| 1 | há arquivo mudado fora da lista |
| 2 | erro de uso: story, pasta, base ou seção que não existe, seção que casa com mais de um título, pasta fora de um repositório git ou git indisponível |
| 3 | a story (ou a seção pedida) não tem o campo, ou o campo não tem nenhum caminho entre crases |
| 130 | interrompido com Ctrl-C |

Com `--json`, a saída traz `secoes`, `lista`, `mudados`, `na_lista`, `fora_da_lista`, `nao_tocados`, `avisos`, `lista_encontrada`, `motivo` e `codigo_saida`. Um erro de uso com `--json` também sai em JSON, com o campo `erro`.
