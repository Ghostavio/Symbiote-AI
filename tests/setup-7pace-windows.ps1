param([switch]$Legacy)
# Rode em um processo Windows com -NoProfile -NonInteractive. Só o Read-Host
# é simulado. O script, o perfil, a ACL e a troca de arquivo usam o disco.
$ErrorActionPreference = 'Stop'
$version = $PSVersionTable.PSVersion
if ($env:OS -ne 'Windows_NT') { throw 'Este teste exige Windows.' }
if ($Legacy) {
    if ($version.Major -ne 5 -or $version.Minor -ne 1) { throw "Esperado 5.1, recebido $version" }
} elseif ($version.Major -lt 7) { throw "Esperado 7 ou mais novo, recebido $version" }

$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
[void][IO.Directory]::CreateDirectory($root)
try {
    $sandbox = Join-Path $root 'casa'
    [void][IO.Directory]::CreateDirectory($sandbox)
    Set-Variable -Name HOME -Scope Local -Value $sandbox -Force
    $profileFile = Join-Path $sandbox 'perfil\Microsoft.PowerShell_profile.ps1'
    $PROFILE = @{ CurrentUserCurrentHost = $profileFile }
    if ($HOME -cne $sandbox -or $PROFILE.CurrentUserCurrentHost -cne $profileFile) {
        throw 'Não foi possível isolar a pasta pessoal e o perfil.'
    }
    $target = Join-Path $sandbox '.7pace.ps1'
    $setup = Join-Path $root 'kit $exemplo`x d''agua.ps1'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\scripts\setup-7pace.ps1') -Destination $setup

    function Read-Host {
        param([string]$Prompt, [switch]$AsSecureString)
        if ($Legacy) { throw 'O 5.1 chegou à coleta dos dados.' }
        if ($AsSecureString) { return ConvertTo-SecureString $testToken -AsPlainText -Force }
        return $testUrl
    }

    function Invoke-Setup([int]$ExpectedExit) {
        $global:LASTEXITCODE = 0
        $messages = (& $setup 6>&1) -join "`n"
        if ($LASTEXITCODE -ne $ExpectedExit) { throw "Saída $LASTEXITCODE, esperada $ExpectedExit" }
        if ($testToken -and $messages.Contains($testToken)) { throw 'O token apareceu na saída.' }
        return $messages
    }

    if ($Legacy) {
        $message = Invoke-Setup 1
        $command = "pwsh -File '" + $setup.Replace("'", "''") + "'"
        if (-not $message.Contains("PowerShell $version. Nada foi gravado.") -or
            -not $message.Contains($command) -or (Get-ChildItem -LiteralPath $sandbox -Force)) {
            throw 'O 5.1 precisa recusar sem gravar e mostrar o comando com caminho literal.'
        }
        Write-Output "Recusa no Windows PowerShell $version conferida."
        exit 0
    }

    $testUrl = 'https://exemplo.invalid'
    $testToken = "antes`0depois"
    $message = Invoke-Setup 1
    if (-not $message.Contains('Token recusado') -or (Get-ChildItem -LiteralPath $sandbox -Force)) {
        throw 'O token com NUL precisa ser recusado por inteiro.'
    }
    $testToken = "ficticio'1"
    foreach ($testUrl in @("`t", [string][char]0xA0)) {
        $message = Invoke-Setup 1
        if (-not $message.Contains('Base URL recusada') -or (Get-ChildItem -LiteralPath $sandbox -Force)) {
            throw 'A URL inválida precisa ser recusada antes de criar o perfil ou o arquivo.'
        }
    }

    $testUrl = 'https://exemplo.invalid'
    [void](Invoke-Setup 0)
    . $profileFile
    if ($env:SEVENPACE_API_TOKEN -cne $testToken) { throw 'O token com aspa mudou.' }
    $original = [IO.File]::ReadAllText($target)
    $testToken = 'ficticio-2'
    $locked = [IO.File]::Open($target, 'Open', 'Read', 'Read')
    try {
        $message = Invoke-Setup 1
        if (-not $message.Contains('Falha ao gravar') -or [IO.File]::ReadAllText($target) -cne $original) {
            throw 'A tentativa com destino em uso deve preservar o arquivo anterior.'
        }
    } finally {
        $locked.Dispose()
    }
    [void](Invoke-Setup 0)
    if (Get-ChildItem -LiteralPath $sandbox -Force | Where-Object { $_.Name -like '.7pace.ps1.*' }) {
        throw 'Sobrou temporário.'
    }
    $acl = Get-Acl -LiteralPath $target
    $rules = $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().User
    if (-not $acl.AreAccessRulesProtected -or $rules.Count -ne 1 -or
        $rules[0].IdentityReference -ne $me -or $rules[0].AccessControlType -ne 'Allow') {
        throw 'O arquivo precisa ter acesso restrito à conta do teste.'
    }
    $lines = Get-Content -LiteralPath $profileFile
    if (@($lines -ceq '. $HOME\.7pace.ps1').Count -ne 1 -or ($lines -match 'ficticio')) {
        throw 'O perfil precisa carregar o arquivo uma única vez, sem conter o token.'
    }
    . $profileFile
    if ($env:SEVENPACE_API_TOKEN -cne $testToken -or $env:SEVENPACE_BASE_URL -cne $testUrl) {
        throw 'O perfil não carregou os valores da última execução.'
    }
    Write-Output "Setup, troca, limpeza, ACL e perfil conferidos no PowerShell $version."
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}
exit 0
