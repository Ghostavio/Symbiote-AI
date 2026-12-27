# Scripts: registro de horas no 7pace, instalação do kit, checagem de escopo, canal entre agentes e conferidor do Wiki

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

3. Exporte também `SEVENPACE_BASE_URL` com o endereço HTTPS do seu tenant. O envio exige essa variável mesmo quando a URL do projeto já aparece no script. O `.env` legado só é lido quando o token não está exportado.

4. Recarregue o shell com `source ~/.zshrc` ou abra um novo terminal.

### Uso

A descrição entra por arquivo, nunca no texto do comando. Crie uma pasta temporária fora do repositório com `mktemp -d`, que mostra o caminho (`<pasta>` abaixo), e grave nela a descrição em `descricao.txt`, numa linha só, com a ferramenta de edição de arquivos (não pelo shell), como `FASE 1: Camada de domínio`. O comando só roda se o arquivo existe e tem texto. O passo a passo, com a limpeza do arquivo e da pasta no fim, está no Passo 2 do [`timesync`](../processes/timesync.md).

```bash
# Registrar tempo em um work item
grep -q '[^[:space:]]' "<pasta>/descricao.txt" && ./scripts/sync-7pace.sh \
  --description "$(cat "<pasta>/descricao.txt")" \
  --start "2026-01-14T14:00:00-03:00" \
  --end "2026-01-14T16:00:00-03:00" \
  --work-item-id 1234 \
  --activity-type "Desenvolvimento"

# Dry run (mostra o que seria enviado, sem criar)
grep -q '[^[:space:]]' "<pasta>/descricao.txt" && ./scripts/sync-7pace.sh \
  --description "$(cat "<pasta>/descricao.txt")" \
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

Mapeie os tipos que usa no bloco `Activity Type IDs` de `scripts/sync-7pace.sh` e registre-os na seção Registro de Horas da referência do projeto. Os nomes da tabela são exemplos. Veja [como obter os IDs do seu tenant](../processes/setup-7pace.md).

Na simulação, `--dry-run` mostra o ID ou o marcador que falta substituir. No envio, um ID vazio, com espaços ou com `<` ou `>` interrompe a operação antes da primeira requisição. A verificação vale só para o tipo selecionado. O uso isolado do Clockify continua independente do 7pace.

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

## Instalação de uma linha (`install.sh`)

O `install.sh` fica na raiz do repositório do kit e não é copiado para o projeto. Ele não é um segundo instalador: deixa o kit na máquina, numa versão lançada, e roda o [`install-kit.py`](#instalador-do-kit-install-kitpy) no projeto, com as opções que você passar. Roda com `sh` em Linux e macOS e precisa do git e do Python 3. No Windows, use o WSL ou o Git Bash, ou rode o `install-kit.py` de um clone do kit.

### Uso

Troque `vX.Y.Z` por uma versão lançada do kit, a partir da que trouxe o `install.sh` (veja o CHANGELOG). As tags até a v0.4.0 não têm o script: com elas, o endereço não existe e o `curl -f` para sem rodar nada. O endereço aponta sempre para uma tag, nunca para um ramo, para o código que roda não mudar sem aviso. No repositório oficial, uma regra impede mover ou apagar as tags de versão. Num espelho ou fork, que pode não ter essa regra, use a trava por commit.

```bash
# Plano: deixa o kit na máquina e mostra o que faria, sem gravar nada no projeto
curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/vX.Y.Z/install.sh | sh -s -- /caminho/do/projeto

# Para ler o script antes de rodar, em dois passos
curl -fsSLO https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/vX.Y.Z/install.sh
sh install.sh /caminho/do/projeto
```

Sem caminho, o projeto é a pasta atual. As opções do instalador, como `--adaptador` e `--json`, vão depois do caminho. Depois do plano, o script mostra o comando pronto para aplicar, que roda o `install-kit.py` do clone sem baixar nada de novo. O comando aparece quando o instalador sai com o código 0, 1 ou 3: com conflito, bloqueio ou fusão pendente, o `--aplicar` ainda copia os arquivos novos e grava o registro, e deixa o resto como está. O código 1 também vem de um kit mais antigo ou de outro ramo que o do registro, com o qual o `--aplicar` não grava nada, e de uma falha inesperada do Python, que mostra um traceback no lugar do plano. Por isso, no código 1, o script diz para rodar o comando só se o plano pedir o `--aplicar`. Num erro do instalador, o código 2, ou num Ctrl-C, o comando não aparece. O comando começa com um `cd` para a pasta onde o script rodou: colado em outra pasta, vale para o mesmo projeto. Em seguida, ele volta o clone ao commit do plano, com `git checkout --quiet --detach`, e só então roda o instalador. Assim, colado depois de um plano de outra versão, ele aplica a versão do próprio plano. O comando roda no seu shell, onde pode haver um `GIT_DIR` ou outra variável que leve o git a outro repositório ou a objetos, histórico ou configuração de fora do clone. Por isso, o checkout usa `--git-dir` e `--work-tree`, que valem acima do `GIT_DIR` e do `GIT_WORK_TREE` e não deixam o git procurar um `.git` fora do kit, e o `env -u` tira as outras variáveis que o script e o instalador também tiram, como o `GIT_INDEX_FILE`, o `GIT_ALTERNATE_OBJECT_DIRECTORIES` e o `GIT_CONFIG_PARAMETERS`. Se o git não consegue pôr o clone no commit, ele diz a causa, e o instalador não roda: com a pasta do kit apagada, num clone sem esse commit ou com uma mudança local que o checkout sobrescreveria. Um kit apagado e clonado de novo serve, se tiver o commit, que fixa o conteúdo. Uma mudança local que o checkout não toca fica no clone. Num arquivo mexido que vai para o projeto, o instalador a aponta e marca a versão no registro, como diz [O registro de instalação](#o-registro-de-instalação). Um arquivo apagado do disco do clone fica bloqueado no plano, com a causa, e o código de saída é 1. Uma deleção que já está no índice do clone, como a de um `git rm`, não é vista: o arquivo sai do plano sem aviso, e o registro não a marca. O comando garante o commit, e a pasta do kit continua confiada como o resto da sua conta. Com `--aplicar`, o instalador copia os arquivos novos e grava o registro de instalação.

### O que faz e o que não faz

1. Confere que há git e python3.
2. Aceita só uma tag de versão no formato `vMAIOR.MENOR.CORREÇÃO`. Um ramo, um commit ou outro nome é recusado.
3. Se a pasta do kit não existe, clona o repositório inteiro, com o histórico, que o modo de atualizar usa. Se existe, só segue quando ela é um clone com a origin esperada, na configuração do próprio clone, com os arquivos que ela inclui, e sem mudança local, nem arquivo novo, e então busca as tags. A busca usa o endereço de `SYMBIOTE_AI_REPO`, o mesmo da conferência. Antes, tira do ambiente as variáveis do git listadas em [Variáveis](#variáveis); o resto do ambiente e a configuração global e de sistema do git continuam valendo.
4. Confere que a tag existe e, com `SYMBIOTE_AI_COMMIT`, que ela aponta para esse commit. Depois, põe o clone na tag, com o HEAD destacado.
5. Diz a versão, o commit e a pasta do kit e roda `python3 -I -B <kit>/scripts/install-kit.py` com o projeto e as opções. O `-I` deixa de fora os módulos da pasta do clone e as variáveis `PYTHON*`, e o `-B` não deixa `__pycache__` no clone. O código de saída é o do instalador.

O script não usa sudo, não mexe no PATH nem no perfil do shell e só grava na pasta do kit, onde o git põe o clone na versão pedida. Ele mesmo nunca apaga nada. Uma pasta do kit que é link simbólico, que não é um clone, que tem outra origin ou que tem mudança local fica como está: o script para e diz o que fazer. As mensagens dele vão para a saída de erro, com o prefixo `symbiote-ai:`, e a saída padrão fica só com a do instalador, inclusive com `--json`. Uma recusa sai com o código 2, antes de rodar o instalador.

### Variáveis

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `SYMBIOTE_AI_VERSION` | a versão gravada no script | instalar outra versão lançada, como `v0.4.0` |
| `SYMBIOTE_AI_COMMIT` | nenhum | trava: o commit, com 40 dígitos hexadecimais, que a tag precisa ter |
| `SYMBIOTE_AI_HOME` | `${XDG_DATA_HOME:-$HOME/.local/share}/symbiote-ai` | a pasta base; o kit fica em `kit/`, dentro dela. Um `XDG_DATA_HOME` relativo é ignorado, e sem `HOME` nem um `XDG_DATA_HOME` absoluto esta variável é obrigatória. Uma pasta base com dois-pontos é recusada, porque o git os lê como separador no limite da busca por um `.git` |
| `SYMBIOTE_AI_REPO` | `https://github.com/Ghostavio/Symbiote-AI.git` | outro endereço, como um espelho ou um fork, sem usuário nem senha num endereço `http`, `https`, `ftp` ou `ftps` |

