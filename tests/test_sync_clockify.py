import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / ".claude/integrations/timetracking/sync-clockify.sh"
)
INTERVAL_HELPER = Path(__file__).resolve().parents[1] / "scripts/time-entry-interval.py"


class ClockifySyncTests(unittest.TestCase):
    def run_sync(
        self, status, body, *flags,
        start="2026-01-14T14:00:00Z", end="2026-01-14T15:00:00Z",
        dotenv=None, env_overrides=None,
    ):
        """Roda o script com um curl falso.

        O curl falso grava os argumentos e a entrada padrão que recebeu em
        result.curl_args e result.curl_stdin (None quando o curl não roda).
        """
        with tempfile.TemporaryDirectory() as directory:
            sandbox = Path(directory)
            script_dir = sandbox / ".claude/integrations/timetracking"
            script_dir.mkdir(parents=True)
            script = shutil.copyfile(SCRIPT, script_dir / SCRIPT.name)
            if dotenv is not None:
                (script_dir / ".env").write_text(dotenv)
            helper_dir = sandbox / "scripts"
            helper_dir.mkdir()
            shutil.copyfile(INTERVAL_HELPER, helper_dir / INTERVAL_HELPER.name)
            args_file = sandbox / "curl-args.txt"
            stdin_file = sandbox / "curl-stdin.txt"
            curl = sandbox / "curl"
            curl.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$@" > "$MOCK_ARGS"\n'
                'cat > "$MOCK_STDIN"\n'
                'printf "%s\\n%s\\n" "$MOCK_BODY" "$MOCK_STATUS"\n'
            )
            curl.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{sandbox}{os.pathsep}{os.environ['PATH']}",
                "CLOCKIFY_API_TOKEN": "synthetic",
                "CLOCKIFY_WORKSPACE_ID": "synthetic",
                "CLOCKIFY_PROJECT_ID": "",
                "MOCK_STATUS": str(status),
                "MOCK_BODY": body,
                "MOCK_ARGS": str(args_file),
                "MOCK_STDIN": str(stdin_file),
            }
            for name, value in (env_overrides or {}).items():
                if value is None:
                    env.pop(name, None)
                else:
                    env[name] = value
            result = subprocess.run(
                [
                    "bash", script,
                    "--description", "Synthetic example",
                    "--start", start,
                    "--end", end,
                    *flags,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10,
            )
            result.curl_args = args_file.read_text() if args_file.exists() else None
            result.curl_stdin = stdin_file.read_text() if stdin_file.exists() else None
            return result

    def test_created_entry_returns_success(self):
        result = self.run_sync(201, '{"id":"synthetic-entry"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("synthetic-entry", result.stdout)

    def test_http_error_returns_failure(self):
        result = self.run_sync(500, '{"message":"synthetic failure"}')
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("ERRO 500", result.stderr)

    def test_dry_run_returns_success_even_when_mock_provider_would_fail(self):
        result = self.run_sync(500, '{"message":"synthetic failure"}', "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("DRY RUN", result.stdout)
        self.assertNotIn("ERRO 500", result.stderr)

    def test_dry_run_normalizes_z_and_explicit_offsets_to_utc(self):
        result = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            start="2026-01-14T14:00:00-03:00", end="2026-01-14T15:00:00-03:00",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"start": "2026-01-14T17:00:00Z"', result.stdout)
        self.assertIn('"end": "2026-01-14T18:00:00Z"', result.stdout)

    def test_invalid_or_reversed_interval_fails_before_curl(self):
        for start, end in (
            ("2026-01-14T14:00:00", "2026-01-14T15:00:00Z"),
            ("2026-01-14T15:00:00Z", "2026-01-14T14:00:00Z"),
        ):
            with self.subTest(start=start, end=end):
                result = self.run_sync(
                    201, '{"id":"should-not-be-returned"}',
                    start=start, end=end,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("should-not-be-returned", result.stdout)

    def test_token_header_goes_through_stdin_not_argv(self):
        token = "token-sintetico-de-teste"
        result = self.run_sync(
            201, '{"id":"synthetic-entry"}',
            env_overrides={"CLOCKIFY_API_TOKEN": token},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(token, result.curl_args)
        self.assertIn("@-", result.curl_args.splitlines())
        self.assertEqual(result.curl_stdin, f"X-Api-Key: {token}\n")
        self.assertNotIn(token, result.stdout + result.stderr)

    def test_token_with_line_break_is_rejected_before_curl(self):
        for token in (
            "token-sintetico\nInjetado: sim",
            "token-sintetico\rInjetado: sim",
            "token-sintetico\r",
        ):
            with self.subTest(token=token):
                result = self.run_sync(
                    201, '{"id":"synthetic-entry"}',
                    env_overrides={"CLOCKIFY_API_TOKEN": token},
                )
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIsNone(result.curl_args)
                self.assertIn("quebra de linha", result.stderr)
                self.assertNotIn("token-sintetico", result.stdout + result.stderr)
                self.assertNotIn("Injetado", result.stdout + result.stderr)

    def test_exported_values_win_over_dotenv(self):
        result = self.run_sync(
            201, '{"id":"synthetic-entry"}',
            dotenv=(
                "CLOCKIFY_API_TOKEN=token-do-dotenv\n"
                "CLOCKIFY_WORKSPACE_ID=workspace-do-dotenv\n"
                "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n"
            ),
            env_overrides={
                "CLOCKIFY_API_TOKEN": "token-do-shell",
                "CLOCKIFY_WORKSPACE_ID": "workspace-do-shell",
                "CLOCKIFY_PROJECT_ID": "projeto-do-shell",
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.curl_stdin, "X-Api-Key: token-do-shell\n")
        self.assertIn("/workspaces/workspace-do-shell/", result.curl_args)
        self.assertIn('"projectId": "projeto-do-shell"', result.curl_args)
        self.assertNotIn("dotenv", result.curl_args + result.curl_stdin)

    def test_dry_run_does_not_run_dotenv(self):
        result = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            dotenv="echo DOTENV-EXECUTADO >&2\nexit 98\n",
            env_overrides={"CLOCKIFY_PROJECT_ID": None},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("DOTENV-EXECUTADO", result.stderr)
        self.assertIn("DRY RUN", result.stdout)
        self.assertNotIn("projectId", result.stdout)
        self.assertIsNone(result.curl_args)

    def test_dry_run_shows_exported_project_id(self):
        result = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            dotenv="CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
            env_overrides={"CLOCKIFY_PROJECT_ID": "projeto-do-shell"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"projectId": "projeto-do-shell"', result.stdout)
        self.assertNotIn("projeto-do-dotenv", result.stdout)

    def test_dry_run_shows_the_project_id_the_live_run_would_send(self):
        for project_line in (
            "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
            "CLOCKIFY_PROJECT_ID='projeto-do-dotenv'\n",
            'CLOCKIFY_PROJECT_ID="projeto-do-dotenv"\n',
            "export CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
            "CLOCKIFY_PROJECT_ID=projeto-do-dotenv  # comentario\n",
            "CLOCKIFY_PROJECT_ID=antigo\nCLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
            "# CLOCKIFY_PROJECT_ID=comentado\n",
            "CLOCKIFY_PROJECT_ID=\n",
        ):
            with self.subTest(project_line=project_line):
                dotenv = (
                    "echo DOTENV-EXECUTADO >&2\n"
                    "CLOCKIFY_API_TOKEN=token-do-dotenv\n"
                    + project_line
                )
                preview = self.run_sync(
                    500, '{"message":"synthetic failure"}', "--dry-run",
                    dotenv=dotenv,
                )
                live = self.run_sync(201, '{"id":"synthetic-entry"}', dotenv=dotenv)
                self.assertEqual(preview.returncode, 0, preview.stderr)
                self.assertEqual(live.returncode, 0, live.stderr)
                self.assertNotIn("DOTENV-EXECUTADO", preview.stderr)
                self.assertNotIn("token-do-dotenv", preview.stdout + preview.stderr)
                self.assertNotIn("não foi conferido", preview.stdout)
                self.assertIsNone(preview.curl_args)
                preview_body, _ = json.JSONDecoder().raw_decode(
                    preview.stdout[preview.stdout.index("{"):]
                )
                live_args = live.curl_args.splitlines()
                live_body = json.loads(live_args[live_args.index("-d") + 1])
                self.assertEqual(
                    preview_body.get("projectId"), live_body.get("projectId")
                )

    def test_dry_run_warns_when_it_cannot_read_the_dotenv_project_id(self):
        for project_line in (
            'CLOCKIFY_PROJECT_ID="$(echo DOTENV-EXECUTADO >&2; echo projeto)"\n',
            "CLOCKIFY_PROJECT_ID=$OUTRA_VARIAVEL\n",
            "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\r\n",
        ):
            with self.subTest(project_line=project_line):
                result = self.run_sync(
                    500, '{"message":"synthetic failure"}', "--dry-run",
                    dotenv="CLOCKIFY_API_TOKEN=token-do-dotenv\n" + project_line,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("DOTENV-EXECUTADO", result.stderr)
                self.assertNotIn("token-do-dotenv", result.stdout + result.stderr)
                self.assertNotIn("projectId", result.stdout)
                self.assertIn("não foi conferido", result.stdout)
                self.assertIn("exporte CLOCKIFY_PROJECT_ID", result.stdout)

    def test_dotenv_is_not_run_when_all_values_are_exported(self):
        result = self.run_sync(
            201, '{"id":"synthetic-entry"}',
            dotenv="echo DOTENV-EXECUTADO >&2\nexit 98\n",
            env_overrides={
                "CLOCKIFY_API_TOKEN": "token-do-shell",
                "CLOCKIFY_WORKSPACE_ID": "workspace-do-shell",
                "CLOCKIFY_PROJECT_ID": "projeto-do-shell",
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("DOTENV-EXECUTADO", result.stderr)
        self.assertEqual(result.curl_stdin, "X-Api-Key: token-do-shell\n")

    def test_dotenv_fills_values_missing_from_the_shell(self):
        result = self.run_sync(
            201, '{"id":"synthetic-entry"}',
            dotenv=(
                "CLOCKIFY_API_TOKEN=token-do-dotenv\n"
                "CLOCKIFY_WORKSPACE_ID=workspace-do-dotenv\n"
                "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n"
            ),
            env_overrides={
                "CLOCKIFY_API_TOKEN": "token-do-shell",
                "CLOCKIFY_WORKSPACE_ID": None,
                "CLOCKIFY_PROJECT_ID": None,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.curl_stdin, "X-Api-Key: token-do-shell\n")
        self.assertIn("/workspaces/workspace-do-dotenv/", result.curl_args)
        self.assertIn('"projectId": "projeto-do-dotenv"', result.curl_args)
