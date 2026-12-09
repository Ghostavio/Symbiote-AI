"""Exemplos de shell dos Markdown do kit: o texto entra por arquivo, a validação de token usa `case` e o ramo vem do git."""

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
HEREDOC_RE = re.compile(r"<<-?\s*['\"]?[A-Za-z_][A-Za-z0-9_]*")
CLI_RE = re.compile(r"\b(gh|glab)\s")
# Opções que recebem texto livre em cada CLI; o valor aceito é "$(cat "<arquivo>")".
TEXT_OPTIONS = {
    "gh": ("--title", "-t", "--body", "-b"),
    "glab": ("--title", "-t", "--description", "-d", "--message", "-m"),
}
FILE_VALUE = r'"\$\(cat "<[^"\n]+"\)"'
STDIN_FILE_OPTION_RE = re.compile(r"(?:^|\s)(?:--body-file|-F|--description-file)(?:\s+|=)-(?=\s|$)")
TOKEN_CHECKS = {
    "processes/setup-linear.md": ("LINEAR_API_KEY",),
    "processes/setup-gitlab-mcp.md": ("GITLAB_TOKEN",),
    "processes/setup-bitbucket-mcp.md": ("BITBUCKET_EMAIL", "BITBUCKET_API_TOKEN"),
}
BASH_TEST_RE = re.compile(r"(?:^|[\s;&|(!])\[\[\s")
BRANCH_PLACEHOLDER_RE = re.compile(
    r"--(?:target|source)-branch(?:\s+|=)\S*<"
    r"|\bglab\s+mr\s+create\b[^\n]*\s-b\s+\S*<"
    r"|\b[A-Z_]*BRANCH=[\"']?<"
    r"|\borigin/<"
)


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


def cli_commands(snippet: str) -> list[tuple[str, str]]:
    """Cada chamada de gh ou glab, do nome da CLI ao fim da linha, com as continuações juntadas."""
    found = []
    for line in snippet.replace("\\\n", " ").splitlines():
        for match in CLI_RE.finditer(line):
            found.append((match.group(1), line[match.start():]))
    return found


class ShellExamplesTests(unittest.TestCase):
    def setUp(self):
        self.markdown = kit_markdown()
        scanned = {rel for rel, _ in self.markdown}
        for rel in ("processes/start-workflow.md", "processes/setup-gitlab-mcp.md", "ai-tools-matrix.md"):
            self.assertIn(rel, scanned)

    def test_free_text_never_goes_through_a_here_document(self):
        found = [
            f"{rel}: {match.group(0)}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for match in HEREDOC_RE.finditer(snippet)
        ]
        self.assertEqual(found, [], "here-document num exemplo de shell; o texto entra por arquivo")

    def test_free_text_options_read_the_text_from_a_file(self):
        found = []
        for rel, text in self.markdown:
            for snippet in shell_snippets(text):
                for cli, command in cli_commands(snippet):
                    options = "|".join(re.escape(opt) for opt in TEXT_OPTIONS[cli])
                    unsafe = re.search(rf"(?:^|\s)(?:{options})(?:\s+|=)(?!{FILE_VALUE})", command)
                    if unsafe or STDIN_FILE_OPTION_RE.search(command):
                        found.append(f"{rel}: {command.strip()}")
        self.assertEqual(found, [], 'texto livre fora de arquivo; use --body-file "<arquivo>" ou "$(cat "<arquivo>")"')

        # No Bitbucket, o payload lê o título e a descrição dos arquivos.
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        blocks = [block for block in fenced_blocks(text, "bash") if "PAYLOAD=" in block]
        self.assertEqual(len(blocks), 1)
        self.assertIn('"<pasta>/titulo.txt" "<pasta>/corpo.md")" || exit 1', blocks[0])
        self.assertNotRegex(blocks[0], r"\b(?:TITLE|BODY)=")

    def test_token_checks_use_posix_case_before_curl(self):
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
                    stripped = block.strip()
                    self.assertTrue(stripped.startswith("(") and stripped.endswith(")"), f"{rel} bloco {idx}: fora de ( ... )")
                    for name in names:
                        check = f'case "${{{name}:-}}" in "" | *[[:space:]]*)'
                        self.assertIn(check, block)
                        self.assertLess(block.index(check), block.index("curl "))
                    for line in block.splitlines():
                        if "ERRO" in line:
                            self.assertNotIn("$", line, f"{rel} bloco {idx}: a mensagem de erro não mostra o valor")

    def test_branch_names_come_from_git(self):
        found = [
            f"{rel}: {match.group(0)}"
            for rel, text in self.markdown
            for snippet in shell_snippets(text)
            for match in BRANCH_PLACEHOLDER_RE.finditer(snippet)
        ]
        self.assertEqual(found, [], "nome de ramo digitado no comando; leia o ramo do git")

        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        block = next(block for block in fenced_blocks(text, "bash") if "PAYLOAD=" in block)
        read = block.index('SOURCE_BRANCH="$(git branch --show-current)"')
        check = block.index('if [ -z "$SOURCE_BRANCH" ]; then')
        self.assertLess(read, check)
        self.assertLess(check, block.index("PAYLOAD="))
        self.assertNotRegex(block, r'(?<!")\$SOURCE_BRANCH')
        self.assertNotIn('"destination"', block)


if __name__ == "__main__":
    unittest.main()
