import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKER_PATH = REPO_ROOT / "scripts" / "check-scope.py"
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


checker = load_module("check_scope_under_test", CHECKER_PATH)
installer = load_module("install_kit_for_scope_tests", INSTALLER_PATH)

GIT = shutil.which("git")
# Num gancho do git, estas variáveis apontariam o comando para outro repositório.
GIT_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
# Os repositórios de mentira não leem a configuração global nem a do sistema,
# para que assinatura de commit, ganchos ou aliases da máquina não mudem o teste.
ISOLATED_GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

STORY_TEMPLATE = """# Story / Task: Cancelar pedido (#12)

## Contexto
- **Requisito(s):** cancelar um pedido aberto
- **Arquivos a criar/editar:**
  - `src/pedidos/cancelar.py`
  - `src/pedidos/testes/`
  - `docs/*.md`
- **Padrões a seguir:** os do projeto

## Critérios de aceite
- [ ] o pedido cancelado some da lista
"""


def git_env():
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    env.update(ISOLATED_GIT)
    return env


class FakeRepo:
    """Um repositório git de mentira numa pasta temporária."""

    def __init__(self, root):
        if GIT is None:
            raise unittest.SkipTest("git indisponível")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.git("-c", "init.defaultBranch=main", "init", "-q")

    def git(self, *args):
        result = subprocess.run(
            [GIT, "-C", str(self.root), *args],
            check=True,
            capture_output=True,
            env=git_env(),
        )
        return result.stdout.decode("utf-8")

    def write(self, rel, text="conteúdo\n"):
        path = self.root.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def commit(self, message):
        self.git("add", "-A")
        self.git(
            "-c",
            "user.name=Teste",
            "-c",
            "user.email=teste@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--no-verify",
            "-m",
            message,
        )


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, ISOLATED_GIT), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = checker.main(list(args))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def repo_with_branch(tmp):
    """Repositório com a base em main e um ramo feature com mudanças já commitadas."""
    repo = FakeRepo(Path(tmp) / "projeto")
    repo.write("README.md", "projeto\n")
    repo.write("src/pedidos/listar.py", "def listar(): ...\n")
    repo.commit("base")
    repo.git("checkout", "-q", "-b", "feature")
    repo.write("src/pedidos/cancelar.py", "def cancelar(): ...\n")
    repo.write("src/pedidos/testes/test_cancelar.py", "def test(): ...\n")
    repo.write("src/outro.py", "print('fora')\n")
    repo.commit("feature")
    story = Path(tmp) / "story.md"
    story.write_text(STORY_TEMPLATE, encoding="utf-8")
    return repo, story


def touch_only(path):
    """Muda o carimbo de tempo do arquivo sem mudar o conteúdo."""
    info = path.stat()
    os.utime(path, (info.st_atime, info.st_mtime - 3600))


def snapshot(root):
    """Tudo o que existe na pasta, inclusive dentro de .git, com o conteúdo de cada arquivo."""
    result = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            if full.is_dir():
                result[rel] = ("dir",)
            else:
                result[rel] = ("file", full.read_bytes())
    return result


