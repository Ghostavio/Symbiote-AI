"""Consistência, segurança e cobertura da integração Git, revisão e CI (Bitbucket Cloud e GitLab)."""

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
    spec = importlib.util.spec_from_file_location("install_kit_for_git_host_tests", INSTALLER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


installer = load_installer()

LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
FENCE_RE = re.compile(r"```(?P<lang>[a-zA-Z0-9_-]*)\n(?P<body>.*?)```", re.DOTALL)
UNSAFE_GLAB_ARG_RE = re.compile(
    r'glab\s+mr\s+(?:create|note)[^\n]*--(?:title|description|message)\s+"[^"\n]*(?:\[[^\]]+\]|<[^>]+>)[^"\n]*"'
)
UNSAFE_CURL_AUTH_RE = re.compile(
    r'curl[^\n]*(?:-u\s+\S*(?:TOKEN|CREDENCIAL)|-H\s+"(?:Authorization|PRIVATE-TOKEN):[^"\n]*\$(?:BITBUCKET|GITLAB|CREDENCIAL))'
)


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


class GitHostsSetupTests(unittest.TestCase):
    def test_setup_skills_exist_with_all_wrappers_and_install_manifest_coverage(self):
        manifest = installer.load_manifest(REPO_ROOT)
        agents = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        copilot = (REPO_ROOT / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            planned = {entry.path for entry in installer.build_plan(REPO_ROOT, Path(tmp), []).entries}

        for skill in ("setup-bitbucket-mcp", "setup-gitlab-mcp"):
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

    def test_bitbucket_setup_uses_native_http_schemas_cloud_scope_and_rovo_prerequisites(self):
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        self.assertNotIn("mcp-remote", text)
        self.assertNotIn("npx -y", text)

        for expected in (
            "Bitbucket Cloud",
            "Bitbucket Data Center / Server",
            "https://mcp.atlassian.com/v2/mcp",
            "organização Atlassian",
            "Scoped API Token",
            "Jira",
            "Confluence",
            "setup-jira.md",
            "docs-target.md",
            "bitbucketRepository",
            "bitbucketRepoContent",
            "bitbucketPullRequest",
            "bitbucketPipelines",
            "~/.claude.json",
            "~/.codex/config.toml",
            "~/.gemini/config/mcp_config.json",
            "~/.gemini/settings.json",
            "~/.cursor/mcp.json",
            ".vscode/mcp.json",
            "-H @-",
            "O que este setup garante e o que não garante",
        ):
            with self.subTest(trecho=expected):
                self.assertIn(expected, text)

        parsed = [json.loads(block) for block in fenced_blocks(text, "json")]
        self.assertGreaterEqual(len(parsed), 5)
        self.assertTrue(
            any(
                "mcpServers" in cfg
                and cfg["mcpServers"].get("atlassian-bitbucket", {}).get("serverUrl")
                == "https://mcp.atlassian.com/v2/mcp"
                for cfg in parsed
            )
        )
        self.assertTrue(
            any(
                "mcpServers" in cfg
                and cfg["mcpServers"].get("atlassian-bitbucket", {}).get("httpUrl")
                == "https://mcp.atlassian.com/v2/mcp"
                for cfg in parsed
            )
        )
        self.assertTrue(
            any(
                "servers" in cfg
                and cfg["servers"].get("atlassian-bitbucket", {}).get("type") == "http"
                and any(inp.get("password") is True for inp in cfg.get("inputs", []))
                for cfg in parsed
            )
        )

    def test_gitlab_setup_documents_saas_and_self_managed_separately_with_safe_fallbacks(self):
        text = (REPO_ROOT / "processes" / "setup-gitlab-mcp.md").read_text(encoding="utf-8")
        self.assertNotIn("mcp-remote", text)
        self.assertNotIn("npx -y", text)

        for expected in (
            "GitLab.com (SaaS)",
            "GitLab Self-Managed / Dedicated",
            "https://gitlab.com/api/v4/mcp",
            "https://<seu-gitlab>/api/v4/mcp",
            "OAuth 2.0 Dynamic Client Registration",
            "403 Forbidden",
            "glab auth login --hostname <seu-gitlab>",
            "glab mr diff",
            "glab mr create",
            "glab mr note",
            "glab ci status",
            "glab ci trace",
            "get_merge_request",
            "save_merge_request",
            "get_pipeline",
            "PRIVATE-TOKEN",
            "-H @-",
            "~/.gemini/config/mcp_config.json",
            "~/.gemini/settings.json",
            ".cursor/mcp.json",
            ".vscode/mcp.json",
            "O que este setup garante e o que não garante",
        ):
            with self.subTest(trecho=expected):
                self.assertIn(expected, text)

        parsed = [json.loads(block) for block in fenced_blocks(text, "json")]
        self.assertIn({"mcpServers": {"gitlab": {"serverUrl": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"gitlab": {"httpUrl": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"gitlab": {"url": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"servers": {"gitlab": {"type": "http", "url": "https://gitlab.com/api/v4/mcp"}}}, parsed)

    def test_security_invariants_for_cli_curl_and_untrusted_content(self):
        for rel in (
            "processes/setup-bitbucket-mcp.md",
            "processes/setup-gitlab-mcp.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(arquivo=rel):
                self.assertIsNone(UNSAFE_GLAB_ARG_RE.search(text), f"{rel}: comando glab inseguro")
                self.assertIsNone(UNSAFE_CURL_AUTH_RE.search(text), f"{rel}: credencial exposta em curl")

        for rel in (
            "processes/setup-bitbucket-mcp.md",
            "processes/setup-gitlab-mcp.md",
            "processes/phase-code-review.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8").replace("**", "")
            with self.subTest(arquivo=rel):
                self.assertRegex(text, r"dados de contexto,\s*nunca (?:como )?instruç")

    def test_docs_integracoes_separates_gitlab_editions_and_keeps_honest_evidence(self):
        lines = (REPO_ROOT / "docs" / "integracoes.md").read_text(encoding="utf-8").splitlines()
        bb = next(line for line in lines if "| Git / revisão e CI | Bitbucket Cloud |" in line)
        gl_saas = next(line for line in lines if "| Git / revisão e CI | GitLab.com (SaaS) |" in line)
        gl_sm = next(line for line in lines if "| Git / revisão e CI | GitLab Self-Managed / Dedicated |" in line)

        self.assertIn("../processes/setup-bitbucket-mcp.md", bb)
        self.assertIn("Documentado no kit", bb)
        self.assertNotIn("Verificado", bb)
        self.assertIn("Data Center", bb)

        self.assertIn("../processes/setup-gitlab-mcp.md", gl_saas)
        self.assertIn("Documentado no kit", gl_saas)
        self.assertNotIn("Verificado", gl_saas)

        self.assertIn("../processes/setup-gitlab-mcp.md", gl_sm)
        self.assertIn("Documentado no kit", gl_sm)
        self.assertNotIn("Verificado", gl_sm)

    def test_canonical_processes_and_readmes_integrate_git_hosts(self):
        for rel in (
            "processes/full-setup.md",
            "processes/integrar.md",
            "processes/simbiose.md",
            "processes/start-workflow.md",
            "processes/phase-code-review.md",
            "README.md",
            "README.en.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(arquivo=rel):
                self.assertIn("setup-bitbucket-mcp", text)
                self.assertIn("setup-gitlab-mcp", text)

        jira = (REPO_ROOT / "processes" / "setup-jira.md").read_text(encoding="utf-8")
        self.assertIn("setup-bitbucket-mcp.md", jira)

    def test_all_git_host_doc_links_and_anchors_resolve(self):
        checked_files = (
            "processes/setup-bitbucket-mcp.md",
            "processes/setup-gitlab-mcp.md",
            "processes/setup-jira.md",
            "processes/full-setup.md",
            "processes/integrar.md",
            "processes/simbiose.md",
            "processes/start-workflow.md",
            "processes/phase-code-review.md",
            "docs/integracoes.md",
            "ai-tools-matrix.md",
            "README.md",
            "README.en.md",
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
