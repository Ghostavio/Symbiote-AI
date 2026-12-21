#!/usr/bin/env bash
# ============================================================
# sync-clockify.sh — Registra uma entrada de tempo no Clockify.
#
# Chamado pelo wrapper sync.sh desta pasta. Também pode ser
# usado diretamente.
#
# Lê CLOCKIFY_API_TOKEN, CLOCKIFY_WORKSPACE_ID e CLOCKIFY_PROJECT_ID
# do ambiente. Fora do --dry-run, e só se faltar alguma das três, o
# .env do mesmo diretório completa o que não estiver exportado no
# shell. O que está exportado vale mais. O --dry-run não executa o
# .env: quando o envio real o executaria, lê o arquivo como texto e só
# mostra um projeto se o arquivo inteiro for declarativo (ver o
# comentário antes da prévia, mais abaixo). Senão, avisa.
# ============================================================

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# --- Parse argumentos ---
DESCRIPTION=""
START_TIME=""
END_TIME=""
DRY_RUN=false
REQUIRE_CONFIG=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --description|--start|--end)
      if [[ $# -lt 2 || "$2" == --* ]]; then
        echo "[Clockify] ERRO: informe um valor para $1." >&2
        exit 1
      fi
      ;;
  esac
  case "$1" in
    --description) DESCRIPTION="$2"; shift 2 ;;
    --start) START_TIME="$2"; shift 2 ;;
    --end) END_TIME="$2"; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    --require-config) REQUIRE_CONFIG=true; shift ;;
    *) echo "[Clockify] Argumento desconhecido: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$DESCRIPTION" || -z "$START_TIME" || -z "$END_TIME" ]]; then
  echo "[Clockify] ERRO: --description, --start e --end são obrigatórios." >&2
  exit 1
fi
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
if ! INTERVAL=$(python3 "$PROJECT_ROOT/scripts/time-entry-interval.py" "$START_TIME" "$END_TIME"); then
  exit 1
fi
START_UTC=$(INTERVAL_JSON="$INTERVAL" python3 -c 'import json, os; print(json.loads(os.environ["INTERVAL_JSON"])["start_utc"])')
END_UTC=$(INTERVAL_JSON="$INTERVAL" python3 -c 'import json, os; print(json.loads(os.environ["INTERVAL_JSON"])["end_utc"])')

# Carregar o .env só fora do dry-run e só se faltar alguma variável,
# sem passar por cima do que já está exportado no shell (como o 7pace)
if ! $DRY_RUN && [[ -f "$SCRIPT_DIR/.env" ]] && \
   [[ -z "${CLOCKIFY_API_TOKEN:-}" || -z "${CLOCKIFY_WORKSPACE_ID:-}" || -z "${CLOCKIFY_PROJECT_ID:-}" ]]; then
  SHELL_CLOCKIFY_API_TOKEN="${CLOCKIFY_API_TOKEN:-}"
  SHELL_CLOCKIFY_WORKSPACE_ID="${CLOCKIFY_WORKSPACE_ID:-}"
  SHELL_CLOCKIFY_PROJECT_ID="${CLOCKIFY_PROJECT_ID:-}"
  set -a
  source "$SCRIPT_DIR/.env"
  set +a
  CLOCKIFY_API_TOKEN="${SHELL_CLOCKIFY_API_TOKEN:-${CLOCKIFY_API_TOKEN:-}}"
  CLOCKIFY_WORKSPACE_ID="${SHELL_CLOCKIFY_WORKSPACE_ID:-${CLOCKIFY_WORKSPACE_ID:-}}"
  CLOCKIFY_PROJECT_ID="${SHELL_CLOCKIFY_PROJECT_ID:-${CLOCKIFY_PROJECT_ID:-}}"
  unset SHELL_CLOCKIFY_API_TOKEN SHELL_CLOCKIFY_WORKSPACE_ID SHELL_CLOCKIFY_PROJECT_ID
fi

if ! $DRY_RUN; then
  MISSING_CONFIG=""
  if [[ -z "${CLOCKIFY_API_TOKEN:-}" ]]; then
    MISSING_CONFIG="CLOCKIFY_API_TOKEN"
  elif [[ -z "${CLOCKIFY_WORKSPACE_ID:-}" ]]; then
    MISSING_CONFIG="CLOCKIFY_WORKSPACE_ID"
  fi
  if [[ -n "$MISSING_CONFIG" ]]; then
    if $REQUIRE_CONFIG; then
      echo "[Clockify] ERRO — $MISSING_CONFIG não configurado." >&2
      exit 1
    fi
    echo "[Clockify] SKIP — $MISSING_CONFIG não configurado"
    exit 0
  fi
