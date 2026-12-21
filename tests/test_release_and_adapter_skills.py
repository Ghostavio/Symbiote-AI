"""Tests for generic adapter files.skills link portability and release version validation."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import tempfile
import time
import unicodedata
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from test_validate_kit import create_minimal_valid_repo  # noqa: E402

REPO_ROOT = TESTS_DIR.parent
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate-kit.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_kit_release", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


validator = load_validator()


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
    prev_version: str | None = "0.5.0",
    *,
    with_kit_marker: bool = True,
) -> None:
    tag = f"v{version}"
    if with_kit_marker:
        (root / "scripts").mkdir(parents=True, exist_ok=True)
        (root / "scripts" / "install-manifest.json").write_text('{"version": 1}\n', encoding="utf-8")

    if prev_version is not None:
        prev_tag = f"v{prev_version}"
        changelog_body = (
            "# Changelog\n\n"
            "## [Não lançado]\n\n"
            f"## [{version}] — 2026-12-20\n\n"
            "### Adicionado\n"
            "- Algo novo.\n\n"
            f"## [{prev_version}] — 2026-12-01\n\n"
            "### Adicionado\n"
            "- Versão anterior.\n\n"
            f"[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/{tag}...HEAD\n"
            f"[{version}]: https://github.com/Ghostavio/Symbiote-AI/compare/{prev_tag}...{tag}\n"
        )
    else:
        changelog_body = (
            "# Changelog\n\n"
            "## [Não lançado]\n\n"
            f"## [{version}] — 2026-12-20\n\n"
            "### Adicionado\n"
            "- Primeira versão.\n\n"
            f"[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/{tag}...HEAD\n"
            f"[{version}]: https://github.com/Ghostavio/Symbiote-AI/releases/tag/{tag}\n"
        )
    (root / "CHANGELOG.md").write_text(changelog_body, encoding="utf-8")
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
        f"curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/{tag}/install.sh | sh -s -- /caminho/do/projeto\n"
        "```\n",
        encoding="utf-8",
    )
    (root / "README.en.md").write_text(
        "# Symbiote-AI\n\n"
        "```bash\n"
        f"curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/{tag}/install.sh | sh -s -- /path/to/project\n"
        "```\n",
        encoding="utf-8",
    )


class AdapterSkillPortabilityTests(unittest.TestCase):
    def test_rejects_inline_non_parent_and_root_relative_local_links_without_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "# Skill A\n\n"
                        "Veja [Skill B](../sample-b/SKILL.md), [convenções](../../conventions.md#regras), "
                        "[raiz](/docs/guia.md), [subpasta](references/x.md) e [local](x.md).\n"
                    ),
                    "sample-b": (
                        '---\nname: sample-b\ndescription: "Skill B"\n---\n\n'
                        "# Skill B\n\n"
                        "Referência por nome `sample-a`, [seção interna](#skill-b) e "
                        "[docs externos](https://example.com/docs).\n"
                    ),
                },
            )
            errors = validator.validate_repo(root)
            joined = "\n".join(errors)
            for target in (
                "../sample-b/SKILL.md",
                "../../conventions.md#regras",
                "/docs/guia.md",
                "references/x.md",
                "x.md",
            ):
                self.assertIn(
                    f"adapters/stacks/sample/skills/sample-a/SKILL.md: local link '{target}' "
                    "breaks when copied to processes/sample-a.md",
                    joined,
                )
            self.assertNotIn("root-relative link '/docs/guia.md'", joined)
            self.assertNotIn("sample-b/SKILL.md:", joined)

    def test_rejects_reference_angle_bracket_titled_nested_and_html_local_links(self):
        cases = {
            "ref-full": "[Guia][manual]\n\n[manual]: ../../conventions.md\n",
            "ref-collapsed": "[manual][]\n\n[manual]: ../sample-b/SKILL.md\n",
            "ref-shortcut": "[manual]\n\n[manual]: references/guia.md\n",
            "angle-dest": "[Guia](<../../conventions.md>)\n",
            "single-quote-title": "[B](../sample-b/SKILL.md 'titulo')\n",
            "paren-title": "[B](../sample-b/SKILL.md (titulo))\n",
            "nested-bracket": "[a [b] c](../sample-b/SKILL.md)\n",
            "html-anchor": '<a href="../sample-b/SKILL.md">Skill B</a>\n',
            "html-img": '<img src="../../conventions.md" alt="doc" />\n',
        }
        for case_name, snippet in cases.items():
            with self.subTest(case=case_name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                create_minimal_valid_repo(root)
                create_adapter_with_skills(
                    root,
                    {
                        "sample-a": (
                            '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                            f"# Skill A\n\n{snippet}"
                        ),
                        "sample-b": '---\nname: sample-b\ndescription: "Skill B"\n---\n\n# Skill B\n',
                    },
                )
                errors = validator.validate_adapters(root)
                self.assertEqual(len(errors), 1, f"{case_name}: {errors}")
                self.assertIn("breaks when copied to processes/sample-a.md", errors[0])

    def test_allows_code_blocks_in_lists_longer_fences_and_indented_code_but_catches_real_link_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            valid_body = (
                '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                "# Skill A\n\n"
                "Use `sample-b` ou veja [detalhes](#detalhes), [spec](https://example.com) e "
                "[ext][ext-ref].\n\n"
                "[ext-ref]: https://example.com/guide\n\n"
                "Não use `[x](../sample-b/SKILL.md)` nem ``[y](../../conventions.md)``.\n\n"
                "1. Exemplo cercado recuado dentro de lista com fechamento maior:\n\n"
                "   ```markdown\n"
                "   [Guia](../../conventions.md)\n"
                "   ````\n\n"
                "- ```md\n"
                "  [Exemplo na mesma linha da lista](../../conventions.md)\n"
                "  ```\n\n"
                "Parágrafo antes de bloco indentado com quatro espaços:\n\n"
                "    [Bloco](../sample-b/SKILL.md)\n\n"
                "<!-- [Comentado](../sample-b/SKILL.md) -->\n\n"
                "## Detalhes\n"
            )
            create_adapter_with_skills(
                root,
                {
                    "sample-a": valid_body,
                    "sample-b": '---\nname: sample-b\ndescription: "Skill B"\n---\n\n# Skill B\n',
                },
            )
            self.assertEqual(validator.validate_adapters(root), [])
            self.assertEqual(validator.validate_repo(root), [])

            # A real local link after the indented/list code blocks must still fail.
            skill_a = root / "adapters" / "stacks" / "sample" / "skills" / "sample-a" / "SKILL.md"
            skill_a.write_text(valid_body + "\nVeja [real](../../conventions.md).\n", encoding="utf-8")
            errors = validator.validate_adapters(root)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn("local link '../../conventions.md'", errors[0])

    def test_inline_unclosed_html_comment_does_not_swallow_links_wrappers_or_headings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)

            wrapper = root / ".claude" / "skills" / "demo" / "SKILL.md"
            wrapper.write_text(
                '---\nname: demo\ndescription: "Demo process"\n---\n\n'
                "Use `<!--` para abrir um comentário.\n\n"
                "Siga [processes/demo.md](../../../processes/demo.md).\n",
                encoding="utf-8",
            )
            self.assertEqual(validator.validate_wrappers(root), [])

            doc = root / "docs" / "guide.md"
            doc.parent.mkdir(parents=True, exist_ok=True)
            for snippet in (
                "Use `<!--` aqui e veja [quebrado](nao-existe.md).\n",
                "Use `<!--` numa linha\ne `-->` na outra com [quebrado](nao-existe.md) no meio.\n",
                "Texto literal <!-- sem fechar e [quebrado](nao-existe.md).\n",
            ):
                with self.subTest(snippet=snippet):
                    doc.write_text(f"# Guia\n\n{snippet}", encoding="utf-8")
                    errors = "\n".join(validator.validate_links(root))
                    self.assertIn("broken local link 'nao-existe.md'", errors)

            readme_sample = "# Repo\n\nUse `<!--` antes dos títulos.\n\n## Um\n\n## Dois\n"
            self.assertEqual(validator._count_h2_headings(readme_sample), 2)

    def test_code_block_stripping_handles_list_continuation_interrupted_fence_and_inner_fence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)

            # 4-space paragraph inside a list item after 2- or 3-space continuation is NOT code.
            for cont_spaces in ("  ", "   "):
                with self.subTest(cont_spaces=len(cont_spaces)):
                    create_adapter_with_skills(
                        root,
                        {
                            "sample-a": (
                                '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                                "- item principal\n"
                                f"{cont_spaces}continuação do item\n\n"
                                "    parágrafo interno com [quebrado](../../conventions.md)\n"
                            ),
                        },
                    )
                    errors = validator.validate_adapters(root)
                    self.assertEqual(len(errors), 1, errors)
                    self.assertIn("local link '../../conventions.md'", errors[0])

            # Fence opened inside a list item ends when the next list item starts.
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "- ```md\n"
                        "  [exemplo](../sample-b/SKILL.md)\n"
                        "- [real](../../conventions.md)\n"
                    ),
                    "sample-b": '---\nname: sample-b\ndescription: "Skill B"\n---\n\n# Skill B\n',
                },
            )
            errors = validator.validate_adapters(root)
            self.assertEqual(len(errors), 1, errors)
            self.assertIn("local link '../../conventions.md'", errors[0])

            # Inner 4-space indented fence of same length must NOT close outer fence at col 0.
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "```md\n"
                        "    ```\n"
                        "    [exemplo](../sample-b/SKILL.md)\n"
                        "```\n"
                    ),
                    "sample-b": '---\nname: sample-b\ndescription: "Skill B"\n---\n\n# Skill B\n',
                },
            )
            self.assertEqual(validator.validate_adapters(root), [])

    def test_link_and_html_extractors_stay_linear_on_adversarial_inputs(self):
        payload = "](" * 5000 + "\n" + "<a" * 5000
        start = time.monotonic()
        links = validator.extract_adapter_skill_local_links(payload)
        elapsed = time.monotonic() - start
        self.assertEqual(links, [])
        self.assertLess(elapsed, 1.0)

    def test_allows_prose_colon_lines_external_schemes_protocol_relative_and_data_src(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_adapter_with_skills(
                root,
                {
                    "sample-a": (
                        '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                        "# Skill A\n\n"
                        "[Importante]: rode os testes antes.\n\n"
                        "Veja [FTP](ftp://files.example.com/a), [IDE](vscode://file/tmp/a) e "
                        "[CDN](//cdn.example.com/script.js).\n\n"
                        '<img src="data:image/png;base64,AAAA" data-src="foo.png" alt="ok" />\n'
                    ),
                },
            )
            self.assertEqual(validator.validate_adapters(root), [])

            # file:// and real src attributes must still be rejected.
            skill_a = root / "adapters" / "stacks" / "sample" / "skills" / "sample-a" / "SKILL.md"
            skill_a.write_text(
                '---\nname: sample-a\ndescription: "Skill A"\n---\n\n'
                '[local](file:///etc/passwd) <img src="foo.png" />\n',
                encoding="utf-8",
            )
            errors = validator.validate_adapters(root)
            self.assertEqual(len(errors), 2, errors)


class ReleaseVersionValidationTests(unittest.TestCase):
    def test_real_repository_passes_release_version_validation(self):
        self.assertEqual(validator.validate_release_version(REPO_ROOT), [])
        changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        latest = validator.CHANGELOG_RELEASE_RE.findall(changelog)[0]
        self.assertEqual(validator.validate_release_version(REPO_ROOT, release_tag=f"v{latest}"), [])

    def test_minimal_repo_without_kit_marker_skips_automatic_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_repo(root), [])

    def test_target_project_with_own_install_sh_and_plugin_skips_auto_but_runs_with_explicit_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            (root / "install.sh").write_text("#!/bin/sh\necho custom project installer\n", encoding="utf-8")
            (root / ".claude-plugin").mkdir()
            (root / ".claude-plugin" / "plugin.json").write_text(
                '{"name": "other", "version": "1.0.0"}',
                encoding="utf-8",
            )
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_repo(root), [])

            explicit_errors = validator.validate_release_version(root, release_tag="v0.6.0")
            self.assertIn("CHANGELOG.md: missing required release file", "\n".join(explicit_errors))

    def test_consistent_release_passes_for_compare_and_initial_tag_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_release_files(root, version="0.6.0", prev_version="0.5.0")
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_release_version(root, release_tag="v0.6.0"), [])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_minimal_valid_repo(root)
            create_release_files(root, version="0.1.0", prev_version=None)
            self.assertEqual(validator.validate_release_version(root), [])
            self.assertEqual(validator.validate_release_version(root, release_tag="v0.1.0"), [])

            # First release must reject self-comparison (v0.1.0...v0.1.0).
            changelog_path = root / "CHANGELOG.md"
            changelog_path.write_text(
                changelog_path.read_text(encoding="utf-8").replace(
                    "releases/tag/v0.1.0", "compare/v0.1.0...v0.1.0"
                ),
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("CHANGELOG.md: reference link '[0.1.0]' points to", errors)

            # Decomposed Unicode (NFD) in '## [Não lançado]' and its link definition must pass.
            create_release_files(root, version="0.1.0", prev_version=None)
            nfd_changelog = unicodedata.normalize("NFD", changelog_path.read_text(encoding="utf-8"))
            changelog_path.write_text(nfd_changelog, encoding="utf-8")
            self.assertEqual(validator.validate_release_version(root), [])

    def test_rejects_invalid_release_tag_format_including_trailing_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")
            for bad_tag in ("0.6.0", "main", "v0.6", "v0.6.0-rc1", "v06.0.0", "v0.6.0\n"):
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

    def test_changelog_crlf_duplicate_defs_missing_unreleased_and_wrong_prev_compare(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0", prev_version="0.5.0")
            changelog_path = root / "CHANGELOG.md"
            crlf_text = changelog_path.read_text(encoding="utf-8").replace("\n", "\r\n")
            changelog_path.write_bytes(crlf_text.encode("utf-8"))
            self.assertEqual(validator.validate_release_version(root), [])

            # Wrong previous tag and self-compare must both fail.
            for bad_compare in ("compare/v0.4.0...v0.6.0", "compare/v0.6.0...v0.6.0"):
                with self.subTest(bad_compare=bad_compare):
                    changelog_path.write_text(
                        crlf_text.replace("compare/v0.5.0...v0.6.0", bad_compare),
                        encoding="utf-8",
                    )
                    errors = validator.validate_release_version(root)
                    self.assertIn("CHANGELOG.md: reference link '[0.6.0]' points to", "\n".join(errors))

            # Duplicate reference definitions (bad first def masking valid second) must fail.
            changelog_path.write_text(
                "# Changelog\n\n## [Não lançado]\n\n## [0.6.0] — 2026-12-20\n\n"
                "## [0.5.0] — 2026-12-01\n\n"
                "[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...HEAD\n"
                "[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.6.0...HEAD\n"
                "[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.4.0...v0.4.0\n"
                "[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...v0.6.0\n",
                encoding="utf-8",
            )
            dup_errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("CHANGELOG.md: duplicate '[Não lançado]' reference link definition", dup_errors)
            self.assertIn("CHANGELOG.md: duplicate reference link definition for '[0.6.0]'", dup_errors)

            # Duplicate version heading must not restore self-compare acceptance.
            changelog_path.write_text(
                "# Changelog\n\n## [Não lançado]\n\n"
                "## [0.6.0] — 2026-12-20\n\n## [0.6.0] — 2026-12-19\n\n## [0.5.0] — 2026-12-01\n\n"
                "[Não lançado]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.6.0...HEAD\n"
                "[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.6.0...v0.6.0\n",
                encoding="utf-8",
            )
            dup_heading_errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("CHANGELOG.md: duplicate release heading '## [0.6.0]'", dup_heading_errors)
            self.assertIn(
                "CHANGELOG.md: reference link '[0.6.0]' points to "
                "'https://github.com/Ghostavio/Symbiote-AI/compare/v0.6.0...v0.6.0', "
                "expected 'https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...v0.6.0'",
                dup_heading_errors,
            )

            # Removing both '## [Não lançado]' heading and its link must fail.
            changelog_path.write_text(
                "# Changelog\n\n## [0.6.0] — 2026-12-20\n\n## [0.5.0] — 2026-12-01\n\n"
                "[0.6.0]: https://github.com/Ghostavio/Symbiote-AI/compare/v0.5.0...v0.6.0\n",
                encoding="utf-8",
            )
            missing_unreleased = "\n".join(validator.validate_release_version(root))
            self.assertIn("CHANGELOG.md: missing '## [Não lançado]' heading", missing_unreleased)
            self.assertIn("CHANGELOG.md: missing '[Não lançado]' comparison link", missing_unreleased)

    def test_detects_install_sh_duplicate_or_single_quoted_default_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")

            # Second assignment with single quotes, readonly, or compound command must fail.
            for second_line in (
                "DEFAULT_VERSION='v9.9.10'",
                "readonly DEFAULT_VERSION=v9.9.10",
                "true; DEFAULT_VERSION=v9.9.10",
            ):
                with self.subTest(second_line=second_line):
                    (root / "install.sh").write_text(
                        f'#!/bin/sh\nDEFAULT_VERSION="v0.6.0"\n{second_line}\n',
                        encoding="utf-8",
                    )
                    errors = "\n".join(validator.validate_release_version(root))
                    self.assertIn("install.sh: multiple DEFAULT_VERSION assignments found", errors)

            # Single-quoted or trailing-comment assignment must fail with standalone-assignment error.
            for non_canonical in ("DEFAULT_VERSION='v0.6.0'", 'DEFAULT_VERSION="v0.6.0" # comentário'):
                with self.subTest(non_canonical=non_canonical):
                    (root / "install.sh").write_text(f"#!/bin/sh\n{non_canonical}\n", encoding="utf-8")
                    errors = "\n".join(validator.validate_release_version(root))
                    self.assertIn(
                        "install.sh: DEFAULT_VERSION must be a standalone double-quoted assignment",
                        errors,
                    )

            # Commented-out DEFAULT_VERSION= line must not count as a duplicate assignment.
            (root / "install.sh").write_text(
                '#!/bin/sh\n# DEFAULT_VERSION="v9.9.10"\nDEFAULT_VERSION="v0.6.0"\n',
                encoding="utf-8",
            )
            self.assertEqual(validator.validate_release_version(root), [])

    def test_detects_broken_or_missing_readme_install_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")

            # Broken .bak path in PT README and missing curl -fsSL in EN README.
            (root / "README.md").write_text(
                "# Symbiote-AI\n\n"
                "```bash\n"
                "curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh.bak | sh\n"
                "```\n",
                encoding="utf-8",
            )
            (root / "README.en.md").write_text(
                "# Symbiote-AI\n\n"
                "```bash\n"
                "https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh\n"
                "```\n",
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("README.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)
            self.assertIn("README.en.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)

            # Newline before '| sh' and commented-out install command must both fail.
            (root / "README.md").write_text(
                "# Symbiote-AI\n\n"
                "```bash\n"
                "curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh\n"
                "| sh\n"
                "```\n",
                encoding="utf-8",
            )
            (root / "README.en.md").write_text(
                "# Symbiote-AI\n\n"
                "```bash\n"
                "# curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh\n"
                "```\n",
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("README.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)
            self.assertIn("README.en.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)

            # README completely without install command must fail.
            (root / "README.md").write_text("# Symbiote-AI\n", encoding="utf-8")
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("README.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)

            # End-of-token anchor after '| sh' must reject '| shell'.
            create_release_files(root, version="0.6.0")
            (root / "README.md").write_text(
                "# Symbiote-AI\n\n```bash\n"
                "curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | shell\n"
                "```\n",
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("README.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)

            # Valid command alongside a second http:// or foreign-host curl | sh line must fail.
            for bad_extra in (
                "curl -fsSL http://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh",
                "curl -fsSL https://evil.example/v0.6.0/install.sh | sh",
            ):
                with self.subTest(bad_extra=bad_extra):
                    create_release_files(root, version="0.6.0")
                    (root / "README.md").write_text(
                        "# Symbiote-AI\n\n```bash\n"
                        "curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh\n"
                        f"{bad_extra}\n"
                        "```\n",
                        encoding="utf-8",
                    )
                    errors = "\n".join(validator.validate_release_version(root))
                    self.assertIn("README.md: invalid 'curl ... | sh' install command", errors)

            # Valid command hidden in HTML comment must not mask a broken visible install command.
            create_release_files(root, version="0.6.0")
            (root / "README.md").write_text(
                "# Symbiote-AI\n\n"
                "<!-- curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh -->\n\n"
                "```bash\n"
                "curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh.bak | sh\n"
                "```\n",
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn("README.md: missing valid one-line install.sh command pointing to 'v0.6.0'", errors)
            self.assertIn("README.md: invalid 'curl ... | sh' install command", errors)

    def test_detects_marketplace_source_repo_and_multiple_plugins_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_release_files(root, version="0.6.0")
            marketplace_path = root / ".claude-plugin" / "marketplace.json"

            # Wrong repo or wrong source type.
            for bad_source in (
                {"source": "github", "repo": "other/repo", "ref": "v0.6.0"},
                {"source": "git", "repo": "Ghostavio/Symbiote-AI", "ref": "v0.6.0"},
            ):
                with self.subTest(bad_source=bad_source):
                    marketplace_path.write_text(
                        json.dumps(
                            {
                                "name": "symbiote-ai",
                                "owner": {"name": "Symbiote-AI"},
                                "plugins": [{"name": "symbiote-ai", "source": bad_source}],
                            }
                        ),
                        encoding="utf-8",
                    )
                    errors = "\n".join(validator.validate_release_version(root))
                    self.assertIn(
                        ".claude-plugin/marketplace.json: plugins[0].source must target github 'Ghostavio/Symbiote-AI'",
                        errors,
                    )

            # Two plugins in marketplace.
            marketplace_path.write_text(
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
                                    "ref": "v0.6.0",
                                },
                            },
                            {"name": "extra", "source": {}},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            errors = "\n".join(validator.validate_release_version(root))
            self.assertIn(
                ".claude-plugin/marketplace.json: expected a single plugin object in 'plugins'",
                errors,
            )

    def test_rejects_symlinks_on_all_release_artifacts(self):
        for rel_path in (
            "CHANGELOG.md",
            "install.sh",
            ".claude-plugin/plugin.json",
            ".claude-plugin/marketplace.json",
            "README.md",
            "README.en.md",
        ):
            with self.subTest(rel_path=rel_path), tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as ext:
                root = Path(tmp)
                create_release_files(root, version="0.6.0")
                target = root / rel_path
                ext_file = Path(ext) / target.name
                ext_file.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
                target.unlink()
                target.symlink_to(ext_file)

                errors = "\n".join(validator.validate_release_version(root))
                self.assertIn(f"{rel_path}: symlinks are not allowed", errors)

    def test_reports_unreadable_non_utf8_release_files_without_traceback(self):
        for rel_path in ("CHANGELOG.md", ".claude-plugin/plugin.json"):
            with self.subTest(rel_path=rel_path), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                create_release_files(root, version="0.6.0")
                (root / rel_path).write_bytes(b"\xff\xfeinvalid-utf8")
                errors = "\n".join(validator.validate_release_version(root))
                self.assertIn(f"{rel_path}: unreadable UTF-8 text", errors)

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
