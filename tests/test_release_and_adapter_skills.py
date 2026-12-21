"""Tests for generic adapter files.skills link portability and release version validation."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate-kit.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_kit_release", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


validator = load_validator()


def create_minimal_valid_repo(root: Path, process_name: str = "demo") -> None:
    (root / "processes").mkdir(parents=True)
    (root / ".claude" / "skills" / process_name).mkdir(parents=True)
    (root / ".agents" / "skills" / process_name).mkdir(parents=True)
    (root / ".cursor" / "rules").mkdir(parents=True)
    (root / ".github").mkdir(parents=True)

    (root / "processes" / f"{process_name}.md").write_text(
        f'---\nname: {process_name}\ndescription: "Demo procedure"\n---\n\n# Demo\n',
        encoding="utf-8",
    )
    wrapper = (
        f'---\nname: {process_name}\ndescription: "Demo procedure"\n---\n\n'
        f"Follow [`processes/{process_name}.md`](../../../processes/{process_name}.md).\n"
    )
    (root / ".claude" / "skills" / process_name / "SKILL.md").write_text(wrapper, encoding="utf-8")
    (root / ".agents" / "skills" / process_name / "SKILL.md").write_text(wrapper, encoding="utf-8")
    (root / ".cursor" / "rules" / f"{process_name}.mdc").write_text(
        f'---\ndescription: "Demo procedure"\n---\n\nFollow `processes/{process_name}.md`.\n',
        encoding="utf-8",
    )
    (root / "AGENTS.md").write_text(
        f"# Agents\n\n| `{process_name}` | [processes/{process_name}.md](processes/{process_name}.md) |\n",
        encoding="utf-8",
    )
    (root / "GEMINI.md").write_text(
        "# Gemini\n\nFollow [`AGENTS.md`](AGENTS.md).\n",
        encoding="utf-8",
    )
    (root / ".github" / "copilot-instructions.md").write_text(
        f"# Copilot\n\n| `{process_name}` | [processes/{process_name}.md](../processes/{process_name}.md) |\n",
        encoding="utf-8",
    )


def create_adapter_with_skills(root: Path, skills: dict[str, str]) -> Path:
    adapter_dir = root / "adapters" / "stacks" / "sample"
    adapter_dir.mkdir(parents=True, exist_ok=True)
    (adapter_dir / "conventions.md").write_text("# Sample\n", encoding="utf-8")
    (adapter_dir / "review-checks.md").write_text("# Checks\n", encoding="utf-8")
    skill_paths: list[str] = []
    for name, body in skills.items():
        skill_dir = adapter_dir / "skills" / name
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(body, encoding="utf-8")
        skill_paths.append(f"skills/{name}")
    (adapter_dir / "adapter.json").write_text(
        json.dumps(
            {
                "id": "sample",
                "name": "Sample",
                "category": "stack",
                "description": "Sample stack adapter",
                "detect": {"files": ["sample.toml"]},
                "files": {
                    "conventions": "conventions.md",
                    "review_checks": "review-checks.md",
                    "skills": skill_paths,
                },
            }
        ),
        encoding="utf-8",
    )
    return adapter_dir


def create_release_files(
    root: Path,
    version: str = "0.6.0",
    prev_version: str = "0.5.0",
    *,
    with_kit_marker: bool = True,
) -> None:
    tag = f"v{version}"
    prev_tag = f"v{prev_version}"
    if with_kit_marker:
        (root / "scripts").mkdir(parents=True, exist_ok=True)
        (root / "scripts" / "install-manifest.json").write_text('{"version": 1}\n', encoding="utf-8")
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n"
        "## [Não lançado]\n\n"
        f"## [{version}] — 2026-12-20\n\n"
        "### Adicionado\n"
        "- Algo novo.\n\n"
        f"## [{prev_version}] — 2026-12-01\n\n"
        "### Adicionado\n"
        "- Versão anterior.\n\n"
        f"[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/{tag}...HEAD\n"
        f"[{version}]: https://github.com/Ghostavio/Symbiote-AI/compare/{prev_tag}...{tag}\n",
        encoding="utf-8",
    )
    (root / "install.sh").write_text(
        f'#!/bin/sh\nDEFAULT_VERSION="{tag}"\n',
        encoding="utf-8",
    )
    plugin_dir = root / ".claude-plugin"
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps({"name": "symbiote-ai", "version": version}),
        encoding="utf-8",
    )
    (plugin_dir / "marketplace.json").write_text(
        json.dumps(
            {
                "name": "symbiote-ai",
                "owner": {"name": "Symbiote-AI"},
                "plugins": [
                    {
                        "name": "symbiote-ai",
                        "source": {
                            "source": "github",
                            "repo": "Ghostavio/Symbiote-AI",
                            "ref": tag,
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        "# Symbiote-AI\n\n"
        "```bash\n"
        f"curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/{tag}/install.sh | sh\n"
        "```\n",
        encoding="utf-8",
    )
    (root / "README.en.md").write_text(
        "# Symbiote-AI\n\n"
        "```bash\n"
        f"curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/{tag}/install.sh | sh\n"
        "```\n",
        encoding="utf-8",
    )


class AdapterSkillPortabilityTests(unittest.TestCase):
    def test_rejects_local_links_in_adapter_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "# Skill A\n\n"
                        "Veja [Skill B](../sample-b/SKILL.md) e [convenções](../../conventions.md#regras).\n"
                    ),
                    "sample-b": (
                        '---\nname: sample-b\ndescription: "Skill B"\n---\n\n'
                        "# Skill B\n\n"
                        "Referência por nome `sample-a`, [seção interna](#skill-b) e "
                        "[docs externos](https://example.com/docs).\n"
                    ),
                },
            )
            errors = validator.validate_adapters(root)
            joined = "\n".join(errors)
            self.assertIn(
                "adapters/stacks/sample/skills/sample-a/SKILL.md: local link '../sample-b/SKILL.md' "
                "breaks when coupled to processes/sample-a.md",
                joined,
            )
            self.assertIn(
                "adapters/stacks/sample/skills/sample-a/SKILL.md: local link '../../conventions.md#regras' "
                "breaks when coupled to processes/sample-a.md",
                joined,
            )
            self.assertNotIn("sample-b/SKILL.md:", joined)

    def test_allows_skill_names_anchors_external_urls_and_code_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "# Skill A\n\n"
                        "Use `sample-b` ou veja [detalhes](#detalhes) e [spec](https://example.com).\n\n"
                        "Não use `[x](../sample-b/SKILL.md)`.\n\n"
                        "```markdown\n[exemplo](../sample-b/SKILL.md)\n```\n\n"
                        "## Detalhes\n"
                    ),
                    "sample-b": (
                        '---\nname: sample-b\ndescription: "Skill B"\n---\n\n'
                        "# Skill B\n"
                    ),
                },
            )
            self.assertEqual(validator.validate_adapters(root), [])
            self.assertEqual(validator.validate_repo(root), [])


class ReleaseVersionValidationTests(unittest.TestCase):
    def test_real_repository_passes_release_version_validation(self):
        self.assertEqual(validator.validate_release_version(REPO_ROOT), [])
        changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        latest = validator.CHANGELOG_RELEASE_RE.findall(changelog)[0]
        self.assertEqual(validator.validate_release_version(REPO_ROOT, release_tag=f"v{latest}"), [])

    def test_minimal_repo_without_release_files_skips_automatic_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_repo(root), [])

    def test_consistent_release_passes_with_and_without_explicit_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_release_files(root, version="0.6.0", prev_version="0.5.0")
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_release_version(root, release_tag="v0.6.0"), [])

    def test_rejects_invalid_release_tag_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")
            for bad_tag in ("0.6.0", "main", "v0.6", "v0.6.0-rc1", "v06.0.0"):
                with self.subTest(tag=bad_tag):
                    errors = validator.validate_release_version(root, release_tag=bad_tag)
                    self.assertEqual(len(errors), 1)
                    self.assertIn("invalid version tag", errors[0])

    def test_reports_all_mismatched_release_files_in_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.5.0", prev_version="0.4.0")
            errors = validator.validate_release_version(root, release_tag="v0.6.0")
            joined = "\n".join(errors)
            self.assertIn("CHANGELOG.md: latest release is 'v0.5.0', expected 'v0.6.0'", joined)
            self.assertIn("CHANGELOG.md: [Não lançado] link compares from 'v0.5.0', expected 'v0.6.0'", joined)
            self.assertIn("CHANGELOG.md: missing reference link '[0.6.0]' pointing to 'v0.6.0'", joined)
            self.assertIn("install.sh: DEFAULT_VERSION is 'v0.5.0', expected 'v0.6.0'", joined)
            self.assertIn(".claude-plugin/plugin.json: version is '0.5.0', expected '0.6.0'", joined)
            self.assertIn(".claude-plugin/marketplace.json: plugins[0].source.ref is 'v0.5.0', expected 'v0.6.0'", joined)
            self.assertIn("README.md: install.sh URL points to 'v0.5.0', expected 'v0.6.0'", joined)
            self.assertIn("README.en.md: install.sh URL points to 'v0.5.0', expected 'v0.6.0'", joined)

    def test_detects_missing_unreleased_comparison_link_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as ext:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")
            (root / "CHANGELOG.md").write_text(
                "# Changelog\n\n## [Não lançado]\n\n## [0.6.0] — 2026-12-20\n\n"
                "[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...v0.6.0\n",
                encoding="utf-8",
            )
            ext_plugin = Path(ext) / "plugin.json"
            ext_plugin.write_text('{"version": "0.6.0"}', encoding="utf-8")
            (root / ".claude-plugin" / "plugin.json").unlink()
            (root / ".claude-plugin" / "plugin.json").symlink_to(ext_plugin)

            errors = validator.validate_release_version(root)
            joined = "\n".join(errors)
            self.assertIn("CHANGELOG.md: missing '[Não lançado]' comparison link", joined)
            self.assertIn(".claude-plugin/plugin.json: symlinks are not allowed", joined)

    def test_target_project_with_own_install_sh_skips_automatic_release_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            (root / "install.sh").write_text("#!/bin/sh\necho custom project installer\n", encoding="utf-8")
            (root / ".claude-plugin").mkdir()
            (root / ".claude-plugin" / "plugin.json").write_text('{"name": "other", "version": "1.0.0"}', encoding="utf-8")
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_repo(root), [])

    def test_accepts_crlf_changelog_and_rejects_wrong_previous_compare_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0", prev_version="0.5.0")
            changelog_path = root / "CHANGELOG.md"
            crlf_text = changelog_path.read_text(encoding="utf-8").replace("\n", "\r\n")
            changelog_path.write_bytes(crlf_text.encode("utf-8"))
            self.assertEqual(validator.validate_release_version(root), [])

            wrong_prev = crlf_text.replace("compare/v0.5.0...v0.6.0", "compare/v0.4.0...v0.6.0")
            changelog_path.write_bytes(wrong_prev.encode("utf-8"))
            errors = validator.validate_release_version(root)
            self.assertIn(
                "CHANGELOG.md: missing reference link '[0.6.0]' comparing 'v0.5.0...v0.6.0'",
                "\n".join(errors),
            )

    def test_cli_release_tag_flag_returns_zero_on_match_and_one_on_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_release_files(root, version="0.6.0", with_kit_marker=False)

            out_ok, err_ok = io.StringIO(), io.StringIO()
            with redirect_stdout(out_ok), redirect_stderr(err_ok):
                code_ok = validator.main(["--root", str(root), "--release-tag", "v0.6.0"])
            self.assertEqual(code_ok, 0, err_ok.getvalue())

            out_bad, err_bad = io.StringIO(), io.StringIO()
            with redirect_stdout(out_bad), redirect_stderr(err_bad):
                code_bad = validator.main(["--root", str(root), "--release-tag", "v0.7.0"])
            self.assertEqual(code_bad, 1)
            self.assertIn("install.sh: DEFAULT_VERSION is 'v0.6.0', expected 'v0.7.0'", err_bad.getvalue())


if __name__ == "__main__":
    unittest.main()
