import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sync-7pace.sh"
INTERVAL_HELPER = Path(__file__).resolve().parents[1] / "scripts/time-entry-interval.py"

# Valores fictícios para personalizar uma cópia do script como o passo 4
# do processo integrar manda: trocar os marcadores também nos scripts.
# O rótulo tem 64 caracteres, um a mais que o máximo de um rótulo de DNS:
# se o curl de verdade rodasse por engano, o nome não resolveria.
ORG_FICTICIA = "org-ficticia-" + "x" * 51
URL_PERSONALIZADA = f"https://{ORG_FICTICIA}.timehub.7pace.com"
ID_ATIVIDADE_FICTICIO = "00000000-0000-4000-8000-000000000001"
MARCADOR_DO_KIT = re.compile(r"<[A-Z0-9_]+>")


def personalizar(texto):
    """Troca os marcadores do kit que aparecem nos scripts de registro de horas."""
    texto = texto.replace("<SEVENPACE_ORG>", ORG_FICTICIA)
    return re.sub(r"<7PACE_ACTIVITY_ID_[A-Z_]+>", ID_ATIVIDADE_FICTICIO, texto)


def copy_script(scripts, development_id=None):
    """Permite configurar um único tipo, como num projeto com mapeamento parcial."""
    text = SCRIPT.read_text(encoding="utf-8")
    if development_id is not None:
        text = text.replace("<7PACE_ACTIVITY_ID_DESENVOLVIMENTO>", development_id)
    script = scripts / SCRIPT.name
    script.write_text(text, encoding="utf-8")
    shutil.copyfile(INTERVAL_HELPER, scripts / INTERVAL_HELPER.name)
    return script


