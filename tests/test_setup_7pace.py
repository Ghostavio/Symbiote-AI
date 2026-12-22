import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/setup-7pace.sh"
PS1_SCRIPT = SCRIPT.with_suffix(".ps1")
# Ferramentas externas que o setup usa. O PATH do teste só tem estas e os
# falsos de uname e security: o security de verdade nunca é alcançado.
TOOLS = ("cat", "chmod", "grep", "basename", "mktemp", "mv", "rm")
# Modos que gravam o ~/.7pace: sistema do uname falso, entrada do script, um
# trecho que o arquivo novo precisa ter e a mensagem de sucesso da gravação.
SECRET_FILE_MODES = (
    ("Linux", "https://exemplo.invalid\ntoken-novo\n",
     "export SEVENPACE_API_TOKEN='token-novo'", "Token gravado em"),
    ("Darwin", "1\n\n",
     "security find-generic-password -s '7pace-api-token'", "gravado (referencia o Keychain"),
)
# As cinco formas de aspa simples que o PowerShell aceita num literal:
# U+0027, U+2018, U+2019, U+201A e U+201B.
PS_SINGLE_QUOTES = tuple(chr(code) for code in (0x27, 0x2018, 0x2019, 0x201A, 0x201B))
PS_ESCAPE = "[System.Management.Automation.Language.CodeGeneration]::EscapeSingleQuotedStringContent"
# Faixa que o setup-7pace.ps1 recusa no token e na base URL.
PS_OUTSIDE_PRINTABLE_ASCII = r"[^\x20-\x7E]"
# O setup-7pace.ps1 é salvo em UTF-8 com BOM, e os testes o leem com utf-8-sig.
UTF8_BOM = b"\xef\xbb\xbf"
# Recusa do setup-7pace.ps1 quando a versão do PowerShell é anterior à 7, e a
# chamada que a faz logo no começo do script. O comando da recusa leva o
# caminho do próprio script, entre aspas; sem caminho, o da raiz do repositório.
PS_VERSION_REFUSAL = (
    "Este script precisa do PowerShell 7 ou mais novo, e esta sessão é do "
    "PowerShell {version}. Nada foi gravado. Rode com o pwsh: "
    "pwsh -File '{path}'"
)
PS_REFUSAL_FALLBACK_PATH = ".\\scripts\\setup-7pace.ps1"
PS_VERSION_CALL = (
    "Assert-PowerShell7 -Version $PSVersionTable.PSVersion -ScriptPath $PSCommandPath"
)
# Aviso do setup-7pace.ps1 quando o arquivo novo não pôde ser apagado.
PS_LEFTOVER_WARNING = "ficou na pasta e pode ter o token: apague-o."
# Aviso do setup-7pace.ps1 quando não dá para conferir que o arquivo novo saiu.
PS_UNCHECKED_WARNING = (
    "Sem como conferir se o arquivo {} saiu da pasta. "
    "Ele pode ter o token: se existir, apague-o."
)
# Estados do destino que a mensagem de falha da gravação informa.
PS_STATE_KEPT = "O arquivo anterior continua no lugar."
PS_STATE_FOLDER = "O destino virou uma pasta: tire-a do caminho e rode o setup de novo."
PS_STATE_MISSING = "O destino continua sem arquivo: rode o setup de novo."
PS_STATE_UNCHECKED = (
    "Sem como conferir em que estado o destino ficou: "
    "confira-o antes de rodar o setup de novo."
)
# Uma pasta no lugar do arquivo novo: o Set-Content falha antes da troca.
PS_FOLDER_AS_NEW_FILE = "[void][System.IO.Directory]::CreateDirectory($tempFile)"
# A mesma pasta, com um arquivo dentro: sem -Recurse, o Remove-Item pede
# confirmação, e numa sessão sem interação isso é um erro que interrompe.
PS_FULL_FOLDER_AS_NEW_FILE = (
    PS_FOLDER_AS_NEW_FILE
    + "; [System.IO.File]::WriteAllText((Join-Path $tempFile 'dentro'), 'x')"
)
# Um Remove-Item falso, que falha sem interromper, deixa o arquivo novo na
# pasta em qualquer sistema e sem depender de permissão. Uma pasta com
# conteúdo não serve: sem -Recurse, o Remove-Item pede confirmação.
PS_REMOVE_ITEM_FAILS = (
    "function Remove-Item { [CmdletBinding()] "
    "param([string]$LiteralPath, [switch]$Force) Write-Error 'apagar recusado' }\n"
)
# Sem acesso ao caminho, o Test-Path falha com erro, e o 'Stop' do script faz
# dele uma exceção. Este Test-Path falso faz o mesmo nos caminhos da lista
# $denied e consulta o de verdade nos outros, sem depender de permissão.
PS_TEST_PATH_DENIED_MARK = "consulta recusada no teste"
PS_TEST_PATH_DENIES = (
    "function Test-Path { [CmdletBinding()] "
    "param([string]$LiteralPath, [string]$PathType = 'Any') "
    "if ($denied -contains $LiteralPath) { "
    "Write-Error -Category PermissionDenied -Exception "
    f"([System.UnauthorizedAccessException]::new('{PS_TEST_PATH_DENIED_MARK}')); return }}; "
    "Microsoft.PowerShell.Management\\Test-Path -LiteralPath $LiteralPath -PathType $PathType }\n"
)
# Roda, para cada caso, as linhas do setup-7pace.ps1 que escapam os valores e
# montam o conteúdo do arquivo, e confere com o analisador do PowerShell que o
# conteúdo tem só as duas atribuições, cada uma com um literal entre aspas
# simples igual ao valor de entrada.
PS_CONTENT_CHECK = r"""
$ErrorActionPreference = 'Stop'
$cases = @($env:SETUP_7PACE_CASES | ConvertFrom-Json)
$checked = 0
foreach ($case in $cases) {
    $token = [string]$case.token
    $baseUrl = [string]$case.baseUrl
<<BLOCO_DO_SCRIPT>>
    $parseTokens = $null
    $parseErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseInput($secretContent, [ref]$parseTokens, [ref]$parseErrors)
    if ($parseErrors.Count -gt 0) { Write-Output "ERRO_DE_SINTAXE caso $checked"; exit 1 }
    $commands = @($ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.CommandAst] }, $true))
    if ($commands.Count -ne 0) { Write-Output "COMANDO_NO_CONTEUDO caso $checked"; exit 1 }
    $statements = @($ast.EndBlock.Statements)
    if ($statements.Count -ne 2) { Write-Output "COMANDOS_DEMAIS caso $checked"; exit 1 }
    $expected = @(
        @('$env:SEVENPACE_API_TOKEN', $token),
        @('$env:SEVENPACE_BASE_URL', $baseUrl)
    )
    for ($i = 0; $i -lt 2; $i++) {
        $statement = $statements[$i]
        if ($statement -isnot [System.Management.Automation.Language.AssignmentStatementAst]) { Write-Output "NAO_E_ATRIBUICAO caso $checked"; exit 1 }
        if ($statement.Left.Extent.Text -cne $expected[$i][0]) { Write-Output "VARIAVEL_ERRADA caso $checked"; exit 1 }
        $literals = @($statement.Right.FindAll({ param($node) $node -is [System.Management.Automation.Language.StringConstantExpressionAst] }, $true))
        if ($literals.Count -ne 1) { Write-Output "LITERAIS_DEMAIS caso $checked"; exit 1 }
        $literal = $literals[0]
        if ($literal.Extent.Text -cne $statement.Right.Extent.Text) { Write-Output "SOBRA_NA_DIREITA caso $checked"; exit 1 }
        if ([string]$literal.StringConstantType -ne 'SingleQuoted') { Write-Output "NAO_E_ASPA_SIMPLES caso $checked"; exit 1 }
        if (-not [string]::Equals($literal.Value, $expected[$i][1], [System.StringComparison]::Ordinal)) { Write-Output "VALOR_DIFERENTE caso $checked"; exit 1 }
    }
    $checked++
}
Write-Output "CONTEUDO_OK $checked"
"""


