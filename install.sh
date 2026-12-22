#!/bin/sh
# install.sh: instalação de uma linha do Symbiote-AI.
#
# Deixa o kit na máquina, numa versão lançada, e roda o instalador do kit,
# scripts/install-kit.py, no projeto, com as opções recebidas. Não é um
# segundo instalador. Sem --aplicar, o instalador só mostra o plano e não
# grava nada no projeto. Sem argumento, o projeto é a pasta atual.
#
# Uso, com a versão lançada no lugar de vX.Y.Z:
#   curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/vX.Y.Z/install.sh | sh -s -- /caminho/do/projeto
# Ou baixe, leia e rode:
#   curl -fsSLO https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/vX.Y.Z/install.sh
#   sh install.sh /caminho/do/projeto
#
# Variáveis de ambiente:
#   SYMBIOTE_AI_VERSION  a tag que o script instala, no formato vMAIOR.MENOR.CORREÇÃO
#   SYMBIOTE_AI_COMMIT   o commit, com 40 dígitos hexadecimais, que a tag precisa ter
#   SYMBIOTE_AI_HOME     a pasta base, sem dois-pontos; o kit fica em kit/, dentro
#                        dela (padrão: ${XDG_DATA_HOME:-$HOME/.local/share}/symbiote-ai,
#                        sem um XDG_DATA_HOME relativo; sem HOME nem um XDG_DATA_HOME
#                        absoluto, ela é obrigatória)
#   SYMBIOTE_AI_REPO     o endereço do repositório, para um espelho ou um fork; num
#                        http, https, ftp ou ftps, sem usuário nem senha
#
# A trava confere o commit da tag. A pasta do kit é confiada como o resto da
# conta: quem grava nela, inclusive no .git do clone, já roda código como você.
#
# O kit é um clone completo, com histórico, para o modo de atualizar do
# instalador funcionar. O script não usa sudo, não mexe no PATH nem no perfil
# do shell, nunca apaga nada e só grava na pasta do kit. As mensagens dele vão
# para a saída de erro; a saída padrão fica só com a do instalador.
#
# O script inteiro fica entre chaves, e a função principal é chamada no fim
# delas: o shell lê tudo antes de rodar, e um download cortado não roda nada.