class SevenPaceSyncTests(unittest.TestCase):
    def run_sync(self, *flags, legacy_env=None, extra_env=None, development_id=None,
                 start="2026-01-14T14:00:00Z", end="2026-01-14T15:00:00Z"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            script = copy_script(scripts, development_id)
            curl = scripts / "curl"
            curl.write_text('#!/bin/sh\nprintf "%s\\n" "curl chamado" >&2\nexit 99\n')
            curl.chmod(0o755)
            if legacy_env is not None:
                env_file = root / ".claude/integrations/timetracking/.env"
                env_file.parent.mkdir(parents=True)
                env_file.write_text(legacy_env)
            env = {"PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}"}
            env.update(extra_env or {})
            return subprocess.run(
                [
                    "/bin/bash", script,
                    "--description", "Exemplo de simulação",
                    "--start", start,
                    "--end", end,
                    "--work-item-id", "42",
                    *flags,
                ],
                env=env, capture_output=True, text=True, timeout=10,
            )

    def test_dry_run_ignores_legacy_credentials_and_never_calls_curl(self):
        result = self.run_sync(
            "--dry-run", "--activity-type", "Reunião", legacy_env="exit 98\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("curl chamado", result.stderr)
        payload, _ = json.JSONDecoder().raw_decode(
            result.stdout[result.stdout.index("{"):]
        )
        self.assertEqual(payload["workItemId"], 42)
        self.assertEqual(payload["length"], 3600)
        self.assertEqual(payload["activityTypeId"], "<7PACE_ACTIVITY_ID_REUNIAO>")

    def test_dry_run_normalizes_offset_to_utc_and_omits_timezone_field(self):
        result = self.run_sync(
            "--dry-run",
            start="2026-01-14T14:00:00-03:00",
            end="2026-01-14T15:30:00-03:00",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload, _ = json.JSONDecoder().raw_decode(result.stdout[result.stdout.index("{"):])
        self.assertEqual(payload["timeStamp"], "2026-01-14T17:00:00Z")
        self.assertEqual(payload["length"], 5400)
        self.assertNotIn("timeZone", payload)

    def test_live_run_requires_token(self):
        result = self.run_sync()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("SEVENPACE_API_TOKEN não configurado", result.stderr)
        self.assertNotIn("curl chamado", result.stderr)

    def test_live_run_rejects_token_with_line_break_before_curl(self):
        for token in (
            "token-sintetico\nInjetado: sim",
            "token-sintetico\rInjetado: sim",
            "token-sintetico\r",
        ):
            with self.subTest(token=token):
                result = self.run_sync(extra_env={
                    "SEVENPACE_API_TOKEN": token,
                    "SEVENPACE_BASE_URL": "https://synthetic.invalid",
                })
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertNotIn("curl chamado", result.stderr)
                self.assertIn("quebra de linha", result.stderr)
                self.assertNotIn("token-sintetico", result.stdout + result.stderr)
                self.assertNotIn("Injetado", result.stdout + result.stderr)

    def test_live_run_rejects_unconfigured_selected_activity_before_curl(self):
        env = {
            "SEVENPACE_API_TOKEN": "token-sintetico",
            "SEVENPACE_BASE_URL": "https://synthetic.invalid",
        }
        for development_id, activity in (
            (None, "Desenvolvimento"),
            ("", "Desenvolvimento"),
            (" ", "Desenvolvimento"),
            ("id parcial", "Desenvolvimento"),
            (ID_ATIVIDADE_FICTICIO, "Reunião"),
        ):
            with self.subTest(development_id=development_id, activity=activity):
                result = self.run_sync(
                    "--activity-type", activity, extra_env=env, development_id=development_id,
                )
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("ID de atividade", result.stderr)
                self.assertNotIn("curl chamado", result.stderr)
                self.assertNotIn(env["SEVENPACE_API_TOKEN"], result.stdout + result.stderr)

    def test_live_run_sends_token_header_through_stdin_not_argv(self):
        token = "token-sintetico-de-teste"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            script = copy_script(scripts, ID_ATIVIDADE_FICTICIO)
            args_file = root / "curl-args.txt"
            stdin_file = root / "curl-stdin.txt"
            curl = scripts / "curl"
            curl.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$@" > "$MOCK_ARGS"\n'
                'cat > "$MOCK_STDIN"\n'
                'printf "%s\\n%s\\n" \'{"data":{"id":"entrada-sintetica"}}\' 201\n'
            )
            curl.chmod(0o755)
            env = {
                "PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}",
                "SEVENPACE_API_TOKEN": token,
                "SEVENPACE_BASE_URL": "https://synthetic.invalid",
                "MOCK_ARGS": str(args_file),
                "MOCK_STDIN": str(stdin_file),
            }
            result = subprocess.run(
                [
                    "/bin/bash", script,
                    "--description", "Exemplo real simulado",
                    "--start", "2026-01-14T14:00:00Z",
                    "--end", "2026-01-14T15:00:00Z",
                    "--work-item-id", "42",
                ],
                env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=10,
            )
            curl_args = args_file.read_text()
            curl_stdin = stdin_file.read_text()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("entrada-sintetica", result.stdout)
        self.assertNotIn(token, curl_args)
        curl_argv = curl_args.splitlines()
        self.assertEqual(curl_argv[0], "-q")
        self.assertIn("@-", curl_argv)
        self.assertIn("--proto", curl_argv)
        self.assertEqual(curl_argv[curl_argv.index("--proto") + 1], "=https")
        self.assertIn("--tlsv1.2", curl_argv)
        self.assertIn("-g", curl_argv)
        self.assertEqual(curl_argv[-2], "--")
        self.assertEqual(
            curl_argv[-1],
            "https://synthetic.invalid/api/rest/workLogs?api-version=3.2",
        )
        self.assertEqual(curl_stdin, f"Authorization: Bearer {token}\n")
        self.assertNotIn(token, result.stdout + result.stderr)

    def test_live_run_rejects_missing_or_placeholder_base_url_before_curl(self):
        token = "token-sintetico-secreto"
        for url in (
            None,
            "",
            "https://<SEVENPACE_ORG>.timehub.7pace.com",
            "https://synthetic.invalid/<caminho",
            "https://synthetic.invalid/caminho>",
        ):
            with self.subTest(url=url):
                extra = {"SEVENPACE_API_TOKEN": token}
                if url is not None:
                    extra["SEVENPACE_BASE_URL"] = url
                result = self.run_sync(extra_env=extra)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertNotIn("curl chamado", result.stderr)
                self.assertIn("SEVENPACE_BASE_URL não configurada", result.stderr)
                self.assertNotIn(token, result.stdout + result.stderr)

    def test_live_run_rejects_invalid_or_insecure_base_url_before_curl(self):
        token = "token-sintetico-secreto"
        bad_urls = (
            "http://synthetic.invalid",
            "https://user@evil.invalid",
            "https://synthetic.invalid?x=1",
            "https://synthetic.invalid#frag",
            "https://synthetic.invalid/a/../b",
            "https://synthetic.invalid/base//",
            "https://synthetic.invalid//",
            "https://synthetic.invalid/base/foo//bar",
            "https://synthetic.invalid[1-2]",
            "https://synthetic.invalid\nX",
            "https://.invalid",
            "https://synthetic..invalid",
        )
        for url in bad_urls:
            with self.subTest(url=url):
                result = self.run_sync(extra_env={
                    "SEVENPACE_API_TOKEN": token,
                    "SEVENPACE_BASE_URL": url,
                })
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertNotIn("curl chamado", result.stderr)
                self.assertIn("SEVENPACE_BASE_URL inválida", result.stderr)
                self.assertNotIn(token, result.stdout + result.stderr)

    def test_live_run_strips_trailing_slash_from_valid_base_url(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            script = copy_script(scripts, ID_ATIVIDADE_FICTICIO)
            args_file = root / "curl-args.txt"
            curl = scripts / "curl"
            curl.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$@" > "$MOCK_ARGS"\n'
                'cat >/dev/null\n'
                'printf "%s\\n%s\\n" \'{"data":{"id":"entrada-sintetica"}}\' 201\n'
            )
            curl.chmod(0o755)
            env = {
                "PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}",
                "SEVENPACE_API_TOKEN": "token-sintetico",
                "SEVENPACE_BASE_URL": "https://synthetic.invalid:8443/sub/",
                "MOCK_ARGS": str(args_file),
            }
            result = subprocess.run(
                [
                    "/bin/bash", script,
                    "--description", "Exemplo",
                    "--start", "2026-01-14T14:00:00Z",
                    "--end", "2026-01-14T15:00:00Z",
                    "--work-item-id", "42",
                ],
                env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                args_file.read_text().splitlines()[-1],
                "https://synthetic.invalid:8443/sub/api/rest/workLogs?api-version=3.2",
            )

    def test_live_run_accepts_project_url_after_markers_are_replaced(self):
        # Regressão: depois da personalização, o script não pode recusar a
        # URL do projeto por compará-la com o texto do exemplo, que a
        # personalização também troca.
        self.assertGreater(len(ORG_FICTICIA), 63)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            script = scripts / SCRIPT.name
            script.write_text(
                personalizar(SCRIPT.read_text(encoding="utf-8")), encoding="utf-8"
            )
            self.assertNotRegex(script.read_text(encoding="utf-8"), MARCADOR_DO_KIT)
            shutil.copyfile(INTERVAL_HELPER, scripts / INTERVAL_HELPER.name)
            args_file = root / "curl-args.txt"
            curl = scripts / "curl"
            curl.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$@" > "$MOCK_ARGS"\n'
                'cat >/dev/null\n'
                'printf "%s\\n%s\\n" \'{"data":{"id":"entrada-sintetica"}}\' 201\n'
            )
            curl.chmod(0o755)
            # Ambiente montado do zero: do ambiente de quem roda o teste, só o
            # PATH chega ao script, com o curl falso na frente.
            env = {
                "PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}",
                "SEVENPACE_API_TOKEN": "token-sintetico",
                "SEVENPACE_BASE_URL": URL_PERSONALIZADA,
                "MOCK_ARGS": str(args_file),
            }
            result = subprocess.run(
                [
                    "/bin/bash", script,
                    "--description", "Exemplo",
                    "--start", "2026-01-14T14:00:00Z",
                    "--end", "2026-01-14T15:00:00Z",
                    "--work-item-id", "42",
                    "--activity-type", "Reunião",
                ],
                env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=10,
            )
            curl_argv = (
                args_file.read_text().splitlines() if args_file.exists() else []
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("não configurada", result.stderr)
        self.assertEqual(
            curl_argv[-1:],
            [f"{URL_PERSONALIZADA}/api/rest/workLogs?api-version=3.2"],
        )
        body = json.loads(curl_argv[curl_argv.index("-d") + 1])
        self.assertEqual(body["activityTypeId"], ID_ATIVIDADE_FICTICIO)

    def test_missing_option_value_or_flag_as_value_fails_before_curl(self):
        result = subprocess.run(
            ["/bin/bash", str(SCRIPT), "--description"],
            env={"PATH": os.environ["PATH"]},
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("informe um valor", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            script = copy_script(scripts, ID_ATIVIDADE_FICTICIO)
            curl = scripts / "curl"
            curl.write_text('#!/bin/sh\nprintf "%s\\n" "curl chamado" >&2\nexit 99\n')
            curl.chmod(0o755)
            env = {
                "PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}",
                "SEVENPACE_API_TOKEN": "token-sintetico",
                "SEVENPACE_BASE_URL": "https://synthetic.invalid",
            }
            flag_as_val = subprocess.run(
                [
                    "/bin/bash", script,
                    "--start", "2026-01-14T14:00:00Z",
                    "--end", "2026-01-14T15:00:00Z",
                    "--work-item-id", "42",
                    "--description", "--dry-run",
                ],
                env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(flag_as_val.returncode, 1, flag_as_val.stdout)
            self.assertIn("informe um valor", flag_as_val.stderr)
            self.assertNotIn("curl chamado", flag_as_val.stderr)