class ParseTests(unittest.TestCase):
    def test_reads_one_path_per_nested_item_between_backticks(self):
        parsed = checker.parse_scope_list(STORY_TEMPLATE)
        self.assertTrue(parsed.label_found)
        self.assertEqual(parsed.entries, ["src/pedidos/cancelar.py", "src/pedidos/testes/", "docs/*.md"])
        self.assertEqual(parsed.warnings, [])

    def test_only_the_first_code_span_of_an_item_is_the_path(self):
        text = "- **Arquivos a criar/editar:**\n  - `src/a.py`: segue o padrão de `src/b.py`\n"
        self.assertEqual(checker.parse_scope_list(text).entries, ["src/a.py"])

    def test_another_path_in_the_same_item_is_not_read_and_gets_a_warning(self):
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `src/a.py` e `README.md`\n"
            "  - `src/c.py`, rodado com `--forca` e `npm run build`\n"
        )
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py", "src/c.py"])
        # Um trecho sem barra nem extensão, como uma opção ou um comando, não é caminho.
        self.assertEqual(len(parsed.warnings), 1)
        self.assertIn("só o primeiro é lido", parsed.warnings[0])
        self.assertIn("README.md", parsed.warnings[0])

    def test_item_without_backticks_is_ignored_with_a_warning(self):
        text = "- **Arquivos a criar/editar:**\n  - `src/a.py`\n  - criar o serviço de pedidos\n"
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py"])
        self.assertEqual(len(parsed.warnings), 1)
        self.assertIn("criar o serviço de pedidos", parsed.warnings[0])

    def test_list_ends_at_the_next_field(self):
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `src/a.py`\n"
            "- **Padrões a seguir:**\n"
            "  - `src/fora.py`\n"
        )
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py"])
        self.assertEqual(parsed.warnings, [])

    def test_list_ends_at_a_heading_or_at_text_after_a_blank_line(self):
        heading = "- **Arquivos a criar/editar:**\n  - `src/a.py`\n\n## Critérios de aceite\n- [ ] `src/fora.py`\n"
        text = "- **Arquivos a criar/editar:**\n  - `src/a.py`\n\nTexto depois da lista.\n\n- `src/fora.py`\n"
        for case in (heading, text):
            parsed = checker.parse_scope_list(case)
            self.assertEqual(parsed.entries, ["src/a.py"])
            self.assertEqual(parsed.warnings, [])

    def test_blank_lines_inside_the_list_do_not_end_it(self):
        loose = "- **Arquivos a criar/editar:**\n\n  - `src/a.py`\n\n  - `src/coração.py`\n"
        self.assertEqual(checker.parse_scope_list(loose).entries, ["src/a.py", "src/coração.py"])

    def test_continuation_lines_belong_to_the_item(self):
        # Como na quebra de linha de um formatador de Markdown.
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `src/a.py`: um item longo\n"
            "    que continua na linha de baixo\n"
            "  - o serviço de pedidos, que fica em\n"
            "    `src/servico.py`\n"
            "  - `src/b.py`\n"
        )
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py", "src/servico.py", "src/b.py"])
        self.assertEqual(parsed.warnings, [])

    def test_sub_items_are_not_paths_and_get_a_warning(self):
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `src/a.py`\n"
            "    - segue o padrão de `docs/y.md`\n"
            "      que continua aqui com `docs/z.md`\n"
            "  - `src/b.py`\n"
        )
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py", "src/b.py"])
        self.assertEqual(len(parsed.warnings), 1)
        self.assertIn("subitem", parsed.warnings[0])
        self.assertIn("docs/y.md", parsed.warnings[0])

    def test_a_line_that_interrupts_the_list_gives_a_warning(self):
        text = "- **Arquivos a criar/editar:**\n  - `src/a.py`\nTexto no meio da lista\n  - `src/b.py`\n"
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py"])
        self.assertEqual(len(parsed.warnings), 1)
        self.assertIn("linha 3", parsed.warnings[0])
        self.assertIn("Texto no meio da lista", parsed.warnings[0])

    def test_a_list_inside_a_code_block_is_not_read(self):
        text = "Exemplo:\n\n```markdown\n- **Arquivos a criar/editar:**\n  - `src/a.py`\n```\n"
        parsed = checker.parse_scope_list(text)
        self.assertFalse(parsed.label_found)
        self.assertEqual(parsed.entries, [])
        tilde = "~~~~\n- **Arquivos a criar/editar:**\n  - `src/a.py`\n~~~\n~~~~\n"
        self.assertFalse(checker.parse_scope_list(tilde).label_found)

    def test_a_code_block_inside_the_list_is_skipped(self):
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `src/a.py`\n"
            "    ```\n"
            "  - `src/dentro-do-bloco.py`\n"
            "    ```\n"
            "  - `src/c.py`\n"
        )
        self.assertEqual(checker.parse_scope_list(text).entries, ["src/a.py", "src/c.py"])

    def test_a_plan_with_several_tasks_gives_the_union_of_the_lists(self):
        text = (
            "## Task 1\n- **Arquivos a criar/editar:**\n  - `src/a.py`\n  - `src/b.py`\n\n"
            "## Task 2\n- **Arquivos a criar/editar:**\n  - `src/b.py`\n  - `src/c.py`\n"
        )
        self.assertEqual(checker.parse_scope_list(text).entries, ["src/a.py", "src/b.py", "src/c.py"])

    def test_missing_label_and_empty_label_are_told_apart(self):
        absent = checker.parse_scope_list("# Story\n\n## Objetivo\nalgo\n")
        self.assertFalse(absent.label_found)
        self.assertEqual(absent.entries, [])
        template = (REPO_ROOT / "templates" / "story.template.md").read_text(encoding="utf-8")
        empty = checker.parse_scope_list(template)
        self.assertTrue(empty.label_found)
        self.assertEqual(empty.entries, [])
        # Os marcadores do modelo não viram caminhos, mas aparecem nos avisos.
        self.assertEqual(len(empty.warnings), 2)
        self.assertIn("marcador do modelo", empty.warnings[0])

    def test_paths_written_on_the_label_line_are_not_read_and_get_a_warning(self):
        parsed = checker.parse_scope_list("- **Arquivos a criar/editar:** `src/a.py`, `src/b.py`\n")
        self.assertTrue(parsed.label_found)
        self.assertEqual(parsed.entries, [])
        self.assertIn("um por item", parsed.warnings[0])

    def test_unsafe_entries_are_ignored_with_a_warning(self):
        text = (
            "- **Arquivos a criar/editar:**\n"
            "  - `/etc/passwd`\n"
            "  - `../fora.py`\n"
            "  - `./src/a.py`\n"
            "  - `src\\b.py`\n"
        )
        parsed = checker.parse_scope_list(text)
        self.assertEqual(parsed.entries, ["src/a.py", "src/b.py"])
        self.assertEqual(len(parsed.warnings), 2)