fi

PROJECT_ID="${CLOCKIFY_PROJECT_ID:-}"

# O envio real executa o .env com source sempre que ele é um arquivo e
# falta no ambiente alguma das três variáveis, mesmo com o projeto
# exportado. O código do arquivo pode então trocar o projeto (pelas
# variáveis SHELL_CLOCKIFY_* acima ou redefinindo um comando) ou parar o
# envio (exit). No dry-run, nessa mesma condição, a prévia lê o .env como
# texto, sem executá-lo e sem guardar o token, e só confia no projeto se o
# arquivo inteiro for declarativo: cada linha vazia, comentário ou uma
# atribuição simples de valor literal a uma variável CLOCKIFY_* ou
# SEVENPACE_*. Aí vale o projeto exportado ou, sem ele, a última atribuição
# do arquivo, como no envio real. Com qualquer outra coisa em qualquer
# linha (if, função, source, ;, $, aspas abertas, \ ou CR fora de um
# comentário, byte nulo...), o shell pode chegar a outro valor: a prévia
# não mostra projeto e avisa, com o número da linha e nunca o conteúdo
# dela. Só as variáveis CLOCKIFY_* e SEVENPACE_* são aceitas porque outros
# nomes (PATH, PYTHONPATH, as variáveis SHELL_CLOCKIFY_* acima) mudam o que
# o envio real faz.
PROJECT_UNVERIFIED=false
UNVERIFIED_LINE=""
DOTENV_MISSING=""
if $DRY_RUN && [[ -f "$SCRIPT_DIR/.env" ]]; then
  for name in CLOCKIFY_API_TOKEN CLOCKIFY_WORKSPACE_ID CLOCKIFY_PROJECT_ID; do
    if [[ -z "${!name:-}" ]]; then
      DOTENV_MISSING="${DOTENV_MISSING:+$DOTENV_MISSING, }$name"
    fi
  done
