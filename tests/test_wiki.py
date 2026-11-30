"""Testes do Wiki: o conferidor scripts/check-wiki.py e o workflow .github/workflows/wiki.yml."""

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKER_PATH = REPO_ROOT / "scripts" / "check-wiki.py"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "wiki.yml"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


checker = load_module("check_wiki_under_test", CHECKER_PATH)

REPO = "dono/projeto"
BASE = "https://github.com/dono/projeto"
MINIMAL_PAGES = {
    "Home.md": f"# Início\n\n- [Página]({BASE}/wiki/Pagina)\n",
    "Pagina.md": "# Página\n\nTexto.\n",
    "_Sidebar.md": f"- [Início]({BASE}/wiki)\n- [Página]({BASE}/wiki/Pagina)\n",
    "_Footer.md": "Rodapé.\n",
}


def write(base, rel, content):
    path = Path(base).joinpath(*rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return path


def make_kit(tmp, pages=None, files=None):
    """Um kit de mentira com a pasta wiki/ mínima e arquivos do repositório; None numa página a tira."""
    root = Path(tmp) / "kit"
    (root / "wiki").mkdir(parents=True)
    for name, text in {**MINIMAL_PAGES, **(pages or {})}.items():
        if text is not None:
            write(root / "wiki", name, text)
    for rel, text in {"README.md": "# Leia-me\n", "docs/guia.md": "# Guia\n", **(files or {})}.items():
        write(root, rel, text)
    return root


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = checker.main(list(args))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def case_insensitive_fs(folder):
    probe = Path(folder) / "Sonda-De-Caixa"
    probe.write_text("x", encoding="utf-8")
    try:
        return (Path(folder) / "sonda-de-caixa").exists()
    finally:
        probe.unlink()


def snapshot(root):
    return {
        path.relative_to(root).as_posix(): (path.is_symlink(), path.read_bytes() if path.is_file() else None)
        for path in sorted(Path(root).rglob("*"))
    }


class TestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def kit(self, pages=None, files=None):
        root = Path(self.tmp.name) / "kit"
        shutil.rmtree(root, ignore_errors=True)
        return make_kit(self.tmp.name, pages, files)

    def problems(self, root):
        return checker.check(root, REPO)

    def assert_one_problem(self, root, *fragments):
        found = self.problems(root)
        self.assertEqual(len(found), 1, found)
        for fragment in fragments:
            self.assertIn(fragment, found[0])
        return found[0]

    def page(self, text, **pages):
        """Um kit com Pagina.md trocada pelo texto dado; devolve os problemas."""
        return self.problems(self.kit({"Pagina.md": text, **pages}))


class FolderTests(TestCase):
    """Regra a: só arquivos comuns na raiz de wiki/, com nome de página."""

    def test_a_minimal_wiki_passes(self):
        self.assertEqual(self.problems(self.kit()), [])

    def test_a_missing_wiki_folder_fails(self):
        root = self.kit()
        shutil.rmtree(root / "wiki")
        self.assertEqual(self.problems(root), ["wiki: a pasta não existe"])
        (root / "outra").mkdir()
        os.symlink("outra", root / "wiki")
        self.assert_one_problem(root, "wiki: é um link simbólico")

    def test_entries_that_are_not_regular_files_fail(self):
        cases = {
            "subpasta": (lambda wiki: write(wiki, "sub/Pagina2.md", "x\n"), "wiki/sub: é uma pasta"),
            "link simbólico": (lambda wiki: os.symlink("Home.md", wiki / "Link.md"), "wiki/Link.md: é um link simbólico"),
        }
        if hasattr(os, "mkfifo"):
            cases["fifo"] = (lambda wiki: os.mkfifo(wiki / "Fila.md"), "wiki/Fila.md: não é um arquivo comum")
        for label, (prepare, message) in cases.items():
            with self.subTest(case=label):
                root = self.kit()
                prepare(root / "wiki")
                self.assert_one_problem(root, message)

    def test_names_outside_the_page_rule_fail(self):
        names = {
            "Notas.txt": "nome fora da regra",
            "Notas.MD": "nome fora da regra",
            "Com espaço.md": "nome fora da regra",
            "Configuração.md": "nome fora da regra",
            "-Opcao.md": "nome fora da regra",
            "_Outra.md": "nome fora da regra",
            ".oculto.md": "arquivo oculto",
            ".nojekyll": "arquivo oculto",
            "CON.md": "nome que o Windows reserva",
            "nul.md": "nome que o Windows reserva",
            "Com1.md": "nome que o Windows reserva",
            "LPT9.md": "nome que o Windows reserva",
        }
        for name, message in names.items():
            with self.subTest(name=name):
                root = self.kit()
                write(root / "wiki", name, "x\n")
                self.assert_one_problem(root, f"wiki/{name}: {message}")

    def test_names_that_differ_only_by_case_fail(self):
        if case_insensitive_fs(self.tmp.name):
            self.skipTest("o disco não distingue maiúsculas")
        root = self.kit({"pagina.md": "outra\n"})
        self.assertIn("só difere de wiki/Pagina.md por maiúsculas", "\n".join(self.problems(root)))

    def test_text_that_is_not_utf8_fails_with_its_line(self):
        root = self.kit({"Pagina.md": b"linha boa\nlinha ruim \xff\n"})
        self.assert_one_problem(root, "wiki/Pagina.md:2: não está em UTF-8")


class RequiredPagesTests(TestCase):
    """Regra b: as três páginas especiais existem e toda outra página está na barra lateral."""

    def test_home_sidebar_and_footer_are_required(self):
        for name in ("Home.md", "_Sidebar.md", "_Footer.md"):
            with self.subTest(page=name):
                root = self.kit({name: None})
                self.assertIn(f"wiki/{name}: falta a página", "\n".join(self.problems(root)))

    def test_every_other_page_needs_a_link_in_the_sidebar(self):
        root = self.kit({"Outra.md": "# Outra\n", "Home.md": f"[Outra]({BASE}/wiki/Outra)\n"})
        self.assert_one_problem(root, "wiki/Outra.md: a página não tem link na _Sidebar.md")


class AddressTests(TestCase):
    """Regra c: os endereços do próprio repositório apontam para o que existe."""

    FILES = {"docs/com espaço.md": "x\n", "docs/real/a.md": "x\n"}

    def addresses(self, *targets, files=None):
        text = "".join(f"- [x]({BASE}/{target})\n" for target in targets)
        return self.problems(self.kit({"Pagina.md": text}, {**self.FILES, **(files or {})}))

    def test_addresses_that_exist_pass(self):
        self.assertEqual(self.addresses(
            "wiki", "wiki#topo", "wiki/Pagina", "wiki/Pagina#secao", "wiki/Home",
            "blob/main/README.md", "blob/main/README.md#titulo", "raw/main/docs/guia.md",
            "tree/main", "tree/main/docs", "tree/main/docs/", "blob/main/docs/com%20espa%C3%A7o.md",
            "issues/1", "pull/2", "discussions/3", "releases", "actions",
        ), [])

    def test_a_bare_address_in_text_or_code_is_checked_too(self):
        found = self.page(f"Veja {BASE}/wiki/Falta, e {BASE}/wiki/Pagina.\n\n```\n{BASE}/blob/main/falta.md\n```\n"
                          f"A pontuação do fim não conta: {BASE}/blob/main/README.md.\n")
        self.assertEqual([line.split(": ", 1)[0] for line in found], ["wiki/Pagina.md:1", "wiki/Pagina.md:4"])
        self.assertIn('"Falta"', found[0])

    def test_pages_that_do_not_exist_fail_with_exact_case(self):
        for target in ("wiki/Outra", "wiki/pagina", "wiki/Pagina.md", "wiki/", "wiki/_history"):
            with self.subTest(target=target):
                self.assertIn("não existe em wiki/ (as maiúsculas contam)", self.addresses(target)[0])

    def test_files_and_folders_that_do_not_exist_fail_with_exact_case(self):
        cases = {
            "blob/main/falta.md": "não existe no repositório",
            "blob/main/Readme.md": "não existe no repositório",
            "tree/main/Docs": "não existe no repositório",
            "blob/main/docs": "não é um arquivo",
            "raw/main/docs": "não é um arquivo",
            "blob/main": "não é um arquivo",
            "tree/main/README.md": "não é uma pasta",
        }
        for target, message in cases.items():
            with self.subTest(target=target):
                self.assertIn(message, self.addresses(target)[0])

    def test_parent_folders_links_and_git_are_refused(self):
        root = self.kit({"Pagina.md": "".join(f"[x]({BASE}/{target})\n" for target in (
            "blob/main/docs/../README.md", "blob/main/docs/%2E%2E/README.md",
            "blob/main/atalho/a.md", "blob/main/docs/arquivo-link.md",
            "tree/main/.git", "blob/main/.git/config",
        ))}, self.FILES)
        os.symlink(os.path.join("docs", "real"), root / "atalho")
        os.symlink("guia.md", root / "docs" / "arquivo-link.md")
        (root / ".git").mkdir()
        write(root, ".git/config", "[core]\n")
        found = self.problems(root)
        self.assertEqual(len(found), 6, found)
        messages = ["aponte direto", "aponte direto", "passa por um link simbólico", "passa por um link simbólico",
                    "entra na pasta .git", "entra na pasta .git"]
        for number, message in enumerate(messages, 1):
            self.assertTrue(found[number - 1].startswith(f"wiki/Pagina.md:{number}: "), found[number - 1])
            self.assertIn(message, found[number - 1])

    def test_another_branch_or_commit_fails_and_asks_for_main(self):
        for target in ("blob/dev/README.md", "tree/0123456789abcdef0123456789abcdef01234567/docs", "raw/v1.0/x"):
            with self.subTest(target=target):
                self.assertIn("use main", self.addresses(target)[0])

    def test_another_repository_is_not_checked(self):
        text = "[x](https://github.com/outro/repo/blob/dev/falta.md)\n"
        self.assertEqual(self.page(text), [])


class RelativeLinkTests(TestCase):
    """Regra d: nada relativo, no texto cru do arquivo inteiro."""

    # A forma, a linha em que o destino fica e o destino que a mensagem mostra.
    FORMS = {
        "link": ("[a](Home.md)", 3, '"Home.md"'),
        "imagem": ("![a](imagem.png)", 3, '"imagem.png"'),
        "espaço": ("[a]( Home.md)", 3, '"Home.md"'),
        "quebra de linha": ("[a](\nHome.md)", 4, '"Home.md"'),
        "entre <>": ("[a](<Home com espaço.md>)", 3, '"Home com espaço.md"'),
        "vazio": ("[a]()", 3, 'relativo ""'),
        "referência": ("[r]: Home.md", 3, '"Home.md"'),
        "referência na linha seguinte": ("[r]:\n   Home.md", 4, '"Home.md"'),
        "referência em citação": ("> [r]: <Home.md>", 3, '"Home.md"'),
        "href": ('<a href="Home.md">a</a>', 3, '"Home.md"'),
        "src": ("<img src='imagem.png'>", 3, '"imagem.png"'),
        "srcset": ('<img srcset="https://exemplo.invalid/a.png 1x, imagem.png 2x">', 3, '"imagem.png"'),
        "wiki": ("[[Home]]", 3, '"[[Home]]"'),
        "wiki com texto": ("[[Início|Home]]", 3, '"[[Início|Home]]"'),
    }

    def test_each_relative_form_fails_on_its_line(self):
        for label, (form, line, shown) in self.FORMS.items():
            with self.subTest(form=label):
                found = self.page(f"# Página\n\n{form}\n")
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith(f"wiki/Pagina.md:{line}: "), found[0])
                self.assertIn(shown, found[0])
                self.assertIn("use o endereço completo", found[0])

    def test_inside_a_code_block_it_also_fails_and_says_why(self):
        found = self.page("```markdown\n[a](Home.md)\n```\n")
        self.assertEqual(len(found), 1, found)
        self.assertIn("também dentro de bloco de código", found[0])

    def test_absolute_destinations_anchors_and_footnotes_pass(self):
        text = (
            f"[a]({BASE}/wiki/Home) [b](http://exemplo.invalid) [c](mailto:x@exemplo.invalid) [d](#secao)\n"
            "[e]( https://exemplo.invalid) [f](\n<https://exemplo.invalid>)\n"
            f"[r]: {BASE}/wiki/Home\n[s]:\n  <https://exemplo.invalid/a b>\n"
            "Texto com nota[^1].\n\n[^1]: A nota não é link.\n"
            '<a href="https://exemplo.invalid">a</a> <img src="#x">\n'
        )
        self.assertEqual(self.page(text), [])


