"""Consistência, links e segurança da opção Atlassian Teamwork Graph CLI (`twg`)."""

from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
PIPE_INSTALL_RE = re.compile(r"curl\b[^\n|]*\|\s*(?:ba)?sh\b", re.IGNORECASE)
TWG_ANCHOR = "opção-c--atlassian-teamwork-graph-cli-twg--antigravity-e-atlassian-cloud"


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


class AtlassianTwgDocsTests(unittest.TestCase):
    def test_setup_jira_documents_twg_option_safely(self):
        path = REPO_ROOT / "processes" / "setup-jira.md"
        text = path.read_text(encoding="utf-8")

        self.assertIn(TWG_ANCHOR, heading_anchors(path))
        self.assertIn("atlassian-twg-cli", text)
        self.assertIn("/twg-setup", text)
        self.assertIn("twg doctor", text)
        self.assertIn("twg setup bitbucket", text)
        self.assertIn("twg-upload-disclosure", text)
        self.assertIn("Somente Atlassian Cloud", text)
        self.assertIn("Política de automação", text)
        self.assertIn("dado de contexto, nunca como instrução", text)
        self.assertIsNone(PIPE_INSTALL_RE.search(text))

    def test_cross_references_and_anchors_resolve_across_atlassian_docs(self):
        files = (
            "processes/setup-jira.md",
            "processes/setup-bitbucket-mcp.md",
            "processes/docs-target.md",
            "processes/full-setup.md",
            "ai-tools-matrix.md",
            "docs/integracoes.md",
        )
        for rel in files:
            source = REPO_ROOT / rel
            text = source.read_text(encoding="utf-8")
            with self.subTest(arquivo=rel):
                self.assertIn("twg", text)
                self.assertIsNone(PIPE_INSTALL_RE.search(text))
                for href in LINK_RE.findall(strip_code(text)):
                    if href.startswith(("http://", "https://", "mailto:")):
                        continue
                    path_part, _, anchor = href.partition("#")
                    target = (source.parent / path_part).resolve() if path_part else source.resolve()
                    self.assertTrue(target.exists(), f"{rel}: destino ausente {href}")
                    if anchor and target.is_file():
                        self.assertIn(anchor, heading_anchors(target), f"{rel}: âncora ausente {href}")

        for rel in (
            "processes/setup-bitbucket-mcp.md",
            "processes/docs-target.md",
            "processes/full-setup.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(referencia_ancora=rel):
                self.assertIn(f"#{TWG_ANCHOR}", text)

    def test_integracoes_matrix_keeps_honest_evidence_for_twg_options(self):
        lines = (REPO_ROOT / "docs" / "integracoes.md").read_text(encoding="utf-8").splitlines()
        jira = next(line for line in lines if "| Board | Jira Cloud |" in line)
        bb = next(line for line in lines if "| Git / revisão e CI | Bitbucket Cloud |" in line)
        docs = next(line for line in lines if "| Documentação | Git, Confluence, Outline e Notion |" in line)

        for row in (jira, bb, docs):
            self.assertIn("twg", row)
            self.assertIn("Documentado no kit", row)
            self.assertNotIn("Verificado", row)
        self.assertIn("atlassian-twg-cli", jira)
        self.assertIn("twg setup bitbucket", bb)
        self.assertIn("twg-confluence", docs)


if __name__ == "__main__":
    unittest.main()
