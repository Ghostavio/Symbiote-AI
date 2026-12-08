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

# Usa [^\]]* para não pular links cujo texto era código inline (removido por strip_code).
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
FENCE_RE = re.compile(r"```(?P<lang>[a-zA-Z0-9_-]*)\n(?P<body>.*?)```", re.DOTALL)
UNSAFE_GLAB_ARG_RE = re.compile(
    r'glab\s+mr\s+(?:create|note(?:\s+create)?)(?:[^;\n]|\\\n)*?(?:--title|--description|--message|-m)\s+"[^"\n]*(?:\[[^\]]+\]|<[^>]+>)[^"\n]*"'
)
UNSAFE_HEREDOC_RE = re.compile(r"<<-?\s*(?!['\"])[A-Za-z_][A-Za-z0-9_]*")
UNSAFE_CURL_HEADER_RE = re.compile(
    r'(?:-u\s+\S*(?:TOKEN|CREDENCIAL)|-H\s+["\'](?:Authorization|PRIVATE-TOKEN):[^\n"\']*\$)'
)
FORBIDDEN_SHELL_FLAGS_RE = re.compile(r"(?:^|\s)(?:-k|--insecure|--yes|--auto-merge|--trace|set\s+-x|curl\s+[^\n]*-v)\b")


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


