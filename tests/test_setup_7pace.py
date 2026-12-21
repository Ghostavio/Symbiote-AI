import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/setup-7pace.sh"
# Ferramentas externas que o setup usa. O PATH do teste só tem estas e os
# falsos de uname e security: o security de verdade nunca é alcançado.
TOOLS = ("cat", "chmod", "grep", "basename")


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

    def test_file_mode_tightens_existing_permissions_before_writing_and_rejects_cr_in_token(self):
        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            secret_file = home / ".7pace"
            secret_file.write_text("antigo\n")
            secret_file.chmod(0o644)

            order_log = root / "order.log"
            real_chmod = shutil.which("chmod")
            real_cat = shutil.which("cat")
            (tools / "chmod").unlink()
            (tools / "chmod").write_text(
                f'#!/bin/sh\necho "chmod $*" >> "{order_log}"\nexec "{real_chmod}" "$@"\n'
            )
            (tools / "chmod").chmod(0o755)
            (tools / "cat").unlink()
            (tools / "cat").write_text(
                f'#!/bin/sh\necho "cat" >> "{order_log}"\nexec "{real_cat}" "$@"\n'
            )
            (tools / "cat").chmod(0o755)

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

        with tempfile.TemporaryDirectory() as directory:
            root, home, tools = self.make_sandbox(directory, "Linux")
            result = self.run_setup(root, home, tools, "https://exemplo.invalid\ntoken\rcom-cr\n")
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("quebra de linha", result.stderr)
            self.assertFalse((home / ".7pace").exists())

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
        text = ps1_path.read_text(encoding="utf-8")
        self.assertIn("Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue", text)
        self.assertIn("ReparsePoint", text)
        self.assertIn("PSIsContainer", text)
        self.assertIn("Get-Acl -LiteralPath $secretFile", text)
        self.assertIn("SetAccessRuleProtection($true, $false)", text)
        self.assertIn("RemoveAccessRule", text)
        self.assertIn("$token -match '[\\r\\n]'", text)

        acl_pos = text.index("Set-Acl -LiteralPath $secretFile -AclObject $acl")
        secret_write_pos = text.index(
            "Set-Content -LiteralPath $secretFile -Value $secretContent"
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


if __name__ == "__main__":
    unittest.main()
