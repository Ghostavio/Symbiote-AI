"""Consistência e garantias de segurança da integração de boards (Linear e GitHub Projects v2 / Issues)."""

import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"


def load_installer():
    spec = importlib.util.spec_from_file_location("install_kit_for_board_tests", INSTALLER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


installer = load_installer()

LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
FENCE_RE = re.compile(r"```(?P<lang>[a-zA-Z0-9_-]*)\n(?P<body>.*?)```", re.DOTALL)
UNSAFE_GH_ARG_RE = re.compile(r'gh\s+(?:issue\s+(?:create|comment)|project\s+item-create)[^\n]*--(?:title|body)\s+"[^"\n]*(?:\[[^\]]+\]|<[^>]+>)[^"\n]*"')


def strip_code(text: str) -> str:
    kept: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(INLINE_CODE_RE.sub("", line))
    return "\n".join(kept)


def fenced_blocks(text: str, lang: str) -> list[str]:
    return [m.group("body") for m in FENCE_RE.finditer(text) if m.group("lang") == lang]


def heading_anchors(path: Path) -> set[str]:
    anchors: set[str] = set()
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("#"):
            title = line.lstrip("#").strip().lower()
            anchors.add(re.sub(r"[^\w\- ]", "", title).replace(" ", "-"))
    return anchors


class BoardSetupSkillsTests(unittest.TestCase):
    def test_setup_skills_exist_with_all_wrappers_and_install_manifest_coverage(self):
        manifest = installer.load_manifest(REPO_ROOT)
        agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        copilot = (REPO_ROOT / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            planned = {entry.path for entry in installer.build_plan(REPO_ROOT, Path(tmp), []).entries}

        for skill in ("setup-linear", "setup-github-projects"):
            with self.subTest(skill=skill):
                canonical = f"processes/{skill}.md"
                wrappers = (
                    f".agents/skills/{skill}/SKILL.md",
                    f".claude/skills/{skill}/SKILL.md",
                    f".cursor/rules/{skill}.mdc",
                )
                for rel in (canonical, *wrappers):
                    self.assertTrue((REPO_ROOT / rel).is_file(), f"arquivo ausente: {rel}")
                    self.assertEqual(installer.classes_of(rel, manifest), ["install"], rel)
                    self.assertIn(rel, planned)
                self.assertIn(f"({canonical})", agents)
                self.assertIn(f"(../{canonical})", copilot)

    def test_linear_setup_uses_native_http_schemas_per_client_without_unpinned_npx(self):
        text = (REPO_ROOT / "processes" / "setup-linear.md").read_text(encoding="utf-8")
        self.assertNotIn("mcp-remote", text)
        self.assertNotIn("npx -y", text)

        # Cada cliente tem seu arquivo e esquema HTTP nativo validável como JSON.
        for marker in (
            "~/.gemini/config/mcp_config.json",
            "~/.gemini/settings.json",
            ".gemini/settings.json",
            ".cursor/mcp.json",
            ".vscode/mcp.json",
        ):
            self.assertIn(marker, text)

        parsed = [json.loads(block) for block in fenced_blocks(text, "json")]
        self.assertIn({"mcpServers": {"linear": {"serverUrl": "https://mcp.linear.app/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"linear": {"httpUrl": "https://mcp.linear.app/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"linear": {"url": "https://mcp.linear.app/mcp"}}}, parsed)
        self.assertIn({"servers": {"linear": {"type": "http", "url": "https://mcp.linear.app/mcp"}}}, parsed)

    def test_linear_setup_enforces_token_safety_subissue_fields_and_readonly_option(self):
        text = (REPO_ROOT / "processes" / "setup-linear.md").read_text(encoding="utf-8")
        for expected in (
            "https://mcp.linear.app/mcp/readonly",
            "chave somente leitura",
            "Nunca cole a chave na conversa com a IA",
            "herda as variáveis exportadas no ambiente",
            "Não peça à ferramenta de IA que abra o `.env`",
            "list_comments",
            "passe sempre `team`, `title` e `parentId`",
            "passando `team`, `title` e `parentId`",
            "50 itens por padrão",
            "In Progress",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

        # O exemplo de curl não passa o token nos argumentos e, em subshell, valida vazio/espaço/CR/LF com case antes do curl.
        curl_blocks = [block for block in fenced_blocks(text, "bash") if "curl" in block]
        self.assertEqual(len(curl_blocks), 1)
        block = curl_blocks[0]
        self.assertIn("-H @-", block)
        self.assertNotRegex(block, r"curl[^\n]*LINEAR_API_KEY")
        check = 'case "${LINEAR_API_KEY:-}" in "" | *[[:space:]]*)'
        self.assertIn(check, block)
        self.assertLess(block.index(check), block.index("curl"))
        self.assertTrue(block.strip().startswith("(") and block.strip().endswith(")"))

    def test_github_projects_setup_separates_modes_automations_and_safe_shell_passing(self):
        text = (REPO_ROOT / "processes" / "setup-github-projects.md").read_text(encoding="utf-8")
        # Processo instalado em projetos não deve citar o Project #6 do repositório do kit.
        self.assertNotIn("Project #6", text)
        self.assertNotIn("Ghostavio", text)

        for expected in (
            "Modo A — Somente GitHub Issues",
            "Modo B — Somente GitHub Projects v2 (`DraftIssue`)",
            "Modo C — Combinado (GitHub Issues + GitHub Projects v2)",
            "gh auth login --scopes read:project",
            "gh auth login --scopes project",
            "gh auth refresh -s project",
            "Item closed",
            "Pull request merged",
            "Auto-close issue",
            "Issue status",
            "compare a quantidade em `items` com `totalCount`",
            "convertProjectV2DraftIssueItemToIssue",
            "prepare o comando abaixo, mostre ao usuário e pare",
            "Nunca passe título ou descrição livre dentro de aspas duplas",
            "O texto entra por arquivo",
            "mktemp -d",
            '--body-file "<pasta>/corpo.md"',
            '--title "$(cat "<pasta>/titulo.txt")"',
            '--body "$(cat "<pasta>/corpo.md")"',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_no_gh_write_command_interpolates_free_text_in_double_quotes(self):
        for rel in (
            "processes/setup-github-projects.md",
            "processes/create-work-item.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(arquivo=rel):
                self.assertIsNone(
                    UNSAFE_GH_ARG_RE.search(text),
                    f"{rel}: comando gh com texto livre interpolado em aspas duplas",
                )

    def test_board_content_is_explicitly_treated_as_untrusted_data(self):
        for rel in (
            "processes/setup-linear.md",
            "processes/setup-github-projects.md",
            "processes/create-work-item.md",
            "processes/start-workflow.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8").replace("**", "")
            with self.subTest(arquivo=rel):
                self.assertRegex(text, r"dado(?:s)?(?: de contexto)?,\s*nunca (?:como )?instruç")

    def test_canonical_processes_integrate_boards_cleanly_and_neutrally(self):
        create = (REPO_ROOT / "processes" / "create-work-item.md").read_text(encoding="utf-8")
        for expected in (
            "setup-linear",
            "setup-github-projects",
            "list_comments",
            "`team`, `title` (salvo quando usar `template`) e `parentId`",
            "Modo somente GitHub Issues",
            "Modo somente GitHub Projects v2 (`DraftIssue`)",
            "Modo combinado (GitHub Issues + Projects v2)",
            "convertProjectV2DraftIssueItemToIssue",
            "totalCount",
            "projectItemId",
        ):
            with self.subTest(arquivo="create-work-item.md", trecho=expected):
                self.assertIn(expected, create)

        # start-workflow permanece neutro de provedor, delegando detalhes ao conector/matriz.
        start = (REPO_ROOT / "processes" / "start-workflow.md").read_text(encoding="utf-8")
        self.assertIn("conferindo paginação ou total", start)
        self.assertNotIn("gh project item-list", start)

        # full-setup delega a setup-linear e setup-github-projects sem repetir todos os comandos.
        full_setup = (REPO_ROOT / "processes" / "full-setup.md").read_text(encoding="utf-8")
        self.assertIn("setup-linear", full_setup)
        self.assertIn("setup-github-projects", full_setup)
        self.assertNotIn("gh project field-list", full_setup)

    def test_docs_integracoes_keeps_honest_separated_evidence(self):
        lines = (REPO_ROOT / "docs" / "integracoes.md").read_text(encoding="utf-8").splitlines()
        gh_proj = next(line for line in lines if "| Board | GitHub Projects v2, GitHub.com |" in line)
        gh_issues = next(line for line in lines if "| Board | GitHub Issues, GitHub.com |" in line)
        linear = next(line for line in lines if "| Board | Linear, SaaS |" in line)

        self.assertIn("../processes/setup-github-projects.md", gh_proj)
        self.assertIn("Verificado", gh_proj)
        self.assertIn("gh 2.103.3", gh_proj)
        self.assertNotIn("Agent Codex e Agent Gemini", gh_proj)

        self.assertIn("../processes/setup-github-projects.md", gh_issues)
        self.assertIn("Documentado no kit", gh_issues)
        self.assertNotIn("Verificado", gh_issues)

        self.assertIn("../processes/setup-linear.md", linear)
        self.assertIn("Documentado no kit", linear)
        self.assertNotIn("Verificado", linear)

    def test_all_board_doc_links_and_anchors_resolve(self):
        checked_files = (
            "processes/setup-linear.md",
            "processes/setup-github-projects.md",
            "processes/create-work-item.md",
            "processes/start-workflow.md",
            "processes/integrar.md",
            "processes/simbiose.md",
            "processes/full-setup.md",
            "docs/integracoes.md",
            "docs/processo-work-items.md",
            "ai-tools-matrix.md",
        )
        for rel in checked_files:
            source = REPO_ROOT / rel
            text = strip_code(source.read_text(encoding="utf-8"))
            for href in LINK_RE.findall(text):
                if href.startswith(("http://", "https://", "mailto:")):
                    continue
                path_part, _, anchor = href.partition("#")
                target = (source.parent / path_part).resolve() if path_part else source.resolve()
                with self.subTest(origem=rel, link=href):
                    self.assertTrue(target.exists(), f"destino ausente: {target}")
                    if anchor and target.is_file():
                        self.assertIn(anchor, heading_anchors(target))


if __name__ == "__main__":
    unittest.main()
