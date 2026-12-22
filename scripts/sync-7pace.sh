#!/usr/bin/env bash
# ============================================================
# sync-7pace.sh — Registra uma entrada de tempo no 7pace
# Timetracker via REST API v3.2.
#
# Uso:
#   ./scripts/sync-7pace.sh \
#     --description "$(cat "<pasta>/descricao.txt")" \
#     --start "2026-01-14T14:00:00-03:00" \
#     --end "2026-01-14T16:00:00-03:00" \
#     --work-item-id 1234 \
#     [--activity-type "Desenvolvimento"] \
#     [--dry-run]
#
# A descrição entra por arquivo, nunca no texto do comando. O passo a
# passo está em scripts/README.md.
#
# Activity types: nomes de exemplo mapeados no bloco de Activity Type IDs
#                 abaixo; ajuste à taxonomia do seu tenant (nome
#                 desconhecido usa Desenvolvimento).
#
# AUTH (em ordem de preferência):
#   1. Variáveis de ambiente já exportadas no shell:
#        SEVENPACE_API_TOKEN, SEVENPACE_BASE_URL (recomendado).
#      O token não passa pela conversa com a IA, e o script o entrega
#      ao curl pela entrada padrão, fora dos argumentos do curl, que
#      são o que o ps lista. A variável continua no ambiente da sessão,
#      que a ferramenta de IA herda. Ver processes/setup-7pace.md.
#      Setup via skill `setup-7pace` que oferece macOS Keychain,
#      1Password, Bitwarden ou arquivo ~/.7pace.
#
#   2. (Legacy) Arquivo .claude/integrations/timetracking/.env
#      Mantido pra retrocompat — recomendado migrar pra opção 1.
# ============================================================

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# --- Parse argumentos ---
DESCRIPTION=""
START_TIME=""
END_TIME=""
WORK_ITEM_ID=""
ACTIVITY_TYPE="Desenvolvimento"
DRY_RUN=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --description|--start|--end|--work-item-id|--activity-type)
      if [[ $# -lt 2 || "$2" == --* ]]; then
        echo "ERRO: informe um valor para $1." >&2
        exit 1
      fi
      ;;
  esac
  case "$1" in
    --description) DESCRIPTION="$2"; shift 2 ;;
    --start) START_TIME="$2"; shift 2 ;;
    --end) END_TIME="$2"; shift 2 ;;
    --work-item-id) WORK_ITEM_ID="$2"; shift 2 ;;
    --activity-type) ACTIVITY_TYPE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    *) echo "Argumento desconhecido: $1" >&2; exit 1 ;;
  esac
done

# Validação
if [[ -z "$DESCRIPTION" || -z "$START_TIME" || -z "$END_TIME" ]]; then
  echo "ERRO: --description, --start e --end são obrigatórios." >&2
  exit 1
fi
if [[ -z "$WORK_ITEM_ID" ]]; then
  echo "ERRO: --work-item-id é obrigatório para 7pace." >&2
  exit 1
fi
if [[ ! "$WORK_ITEM_ID" =~ ^[0-9]+$ ]]; then
  echo "ERRO: --work-item-id deve conter só dígitos (ex: 1234)." >&2
  echo "  --work-item-id: '$WORK_ITEM_ID'" >&2
  exit 1
fi
if ! INTERVAL=$(python3 "$SCRIPT_DIR/time-entry-interval.py" "$START_TIME" "$END_TIME"); then
  exit 1
fi
DURATION_SECONDS=$(INTERVAL_JSON="$INTERVAL" python3 -c 'import json, os; print(json.loads(os.environ["INTERVAL_JSON"])["duration_seconds"])')
START_UTC=$(INTERVAL_JSON="$INTERVAL" python3 -c 'import json, os; print(json.loads(os.environ["INTERVAL_JSON"])["start_utc"])')