A variável vai antes do `sh`, que é quem roda o script: `curl -fsSL <endereço> | SYMBIOTE_AI_COMMIT=<commit> sh -s -- /caminho/do/projeto`. O commit de uma tag aparece com `git ls-remote https://github.com/Ghostavio/Symbiote-AI.git 'refs/tags/vX.Y.Z' 'refs/tags/vX.Y.Z^{}'`: numa tag anotada, é o da linha que termina em `^{}`; numa tag leve, o da única linha. A trava confere o commit da tag que o script põe no lugar, e não o próprio `install.sh` que o curl baixou: para conferir o script também, use a forma em dois passos e leia-o antes de rodar. A trava também não protege de quem já grava na pasta do kit, que é confiada como o resto da sua conta. A configuração e os ganchos do `.git` do clone, como um `core.fsmonitor`, um gancho `post-checkout` ou um arquivo marcado com `git update-index --assume-unchanged`, valem como o git manda, antes ou depois da trava. Quem consegue gravar ali já consegue rodar código como você.

Não ponha usuário nem senha no `SYMBIOTE_AI_REPO`: o git receberia o endereço inteiro nos argumentos e o gravaria na origin do clone. Por isso, o script recusa um endereço `http`, `https`, `ftp` ou `ftps` com usuário ou senha, com o esquema em qualquer caixa, como `HTTPS://`, também na forma `<transporte>::<endereço>` do git, como `https::https://host/caminho`. A recusa sai com o código 2, antes de chamar o git e sem mostrar o endereço. Só conta a parte entre o `://` e a primeira barra, `?` ou `#`, ou do começo até elas, quando não há `://`: uma arroba no caminho não é credencial. Uma barra crua na senha fecha essa parte antes da arroba: o script não recusa o endereço, o git o recebe nos argumentos, e as mensagens do script e do git mostram a senha. Um endereço com três barras depois do esquema, como `http:///usuario:senha@host/caminho`, também escapa da recusa: o git o aceita e grava a senha na origin. Com uma barra só depois de um transporte, como `http::http:/usuario:senha@host/caminho`, o git para antes da rede, mas as mensagens mostram a senha. Para um espelho privado, use um credential helper do git ou SSH. O usuário do SSH, como em `ssh://usuario@host/caminho` ou em `usuario@host:caminho`, continua valendo.

Antes de chamar o git, o script e o instalador tiram do ambiente estas variáveis do git: `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_GRAFT_FILE`, `GIT_SHALLOW_FILE`, `GIT_CONFIG`, `GIT_CONFIG_PARAMETERS` e `GIT_CONFIG_COUNT`. A configuração do git, como `http.proxy` e `http.sslCAInfo`, vai na global do git, com `git config --global`. Para um endereço `https://`, as variáveis `HTTPS_PROXY` e `GIT_SSL_CAINFO` continuam valendo. Se o clone ou a busca falha, a mensagem de erro cita, entre o `GIT_CONFIG_COUNT` e o `GIT_CONFIG_PARAMETERS`, os nomes dos que passaram alguma configuração, nunca os valores. O `GIT_CONFIG` sozinho só vale para o `git config`, não para o clone nem para a busca, e a mensagem não o cita. O resto do ambiente e a configuração global e de sistema do git continuam valendo, como em qualquer comando git: rode o script num ambiente em que você confia.

### Onde o kit fica e como atualizar