class OutputTests(TestCase):
    def test_messages_show_control_characters_as_code_points(self):
        root = self.kit({"Pagina.md": "[a](x" + chr(7) + "y)\n"})
        write(root / "wiki", "Ruim\n.md", "x\n")
        found = self.problems(root)
        self.assertEqual(len(found), 2, found)
        self.assertIn("x<U+0007>y", found[0])
        self.assertIn("wiki/Ruim<U+000A>.md:", found[1])
        for line in found:
            self.assertTrue(line.isprintable(), line)

    def test_exit_codes_and_nothing_is_written(self):
        root = self.kit({"Pagina.md": "[a](Home.md)\n[b](Outra.md)\n"})
        before = snapshot(root)
        code, out, err = run_cli("--raiz", str(root), "--repositorio", REPO)
        self.assertEqual(code, 1, err)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith('wiki/Pagina.md:1: destino relativo "Home.md": use o endereço completo'))
        self.assertTrue(lines[1].startswith('wiki/Pagina.md:2: destino relativo "Outra.md"'))
        self.assertEqual(lines[2:], ["2 problemas em wiki/."])
        self.assertEqual(snapshot(root), before)
        code, out, err = run_cli("--raiz", str(self.kit()), f"--repositorio={REPO}")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("sem problemas", out)

    def test_usage_errors_exit_with_two_in_portuguese(self):
        for args in (["--opcao"], ["--raiz"], ["--repositorio", "sem-barra"], ["--raiz", str(Path(self.tmp.name) / "falta")]):
            with self.subTest(args=args):
                code, out, err = run_cli(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("erro de uso", err)
        code, out, _ = run_cli("--ajuda")
        self.assertEqual(code, 0)
        self.assertIn("Uso:", out)


class KitWikiTests(TestCase):
    """A pasta wiki/ do próprio kit: com a suíte no CI, um link quebrado reprova o PR."""

    def test_the_kit_wiki_passes(self):
        self.assertEqual(checker.check(REPO_ROOT, "Ghostavio/Symbiote-AI"), [])
        self.assertEqual(run_cli()[0], 0)

    def test_wiki_files_the_checker_and_the_workflow_stay_in_the_kit(self):
        installer = load_module("install_kit_for_wiki_tests", INSTALLER_PATH)
        manifest = installer.load_manifest(REPO_ROOT)
        rels = [f"wiki/{path.name}" for path in sorted((REPO_ROOT / "wiki").iterdir())]
        self.assertIn("wiki/Home.md", rels)
        for rel in [*rels, "scripts/check-wiki.py", ".github/workflows/wiki.yml"]:
            with self.subTest(rel=rel):
                self.assertEqual(installer.classes_of(rel, manifest), ["kit_only"])


if __name__ == "__main__":
    unittest.main()