# --- Activity Type IDs ---
# Os IDs abaixo são específicos do SEU tenant 7pace. Obtenha-os via API:
#   printf 'Authorization: Bearer %s\n' "$SEVENPACE_API_TOKEN" | curl -q -s \
#     --proto =https --tlsv1.2 -g -H @- \
#     -- "$SEVENPACE_BASE_URL/api/rest/activityTypes?api-version=3.2" | python3 -m json.tool
# Em seguida, substitua os placeholders abaixo. Os nomes são exemplos comuns —
# ajuste à taxonomia de atividades do seu time.
case "$ACTIVITY_TYPE" in
  "Operação") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_OPERACAO>" ;;
  "Reunião") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_REUNIAO>" ;;
  "Rituais Scrum") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_RITUAIS_SCRUM>" ;;
  "Planejamento") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_PLANEJAMENTO>" ;;
  "Homologação") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_HOMOLOGACAO>" ;;
  "Treinamento") ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_TREINAMENTO>" ;;
  *) ACTIVITY_TYPE_ID="<7PACE_ACTIVITY_ID_DESENVOLVIMENTO>" ;;
esac

echo "=== Sync Time Entry ==="
echo "  Descrição:     $DESCRIPTION"
echo "  Início:        $START_TIME"
echo "  Fim:           $END_TIME"
echo "  Duração:       $((DURATION_SECONDS / 3600))h $((DURATION_SECONDS % 3600 / 60))min"
echo "  Work Item:     $WORK_ITEM_ID"
echo "  Activity Type: $ACTIVITY_TYPE ($ACTIVITY_TYPE_ID)"
echo ""

# ============================================================
# 7PACE TIMETRACKER
# ============================================================
if ! $DRY_RUN; then
  # Preferir env vars já exportadas; só carregar .env legado se nada estiver setado
  if [[ -z "${SEVENPACE_API_TOKEN:-}" ]] && [[ -f "$PROJECT_ROOT/.claude/integrations/timetracking/.env" ]]; then
    set -a
    source "$PROJECT_ROOT/.claude/integrations/timetracking/.env"
    set +a
  fi

  if [[ -z "${SEVENPACE_API_TOKEN:-}" ]]; then
    echo "[7pace] ERRO — SEVENPACE_API_TOKEN não configurado." >&2
    echo "  Recomendado: rode a skill /setup-7pace que oferece macOS Keychain," >&2
    echo "  1Password, Bitwarden ou arquivo ~/.7pace (o token não passa pela conversa)." >&2
    echo "  Alternativa rápida (não-segura): export SEVENPACE_API_TOKEN='seu-token'." >&2
    exit 1
  fi

  # Com -H @-, cada linha da entrada vira um cabeçalho: um CR ou LF no
  # token criaria outro. O script recusa o token em vez de limpá-lo.
  if [[ "$SEVENPACE_API_TOKEN" == *$'\r'* || "$SEVENPACE_API_TOKEN" == *$'\n'* ]]; then
    echo "[7pace] ERRO: SEVENPACE_API_TOKEN tem quebra de linha (CR ou LF)." >&2
    echo "  Corrija o valor exportado no shell ou no .env legado. Nada foi enviado." >&2
    exit 1
  fi

  # Vazia, ou com < ou > de um marcador ainda não trocado, conta como não
  # configurada. A conferência não compara com o texto do exemplo, porque a
  # personalização do kit troca esse texto pela URL do projeto.
  SEVENPACE_BASE_URL="${SEVENPACE_BASE_URL:-}"
  if [[ -z "$SEVENPACE_BASE_URL" || "$SEVENPACE_BASE_URL" == *[\<\>]* ]]; then
    echo "[7pace] ERRO: SEVENPACE_BASE_URL não configurada (informe a URL HTTPS do seu tenant, sem o placeholder)." >&2
    echo "  Nada foi enviado." >&2
    exit 1
  fi
  if [[ "$SEVENPACE_BASE_URL" == *$'\r'* || "$SEVENPACE_BASE_URL" == *$'\n'* || \
        "$SEVENPACE_BASE_URL" == *".."* || "${SEVENPACE_BASE_URL#https://}" == *"//"* ]]; then
    echo "[7pace] ERRO: SEVENPACE_BASE_URL inválida (use https://<host>[:porta][/caminho], sem placeholders, credenciais ou query)." >&2
    echo "  Nada foi enviado." >&2
    exit 1
  fi
  SEVENPACE_BASE_URL="${SEVENPACE_BASE_URL%/}"
  BASE_URL_RE='^https://[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?$'
  if [[ ! "$SEVENPACE_BASE_URL" =~ $BASE_URL_RE ]]; then
    echo "[7pace] ERRO: SEVENPACE_BASE_URL inválida (use https://<host>[:porta][/caminho], sem placeholders, credenciais ou query)." >&2
    echo "  Nada foi enviado." >&2
    exit 1
  fi

  # Só o tipo selecionado precisa estar configurado. O dry-run continua
  # mostrando o marcador para ajudar a identificar o mapeamento que falta.
  if [[ -z "$ACTIVITY_TYPE_ID" || "$ACTIVITY_TYPE_ID" == *[[:space:]\<\>]* ]]; then
    echo "[7pace] Configure o ID de atividade do tipo selecionado em scripts/sync-7pace.sh." >&2
    echo "  Use o ID do seu tenant, sem espaços ou marcadores. Nada foi enviado." >&2
    exit 1
  fi
