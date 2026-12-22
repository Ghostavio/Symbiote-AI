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
# Como rodar, no diretório do repositório:
#   pwsh -File .\scripts\setup-7pace.ps1
#
# Exige PowerShell 7 ou mais novo (pwsh). Funciona em Windows nativo, não
# em WSL (use o setup-7pace.sh dentro do WSL). No Windows PowerShell 5.1,
# o script recusa logo no começo e não mexe em nada.
#
# Este arquivo é salvo em UTF-8 com BOM. Sem o BOM, o Windows PowerShell
# 5.1 lê o arquivo na página de código do sistema, alguns caracteres viram
# aspas, e o script nem chega à recusa. Pelo mesmo motivo, o arquivo
# inteiro fica com sintaxe que o 5.1 entende: sem ternário, sem ?? ou ?.
# e sem && ou || entre comandos.
# =============================================================

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

# Recusa versão anterior ao PowerShell 7 antes de mexer no disco ou no $PROFILE.
# O comando da mensagem leva o caminho deste arquivo. Sem caminho (o script
# rodou sem arquivo, por exemplo colado no terminal), usa o caminho a partir
# da raiz do repositório.
function Assert-PowerShell7 {
    param($Version, [string]$ScriptPath)
    if ($Version.Major -lt 7) {
        if ([string]::IsNullOrEmpty($ScriptPath)) { $ScriptPath = '.\scripts\setup-7pace.ps1' }
        $escapedPath = [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($ScriptPath)
        Write-Host "Este script precisa do PowerShell 7 ou mais novo, e esta sessão é do PowerShell $Version. Nada foi gravado. Rode com o pwsh: pwsh -File '$escapedPath'" -ForegroundColor Red
        exit 1
    }
}

Assert-PowerShell7 -Version $PSVersionTable.PSVersion -ScriptPath $PSCommandPath
if (-not $IsWindows) {
    Write-Host 'Este script exige o Windows. No macOS, Linux ou WSL, use ./scripts/setup-7pace.sh.' -ForegroundColor Red
    exit 1
}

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
try {
    $token = [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
} finally {
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

if ([string]::IsNullOrWhiteSpace($token)) {
    Write-Host '✗ Token vazio — abortando.' -ForegroundColor Red
    exit 1
}
if ($token -match '[\r\n]') {
    Write-Host '✗ Token contém quebra de linha (CR ou LF) — abortando.' -ForegroundColor Red
    exit 1
}
# Recusa caractere de controle ou fora do ASCII: aceita apenas de U+0020 a U+007E.
if ($token -cmatch '[^\x20-\x7E]') {
    Write-Host 'Token recusado: tem caractere de controle ou fora do ASCII. Nada foi gravado.' -ForegroundColor Red
    exit 1
}

$baseUrl = Read-Host -Prompt "Base URL [$baseUrlDefault]"
# Enter ou só espaços ASCII aceitam o padrão. Tabulação e outros controles
# precisam chegar à validação, mesmo quando aparecem sozinhos.
if (-not $baseUrl -or $baseUrl -cmatch '\A +\z') { $baseUrl = $baseUrlDefault }
if ($baseUrl -match '[\r\n]') {
    Write-Host '✗ Base URL contém quebra de linha (CR ou LF) — abortando.' -ForegroundColor Red
    exit 1
}
if ($baseUrl -cmatch '[^\x20-\x7E]') {
    Write-Host 'Base URL recusada: tem caractere de controle ou fora do ASCII. Nada foi gravado.' -ForegroundColor Red
    exit 1
}

# Só cria o perfil depois de validar as duas entradas.
$profileDir = Split-Path -Parent $profilePath
if (-not (Test-Path -LiteralPath $profileDir)) {
    New-Item -ItemType Directory -Path $profileDir -Force | Out-Null
}
if (-not (Test-Path -LiteralPath $profilePath)) {
    New-Item -ItemType File -Path $profilePath | Out-Null
}

# --- Gravar $HOME\.7pace.ps1 ---
# Escapar os valores para literal entre aspas simples com o escape do
# PowerShell, que cobre todas as formas de aspa simples da linguagem.
$tokenEscaped = [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($token)
$baseUrlEscaped = [System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent($baseUrl)

$secretContent = @"
# 7pace Timetracker — gerado por scripts/setup-7pace.ps1
# NÃO commitar. NÃO compartilhar. NÃO abrir em IDE com AI.
`$env:SEVENPACE_API_TOKEN = '$tokenEscaped'
`$env:SEVENPACE_BASE_URL = '$baseUrlEscaped'
"@

# --- Criar um arquivo novo na mesma pasta e restringir ACL ANTES de gravar o token ---
Assert-SafeSecretTarget -Path $secretFile
$tempFile = Join-Path ([System.IO.Path]::GetDirectoryName($secretFile)) ('.7pace.ps1.' + [System.IO.Path]::GetRandomFileName())
$tempCreated = $false
try {
    [System.IO.File]::Open($tempFile, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None).Dispose()
    $tempCreated = $true
    $acl = Get-Acl -LiteralPath $tempFile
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
    Set-Acl -LiteralPath $tempFile -AclObject $acl
} catch {
    if ($tempCreated) {
        Remove-Item -LiteralPath $tempFile -Force -ErrorAction SilentlyContinue
    }
    Write-Host "✗ Não foi possível restringir ACL de $secretFile — nada foi gravado: $_" -ForegroundColor Red
    exit 1
}

# --- Gravar o token no arquivo novo e trocar o nome por cima do destino ---
# O arquivo novo leva a ACL dele. O File.Move com overwrite troca o arquivo
# de uma vez e recusa uma pasta no destino, onde o Move-Item poria o
# arquivo dentro dela.
try {
    Set-Content -LiteralPath $tempFile -Value $secretContent -Encoding UTF8 -NoNewline:$false
    [System.IO.File]::Move($tempFile, $secretFile, $true)
} catch {
    # Falha ao gravar ou ao trocar o nome: diz em que estado o destino ficou e o motivo.
    $reason = $_.Exception.GetBaseException().Message
    # Se o Test-Path falha com erro (sem acesso, por exemplo), a mensagem sai
    # mesmo assim, com o motivo da falha original.
    try {
        if (Test-Path -LiteralPath $secretFile -PathType Leaf) {
            $state = 'O arquivo anterior continua no lugar.'
        } elseif (Test-Path -LiteralPath $secretFile -PathType Container) {
            $state = 'O destino virou uma pasta: tire-a do caminho e rode o setup de novo.'
        } else {
            $state = 'O destino continua sem arquivo: rode o setup de novo.'
        }
    } catch {
        $state = 'Sem como conferir em que estado o destino ficou: confira-o antes de rodar o setup de novo.'
    }
    Write-Host "Falha ao gravar ${secretFile}. $state Motivo: $reason" -ForegroundColor Red
    exit 1
} finally {
    # Apaga o arquivo novo, se ele ainda existe, e avisa o caminho dele se ele
    # ficou ou se o Remove-Item ou o Test-Path falham com erro (sem acesso, ou
    # uma pasta com arquivos dentro, que o Remove-Item sem -Recurse recusa
    # quando roda sem interagir).
    try {
        Remove-Item -LiteralPath $tempFile -Force -ErrorAction Ignore
        $tempLeft = Test-Path -LiteralPath $tempFile
    } catch {
        $tempLeft = $null
    }
    if ($null -eq $tempLeft) {
        Write-Host "Sem como conferir se o arquivo ${tempFile} saiu da pasta. Ele pode ter o token: se existir, apague-o." -ForegroundColor Red
    } elseif ($tempLeft) {
        Write-Host "O arquivo ${tempFile} ficou na pasta e pode ter o token: apague-o." -ForegroundColor Red
    }
}
Write-Host "✓ Token gravado em $secretFile (ACL restrita a $userId)" -ForegroundColor Green

# --- Adicionar dot-source ao $PROFILE (idempotente) ---
$sourceLine = '. $HOME\.7pace.ps1'
$profileContent = Get-Content -LiteralPath $profilePath -Raw

if ($profileContent -and $profileContent -match '\.7pace\.ps1') {
    Write-Host "✓ `$PROFILE já dá source no $secretFile — não duplicado" -ForegroundColor Green
} else {
    Add-Content -LiteralPath $profilePath -Value ''
    Add-Content -LiteralPath $profilePath -Value '# 7pace Timetracker — configurado por setup-7pace.ps1'
    Add-Content -LiteralPath $profilePath -Value $sourceLine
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
Write-Host 'Para usar o token, abra um novo PowerShell 7 (pwsh).'
Write-Host 'Se esta janela usa o mesmo perfil do pwsh, rode:'
Write-Host "  . `$PROFILE"
Write-Host ''
Write-Host 'Depois valide, no pwsh:'
Write-Host "  if (`$env:SEVENPACE_API_TOKEN) { 'OK' }"
Write-Host '─────────────────────────────────────────────'
