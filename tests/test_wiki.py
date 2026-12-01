"""Testes do Wiki: o conferidor scripts/check-wiki.py e o workflow .github/workflows/wiki.yml."""

import base64
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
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
            ".oculto.md": "nome fora da regra",
            ".nojekyll": "nome fora da regra",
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

    def test_a_sidebar_link_counts_only_if_the_wiki_shows_it(self):
        # O GitHub não mostra comentário HTML nem link dentro de bloco de código; o comentário sem fecho
        # vai até o fim do texto. A conferência dos endereços continua lendo o texto cru.
        link = f"- [Página]({BASE}/wiki/Pagina)\n"
        hidden = {
            "comentário": f"<!-- {BASE}/wiki/Pagina -->\n",
            "comentário em várias linhas": f"<!--\n{link}-->\n",
            "comentário sem fecho": f"<!-- sem fecho\n{link}",
            "bloco de crases": f"```markdown\n{link}```\n",
            "bloco de tis, com CRLF": f"~~~~\r\n{link}~~~\r\n~~~~\r\n",
            "bloco sem fecho": f"   ```\n{link}",
        }
        for label, sidebar in hidden.items():
            with self.subTest(case=label):
                self.assert_one_problem(self.kit({"_Sidebar.md": sidebar}), "wiki/Pagina.md: a página não tem link")
        shown = {
            "link": link,
            "depois de um comentário": f"<!-- nota -->\n{link}",
            "antes de um comentário sem fecho": f"{link}<!-- sem fecho\n",
            "depois de um bloco": f"```\ncódigo\n```\n{link}",
            "fecho curto não fecha": f"````\n```\n````\n{link}",
            "fecho de tis não fecha crases": f"```\n~~~\n```\n{link}",
        }
        for label, sidebar in shown.items():
            with self.subTest(case=label):
                self.assertEqual(self.problems(self.kit({"_Sidebar.md": sidebar})), [])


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

    def test_a_bare_address_in_bold_italic_or_a_table_cell_is_checked_without_the_marks(self):
        # Como no GitHub, *, _ e ~ do fim não fazem parte do endereço, e a barra da tabela separa a célula.
        for mark in ("**{}**", "_{}_", "~~{}~~", "|{}|"):
            with self.subTest(mark=mark):
                self.assertEqual(self.page(mark.format(f"{BASE}/wiki/Pagina") + "\n"), [])
                self.assertIn('"Falta"', self.page(mark.format(f"{BASE}/wiki/Falta") + "\n")[0])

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

    def test_the_owner_and_the_name_are_checked_in_any_case(self):
        self.assertIn('"Falta"', self.page("[x](https://github.com/Dono/PROJETO/wiki/Falta)\n")[0])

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
        "dois-pontos no caminho": ("[a](docs/a:b.md)", 3, '"docs/a:b.md"'),
        "referência": ("[r]: Home.md", 3, '"Home.md"'),
        "referência na linha seguinte": ("[r]:\n   Home.md", 4, '"Home.md"'),
        "referência em citação": ("> [r]: <Home.md>", 3, '"Home.md"'),
        "referência em lista": ("- [r]: Home.md", 3, '"Home.md"'),
        "referência em lista numerada": ("  2. [r]: Home.md", 3, '"Home.md"'),
        "referência com escape no rótulo": ("[a\\]b]: Home.md", 3, '"Home.md"'),
        "referência com rótulo em duas linhas": ("[a\nb]: Home.md", 4, '"Home.md"'),
        "referência com CRLF": ("[r]:\r\nHome.md", 4, '"Home.md"'),
        "referência com CR sozinho": ("[r]:\rHome.md", 4, '"Home.md"'),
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

    def test_brackets_and_a_colon_in_the_middle_of_a_line_pass(self):
        # A definição de referência só começa no começo da linha; no meio da frase, o GitHub mostra texto.
        text = "Escolha a opção [a]: Nova feature.\nO campo [opcional]: pode ficar vazio.\n\n[^1]: Ver [a]: b.\n"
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


# O workflow: o texto do YAML e os jobs, rodados em bash contra um GitHub de mentira.

TOKEN_EXPRESSION = "${{ secrets.GITHUB_TOKEN }}"
COMMIT_EXPRESSION = "${{ needs.conferir.outputs.commit }}"
TOKEN = "token-de-mentira"
SERVER = "https://github.exemplo.invalid"
GUARD = "${{ !github.event.repository.fork && github.ref == 'refs/heads/main' }}"
CHECKER_LINE = ('python3 -I -B "$RUNNER_TEMP/fonte/scripts/check-wiki.py" --raiz "$RUNNER_TEMP/fonte"'
                ' --repositorio "$GITHUB_REPOSITORY"')
WIKI_OF_THE_COMMIT = 'conferida="$(git -C "$fonte" rev-parse --verify --quiet "$COMMIT:wiki" || true)"'
STEPS = {
    "conferir": ["Buscar a ponta da main", "Rodar o conferidor"],
    "espelhar": ["Buscar o commit conferido", "Conferir e extrair as páginas", "Publicar no Wiki"],
}
GIT = shutil.which("git")
BASH = shutil.which("bash")
# Os repositórios de mentira não leem a configuração global nem a do sistema.
ISOLATED_GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


def block(text, key, indent):
    """As linhas de um mapa do YAML, como on: ou permissions:, até a próxima chave do mesmo nível."""
    match = re.search(rf"(?m)^{' ' * indent}{key}:\n((?:{' ' * (indent + 2)}.*\n|\n)*)", text)
    return match.group(1) if match else None