PLAN = """# Plano de implementação

## Fase 1: pedidos

### Task 1: Cancelar pedido
- **Arquivos a criar/editar:**
  - `src/a.py`

### Task 10: Listar pedidos
- **Arquivos a criar/editar:**
  - `src/b.py`

```markdown
## Task 2: exemplo dentro de um bloco de código
- **Arquivos a criar/editar:**
  - `src/exemplo.py`
```

## Fase 2: relatórios

### Task 2: Relatório de pedidos ###
- **Arquivos a criar/editar:**
  - `src/c.py`
"""


class SectionTests(unittest.TestCase):
    def entries(self, *titles):
        return checker.parse_scope_list(checker.select_sections(PLAN, list(titles), "plano.md")).entries

    def test_a_section_goes_until_the_next_title_of_the_same_level_or_above(self):
        self.assertEqual(self.entries("Task 1"), ["src/a.py"])
        self.assertEqual(self.entries("Fase 1"), ["src/a.py", "src/b.py"])
        self.assertEqual(self.entries("Fase 2"), ["src/c.py"])

    def test_the_title_matches_by_its_beginning_up_to_a_word_boundary(self):
        # "Task 1" não pega "Task 10"; maiúsculas, espaços e os # do fim não contam.
        self.assertEqual(self.entries("Task 10"), ["src/b.py"])
        self.assertEqual(self.entries("task  2: relatório"), ["src/c.py"])

    def test_several_sections_give_the_union_of_their_lists(self):
        self.assertEqual(self.entries("Task 10", "Task 2"), ["src/b.py", "src/c.py"])

    def test_a_title_inside_a_code_block_is_not_a_section(self):
        self.assertNotIn("src/exemplo.py", self.entries("Task 2"))
        self.assertNotIn("src/exemplo.py", self.entries("Fase 1"))

    def test_warnings_cite_the_line_of_the_file(self):
        text = (
            "# Plano\n\n## Task 1\n- **Arquivos a criar/editar:**\n  - `src/a.py`\n\n"
            "## Task 2\n- **Arquivos a criar/editar:**\n  - `src/b.py`\nTexto no meio\n  - `src/c.py`\n"
        )
        parsed = checker.parse_scope_list(checker.select_sections(text, ["Task 2"], "plano.md"))
        self.assertEqual(parsed.entries, ["src/b.py"])
        self.assertEqual(len(parsed.warnings), 1)
        self.assertIn("linha 10", parsed.warnings[0])

    def test_a_section_that_does_not_exist_is_a_usage_error(self):
        with self.assertRaises(checker.UsageError) as caught:
            checker.select_sections(PLAN, ["Task 3"], "plano.md")
        self.assertIn("Task 3", str(caught.exception))
        self.assertIn("plano.md", str(caught.exception))
        with self.assertRaises(checker.UsageError):
            checker.select_sections(PLAN, ["  "], "plano.md")

    def test_a_beginning_shared_by_several_titles_is_a_usage_error(self):
        text = (
            "# Plano\n\n## Task 1: API\n- **Arquivos a criar/editar:**\n  - `src/api.py`\n\n"
            "## Task 1: UI\n- **Arquivos a criar/editar:**\n  - `src/ui.py`\n"
        )
        with self.assertRaises(checker.UsageError) as caught:
            checker.select_sections(text, ["Task 1"], "plano.md")
        self.assertIn("'Task 1: API' (linha 3)", str(caught.exception))
        self.assertIn("'Task 1: UI' (linha 7)", str(caught.exception))

        def entries(*titles):
            return checker.parse_scope_list(checker.select_sections(text, list(titles), "plano.md")).entries

        # Um começo que só um título tem escolhe uma seção; repetir a opção junta as duas de propósito.
        self.assertEqual(entries("Task 1: API"), ["src/api.py"])
        self.assertEqual(entries("Task 1: UI", "Task 1: API"), ["src/api.py", "src/ui.py"])

    def test_the_whole_title_picks_its_section_even_when_it_begins_another_title(self):
        text = (
            "## Task 3\n- **Arquivos a criar/editar:**\n  - `src/a.py`\n\n"
            "## Task 3.1\n- **Arquivos a criar/editar:**\n  - `src/b.py`\n"
        )
        selected = checker.select_sections(text, ["task 3"], "plano.md")
        self.assertEqual(checker.parse_scope_list(selected).entries, ["src/a.py"])

    def test_an_ambiguous_section_does_not_accept_a_file_of_the_other_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            plan = Path(tmp) / "plano.md"
            plan.write_text(
                "# Plano\n\n## Task 1: API\n- **Arquivos a criar/editar:**\n"
                "  - `src/pedidos/cancelar.py`\n  - `src/pedidos/testes/`\n\n"
                "## Task 1: UI\n- **Arquivos a criar/editar:**\n  - `src/outro.py`\n",
                encoding="utf-8",
            )
            code, out, err = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 1", "--json")
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("'Task 1: UI'", json.loads(out)["erro"])
            self.assertIn("'Task 1: API'", err)

            code, out, _ = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 1: API", "--json")
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)
            self.assertEqual(json.loads(out)["fora_da_lista"], ["src/outro.py"])


    def test_section_option_reads_only_the_chosen_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            plan = Path(tmp) / "plano.md"
            plan.write_text(
                PLAN.replace("`src/a.py`", "`src/pedidos/cancelar.py`\n  - `src/pedidos/testes/`").replace(
                    "`src/b.py`", "`src/outro.py`"
                ),
                encoding="utf-8",
            )
            code, out, _ = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 1", "--json")
            data = json.loads(out)
            self.assertEqual(data["secoes"], ["Task 1"])
            self.assertEqual(data["lista"], ["src/pedidos/cancelar.py", "src/pedidos/testes/"])
            self.assertEqual(data["fora_da_lista"], ["src/outro.py"])
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)

            code, out, _ = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 1")
            self.assertIn("Seções: 'Task 1'", out)

            code, out, err = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 9")
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("Task 9", err)

    def test_a_section_without_the_list_says_which_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            plan = Path(tmp) / "plano.md"
            plan.write_text("# Plano\n\n## Task 1: sem lista\nalgo\n\n## Task 2\n" + STORY_TEMPLATE, encoding="utf-8")
            code, out, _ = run_cli(str(plan), "--base", "main", "--repo", str(repo.root), "--secao", "Task 1", "--json")
            data = json.loads(out)
            self.assertEqual(code, checker.EXIT_NO_LIST)
            self.assertIn("Não achei a lista de arquivos", data["motivo"])
            self.assertIn("'Task 1'", data["motivo"])