{
set -eu

# A versão que o script instala por padrão. Sobe com o CHANGELOG no corte de
# cada versão; os testes conferem.
DEFAULT_VERSION="v0.6.0"
DEFAULT_REPO="https://github.com/Ghostavio/Symbiote-AI.git"

info() { printf 'symbiote-ai: %s\n' "$1" >&2; }
# Um segundo texto, quando não vazio, sai numa linha própria depois do erro.
recusa() {
  printf 'symbiote-ai: erro: %s\n' "$1" >&2
  [ -z "${2:-}" ] || info "$2"
  exit 2
}
# Põe o texto entre aspas simples para o shell: cada ' vira '\''. O x no fim
# guarda uma quebra de linha final, que o $(...) cortaria.
aspas() {
  q=$(printf '%sx' "$1" | LC_ALL=C sed "s/'/'\\\\''/g")
  printf "'%s'" "${q%x}"
}

instalar() {
  command -v git >/dev/null 2>&1 || recusa "falta o git. Instale o git e rode de novo."
  command -v python3 >/dev/null 2>&1 || recusa "falta o python3. Instale o Python 3 e rode de novo."

  versao=${SYMBIOTE_AI_VERSION:-$DEFAULT_VERSION}
  # Listas sem faixas: num idioma UTF-8, a faixa a-f do bash 3.2 aceita B e é.
  case $versao in
    *[!v0123456789.]* | *v*v* | v.* | *..* | *. | *.*.*.*) versao_ok=nao ;;
    v[0123456789]*.[0123456789]*.[0123456789]*) versao_ok=sim ;;
    *) versao_ok=nao ;;
  esac
  [ "$versao_ok" = sim ] ||
    recusa "SYMBIOTE_AI_VERSION precisa ser uma tag de versão, como v1.2.3. Ramo, commit e outros nomes não valem."
  trava=${SYMBIOTE_AI_COMMIT:-}
  sobre_trava="SYMBIOTE_AI_COMMIT precisa ter 40 dígitos hexadecimais, em minúsculas."
  case $trava in *[!0123456789abcdef]*) recusa "$sobre_trava" ;; esac
  [ -z "$trava" ] || [ "${#trava}" -eq 40 ] || recusa "$sobre_trava"

  repo=${SYMBIOTE_AI_REPO:-$DEFAULT_REPO}
  # O git receberia nos argumentos e gravaria na origin a credencial de um
  # endereço http, https, ftp ou ftps, também na forma <transporte>::<endereço>.
  # Só conta a autoridade, do :// até a primeira barra, ? ou #; sem o ://, do
  # começo. O esquema vale em qualquer caixa: o git do macOS aceita HTTPS://.
  case $repo in
    [Hh][Tt][Tt][Pp]://* | [Hh][Tt][Tt][Pp][Ss]://* | [Ff][Tt][Pp]://* | [Ff][Tt][Pp][Ss]://* | \
    [Hh][Tt][Tt][Pp]::* | [Hh][Tt][Tt][Pp][Ss]::* | [Ff][Tt][Pp]::* | [Ff][Tt][Pp][Ss]::*)
      autoridade=${repo#*://}
      case ${autoridade%%[/?#]*} in *@*)
        recusa "o SYMBIOTE_AI_REPO tem usuário ou senha, que o git gravaria na origin do clone. Use um credential helper do git ou SSH." ;;
      esac ;;
  esac
  # Pela especificação XDG, um XDG_DATA_HOME relativo não vale. Sem ele e sem
  # HOME, a pasta de dados fica vazia, e só o SYMBIOTE_AI_HOME dá a base.
  case ${XDG_DATA_HOME:-} in /*) dados=$XDG_DATA_HOME ;; *) dados=${HOME:+$HOME/.local/share} ;; esac
  [ -n "${SYMBIOTE_AI_HOME:-}$dados" ] ||
    recusa "a variável HOME está vazia. Defina HOME ou escolha a pasta com SYMBIOTE_AI_HOME."
  base=${SYMBIOTE_AI_HOME:-$dados/symbiote-ai}
  # Caminhos relativos viram absolutos: o git grava a origin assim, e só um
  # caminho absoluto vale como limite da busca por um .git, mais abaixo.
  case $repo in /* | *:*) ;; *) repo=$PWD/$repo ;; esac
  case $base in /*) ;; *) base=$PWD/$base ;; esac
  # Nas mensagens, sai o que vai do // até a última arroba antes de uma barra:
  # o usuário de um ssh://usuario@host e uma senha com ? ou # crus, que a
  # recusa acima não vê. Uma senha com uma barra crua escapa das duas.
  mostra=$(printf '%s\n' "$repo" | LC_ALL=C sed 's|//[^/]*@|//|')
  kit=$base/kit

  # Antes do unset abaixo, os nomes das variáveis que passam alguma configuração
  # ao git, nunca os valores. Se o clone ou a busca falha, a mensagem diz que
  # essa configuração não vale aqui e que ela vai na global do git. Um
  # GIT_CONFIG_COUNT igual a 0 não passa nenhuma. O GIT_CONFIG sozinho só vale
  # para o git config, não para o clone nem para a busca, e fica fora.
  postas=
  case ${GIT_CONFIG_COUNT:-} in '' | 0) ;; *) postas=GIT_CONFIG_COUNT ;; esac
  [ -z "${GIT_CONFIG_PARAMETERS:-}" ] || postas="${postas:+$postas e }GIT_CONFIG_PARAMETERS"
  sem_config=
  [ -z "$postas" ] || sem_config="o script não usa a configuração do git passada por $postas. Ponha essa configuração na global do git, com git config --global."

  # O git não sai da pasta do kit: nada de variável que aponte para outro
  # repositório ou para objetos, histórico ou configuração de fora do clone, a
  # mesma lista que o instalador tira, nem de busca por um .git acima da pasta
  # base. O limite da busca é uma lista separada por dois-pontos, que partiria
  # uma base com eles.
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY \
    GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_GRAFT_FILE GIT_SHALLOW_FILE \
    GIT_CONFIG GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT
  case $base in *:*) recusa "a pasta base $base tem dois-pontos. Escolha outra com SYMBIOTE_AI_HOME." ;; esac
  GIT_CEILING_DIRECTORIES=$base
  export GIT_CEILING_DIRECTORIES

  if [ -L "$kit" ]; then
    recusa "$kit é um link simbólico. Use uma pasta de verdade ou escolha outra com SYMBIOTE_AI_HOME."
  elif [ ! -e "$kit" ]; then
    info "clonando $mostra em $kit"
    git clone --quiet --origin origin -- "$repo" "$kit" || recusa "não foi possível clonar $mostra." "$sem_config"
  else
    { [ -d "$kit/.git" ] && [ ! -L "$kit/.git" ]; } ||
      recusa "$kit existe e não é um clone do kit. Mova a pasta ou escolha outra com SYMBIOTE_AI_HOME."
    [ "$(git -C "$kit" config --local --includes --get remote.origin.url)" = "$repo" ] ||
      recusa "a origin do clone em $kit não é $mostra. Confira SYMBIOTE_AI_REPO ou escolha outra pasta com SYMBIOTE_AI_HOME."
    # Todo arquivo novo conta, qualquer que seja o status.showUntrackedFiles de quem roda.
    estado=$(git -C "$kit" status --porcelain --untracked-files=all) || recusa "o git não conseguiu ler o clone em $kit."
    [ -z "$estado" ] ||
      recusa "o clone em $kit tem mudança local. Guarde ou desfaça a mudança, ou apague a pasta do kit, e rode de novo; o script não mexe nela."
    info "buscando as versões em $mostra"
    # A busca usa o endereço que a conferência da origin acabou de aceitar e traz
    # os ramos e as tags. As tags vêm pelo --tags: escritas como refspec, elas
    # entrariam no fetch.prune de quem roda, e o git apagaria do clone a tag que
    # o repositório deixou de ter. Sem --quiet: se o git recusar, ele diz a causa.
    git -C "$kit" fetch --tags -- "$repo" '+refs/heads/*:refs/remotes/origin/*' ||
      recusa "não foi possível buscar as versões em $mostra. A causa está na mensagem do git, acima." "$sem_config"
  fi

  commit=$(git -C "$kit" rev-parse --verify --quiet "refs/tags/$versao^{commit}") ||
    recusa "a versão $versao não existe em $mostra."
  [ -z "$trava" ] || [ "$commit" = "$trava" ] ||
    recusa "a tag $versao aponta para $commit, e não para o SYMBIOTE_AI_COMMIT $trava. O instalador não rodou."
  git -C "$kit" checkout --quiet --detach "$commit" || recusa "não foi possível pôr o clone em $kit na versão $versao."
  info "Symbiote-AI $versao, commit $commit, kit em $kit"

  instalador=$kit/scripts/install-kit.py
  [ -f "$instalador" ] ||
    recusa "a versão $versao não tem o scripts/install-kit.py, que chegou na v0.4.0. Use a v0.4.0 ou uma mais nova."

  [ "$#" -gt 0 ] || set -- .
  # O comando de aplicar começa com um cd para a pasta atual: colado em outra
  # pasta, o caminho do projeto, como o ".", continua valendo o mesmo. Depois,
  # volta o clone ao commit deste plano: colado após um plano de outra versão,
  # ele aplica esta, ou para com a causa dita pelo git. Ele roda no shell de
  # quem cola, sem o unset acima: o --git-dir e o --work-tree valem acima do
  # GIT_DIR e do GIT_WORK_TREE, sem busca por um .git, e o env -u tira as outras
  # da lista. O --aplicar vai logo depois do instalador, antes de um -- da pessoa.
  comando="cd -- $(aspas "$PWD") && env -u GIT_INDEX_FILE -u GIT_COMMON_DIR -u GIT_OBJECT_DIRECTORY"
  comando="$comando -u GIT_ALTERNATE_OBJECT_DIRECTORIES -u GIT_GRAFT_FILE -u GIT_SHALLOW_FILE"
  comando="$comando -u GIT_CONFIG -u GIT_CONFIG_PARAMETERS -u GIT_CONFIG_COUNT"
  comando="$comando git --git-dir=$(aspas "$kit/.git") --work-tree=$(aspas "$kit")"
  comando="$comando checkout --quiet --detach $(aspas "$commit") && python3 -I -B -- $(aspas "$instalador") --aplicar"
  dica=sim pedido="para aplicar o plano, rode:"
  for arg in "$@"; do
    # O argparse aceita a opção abreviada, como --apl ou --he.
    case $arg in --ap* | -h | --h*) dica=nao ;; esac
    comando="$comando $(aspas "$arg")"
  done

  # O -I deixa de fora a pasta scripts/ do clone e as variáveis PYTHON*: o
  # instalador só importa a biblioteca padrão. O -B não deixa __pycache__ no clone.
  codigo=0
  python3 -I -B -- "$instalador" "$@" || codigo=$?
  # O 3 é fusão pendente. O 1 vem de conflito, bloqueio, kit mais antigo ou de
  # outro ramo que o do registro ou falha do Python: o plano diz se serve.
  case $codigo in 0 | 3) ;; 1) pedido="se o plano pede o --aplicar, rode:" ;; *) dica=nao ;; esac
  if [ "$dica" = sim ]; then
    info "$pedido"
    printf '  %s\n' "$comando" >&2
  fi
  exit "$codigo"
}

instalar "$@"
}