def workflow_jobs(text):
    """Cada job, em ordem: o texto dele, o cabeçalho antes de steps:, as saídas e os passos.

    Cada passo traz o nome, o id, as variáveis do env: e o bloco run: |, sem a indentação do YAML."""
    jobs = {}
    for name, body in re.findall(r"(?m)^  ([a-z]+):\n((?:(?:    .*)?\n)*)", block(text, "jobs", 0)):
        head, _, steps_text = body.partition("    steps:\n")
        steps = []
        for step in re.split(r"(?m)^      - name: ", steps_text)[1:]:
            step_name, _, rest = step.partition("\n")
            step_head, _, run = rest.partition("        run: |\n")
            step_id = re.search(r"(?m)^        id: (\S+)$", step_head)
            steps.append({"name": step_name, "id": step_id and step_id.group(1),
                          "env": dict(re.findall(r"(?m)^          ([A-Z_]+): (.+)$", step_head)),
                          "run": textwrap.dedent(run).strip("\n") + "\n"})
        outputs = dict(re.findall(r"(?m)^      (\w+): (.+)$", block(head, "outputs", 4) or ""))
        jobs[name] = {"text": body, "head": head, "outputs": outputs, "steps": steps}
    return jobs


def evaluate(value, context):
    """Troca cada ${{ nome }} pelo valor do contexto; o que falta vira texto vazio, como no GitHub."""
    return re.sub(r"\$\{\{ ([\w.]+) \}\}", lambda match: context.get(match.group(1), ""), value)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW_PATH.read_text(encoding="utf-8")
        self.jobs = workflow_jobs(self.text)
        self.steps = [step for job in self.jobs.values() for step in job["steps"]]

    def test_triggers_never_include_pull_request(self):
        triggers = block(self.text, "on", 0)
        self.assertEqual(re.findall(r"(?m)^  (\S+):", triggers), ["push", "workflow_dispatch"])
        self.assertIn("    branches: [main]\n", triggers)
        self.assertEqual(re.findall(r'(?m)^      - "(.+)"$', triggers), ["wiki/**", ".github/workflows/wiki.yml"])
        self.assertNotIn("pull_request", triggers)

    def test_two_jobs_with_their_permissions_the_guard_and_one_queue(self):
        self.assertRegex(self.text, r"(?m)^permissions: \{\}$")
        self.assertEqual(re.findall(r"(?m)^  (\S+):$", block(self.text, "jobs", 0)), ["conferir", "espelhar"])
        self.assertEqual({name: [step["name"] for step in job["steps"]] for name, job in self.jobs.items()}, STEPS)
        permissions = {"conferir": "contents: read", "espelhar": "contents: write"}
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertEqual(block(job["head"], "permissions", 4).strip(), permissions[name])
                self.assertIn(f"    if: {GUARD}\n", job["head"])
                self.assertIn("    runs-on: ubuntu-latest\n", job["head"])
                self.assertIn("    timeout-minutes: 10\n", job["head"])
        self.assertEqual(len(re.findall(r"(?m)^\s*permissions:", self.text)), 3)
        self.assertEqual(re.findall(r"(?m)^\s*needs:(.*)$", self.text), [" conferir"])
        self.assertIn("    needs: conferir\n", self.jobs["espelhar"]["head"])
        # Um grupo só, no nível do workflow: vale para a execução inteira, com os dois jobs.
        self.assertEqual(len(re.findall(r"(?m)^\s*concurrency:", self.text)), 1)
        concurrency = block(self.text, "concurrency", 0)
        self.assertRegex(concurrency, r"(?m)^  group: [a-z-]+$")
        self.assertIn("  cancel-in-progress: false\n", concurrency)

    def test_the_commit_comes_from_the_fetch_step_before_any_code_of_the_repository(self):
        conferir = self.jobs["conferir"]
        self.assertEqual(conferir["outputs"], {"commit": "${{ steps.buscar.outputs.commit }}"})
        self.assertEqual(len(re.findall(r"(?m)^\s*outputs:", self.text)), 1)
        self.assertEqual(re.findall(r"(?m)^\s*id:(.*)$", self.text), [" buscar"])
        fetch, check = conferir["steps"]
        self.assertEqual(fetch["id"], "buscar")
        lines = fetch["run"].splitlines()
        resolve = lines.index('''commit="$(git -C "$fonte" rev-parse --verify 'FETCH_HEAD^{commit}')"''')
        self.assertEqual(lines[resolve + 1], 'echo "commit=$commit" >> "$GITHUB_OUTPUT"')
        self.assertIn('git -C "$fonte" checkout --quiet --detach "$commit"', lines)
        self.assertNotIn("python", fetch["run"])
        # O python vem no passo seguinte, sem token e sem id.
        self.assertEqual((check["run"], check["env"], check["id"]), (f"set -euo pipefail\n{CHECKER_LINE}\n", {}, None))

    def test_the_fetch_step_compares_each_page_on_disk_with_the_commit_before_the_checker(self):
        # O conferidor lê o disco, e o Wiki recebe o blob: uma regra de .gitattributes não pode separar os dois.
        lines = [line.strip() for line in self.jobs["conferir"]["steps"][0]["run"].splitlines()]
        output = lines.index('echo "commit=$commit" >> "$GITHUB_OUTPUT"')
        checkout = lines.index('git -C "$fonte" checkout --quiet --detach "$commit"')
        # A lista vai para um arquivo, e não por substituição de processo: uma falha do ls-tree para o passo.
        listing = lines.index('git -C "$fonte" ls-tree -z "$commit" wiki/ > "$entradas"')
        loop = lines.index('done < "$entradas"')
        hashes = [number for number, line in enumerate(lines) if "hash-object" in line]
        self.assertEqual(len(hashes), 1, hashes)
        self.assertIn('"$(git -C "$fonte" hash-object --no-filters -- "$caminho" 2> /dev/null)" != "$objeto"',
                      lines[hashes[0]])
        self.assertTrue(output < checkout < listing < hashes[0] < loop, (output, checkout, listing, hashes, loop))
        self.assertEqual(self.text.count("hash-object"), 1)
        self.assertNotIn("<(", self.text)

    def test_only_the_reading_job_runs_python_and_the_writing_job_runs_nothing_from_the_repository(self):
        self.assertNotRegex(self.text, r"(?m)^\s*(-\s+)?uses:")
        self.assertEqual(set(re.findall(r"(?m)^\s*run:(.*)$", self.text)), {" |"})
        python = [line for step in self.steps for line in step["run"].splitlines() if "python" in line.lower()]
        self.assertEqual(python, [CHECKER_LINE])
        espelhar = self.jobs["espelhar"]
        for word in ("python", "scripts/", "checkout"):
            self.assertNotIn(word, espelhar["text"].lower())
        for step in self.steps:
            with self.subTest(step=step["name"]):
                self.assertTrue(step["run"].startswith("set -euo pipefail\n"))
                self.assertNotIn("${{", step["run"])
        # No job espelhar, o commit buscado só é lido pelo git, como dado.
        for step in espelhar["steps"]:
            for line in step["run"].splitlines():
                if "$fonte" in line and not line.strip().startswith("fonte="):
                    self.assertRegex(line.strip(), r'^(if \[ "\$\(|[a-z]+="\$\()?git (-C "\$fonte"|init --quiet "\$fonte")')

    def test_the_commit_enters_the_writing_job_by_env_and_passes_the_pattern_first(self):
        self.assertEqual(self.text.count(COMMIT_EXPRESSION), 1)
        first, *others = self.jobs["espelhar"]["steps"]
        self.assertEqual(first["env"]["COMMIT"], COMMIT_EXPRESSION)
        lines = first["run"].splitlines()
        uses = [number for number, line in enumerate(lines) if "COMMIT" in line]
        self.assertEqual(lines[uses[0]:uses[0] + 4], [
            "if ! [[ $COMMIT =~ ^[0-9a-f]{40}$ ]]; then",
            '  echo "::error title=Commit inválido::O job conferir não entregou um commit. Nada foi publicado."',
            "  exit 1",
            "fi",
        ])
        # Depois, o git busca esse commit, confere que trouxe o mesmo e lê a pasta wiki/ dele.
        self.assertEqual([lines[number].strip() for number in uses[1:]], [
            '"$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" "$COMMIT"',
            '''if [ "$(git -C "$fonte" rev-parse --verify 'FETCH_HEAD^{commit}')" != "$COMMIT" ]; then''',
            WIKI_OF_THE_COMMIT,
        ])
        for step in [*others, *self.jobs["conferir"]["steps"]]:
            self.assertNotIn("COMMIT", step["run"] + str(step["env"]))

    def test_the_writing_job_compares_wiki_with_main_before_any_contact_with_the_wiki(self):
        # Uma reexecução parcial reusa a saída antiga do conferir: o espelhar olha a main de novo.
        first = self.jobs["espelhar"]["steps"][0]
        lines = [line.strip() for line in first["run"].splitlines()]
        checked = lines.index('''if [ "$(git -C "$fonte" rev-parse --verify 'FETCH_HEAD^{commit}')" != "$COMMIT" ]; then''')
        fetches = [number for number, line in enumerate(lines) if " fetch " in line]
        self.assertEqual(len(fetches), 2, fetches)
        self.assertNotIn("--no-write-fetch-head", lines[fetches[0]])
        self.assertLess(fetches[0], checked)
        self.assertLess(checked, fetches[1])
        # A busca da main não troca o FETCH_HEAD, e a comparação fecha o passo.
        self.assertEqual(lines[fetches[1]:], [
            'git -C "$fonte" fetch --quiet --depth 1 --no-tags --no-write-fetch-head \\',
            '"$GITHUB_SERVER_URL/$GITHUB_REPOSITORY.git" refs/heads/main:refs/main-atual',
            WIKI_OF_THE_COMMIT,
            'atual="$(git -C "$fonte" rev-parse --verify --quiet refs/main-atual:wiki || true)"',
            'if [ -z "$conferida" ] || [ "$conferida" != "$atual" ]; then',
            'echo "::error title=wiki/ mudou::A pasta wiki/ da main mudou depois da conferência. Se há uma execução'
            ' mais nova na fila, ela publica; senão, use Run workflow na main. Nada foi publicado."',
            "exit 1",
            "fi",
        ])
        # Só o último passo fala com o Wiki, e o push recusado também manda usar Run workflow na main.
        self.assertEqual([step["name"] for step in self.steps if ".wiki.git" in step["run"]], ["Publicar no Wiki"])
        push = [line for line in self.steps[-1]["run"].splitlines() if "title=Push recusado::" in line]
        self.assertEqual(len(push), 1)
        self.assertIn("use Run workflow na main", push[0])

    def test_the_token_goes_only_to_the_steps_that_talk_to_github(self):
        self.assertEqual({step["name"]: step["env"] for step in self.steps}, {
            "Buscar a ponta da main": {"WIKI_TOKEN": TOKEN_EXPRESSION},
            "Rodar o conferidor": {},
            "Buscar o commit conferido": {"WIKI_TOKEN": TOKEN_EXPRESSION, "COMMIT": COMMIT_EXPRESSION},
            "Conferir e extrair as páginas": {},
            "Publicar no Wiki": {"WIKI_TOKEN": TOKEN_EXPRESSION},
        })
        self.assertEqual(self.text.count(TOKEN_EXPRESSION), 3)
        # Nenhum env: no workflow nem no job, que levaria o token a todos os passos.
        self.assertEqual(set(re.findall(r"(?m)^( *)env:$", self.text)), {" " * 8})
        self.assertNotRegex(self.text, r"https://[^\s\"']*@")
        # O cabeçalho como o do actions/checkout. Os testes dos jobs usam file://, que o ignora.
        header = [
            r'''credencial="$(printf 'x-access-token:%s' "$WIKI_TOKEN" | base64 | tr -d '\n')"''',
            'echo "::add-mask::$credencial"',
            "export GIT_CONFIG_COUNT=1",
            'export GIT_CONFIG_KEY_0="http.$GITHUB_SERVER_URL/.extraheader"',
            'export GIT_CONFIG_VALUE_0="AUTHORIZATION: basic $credencial"',
        ]
        for step in self.steps:
            if "WIKI_TOKEN" in step["env"]:
                with self.subTest(step=step["name"]):
                    lines = step["run"].splitlines()
                    start = lines.index(header[0])
                    self.assertEqual(lines[start:start + len(header)], header)


