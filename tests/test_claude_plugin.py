"""Conferências do plugin do Claude Code, que o kit distribui pelo próprio repositório.

O marketplace e o plugin ficam em `.claude-plugin/`, e a raiz do repositório é a
raiz do plugin. O plugin expõe só a skill de entrada, `simbiose`.
"""

import json
import os
from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = REPO_ROOT
PLUGIN_MANIFEST = REPO_ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE_MANIFEST = REPO_ROOT / ".claude-plugin" / "marketplace.json"
EXPOSED_SKILLS = {"simbiose"}
# Lugares que o Claude Code carrega sozinho da raiz de um plugin.
AUTOLOADED_AT_PLUGIN_ROOT = (
    "skills",
    "commands",
    "agents",
    "hooks",
    "output-styles",
    "workflows",
    "themes",
    "monitors",
    "bin",
    ".mcp.json",
    ".lsp.json",
    "SKILL.md",
    "settings.json",
)
MARKDOWN_LINK = re.compile(r"\]\(([^()\s]+)\)")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inside_repository(path):
    try:
        path.resolve().relative_to(REPO_ROOT.resolve())
    except ValueError:
        return False
    return True


def exposed_skill_folders():
    return [(PLUGIN_ROOT / entry).resolve() for entry in load_json(PLUGIN_MANIFEST)["skills"]]


class ClaudePluginTests(unittest.TestCase):
    def test_manifests_are_json_objects(self):
        for path in (PLUGIN_MANIFEST, MARKETPLACE_MANIFEST):
            with self.subTest(manifest=path.relative_to(REPO_ROOT).as_posix()):
                self.assertIsInstance(load_json(path), dict)

    def test_marketplace_lists_only_this_plugin(self):
        marketplace = load_json(MARKETPLACE_MANIFEST)
        plugin = load_json(PLUGIN_MANIFEST)
        self.assertIsInstance(marketplace.get("name"), str)
        self.assertTrue(marketplace["name"])
        self.assertIsInstance(marketplace.get("owner"), dict)
        self.assertIsInstance(marketplace["owner"].get("name"), str)
        self.assertTrue(marketplace["owner"]["name"])
        self.assertIsInstance(marketplace.get("plugins"), list)
        self.assertEqual(len(marketplace["plugins"]), 1, "o marketplace deve listar só o plugin do kit")
        entry = marketplace["plugins"][0]
        self.assertIsInstance(entry, dict)
        self.assertEqual(entry.get("name"), plugin.get("name"))

    def test_skills_are_existing_skill_folders_inside_the_repository(self):
        skills = load_json(PLUGIN_MANIFEST).get("skills")
        self.assertIsInstance(skills, list, "skills deve ser uma lista de pastas")
        self.assertTrue(skills)
        for entry in skills:
            with self.subTest(skill=entry):
                self.assertIsInstance(entry, str)
                self.assertTrue(entry.startswith("./"), "o caminho deve começar com ./")
                folder = PLUGIN_ROOT / entry
                self.assertTrue(inside_repository(folder), "o caminho deve ficar dentro do repositório")
                self.assertTrue(folder.is_dir(), "o caminho deve ser uma pasta")
                self.assertTrue((folder / "SKILL.md").is_file(), "a pasta deve ter um SKILL.md")

    def test_plugin_exposes_only_the_entry_skill(self):
        self.assertEqual({folder.name for folder in exposed_skill_folders()}, EXPOSED_SKILLS)

    def test_entry_skill_reaches_its_procedure_and_the_installer(self):
        wrapper = REPO_ROOT / ".claude" / "skills" / "simbiose" / "SKILL.md"
        links = [link.split("#", 1)[0] for link in MARKDOWN_LINK.findall(wrapper.read_text(encoding="utf-8"))]
        targets = [(wrapper.parent / link).resolve() for link in links if link and "://" not in link]
        self.assertIn((REPO_ROOT / "processes" / "simbiose.md").resolve(), targets)
        for target in targets:
            with self.subTest(target=os.path.relpath(target, REPO_ROOT)):
                self.assertTrue(inside_repository(target), "o link deve ficar dentro do repositório")
                self.assertTrue(target.is_file(), "o link deve apontar para um arquivo")
        for name in ("scripts/install-kit.py", "scripts/install-manifest.json"):
            with self.subTest(path=name):
                self.assertTrue((PLUGIN_ROOT / name).is_file())

    def test_plugin_root_has_nothing_claude_code_loads_on_its_own(self):
        for name in AUTOLOADED_AT_PLUGIN_ROOT:
            with self.subTest(path=name):
                self.assertFalse(
                    os.path.lexists(PLUGIN_ROOT / name),
                    f"{name} na raiz do repositório: a raiz do repositório é a raiz do plugin, "
                    "e o Claude Code carregaria isso para todos que instalaram o plugin",
                )


if __name__ == "__main__":
    unittest.main()
