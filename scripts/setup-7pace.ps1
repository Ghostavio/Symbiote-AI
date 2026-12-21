# =============================================================
# setup-7pace.ps1 — Configura SEVENPACE_API_TOKEN e SEVENPACE_BASE_URL
# armazenando o token em $HOME\.7pace.ps1 (fora do $PROFILE).
#
# Equivalente Windows do setup-7pace.sh. Mesmos princípios:
#   - Token nunca passa pela conversa com AI
#   - Mantido em arquivo dedicado fora do $PROFILE: abrir o $PROFILE
#     num editor não mostra o token. O arquivo dedicado guarda o token
#     em texto puro, e o valor fica em $env: na sessão do PowerShell e
#     nos programas abertos dela, inclusive a ferramenta de IA.
#     Ver processes/setup-7pace.md.
#
# Como rodar:
#   .\scripts\setup-7pace.ps1
#
# Em PowerShell 5.1+ ou 7.x. Funciona em Windows nativo, não em WSL
# (use o setup-7pace.sh dentro do WSL).
# =============================================================

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$secretFile = Join-Path $HOME '.7pace.ps1'
$baseUrlDefault = 'https://<SEVENPACE_ORG>.timehub.7pace.com'

function Assert-SafeSecretTarget {
    param([string]$Path)
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($null -ne $item) {
        if (($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            Write-Host "✗ $Path é um link simbólico ou junction — abortando para não gravar fora do arquivo esperado." -ForegroundColor Red
            exit 1
        }
        if ($item.PSIsContainer) {
            Write-Host "✗ $Path é um diretório — abortando." -ForegroundColor Red
            exit 1
        }
    }
}

Assert-SafeSecretTarget -Path $secretFile

# --- Localizar $PROFILE ---
$profilePath = $PROFILE.CurrentUserCurrentHost
$profileDir = Split-Path -Parent $profilePath
if (-not (Test-Path $profileDir)) {
    New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
}
if (-not (Test-Path $profilePath)) {
    New-Item -ItemType File -Path $profilePath -Force | Out-Null
}

Write-Host '🔑 Setup 7pace Timetracker (Windows)' -ForegroundColor Cyan
Write-Host ''
Write-Host "  OS:          $([System.Environment]::OSVersion.VersionString)"
Write-Host "  PowerShell:  $($PSVersionTable.PSVersion)"
Write-Host "  `$PROFILE:    $profilePath"
Write-Host "  Token será gravado em: $secretFile (ACL restrita ao seu usuário)"
Write-Host ''
Write-Host 'Por que um arquivo separado? Abrir o $PROFILE num editor com IA'
Write-Host 'não mostra o token. O .7pace.ps1 guarda o token em texto puro, e o'
Write-Host 'valor fica em $env: para os programas abertos deste PowerShell,'
Write-Host 'inclusive a ferramenta de IA. Não peça a ela que abra o arquivo.'
Write-Host ''

# --- Pedir token (SecureString → texto, sem ficar no histórico) ---
$secureToken = Read-Host -AsSecureString -Prompt 'Cole seu token do 7pace (input oculto)'
$bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
$token = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

if ([string]::IsNullOrWhiteSpace($token)) {
    Write-Host '✗ Token vazio — abortando.' -ForegroundColor Red
    exit 1
}
if ($token -match '[\r\n]') {
    Write-Host '✗ Token contém quebra de linha (CR ou LF) — abortando.' -ForegroundColor Red
    exit 1
}

$baseUrl = Read-Host -Prompt "Base URL [$baseUrlDefault]"
if ([string]::IsNullOrWhiteSpace($baseUrl)) { $baseUrl = $baseUrlDefault }
if ($baseUrl -match '[\r\n]') {
    Write-Host '✗ Base URL contém quebra de linha (CR ou LF) — abortando.' -ForegroundColor Red
    exit 1
}

# --- Gravar $HOME\.7pace.ps1 ---
# Escapar aspas simples para literal PowerShell
$tokenEscaped = $token -replace "'", "''"
$baseUrlEscaped = $baseUrl -replace "'", "''"

$secretContent = @"
# 7pace Timetracker — gerado por scripts/setup-7pace.ps1
# NÃO commitar. NÃO compartilhar. NÃO abrir em IDE com AI.
`$env:SEVENPACE_API_TOKEN = '$tokenEscaped'
`$env:SEVENPACE_BASE_URL = '$baseUrlEscaped'
"@

# --- Criar arquivo vazio (se novo) e restringir ACL ANTES de gravar o token ---
Assert-SafeSecretTarget -Path $secretFile
$existedBefore = $null -ne (Get-Item -LiteralPath $secretFile -Force -ErrorAction SilentlyContinue)
try {
    if (-not $existedBefore) {
        Set-Content -LiteralPath $secretFile -Value '' -Encoding UTF8 -NoNewline
    }
    $acl = Get-Acl -LiteralPath $secretFile
    $acl.SetAccessRuleProtection($true, $false)  # remove herança
    foreach ($existingRule in @($acl.Access)) {
        [void]$acl.RemoveAccessRule($existingRule)
    }
    $userId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
        $userId,
        'FullControl',
        'Allow')
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $secretFile -AclObject $acl
} catch {
    if (-not $existedBefore -and ($null -ne (Get-Item -LiteralPath $secretFile -Force -ErrorAction SilentlyContinue))) {
        Remove-Item -LiteralPath $secretFile -Force -ErrorAction SilentlyContinue
    }
    Write-Host "✗ Não foi possível restringir ACL de $secretFile — nada foi gravado: $_" -ForegroundColor Red
    exit 1
}

Assert-SafeSecretTarget -Path $secretFile
Set-Content -LiteralPath $secretFile -Value $secretContent -Encoding UTF8 -NoNewline:$false
Write-Host "✓ Token gravado em $secretFile (ACL restrita a $userId)" -ForegroundColor Green

# --- Adicionar dot-source ao $PROFILE (idempotente) ---
$sourceLine = '. $HOME\.7pace.ps1'
$profileContent = Get-Content -Path $profilePath -Raw -ErrorAction SilentlyContinue

if ($profileContent -and $profileContent -match '\.7pace\.ps1') {
    Write-Host "✓ `$PROFILE já dá source no $secretFile — não duplicado" -ForegroundColor Green
} else {
    Add-Content -Path $profilePath -Value ''
    Add-Content -Path $profilePath -Value '# 7pace Timetracker — configurado por setup-7pace.ps1'
    Add-Content -Path $profilePath -Value $sourceLine
    Write-Host "✓ Adicionada linha '$sourceLine' em $profilePath" -ForegroundColor Green
}

# --- Limpar token da memória ---
$token = $null
$tokenEscaped = $null
$secretContent = $null
$secureToken.Dispose()
[System.GC]::Collect()

Write-Host ''
Write-Host '─────────────────────────────────────────────'
Write-Host 'Para ativar nesta sessão:'
Write-Host "  . `$PROFILE"
Write-Host ''
Write-Host 'Ou abra um novo PowerShell. Depois valide:'
Write-Host "  if (`$env:SEVENPACE_API_TOKEN) { 'OK' }"
Write-Host '─────────────────────────────────────────────'
