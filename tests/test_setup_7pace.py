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


if __name__ == "__main__":
    unittest.main()