class MatchTests(unittest.TestCase):
    def test_exact_path(self):
        self.assertTrue(checker.entry_matches("src/a.py", "src/a.py"))
        self.assertFalse(checker.entry_matches("src/a.py", "src/a.pyc"))
        self.assertFalse(checker.entry_matches("src/a.py", "outro/src/a.py"))

    def test_folder_ending_in_slash_covers_everything_below(self):
        self.assertTrue(checker.entry_matches("src/", "src/a.py"))
        self.assertTrue(checker.entry_matches("src/", "src/x/y/a.py"))
        # O próprio caminho da pasta aparece no diff quando ela é um submódulo.
        self.assertTrue(checker.entry_matches("src/", "src"))
        self.assertFalse(checker.entry_matches("src/", "srcx/a.py"))

    def test_item_without_wildcard_covers_what_is_below_it_without_looking_at_the_disk(self):
        # Arquivo e pasta não dividem o mesmo nome; a pasta pode ter sido apagada no ramo.
        self.assertTrue(checker.entry_matches("src", "src/a.py"))
        self.assertTrue(checker.entry_matches("src/velho", "src/velho/x/y.py"))
        self.assertFalse(checker.entry_matches("src", "srcx/a.py"))
        # Com curinga e sem barra no fim, o item cobre só o que ele mesmo casa.
        self.assertFalse(checker.entry_matches("src/*", "src/x/a.py"))

    def test_star_does_not_cross_a_slash(self):
        self.assertTrue(checker.entry_matches("docs/*.md", "docs/a.md"))
        self.assertFalse(checker.entry_matches("docs/*.md", "docs/sub/a.md"))
        self.assertTrue(checker.entry_matches("src/?.py", "src/a.py"))
        self.assertFalse(checker.entry_matches("src/?.py", "src/ab.py"))

    def test_double_star_covers_any_number_of_folders(self):
        self.assertTrue(checker.entry_matches("src/**/test_*.py", "src/test_a.py"))
        self.assertTrue(checker.entry_matches("src/**/test_*.py", "src/x/y/test_a.py"))
        self.assertFalse(checker.entry_matches("src/**/test_*.py", "lib/test_a.py"))
        self.assertTrue(checker.entry_matches("src/**", "src/x/a.py"))
        self.assertFalse(checker.entry_matches("src/**", "src"))

    def test_brackets_are_plain_text(self):
        # As rotas dinâmicas de vários frameworks usam colchetes no nome da pasta.
        self.assertTrue(checker.entry_matches("app/[slug]/page.tsx", "app/[slug]/page.tsx"))
        self.assertTrue(checker.entry_matches("app/[slug]/*.tsx", "app/[slug]/page.tsx"))
        self.assertTrue(checker.entry_matches("app/[slug]/", "app/[slug]/page.tsx"))
        self.assertTrue(checker.entry_matches("app/[[...slug]]/page.tsx", "app/[[...slug]]/page.tsx"))
        self.assertFalse(checker.entry_matches("src/[ab].py", "src/a.py"))
        self.assertFalse(checker.has_wildcard("app/[slug]"))

    def test_accents_match_in_either_unicode_form(self):
        # Alguns editores gravam os acentos decompostos (NFD), e o git pode devolver NFC.
        nfc = unicodedata.normalize("NFC", "src/coração.py")
        nfd = unicodedata.normalize("NFD", "src/coração.py")
        self.assertNotEqual(nfc, nfd)
        self.assertTrue(checker.entry_matches(nfd, nfc))
        self.assertTrue(checker.entry_matches(nfc, nfd))
        self.assertTrue(checker.entry_matches(unicodedata.normalize("NFD", "docs/ações/"), "docs/ações/a.md"))

    def test_matching_is_case_sensitive(self):
        self.assertFalse(checker.entry_matches("src/A.py", "src/a.py"))


