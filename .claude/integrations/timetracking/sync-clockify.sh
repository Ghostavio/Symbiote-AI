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
# .env: se o projeto não estiver exportado, lê do arquivo só a linha
# CLOCKIFY_PROJECT_ID, como texto.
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

# No dry-run o .env não roda, mas o envio real tiraria dele o projeto que
# não está exportado. A prévia lê do .env só a linha CLOCKIFY_PROJECT_ID,
# como texto: não executa o arquivo nem guarda o token. Se a linha não
# for uma atribuição simples, a prévia avisa que o projeto não foi conferido.
PROJECT_UNVERIFIED=false
if $DRY_RUN && [[ -z "$PROJECT_ID" && -f "$SCRIPT_DIR/.env" ]]; then
  if ! PROJECT_ID=$(python3 -c '
import re, sys
mention = re.compile(rb"\bCLOCKIFY_PROJECT_ID\b")
simple = re.compile(
    rb"[ \t]*(?:export[ \t]+)?CLOCKIFY_PROJECT_ID="
    rb"(?:([\w.-]*)|\x27([\w.-]*)\x27|\x22([\w.-]*)\x22)"
    rb"(?:[ \t]+#.*)?[ \t]*\n?"
)
value = b""
try:
    with open(sys.argv[1], "rb") as env_file:
        for line in env_file:
            if line.lstrip(b" \t").startswith(b"#") or not mention.search(line):
                continue
            match = simple.fullmatch(line)
            if not match:
                sys.exit(3)
            value = next(group for group in match.groups() if group is not None)
except OSError:
    sys.exit(3)
print(value.decode("ascii"))
' "$SCRIPT_DIR/.env"); then
    PROJECT_ID=""
    PROJECT_UNVERIFIED=true
  fi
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
    echo "[Clockify] AVISO: o projeto não foi conferido. A prévia não leu CLOCKIFY_PROJECT_ID do .env sem executar o arquivo."
    echo "  Escreva no .env a forma CLOCKIFY_PROJECT_ID=valor, ou exporte CLOCKIFY_PROJECT_ID no shell, e rode o dry-run de novo."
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

# O cabeçalho com o token vai pela entrada padrão (-H @-), e não como
# argumento: assim ele não aparece nos argumentos do curl, que são o que
# o ps lista. O token continua no ambiente do processo.
RESPONSE=$(printf 'X-Api-Key: %s\n' "$CLOCKIFY_API_TOKEN" | curl -s -w "\n%{http_code}" \
  -X POST \
  -H @- \
  -H "Content-Type: application/json" \
  -d "$BODY" \
  "https://api.clockify.me/api/v1/workspaces/$CLOCKIFY_WORKSPACE_ID/time-entries")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
RESPONSE_BODY=$(echo "$RESPONSE" | sed '$d')

if [[ "$HTTP_CODE" == "201" ]]; then
  ENTRY_ID=$(echo "$RESPONSE_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin).get('id',''))" 2>/dev/null)
  echo "[Clockify] OK — entry criada (ID: $ENTRY_ID)"
else
  echo "[Clockify] ERRO $HTTP_CODE — $RESPONSE_BODY" >&2
  exit 1
fi
