#!/usr/bin/env bash
# ============================================================
# setup-7pace.sh — Configura SEVENPACE_API_TOKEN e SEVENPACE_BASE_URL
# sem gravar o token no shell rc.
#
# Em macOS, oferece duas opções:
#   1. macOS Keychain — encrypted at rest. ~/.7pace contém apenas o
#      comando `security find-generic-password ...`, não o token. O
#      próprio `security` pede o token, que não passa como argumento.
#   2. Arquivo em ~/.7pace com o token em texto puro e chmod 600.
#
# Em Linux/WSL/outros: usa apenas a opção (2).
#
# Em ambos os casos o ~/.zshrc/~/.bashrc apenas dá `source ~/.7pace`:
# abrir o rc num editor não mostra o token. Depois do setup, o token
# fica exportado no shell e nos programas abertos dele, inclusive a
# ferramenta de IA. Ver processes/setup-7pace.md.
# ============================================================

set -euo pipefail

# --- Detectar shell rc ---
detect_rc() {
  local shell_name="${SHELL##*/}"
  case "$shell_name" in
    zsh) echo "$HOME/.zshrc" ;;
    bash)
      if [[ "$(uname)" == "Darwin" ]] && [[ -f "$HOME/.bash_profile" ]]; then
        echo "$HOME/.bash_profile"
      else
        echo "$HOME/.bashrc"
      fi
      ;;
    *) echo "$HOME/.profile" ;;
  esac
}

# --- Escapar valor para aspas simples do shell (' vira '\'') ---
# Assim um token ou URL com aspa simples não vira código no ~/.7pace.
quote_single() {
  local q="'" r="'\\''" escaped
  escaped=${1//$q/$r}
  printf "'%s'" "$escaped"
}

RC_FILE="$(detect_rc)"
SECRET_FILE="$HOME/.7pace"
KEYCHAIN_SERVICE="7pace-api-token"
BASE_URL_DEFAULT="https://<SEVENPACE_ORG>.timehub.7pace.com"
IS_MACOS=false
[[ "$(uname)" == "Darwin" ]] && IS_MACOS=true

check_secret_file_target() {
  if [[ -L "$SECRET_FILE" ]]; then
    echo "✗ $SECRET_FILE é um link simbólico — abortando para não gravar fora do arquivo esperado." >&2
    exit 1
  fi
  if [[ -e "$SECRET_FILE" && ! -f "$SECRET_FILE" ]]; then
    echo "✗ $SECRET_FILE não é um arquivo regular — abortando." >&2
    exit 1
  fi
}

# Opção do mv que troca o nome por cima de um link para pasta, em vez de
# pôr o arquivo dentro dela: -T no mv do GNU, -h no mv do macOS.
MV_TARGET_OPT=""
if mv --version >/dev/null 2>&1; then
  MV_TARGET_OPT="-T"
elif $IS_MACOS; then
  MV_TARGET_OPT="-h"
fi

# O arquivo novo que ainda não tomou o nome do $SECRET_FILE. Se o script
# parar antes da troca, o trap o apaga.
SECRET_TMP=""
remove_secret_tmp() {
  if [[ -n "$SECRET_TMP" && -f "$SECRET_TMP" ]]; then
    rm -f -- "$SECRET_TMP"
  fi
}
trap remove_secret_tmp EXIT

# Grava a entrada padrão num arquivo novo na pasta do $SECRET_FILE, com
# permissão 600 antes do conteúdo, e só então troca o nome por cima dele.
# Depois da troca, confere que o $SECRET_FILE é um arquivo regular, e não
# link nem pasta; se não for, apaga o arquivo novo que o mv tenha posto
# dentro da pasta e sai com erro.
write_secret_file() {
  local inside_folder
  check_secret_file_target
  SECRET_TMP="$(mktemp "$SECRET_FILE.XXXXXX")"
  chmod 600 "$SECRET_TMP"
  cat > "$SECRET_TMP"
  check_secret_file_target
  inside_folder="$SECRET_FILE/${SECRET_TMP##*/}"
  mv -f ${MV_TARGET_OPT:+"$MV_TARGET_OPT"} -- "$SECRET_TMP" "$SECRET_FILE"
  SECRET_TMP=""
  if [[ ! -f "$SECRET_FILE" || -L "$SECRET_FILE" ]]; then
    rm -f -- "$inside_folder" || true
    echo "✗ $SECRET_FILE não é um arquivo regular depois da troca de nome — nada foi gravado nele, abortando." >&2
    exit 1
  fi
}

check_secret_file_target

echo "🔑 Setup 7pace Timetracker"
echo ""
echo "  OS:           $(uname -s)"
echo "  Shell:        ${SHELL##*/}"
echo "  Arquivo rc:   $RC_FILE"
echo ""

# --- Escolher modo de armazenamento ---
STORAGE_MODE="file"
if $IS_MACOS; then
  echo "Detectei macOS. Onde armazenar o token?"
  echo "  1. macOS Keychain (recomendado — encrypted at rest pelo OS)"
  echo "  2. Arquivo plain-text em ~/.7pace (chmod 600)"
  echo ""
  read -r -p "Escolha [1]: " CHOICE
  CHOICE="${CHOICE:-1}"
  case "$CHOICE" in
    1) STORAGE_MODE="keychain" ;;
    2) STORAGE_MODE="file" ;;
    *) echo "✗ Escolha inválida — abortando." >&2; exit 1 ;;
  esac
  echo ""