fi
if [[ -n "$DOTENV_MISSING" ]]; then
  if DOTENV_PROJECT=$(python3 -c '
import re, sys
comment = rb"#[^\x00]*"
assignment = (
    rb"(?:export[ \t]+)?(?P<name>(?:CLOCKIFY|SEVENPACE)_[A-Z0-9_]*)="
    rb"(?:(?P<bare>[A-Za-z0-9_.,:/@%+=-]*)"
    rb"|\x27(?P<single>[\x20-\x26\x28-\x7e]*)\x27"
    rb"|\x22(?P<double>[\x20\x23\x25-\x5b\x5d-\x5f\x61-\x7e]*)\x22)"
    rb"(?:[ \t]+(?:" + comment + rb")?)?"
)
line_form = re.compile(rb"[ \t]*(?:(?:" + comment + rb")?|" + assignment + rb")")
project = b""
try:
    with open(sys.argv[1], "rb") as env_file:
        for number, line in enumerate(env_file, 1):
            match = line_form.fullmatch(line[:-1] if line.endswith(b"\n") else line)
            if not match:
                print(number)
                sys.exit(3)
            if match.group("name") == b"CLOCKIFY_PROJECT_ID":
                project = next(
                    value for value in match.group("bare", "single", "double")
                    if value is not None
                )
    print(project.decode("ascii"))
except Exception:
    sys.exit(3)
' "$SCRIPT_DIR/.env"); then
    if [[ -z "$PROJECT_ID" ]]; then
      PROJECT_ID="$DOTENV_PROJECT"
    fi
  else
    PROJECT_UNVERIFIED=true
    PROJECT_ID=""
    if [[ "$DOTENV_PROJECT" =~ ^[0-9]+$ ]]; then
      UNVERIFIED_LINE="$DOTENV_PROJECT"
    fi
  fi
  unset DOTENV_PROJECT
fi

BODY=$(CLOCKIFY_START="$START_UTC" CLOCKIFY_END="$END_UTC" \
  DESCRIPTION="$DESCRIPTION" PROJECT_ID="$PROJECT_ID" \
  python3 -c '
import json, os
body = {
    "start": os.environ["CLOCKIFY_START"],
    "end": os.environ["CLOCKIFY_END"],
    "description": os.environ["DESCRIPTION"],
    "billable": True,
}
if os.environ["PROJECT_ID"]:
    body["projectId"] = os.environ["PROJECT_ID"]
print(json.dumps(body))
')

if $DRY_RUN; then
  echo "[Clockify] DRY RUN — POST /time-entries"
  echo "$BODY" | python3 -m json.tool
  if $PROJECT_UNVERIFIED; then
    if [[ -n "$UNVERIFIED_LINE" ]]; then
      echo "[Clockify] AVISO: o projeto não foi conferido. A linha $UNVERIFIED_LINE do .env não é vazia, nem comentário, nem uma atribuição simples de valor literal a uma variável CLOCKIFY_* ou SEVENPACE_*, e a prévia não executa o arquivo."
    else
      echo "[Clockify] AVISO: o projeto não foi conferido. A prévia não conseguiu ler o .env."
    fi
    # Só os nomes das variáveis vazias no ambiente, nunca um valor.
    if [[ "$DOTENV_MISSING" == *", "* ]]; then
      DOTENV_MISSING="${DOTENV_MISSING%, *} e ${DOTENV_MISSING##*, }"
    fi
    echo "  Sem $DOTENV_MISSING no ambiente, o envio real executa o .env, e o código dele pode trocar o projeto ou impedir o envio."
    echo "  Para conferir, exporte no ambiente $DOTENV_MISSING, para o envio real não executar o .env,"
    echo "  ou deixe no .env só linhas vazias, comentários e atribuições simples de valor literal a variáveis CLOCKIFY_* ou SEVENPACE_*,"
    echo "  como CLOCKIFY_PROJECT_ID=valor. Depois rode o dry-run de novo."
  fi
  exit 0
fi

# Com -H @-, cada linha da entrada vira um cabeçalho: um CR ou LF no
# token criaria outro. O script recusa o token em vez de limpá-lo.
if [[ "$CLOCKIFY_API_TOKEN" == *$'\r'* || "$CLOCKIFY_API_TOKEN" == *$'\n'* ]]; then
  echo "[Clockify] ERRO: CLOCKIFY_API_TOKEN tem quebra de linha (CR ou LF)." >&2
  echo "  Corrija o valor no shell ou no .env. Nada foi enviado." >&2
  exit 1
fi

# CLOCKIFY_WORKSPACE_ID entra no caminho da URL: recusar barras, '..' ou
# metacaracteres impede alterar o endpoint que recebe o cabeçalho X-Api-Key.
WORKSPACE_ID_RE='^[A-Za-z0-9_-]+$'
if [[ "$CLOCKIFY_WORKSPACE_ID" == *$'\r'* || "$CLOCKIFY_WORKSPACE_ID" == *$'\n'* || \
      ! "$CLOCKIFY_WORKSPACE_ID" =~ $WORKSPACE_ID_RE ]]; then
  echo "[Clockify] ERRO: CLOCKIFY_WORKSPACE_ID inválido (use apenas letras, dígitos, '_' ou '-')." >&2
  echo "  Corrija o valor no shell ou no .env. Nada foi enviado." >&2
  exit 1
fi

# O cabeçalho com o token vai pela entrada padrão (-H @-), e não como
# argumento: assim ele não aparece nos argumentos do curl, que são o que
# o ps lista. O token continua no ambiente do processo.
RESPONSE=$(printf 'X-Api-Key: %s\n' "$CLOCKIFY_API_TOKEN" | curl -q -s -w "\n%{http_code}" \
  --proto =https --tlsv1.2 -g \
  -X POST \
  -H @- \
  -H "Content-Type: application/json" \
  -d "$BODY" \
  -- "https://api.clockify.me/api/v1/workspaces/$CLOCKIFY_WORKSPACE_ID/time-entries")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
RESPONSE_BODY=$(echo "$RESPONSE" | sed '$d')

if [[ "$HTTP_CODE" == "201" ]]; then
  ENTRY_ID=$(echo "$RESPONSE_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin).get('id',''))" 2>/dev/null)
  echo "[Clockify] OK — entry criada (ID: $ENTRY_ID)"
else
  echo "[Clockify] ERRO $HTTP_CODE — $RESPONSE_BODY" >&2
  exit 1
fi
