"""Consistência da integração de boards (Linear e GitHub Projects v2 / Issues)."""

import importlib.util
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

    def test_linear_setup_covers_official_mcp_operations_and_reference_config(self):
        text = (REPO_ROOT / "processes" / "setup-linear.md").read_text(encoding="utf-8")
        for expected in (
            "https://mcp.linear.app/mcp",
            "https://mcp.linear.app/mcp/readonly",
            "https://linear.app/docs/mcp",
            "https://api.linear.app/graphql",
            "LINEAR_API_KEY",
            "-H @-",
            "list_projects",
            "list_issues",
            "get_issue",
            "list_issue_statuses",
            "save_issue",
            "save_comment",
            "parentId",
            "Configuração de referência",
            "Política de automação",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_github_projects_setup_distinguishes_issues_from_projects_v2(self):
        text = (REPO_ROOT / "processes" / "setup-github-projects.md").read_text(encoding="utf-8")
        for expected in (
            "GitHub Issues vs. GitHub Projects (v2)",
            "OPEN",
            "CLOSED",
            "PVT_",
            "PVTI_",
            "DraftIssue",
            "gh auth login --scopes project",
            "gh auth refresh -s project",
            "gh project view",
            "gh project field-list",
            "gh project item-list",
            "gh project item-add",
            "gh project item-create",
            "gh project item-edit",
            "gh issue create",
            "gh issue view",
            "não** fecha a issue",
            "Configuração de referência",
            "Política de automação",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_canonical_processes_integrate_linear_and_github_projects(self):
        expectations = {
            "processes/create-work-item.md": (
                "setup-linear",
                "setup-github-projects",
                "list_projects",
                "list_issue_statuses",
                "save_issue",
                "gh project item-add",
                "gh project item-edit",
                "DraftIssue",
                "projectItemId",
            ),
            "processes/start-workflow.md": (
                "setup-linear",
                "setup-github-projects",
                "list_projects",
                "gh project item-list",
                "gh project item-edit",
            ),
            "processes/simbiose.md": (
                "setup-linear",
                "setup-github-projects",
                "GitHub Projects",
            ),
            "processes/integrar.md": (
                "setup-linear",
                "setup-github-projects",
                "list_issue_statuses",
                "OPEN",
            ),
            "processes/full-setup.md": (
                "setup-linear",
                "setup-github-projects",
                "gh auth login --scopes project",
                "gh auth refresh -s project",
                "gh project field-list",
            ),
            "ai-tools-matrix.md": (
                "## Mapeamento de tool calls — Linear MCP",
                "## Mapeamento de tool calls — GitHub Projects v2 e GitHub Issues",
                "https://mcp.linear.app/mcp",
                "gh project item-edit",
            ),
            "docs/processo-work-items.md": (
                "setup-github-projects",
                "setup-linear",
                "DraftIssue",
                "list_issue_statuses",
            ),
            "templates/project-reference.template.md": (
                "Linear",
                "GitHub Projects v2",
                "DraftIssue",
            ),
        }
        for rel, snippets in expectations.items():
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for snippet in snippets:
                with self.subTest(arquivo=rel, trecho=snippet):
                    self.assertIn(snippet, text)

    def test_docs_integracoes_keeps_honest_verification_states(self):
        text = (REPO_ROOT / "docs" / "integracoes.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        gh_line = next(line for line in lines if "GitHub Projects v2" in line)
        linear_line = next(line for line in lines if "| Board | Linear, SaaS |" in line)

        self.assertIn("../processes/setup-github-projects.md", gh_line)
        self.assertIn("Verificado", gh_line)
        self.assertIn("Project #6", gh_line)

        self.assertIn("../processes/setup-linear.md", linear_line)
        self.assertIn("Documentado no kit", linear_line)
        self.assertNotIn("Verificado", linear_line)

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