O kit fica em `~/.local/share/symbiote-ai/kit`, ou em `$XDG_DATA_HOME/symbiote-ai/kit` quando esse caminho é absoluto, ou em `$SYMBIOTE_AI_HOME/kit`. Para atualizar um projeto que já tem o kit, rode o `install.sh` de novo com a versão nova e `--atualizar`: primeiro o plano, depois com `--atualizar --aplicar`. O script reaproveita o clone, busca as tags e o põe na versão nova. Os detalhes estão em [O modo de atualizar](#o-modo-de-atualizar). Para tirar o kit da máquina, apague a pasta à mão: o script nunca apaga.

## Instalador do kit (`install-kit.py`)

O `install-kit.py` fica no repositório do kit e não é copiado para o projeto. Ele instala o kit num projeto a partir de uma lista única, o `install-manifest.json`, que também fica no kit. Roda com Python 3, só com a biblioteca padrão, em Linux, macOS e Windows (no Windows, use `py` no lugar de `python3` se o `python3` não existir).

### Uso

Os comandos abaixo rodam na pasta do kit. De outra pasta, use o caminho do script: `python3 <kit>/scripts/install-kit.py <projeto>`.

```bash
# Plano: mostra o que faria e não grava nada
python3 scripts/install-kit.py /caminho/do/projeto

# Com adaptadores (o padrão é nenhum, ou os do registro de instalação)
python3 scripts/install-kit.py /caminho/do/projeto --adaptador stacks/react --adaptador cloud/aws

# Aplicar: copia só os arquivos novos e grava o registro de instalação
python3 scripts/install-kit.py /caminho/do/projeto --aplicar

# Plano da atualização, num projeto que já tem o kit: não grava nada
python3 scripts/install-kit.py /caminho/do/projeto --atualizar

# Atualização: copia os novos e troca os arquivos que o projeto não mexeu
python3 scripts/install-kit.py /caminho/do/projeto --atualizar --aplicar

# Num kit sem histórico do git, aceita o registro como única prova
python3 scripts/install-kit.py /caminho/do/projeto --atualizar --confiar-no-registro

# Saída estruturada, para scripts e agentes
python3 scripts/install-kit.py /caminho/do/projeto --json
```

Rode o plano primeiro e só aplique depois de ler a lista. No `simbiose`, o plano do instalador entra no plano que a pessoa aprova.

### O que o plano mostra

Cada arquivo aparece pelo nome, em uma destas situações:

| Situação | O que quer dizer | Com `--aplicar` |
| --- | --- | --- |
| novo | não existe no projeto | é copiado |
| atualizável | só com `--atualizar`: existe com conteúdo diferente, o projeto não mexeu nele e o kit mudou o arquivo | é trocado pela versão do kit |
| igual | existe com o mesmo conteúdo; a diferença só no fim de linha, CRLF ou LF, não conta. Quando o arquivo do kit é executável e o do projeto não, o motivo avisa, fora do Windows | nada muda, nem a permissão |
| personalizado | o projeto mexeu, e o kit não mudou o arquivo desde a instalação; só aparece com o registro | fica como está |
| conflito | existe com conteúdo diferente, e não há prova aceita de que o projeto não mexeu | fica como está |
| fusão pendente | arquivo de instrução ou de configuração que o projeto já tem | fica como está; o `integrar` funde com a sua aprovação |
| removido pelo projeto | o registro diz que o kit já instalou o arquivo, e o projeto o tirou, mesmo que o caminho tenha saído do kit e voltado depois; num arquivo de adaptador, enquanto o adaptador está no registro | não volta |
| saiu do kit | está no registro, e o kit não o instala mais, ou ele é de um adaptador que saiu da escolha | fica como está; o instalador nunca apaga |
| bloqueado | o caminho passa por um link simbólico, por uma pasta `.git` ou pela pasta do kit, o lugar já tem algo que não é arquivo, o instalador não conseguiu ler o lugar ou o arquivo do kit, um dos dois mudou depois do plano, ou o sistema de arquivos do projeto não permite publicar a cópia inteira sem risco de sobrescrever. Também o arquivo do kit cujo caminho o registro recusa e o arquivo novo de um kit mais antigo ou de outro ramo que o do registro | nada é gravado |

A fusão pendente vale para `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.claude/settings.json`, `.cursor/settings.json` e o `.gitignore` do projeto. Esses arquivos nunca são trocados, nem com `--atualizar`. Quando o registro mostra que o kit mudou um deles desde a instalação, o plano avisa no motivo.

Sem `--atualizar`, um arquivo que existe com conteúdo diferente do kit é conflito, mesmo que o projeto não tenha mexido nele.

### O registro de instalação

Com `--aplicar`, o instalador grava no projeto o `.symbiote-ai/instalacao.json`. O arquivo fica numa pasta com o nome do kit, fora das pastas das ferramentas de IA, que o `integrar` pode tirar, e fora de qualquer lista do kit. Versione-o com o projeto e não o edite à mão.

Ele traz:

- `formato`: o número de versão do formato, hoje 1;
- `kit`: a versão (`git describe`) e o commit do kit que copiou ou trocou um arquivo pela última vez, ou `null` num kit fora do git; uma execução que não grava nenhum arquivo mantém o valor anterior. O commit só avança: veja [O kit diante do registro](#o-kit-diante-do-registro). Quando um arquivo do kit que vai para o projeto tem mudança local que não foi para commit, a versão termina em `, com mudanças locais`, e o plano avisa e lista esses arquivos. Um arquivo rastreado que foi apagado do disco do clone fica bloqueado no plano, com o motivo. Uma deleção que já está no índice, como a de um `git rm`, não é vista: o arquivo sai do plano sem aviso. O instalador descobre isso com `git ls-tree` e `git cat-file`, que só leem, sem contar o fim de linha;
- `kit_nao_conferido`: opcional. A versão e o commit do kit da última aplicação, quando ele não pôde ser conferido com o commit de `kit`, como um kit sem histórico. Um registro sem esse campo continua sendo lido;
- `adaptadores`: os adaptadores escolhidos;
- `arquivos`: cada caminho com o SHA-256 do conteúdo que o kit instalou. Num arquivo de texto, o fim de linha CRLF vale como LF, porque o git do projeto pode converter um no outro; um arquivo com byte nulo vale byte a byte.

Entram no registro os arquivos que o instalador copiou ou trocou e os que já estavam iguais ao kit. Um conflito, um personalizado ou uma fusão pendente guarda o hash da instalação anterior. Um arquivo que o projeto tirou continua no registro, para não voltar, mesmo quando o caminho também sai do kit: se o caminho voltar ao kit, ele aparece como removido pelo projeto e não é recriado. Essa marca vale enquanto o registro acompanha o caminho. Num arquivo do núcleo do kit, vale sempre. Num arquivo de adaptador, vale enquanto o adaptador está no registro: quando ele sai, com `--trocar-adaptadores`, as marcas dos arquivos dele que o projeto tirou saem junto, e uma nova escolha explícita do adaptador traz esses arquivos como novos. O plano lista essas marcas antes de o `--aplicar` tirá-las. Os arquivos do adaptador que o projeto ainda tem quando ele sai continuam no registro, como saiu do kit, para o plano dizer se o projeto mexeu neles. Se o projeto os apagar depois, eles também voltam como novos quando o adaptador é escolhido de novo: fora do registro, o adaptador não marca nenhum arquivo como removido pelo projeto. Na volta do adaptador, o hash anterior de um arquivo dele só continua no registro se o projeto tem o arquivo, ou se o instalador não conseguiu olhar o caminho, como numa pasta sem permissão de leitura: sem saber se o arquivo está lá, o registro mantém o que dizia dele. O que falta e não pôde ser posto no lugar, por outra coisa no caminho, como uma pasta que virou arquivo ou um link, por um arquivo que o kit não entregou ou por uma cópia que falhou, sai do registro e segue como novo na execução seguinte. Se o arquivo de fato faltava na pasta sem leitura, ele aparece como removido pelo projeto quando a leitura volta, e tirar o adaptador e escolhê-lo de novo o traz como novo. O registro é gravado de uma vez, num temporário da mesma pasta, e só quando muda. Ele é criado quando o `--aplicar` copia um arquivo ou encontra um igual ao do kit; sem nenhum dos dois, não é criado.

O registro vem do projeto, e o instalador o lê como entrada não confiável. Um registro que não é JSON, aninhado demais, com chave repetida ou desconhecida, de formato mais novo, com hash fora do padrão, com caminho absoluto, com `..`, com `.git`, com barra invertida, com dois pontos, com caractere de controle ou com texto que não existe em UTF-8, de `.env` ou de manifesto de pacote, com mais de 4 MiB, que é um link simbólico ou que fica numa pasta que é link faz o instalador sair com o código 2, sem gravar nada. Confira o arquivo pelo histórico do git do projeto antes de rodar de novo.

O caminho com um nome que só o Windows não grava como está é diferente, porque um instalador anterior o aceitava e o gravava no registro. Esse nome tem um dos caracteres `< > " | ? *`, um trecho com espaço ou ponto no fim, ou um trecho com um nome que o Windows reserva, como `CON`, `NUL`, `AUX`, `COM1` ou `LPT1`, com ou sem extensão. Num registro, esse caminho, ou um adaptador com esse nome, fica de lado: o instalador lê o resto do registro, não usa o caminho, não o abre no disco e não o compara com o kit. O plano lista o que ficou de lado, o `--json` traz isso em `registro.caminhos_recusados` e `registro.adaptadores_recusados`, e o registro seguinte sai sem esses nomes. O arquivo fica no projeto como está.

A seleção dos arquivos do kit usa a regra inteira, com os nomes que só o Windows não grava. Um arquivo do kit cujo caminho o registro recusa, como `docs/visao:geral.md` ou `docs/aux.md`, fica bloqueado no plano, com o motivo, e não é copiado. Antes de gravar, o registro novo passa pelo mesmo leitor, sem pôr nada de lado: o instalador nunca grava um registro que ele mesmo recusa ler. Um adaptador cujo nome o registro recusa não pode ser escolhido.

Com registro, os adaptadores são os dele, e um `--adaptador` com outra lista é recusado. Para mudar, liste com `--adaptador` todos os que o projeto deve ter e acrescente `--trocar-adaptadores`; sozinho, ele tira todos. Os arquivos de um adaptador que saiu da escolha e que o projeto ainda tem aparecem como saiu do kit e ficam no projeto.

Sem registro, o padrão é nenhum adaptador, e o instalador não escolhe sozinho os que o projeto já tem. O plano mostra os adaptadores do kit que o projeto tem em `adapters/<categoria>/<id>/adapter.json` e que ficam fora da escolha, com a opção que os inclui: sem registro, um `--adaptador` para cada um; com registro, a lista inteira com `--trocar-adaptadores`.

### O kit diante do registro

Com registro, o instalador compara o kit com o commit do kit que gravou o registro, com ou sem `--atualizar`. A comparação roda `git merge-base --is-ancestor` no clone do kit, que só lê. O resultado é um destes:

- **O mesmo commit ou um mais novo,** que contém o commit do registro. Valem as regras de sempre, e o `--aplicar` que copia ou troca um arquivo grava no registro o commit deste kit.
- **Mais antigo ou de outro ramo,** quando o commit do registro não está no histórico do kit. Nada deste kit vai para o projeto: o arquivo novo fica bloqueado, o que difere fica como conflito, e o `--aplicar` não grava nenhum arquivo nem o registro. O plano diz por quê, e o código de saída é 1. Para instalar ou atualizar, use um kit que tenha o commit do registro. Sem essa regra, o kit antigo copiaria um arquivo que a versão do registro já tirou e gravaria o próprio commit no registro. Na execução seguinte, ele se veria como o mesmo commit e trocaria arquivos pela versão antiga. Num clone raso ou parcial, o histórico cortado não prova que o commit falta. Ali, o kit conta como mais antigo quando o clone tem o commit do registro e o git acha o kit no histórico dele, uma resposta que vale como num clone completo.
- **Desconhecido,** num kit sem histórico, baixado em zip, num clone raso ou parcial em que o git não prova nenhum dos dois casos acima, ou quando o git não consegue ler o histórico. Não há como saber se o kit é mais novo. Valem as regras de sempre, mas o `--aplicar` mantém no registro o commit que já estava lá, que protege contra a volta a uma versão antiga, e anota à parte, em `kit_nao_conferido`, a versão deste kit. A anotação sai quando um kit do mesmo commit do registro, ou de um mais novo, copia ou troca um arquivo. O plano mostra a anotação e avisa antes de aplicar. Como o instalador não sabe se o kit é mais antigo, confira a versão dele antes de aplicar.

Assim, o commit do registro só avança. Um registro ainda sem commit, gravado por um kit fora do git, não tem referência: o primeiro kit que copia ou troca um arquivo grava a versão dele.

Se o commit do registro foi reescrito, por um amend, um rebase ou um squash no merge de um ramo, e não existe em kit nenhum, todo kit aparece como mais antigo ou de outro ramo, até um mais novo. Para sair, confira o projeto pelo histórico do git dele e escolha um clone do kit com histórico, na versão que você quer trazer. Depois, no registro, troque o valor de `commit`, dentro de `kit`, por `null`. Sem esse commit, o registro fica sem referência, como o de um kit fora do git, e o kit seguinte que copia ou troca um arquivo grava a versão dele. Até lá, o registro continua conferido com as versões que o kit publicou. É a única edição à mão do registro que este guia pede, e ela aparece no diff do git do projeto.

### O modo de atualizar

Com `--atualizar`, o plano separa, entre os arquivos que existem com conteúdo diferente do kit, os atualizáveis, que o projeto não mexeu, dos conflitos. Com `--aplicar`, o instalador copia os novos, troca os atualizáveis e grava o registro.

O arquivo intocado se prova de duas formas:

1. **Pelo registro:** o hash do arquivo no projeto é o que o registro diz que o kit instalou, e o hash do registro é de uma versão que o kit já publicou daquele arquivo, no histórico do clone do kit. Se não for, o arquivo fica como conflito.
2. **Pelo histórico do kit,** quando o arquivo não está no registro, como num projeto que instalou o kit antes de o registro existir ou que copiou o kit à mão: o conteúdo é igual a uma versão que o kit já publicou do mesmo caminho, no histórico do `HEAD` do clone do kit, com os ramos que entraram nele.

Num kit sem histórico, baixado em zip ou num clone raso ou parcial, o registro não pode ser conferido e, sozinho, não troca nenhum arquivo. O arquivo que só o registro prova fica como conflito, e o motivo dá as duas saídas: usar um clone do kit com histórico ou rodar de novo com `--confiar-no-registro`. Use a opção só depois de conferir o registro pelo histórico do git do projeto: ela aceita o registro como única prova, e o plano diz que a prova é só o registro. Com o histórico, a opção não muda nada: o registro continua conferido com as versões que o kit publicou. Num checkout do kit, o instalador sai com código 2 antes de montar o plano se o Git estiver fora do PATH ou se a listagem falhar, por exemplo num clone de outro dono ou com o índice corrompido. Confira a causa e rode o plano de novo. Se a listagem funcionar mas a consulta posterior ao histórico falhar, a opção `--confiar-no-registro` não vale, e o arquivo que depende dessa prova fica como conflito. Sem registro e sem histórico, o que difere do kit fica como conflito. A opção sem `--atualizar` é erro de uso.

O instalador também compara o kit com o commit do kit que gravou o registro, como explica [O kit diante do registro](#o-kit-diante-do-registro). Com um kit mais antigo ou de outro ramo, o registro não prova nada, e nada é gravado. Sem o histórico, não há como saber se o kit é mais novo. Com `--confiar-no-registro`, o plano avisa, e cada atualizável diz que o registro não pôde ser conferido. Confira a versão do kit antes de aplicar, porque um kit mais antigo voltaria os atualizáveis para a versão dele.

Sem registro, o instalador também não sabe se o projeto apagou um arquivo de propósito: ele aparece como novo e volta com `--aplicar`. Confira a lista antes. Um arquivo renomeado no kit aparece como um que saiu do kit e um novo. Com o histórico do kit, um caminho do registro que o kit nunca publicou, como num registro mudado à mão, aparece como saiu do kit com esse motivo: o arquivo é do projeto, e o plano não o trata como do kit.

A consulta ao histórico só lê: roda `git log`, `git cat-file` e `git merge-base --is-ancestor` no clone do kit, sem as travas opcionais, sem buscar objeto na rede e sem as variáveis de ambiente do git que levariam a leitura para fora do clone: as de gancho, que apontariam para outro repositório, a de pastas de objetos a mais, as de arquivo de enxertos e de clone raso e as de configuração passada pelo ambiente. Ela não muda o clone do kit nem regrava o índice dele. Se o clone é raso ou parcial, quem diz são só os arquivos e a configuração do próprio clone, com os arquivos que ela inclui.

Na hora de trocar, o instalador confere de novo o arquivo do projeto e o do kit. Se um deles mudou depois do plano, o arquivo fica bloqueado e como está. O arquivo trocado vem com o conteúdo e o fim de linha do arquivo do kit e mantém a permissão do arquivo do projeto, porque a prova de intocado não olha a permissão. Quando o arquivo do kit é executável e o do projeto não, ele ganha a permissão de execução onde já tem a de leitura, e o plano avisa no motivo. Num igual, nada é gravado, e a permissão fica como está: o plano avisa no motivo, e você dá a execução com `chmod +x`, se o arquivo precisa rodar. No Windows, que não tem o bit de execução, nenhum dos dois avisos aparece.

O registro é do projeto. Com o histórico do kit, um registro mudado à mão, com o hash de um conteúdo que o projeto mexeu, não prova nada, porque o kit nunca publicou esse hash: o arquivo fica como conflito. Sem o histórico, o mesmo registro só faz o arquivo ser trocado com `--confiar-no-registro`; a troca aparece no diff do git do projeto.

### A lista de instalação

O `install-manifest.json` classifica cada arquivo rastreado do kit em uma, e só uma, destas listas:

- `install`: vai para o projeto (processos, invólucros das ferramentas, `AGENTS.md`, `GEMINI.md`, a referência do projeto, as configurações das ferramentas, os modelos, os documentos de `docs/`, os scripts de horas e a checagem de escopo);
- `kit_only`: fica só no kit (README, guias de contribuição e de segurança, licença, NOTICE, CHANGELOG, `.gitignore`, os manifestos do plugin do Claude Code em `.claude-plugin/`, CI, testes, `i18n/`, identidade visual, as páginas do Wiki em `wiki/` e o conferidor delas, o validador, o próprio instalador, o `install.sh` e esta lista);
- `adapters`: os adaptadores, que só entram quando escolhidos com `--adaptador`.

A lista `merge` traz os caminhos que o plano marca como fusão pendente. O `validate-kit.py` reprova um arquivo rastreado que não esteja em nenhuma lista, ou que esteja em mais de uma, e uma entrada de `install` que não corresponda a nenhum arquivo. Ele reprova também um arquivo de `install` ou de `adapters` cujo caminho o registro de instalação recusa, como um nome com dois pontos ou um nome que o Windows reserva: o instalador bloquearia esse arquivo no projeto. Ao criar um arquivo no kit, classifique-o. Nenhuma entrada de `install` ou de `merge` pode cobrir `.symbiote-ai/`, a pasta do registro de instalação do projeto.

Quando o kit é um checkout git, o instalador e o validador leem a mesma lista de arquivos rastreados. Se o Git estiver fora do PATH ou falhar ao ler a lista, o instalador interrompe o plano ou a aplicação com código 2, antes de gravar no projeto. Confira o Git ou rode `git ls-files` na pasta do kit para diagnosticar o clone. Use um clone íntegro se necessário. Nesses casos, o validador também informa o problema e sai com código 1. Um arquivo local que não está no git, como um rascunho ou um `.dev.vars` dentro de um adaptador, não vai para o projeto. Fora do git, por exemplo num kit baixado em zip, a lista vem das pastas do kit, e o plano avisa. Nesse caso ficam de fora também `.dev.vars`, `.envrc`, `*.pem`, `credentials*.json` e `node_modules/`, mas um outro arquivo deixado nas pastas entra: confira os novos antes de aplicar.

O validador fica no kit porque confere a montagem do próprio kit. Num projeto que seguiu o `integrar`, sem os invólucros das ferramentas que não usa ou com `node_modules`, ele daria erros que não são do projeto.

### Garantias

- O destino precisa ser uma pasta existente. O próprio kit, uma pasta dentro dele e uma pasta `.git` são recusados.
- Nada é gravado fora do destino, e o instalador não segue link simbólico nem, no Windows, junction.
- Nunca apaga. Não existe opção de forçar. Sem `--atualizar`, nunca troca um arquivo que já existe no projeto; só o registro, que é do instalador, é regravado quando muda. Com `--atualizar`, troca só o arquivo que o projeto não mexeu, provado pelo registro conferido com o histórico do kit ou pelo próprio histórico; num kit sem histórico, o registro sozinho só vale com `--confiar-no-registro`. Na dúvida, o arquivo fica como conflito. Os arquivos da fusão pendente nunca são trocados.
- Com um kit mais antigo ou de outro ramo que o que gravou o registro, não grava nada, com ou sem `--atualizar`. O commit do registro só avança, e um kit sem histórico não o apaga.
- Nunca grava um registro que ele mesmo recusa ler: o registro novo passa pelo mesmo leitor antes de ser gravado, sem pôr nada de lado, e um arquivo do kit cujo caminho o registro recusa não é copiado. Um registro de um instalador anterior com um nome que só o Windows não grava continua sendo lido, e esse nome sai do registro seguinte.
- Não toca na pasta `.git` do projeto, não copia arquivo `.env` e não mexe em manifesto de pacote do projeto (`package.json`, `pyproject.toml` e afins). No clone do kit, só lê.
- Rodar de novo dá o mesmo resultado: o que foi copiado ou trocado aparece como igual, e o registro só é regravado quando muda.
- Cada arquivo é gravado num temporário da mesma pasta e só então publicado. O novo entra com um hard link ou, num sistema de arquivos sem hard link, com uma troca de nome que falha se o arquivo já existir. O atualizável e o registro entram com uma troca de uma vez. Se o processo for morto no meio, o arquivo fica inteiro, antigo ou novo, ou não fica, e pode sobrar um `.install-kit-*.tmp`, que você apaga à mão. Num sistema de arquivos sem hard link e sem a troca de nome que falha, como o exFAT no macOS, o arquivo novo fica bloqueado: copie à mão ou instale com o projeto num disco que aceite hard link. Com Ctrl-C, o instalador para, mostra o que já copiou ou trocou, grava isso no registro e sai com o código 130; rode de novo para terminar.
- Não oferece escolha por ferramenta de IA. Todos os invólucros entram, e o `integrar` retira os que o time não usa, preservando os arquivos neutros que ficam em `.claude/`. Com registro, um invólucro retirado aparece como removido pelo projeto e não volta.

### Códigos de saída

| Código | Quando |
| --- | --- |
| 0 | sem conflito, bloqueio nem fusão pendente; no plano, pode haver arquivos novos a copiar ou atualizáveis a trocar |
| 1 | há conflito ou arquivo bloqueado, o kit é mais antigo ou de outro ramo que o que gravou o registro, ou o registro não pôde ser gravado |
| 2 | erro de uso, destino recusado, registro de instalação ilegível ou falha ao listar o checkout do kit. Nada foi gravado. |
| 3 | sem conflito, mas com fusão pendente |
| 130 | interrompido com Ctrl-C; o resumo mostra o que já foi copiado ou trocado |

Personalizado, removido pelo projeto, saiu do kit e o aviso de permissão num igual não mudam o código: não pedem nada do instalador. Um kit mais antigo ou de outro ramo que o do registro dá o código 1 mesmo quando o plano não tem conflito nem bloqueio: o instalador não grava nada com ele, e a pessoa precisa de um kit que tenha o commit do registro. Um kit cuja relação com o registro é desconhecida não muda o código. O código não diz quantos arquivos faltam copiar ou trocar. Com `--json`, o `contagem.novo` e o `contagem.atualizavel` do plano dizem quantos o `--aplicar` copiaria e trocaria. O código 3 continua depois da fusão, porque o instalador não sabe se ela foi feita: num projeto com `.gitignore`, ou com um `AGENTS.md` diferente do kit, ele aparece sempre.

Com `--json`, a saída traz também `operacao` (`instalar` ou `atualizar`), `historico_do_kit` (`disponivel`, `sem_git`, só no kit sem a pasta `.git`, `raso`, `parcial`, `sem_commit`, só num ramo ainda sem commit ou num ramo que perdeu a ref junto com o reflog, que o git não distingue dele, `falhou`, inclusive quando o git não consegue ler o commit de `HEAD`, ou, sem `--atualizar` e sem registro, `nao_consultado`), `confiar_no_registro` (verdadeiro quando a opção foi passada), `kit_frente_ao_registro` (`mesmo_commit`, `mais_novo`, `mais_antigo_ou_outro_ramo`, `desconhecido` ou, sem registro, `nao_consultado`), `kit_versao`, `kit_mudancas_locais`, `registro` (com `kit_nao_conferido`, `null` quando o registro não tem a anotação, e com `caminhos_recusados` e `adaptadores_recusados`, o que ficou de lado por ter um nome que só o Windows não grava), `adaptadores_origem`, `adaptadores_fora_do_kit`, `adaptadores_no_projeto`, os adaptadores do kit que o projeto já tem, e `removidos_que_saem_do_registro`, os arquivos que o projeto tirou e cuja marca sai do registro com o adaptador deles. Cada arquivo traz `caminho`, `situacao`, `copiado` (verdadeiro também no atualizável trocado), `kit_traz` e `motivo`, e a `contagem` traz cada situação, `copiado` e `trocado`. O `contagem.so_pelo_registro` diz quantos arquivos só o registro prova num kit sem histórico: com `--confiar-no-registro`, eles são atualizáveis; sem ela, conflitos. Um erro de uso com `--json` também sai em JSON, com o campo `erro`. O JSON sai em UTF-8, com os acentos como estão, qualquer que seja a codificação do terminal, como a cp1252 de um console do Windows.

## Checagem de escopo (`check-scope.py`)

O `check-scope.py` compara os arquivos que mudaram com a lista de arquivos da story ou do plano. Ele mostra os arquivos mudados que estão fora da lista e os itens da lista que ninguém tocou. Vai para o projeto que adota o kit, e o [`phase-code-review`](../processes/phase-code-review.md) o roda quando a story tem a lista. Roda com Python 3, só com a biblioteca padrão, e precisa do git.

### Uso

Os comandos rodam na raiz do repositório do projeto. De outra pasta, acrescente `--repo <pasta do repositório>`.

O começo do título de cada task, no `--secao`, entra por arquivo, nunca no texto do comando. Crie uma pasta temporária fora do repositório com `mktemp -d`, que mostra o caminho (`<pasta>` abaixo), e grave nela, com a ferramenta de edição de arquivos (não pelo shell), o começo do título de cada task, numa linha só e num arquivo por task: `secao-1.txt`, `secao-2.txt` e assim por diante, como `Task 3` e `Task 4`. O comando só roda se os arquivos existem e têm texto. O passo a passo, com a limpeza dos arquivos e da pasta no fim, está no [`phase-code-review`](../processes/phase-code-review.md).

```bash
# Os commits do ramo desde a base
python3 scripts/check-scope.py "<story ou plano>" --base main

# Também o que ainda não foi commitado
python3 scripts/check-scope.py "<story ou plano>" --base main --nao-commitados

# Só as listas das tasks de uma fase, num plano com todas as tasks
grep -q '[^[:space:]]' "<pasta>/secao-1.txt" && grep -q '[^[:space:]]' "<pasta>/secao-2.txt" && python3 scripts/check-scope.py docs/plano-implementacao.md --base <hash da base> --secao "$(cat "<pasta>/secao-1.txt")" --secao "$(cat "<pasta>/secao-2.txt")"

# Saída estruturada, para scripts e agentes
python3 scripts/check-scope.py "<story ou plano>" --base main --json
```

A `--base` é o ramo, a tag ou o commit de onde o trabalho saiu, e não tem padrão. No comando de uma fase, passe o hash do commit, que o `git log` mostra: ele não muda quando o ramo anda.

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

Antes de chamar o git, o script tira do ambiente as mesmas variáveis do git que o [instalador](#instalação-de-uma-linha-installsh) tira. Uma configuração do git de que ele precise, como o `safe.directory` num contêiner, vai na global do git, com `git config --global`, e não por `GIT_CONFIG_COUNT`.

### Códigos de saída

| Código | Quando |
| --- | --- |
| 0 | nenhum arquivo mudado fora da lista; pode haver item da lista não tocado |
| 1 | há arquivo mudado fora da lista |
| 2 | erro de uso: story, pasta, base ou seção que não existe, seção que casa com mais de um título, pasta fora de um repositório git ou git indisponível |
| 3 | a story (ou a seção pedida) não tem o campo, ou o campo não tem nenhum caminho entre crases |
| 130 | interrompido com Ctrl-C |

Com `--json`, a saída traz `secoes`, `lista`, `mudados`, `na_lista`, `fora_da_lista`, `nao_tocados`, `avisos`, `lista_encontrada`, `motivo` e `codigo_saida`. Um erro de uso com `--json` também sai em JSON, com o campo `erro`. O JSON sai em UTF-8, com os acentos como estão, qualquer que seja a codificação do terminal, como a cp1252 de um console do Windows.

## Canal entre agentes (`agent-channel.py`)

O `agent-channel.py` é a ferramenta do processo [`equipe-de-agentes`](../processes/equipe-de-agentes.md): troca mensagens por arquivos entre agentes de IA que trabalham no mesmo repositório e faz a fila dos comandos pesados. Vai para o projeto que adota o kit. Roda com Python 3, só com a biblioteca padrão, sem rede. É novo: tem testes, mas ainda não rodou numa equipe de verdade.

### Uso

```bash
# Criar o canal, ou acrescentar um agente a um canal que já existe
python3 scripts/agent-channel.py init ana beto

# Mandar uma tarefa, com o texto num arquivo; imprime o caminho da mensagem
python3 scripts/agent-channel.py enviar --de ana --para beto --tipo tarefa --assunto tela-de-login --corpo "<pasta>/pedido.md"

# Esperar mensagem por até 100 segundos; imprime o caminho de cada uma
python3 scripts/agent-channel.py esperar beto --segundos 100

# Marcar como lida, com o caminho que o esperar imprimiu
python3 scripts/agent-channel.py lida "<caminho da mensagem>"

# Fechar o pedido
python3 scripts/agent-channel.py enviar --de beto --para ana --tipo entrega --assunto tela-de-login --responde 20260114-140000-tarefa-tela-de-login --corpo "<pasta>/entrega.md"

# Ver o que ainda falta responder, por exemplo ao abrir a sessão
python3 scripts/agent-channel.py abertas beto

# Rodar um teste ou um build na fila da máquina
python3 scripts/agent-channel.py pesado -- npm test
```

Sem `--corpo`, o texto vem da entrada padrão. A saída padrão traz só caminhos, um por linha, e os recados vão para o erro padrão. No `pesado`, a saída padrão é a do comando.

O `esperar` termina na primeira mensagem ou no fim do prazo. Para vigiar a pasta, o agente o roda de novo a cada volta.

### Onde fica o canal

- O padrão é `.canal/`, na raiz do repositório. Num worktree, vale a raiz do repositório principal, para todos usarem o mesmo canal. Fora do git, vale a pasta atual.
- O worktree só tem o script se o ramo dele já tiver o commit do script. Num ramo mais antigo, chame-o pelo caminho completo do repositório principal: o canal é o mesmo.
- Quando o repositório principal não tem uma pasta `.git`, um worktree não sabe onde ele fica. É o caso do repositório `bare`, do submódulo e do `git init --separate-git-dir`. O script recusa e pede `--canal <pasta>`, depois do nome do comando. Use a mesma pasta em todos os agentes.
- O `init` põe a pasta no `.git/info/exclude`. Fora do git, ele avisa que não há o que excluir.
- Cada ferramenta precisa de permissão para gravar nessa pasta, e todas rodam com a mesma conta do sistema.

### Mensagens

- **Nome e id:** `<AAAAMMDD-HHMMSS>-<tipo>-<assunto>.md`, na hora local. O `id` do cabeçalho é o nome sem `.md`. Se o nome já existe, solto ou em `lidas/`, a mensagem nova ganha `-2`, `-3` e assim por diante. Nada é sobrescrito.
- **Publicação:** o arquivo é escrito num temporário da mesma pasta e entra com um hard link: aparece inteiro ou não aparece. Um sistema de arquivos sem hard link, como o exFAT, dá erro. Se o processo for morto no meio, pode sobrar um `.rascunho-*.tmp`, que nenhum comando lê.
- **Nomes:** agente e assunto usam letras minúsculas sem acento, números e hífen. O remetente é obrigatório e nunca é adivinhado.
- **Mais de um pedido na mesma resposta:** repita o `--responde`. Cada id sai numa linha `Responde: <id>`, no começo do corpo. Valem também as linhas que já vierem escritas no começo do texto. Mais abaixo, `Responde:` é só texto. Um corpo que só tem essas linhas é recusado.
- **Resposta que não fecha:** o script envia, avisa no erro padrão e diz que o pedido continua aberto. Acontece sem id, com um id que o remetente não recebeu, com o tipo errado ou quando a resposta vai para quem não pediu.
- **`abertas`** lista os pedidos sem fecho, soltos ou em `lidas/`: ler não é responder. O mesmo pedido mandado a dois agentes fecha um por vez.

O script não executa nada do que está numa mensagem e não prova quem a mandou: quem grava na pasta escreve o nome que quiser. Uma mensagem não vale como a autorização da pessoa. Não ponha segredo no canal.

### A fila do `pesado`

- Roda um comando por vez, por ordem de chegada. Quem espera lê no erro padrão quantos estão na frente, e que é espera, não falha.
- A fila fica na pasta do canal. Para dividir a máquina entre dois projetos, passe a mesma `--fila <pasta>` nos dois.
- Se um processo morre, à espera ou com a trava, a fila anda. Se morre só o script e o comando continua, a fila espera o comando terminar.
- Se só o script morrer e o comando tiver deixado um serviço no ar, o serviço segura a fila, mesmo depois do fim do comando. Encerre o serviço. Para achar quem segura: `lsof .canal/fila/*.senha`.
- Um `kill` no script é repassado ao comando e a tudo o que ele iniciou, e a fila só anda quando o último sair. Isso usa o `ps`: sem ele, o sinal chega só ao comando, e o script avisa. Um serviço que já se soltou do comando não recebe o sinal nem segura a fila.
- Um `pesado` dentro de outro, na mesma fila, roda direto.
- O comando não passa pelo shell. Para usar `&&` ou `|`, chame `sh -c` ou um script.
- **No Windows,** o código usa a trava do próprio sistema, mas ainda não foi testado lá. Uma diferença é conhecida: se só o script morrer, a fila anda mesmo com o comando ainda rodando.

### Códigos de saída

| Código | Quando |
| --- | --- |
| 0 | feito; no `esperar`, há mensagem não lida |
| 2 | erro de uso, ou falha ao ler ou gravar |
| 3 | só no `esperar`: o prazo acabou sem mensagem nova |
| 130 | interrompido com Ctrl-C |

No `pesado`, o código é o do comando, ou 128 mais o número do sinal que o encerrou. Uma falha do próprio script sai com 2 e uma linha `Erro:` ou `error:` no erro padrão.

## Conferidor do Wiki (`check-wiki.py`)

O `check-wiki.py` fica no repositório do kit e não é copiado para o projeto. Ele confere a pasta `wiki/`, a fonte do Wiki do GitHub. O workflow `.github/workflows/wiki.yml` copia essa pasta para o Wiki byte a byte, sem converter nada, depois do merge na `main`. Por isso as páginas usam endereços completos, e o conferidor garante que eles apontam para o que existe. Roda com Python 3, só com a biblioteca padrão, e não escreve nada. Os testes do kit o rodam na pasta `wiki/` do kit, e assim o CI reprova um PR com problema no Wiki.

O workflow tem dois jobs, sem nenhuma ação. O primeiro só lê: busca a ponta da `main` com o git e roda este script nesse commit. Antes, ele também confere que cada página em disco tem os bytes do commit, e uma regra de `.gitattributes` que transforme a página no checkout reprova a execução. O segundo, que escreve no Wiki, só roda se o primeiro passou. Ele publica exatamente o commit conferido e não roda nada do repositório: lê `wiki/` desse commit com o git, recusa o que não é página comum na raiz e copia as páginas para o Wiki. Toda execução publica o `wiki/` da `main` do momento em que roda, e não o do commit que a disparou, porque o GitHub não garante a ordem da fila. Por isso Re-run all jobs numa execução antiga publica o `wiki/` atual. Reexecutar só o segundo job, como faz Re-run failed jobs quando só ele falhou, reusa a conferência antiga: ele só publica se o `wiki/` conferido ainda é o da `main`, e senão recusa. Para publicar de novo, use Run workflow na `main` (aba Actions, workflow Wiki).

### Uso

```bash
# A pasta wiki/ deste kit, com os endereços de Ghostavio/Symbiote-AI
python3 scripts/check-wiki.py

# Outra raiz ou outro repositório
python3 scripts/check-wiki.py --raiz <raiz do kit> --repositorio <dono>/<repositório>
```

### O que reprova

- **Na pasta:** `wiki/` que não existe ou é link simbólico; subpasta, link simbólico ou outro tipo de arquivo; nome fora da regra, como o de um arquivo oculto; dois nomes que só diferem por maiúsculas; nome que o Windows reserva (`CON`, `PRN`, `AUX`, `NUL`, `COM1` a `COM9`, `LPT1` a `LPT9`); arquivo que não está em UTF-8. O nome de uma página usa letras sem acento, números e hífen, começa por letra ou número e termina em `.md`. Só `_Sidebar.md` e `_Footer.md` começam com `_`.
- **Páginas obrigatórias:** falta de `Home.md`, `_Sidebar.md` ou `_Footer.md`, e página sem link na `_Sidebar.md`. Um link dentro de comentário HTML ou de bloco de código cercado não conta, porque não aparece no Wiki. Só saem da conta o comentário HTML e a cerca no começo da linha, com até três espaços antes. Um link dentro de código indentado ainda conta, e também dentro de cerca em citação, depois do `>`, ou em lista, depois do marcador ou com quatro espaços ou mais antes.
- **Endereços do repositório:** todo endereço que começa com `https://github.com/<dono>/<repositório>/` é conferido. `/wiki` e `/wiki/<Página>`, com ou sem âncora, precisam de `wiki/<Página>.md`. `/blob/main/<caminho>` e `/raw/main/<caminho>` precisam de um arquivo, e `/tree/main/<caminho>`, de uma pasta. As maiúsculas contam mesmo num disco que não as distingue. O caminho não pode ter `..`, passar por link simbólico nem entrar em `.git`. Um endereço de outro ramo ou de um commit reprova: use `main`. Os outros endereços do repositório, como issues, PRs, discussions, releases e actions, passam sem conferência. Como no GitHub, a pontuação e os `*`, `_` e `~` do fim de um endereço solto ficam fora dele, e a barra de uma tabela separa a célula.
- **Links relativos:** todo destino que não começa com `https://`, `http://`, `mailto:` ou `#`, num link ou numa imagem (`](destino)`, também com `<destino>` ou com espaço ou quebra de linha depois do parêntese), numa definição de referência no começo da linha (`[rótulo]: destino`, também em citação ou lista, com o rótulo em duas linhas ou com o destino na linha seguinte) ou num atributo `href`, `src` ou `srcset` de HTML. O link próprio do Wiki, `[[Página]]`, também reprova. Uma nota de rodapé (`[^1]: texto`) não é link e passa.

A conferência lê o texto cru do arquivo inteiro, sem saber o que é bloco de código. Um exemplo de link relativo dentro de código também reprova: escreva o exemplo com o endereço completo ou fora da forma de link.

### Saída e códigos de saída

Cada problema sai numa linha, como `wiki/Pagina.md:12: mensagem`, ou sem a linha quando o problema é do arquivo inteiro, como uma página que falta. A lista vem completa, por arquivo e linha. Um caractere de controle ou uma quebra de linha de um nome ou de um destino aparece pelo código, como `<U+000A>`, para a mensagem não virar duas linhas.

| Código | Quando |
| --- | --- |
| 0 | sem problema |
| 1 | há problema; a lista sai inteira |
| 2 | erro de uso: opção desconhecida, opção sem valor, `--repositorio` fora da forma `DONO/NOME` ou raiz que não é pasta |