def json_contains_token(obj, forbidden: set[str]) -> bool:
    if isinstance(obj, str):
        return obj in forbidden or any(tok in obj for tok in ("mcp-remote", "npx -y"))
    if isinstance(obj, list):
        if "npx" in obj and "-y" in obj:
            return True
        return any(json_contains_token(item, forbidden) for item in obj)
    if isinstance(obj, dict):
        return any(json_contains_token(val, forbidden) for val in obj.values())
    return False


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

    def test_bitbucket_setup_uses_rovo_v2_oauth_agent_interface_scopes_and_published_tools(self):
        text = (REPO_ROOT / "processes" / "setup-bitbucket-mcp.md").read_text(encoding="utf-8")
        self.assertNotIn("mcp-remote", text)
        self.assertNotIn("npx -y", text)
        # Nomes agrupados antigos e endpoint obsoleto não podem voltar.
        for legacy in ("bitbucketPullRequest", "bitbucketPipelines", "bitbucketRepoContent", "GET /2.0/workspaces"):
            self.assertNotIn(legacy, text)

        for expected in (
            "Bitbucket Cloud",
            "Bitbucket Data Center / Server",
            "10.5+",
            "https://mcp.atlassian.com/v2/mcp",
            "Atlassian Administration → Connectors → Atlassian MCP server",
            "OAuth 2.1",
            "read:bitbucket:agent-interface",
            "write:bitbucket:agent-interface",
            "read_bitbucket",
            "write_bitbucket",
            "discover",
            "executeRead",
            "executeWrite",
            "listBitbucketWorkspaces",
            "listBitbucketRepositories",
            "getBitbucketRepoFileContent",
            "getBitbucketRepoPullRequestDiff",
            "createBitbucketRepoPullRequest",
            "mergeBitbucketRepoPullRequest",
            "listBitbucketRepoPipelines",
            "runBitbucketRepoPipeline",
            "GET /2.0/user/workspaces",
            "Aprovar PR ou MR também fica só com a pessoa",
            "read:workspace:bitbucket",
            "IFS= read -rs TOK",
            "curl -v",
            "~/.claude.json",
            "~/.codex/config.toml",
            "~/.gemini/config/mcp_config.json",
            "~/.gemini/settings.json",
            "~/.cursor/mcp.json",
            ".vscode/mcp.json",
            "O que este setup garante e o que não garante",
        ):
            with self.subTest(trecho=expected):
                self.assertIn(expected, text)

        # Comandos Claude Code e Codex usam o endpoint v2.
        bash_blocks = fenced_blocks(text, "bash")
        self.assertTrue(any("claude mcp add --transport http atlassian-bitbucket https://mcp.atlassian.com/v2/mcp" in b for b in bash_blocks))
        self.assertTrue(any("codex mcp add atlassian-bitbucket --url https://mcp.atlassian.com/v2/mcp" in b for b in bash_blocks))

        parsed = [json.loads(block) for block in fenced_blocks(text, "json")]
        for cfg in parsed:
            self.assertFalse(json_contains_token(cfg, {"mcp-remote"}), cfg)

        # Esquemas HTTP nativos (OAuth 2.1 padrão + alternativas de API token por cliente).
        self.assertIn({"mcpServers": {"atlassian-bitbucket": {"serverUrl": "https://mcp.atlassian.com/v2/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"atlassian-bitbucket": {"httpUrl": "https://mcp.atlassian.com/v2/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"atlassian-bitbucket": {"url": "https://mcp.atlassian.com/v2/mcp"}}}, parsed)
        self.assertIn({"servers": {"atlassian-bitbucket": {"type": "http", "url": "https://mcp.atlassian.com/v2/mcp"}}}, parsed)
        self.assertTrue(
            any(
                cfg.get("mcpServers", {}).get("atlassian-bitbucket", {}).get("type") == "http"
                and cfg["mcpServers"]["atlassian-bitbucket"].get("url") == "https://mcp.atlassian.com/v2/mcp"
                for cfg in parsed
            )
        )
        # Cursor usa ${env:NOME} no cabeçalho de token.
        self.assertTrue(
            any(
                cfg.get("mcpServers", {}).get("atlassian-bitbucket", {}).get("headers", {}).get("Authorization")
                == "Basic ${env:ATLASSIAN_MCP_BASIC_AUTH}"
                for cfg in parsed
            )
        )
        # VS Code usa inputs secretos com password=true.
        self.assertTrue(
            any(
                cfg.get("servers", {}).get("atlassian-bitbucket", {}).get("headers", {}).get("Authorization")
                == "Basic ${input:atlassianMcpBasicAuth}"
                and any(inp.get("password") is True for inp in cfg.get("inputs", []))
                for cfg in parsed
            )
        )

    def test_gitlab_setup_documents_saas_and_self_managed_versions_and_modern_commands(self):
        text = (REPO_ROOT / "processes" / "setup-gitlab-mcp.md").read_text(encoding="utf-8")
        self.assertNotIn("mcp-remote", text)
        self.assertNotIn("npx -y", text)
        for obsolete in ("toolset `ci_cd`", "merge_requests/:iid/changes", "glab mr note <iid> --message"):
            self.assertNotIn(obsolete, text)

        for expected in (
            "GitLab.com (SaaS)",
            "GitLab Self-Managed / Dedicated",
            "https://gitlab.com/api/v4/mcp",
            "https://<seu-gitlab>/api/v4/mcp",
            "18.6",
            "19.2",
            "19.5",
            "OAuth 2.0 Dynamic Client Registration",
            "403 Forbidden",
            "glab auth login --hostname <seu-gitlab>",
            "glab mr diff",
            "glab mr create",
            "glab mr note create <iid> -m",
            "glab ci status",
            "glab ci trace",
            "get_merge_request",
            "save_merge_request",
            "save_note",
            "toolset `core`",
            "save_merge_request_review",
            "accept_merge_request",
            "get_pipeline",
            "toolset `ci`",
            ".../diffs",
            "/api/v4/user",
            "Aprovar PR ou MR também fica só com a pessoa",
            "PRIVATE-TOKEN",
            "curl -v",
            "~/.gemini/config/mcp_config.json",
            "~/.gemini/settings.json",
            ".cursor/mcp.json",
            ".vscode/mcp.json",
            "O que este setup garante e o que não garante",
        ):
            with self.subTest(trecho=expected):
                self.assertIn(expected, text)

        # Comandos de leitura do glab não incluem glab ci view (TUI interativa com ações de escrita).
        bash_blocks = fenced_blocks(text, "bash")
        self.assertTrue(any("claude mcp add --transport http gitlab https://gitlab.com/api/v4/mcp" in b for b in bash_blocks))
        self.assertTrue(any("codex mcp add gitlab --url https://gitlab.com/api/v4/mcp" in b for b in bash_blocks))
        self.assertFalse(any("glab ci view" in b for b in bash_blocks))

        parsed = [json.loads(block) for block in fenced_blocks(text, "json")]
        for cfg in parsed:
            self.assertFalse(json_contains_token(cfg, {"mcp-remote"}), cfg)
        self.assertIn({"mcpServers": {"gitlab": {"serverUrl": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"gitlab": {"httpUrl": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"mcpServers": {"gitlab": {"url": "https://gitlab.com/api/v4/mcp"}}}, parsed)
        self.assertIn({"servers": {"gitlab": {"type": "http", "url": "https://gitlab.com/api/v4/mcp"}}}, parsed)

    def test_shell_blocks_enforce_security_invariants_block_by_block(self):
        for rel in (
            "processes/setup-bitbucket-mcp.md",
            "processes/setup-gitlab-mcp.md",
            "ai-tools-matrix.md",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(arquivo=rel):
                self.assertIsNone(UNSAFE_GLAB_ARG_RE.search(text), f"{rel}: comando glab inseguro")

            for idx, block in enumerate(fenced_blocks(text, "bash")):
                with self.subTest(arquivo=rel, bloco=idx):
                    self.assertIsNone(
                        UNSAFE_HEREDOC_RE.search(block),
                        f"{rel} bloco {idx}: heredoc sem delimitador entre aspas",
                    )
                    self.assertIsNone(
                        FORBIDDEN_SHELL_FLAGS_RE.search(block),
                        f"{rel} bloco {idx}: flag insegura (-k/--yes/--auto-merge/--trace/set -x/curl -v)",
                    )
                    if "exit 1" in block:
                        stripped = block.strip()
                        self.assertTrue(
                            stripped.startswith("(") and stripped.endswith(")"),
                            f"{rel} bloco {idx}: exit 1 fora de subshell ( ... )",
                        )
                    if "curl " in block:
                        self.assertIsNone(
                            UNSAFE_CURL_HEADER_RE.search(block),
                            f"{rel} bloco {idx}: credencial exposta nos argumentos do curl",
                        )
                        self.assertIn("-H @-", block, f"{rel} bloco {idx}: curl autenticado deve usar -H @-")
                        self.assertIn(
                            "[[:space:]]",
                            block,
                            f"{rel} bloco {idx}: curl autenticado deve validar vazio/espaço/CR/LF",
                        )
                    if "PAYLOAD=" in block:
                        self.assertIn("|| exit 1", block, f"{rel} bloco {idx}: PAYLOAD deve abortar se python3 falhar")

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
        self.assertIn("OAuth 2.1", bb)
        self.assertIn("read:bitbucket:agent-interface", bb)
        self.assertIn("listBitbucketRepositories", bb)
        self.assertIn("Documentado no kit", bb)
        self.assertNotIn("Verificado", bb)
        self.assertIn("Data Center", bb)

        self.assertIn("../processes/setup-gitlab-mcp.md", gl_saas)
        self.assertIn("toolset `ci`", gl_saas)
        self.assertIn("Documentado no kit", gl_saas)
        self.assertNotIn("Verificado", gl_saas)

        self.assertIn("../processes/setup-gitlab-mcp.md", gl_sm)
        self.assertIn("18.6", gl_sm)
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

    def test_all_git_host_doc_links_and_anchors_resolve_including_inline_code_labels(self):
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
        found_matrix_anchors: set[str] = set()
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
                        if target.name == "ai-tools-matrix.md":
                            found_matrix_anchors.add(anchor)

        # Garante que as duas âncoras novas (cujos textos estão em código inline) foram realmente verificadas.
        self.assertIn("mapeamento-de-tool-calls--bitbucket-cloud-atlassian-rovo-mcp-e-rest", found_matrix_anchors)
        self.assertIn("mapeamento-de-tool-calls--gitlab-mcp-oficial-glab-e-rest", found_matrix_anchors)


if __name__ == "__main__":
    unittest.main()
