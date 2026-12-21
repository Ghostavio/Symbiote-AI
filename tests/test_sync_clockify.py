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
ENV_EXAMPLE = SCRIPT.parent / ".env.example"
TOKEN_LINE = "CLOCKIFY_API_TOKEN=token-do-dotenv\n"


def preview_body(result):
    """O JSON que a prévia imprime, sem as linhas de aviso depois dele."""
    body, _ = json.JSONDecoder().raw_decode(result.stdout[result.stdout.index("{"):])
    return body


def live_body(result):
    """O corpo que o envio real passou ao curl falso com -d."""
    args = result.curl_args.splitlines()
    return json.loads(args[args.index("-d") + 1])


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
                (script_dir / ".env").write_bytes(dotenv.encode("utf-8"))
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

    def preview_and_live(self, dotenv, env_overrides=None):
        """Roda a prévia e o envio real com o mesmo .env e o mesmo ambiente."""
        preview = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            dotenv=dotenv, env_overrides=env_overrides,
        )
        live = self.run_sync(
            201, '{"id":"synthetic-entry"}',
            dotenv=dotenv, env_overrides=env_overrides,
        )
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(live.returncode, 0, live.stderr)
        self.assertIsNone(preview.curl_args)
        return preview, live

    def assert_preview_matches_live(self, dotenv, expected_project, env_overrides=None):
        preview, live = self.preview_and_live(dotenv, env_overrides)
        self.assertNotIn("não foi conferido", preview.stdout)
        self.assertNotIn("token-do-dotenv", preview.stdout + preview.stderr)
        self.assertEqual(live_body(live).get("projectId"), expected_project)
        self.assertEqual(preview_body(preview), live_body(live))

    def test_dry_run_matches_the_live_body_for_a_declarative_dotenv(self):
        example = ENV_EXAMPLE.read_text(encoding="utf-8")
        for dotenv, expected_project in (
            (TOKEN_LINE + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n", "projeto-do-dotenv"),
            (TOKEN_LINE + "CLOCKIFY_PROJECT_ID='projeto-do-dotenv'\n", "projeto-do-dotenv"),
            (TOKEN_LINE + 'CLOCKIFY_PROJECT_ID="projeto-do-dotenv"\n', "projeto-do-dotenv"),
            (TOKEN_LINE + "export CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n", "projeto-do-dotenv"),
            (TOKEN_LINE + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv  # comentario\n", "projeto-do-dotenv"),
            (TOKEN_LINE + "# CLOCKIFY_PROJECT_ID=comentado\n", None),
            (TOKEN_LINE + "CLOCKIFY_PROJECT_ID=\n", None),
            ("", None),
            # Vale a última atribuição, como no shell.
            (
                TOKEN_LINE
                + "CLOCKIFY_PROJECT_ID=antigo\nCLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
                "projeto-do-dotenv",
            ),
            (
                "export CLOCKIFY_PROJECT_ID=antigo\n\n# troca de projeto\n"
                + TOKEN_LINE
                + "CLOCKIFY_PROJECT_ID='projeto-do-dotenv'\n",
                "projeto-do-dotenv",
            ),
            (
                TOKEN_LINE
                + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\nCLOCKIFY_PROJECT_ID=\n",
                None,
            ),
            # Espaços, tabulações e a última linha sem quebra.
            (
                TOKEN_LINE + "\t export\tCLOCKIFY_PROJECT_ID=projeto-do-dotenv\t \n",
                "projeto-do-dotenv",
            ),
            (TOKEN_LINE + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv", "projeto-do-dotenv"),
            # Uma barra no fim de um comentário não continua a linha, e um CR
            # dentro de um comentário é parte dele.
            (
                "# só o projeto, não o token \\\n"
                + TOKEN_LINE
                + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n",
                "projeto-do-dotenv",
            ),
            (
                "# nota \\\r\n"
                + TOKEN_LINE
                + "CLOCKIFY_PROJECT_ID=antigo # fim \\\n"
                + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv # fim\r\n",
                "projeto-do-dotenv",
            ),
            # Outras variáveis do Clockify e do 7pace, com valores literais.
            (
                TOKEN_LINE
                + 'CLOCKIFY_WORKSPACE_ID="workspace # sem comentario"\n'
                + "SEVENPACE_BASE_URL=https://exemplo.invalid/api\n"
                + "SEVENPACE_API_TOKEN='token-do-dotenv $ & ; | `x` \\'\n"
                + "CLOCKIFY_PROJECT_ID='projeto do dotenv'\n",
                "projeto do dotenv",
            ),
            (
                TOKEN_LINE + "CLOCKIFY_PROJECT_ID=projeto=com:sinais/+@%,._-\n",
                "projeto=com:sinais/+@%,._-",
            ),
            # O modelo da pasta, vazio e preenchido.
            (example, None),
            (
                example.replace(
                    "CLOCKIFY_PROJECT_ID=\n", "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n"
                ),
                "projeto-do-dotenv",
            ),
        ):
            with self.subTest(dotenv=dotenv):
                self.assert_preview_matches_live(dotenv, expected_project)

    def test_dry_run_ignores_a_project_from_a_branch_that_does_not_run(self):
        dotenv = (
            TOKEN_LINE
            + "CLOCKIFY_PROJECT_ID=projeto-a\n"
            + 'if [ -n "${NUNCA_DEFINIDA:-}" ]; then\n'
            + "  CLOCKIFY_PROJECT_ID=projeto-b\n"
            + "fi\n"
        )
        preview, live = self.preview_and_live(dotenv)
        self.assertEqual(live_body(live).get("projectId"), "projeto-a")
        self.assertNotIn("projectId", preview.stdout)
        self.assertNotIn("projeto-b", preview.stdout)
        self.assertIn("não foi conferido", preview.stdout)
        self.assertIn("linha 3 do .env", preview.stdout)

    def test_dry_run_warns_for_an_internal_name_the_live_run_would_use(self):
        dotenv = (
            TOKEN_LINE
            + "CLOCKIFY_PROJECT_ID=projeto-a\n"
            + "SHELL_CLOCKIFY_PROJECT_ID=projeto-b\n"
        )
        preview, live = self.preview_and_live(dotenv)
        self.assertEqual(live_body(live).get("projectId"), "projeto-b")
        self.assertNotIn("projectId", preview.stdout)
        self.assertIn("não foi conferido", preview.stdout)
        self.assertIn("linha 3 do .env", preview.stdout)

    def test_dry_run_warns_when_the_dotenv_is_not_declarative(self):
        cases = (
            ('CLOCKIFY_PROJECT_ID="$(echo DOTENV-EXECUTADO >&2; echo projeto-b)"\n', 2),
            ("CLOCKIFY_PROJECT_ID=$OUTRA_VARIAVEL\n", 2),
            ('CLOCKIFY_PROJECT_ID="${OUTRA:-projeto-b}"\n', 2),
            ("CLOCKIFY_PROJECT_ID=`echo projeto-b`\n", 2),
            ("CLOCKIFY_PROJECT_ID=~/projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID={projeto-a,projeto-b}\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-*\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-b\r\n", 2),
            ("if true; then CLOCKIFY_PROJECT_ID=projeto-a; else CLOCKIFY_PROJECT_ID=projeto-b; fi\n", 2),
            ('case "${X:-}" in\n  *) CLOCKIFY_PROJECT_ID=projeto-b ;;\nesac\n', 2),
            ("definir() {\n  CLOCKIFY_PROJECT_ID=projeto-b\n}\n", 2),
            ("source ./outro.env\n", 2),
            (". ./outro.env\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-a; CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("true && CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("false || CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-a\\\nprojeto-b\n", 2),
            ('CLOCKIFY_PROJECT_ID="projeto-a\nCLOCKIFY_PROJECT_ID=projeto-b"\n', 2),
            ("CLOCKIFY_WORKSPACE_ID='w\nCLOCKIFY_PROJECT_ID=projeto-b\n'\n", 2),
            ("return 0\nCLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("exit 0\nCLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-a\nunset CLOCKIFY_PROJECT_ID\n", 3),
            ("cat <<FIM >/dev/null\nCLOCKIFY_PROJECT_ID=projeto-b\nFIM\n", 2),
            ("export CLOCKIFY_PROJECT_ID\n", 2),
            ("export\n", 2),
            ("readonly CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("declare CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID+=projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID = projeto-b\n", 2),
            ("CLOCKIFY_WORKSPACE_ID=w CLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto-b true\n", 2),
            ("CLOCKIFY_PROJECT_ID='projeto'-b\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto#b\n", 2),
            ("CLOCKIFY_PROJECT_ID=projeto\\-b\n", 2),
            ('CLOCKIFY_PROJECT_ID="projeto\\-b"\n', 2),
            ('CLOCKIFY_PROJECT_ID="projeto!b"\n', 2),
            ("CLOCKIFY_PROJECT_ID=projeto-é\n", 2),
            ("echo DOTENV-EXECUTADO >&2\nCLOCKIFY_PROJECT_ID=projeto-b\n", 2),
            # O que não é atribuição pode estar longe da linha do projeto.
            ('CLOCKIFY_WORKSPACE_ID="$(echo DOTENV-EXECUTADO >&2)"\nCLOCKIFY_PROJECT_ID=projeto-a\n', 2),
            ("CLOCKIFY_PROJECT_ID=projeto-a\n\n# fim\nset -- x\n", 5),
            # Só variáveis CLOCKIFY_* e SEVENPACE_*.
            ("OUTRA=1\nCLOCKIFY_PROJECT_ID=projeto-a\n", 2),
            ("PATH=/usr/bin:/bin\nCLOCKIFY_PROJECT_ID=projeto-a\n", 2),
            ("clockify_project_id=projeto-b\n", 2),
            # O bash 3.2 para de ler o arquivo num byte nulo.
            ("# antes\0depois\nCLOCKIFY_PROJECT_ID=projeto-b\n", 2),
        )
        for body, line in cases:
            dotenv = TOKEN_LINE + body
            with self.subTest(dotenv=dotenv):
                self.assert_preview_warns(dotenv, line)
        with self.subTest(dotenv="BOM"):
            self.assert_preview_warns("\ufeffCLOCKIFY_PROJECT_ID=projeto-b\n", 1)

    def assert_preview_warns(
        self, dotenv, line, env_overrides=None, missing="CLOCKIFY_PROJECT_ID",
    ):
        """A prévia avisa e orienta a exportar o que falta no ambiente.

        missing é a lista, como a mensagem a escreve, das variáveis vazias no
        ambiente: é por faltar uma delas que o envio real executa o .env.
        """
        result = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            dotenv=dotenv, env_overrides=env_overrides,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIsNone(result.curl_args)
        self.assertNotIn("DOTENV-EXECUTADO", result.stderr)
        self.assertNotIn("projectId", result.stdout)
        self.assertIn("não foi conferido", result.stdout)
        self.assertIn(f"linha {line} do .env", result.stdout)
        self.assertIn(f"Sem {missing} no ambiente, o envio real executa o .env", result.stdout)
        self.assertIn(
            f"exporte no ambiente {missing}, para o envio real não executar o .env",
            result.stdout,
        )
        self.assertIn("ou deixe no .env só", result.stdout)
        # A mensagem diz o número da linha, nunca o conteúdo dela.
        for secret in (
            "token-do-dotenv", "-do-dotenv", "projeto-", "OUTRA", "outro.env",
            "NUNCA", "SHELL_", "command",
        ):
            self.assertNotIn(secret, output)

    def test_warning_says_which_names_a_simple_assignment_may_use(self):
        result = self.run_sync(
            500, '{"message":"synthetic failure"}', "--dry-run",
            dotenv=TOKEN_LINE + "OUTRA=1\nCLOCKIFY_PROJECT_ID=projeto-a\n",
        )
        warning = next(line for line in result.stdout.splitlines() if "AVISO" in line)
        self.assertIn("linha 2 do .env", warning)
        self.assertIn(
            "nem uma atribuição simples de valor literal a uma variável"
            " CLOCKIFY_* ou SEVENPACE_*",
            warning,
        )

    def test_dry_run_checks_the_dotenv_the_live_run_runs_with_an_exported_project(self):
        # Com o projeto exportado, o envio real ainda executa o .env quando
        # falta o token ou o workspace, e um .env com código pode mudar o
        # projeto ou parar o envio. A prévia confere o arquivo do mesmo jeito.
        python3_override = (
            'python3() { if [ "$1" = -c ] && [ -n "${PROJECT_ID+x}" ]; then'
            ' PROJECT_ID=projeto-b command python3 "$@";'
            ' else command python3 "$@"; fi; }\n'
        )
        harmless_if = (
            'if [ -n "${NUNCA_DEFINIDA:-}" ]; then\n'
            "  CLOCKIFY_PROJECT_ID=projeto-b\n"
            "fi\n"
        )
        no_token = {"CLOCKIFY_API_TOKEN": None, "CLOCKIFY_PROJECT_ID": "projeto-a"}
        no_workspace = {"CLOCKIFY_WORKSPACE_ID": None, "CLOCKIFY_PROJECT_ID": "projeto-a"}
        workspace_line = "CLOCKIFY_WORKSPACE_ID=workspace-do-dotenv\n"
        for name, dotenv, overrides, line, missing, live_project in (
            ("nome interno", TOKEN_LINE + "SHELL_CLOCKIFY_PROJECT_ID=projeto-b\n",
             no_token, 2, "CLOCKIFY_API_TOKEN", "projeto-b"),
            ("unset do nome interno",
             TOKEN_LINE + "unset SHELL_CLOCKIFY_PROJECT_ID\nCLOCKIFY_PROJECT_ID=projeto-b\n",
             no_token, 2, "CLOCKIFY_API_TOKEN", "projeto-b"),
            ("função que troca um comando", TOKEN_LINE + python3_override,
             no_token, 2, "CLOCKIFY_API_TOKEN", "projeto-b"),
            ("exit", "exit 0\n" + TOKEN_LINE,
             no_token, 1, "CLOCKIFY_API_TOKEN", None),
            ("sem o workspace", workspace_line + "SHELL_CLOCKIFY_PROJECT_ID=projeto-b\n",
             no_workspace, 2, "CLOCKIFY_WORKSPACE_ID", "projeto-b"),
            ("if que não muda nada", TOKEN_LINE + workspace_line + harmless_if,
             {**no_token, **no_workspace}, 3,
             "CLOCKIFY_API_TOKEN e CLOCKIFY_WORKSPACE_ID", "projeto-a"),
            ("nenhuma exportada", TOKEN_LINE + workspace_line + harmless_if,
             {"CLOCKIFY_API_TOKEN": None, "CLOCKIFY_WORKSPACE_ID": None,
              "CLOCKIFY_PROJECT_ID": None}, 3,
             "CLOCKIFY_API_TOKEN, CLOCKIFY_WORKSPACE_ID e CLOCKIFY_PROJECT_ID", None),
            ("só o projeto vazio", TOKEN_LINE + harmless_if,
             {"CLOCKIFY_PROJECT_ID": ""}, 2, "CLOCKIFY_PROJECT_ID", None),
            ("token e projeto vazios", TOKEN_LINE + harmless_if,
             {"CLOCKIFY_API_TOKEN": "", "CLOCKIFY_PROJECT_ID": None}, 2,
             "CLOCKIFY_API_TOKEN e CLOCKIFY_PROJECT_ID", None),
        ):
            with self.subTest(name):
                live = self.run_sync(
                    201, '{"id":"synthetic-entry"}',
                    dotenv=dotenv, env_overrides=overrides,
                )
                self.assertEqual(live.returncode, 0, live.stderr)
                if name == "exit":
                    # O envio real para em silêncio, sem chamar o curl.
                    self.assertIsNone(live.curl_args)
                else:
                    self.assertEqual(live_body(live).get("projectId"), live_project)
                self.assert_preview_warns(dotenv, line, overrides, missing)

    def test_dry_run_and_live_run_pick_the_same_project(self):
        declarative = (
            TOKEN_LINE
            + "CLOCKIFY_WORKSPACE_ID=workspace-do-dotenv\n"
            + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n"
        )
        not_declarative = (
            TOKEN_LINE
            + "CLOCKIFY_WORKSPACE_ID=workspace-do-dotenv\n"
            + "CLOCKIFY_PROJECT_ID=projeto-do-dotenv\n"
            + 'if [ -n "${NUNCA_DEFINIDA:-}" ]; then\n'
            + "  CLOCKIFY_PROJECT_ID=projeto-b\n"
            + "fi\n"
        )
        for name, dotenv, overrides, expected_project in (
            ("só no ambiente, sem .env", None,
             {"CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"}, "projeto-do-ambiente"),
            ("só no ambiente, .env sem o projeto", TOKEN_LINE,
             {"CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"}, "projeto-do-ambiente"),
            ("só no ambiente, envio carrega o .env sem o projeto", TOKEN_LINE,
             {"CLOCKIFY_API_TOKEN": None, "CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"},
             "projeto-do-ambiente"),
            ("só no .env, variável ausente", declarative,
             {"CLOCKIFY_PROJECT_ID": None}, "projeto-do-dotenv"),
            ("só no .env, variável vazia", declarative,
             {"CLOCKIFY_PROJECT_ID": ""}, "projeto-do-dotenv"),
            ("só no .env, sem nada no ambiente", declarative,
             {"CLOCKIFY_API_TOKEN": None, "CLOCKIFY_WORKSPACE_ID": None,
              "CLOCKIFY_PROJECT_ID": None}, "projeto-do-dotenv"),
            ("nos dois, envio não carrega o .env", declarative,
             {"CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"}, "projeto-do-ambiente"),
            ("nos dois, envio carrega o .env pelo workspace", declarative,
             {"CLOCKIFY_WORKSPACE_ID": None, "CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"},
             "projeto-do-ambiente"),
            ("nos dois, envio carrega o .env pelo token", declarative,
             {"CLOCKIFY_API_TOKEN": None, "CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"},
             "projeto-do-ambiente"),
            # Com as três exportadas, o envio real não executa o .env: o código
            # dele não importa, e a prévia não avisa.
            ("nos dois, .env com código que o envio não carrega", not_declarative,
             {"CLOCKIFY_PROJECT_ID": "projeto-do-ambiente"}, "projeto-do-ambiente"),
            ("em nenhum", TOKEN_LINE, {"CLOCKIFY_PROJECT_ID": None}, None),
        ):
            with self.subTest(name):
                self.assert_preview_matches_live(dotenv, expected_project, overrides)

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

    def test_invalid_workspace_id_is_rejected_before_curl(self):
        token = "token-sintetico-secreto"
        for bad_ws in (
            "../users",
            "ws/other",
            "ws?x=1",
            "ws#frag",
            "ws[1-2]",
            "ws com espaco",
            "ws\n",
            "ws\r",
            "ws;id",
        ):
            with self.subTest(workspace_id=bad_ws):
                result = self.run_sync(
                    201, '{"id":"synthetic-entry"}',
                    env_overrides={
                        "CLOCKIFY_API_TOKEN": token,
                        "CLOCKIFY_WORKSPACE_ID": bad_ws,
                    },
                )
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIsNone(result.curl_args)
                self.assertIn("CLOCKIFY_WORKSPACE_ID inválido", result.stderr)
                self.assertNotIn(token, result.stdout + result.stderr)

    def test_live_run_passes_https_tls_and_globoff_to_curl(self):
        result = self.run_sync(201, '{"id":"synthetic-entry"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        curl_argv = result.curl_args.splitlines()
        self.assertEqual(curl_argv[0], "-q")
        self.assertIn("--proto", curl_argv)
        self.assertEqual(curl_argv[curl_argv.index("--proto") + 1], "=https")
        self.assertIn("--tlsv1.2", curl_argv)
        self.assertIn("-g", curl_argv)
        self.assertEqual(curl_argv[-2], "--")
        self.assertEqual(
            curl_argv[-1],
            "https://api.clockify.me/api/v1/workspaces/synthetic/time-entries",
        )

    def test_missing_option_value_or_flag_as_value_fails_before_curl(self):
        result = subprocess.run(
            ["/bin/bash", str(SCRIPT), "--start"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("informe um valor", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

        with tempfile.TemporaryDirectory() as directory:
            sandbox = Path(directory)
            script_dir = sandbox / ".claude/integrations/timetracking"
            script_dir.mkdir(parents=True)
            script = shutil.copyfile(SCRIPT, script_dir / SCRIPT.name)
            helper_dir = sandbox / "scripts"
            helper_dir.mkdir()
            shutil.copyfile(INTERVAL_HELPER, helper_dir / INTERVAL_HELPER.name)
            curl_called = sandbox / "curl-called.txt"
            curl = sandbox / "curl"
            curl.write_text('#!/bin/sh\necho 1 > "$CURL_CALLED"\nexit 99\n')
            curl.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{sandbox}{os.pathsep}{os.environ['PATH']}",
                "CLOCKIFY_API_TOKEN": "synthetic",
                "CLOCKIFY_WORKSPACE_ID": "synthetic",
                "CURL_CALLED": str(curl_called),
            }
            flag_as_val = subprocess.run(
                [
                    "bash", script,
                    "--start", "2026-01-14T14:00:00Z",
                    "--end", "2026-01-14T15:00:00Z",
                    "--description", "--dry-run",
                ],
                env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(flag_as_val.returncode, 1, flag_as_val.stdout)
            self.assertIn("informe um valor", flag_as_val.stderr)
            self.assertFalse(curl_called.exists())