class CheckTests(unittest.TestCase):
    def test_reports_files_outside_the_list_and_list_entries_not_touched(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            code, out, err = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE, out + err)
            outside = out.split("Fora da lista", 1)[1].split("\n\n", 1)[0]
            self.assertIn("src/outro.py", outside)
            self.assertNotIn("src/pedidos/cancelar.py", outside)
            untouched = out.split("Da lista e não tocados", 1)[1].split("\n\n", 1)[0]
            self.assertIn("docs/*.md", untouched)
            self.assertNotIn("src/pedidos/testes/", untouched)
            self.assertIn("Resumo: mudados 3, na lista 2, fora da lista 1, da lista e não tocados 1.", out)
            self.assertIn("a pessoa", out)

    def test_exit_zero_when_every_changed_file_is_in_the_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text(STORY_TEMPLATE.replace("`docs/*.md`", "`src/outro.py`"), encoding="utf-8")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OK, out)
            self.assertNotIn("Fora da lista", out)
            self.assertIn("fora da lista 0", out)

    def test_untouched_list_entries_alone_do_not_change_the_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text(
                STORY_TEMPLATE.replace("`docs/*.md`", "`src/outro.py`\n  - `src/nunca.py`"),
                encoding="utf-8",
            )
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OK, out)
            self.assertIn("src/nunca.py", out.split("Da lista e não tocados", 1)[1])

    def test_only_the_branch_changes_count_not_what_moved_on_the_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.git("checkout", "-q", "main")
            repo.write("src/so-na-main.py", "x\n")
            repo.commit("main andou")
            repo.git("checkout", "-q", "feature")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)
            self.assertNotIn("so-na-main", out)

    def test_uncommitted_changes_count_only_when_asked(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text(STORY_TEMPLATE.replace("`docs/*.md`", "`src/outro.py`"), encoding="utf-8")
            repo.write("src/pedidos/listar.py", "def listar(): return []\n")  # mudado e não adicionado
            repo.write("src/preparado.py", "x\n")
            repo.git("add", "src/preparado.py")  # no índice, sem commit
            repo.write("src/novo solto.py", "x\n")  # fora do git, com espaço no nome
            repo.write(".gitignore", "*.log\n")
            repo.write("depuracao.log", "x\n")  # ignorado pelo .gitignore

            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OK, out)
            self.assertNotIn("listar.py", out)

            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--nao-commitados")
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE, out)
            outside = out.split("Fora da lista", 1)[1].split("\n\n", 1)[0]
            for name in ("src/pedidos/listar.py", "src/preparado.py", "src/novo solto.py", ".gitignore"):
                self.assertIn(name, outside)
            self.assertNotIn("depuracao.log", out)

    def test_a_file_with_only_its_timestamp_changed_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.git("status", "--porcelain=v1")
            touch_only(repo.root / "src" / "pedidos" / "listar.py")
            index_before = (repo.root / ".git" / "index").read_bytes()
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--nao-commitados", "--json")
            data = json.loads(out)
            self.assertNotIn("src/pedidos/listar.py", data["mudados"])
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)
            self.assertEqual((repo.root / ".git" / "index").read_bytes(), index_before)

    def test_a_rename_counts_the_old_and_the_new_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.git("mv", "src/pedidos/listar.py", "src/pedidos/listagem.py")
            repo.commit("renomeia")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertIn("src/pedidos/listar.py", data["fora_da_lista"])
            self.assertIn("src/pedidos/listagem.py", data["fora_da_lista"])
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)

    def test_paths_are_relative_to_the_repository_root_from_a_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root / "src" / "pedidos"), "--json")
            data = json.loads(out)
            self.assertEqual(data["fora_da_lista"], ["src/outro.py"])
            self.assertEqual(Path(data["repositorio"]).resolve(), repo.root.resolve())
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)

    def test_an_existing_folder_listed_without_slash_covers_its_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text(
                STORY_TEMPLATE.replace("`src/pedidos/testes/`", "`src/pedidos/testes`").replace(
                    "`docs/*.md`", "`src/outro.py`"
                ),
                encoding="utf-8",
            )
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_OK, out)

    def test_a_folder_deleted_in_the_branch_and_listed_without_slash_covers_its_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = FakeRepo(Path(tmp) / "projeto")
            repo.write("README.md", "projeto\n")
            repo.write("src/velho/x.py", "x\n")
            repo.write("src/velho/y.py", "y\n")
            repo.commit("base")
            repo.git("checkout", "-q", "-b", "feature")
            repo.git("rm", "-r", "-q", "src/velho")
            repo.commit("apaga a pasta velha")
            self.assertFalse((repo.root / "src" / "velho").exists())
            story = Path(tmp) / "story.md"
            story.write_text("- **Arquivos a criar/editar:**\n  - `src/velho`\n", encoding="utf-8")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertEqual(data["mudados"], ["src/velho/x.py", "src/velho/y.py"])
            self.assertEqual(data["fora_da_lista"], [])
            self.assertEqual(data["nao_tocados"], [])
            self.assertEqual(code, checker.EXIT_OK)

    def test_a_story_written_with_decomposed_accents_matches_the_git_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.write("src/pedidos/ação.py", "x\n")
            repo.commit("acento")
            listed = unicodedata.normalize("NFD", "`src/outro.py`\n  - `src/pedidos/ação.py`")
            story.write_text(STORY_TEMPLATE.replace("`docs/*.md`", listed), encoding="utf-8")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertEqual(data["fora_da_lista"], [])
            self.assertEqual(data["nao_tocados"], [])
            self.assertEqual(code, checker.EXIT_OK)

    def test_a_path_with_brackets_matches_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.write("app/[slug]/page.tsx", "export default 1\n")
            repo.write("app/[id]/page.tsx", "export default 2\n")
            repo.commit("rotas")
            story.write_text(
                STORY_TEMPLATE.replace("`docs/*.md`", "`src/outro.py`\n  - `app/[slug]/page.tsx`\n  - `app/[id]`"),
                encoding="utf-8",
            )
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertEqual(data["fora_da_lista"], [])
            self.assertEqual(data["nao_tocados"], [])
            self.assertEqual(code, checker.EXIT_OK)

    def test_json_output_for_agents(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            code, out, err = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertEqual(data["versao"], 1)
            self.assertTrue(data["lista_encontrada"])
            self.assertEqual(data["lista"], ["src/pedidos/cancelar.py", "src/pedidos/testes/", "docs/*.md"])
            self.assertEqual(
                data["mudados"],
                ["src/outro.py", "src/pedidos/cancelar.py", "src/pedidos/testes/test_cancelar.py"],
            )
            self.assertEqual(data["fora_da_lista"], ["src/outro.py"])
            self.assertEqual(data["nao_tocados"], ["docs/*.md"])
            self.assertEqual(data["base"], "main")
            self.assertFalse(data["nao_commitados"])
            self.assertEqual(data["avisos"], [])
            self.assertEqual(data["codigo_saida"], code)
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)
            self.assertEqual(err, "")

    def test_never_changes_the_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.write("src/pedidos/listar.py", "mudado\n")
            repo.write("src/preparado.py", "x\n")
            repo.git("add", "src/preparado.py")
            repo.write("solto.txt", "x\n")
            # O git status pode regravar o índice; ele roda antes da foto, não entre as duas.
            status_before = repo.git("status", "--porcelain=v1", "-uall")
            # Um arquivo rastreado só com o carimbo de tempo mudado, como depois de um
            # formatador ou de um checkout: o git diff da árvore regravaria o índice.
            touch_only(repo.root / "README.md")
            before = snapshot(repo.root)
            for extra in ((), ("--nao-commitados",), ("--json",), ("--nao-commitados", "--json")):
                run_cli(str(story), "--base", "main", "--repo", str(repo.root), *extra)
            self.assertEqual(snapshot(repo.root), before)
            self.assertEqual(repo.git("status", "--porcelain=v1", "-uall"), status_before)

    def test_names_with_accents_and_spaces_links_and_submodules(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            library = FakeRepo(Path(tmp) / "biblioteca")
            library.write("lib.py", "x\n")
            library.commit("biblioteca")
            repo.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(library.root), "vendor/sub")
            repo.write("src/pedidos/coração.py", "x\n")
            repo.write("src/nome com espaço.py", "x\n")
            try:
                os.symlink("src/pedidos", repo.root / "linkdir")
            except OSError as exc:
                self.skipTest(f"links simbólicos indisponíveis: {exc}")
            repo.commit("nomes difíceis")
            listed = "`src/outro.py`\n  - `src/pedidos/coração.py`\n  - `src/nome com espaço.py`\n" + (
                "  - `linkdir`\n  - `vendor/sub`\n  - `.gitmodules`"
            )
            story.write_text(STORY_TEMPLATE.replace("`docs/*.md`", listed), encoding="utf-8")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            expected = [
                ".gitmodules",
                "linkdir",
                "src/nome com espaço.py",
                "src/outro.py",
                "src/pedidos/cancelar.py",
                "src/pedidos/coração.py",
                "src/pedidos/testes/test_cancelar.py",
                "vendor/sub",
            ]
            self.assertEqual(data["mudados"], expected)
            self.assertEqual(data["fora_da_lista"], [])
            self.assertEqual(data["nao_tocados"], [])
            self.assertEqual(code, checker.EXIT_OK)

    def test_git_variables_from_a_hook_do_not_point_to_another_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            other = FakeRepo(Path(tmp) / "outro")
            other.write("README.md", "outro\n")
            other.commit("outro")
            hook_env = {
                "GIT_DIR": str(other.root / ".git"),
                "GIT_WORK_TREE": str(other.root),
                "GIT_INDEX_FILE": str(other.root / ".git" / "index"),
            }
            with mock.patch.dict(os.environ, hook_env):
                code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertEqual(Path(data["repositorio"]).resolve(), repo.root.resolve())
            self.assertEqual(data["fora_da_lista"], ["src/outro.py"])
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)

    def test_unsets_the_same_git_variables_as_the_installer(self):
        self.assertEqual(checker.GIT_REDIRECT_VARS, installer.GIT_REDIRECT_VARS)

    def test_git_config_and_shallow_file_from_the_environment_do_not_change_the_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            repo.write("src/novo.py", "print('novo')\n")
            ignore = Path(tmp) / "ignorar"
            ignore.write_text("*\n", encoding="utf-8")
            shallow = Path(tmp) / "raso"
            shallow.write_text(repo.git("rev-parse", "HEAD"), encoding="utf-8")
            cases = {
                "configuração": {
                    "GIT_CONFIG_COUNT": "1",
                    "GIT_CONFIG_KEY_0": "core.excludesFile",
                    "GIT_CONFIG_VALUE_0": str(ignore),
                },
                "clone raso": {"GIT_SHALLOW_FILE": str(shallow)},
            }
            for name, extra in cases.items():
                with self.subTest(caso=name), mock.patch.dict(os.environ, {**ISOLATED_GIT, **extra}):
                    code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--nao-commitados", "--json")
                    self.assertEqual(json.loads(out).get("fora_da_lista"), ["src/novo.py", "src/outro.py"])
                    self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE)