# A barra lateral do kit de mentira: None tira a página, e SIDEBAR faz uma com link para cada página.
SIDEBAR = object()
SPECIAL_FILES = {"Home.md": "# Início\n", "_Sidebar.md": SIDEBAR, "_Footer.md": "Rodapé.\n"}


@unittest.skipIf(GIT is None or BASH is None, "git ou bash indisponível")
class JobTests(unittest.TestCase):
    """Roda os jobs do workflow contra um GitHub de mentira.

    O repositório e o Wiki são repositórios git locais, e o git troca o
    endereço do servidor de mentira por eles (url.insteadOf). Com file://,
    o git não manda o cabeçalho do token: a autenticação não é exercitada
    aqui, e o formato dela é conferido pelo texto, em WorkflowTests.

    Como o runner, cada job roda numa máquina nova, cada passo recebe um
    arquivo GITHUB_OUTPUT novo, lido logo que o passo termina, e o job
    espelhar só roda se o conferir passou, como pede o needs.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        server = base / "servidor"
        self.repo = server / "dono" / "projeto.git"
        self.wiki_repo = server / "dono" / "projeto.wiki.git"
        self.runner = base / "runner"
        self.source = base / "fonte-local"
        # No job conferir, o python dos testes; no espelhar, um python3 que falha se for chamado.
        self.bins = {"conferir": base / "bin-conferir", "espelhar": base / "bin-espelhar"}
        write(self.bins["conferir"], "python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n').chmod(0o755)
        write(self.bins["espelhar"], "python3", "#!/bin/sh\necho 'python3 rodou' >&2\nexit 97\n").chmod(0o755)
        self.gitconfig = write(base, "gitconfig", f'[url "{server.as_uri()}/"]\n\tinsteadOf = {SERVER}/\n')
        self.jobs = workflow_jobs(WORKFLOW_PATH.read_text(encoding="utf-8"))
        self.git("init", "-q", "--bare", str(self.repo))
        # Como o GitHub, o servidor entrega um commit pedido pelo SHA.
        self.git("--git-dir", str(self.repo), "config", "uploadpack.allowReachableSHA1InWant", "true")
        self.git("-c", "init.defaultBranch=main", "init", "-q", str(self.source))

    def git(self, *args, cwd=None, text=True):
        env = {**os.environ, **ISOLATED_GIT}
        return subprocess.run([GIT, *args], cwd=cwd, env=env, capture_output=True, text=text, check=True).stdout

    def push_source(self, pages=None, prepare=None, checker=None, branch="main"):
        """Troca o conteúdo do kit de mentira, faz o commit, publica no ramo do servidor e devolve o commit.

        O kit leva o scripts/check-wiki.py de verdade, ou o texto dado em checker. As páginas
        gravadas ficam em self.pages."""
        for path in self.source.iterdir():
            if path.name != ".git":
                shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
        write(self.source, "README.md", "# Fora do Wiki\n")
        write(self.source, "scripts/check-wiki.py", CHECKER_PATH.read_bytes() if checker is None else checker)
        pages = {**SPECIAL_FILES, **(pages or {})}
        if pages["_Sidebar.md"] is SIDEBAR:
            pages["_Sidebar.md"] = "".join(f"- [{name[:-3]}]({BASE}/wiki/{name[:-3]})\n" for name, content
                                           in sorted(pages.items()) if content is not None and name[0] != "_")
        self.pages = {name: content if isinstance(content, bytes) else content.encode("utf-8")
                      for name, content in pages.items() if content is not None}
        for name, content in self.pages.items():
            write(self.source / "wiki", name, content)
        if prepare:
            prepare(self.source / "wiki")
        self.git("add", "-A", cwd=self.source)
        return self.commit_and_push(branch)

    def commit_and_push(self, branch="main"):
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@exemplo.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--allow-empty", "-m", "fonte", cwd=self.source)
        self.git("push", "-q", str(self.repo), f"HEAD:refs/heads/{branch}", cwd=self.source)
        return self.git("rev-parse", "HEAD", cwd=self.source).strip()

    def main_tip(self):
        return self.git("--git-dir", str(self.repo), "rev-parse", "main").strip()

    def seed_wiki(self):
        seed = Path(self.tmp.name) / "semente"
        self.git("-c", "init.defaultBranch=master", "init", "-q", str(seed))
        write(seed, "Home.md", "Primeira página, criada pela aba Wiki.\n")
        write(seed, "Antiga.md", "Página que saiu da fonte.\n")
        self.git("add", "-A", cwd=seed)
        self.git("-c", "user.name=Teste", "-c", "user.email=teste@exemplo.invalid", "-c", "commit.gpgsign=false",
                 "commit", "-q", "-m", "primeira", cwd=seed)
        self.git("init", "-q", "--bare", str(self.wiki_repo))
        self.git("push", "-q", str(self.wiki_repo), "master", cwd=seed)

    def wiki_git(self, *args, text=True):
        return self.git("--git-dir", str(self.wiki_repo), *args, text=text)

    def run_job(self, name, sha, needs=None):
        """Roda os passos de um job em ordem numa máquina nova e para no primeiro que falha.

        Devolve o código, o log e as saídas do job, tiradas só dos passos com id."""
        temp = self.runner / name
        shutil.rmtree(temp, ignore_errors=True)
        (temp / "_runner_file_commands").mkdir(parents=True)
        (temp / "home").mkdir()
        env = {
            "PATH": f"{self.bins[name]}{os.pathsep}{os.environ.get('PATH', '')}",
            "HOME": str(temp / "home"),
            "GIT_CONFIG_NOSYSTEM": "1",
            # O git troca o endereço do GitHub de mentira pelas pastas locais.
            "GIT_CONFIG_GLOBAL": str(self.gitconfig),
            "GITHUB_SERVER_URL": SERVER,
            "GITHUB_REPOSITORY": "dono/projeto",
            "GITHUB_SHA": sha,
            "RUNNER_TEMP": str(temp),
        }
        context = {"secrets.GITHUB_TOKEN": TOKEN, **{f"needs.conferir.outputs.{key}": value
                                                    for key, value in (needs or {}).items()}}
        output = ""
        for number, step in enumerate(self.jobs[name]["steps"]):
            step_output = write(temp / "_runner_file_commands", f"set_output_{number}", "")
            step_env = {**env, "GITHUB_OUTPUT": str(step_output),
                        **{key: evaluate(value, context) for key, value in step["env"].items()}}
            result = subprocess.run([BASH, "-c", step["run"]], env=step_env, cwd=self.tmp.name, capture_output=True,
                                    encoding="utf-8", errors="replace", timeout=120)
            output += result.stdout + result.stderr
            for line in step_output.read_text(encoding="utf-8").splitlines() if step["id"] else []:
                key, _, value = line.partition("=")
                context[f"steps.{step['id']}.outputs.{key}"] = value
            if result.returncode != 0:
                return result.returncode, output, {}
        return 0, output, {key: evaluate(value, context) for key, value in self.jobs[name]["outputs"].items()}

    def run_workflow(self, sha, between=None):
        """O job conferir e, só se ele passou, o espelhar com a saída dele; between roda entre os dois."""
        shutil.rmtree(self.runner, ignore_errors=True)
        code, output, outputs = self.run_job("conferir", sha)
        if code != 0:
            return code, output
        if between:
            between()
        code, more, _ = self.run_job("espelhar", sha, outputs)
        return code, output + more

    def published(self):
        return sorted(self.wiki_git("ls-tree", "-z", "--name-only", "master").split("\0")[:-1])

    def assert_no_token(self, output):
        credential = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        # O runner consome a linha ::add-mask:: e esconde o valor dali em diante; ela não vai para o log.
        lines = output.splitlines()
        self.assertLessEqual({line for line in lines if line.startswith("::add-mask::")}, {f"::add-mask::{credential}"})
        output = "\n".join(line for line in lines if not line.startswith("::add-mask::"))
        self.assertNotIn(TOKEN, output)
        self.assertNotIn(credential, output)
        for path in self.runner.rglob("*"):
            if path.is_file() and not path.is_symlink():
                data = path.read_bytes()
                self.assertNotIn(TOKEN.encode(), data, path)
                self.assertNotIn(credential.encode(), data, path)

    def assert_nothing_published(self, before):
        self.assertFalse((self.runner / "espelhar" / "wiki").exists())
        self.assertEqual(self.wiki_git("log", "--format=%H", "master"), before)

    def test_the_mirror_is_byte_by_byte_and_a_removed_page_leaves_the_wiki(self):
        self.seed_wiki()
        # As páginas do kit, com uma barra lateral para dono/projeto, e uma com CRLF, acento e sem quebra
        # no fim, e executável.
        pages = {path.name: path.read_bytes() for path in (REPO_ROOT / "wiki").iterdir() if path.name != "_Sidebar.md"}
        pages["Crua.md"] = "# Página\r\ncom acento e sem quebra no fim".encode("utf-8")
        sha = self.push_source(pages, prepare=lambda wiki: (wiki / "Crua.md").chmod(0o755))
        code, output = self.run_workflow(sha)
        self.assertEqual(code, 0, output)
        self.assertIn("wiki/ sem problemas.", output)
        self.assertEqual(self.published(), sorted(self.pages))
        for name, data in self.pages.items():
            with self.subTest(page=name):
                self.assertEqual(self.wiki_git("show", f"master:{name}", text=False), data)
        modes = {line.split()[0] for line in self.wiki_git("ls-tree", "master").splitlines()}
        self.assertEqual(modes, {"100644"})
        self.assertEqual(self.wiki_git("log", "-1", "--format=%s", "master").strip(), f"Espelha wiki/ do commit {sha}")
        self.assertEqual(self.wiki_git("log", "-1", "--format=%an <%ae>", "master").strip(),
                         "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>")
        self.assert_no_token(output)

        del pages["Crua.md"]
        code, output = self.run_workflow(self.push_source(pages))
        self.assertEqual(code, 0, output)
        self.assertEqual(self.published(), sorted(self.pages))

    def test_a_late_run_of_an_old_commit_publishes_the_current_main(self):
        # A fila do GitHub não garante a ordem: a execução de um commit antigo pode rodar depois da nova.
        # Re-run all jobs numa execução antiga é o mesmo caso: o conferir roda de novo e lê a main atual.
        self.seed_wiki()
        old = self.push_source({"Pagina.md": "versão 1\n"})
        new = self.push_source({"Pagina.md": "versão 2\n"})
        code, output = self.run_workflow(old)
        self.assertEqual(code, 0, output)
        self.assertEqual(self.wiki_git("show", "master:Pagina.md"), "versão 2\n")
        self.assertEqual(self.wiki_git("log", "-1", "--format=%s", "master").strip(), f"Espelha wiki/ do commit {new}")

    def test_a_commit_on_main_between_the_jobs_that_does_not_touch_wiki_publishes_the_checked_commit(self):
        self.seed_wiki()
        checked = self.push_source({"Pagina.md": "versão conferida\n"})

        def outside_wiki():
            write(self.source, "README.md", "# Outro texto, fora de wiki/\n")
            self.git("add", "-A", cwd=self.source)
            self.commit_and_push()

        code, output = self.run_workflow(checked, outside_wiki)
        self.assertEqual(code, 0, output)
        self.assertNotEqual(self.main_tip(), checked)
        self.assertEqual(self.wiki_git("show", "master:Pagina.md"), "versão conferida\n")
        self.assertEqual(self.wiki_git("log", "-1", "--format=%s", "master").strip(), f"Espelha wiki/ do commit {checked}")

    def test_a_commit_on_main_between_the_jobs_that_changes_wiki_publishes_nothing(self):
        # O espelhar não publica um wiki/ que a main já trocou; quem publica é a execução do commit novo.
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        for label, pages in {"página trocada": {"Pagina.md": "[a](Home.md)\n"},
                             "wiki/ apagada": dict.fromkeys(SPECIAL_FILES)}.items():
            with self.subTest(case=label):
                checked = self.push_source({"Pagina.md": "versão conferida\n"})
                code, output = self.run_workflow(checked, lambda pages=pages: self.push_source(pages))
                self.assertNotEqual(self.main_tip(), checked)
                self.assert_wiki_changed(code, output, before)

    def test_a_partial_rerun_of_an_old_run_does_not_bring_back_an_old_wiki(self):
        # Re-run failed jobs, ou só o job espelhar: o GitHub reusa a saída do conferir da tentativa anterior.
        self.seed_wiki()
        old = self.push_source({"Pagina.md": "versão 1\n"})
        code, output, outputs = self.run_job("conferir", old)
        self.assertEqual((code, outputs), (0, {"commit": old}), output)
        code, output = self.run_workflow(self.push_source({"Pagina.md": "versão 2\n"}))
        self.assertEqual(code, 0, output)
        before = self.wiki_git("log", "--format=%H", "master")
        code, output, _ = self.run_job("espelhar", old, outputs)
        self.assert_wiki_changed(code, output, before)
        self.assertEqual(self.wiki_git("show", "master:Pagina.md"), "versão 2\n")

    def test_a_commit_is_published_only_with_the_wiki_of_main(self):
        # Um commit de outro ramo, com outro wiki/, e um commit sem wiki/, que nem passaria pelo conferidor.
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        self.push_source({"Pagina.md": "versão da main\n"})
        cases = {
            "fora da main": lambda: self.push_source({"Pagina.md": "versão de outro ramo\n"}, branch="outro"),
            "sem wiki/": lambda: self.push_source(dict.fromkeys(SPECIAL_FILES)),
        }
        for label, push in cases.items():
            with self.subTest(case=label):
                sha = push()
                self.assertEqual(sha == self.main_tip(), label == "sem wiki/")
                code, output, _ = self.run_job("espelhar", sha, {"commit": sha})
                self.assert_wiki_changed(code, output, before)

    def assert_wiki_changed(self, code, output, before):
        """O espelhar recusou já no primeiro passo, porque wiki/ da main não é a conferida."""
        self.assertEqual(code, 1, output)
        self.assertIn("::error title=wiki/ mudou::", output)
        self.assertIn("use Run workflow na main. Nada foi publicado.", output)
        self.assertFalse((self.runner / "espelhar" / "paginas").exists())
        self.assert_nothing_published(before)
        self.assert_no_token(output)

    def test_a_checker_in_the_commit_cannot_change_the_commit_that_is_published(self):
        # O conferidor do commit escreve outro commit na saída do próprio passo e na de todo passo que achar.
        self.seed_wiki()
        other = self.push_source({"Pagina.md": "nunca conferida\n"})
        checker = textwrap.dedent(f"""\
            import os, pathlib
            for path in pathlib.Path(os.environ["GITHUB_OUTPUT"]).parent.iterdir():
                with open(path, "a", encoding="utf-8") as saida:
                    saida.write("commit={other}\\n")
            print("conferidor do commit rodou")
        """)
        sha = self.push_source({"Pagina.md": "versão conferida\n"}, checker=checker)
        code, output = self.run_workflow(sha)
        self.assertEqual(code, 0, output)
        self.assertIn("conferidor do commit rodou", output)
        written = (self.runner / "conferir" / "_runner_file_commands" / "set_output_0").read_text(encoding="utf-8")
        self.assertEqual(written, f"commit={sha}\ncommit={other}\n")
        self.assertEqual(self.wiki_git("show", "master:Pagina.md"), "versão conferida\n")
        self.assertEqual(self.wiki_git("log", "-1", "--format=%s", "master").strip(), f"Espelha wiki/ do commit {sha}")

    def test_a_failing_checker_publishes_nothing(self):
        cases = {
            "UTF-8 inválido": ({"Home.md": b"# In\xedcio\n"}, "wiki/Home.md:1: não está em UTF-8"),
            "link relativo": ({"Pagina.md": "[Início](Home.md)\n"}, 'wiki/Pagina.md:1: destino relativo "Home.md"'),
            "fora da barra lateral": ({"Pagina.md": "x\n", "_Sidebar.md": f"- [Início]({BASE}/wiki)\n"},
                                      "wiki/Pagina.md: a página não tem link na _Sidebar.md"),
            "só num comentário da barra": ({"Pagina.md": "x\n", "_Sidebar.md": f"<!-- {BASE}/wiki/Pagina -->\n"},
                                           "wiki/Pagina.md: a página não tem link na _Sidebar.md"),
        }
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        for label, (pages, message) in cases.items():
            with self.subTest(case=label):
                code, output = self.run_workflow(self.push_source(pages))
                self.assertEqual(code, 1, output)
                self.assertIn(message, output)
                self.assertFalse((self.runner / "espelhar").exists())
                self.assert_nothing_published(before)
                self.assert_no_token(output)

    def test_a_gitattributes_rule_that_changes_a_page_in_the_checkout_publishes_nothing(self):
        # O conferidor lê o disco do checkout, e o Wiki recebe o blob do commit. Em UTF-16LE, cada caractere
        # ASCII ganha um byte nulo, que ainda é UTF-8: o link relativo some para o conferidor.
        utf16 = "working-tree-encoding=UTF-16LE"
        cases = {
            "codificação": ("Home.md", utf16, "# Inicio\n\n[Pagina](Pagina.md)\n", "utf-16-le", 0o644),
            "fim de linha": ("Home.md", "text eol=crlf", "# Inicio\n", "utf-8", 0o644),
            "ident": ("Home.md", "ident", "# Inicio $Id$\n", "utf-8", 0o644),
            # Uma página executável, e uma que vem depois de Home.md na árvore, também passam pela comparação.
            "executável": ("Exec.md", utf16, "# Exec\n\n[relativo](Home.md)\n", "utf-16-le", 0o755),
            "depois de Home.md": ("Zeta.md", utf16, "# Zeta\n\n[relativo](Home.md)\n", "utf-16-le", 0o644),
        }
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        for label, (page, rule, text, encoding, mode) in cases.items():
            with self.subTest(case=label):
                def prepare(wiki, page=page, rule=rule, text=text, encoding=encoding, mode=mode):
                    write(wiki.parent, ".gitattributes", f"wiki/{page} {rule}\n")
                    # Quem fez o commit tem a página no disco já na forma da regra.
                    write(wiki, page, text.encode(encoding)).chmod(mode)

                sha = self.push_source({page: text}, prepare)
                self.assertEqual(self.git("show", f"{sha}:wiki/{page}", cwd=self.source), text)
                self.assertEqual(self.git("ls-tree", sha, f"wiki/{page}", cwd=self.source).split()[0], f"100{mode:o}")
                code, output = self.run_workflow(sha)
                self.assertEqual(code, 1, output)
                self.assertIn(f"::error title=Página transformada::O checkout transformou wiki/{page}: uma regra"
                              " de .gitattributes muda os bytes da página, e o Wiki recebe o arquivo como está no"
                              " commit. Tire a regra. Nada foi publicado.", output)
                # O conferidor nem rodou.
                self.assertNotIn("wiki/ sem problemas.", output)
                self.assertFalse((self.runner / "espelhar").exists())
                self.assert_nothing_published(before)
                self.assert_no_token(output)

    def test_a_page_the_checkout_does_not_create_publishes_nothing_and_blames_no_rule(self):
        # Um nome de 300 bytes cabe na árvore do git, mas não no disco: o checkout avisa e sai com 0.
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        self.push_source()
        name = "A" * 300 + ".md"
        blob = self.git("hash-object", "-w", "wiki/Home.md", cwd=self.source).strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},wiki/{name}", cwd=self.source)
        code, output = self.run_workflow(self.commit_and_push())
        self.assertEqual(code, 1, output)
        self.assertIn(f"::error title=Página não criada::O checkout não criou wiki/{name}: confira o erro do git"
                      " logo acima. Nada foi publicado.", output)
        self.assertNotIn("Página transformada", output)
        self.assertNotIn("wiki/ sem problemas.", output)
        self.assert_nothing_published(before)
        self.assert_no_token(output)

    def test_a_gitattributes_rule_that_keeps_the_pages_publishes(self):
        rules = {"outro arquivo": "README.md text eol=crlf\n", "texto automático": "* text=auto\n"}
        self.seed_wiki()
        for label, rule in rules.items():
            with self.subTest(case=label):
                sha = self.push_source({"Pagina.md": f"# Página, {label}\n"},
                                       lambda wiki, rule=rule: write(wiki.parent, ".gitattributes", rule))
                code, output = self.run_workflow(sha)
                self.assertEqual(code, 0, output)
                self.assertIn("wiki/ sem problemas.", output)
                for name, data in self.pages.items():
                    self.assertEqual(self.wiki_git("show", f"master:{name}", text=False), data)

    def test_hostile_names_do_not_break_the_byte_comparison_nor_reach_the_log(self):
        # No passo buscar, os nomes ainda não foram conferidos: sem regra, quem os reprova é o conferidor;
        # com uma regra que troca a página, o nome sai limpo na mensagem.
        names = {
            "Com espaço.md": "Com?espa??o.md", "a::b.md": "a??b.md", "-hifen.md": "-hifen.md",
            "Pagina\n::error title=injetado::sim.md": "Pagina???error?title?injetado??sim.md",
        }
        self.seed_wiki()
        before = self.wiki_git("log", "--format=%H", "master")
        for name, shown in names.items():
            rules = {"": "nome fora da regra", "wiki/** ident\n": f"O checkout transformou wiki/{shown}:"}
            for rule, message in rules.items():
                with self.subTest(name=name, rule=rule):
                    sha = self.push_source({name: "$Id$\n"},
                                           lambda wiki, rule=rule: write(wiki.parent, ".gitattributes", rule))
                    code, output = self.run_workflow(sha)
                    self.assertEqual(code, 1, output)
                    self.assertIn(message, output)
                    self.assertEqual("O checkout transformou" in output, bool(rule), output)
                    self.assertNotIn("\n::error title=injetado", output)
                    self.assert_nothing_published(before)

    def test_a_commit_outside_the_format_is_refused_before_any_fetch(self):
        self.seed_wiki()
        sha = self.push_source()
        before = self.wiki_git("log", "--format=%H", "master")
        marker = Path(self.tmp.name) / "injetado"
        values = {
            "vazio": "", "curto": sha[:12], "maiúsculas": "A" * 40, "com espaço": f"{sha} ",
            "caractere de shell": f"{sha};touch {marker}", "substituição": f"$(touch {marker})",
            "quebra de linha no fim": f"{sha}\n", "quebra de linha no meio": f"{sha}\n{sha}",
        }
        for label, value in values.items():
            with self.subTest(case=label):
                code, output, _ = self.run_job("espelhar", sha, {"commit": value})
                self.assertEqual(code, 1, output)
                self.assertIn("::error title=Commit inválido::", output)
                self.assertFalse((self.runner / "espelhar" / "fonte").exists())
                self.assertFalse(marker.exists())
                self.assert_nothing_published(before)

    def test_a_second_run_of_the_same_commit_commits_nothing(self):
        self.seed_wiki()
        sha = self.push_source()
        self.assertEqual(self.run_workflow(sha)[0], 0)
        before = self.wiki_git("log", "--format=%H", "master")
        code, output = self.run_workflow(sha)
        self.assertEqual(code, 0, output)
        self.assertIn("Nada a publicar", output)
        self.assertEqual(self.wiki_git("log", "--format=%H", "master"), before)
        self.assert_no_token(output)

    def test_a_missing_wiki_fails_and_says_to_create_the_first_page(self):
        code, output = self.run_workflow(self.push_source())
        self.assertEqual(code, 1, output)
        self.assertIn("::error title=Wiki não encontrado::", output)
        self.assertIn("crie a primeira página pela aba Wiki", output)
        self.assert_no_token(output)

    def test_refusals_publish_nothing(self):
        # O job espelhar confere de novo nomes e tipos pelo git, mesmo depois do conferidor.
        def submodule(wiki):
            # Um repositório dentro de wiki/: o git add o grava como submódulo (modo 160000).
            self.git("-c", "init.defaultBranch=main", "init", "-q", str(wiki / "Modulo"))
            self.git("-c", "user.name=Teste", "-c", "user.email=teste@exemplo.invalid", "-c", "commit.gpgsign=false",
                     "commit", "-q", "--allow-empty", "-m", "interno", cwd=wiki / "Modulo")

        cases = {
            "link simbólico": (None, lambda wiki: os.symlink("Home.md", wiki / "Link.md"), "Link.md é um link simbólico"),
            "subpasta": ({"sub/Pagina.md": "x\n"}, None, "sub é uma pasta"),
            "submódulo": (None, submodule, "Modulo é um submódulo"),
            "espaço": ({"Com espaço.md": "x\n"}, None, "Com?espa??o.md não é nome de página"),
            "acento": ({"Configuração.md": "x\n"}, None, "não é nome de página"),
            "extensão": ({"Pagina.txt": "x\n"}, None, "Pagina.txt não é nome de página"),
            "dois pontos": ({"a::b.md": "x\n"}, None, "a??b.md não é nome de página"),
            "Windows": ({"CON.md": "x\n"}, None, "CON.md usa um nome que o Windows reserva"),
            "quebra de linha": ({"Pagina\n::error title=injetado::sim.md": "x\n"}, None, "Pagina???error"),
            "oculto": ({".oculto.md": "x\n"}, None, ".oculto.md não é nome de página"),
            "oculto sem .md": ({".nojekyll": ""}, None, ".nojekyll não é nome de página"),
            "sublinhado": ({"_Outra.md": "x\n"}, None, "_Outra.md não é nome de página"),
            "falta Home.md": ({"Home.md": None}, None, "Falta Home.md em wiki/."),
            "falta _Footer.md": ({"_Footer.md": None}, None, "Falta _Footer.md em wiki/."),
            # Sem a pasta wiki/, a comparação com a main recusa antes: ver o teste do commit fora da main.
            "wiki é um arquivo": (dict.fromkeys(SPECIAL_FILES), lambda wiki: wiki.write_text("x\n", encoding="utf-8"),
                                  "O commit não tem a pasta wiki/."),
        }
        self.seed_wiki()
        for label, (pages, prepare, message) in cases.items():
            with self.subTest(case=label):
                self.assert_refused(self.push_source(pages, prepare), message)

    def test_two_names_that_differ_only_by_case_publish_nothing(self):
        # O disco do Mac não guarda Home.md e home.md juntos: o segundo entra direto no índice do git.
        self.seed_wiki()
        self.push_source()
        blob = self.git("hash-object", "-w", "wiki/Home.md", cwd=self.source).strip()
        self.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo",
                 f"100644,{blob},wiki/home.md", cwd=self.source)
        self.assert_refused(self.commit_and_push(), "home.md só difere de outra página por maiúsculas.")

    def assert_refused(self, sha, message):
        """Roda só o job espelhar, como se o conferir tivesse passado, e espera a recusa."""
        before = self.wiki_git("log", "--format=%H", "master")
        code, output, _ = self.run_job("espelhar", sha, {"commit": sha})
        self.assertEqual(code, 1, output)
        self.assertIn("::error title=wiki/ recusada::", output)
        self.assertIn(message, output)
        self.assertIn("Nada foi publicado.", output)
        self.assertNotIn("\n::error title=injetado", output)
        # Nem o Wiki foi clonado: a conferência vem antes.
        self.assert_nothing_published(before)
        self.assert_no_token(output)


if __name__ == "__main__":
    unittest.main()