class SevenPaceSetupTests(unittest.TestCase):
    def make_sandbox(self, directory, os_name):
        root = Path(directory)
        home = root / "home"
        home.mkdir()
        tools = root / "bin"
        tools.mkdir()
        for tool in TOOLS:
            found = shutil.which(tool)
            self.assertIsNotNone(found, f"ferramenta ausente: {tool}")
            (tools / tool).symlink_to(found)
        uname = tools / "uname"
        uname.write_text(f"#!/bin/sh\nprintf '%s\\n' '{os_name}'\n")
        uname.chmod(0o755)
        security = tools / "security"
        security.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$MOCK_SECURITY_ARGS"\nexit 0\n'
        )
        security.chmod(0o755)
        return root, home, tools

    def run_setup(self, root, home, tools, stdin_text):
        env = {
            "HOME": str(home),
            "SHELL": "/bin/bash",
            "USER": "tester",
            "PATH": str(tools),
            "MOCK_SECURITY_ARGS": str(root / "security-args.txt"),
        }
        return subprocess.run(
            ["/bin/bash", str(SCRIPT)],
            input=stdin_text, env=env,
            capture_output=True, text=True, timeout=10,
        )

    def replace_tool(self, tools, name, script_text):
        tool = tools / name
        if tool.is_symlink() or tool.exists():
            tool.unlink()
        tool.write_text(script_text)
        tool.chmod(0o755)

    def temporaries(self, home):
        return sorted(path.name for path in home.iterdir() if path.name.startswith(".7pace."))

    def source_and_print(self, shell, secret_file, tools, home):
        return subprocess.run(
            [
                shell, "-c",
                'source "$1"; printf "%s\\n%s" "$SEVENPACE_API_TOKEN" "$SEVENPACE_BASE_URL"',
                "_", str(secret_file),
            ],
            env={"PATH": str(tools), "HOME": str(home)},
            capture_output=True, text=True, timeout=10,
        )

    def test_file_mode_escapes_single_quotes_in_token_and_url(self):
        token = "abc'; echo INJETADO-NO-SOURCE; '"
        base_url = "https://exemplo.invalid/a'b"
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            result = self.run_setup(root, home, tools, f"{base_url}\n{token}\n")
            self.assertEqual(result.returncode, 0, result.stderr)

            secret_file = home / ".7pace"
            mode = stat.S_IMODE(secret_file.stat().st_mode)
            self.assertEqual(mode, 0o600)
            self.assertIn('source "$HOME/.7pace"', (home / ".bashrc").read_text())
            self.assertFalse((root / "security-args.txt").exists())

            shells = ["/bin/bash"] + [s for s in (shutil.which("zsh"),) if s]
            for shell in shells:
                with self.subTest(shell=shell):
                    sourced = self.source_and_print(shell, secret_file, tools, home)
                    self.assertEqual(sourced.returncode, 0, sourced.stderr)
                    self.assertEqual(sourced.stdout, f"{token}\n{base_url}")
                    self.assertNotIn("INJETADO-NO-SOURCE\n", sourced.stdout)

    def test_keychain_mode_lets_security_prompt_for_the_token(self):
        never_read = "token-que-o-script-nao-deve-ler"
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Darwin")
            result = self.run_setup(root, home, tools, f"1\n\n{never_read}\n")
            self.assertEqual(result.returncode, 0, result.stderr)

            security_args = (root / "security-args.txt").read_text().splitlines()
            self.assertEqual(
                security_args,
                ["add-generic-password", "-U", "-a", "tester",
                 "-s", "7pace-api-token", "-w"],
            )
            secret_text = (home / ".7pace").read_text()
            self.assertIn("security find-generic-password -s '7pace-api-token'", secret_text)
            self.assertIn(
                "export SEVENPACE_BASE_URL='https://<SEVENPACE_ORG>.timehub.7pace.com'",
                secret_text,
            )
            self.assertNotIn(never_read, secret_text)
            self.assertNotIn(never_read, result.stdout + result.stderr)
            mode = stat.S_IMODE((home / ".7pace").stat().st_mode)
            self.assertEqual(mode, 0o600)

    def test_refuses_symlink_or_directory_at_secret_file(self):
        for os_name, stdin_text in (
            ("Linux", "https://exemplo.invalid\ntoken-teste\n"),
            ("Darwin", "1\n\n"),
        ):
            with self.subTest(os_name=os_name, kind="symlink"):
                with tempfile.TemporaryDirectory() as directory:
                    root, home, tools = self.make_sandbox(directory, os_name)
                    target = root / "alvo.txt"
                    target.write_text("intocado\n")
                    (home / ".7pace").symlink_to(target)

                    result = self.run_setup(root, home, tools, stdin_text)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn("link simbólico", result.stderr)
                    self.assertEqual(target.read_text(), "intocado\n")
                    self.assertFalse((root / "security-args.txt").exists())
                    self.assertFalse((home / ".bashrc").exists())

        with self.subTest(kind="directory"):
            with tempfile.TemporaryDirectory() as directory:
                root, home, tools = self.make_sandbox(directory, "Linux")
                (home / ".7pace").mkdir()
                result = self.run_setup(root, home, tools, "https://exemplo.invalid\ntoken\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("arquivo regular", result.stderr)

    def test_file_mode_restricts_the_new_file_before_writing_and_rejects_cr_in_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            secret_file = home / ".7pace"
            secret_file.write_text("antigo\n")
            secret_file.chmod(0o644)

            order_log = root / "order.log"
            real_chmod = shutil.which("chmod")
            real_cat = shutil.which("cat")
            self.replace_tool(
                tools, "chmod",
                f'#!/bin/sh\necho "chmod $*" >> "{order_log}"\nexec "{real_chmod}" "$@"\n',
            )
            self.replace_tool(
                tools, "cat",
                f'#!/bin/sh\necho "cat" >> "{order_log}"\nexec "{real_cat}" "$@"\n',
            )

            result = self.run_setup(root, home, tools, "https://exemplo.invalid\ntoken-valido\n")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(stat.S_IMODE(secret_file.stat().st_mode), 0o600)
            events = order_log.read_text().splitlines()
            first_chmod = next(i for i, e in enumerate(events) if e.startswith("chmod 600 "))
            first_cat = events.index("cat")
            self.assertLess(
                first_chmod,
                first_cat,
                f"chmod 600 precisa rodar antes de escrever o segredo: {events}",
            )
            # O chmod é no arquivo novo, na mesma pasta, e não no destino.
            chmod_target = events[first_chmod][len("chmod 600 "):]
            self.assertTrue(chmod_target.startswith(str(home / ".7pace.")), events)
            self.assertEqual(self.temporaries(home), [])

        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            result = self.run_setup(root, home, tools, "https://exemplo.invalid\ntoken\rcom-cr\n")
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("quebra de linha", result.stderr)
            self.assertFalse((home / ".7pace").exists())
            self.assertEqual(self.temporaries(home), [])

    def test_existing_secret_file_is_replaced_by_a_new_file(self):
        for os_name, stdin_text, expected_text, _success_text in SECRET_FILE_MODES:
            with self.subTest(os_name=os_name), tempfile.TemporaryDirectory() as directory:
                root, home, tools = self.make_sandbox(directory, os_name)
                secret_file = home / ".7pace"
                secret_file.write_text("antigo\n")
                secret_file.chmod(0o644)
                hard_link = root / "link-fisico"
                os.link(secret_file, hard_link)
                old_inode = secret_file.stat().st_ino

                result = self.run_setup(root, home, tools, stdin_text)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(secret_file.is_symlink())
                self.assertNotEqual(secret_file.stat().st_ino, old_inode)
                self.assertIn(expected_text, secret_file.read_text())
                self.assertEqual(stat.S_IMODE(secret_file.stat().st_mode), 0o600)
                self.assertEqual(hard_link.read_text(), "antigo\n")
                self.assertEqual(self.temporaries(home), [])

    def test_failure_before_the_rename_keeps_the_old_file_and_no_temporary(self):
        failing_tools = (
            # Grava uma parte e falha, como uma interrupção no meio da gravação.
            ("cat", "#!/bin/sh\nprintf 'parcial'\nexit 1\n"),
            ("mv", "#!/bin/sh\nexit 1\n"),
        )
        for os_name, stdin_text, _expected_text, _success_text in SECRET_FILE_MODES:
            for tool_name, tool_script in failing_tools:
                with self.subTest(os_name=os_name, tool=tool_name), \
                        tempfile.TemporaryDirectory() as directory:
                    root, home, tools = self.make_sandbox(directory, os_name)
                    secret_file = home / ".7pace"
                    secret_file.write_text("antigo\n")
                    secret_file.chmod(0o600)
                    old_inode = secret_file.stat().st_ino
                    self.replace_tool(tools, tool_name, tool_script)

                    result = self.run_setup(root, home, tools, stdin_text)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertEqual(secret_file.read_text(), "antigo\n")
                    self.assertEqual(secret_file.stat().st_ino, old_inode)
                    self.assertEqual(self.temporaries(home), [])

    def test_rename_replaces_a_link_to_a_folder_placed_just_before_it(self):
        # Usa o mv da máquina, e o uname falso diz o sistema de verdade para o
        # script escolher a opção do mv que vale nele.
        if sys.platform == "darwin":
            os_name, stdin_text = "Darwin", "2\nhttps://exemplo.invalid\ntoken-novo\n"
        else:
            os_name, stdin_text = "Linux", "https://exemplo.invalid\ntoken-novo\n"
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, os_name)
            folder = root / "pasta"
            folder.mkdir()
            secret_file = home / ".7pace"
            secret_file.write_text("antigo\n")
            marker = root / "troca-chamada"
            real_mv, real_rm, real_ln = (shutil.which(t) for t in ("mv", "rm", "ln"))
            # Antes da troca de nome, o destino vira um link para uma pasta.
            self.replace_tool(
                tools, "mv",
                "#!/bin/sh\n"
                "for last; do :; done\n"
                f'if [ "$last" = "{secret_file}" ]; then\n'
                f'  : > "{marker}"\n'
                f'  "{real_rm}" -f "{secret_file}"\n'
                f'  "{real_ln}" -s "{folder}" "{secret_file}"\n'
                "fi\n"
                f'exec "{real_mv}" "$@"\n',
            )

            result = self.run_setup(root, home, tools, stdin_text)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(marker.exists())
            self.assertFalse(secret_file.is_symlink())
            self.assertTrue(secret_file.is_file())
            self.assertIn("export SEVENPACE_API_TOKEN='token-novo'", secret_file.read_text())
            self.assertEqual(stat.S_IMODE(secret_file.stat().st_mode), 0o600)
            self.assertEqual(list(folder.iterdir()), [])
            self.assertEqual(self.temporaries(home), [])

    def test_after_the_rename_the_target_must_be_a_regular_file(self):
        real_mv, real_rm, real_mkdir = (shutil.which(t) for t in ("mv", "rm", "mkdir"))
        for os_name, stdin_text, _expected_text, success_text in SECRET_FILE_MODES:
            with self.subTest(os_name=os_name), tempfile.TemporaryDirectory() as directory:
                root, home, tools = self.make_sandbox(directory, os_name)
                secret_file = home / ".7pace"
                secret_file.write_text("antigo\n")
                # Antes da troca de nome, uma pasta fica no lugar do destino.
                self.replace_tool(
                    tools, "mv",
                    "#!/bin/sh\n"
                    "for last; do :; done\n"
                    f'if [ "$last" = "{secret_file}" ]; then\n'
                    f'  "{real_rm}" -f "{secret_file}"\n'
                    f'  "{real_mkdir}" "{secret_file}"\n'
                    "fi\n"
                    f'exec "{real_mv}" "$@"\n',
                )

                result = self.run_setup(root, home, tools, stdin_text)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertNotIn(success_text, result.stdout)
                self.assertTrue(secret_file.is_dir())
                self.assertEqual(list(secret_file.iterdir()), [])
                self.assertEqual(self.temporaries(home), [])

    def test_each_run_writes_through_a_new_mktemp_name(self):
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            names_log = root / "mktemp.log"
            real_mktemp = shutil.which("mktemp")
            self.replace_tool(
                tools, "mktemp",
                f'#!/bin/sh\nname=$("{real_mktemp}" "$@") || exit $?\n'
                f'echo "$name" >> "{names_log}"\necho "$name"\n',
            )
            for _ in range(2):
                result = self.run_setup(root, home, tools, "https://exemplo.invalid\ntoken-novo\n")
                self.assertEqual(result.returncode, 0, result.stderr)

            names = names_log.read_text().splitlines()
            self.assertEqual(len(names), 2)
            self.assertNotEqual(names[0], names[1])
            for name in names:
                self.assertRegex(name, "^" + re.escape(str(home / ".7pace.")) + "[A-Za-z0-9]{6}$")
            self.assertEqual(self.temporaries(home), [])

    def test_keychain_mode_fails_cleanly_without_user_env(self):
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Darwin")
            env = {
                "HOME": str(home),
                "SHELL": "/bin/bash",
                "PATH": str(tools),
                "MOCK_SECURITY_ARGS": str(root / "security-args.txt"),
            }
            result = subprocess.run(
                ["/bin/bash", str(SCRIPT)],
                input="1\n\n", env=env,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("USER não definida", result.stderr)
            self.assertNotIn("unbound variable", result.stderr)
            self.assertFalse((root / "security-args.txt").exists())

    def test_powershell_setup_guards_reparse_points_and_restricts_acl_before_writing_secret(self):
        ps1_path = SCRIPT.with_suffix(".ps1")
        text = ps1_path.read_text(encoding="utf-8-sig")
        self.assertIn("Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue", text)
        self.assertIn("ReparsePoint", text)
        self.assertIn("PSIsContainer", text)
        self.assertIn("Get-Acl -LiteralPath $tempFile", text)
        self.assertIn("SetAccessRuleProtection($true, $false)", text)
        self.assertIn("RemoveAccessRule", text)
        self.assertIn("$token -match '[\\r\\n]'", text)

        acl_pos = text.index("Set-Acl -LiteralPath $tempFile -AclObject $acl")
        secret_write_pos = text.index(
            "Set-Content -LiteralPath $tempFile -Value $secretContent"
        )
        self.assertLess(
            acl_pos,
            secret_write_pos,
            "ACL restritiva precisa ser aplicada antes de gravar o token em disco",
        )
        catch_block = text[text.index("} catch {"):secret_write_pos]
        self.assertIn("exit 1", catch_block)

        pwsh = shutil.which("pwsh")
        if pwsh:
            parse_cmd = (
                "$err = $null; "
                "[void][System.Management.Automation.Language.Parser]::ParseFile("
                "$env:SCRIPT_TO_PARSE, [ref]$null, [ref]$err); "
                "if ($err) { $err | ForEach-Object { $_.Message }; exit 1 }; "
                "Write-Output 'PARSE_OK'"
            )
            parse = subprocess.run(
                [pwsh, "-NoProfile", "-Command", parse_cmd],
                env={**os.environ, "SCRIPT_TO_PARSE": str(ps1_path)},
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(parse.returncode, 0, parse.stderr + parse.stdout)
            self.assertIn("PARSE_OK", parse.stdout)

            with tempfile.TemporaryDirectory() as directory:
                broken = Path(directory) / "com espaco.ps1"
                broken.write_text("function Broken { if ($true) {\n", encoding="utf-8")
                bad_parse = subprocess.run(
                    [pwsh, "-NoProfile", "-Command", parse_cmd],
                    env={**os.environ, "SCRIPT_TO_PARSE": str(broken)},
                    capture_output=True, text=True, timeout=10,
                )
                self.assertNotEqual(bad_parse.returncode, 0)
                self.assertNotIn("PARSE_OK", bad_parse.stdout)

    def test_powershell_setup_is_utf8_with_a_single_bom(self):
        # Com o BOM, o Windows PowerShell 5.1 lê o arquivo como UTF-8 e chega à
        # recusa da versão. Sem ele, lê na página de código do sistema, e
        # caracteres como U+2014 e U+2713 viram aspas que quebram a sintaxe.
        raw = PS1_SCRIPT.read_bytes()
        self.assertTrue(raw.startswith(UTF8_BOM), raw[:3])
        text = raw[len(UTF8_BOM):].decode("utf-8")
        self.assertNotIn(chr(0xFEFF), text)

    def test_powershell_setup_refuses_old_powershell_before_anything_else(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        code = [
            line for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        # Um #Requires -Version 7 faria o 5.1 recusar com a mensagem dele, antes desta.
        self.assertNotRegex(text, r"(?im)^\s*#requires\b")
        function_start = code.index("function Assert-PowerShell7 {")
        function_end = code.index("}", function_start)
        # Entre o param() e a recusa, só o $ErrorActionPreference e a função:
        # nada antes dela toca o disco ou o $PROFILE.
        self.assertEqual(
            code[code.index("param()") + 1:function_start], ["$ErrorActionPreference = 'Stop'"]
        )
        self.assertEqual(code[function_end + 1], PS_VERSION_CALL)
        self.assertEqual(code.count(PS_VERSION_CALL), 1)
        function = "\n".join(code[function_start:function_end + 1])
        self.assertIn("param($Version, [string]$ScriptPath)", function)
        self.assertIn("if ($Version.Major -lt 7) {", function)
        # Sem caminho, o comando da recusa usa o caminho a partir da raiz do repositório.
        self.assertIn(
            "if ([string]::IsNullOrEmpty($ScriptPath)) { $ScriptPath = '"
            + PS_REFUSAL_FALLBACK_PATH + "' }",
            function,
        )
        self.assertIn(f"$escapedPath = {PS_ESCAPE}($ScriptPath)", function)
        refusal = PS_VERSION_REFUSAL.format(version="$Version", path="$escapedPath")
        self.assertIn('Write-Host "' + refusal + '" -ForegroundColor Red', function)
        self.assertIn("exit 1", function)

    def test_powershell_setup_ends_telling_to_open_a_new_pwsh(self):
        # O token entra pelo perfil do PowerShell 7. O script pode ter sido
        # chamado com pwsh -File de uma janela de outro shell, onde o . $PROFILE
        # carregaria outro perfil: a orientação começa pela janela nova do pwsh.
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        ending = (
            "Write-Host 'Para usar o token, abra um novo PowerShell 7 (pwsh).'\n"
            "Write-Host 'Se esta janela usa o mesmo perfil do pwsh, rode:'\n"
            'Write-Host "  . `$PROFILE"\n'
            "Write-Host ''\n"
            "Write-Host 'Depois valide, no pwsh:'\n"
            "Write-Host \"  if (`$env:SEVENPACE_API_TOKEN) { 'OK' }\"\n"
        )
        self.assertEqual(text.count(ending), 1)
        self.assertNotIn("Para ativar nesta sessão", text)
        self.assertNotIn("Ou abra um novo", text)
        # O guia dá a mesma orientação.
        guide = (SCRIPT.parents[1] / "processes/setup-7pace.md").read_text(encoding="utf-8")
        prose = " ".join(line.lstrip("> ").strip() for line in guide.splitlines())
        self.assertIn(
            "Para usar o token, abra um novo `pwsh`. Se a janela usa o mesmo perfil "
            "do `pwsh`, rode `. $PROFILE` nela.",
            prose,
        )
        self.assertNotIn("Recarregue com", prose)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_version_refusal_runs(self):
        function = self.ps1_block(
            PS1_SCRIPT.read_text(encoding="utf-8-sig"), "function Assert-PowerShell7 {"
        )
        typed_path = "C:\\Meus projetos\\$kit`x d''água\\scripts\\setup-7pace.ps1"
        # Marca o caso em que a recusa mostra o caminho do próprio arquivo de
        # teste, que muda de máquina para máquina.
        own_path = object()
        # Versão e caminho passados à função, e versão e caminho que a recusa
        # mostra (versão None: o script segue). A última versão é a do pwsh que
        # roda o teste, do tipo que o PowerShell 7 usa.
        cases = (
            ("[version]'5.1.22621.4391'", f"-ScriptPath '{typed_path}'", "5.1.22621.4391", typed_path),
            ("[version]'5.1.22621.4391'", "-ScriptPath $PSCommandPath", "5.1.22621.4391", own_path),
            ("[version]'6.2.7'", "-ScriptPath ''", "6.2.7", PS_REFUSAL_FALLBACK_PATH),
            ("[version]'5.1'", "", "5.1", PS_REFUSAL_FALLBACK_PATH),
            ("[version]'7.0.0'", "-ScriptPath $PSCommandPath", None, None),
            ("$PSVersionTable.PSVersion", "-ScriptPath $PSCommandPath", None, None),
        )
        with tempfile.TemporaryDirectory() as directory:
            for index, (version, path_argument, refused, shown_path) in enumerate(cases):
                with self.subTest(versao=version, caminho=path_argument):
                    checker = Path(directory) / f"versao-{index}.ps1"
                    checker.write_text(
                        "$ErrorActionPreference = 'Stop'\n" + function
                        + f"Assert-PowerShell7 -Version ({version}) {path_argument}\n"
                        + "Write-Output 'SEGUIU'\n",
                        encoding="utf-8-sig",
                    )
                    result = subprocess.run(
                        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", str(checker)],
                        capture_output=True, text=True, encoding="utf-8", timeout=60,
                    )
                    self.assertEqual(result.stderr, "")
                    if not refused:
                        self.assertEqual(result.returncode, 0, result.stdout)
                        self.assertEqual(result.stdout.strip(), "SEGUIU")
                        continue
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertNotIn("SEGUIU", result.stdout)
                    if shown_path is own_path:
                        # O caminho exato varia (pasta temporária, links da pasta):
                        # basta ser absoluto e terminar no nome do arquivo.
                        head, tail = PS_VERSION_REFUSAL.format(version=refused, path="\n").split("\n")
                        match = re.search(re.escape(head) + r"([^\n]+)" + re.escape(tail), result.stdout)
                        self.assertIsNotNone(match, result.stdout)
                        path = Path(match.group(1).replace("''", "'"))
                        self.assertTrue(path.is_absolute(), path)
                        self.assertEqual(path.name, checker.name)
                    else:
                        self.assertIn(
                            PS_VERSION_REFUSAL.format(version=refused, path=shown_path), result.stdout
                        )
            # Sem arquivo (o $PSCommandPath fica vazio, como num trecho colado no
            # terminal), a recusa mostra o caminho a partir da raiz do repositório.
            with self.subTest(versao="sem arquivo"):
                only_function = Path(directory) / "so-a-funcao.ps1"
                only_function.write_text(function, encoding="utf-8-sig")
                quoted = str(only_function).replace("'", "''")
                result = subprocess.run(
                    [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command",
                     f"$ErrorActionPreference = 'Stop'; . '{quoted}'; "
                     "Assert-PowerShell7 -Version ([version]'5.1') -ScriptPath $PSCommandPath; "
                     "Write-Output 'SEGUIU'"],
                    capture_output=True, text=True, encoding="utf-8", timeout=60,
                )
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn(
                    PS_VERSION_REFUSAL.format(version="5.1", path=PS_REFUSAL_FALLBACK_PATH),
                    result.stdout,
                )
                self.assertNotIn("SEGUIU", result.stdout)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_setup_lets_powershell_51_read_it_up_to_the_refusal(self):
        # O Windows PowerShell 5.1 lê o arquivo inteiro antes de rodar a
        # primeira linha: com sintaxe que só o 7 entende, ele falha na leitura
        # e nunca chega à recusa da versão. Só o 7 entende os tokens de
        # ternário, ??, ??=, ?., ?[], && e ||, o & de segundo plano, o bloco
        # clean e o escape `u{...} das aspas duplas, que o 5.1 lê como texto.
        # O PowerShell trata o #Requires, o using e o bloco param antes da
        # primeira linha: um #Requires -Version 7 faria o 5.1 recusar com a
        # mensagem dele, um using pode falhar na leitura, e um parâmetro pode
        # parar o script antes da recusa. Por isso: sem #Requires, sem using e
        # com o bloco param vazio.
        # Depois, confere que a recusa é a primeira coisa que roda depois do
        # $ErrorActionPreference.
        check = r"""
$ErrorActionPreference = 'Stop'
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:SCRIPT_TO_PARSE, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count -gt 0) { Write-Output 'ERRO_DE_SINTAXE'; exit 1 }
$onlyIn7 = @('QuestionMark', 'QuestionQuestion', 'QuestionQuestionEquals', 'QuestionDot', 'QuestionLBracket', 'AndAnd', 'OrOr')
foreach ($token in $tokens) {
    if ($onlyIn7 -contains [string]$token.Kind) { Write-Output "SO_DO_7 $($token.Kind) linha $($token.Extent.StartLineNumber)"; exit 1 }
    if (($token.Kind -eq 'StringExpandable' -or $token.Kind -eq 'HereStringExpandable') -and $token.Text.Contains('`u{')) { Write-Output "ESCAPE_U linha $($token.Extent.StartLineNumber)"; exit 1 }
}
$background = @($ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.PipelineAst] -and $node.Background }, $true))
if ($background.Count -ne 0) { Write-Output 'SEGUNDO_PLANO'; exit 1 }
$clean = @($ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.ScriptBlockAst] -and $null -ne $node.CleanBlock }, $true))
if ($clean.Count -ne 0) { Write-Output 'BLOCO_CLEAN'; exit 1 }
if ($null -ne $ast.ScriptRequirements) { Write-Output 'TEM_REQUIRES'; exit 1 }
if ($ast.UsingStatements.Count -ne 0) { Write-Output 'TEM_USING'; exit 1 }
if ($null -eq $ast.ParamBlock -or $ast.ParamBlock.Parameters.Count -ne 0) { Write-Output 'PARAM_NAO_VAZIO'; exit 1 }
$statements = @($ast.EndBlock.Statements)
if ($statements[0].Extent.Text -ne "`$ErrorActionPreference = 'Stop'") { Write-Output 'PRIMEIRO_NAO_E_O_STOP'; exit 1 }
if ($statements[1] -isnot [System.Management.Automation.Language.FunctionDefinitionAst] -or $statements[1].Name -ne 'Assert-PowerShell7') { Write-Output 'SEGUNDO_NAO_E_A_FUNCAO'; exit 1 }
if ($statements[2].Extent.Text -ne '<<CHAMADA>>') { Write-Output 'TERCEIRO_NAO_E_A_RECUSA'; exit 1 }
Write-Output 'LEITURA_DO_51_OK'
""".replace("<<CHAMADA>>", PS_VERSION_CALL)
        result = subprocess.run(
            [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command", check],
            env={**os.environ, "SCRIPT_TO_PARSE": str(PS1_SCRIPT)},
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("LEITURA_DO_51_OK", result.stdout)

    def test_powershell_setup_writes_a_new_file_and_renames_it_over_the_target(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        # Arquivo novo na mesma pasta do destino, criado só se o nome não existe.
        self.assertIn(
            "$tempFile = Join-Path ([System.IO.Path]::GetDirectoryName($secretFile))", text
        )
        self.assertIn("[System.IO.FileMode]::CreateNew", text)
        # Nada grava no destino no lugar: ele só recebe o nome do arquivo novo.
        code = "\n".join(
            line for line in text.splitlines() if not line.lstrip().startswith("#")
        )
        for absent in (
            "Set-Content -LiteralPath $secretFile",
            "Move-Item",
            "[System.IO.File]::Replace",
            "$existedBefore",
        ):
            self.assertNotIn(absent, code)

        # O script exige PowerShell 7: a troca usa o File.Move com overwrite
        # direto, sem procurar o método nem apagar o destino antes.
        for absent in (
            "GetMethod(",
            "$moveWithOverwrite",
            "[System.IO.File]::Delete(",
            "[System.IO.File]::Move($tempFile, $secretFile)",
        ):
            self.assertNotIn(absent, code)

        acl_pos = text.index("Set-Acl -LiteralPath $tempFile -AclObject $acl")
        write_pos = text.index("Set-Content -LiteralPath $tempFile -Value $secretContent")
        move_pos = text.index("[System.IO.File]::Move($tempFile, $secretFile, $true)")
        self.assertLess(acl_pos, write_pos)
        self.assertLess(write_pos, move_pos)

        # O try que grava e troca o nome tem só a gravação e a troca: não sai
        # com exit (quem sai é o catch), e o finally apaga o arquivo novo se a
        # troca não aconteceu.
        try_pos = text.rindex("\ntry {\n", 0, write_pos)
        catch_pos = text.index("\n} catch {\n", move_pos)
        finally_pos = text.index("\n} finally {\n", move_pos)
        self.assertEqual(
            text[try_pos:catch_pos],
            "\ntry {\n"
            "    Set-Content -LiteralPath $tempFile -Value $secretContent -Encoding UTF8"
            " -NoNewline:$false\n"
            "    [System.IO.File]::Move($tempFile, $secretFile, $true)",
        )
        finally_block = text[finally_pos:text.index("\n}\n", finally_pos + 1)]
        self.assertIn("Remove-Item -LiteralPath $tempFile -Force", finally_block)

    def assert_queries_inside_their_own_try(self, block):
        # Sem acesso ao caminho, o Test-Path falha com erro, e o 'Stop' do script
        # faz dele uma exceção. Cada consulta do bloco fica entre o try e o catch
        # de um try interno, um nível para dentro.
        code = "\n".join(
            line for line in block.splitlines() if not line.lstrip().startswith("#")
        )
        inner_try = code.index("\n    try {\n")
        inner_catch = code.index("\n    } catch {\n", inner_try)
        queries = [match.start() for match in re.finditer("Test-Path", code)]
        self.assertTrue(queries, block)
        for query in queries:
            self.assertTrue(inner_try < query < inner_catch, block)

    def test_powershell_rename_block_catches_the_failure_with_its_own_message(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        move_pos = text.index("[System.IO.File]::Move($tempFile, $secretFile, $true)\n")
        catch_pos = text.index("\n} catch {\n", move_pos)
        finally_pos = text.index("\n} finally {\n", move_pos)
        self.assertLess(catch_pos, finally_pos)
        catch_block = text[catch_pos:finally_pos]
        message_pos = catch_block.index('Write-Host "Falha ao gravar ${secretFile}. $state Motivo: $reason"')
        for state in (PS_STATE_KEPT, PS_STATE_FOLDER, PS_STATE_MISSING, PS_STATE_UNCHECKED):
            self.assertEqual(catch_block.count(f"$state = '{state}'"), 1, state)
        # Cada resposta da consulta leva ao seu estado. A pasta no destino tem
        # conselho próprio, porque o setup recusa uma pasta ali; a ausência só
        # vale quando as duas consultas responderam.
        for branch, state in (
            ("if (Test-Path -LiteralPath $secretFile -PathType Leaf) {\n            ",
             PS_STATE_KEPT),
            ("} elseif (Test-Path -LiteralPath $secretFile -PathType Container) {\n            ",
             PS_STATE_FOLDER),
            ("} else {\n            ", PS_STATE_MISSING),
            ("} catch {\n        ", PS_STATE_UNCHECKED),
        ):
            self.assertIn(f"{branch}$state = '{state}'", catch_block)
        self.assert_queries_inside_their_own_try(catch_block)
        # O motivo vem da falha original, guardado antes das consultas.
        self.assertEqual(catch_block.count("$reason = "), 1)
        self.assertLess(
            catch_block.index("$reason = $_.Exception.GetBaseException().Message"),
            catch_block.index("\n    try {\n"),
        )
        self.assertLess(message_pos, catch_block.index("\n    exit 1"))
        # A mensagem nunca leva o conteúdo do arquivo nem o token.
        for absent in ("$secretContent", "$tokenEscaped", "$token"):
            self.assertNotIn(absent, catch_block)

    def test_powershell_rename_block_warns_when_the_new_file_stays(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        move_pos = text.index("[System.IO.File]::Move($tempFile, $secretFile, $true)\n")
        finally_pos = text.index("\n} finally {\n", move_pos)
        finally_block = text[finally_pos:text.index("\n}\n", finally_pos + 1)]
        # O Remove-Item e a consulta ficam no mesmo try interno, nessa ordem: um
        # erro em qualquer dos dois leva ao aviso sem conferir. O Ignore não
        # deixa entrada no $Error quando o arquivo novo já saiu pela troca.
        self.assert_queries_inside_their_own_try(finally_block)
        self.assertIn(
            "\n    try {\n"
            "        Remove-Item -LiteralPath $tempFile -Force -ErrorAction Ignore\n"
            "        $tempLeft = Test-Path -LiteralPath $tempFile\n"
            "    } catch {\n"
            "        $tempLeft = $null\n"
            "    }\n",
            finally_block,
        )
        self.assertEqual(finally_block.count("Remove-Item -LiteralPath"), 1)
        query_pos = finally_block.index("$tempLeft = Test-Path -LiteralPath $tempFile")
        unchecked_pos = finally_block.index(
            'if ($null -eq $tempLeft) {\n        Write-Host "'
            + PS_UNCHECKED_WARNING.format("${tempFile}") + '"'
        )
        warning_pos = finally_block.index(
            '} elseif ($tempLeft) {\n        Write-Host "'
            f'O arquivo ${{tempFile}} {PS_LEFTOVER_WARNING}"'
        )
        self.assertLess(query_pos, unchecked_pos)
        self.assertLess(unchecked_pos, warning_pos)
        for absent in ("$secretContent", "$token"):
            self.assertNotIn(absent, finally_block)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_rename_block_parses_as_expected(self):
        check = r"""
$ErrorActionPreference = 'Stop'
$parseTokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:SCRIPT_TO_PARSE, [ref]$parseTokens, [ref]$parseErrors)
if ($parseErrors.Count -gt 0) { Write-Output 'ERRO_DE_SINTAXE'; exit 1 }
$tries = @($ast.FindAll({
    param($node)
    $node -is [System.Management.Automation.Language.TryStatementAst] -and
        $null -ne $node.Finally -and $node.Body.Extent.Text.Contains('Set-Content -LiteralPath $tempFile')
}, $true))
if ($tries.Count -ne 1) { Write-Output "TRY_FINALLY $($tries.Count)"; exit 1 }
$body = $tries[0].Body
$bodyText = $body.Extent.Text
foreach ($needed in @('Set-Content -LiteralPath $tempFile', '[System.IO.File]::Move($tempFile, $secretFile, $true)')) {
    if (-not $bodyText.Contains($needed)) { Write-Output "FALTA_NO_TRY $needed"; exit 1 }
}
if ($body.Statements.Count -ne 2) { Write-Output "TRY_COM_MAIS_QUE_GRAVAR_E_TROCAR $($body.Statements.Count)"; exit 1 }
$exits = @($body.FindAll({ param($node) $node -is [System.Management.Automation.Language.ExitStatementAst] }, $true))
if ($exits.Count -ne 0) { Write-Output 'EXIT_NO_TRY'; exit 1 }
$asserts = @($body.FindAll({ param($node) $node -is [System.Management.Automation.Language.CommandAst] -and $node.GetCommandName() -eq 'Assert-SafeSecretTarget' }, $true))
if ($asserts.Count -ne 0) { Write-Output 'ASSERT_NO_TRY'; exit 1 }
$removes = @($tries[0].Finally.FindAll({ param($node) $node -is [System.Management.Automation.Language.CommandAst] -and $node.GetCommandName() -eq 'Remove-Item' }, $true))
if ($removes.Count -ne 1 -or -not $removes[0].Extent.Text.Contains('$tempFile')) { Write-Output 'FINALLY_SEM_REMOVER'; exit 1 }
$writes = @($ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.CommandAst] -and $node.GetCommandName() -eq 'Set-Content' }, $true))
foreach ($write in $writes) {
    if ($write.Extent.Text.Contains('$secretFile')) { Write-Output 'GRAVA_NO_DESTINO'; exit 1 }
}
Write-Output 'TROCA_OK'
"""
        result = subprocess.run(
            [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command", check],
            env={**os.environ, "SCRIPT_TO_PARSE": str(PS1_SCRIPT)},
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("TROCA_OK", result.stdout)

    def ps1_block(self, text, first_line):
        # Da linha dada até a chave que fecha o bloco, na coluna zero.
        start = text.index(first_line)
        end = text.index("\n}\n", start) + len("\n}\n")
        return text[start:end]

    def ps1_ascii_checks(self, text):
        return [
            self.ps1_block(text, f"if ({variable} -cmatch '{PS_OUTSIDE_PRINTABLE_ASCII}') {{")
            for variable in ("$token", "$baseUrl")
        ]

    def test_powershell_setup_refuses_values_outside_printable_ascii(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        temp_pos = text.index("$tempFile = ")
        for check in self.ps1_ascii_checks(text):
            self.assertLess(text.index(check), temp_pos)
            self.assertIn("Nada foi gravado.", check)
            self.assertIn("exit 1", check)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_refusal_outside_printable_ascii_runs(self):
        checks = "".join(self.ps1_ascii_checks(PS1_SCRIPT.read_text(encoding="utf-8-sig")))
        checker_text = (
            "$ErrorActionPreference = 'Stop'\n"
            "$case = $env:SETUP_7PACE_CASES | ConvertFrom-Json\n"
            "$token = [string]$case.token\n"
            "$baseUrl = [string]$case.baseUrl\n"
            + checks
            + "Write-Output 'VALORES_ACEITOS'\n"
        )
        printable_ascii = "".join(chr(code) for code in range(0x20, 0x7F))
        cases = (
            ("tok" + chr(0x00D1) + "en", "https://exemplo.invalid", "Token recusado"),
            # U+212A vira "k" em minúscula: a checagem não depende de caixa.
            ("tok" + chr(0x212A), "https://exemplo.invalid", "Token recusado"),
            ("tok\ten", "https://exemplo.invalid", "Token recusado"),
            ("token-ascii", "https://exemplo.invalid/" + chr(0x00D1), "Base URL recusada"),
            (printable_ascii, "https://exemplo.invalid/a'b c~", None),
        )
        with tempfile.TemporaryDirectory() as directory:
            checker = Path(directory) / "conferir-ascii.ps1"
            checker.write_text(checker_text, encoding="utf-8-sig")
            for index, (token, base_url, refusal) in enumerate(cases):
                with self.subTest(caso=index):
                    result = subprocess.run(
                        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", str(checker)],
                        env={
                            **os.environ,
                            "SETUP_7PACE_CASES": json.dumps(
                                {"token": token, "baseUrl": base_url}, ensure_ascii=False
                            ),
                        },
                        capture_output=True, text=True, timeout=60,
                    )
                    if refusal:
                        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                        self.assertIn(refusal, result.stdout)
                        self.assertNotIn("VALORES_ACEITOS", result.stdout)
                    else:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertIn("VALORES_ACEITOS", result.stdout)

    def ps1_rename_block(self):
        # Do setup-7pace.ps1: a linha que dá nome ao arquivo novo, a que o cria
        # e o bloco try/catch/finally que grava e troca o nome.
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        lines = text.splitlines()
        temp_line = next(line for line in lines if line.startswith("$tempFile = "))
        create_line = next(
            line.strip() for line in lines if "[System.IO.FileMode]::CreateNew" in line
        )
        start = text.index("try {\n    Set-Content -LiteralPath $tempFile")
        finally_pos = text.index("\n} finally {\n", start)
        block = text[start:text.index("\n}\n", finally_pos + 1) + len("\n}\n")]
        return temp_line, create_line, block

    def run_ps1_file(self, checker, work):
        return subprocess.run(
            [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", str(checker)],
            env={
                **os.environ,
                "SETUP_7PACE_DIR": str(work),
                "SETUP_7PACE_CONTENT": "valor-de-teste",
            },
            capture_output=True, text=True, timeout=60,
        )

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_rename_block_runs_in_a_temporary_folder(self):
        temp_line, create_line, block = self.ps1_rename_block()
        prefix = (
            "$ErrorActionPreference = 'Stop'\n"
            "$secretFile = Join-Path $env:SETUP_7PACE_DIR '.7pace.ps1'\n"
            "$secretContent = $env:SETUP_7PACE_CONTENT\n"
            f"{temp_line}\n{create_line}\n"
            "$Error.Clear()\n"
        )
        # A gravação que dá certo segue adiante e não deixa erro no $Error.
        suffix = "Write-Output 'DEPOIS_DO_BLOCO'\nWrite-Output \"ERROS $($Error.Count)\"\n"
        cases = (("destino ausente", False), ("destino existente", True))
        with tempfile.TemporaryDirectory() as directory:
            for index, (name, existing) in enumerate(cases):
                with self.subTest(caso=name):
                    work = Path(directory) / f"caso-{index}"
                    work.mkdir()
                    target = work / ".7pace.ps1"
                    old_inode = None
                    if existing:
                        target.write_text("conteudo-antigo\n")
                        old_inode = target.stat().st_ino
                    checker = Path(directory) / f"troca-{index}.ps1"
                    checker.write_text(prefix + block + suffix, encoding="utf-8-sig")
                    result = subprocess.run(
                        [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", str(checker)],
                        env={
                            **os.environ,
                            "SETUP_7PACE_DIR": str(work),
                            "SETUP_7PACE_CONTENT": "conteudo-novo",
                        },
                        capture_output=True, text=True, timeout=60,
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn("DEPOIS_DO_BLOCO\nERROS 0\n", result.stdout)
                    self.assertNotIn(PS_LEFTOVER_WARNING, result.stdout + result.stderr)
                    self.assertNotIn("Sem como conferir", result.stdout + result.stderr)
                    self.assertEqual(sorted(path.name for path in work.iterdir()), [".7pace.ps1"])
                    self.assertEqual(
                        target.read_text(encoding="utf-8-sig").rstrip("\r\n"), "conteudo-novo"
                    )
                    if old_inode is not None:
                        self.assertNotEqual(target.stat().st_ino, old_inode)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_rename_failure_shows_its_own_message_and_removes_the_new_file(self):
        temp_line, create_line, block = self.ps1_rename_block()

        # Mostra na saída se a troca de nome chegou a rodar, sem mudar o que ela faz.
        move_call = "[System.IO.File]::Move($tempFile, $secretFile, $true)"
        self.assertEqual(block.count(move_call), 1, move_call)
        block = block.replace(move_call, "Write-Output 'TROCA_CHAMADA'; " + move_call)
        # A troca falha com o arquivo anterior no destino: a origem dela passa a
        # ser um nome que não existe.
        move_fails_block = block.replace(
            move_call, "[System.IO.File]::Move($tempFile + '.ausente', $secretFile, $true)"
        )
        prefix = (
            "$ErrorActionPreference = 'Stop'\n"
            "$secretFile = Join-Path $env:SETUP_7PACE_DIR '.7pace.ps1'\n"
            "$secretContent = $env:SETUP_7PACE_CONTENT\n"
            f"{temp_line}\n"
        )
        suffix = "Write-Output 'DEPOIS_DO_BLOCO'\n"
        # Nome, o que há no destino antes, linha que cria o arquivo novo, bloco,
        # se a troca de nome chega a rodar, estado que a mensagem informa, o que
        # há no destino depois e se o arquivo novo fica na pasta.
        cases = (
            ("pasta no destino", "pasta", create_line, block, True,
             PS_STATE_FOLDER, "pasta", False),
            ("gravação falha com destino existente", "arquivo", PS_FOLDER_AS_NEW_FILE, block,
             False, PS_STATE_KEPT, "arquivo", False),
            ("a troca falha com destino existente", "arquivo", create_line, move_fails_block,
             True, PS_STATE_KEPT, "arquivo", False),
            # Primeira instalação: o destino não existia, e a gravação falha.
            ("gravação falha sem destino antes", None, PS_FOLDER_AS_NEW_FILE, block,
             False, PS_STATE_MISSING, None, False),
            ("o arquivo novo não sai", "pasta", create_line, PS_REMOVE_ITEM_FAILS + block,
             True, PS_STATE_FOLDER, "pasta", True),
        )
        with tempfile.TemporaryDirectory() as directory:
            for index, case in enumerate(cases):
                (name, target_kind, new_file_line, case_block, move_reached, state,
                 target_after, new_file_stays) = case
                with self.subTest(caso=name):
                    work = Path(directory) / f"caso-{index}"
                    work.mkdir()
                    target = work / ".7pace.ps1"
                    if target_kind == "pasta":
                        target.mkdir()
                    elif target_kind == "arquivo":
                        target.write_text("conteudo-antigo\n")
                    checker = Path(directory) / f"falha-{index}.ps1"
                    checker.write_text(
                        prefix + new_file_line + "\n" + case_block + suffix, encoding="utf-8-sig"
                    )
                    result = self.run_ps1_file(checker, work)
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 1, output)
                    self.assertIn(f"Falha ao gravar {target}. {state} Motivo: ", result.stdout)
                    # Nenhuma consulta falhou: nada de aviso sem conferir.
                    self.assertNotIn("Sem como conferir", output)
                    self.assertNotIn("DEPOIS_DO_BLOCO", result.stdout)
                    self.assertEqual("TROCA_CHAMADA" in result.stdout, move_reached, result.stdout)
                    for raw_error in ("Exception calling", "Line |", "At line"):
                        self.assertNotIn(raw_error, output)
                    self.assertNotIn("valor-de-teste", output)
                    remaining = sorted(path.name for path in work.iterdir())
                    if new_file_stays:
                        # O arquivo novo ficou, e o aviso diz o caminho exato dele.
                        self.assertEqual(result.stderr, "")
                        leftovers = [n for n in remaining if n.startswith(".7pace.ps1.")]
                        self.assertEqual(len(leftovers), 1, remaining)
                        self.assertTrue((work / leftovers[0]).is_file())
                        self.assertIn(
                            f"O arquivo {work / leftovers[0]} {PS_LEFTOVER_WARNING}", result.stdout
                        )
                        remaining.remove(leftovers[0])
                    else:
                        # O finally roda depois do exit 1 do catch: não sobra
                        # arquivo novo, e o aviso de arquivo que ficou não aparece.
                        self.assertNotIn(PS_LEFTOVER_WARNING, output)
                    if target_after is None:
                        self.assertEqual(remaining, [])
                    else:
                        self.assertEqual(remaining, [".7pace.ps1"])
                    if target_after == "pasta":
                        self.assertEqual(list(target.iterdir()), [])
                    elif target_after == "arquivo":
                        self.assertEqual(target.read_text(), "conteudo-antigo\n")

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_rename_block_keeps_its_message_when_the_check_or_cleanup_fails(self):
        temp_line, create_line, block = self.ps1_rename_block()
        prefix = (
            "$ErrorActionPreference = 'Stop'\n"
            "$secretFile = Join-Path $env:SETUP_7PACE_DIR '.7pace.ps1'\n"
            "$secretContent = $env:SETUP_7PACE_CONTENT\n"
            f"{temp_line}\n"
        )
        suffix = "Write-Output 'DEPOIS_DO_BLOCO'\n"
        warning_head, warning_tail = PS_UNCHECKED_WARNING.split("{}")
        warning_pattern = re.escape(warning_head) + "(.+?)" + re.escape(warning_tail)
        # Nome, o que há no destino antes, linha que cria o arquivo novo, se o
        # Remove-Item é o falso, caminhos em que o Test-Path falha, código de
        # saída, estado que a mensagem informa (None quando a gravação dá certo),
        # se o arquivo novo fica na pasta e o que há no destino depois.
        cases = (
            ("consulta do destino falha no catch", "arquivo", PS_FOLDER_AS_NEW_FILE, False,
             ("$secretFile",), 1, PS_STATE_UNCHECKED, False, "conteudo-antigo"),
            ("consulta do arquivo novo falha no finally", "pasta", create_line, True,
             ("$tempFile",), 1, PS_STATE_FOLDER, True, "pasta"),
            ("as duas consultas falham", "arquivo", PS_FOLDER_AS_NEW_FILE, False,
             ("$secretFile", "$tempFile"), 1, PS_STATE_UNCHECKED, False, "conteudo-antigo"),
            ("consulta do arquivo novo falha depois da troca", "arquivo", create_line, False,
             ("$tempFile",), 0, None, False, "valor-de-teste"),
            # O Remove-Item de verdade recusa a pasta com um arquivo dentro.
            ("o Remove-Item falha com erro que interrompe", "arquivo",
             PS_FULL_FOLDER_AS_NEW_FILE, False, (), 1, PS_STATE_KEPT, True, "conteudo-antigo"),
        )
        with tempfile.TemporaryDirectory() as directory:
            for index, case in enumerate(cases):
                (name, target_kind, new_file_line, remove_fails, denied, exit_code, state,
                 new_file_stays, target_after) = case
                with self.subTest(caso=name):
                    work = Path(directory) / f"caso-{index}"
                    work.mkdir()
                    target = work / ".7pace.ps1"
                    if target_kind == "pasta":
                        target.mkdir()
                    else:
                        target.write_text("conteudo-antigo\n")
                    checker = Path(directory) / f"consulta-{index}.ps1"
                    checker.write_text(
                        prefix + new_file_line + "\n" + PS_TEST_PATH_DENIES
                        + f"$denied = @({', '.join(denied)})\n"
                        + (PS_REMOVE_ITEM_FAILS if remove_fails else "")
                        + block + suffix,
                        encoding="utf-8-sig",
                    )
                    result = self.run_ps1_file(checker, work)
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, exit_code, output)
                    self.assertEqual(result.stderr, "")
                    if state is None:
                        # Um erro no finally não troca a saída da gravação que deu certo.
                        self.assertNotIn("Falha ao gravar", output)
                        self.assertIn("DEPOIS_DO_BLOCO", result.stdout)
                    else:
                        message = f"Falha ao gravar {target}. {state} Motivo: "
                        self.assertIn(message, result.stdout)
                        reason = result.stdout.split(message, 1)[1].splitlines()[0]
                        self.assertTrue(reason.strip(), result.stdout)
                        self.assertNotIn("DEPOIS_DO_BLOCO", result.stdout)
                    # O motivo é o da falha original, e o erro da consulta não aparece.
                    for raw_error in ("Exception calling", "Line |", "At line",
                                      PS_TEST_PATH_DENIED_MARK):
                        self.assertNotIn(raw_error, output)
                    self.assertNotIn("valor-de-teste", output)
                    self.assertNotIn(PS_LEFTOVER_WARNING, output)
                    warnings = re.findall(warning_pattern, result.stdout)
                    if new_file_stays or "$tempFile" in denied:
                        # Sem conferir que o arquivo novo saiu, o aviso diz o caminho dele.
                        self.assertEqual(len(warnings), 1, result.stdout)
                        self.assertRegex(
                            warnings[0],
                            "^" + re.escape(str(work / ".7pace.ps1.")) + r"[a-z0-9]{8}\.[a-z0-9]{3}$",
                        )
                    else:
                        self.assertEqual(warnings, [])
                    remaining = sorted(path.name for path in work.iterdir())
                    if new_file_stays:
                        leftovers = [n for n in remaining if n.startswith(".7pace.ps1.")]
                        self.assertEqual(len(leftovers), 1, remaining)
                        self.assertEqual(warnings, [str(work / leftovers[0])])
                        remaining.remove(leftovers[0])
                    self.assertEqual(remaining, [".7pace.ps1"])
                    if target_after == "pasta":
                        self.assertEqual(list(target.iterdir()), [])
                    else:
                        self.assertEqual(
                            target.read_text(encoding="utf-8-sig").rstrip("\r\n"), target_after
                        )

    def ps1_content_block(self, text):
        # Do escape do token até o fim do here-string que monta o arquivo.
        start = text.index("$tokenEscaped = ")
        end = text.index('\n"@', start) + len('\n"@')
        return text[start:end]

    def test_powershell_setup_uses_the_language_escape_for_both_values(self):
        text = PS1_SCRIPT.read_text(encoding="utf-8-sig")
        lines = text.splitlines()
        escape_lines = [line for line in self.ps1_content_block(text).splitlines() if PS_ESCAPE in line]
        self.assertEqual(
            escape_lines,
            [f"$tokenEscaped = {PS_ESCAPE}($token)", f"$baseUrlEscaped = {PS_ESCAPE}($baseUrl)"],
        )
        self.assertEqual([line for line in lines if "-replace \"'\"" in line], [])

        block = self.ps1_content_block(text)
        self.assertIn("`$env:SEVENPACE_API_TOKEN = '$tokenEscaped'", block)
        self.assertIn("`$env:SEVENPACE_BASE_URL = '$baseUrlEscaped'", block)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh não está instalado")
    def test_powershell_secret_content_keeps_each_single_quote_form_inside_its_literal(self):
        block = self.ps1_content_block(PS1_SCRIPT.read_text(encoding="utf-8-sig"))
        cases = [
            {
                "token": f"a{quote}b",
                "baseUrl": f"https://exemplo.invalid/a{quote}b{quote}{quote}c",
            }
            for quote in PS_SINGLE_QUOTES
        ]
        cases.append({
            "token": "".join(PS_SINGLE_QUOTES),
            "baseUrl": "".join(reversed(PS_SINGLE_QUOTES)),
        })
        with tempfile.TemporaryDirectory() as directory:
            checker = Path(directory) / "conferir-conteudo.ps1"
            checker.write_text(
                PS_CONTENT_CHECK.replace("<<BLOCO_DO_SCRIPT>>", block),
                encoding="utf-8-sig",
            )
            result = subprocess.run(
                [shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-File", str(checker)],
                env={**os.environ, "SETUP_7PACE_CASES": json.dumps(cases, ensure_ascii=False)},
                capture_output=True, text=True, timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"CONTEUDO_OK {len(cases)}", result.stdout)


if __name__ == "__main__":
    unittest.main()