# Um caractere que a cp1252 de um console do Windows não tem.
OUTSIDE_CP1252 = chr(0x0151)


class JsonEncodingTests(unittest.TestCase):
    """O --json sai em UTF-8, com os acentos como estão, qualquer que seja a codificação do terminal."""

    def run_redirected(self, tmp, *args):
        """Roda num console em cp1252, com a saída redirecionada para um arquivo."""
        output = Path(tmp) / "saida.json"
        env = {**git_env(), "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        with output.open("wb") as handle:
            result = subprocess.run(
                [sys.executable, "-B", str(CHECKER_PATH), *args],
                stdout=handle,
                stderr=subprocess.PIPE,
                env=env,
                cwd=tmp,
                timeout=120,
            )
        return result.returncode, output.read_bytes(), result.stderr.decode("utf-8", errors="replace")

    def test_the_json_is_utf8_even_in_a_cp1252_console(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            changed = f"src/ação-{OUTSIDE_CP1252}.py"
            repo.write(changed, "x\n")
            repo.commit("arquivo com acento")
            story = Path(tmp) / f"história-{OUTSIDE_CP1252}.md"
            story.write_text(STORY_TEMPLATE, encoding="utf-8")
            args = (str(story), "--base", "main", "--repo", str(repo.root), "--json")
            code, raw, err = self.run_redirected(tmp, *args)
            self.assertEqual(code, checker.EXIT_OUT_OF_SCOPE, err)
            self.assertNotIn("Traceback", err)
            text = raw.decode("utf-8")
            self.assertIn(changed, text)
            self.assertIn(story.name, text)
            data = json.loads(text)
            self.assertEqual(data["story"], str(story))
            self.assertEqual(data["fora_da_lista"], [changed, "src/outro.py"])
            # O mesmo JSON que sai sem redirecionar, com os acentos como estão.
            _, out, _ = run_cli(*args)
            self.assertIn(changed, out)
            self.assertEqual(json.loads(out), data)
            # O erro de uso também sai em UTF-8.
            missing = Path(tmp) / f"não-existe-{OUTSIDE_CP1252}.md"
            code, raw, err = self.run_redirected(tmp, str(missing), "--base", "main", "--repo", str(repo.root), "--json")
            self.assertEqual(code, checker.EXIT_ERROR, err)
            self.assertNotIn("Traceback", err)
            self.assertIn(str(missing), json.loads(raw.decode("utf-8"))["erro"])

    def test_a_name_that_is_not_utf8_comes_out_escaped(self):
        # Um nome que não é UTF-8 chega do git com um substituto solto, que o UTF-8 não grava.
        name = "src/a" + chr(0xDCFF) + ".py"
        text = checker._json_text({"mudados": [name], "motivo": "não"})
        self.assertIn("não", text)
        self.assertEqual(json.loads(text.encode("utf-8").decode("utf-8"))["mudados"], [name])


class NoListTests(unittest.TestCase):
    def test_story_without_the_field_says_so_and_uses_its_own_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text("# Story\n\n## Objetivo\nalgo\n", encoding="utf-8")
            code, out, err = run_cli(str(story), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_NO_LIST)
            message = out + err
            self.assertIn("Não achei a lista de arquivos", message)
            self.assertIn("**Arquivos a criar/editar:**", message)
            self.assertIn("templates/story.template.md", message)

    def test_field_without_paths_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            template = REPO_ROOT / "templates" / "story.template.md"
            code, out, err = run_cli(str(template), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_NO_LIST)
            self.assertIn("não tem nenhum caminho entre crases", out + err)

    def test_no_list_in_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            story.write_text("# Story\n", encoding="utf-8")
            code, out, _ = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            data = json.loads(out)
            self.assertFalse(data["lista_encontrada"])
            self.assertIn("Não achei a lista de arquivos", data["motivo"])
            self.assertEqual(data["codigo_saida"], checker.EXIT_NO_LIST)
            self.assertEqual(code, checker.EXIT_NO_LIST)


class ErrorTests(unittest.TestCase):
    def test_unknown_base_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            code, _, err = run_cli(str(story), "--base", "nao-existe", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("nao-existe", err)

    def test_missing_story_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, _ = repo_with_branch(tmp)
            code, _, err = run_cli(str(Path(tmp) / "sumiu.md"), "--base", "main", "--repo", str(repo.root))
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("sumiu.md", err)

    def test_folder_outside_git_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            story = Path(tmp) / "story.md"
            story.write_text(STORY_TEMPLATE, encoding="utf-8")
            plain = Path(tmp) / "sem-git"
            plain.mkdir()
            with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": tmp}):
                code, out, err = run_cli(str(story), "--base", "main", "--repo", str(plain), "--json")
            self.assertEqual(code, checker.EXIT_ERROR)
            data = json.loads(out)
            self.assertEqual(data["codigo_saida"], checker.EXIT_ERROR)
            self.assertIn("git", data["erro"])
            self.assertIn("Erro:", err)

    def test_missing_repository_folder_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, story = repo_with_branch(tmp)
            code, _, err = run_cli(str(story), "--base", "main", "--repo", str(Path(tmp) / "nao-existe"))
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("nao-existe", err)

    def test_a_base_that_looks_like_an_option_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, story = repo_with_branch(tmp)
            for base in ("--output=x", "-p", " "):
                code, _, err = run_cli(str(story), f"--base={base}", "--repo", str(repo.root))
                self.assertEqual(code, checker.EXIT_ERROR, base)
                self.assertIn("base inválida", err)
            self.assertEqual(sorted(path.name for path in repo.root.iterdir()), [".git", "README.md", "src"])

    def test_repository_without_any_commit_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = FakeRepo(Path(tmp) / "vazio")
            story = Path(tmp) / "story.md"
            story.write_text(STORY_TEMPLATE, encoding="utf-8")
            code, out, err = run_cli(str(story), "--base", "main", "--repo", str(repo.root), "--json")
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("ainda não tem commit", json.loads(out)["erro"])
            self.assertIn("ainda não tem commit", err)

    def test_ctrl_c_has_its_own_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, story = repo_with_branch(tmp)
            with mock.patch.object(checker, "check", side_effect=KeyboardInterrupt):
                code, out, err = run_cli(str(story), "--base", "main", "--json")
            self.assertEqual(code, checker.EXIT_INTERRUPTED)
            self.assertEqual(json.loads(out)["codigo_saida"], checker.EXIT_INTERRUPTED)
            self.assertIn("interrompido", err)

    def test_base_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, story = repo_with_branch(tmp)
            code, _, err = run_cli(str(story))
            self.assertEqual(code, checker.EXIT_ERROR)
            self.assertIn("--base", err)


class ManifestTests(unittest.TestCase):
    def test_the_script_is_installed_and_its_test_stays_in_the_kit(self):
        manifest = installer.load_manifest(REPO_ROOT)
        self.assertEqual(installer.classes_of("scripts/check-scope.py", manifest), ["install"])
        self.assertEqual(installer.classes_of("tests/test_check_scope.py", manifest), ["kit_only"])


if __name__ == "__main__":
    unittest.main()
