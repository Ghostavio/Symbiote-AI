"""Exemplos de shell dos Markdown do kit: o texto entra por arquivo conferido, a validação de token usa `case` e os exemplos de PR e MR não trazem nome de ramo digitado."""

import importlib.util
from pathlib import Path
import re
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"


def load_installer():
    spec = importlib.util.spec_from_file_location("install_kit_for_shell_example_tests", INSTALLER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


installer = load_installer()

SHELL_LANGS = {"bash", "sh", "shell", "zsh", "console"}
FENCE_RE = re.compile(r"```(?P<lang>[a-zA-Z0-9_-]*)\n(?P<body>.*?)```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
# Here-document (<<, <<-), mas não here-string (<<<).
HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?\s*['\"]?[A-Za-z_][A-Za-z0-9_]*")
# Nome da CLI e as duas palavras seguintes, que dizem o subcomando (ex.: "gh pr create", "glab mr note").
CLI_RE = re.compile(r"\b(gh|glab)\s+(\S+)\s+(\S+)")
# As opções longas recebem texto livre em qualquer subcomando. As de SUBCOMMAND_TEXT_OPTIONS só nos subcomandos
# indicados: em outros, a mesma opção é outra coisa (em `gh pr list`, `-t` é o template; em `glab mr create`, `-m` é o
# milestone; em `gh pr review`, `--comment` é só uma escolha, sem texto).
LONG_TEXT_OPTIONS = ("--title", "--body", "--description", "--message", "--subject", "--notes")
SUBCOMMAND_TEXT_OPTIONS = {
    "gh pr create": ("-t", "-b"),
    "gh pr edit": ("-t", "-b"),
    "gh pr comment": ("-b",),
    "gh pr review": ("-b",),
    "gh pr merge": ("-t", "-b"),
    "gh pr close": ("-c", "--comment"),
    "gh pr reopen": ("-c", "--comment"),
    "gh issue create": ("-t", "-b"),
    "gh issue edit": ("-t", "-b"),
    "gh issue comment": ("-b",),
    "gh issue close": ("-c", "--comment"),
    "gh issue reopen": ("-c", "--comment"),
    "glab mr create": ("-t", "-d"),
    "glab mr update": ("-t", "-d"),
    "glab mr note": ("-m",),
    "glab issue create": ("-t", "-d"),
    "glab issue update": ("-t", "-d"),
    "glab issue note": ("-m",),
}
# Outros comandos dos exemplos que recebem texto livre: a consulta WIQL do Azure CLI, a descrição dos
# scripts de registro de horas e o começo do título da task no --secao da checagem de escopo.
# A chave é o nome do script, ou o comando do az.
OTHER_CLI_RE = re.compile(r"\baz\s+boards\s+query\b|(?<![\w.-])(?:sync-7pace\.sh|sync-clockify\.sh|sync\.sh|check-scope\.py)\b")
OTHER_TEXT_OPTIONS = {
    "az boards query": ("--wiql",),
    "sync-7pace.sh": ("--description",),
    "sync-clockify.sh": ("--description",),
    "sync.sh": ("--description",),
    "check-scope.py": ("--secao",),
}
# O --secao com um marcador entre aspas duplas conta também num trecho sem o nome do script.
SECTION_MARKER_RE = re.compile(r'(?:^|\s)--secao(?:\s+|=)"<')
# Na checagem de escopo, a base é o hash do commit, e o caminho da story vai entre aspas.
BASE_MARKER_RE = re.compile(r"(?:^|\s)--base(?:\s+|=)[\"']?<(?!hash da base>)")
UNQUOTED_STORY_RE = re.compile(r"check-scope\.py\s+<")
# A saída de um comando gravada num nome fixo de /tmp. O "> " do começo da linha é citação do Markdown.
FIXED_TMP_RE = re.compile(r"\S[ \t]*>>?[ \t]*[\"']?/tmp/\S*")
FILE_VALUE = r'"\$\(cat "<[^"\n]+"\)"'
STDIN_FILE_OPTION_RE = re.compile(r"(?:^|\s)(?:--body-file|-F|--description-file)(?:\s+|=)-(?=\s|$)")
# Arquivo lido pelo comando: "<pasta>/titulo.txt" em "$(cat "...")" ou em --body-file "...".
FILE_READ_RE = re.compile(r'"(<[^"\n>]+>/[^"\n]+)"')
GUARDED_COMMANDS = {"gh pr create", "gh issue create", "gh issue comment", "gh project item-create", "glab mr create", "glab mr note"}
GUARDED_COMMANDS |= set(OTHER_TEXT_OPTIONS)
PASTA_FILE_RE = re.compile(r"<pasta>/([A-Za-z0-9_.-]+)")
CLEANUP_RE = re.compile(r'rm -f((?: "<pasta>/[A-Za-z0-9_.-]+")+) && rmdir "<pasta>"')
CLEANUP_DOCS = {
    "processes/start-workflow.md",
    "processes/create-work-item.md",
    "processes/setup-github-projects.md",
    "processes/setup-gitlab-mcp.md",
    "processes/setup-bitbucket-mcp.md",
    "processes/phase-code-review.md",
    "processes/timesync.md",
}
TOKEN_CHECKS = {
    "processes/setup-linear.md": ("LINEAR_API_KEY",),
    "processes/setup-gitlab-mcp.md": ("GITLAB_TOKEN",),
    "processes/setup-bitbucket-mcp.md": ("BITBUCKET_EMAIL", "BITBUCKET_API_TOKEN"),
}
BASH_TEST_RE = re.compile(r"(?:^|[\s;&|(!])\[\[\s")
CURL_LINE_RE = re.compile(r"^[^#\n]*\bcurl\s", re.MULTILINE)
# set -x, set -ex, set -e -x, set -o xtrace, set -o errexit -o xtrace (fora de comentário).
XTRACE_RE = re.compile(r"^[^#\n]*\bset\b[^#\n;&|]*?\s(?:-[A-Za-z]*x|-o\s+xtrace\b)", re.MULTILINE)
BRANCH_PLACEHOLDER_RE = re.compile(
    r"--(?:target|source)-branch(?:\s+|=)\S*<"
    r"|\bglab\s+mr\s+create\b[^\n]*\s-b\s+\S*<"
    r"|\bgh\s+pr\s+create\b[^\n]*\s(?:--base|-B|--head|-H)(?:\s+|=)\S*<"
    r"|\b[A-Z_]*BRANCH=[\"']?<"
)
GUARD = "grep -q '[^[:space:]]' \"{path}\" &&"


def kit_markdown() -> list[tuple[str, str]]:
    """Markdown do kit, sem o CHANGELOG, que registra as formas antigas."""
    files, _ = installer.kit_files(REPO_ROOT)
    return [
        (rel, (REPO_ROOT / rel).read_text(encoding="utf-8"))
        for rel in sorted(files)
        if rel.endswith((".md", ".mdc")) and rel != "CHANGELOG.md"
    ]


def shell_snippets(text: str) -> list[str]:
    """Blocos cercados de shell e trechos de código inline fora dos blocos cercados."""
    snippets = [m.group("body") for m in FENCE_RE.finditer(text) if m.group("lang") in SHELL_LANGS]
    snippets.extend(INLINE_CODE_RE.findall(FENCE_RE.sub("", text)))
    return snippets


def fenced_blocks(text: str, lang: str) -> list[str]:
    return [m.group("body") for m in FENCE_RE.finditer(text) if m.group("lang") == lang]


def cli_commands(snippet: str) -> list[tuple[str, str, str]]:
    """Cada chamada de gh, glab ou dos outros comandos: a chave, o que vem antes na linha e o comando até o fim da linha."""
    found = []
    for line in snippet.replace("\\\n", " ").splitlines():
        for match in CLI_RE.finditer(line):
            key = " ".join(match.group(1, 2, 3))
            found.append((key, line[: match.start()], line[match.start() :]))
        for match in OTHER_CLI_RE.finditer(line):
            key = " ".join(match.group(0).split())
            found.append((key, line[: match.start()], line[match.start() :]))
    return found


def unsafe_commands(snippet: str) -> list[str]:
    """Comandos que passam texto livre fora de arquivo."""
    found = []
    for key, _, command in cli_commands(snippet):
        extra = SUBCOMMAND_TEXT_OPTIONS.get(key, ()) + OTHER_TEXT_OPTIONS.get(key, ())
        options = "|".join(re.escape(opt) for opt in LONG_TEXT_OPTIONS + extra)
        unsafe = re.search(rf"(?:^|\s)(?:{options})(?:\s+|=)(?!{FILE_VALUE})", command)
        if unsafe or STDIN_FILE_OPTION_RE.search(command):
            found.append(command.strip())
    return found


class ShellExamplesTests(unittest.TestCase):
    def setUp(self):
        self.markdown = kit_markdown()
        scanned = {rel for rel, _ in self.markdown}
        for rel in ("processes/start-workflow.md", "processes/setup-gitlab-mcp.md", "ai-tools-matrix.md"):
            self.assertIn(rel, scanned)

    def test_free_text_never_goes_through_a_here_document(self):
        self.assertIsNotNone(HEREDOC_RE.search("cat <<'EOF'"))
        self.assertIsNotNone(HEREDOC_RE.search("cat <<-EOF"))
        self.assertIsNone(HEREDOC_RE.search('grep x <<< "texto"'))
        found = [
            f"{rel}: {match.group(0)}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for match in HEREDOC_RE.finditer(snippet)
        ]
        self.assertEqual(
            found,
            [],
            "here-document num exemplo de shell do kit; a regra vale para todo here-document dos exemplos de shell, e o texto entra por arquivo",
        )

    def test_free_text_options_read_the_text_from_a_file(self):
        found = [
            f"{rel}: {command}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for command in unsafe_commands(snippet)
        ]
        self.assertEqual(found, [], 'texto livre fora de arquivo; use --body-file "<arquivo>" ou "$(cat "<arquivo>")"')

        # No Bitbucket, o payload lê o título e a descrição dos arquivos.
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        blocks = [block for block in fenced_blocks(text, "bash") if "PAYLOAD=" in block]
        self.assertEqual(len(blocks), 1)
        self.assertIn('"<pasta>/titulo.txt" "<pasta>/corpo.md" "<pasta>/destino.txt")" || exit 1', blocks[0])
        self.assertNotRegex(blocks[0], r"\b(?:TITLE|BODY)=")

    def test_short_options_count_only_where_they_take_free_text(self):
        self.assertEqual(unsafe_commands("gh pr list --json number -t '{{.number}}'"), [])
        self.assertEqual(unsafe_commands('glab mr create --fill -m "v1.0"'), [])
        self.assertNotEqual(unsafe_commands('gh issue comment 1 -b "texto"'), [])
        self.assertNotEqual(unsafe_commands('glab mr create -t "texto"'), [])
        self.assertNotEqual(unsafe_commands('glab mr note create 1 -m "texto"'), [])
        self.assertNotEqual(unsafe_commands('gh pr list --title "texto"'), [])
        self.assertNotEqual(unsafe_commands('gh pr review 1 -b "texto"'), [])
        self.assertNotEqual(unsafe_commands('gh pr merge 1 --subject "texto"'), [])
        self.assertNotEqual(unsafe_commands('gh release create v1 --notes "texto"'), [])
        self.assertNotEqual(unsafe_commands('gh issue close 1 --comment "texto"'), [])
        self.assertEqual(unsafe_commands('gh pr review 1 --comment --body-file "<pasta>/nota.md"'), [])

    def test_the_wiql_query_and_the_time_entry_description_count_too(self):
        self.assertNotEqual(unsafe_commands('az boards query --wiql "SELECT [System.Id] FROM WorkItems"'), [])
        self.assertNotEqual(unsafe_commands('scripts/sync-7pace.sh --description "texto" --start x'), [])
        self.assertNotEqual(unsafe_commands('.claude/integrations/timetracking/sync-clockify.sh --description "texto"'), [])
        self.assertNotEqual(unsafe_commands('./.claude/integrations/timetracking/sync.sh \\\n  --description "texto"'), [])
        self.assertNotEqual(unsafe_commands('>   ./scripts/sync-7pace.sh \\\n>   --description "texto" \\\n>   --dry-run'), [])
        self.assertEqual(unsafe_commands('az boards query --wiql "$(cat "<pasta>/consulta.wiql")"'), [])
        self.assertEqual(unsafe_commands('scripts/sync-7pace.sh --description "$(cat "<pasta>/descricao.txt")" --start x'), [])
        self.assertEqual(unsafe_commands('scripts/sync-<ferramenta>.sh --description "texto"'), [])
        self.assertEqual(unsafe_commands("az boards work-item show --id 1"), [])

    def test_the_scope_check_section_reads_the_text_from_a_file(self):
        self.assertIsNotNone(SECTION_MARKER_RE.search('--secao "<começo do título da task>"'))
        self.assertIsNotNone(SECTION_MARKER_RE.search('check-scope.py plano.md --secao="<título>"'))
        # A sintaxe da opção, com o marcador fora de aspas, não é um comando pronto para rodar.
        self.assertIsNone(SECTION_MARKER_RE.search("--secao <título>"))
        self.assertIsNone(SECTION_MARKER_RE.search('--secao "$(cat "<pasta>/secao-1.txt")"'))
        self.assertNotEqual(unsafe_commands('python3 scripts/check-scope.py plano.md --base main --secao "Task 3"'), [])
        self.assertEqual(unsafe_commands('python3 scripts/check-scope.py plano.md --secao "$(cat "<pasta>/secao-1.txt")"'), [])
        found = [
            f"{rel}: {snippet.strip()}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            if SECTION_MARKER_RE.search(snippet.replace("\\\n", " "))
        ]
        self.assertEqual(found, [], 'começo do título no texto do comando; use --secao "$(cat "<pasta>/secao-1.txt")"')
        text = (REPO_ROOT / "processes" / "phase-code-review.md").read_text(encoding="utf-8")
        self.assertIn('--secao "$(cat "<pasta>/secao-1.txt")"', text)

    def test_the_scope_check_base_is_a_commit_hash(self):
        self.assertIsNotNone(BASE_MARKER_RE.search("check-scope.py plano.md --base <base da fase>"))
        self.assertIsNone(BASE_MARKER_RE.search("check-scope.py plano.md --base <hash da base>"))
        self.assertIsNone(BASE_MARKER_RE.search("check-scope.py plano.md --base main"))
        found = [
            f"{rel}: {command.strip()}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for key, _, command in cli_commands(snippet)
            if key == "check-scope.py" and (BASE_MARKER_RE.search(command) or UNQUOTED_STORY_RE.search(command))
        ]
        self.assertEqual(found, [], 'use "<story ou plano>" entre aspas e --base <hash da base>')

    def test_logs_go_to_a_file_made_by_mktemp(self):
        self.assertIsNotNone(FIXED_TMP_RE.search("<TEST_CMD> > /tmp/saida.log 2>&1"))
        self.assertIsNone(FIXED_TMP_RE.search('<TEST_CMD> > "$LOG" 2>&1'))
        found = [
            f"{rel}: {match.group(0)}"
            for rel, text in self.markdown
            for match in FIXED_TMP_RE.finditer(text)
        ]
        self.assertEqual(found, [], "nome fixo em /tmp num exemplo; crie o arquivo com mktemp")

    def test_commands_run_only_when_their_files_have_text(self):
        found, checked = [], set()
        for rel, text in self.markdown:
            for snippet in shell_snippets(text):
                for key, before, command in cli_commands(snippet):
                    for path in FILE_READ_RE.findall(command):
                        checked.add(key)
                        if GUARD.format(path=path) not in before:
                            found.append(f"{rel}: {path}: {command.strip()}")
        self.assertEqual(found, [], "comando lê arquivo sem conferir antes; use grep -q '[^[:space:]]' \"<arquivo>\" && na mesma linha")
        self.assertLessEqual(GUARDED_COMMANDS, checked)

        # No Bitbucket, o subshell para com erro antes do payload: arquivo ausente ou vazio no shell,
        # título ou descrição sem texto no python3, que roda com -I.
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        block = next(block for block in fenced_blocks(text, "bash") if "PAYLOAD=" in block)
        guard = 'if [ ! -s "<pasta>/titulo.txt" ] || [ ! -s "<pasta>/corpo.md" ]; then'
        self.assertIn(guard, block)
        self.assertIn("exit 1", block[block.index(guard) : block.index("PAYLOAD=")])
        self.assertIn("python3 -I -c '", block)
        self.assertNotRegex(block, r"python3\s+-c\b")
        blank = "if not titulo.strip() or not corpo.strip():"
        self.assertIn(blank, block)
        self.assertLess(block.index(blank), block.index("payload = {"))
        self.assertIn('sys.exit("ERRO:', block[block.index(blank) : block.index("payload = {")])

    def test_cleanup_removes_every_file_of_the_flow(self):
        cleaned = set()
        for rel, text in self.markdown:
            snippets = [snippet for snippet in shell_snippets(text) if 'rmdir "<pasta>"' in snippet]
            if not snippets:
                continue
            removed = set()
            for snippet in snippets:
                match = CLEANUP_RE.search(snippet)
                with self.subTest(arquivo=rel, trecho=snippet.strip()):
                    self.assertIsNotNone(match, f'{rel}: limpe com rm -f "<pasta>/..." && rmdir "<pasta>"')
                if match:
                    removed.update(PASTA_FILE_RE.findall(match.group(1)))
            with self.subTest(arquivo=rel):
                self.assertEqual(set(PASTA_FILE_RE.findall(text)) - removed, set(), f"{rel}: a limpeza não apaga todos os arquivos do fluxo")
            cleaned.add(rel)
        self.assertLessEqual(CLEANUP_DOCS, cleaned)

    def test_token_checks_use_posix_case_before_curl(self):
        for sample in ("set -x", "set -ex", "set -e -x", "set -o xtrace", "set -o errexit -o xtrace", "  set -euxo pipefail"):
            self.assertIsNotNone(XTRACE_RE.search(sample), sample)
        for sample in ("set +x", "set -e", "set -o errexit", "# set -x"):
            self.assertIsNone(XTRACE_RE.search(sample), sample)
        for rel, names in TOKEN_CHECKS.items():
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            blocks = [
                block
                for block in fenced_blocks(text, "bash")
                if "curl " in block and any(f"${name}" in block or f"${{{name}" in block for name in names)
            ]
            with self.subTest(arquivo=rel):
                self.assertTrue(blocks, f"{rel}: sem bloco com curl autenticado")
            for idx, block in enumerate(blocks):
                with self.subTest(arquivo=rel, bloco=idx):
                    self.assertIsNone(BASH_TEST_RE.search(block), f"{rel} bloco {idx}: [[ ]] não existe em sh")
                    self.assertIsNone(XTRACE_RE.search(block), f"{rel} bloco {idx}: set -x mostra o token")
                    stripped = block.strip()
                    self.assertTrue(stripped.startswith("(") and stripped.endswith(")"), f"{rel} bloco {idx}: fora de ( ... )")
                    curl = CURL_LINE_RE.search(block)
                    self.assertIsNotNone(curl)
                    for name in names:
                        check = f'case "${{{name}:-}}" in "" | *[[:space:]]*)'
                        statement = re.search(rf"^[ \t]*{re.escape(check)}", block, re.MULTILINE)
                        self.assertIsNotNone(statement, f"{rel} bloco {idx}: falta o case de {name} no início de uma linha")
                        self.assertLess(statement.start(), curl.start())
                        esac = block.find("esac", statement.end())
                        self.assertGreater(esac, 0, f"{rel} bloco {idx}: case de {name} sem esac")
                        self.assertIn("exit 1", block[statement.end() : esac], f"{rel} bloco {idx}: case de {name} sem exit 1")
                    for line in block.splitlines():
                        if "ERRO" in line:
                            self.assertNotIn("$", line, f"{rel} bloco {idx}: a mensagem de erro não mostra o valor")

    def test_pr_and_mr_examples_read_branch_names_from_git_or_a_file(self):
        self.assertIsNotNone(BRANCH_PLACEHOLDER_RE.search("gh pr create --base <main>"))
        self.assertIsNotNone(BRANCH_PLACEHOLDER_RE.search("gh pr create -H <ramo>"))
        self.assertIsNone(BRANCH_PLACEHOLDER_RE.search('gh pr create --title "$(cat "<pasta>/titulo.txt")"'))
        found = [
            f"{rel}: {match.group(0)}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for match in BRANCH_PLACEHOLDER_RE.finditer(snippet)
        ]
        self.assertEqual(found, [], "nome de ramo digitado no comando de PR ou MR; leia o ramo do git ou de arquivo")

        # Bitbucket: a origem vem do git; o destino, só quando existe, vem de destino.txt.
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        block = next(block for block in fenced_blocks(text, "bash") if "PAYLOAD=" in block)
        read = block.index('SOURCE_BRANCH="$(git branch --show-current)"')
        check = block.index('if [ -z "$SOURCE_BRANCH" ]; then')
        self.assertLess(read, check)
        self.assertLess(check, block.index("PAYLOAD="))
        self.assertNotRegex(block, r'(?<!")\$SOURCE_BRANCH')
        # O destination só entra dentro do if que confere se destino.txt existe.
        lines = block.splitlines()
        self.assertEqual(block.count('"destination"'), 1)
        exists = [i for i, line in enumerate(lines) if line.strip() == "if os.path.lexists(arquivo_destino):"]
        self.assertEqual(len(exists), 1)
        dest = next(i for i, line in enumerate(lines) if '"destination"' in line)
        indent = len(lines[exists[0]]) - len(lines[exists[0]].lstrip())
        self.assertLess(exists[0], dest)
        for line in lines[exists[0] + 1 : dest + 1]:
            if line.strip():
                self.assertGreater(len(line) - len(line.lstrip()), indent, line)

        # GitLab: outro ramo de destino entra por destino.txt, conferido antes.
        text = (REPO_ROOT / "processes" / "setup-gitlab-mcp.md").read_text(encoding="utf-8")
        target = '--target-branch "$(cat "<pasta>/destino.txt")"'
        lines = [line for block in fenced_blocks(text, "bash") for line in block.splitlines() if target in line]
        self.assertEqual(len(lines), 1)
        self.assertIn(GUARD.format(path="<pasta>/destino.txt"), lines[0])


if __name__ == "__main__":
    unittest.main()