fi

BODY=$(WORK_ITEM_ID="$WORK_ITEM_ID" DURATION_SECONDS="$DURATION_SECONDS" \
  START_TIME="$START_UTC" DESCRIPTION="$DESCRIPTION" ACTIVITY_TYPE_ID="$ACTIVITY_TYPE_ID" \
  python3 -c '
import json, os
body = {
    "workItemId": int(os.environ["WORK_ITEM_ID"]),
    "length": int(os.environ["DURATION_SECONDS"]),
    "timeStamp": os.environ["START_TIME"],
    "comment": os.environ["DESCRIPTION"],
    "activityTypeId": os.environ["ACTIVITY_TYPE_ID"],
}
print(json.dumps(body))
')

if $DRY_RUN; then
  echo "[7pace] DRY RUN — POST /api/rest/workLogs?api-version=3.2"
  echo "$BODY" | python3 -m json.tool
else
  # O cabeçalho com o token vai pela entrada padrão (-H @-), e não como
  # argumento: assim ele não aparece nos argumentos do curl, que são o
  # que o ps lista. O token continua no ambiente do processo.
  RESPONSE=$(printf 'Authorization: Bearer %s\n' "$SEVENPACE_API_TOKEN" | curl -q -s -w "\n%{http_code}" \
    --proto =https --tlsv1.2 -g \
    -X POST \
    -H @- \
    -H "Content-Type: application/json" \
    -d "$BODY" \
    -- "$SEVENPACE_BASE_URL/api/rest/workLogs?api-version=3.2")

  HTTP_CODE=$(echo "$RESPONSE" | tail -1)
  RESPONSE_BODY=$(echo "$RESPONSE" | sed '$d')

  if [[ "$HTTP_CODE" == "200" || "$HTTP_CODE" == "201" ]]; then
    ENTRY_ID=$(echo "$RESPONSE_BODY" | python3 -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('id',''))" 2>/dev/null)
    if [[ -n "$ENTRY_ID" ]]; then
      echo "[7pace] OK — worklog criado (ID: $ENTRY_ID)"
    else
      # HTTP 2xx mas o payload não veio com data.id — algo mudou na API ou o formato é inesperado.
      echo "[7pace] AVISO — HTTP $HTTP_CODE mas não foi possível extrair o ID do worklog." >&2
      echo "[7pace] Resposta: $RESPONSE_BODY" >&2
      exit 1
    fi
  else
    echo "[7pace] ERRO $HTTP_CODE — $RESPONSE_BODY" >&2
    exit 1
  fi
fi

echo ""
echo "=== Sync concluído ==="