fi

if [[ "$STORAGE_MODE" == "keychain" ]]; then
  echo "Token será armazenado no macOS Keychain (service: $KEYCHAIN_SERVICE)."
  echo "$SECRET_FILE conterá apenas o comando 'security find-generic-password',"
  echo "não o token em si."
else
  echo "Token será gravado em texto puro em $SECRET_FILE (chmod 600)."
  echo "O $(basename "$RC_FILE") só dá source nesse arquivo: abrir o rc num editor"
  echo "não mostra o token. Não peça à ferramenta de IA que abra $SECRET_FILE."
fi
echo "Depois do setup, o token fica exportado no shell e nos programas abertos"
echo "dele, inclusive a ferramenta de IA. Ver processes/setup-7pace.md."
echo ""

# Confirmar base URL
read -r -p "Base URL [$BASE_URL_DEFAULT]: " BASE_URL
BASE_URL="${BASE_URL:-$BASE_URL_DEFAULT}"
BASE_URL_QUOTED="$(quote_single "$BASE_URL")"

# --- Gravar segredo conforme modo ---
umask 077
case "$STORAGE_MODE" in
  keychain)
    if [[ -z "${USER:-}" ]]; then
      echo "✗ Variável USER não definida — abortando." >&2
      exit 1
    fi
    check_secret_file_target
    echo "O comando security vai pedir o token agora. Cole o token quando ele pedir."
    # -w por último: o security pede o token no terminal, e o valor não
    # passa como argumento (não aparece no ps nem no histórico).
    # -U atualiza o item se ele já existir.
    if security add-generic-password -U -a "$USER" -s "$KEYCHAIN_SERVICE" -w; then
      echo "✓ Token armazenado no Keychain (service: $KEYCHAIN_SERVICE, account: $USER)"
    else
      echo "✗ Falha ao gravar no Keychain, abortando." >&2
      exit 1
    fi
    write_secret_file <<EOF
# 7pace Timetracker — token no macOS Keychain (gerado por setup-7pace.sh)
# Este arquivo NÃO contém o token: apenas o comando que o recupera.
export SEVENPACE_API_TOKEN=\$(security find-generic-password -s '$KEYCHAIN_SERVICE' -a "\$USER" -w 2>/dev/null)
export SEVENPACE_BASE_URL=$BASE_URL_QUOTED
EOF
    echo "✓ $SECRET_FILE gravado (referencia o Keychain, não contém o token)"
    ;;
  file)
    # --- Pedir token (input oculto) ---
    read -r -s -p "Cole seu token do 7pace (input oculto, Enter para confirmar): " TOKEN
    echo ""
    if [[ -z "$TOKEN" ]]; then
      echo "✗ Token vazio, abortando." >&2
      exit 1
    fi
    if [[ "$TOKEN" == *$'\r'* ]]; then
      echo "✗ Token contém quebra de linha (CR), abortando." >&2
      exit 1
    fi
    TOKEN_QUOTED="$(quote_single "$TOKEN")"
    write_secret_file <<EOF
# 7pace Timetracker — gerado por scripts/setup-7pace.sh
# NÃO commitar. NÃO compartilhar. NÃO abrir em IDE com AI.
export SEVENPACE_API_TOKEN=$TOKEN_QUOTED
export SEVENPACE_BASE_URL=$BASE_URL_QUOTED
EOF
    echo "✓ Token gravado em $SECRET_FILE (permissão 600)"
    ;;
esac

# Limpar variáveis da memória do script
TOKEN=""
TOKEN_QUOTED=""

# --- Adicionar source ao rc (idempotente) ---
SOURCE_LINE='[ -f "$HOME/.7pace" ] && source "$HOME/.7pace"'
if [[ -f "$RC_FILE" ]] && grep -qF '.7pace' "$RC_FILE"; then
  echo "✓ $RC_FILE já dá source no $SECRET_FILE — não duplicado"
else
  {
    echo ""
    echo "# 7pace Timetracker — configurado por setup-7pace.sh"
    echo "$SOURCE_LINE"
  } >> "$RC_FILE"
  echo "✓ Adicionada linha 'source ~/.7pace' em $RC_FILE"
fi

# --- Próximos passos ---
echo ""
echo "─────────────────────────────────────────────"
echo "Para ativar nesta sessão:"
echo "  source $RC_FILE"
echo ""
echo "Ou abra um novo terminal. Depois valide:"
echo "  [[ -n \"\$SEVENPACE_API_TOKEN\" ]] && echo OK"
echo "─────────────────────────────────────────────"
