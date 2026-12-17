"""Testes do registro de instalação e do modo de atualizar do scripts/install-kit.py.

Os testes usam um kit pequeno, montado numa pasta temporária com a própria
lista de instalação e, quando pedem histórico, com um repositório git de
mentira. Os repositórios não leem a configuração global nem a do sistema.
"""

import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"


def load_module(name, path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = load_module("install_kit_record_under_test", INSTALLER_PATH)

RECORD = ".symbiote-ai/instalacao.json"
GIT = shutil.which("git")
# Num gancho do git, estas variáveis apontariam o comando para outro repositório.
GIT_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
# Os repositórios de mentira não leem a configuração global nem a do sistema, e usam refs em arquivos.
ISOLATED_GIT = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_DEFAULT_REF_FORMAT": "files",
}
COMMITTER = (
    "-c",
    "user.name=Teste",
    "-c",
    "user.email=teste@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "tag.gpgsign=false",
)

MINI_MANIFEST = {
    "version": 1,
    "install": ["AGENTS.md", "docs/*.md", "processes/*.md", "scripts/tarefa.sh"],
    "kit_only": ["README.md", "scripts/install-manifest.json"],
    "adapters": ["adapters/*/*/**"],
    "merge": ["AGENTS.md", "CLAUDE.md", ".gitignore"],
}
MINI_FILES = {
    "README.md": b"# kit de teste\n",
    "AGENTS.md": b"# instrucoes do kit\n",
    "docs/guia.md": b"guia v1\nlinha dois\n",
    "docs/extra.md": b"extra v1\n",
    "processes/fluxo.md": b"fluxo v1\n",
    "scripts/tarefa.sh": b"#!/bin/sh\necho v1\n",
    "adapters/stacks/demo/adapter.json": b"{}\n",
    "adapters/stacks/demo/regras.md": b"regras v1\n",
    "adapters/cloud/nuvem/adapter.json": b"{}\n",
    "adapters/cloud/nuvem/checks.md": b"checks v1\n",
}
INSTALLED_BY_DEFAULT = {
    "AGENTS.md",
    "docs/guia.md",
    "docs/extra.md",
    "processes/fluxo.md",
    "scripts/tarefa.sh",
}


def git_env(extra=None):
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    env.update(ISOLATED_GIT)
    env.update(extra or {})
    return env


def git(root, *args):
    if GIT is None:
        raise unittest.SkipTest("git indisponível")
    result = subprocess.run([GIT, "-C", str(root), *args], check=True, capture_output=True, env=git_env())
    return result.stdout.decode("utf-8").strip()


def write(root, rel, data):
    path = Path(root, *rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def lf_hash(data):
    if b"\0" not in data:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


class MiniKit:
    """Um kit pequeno numa pasta temporária, com ou sem histórico do git."""

    def __init__(self, root, *, history=True):
        self.root = Path(root)
        self.history = history
        for rel, data in MINI_FILES.items():
            self.write(rel, data)
        self.write("scripts/install-manifest.json", json.dumps(MINI_MANIFEST).encode("utf-8"))
        os.chmod(self.root / "scripts" / "tarefa.sh", 0o755)
        if history:
            git(self.root, "-c", "init.defaultBranch=main", "init", "-q")
            self.commit("v1")
            git(self.root, *COMMITTER, "tag", "v1")

    def write(self, rel, data):
        return write(self.root, rel, data)

    def remove(self, rel):
        target = Path(self.root, *rel.split("/"))
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    def commit(self, message):
        if self.history:
            git(self.root, "add", "-A")
            git(self.root, *COMMITTER, "commit", "-q", "--no-verify", "-m", message)

    def head(self):
        return git(self.root, "rev-parse", "HEAD")


def run_cli(*args, kit_root=None, env=None):
    out, err = io.StringIO(), io.StringIO()
    patched = {**ISOLATED_GIT, **(env or {})}
    with mock.patch.dict(os.environ, patched), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = installer.main(list(args), kit_root=kit_root)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def run_json(*args, kit_root=None, env=None):
    code, out, err = run_cli(*args, "--json", kit_root=kit_root, env=env)
    data = json.loads(out)
    return code, data, {item["caminho"]: item for item in data.get("arquivos", [])}


def read_record(dest):
    return json.loads((Path(dest) / RECORD).read_text(encoding="utf-8"))


def snapshot(root):
    result = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            if full.is_symlink():
                result[rel] = ("link", os.readlink(full))
            elif full.is_dir():
                result[rel] = ("dir",)
            else:
                try:
                    data = full.read_bytes()
                except PermissionError:
                    data = None  # um arquivo que o teste deixou sem leitura
                result[rel] = ("file", data, stat.S_IMODE(full.stat().st_mode))
    return result


def project_files(dest):
    return {
        path.relative_to(dest).as_posix()
        for path in Path(dest).rglob("*")
        if path.is_file() and not path.is_symlink()
    }


def try_symlink(link, target, *, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:
        raise unittest.SkipTest(f"symlinks indisponíveis: {exc}") from exc


@contextlib.contextmanager
def opened_paths():
    """Anota cada caminho aberto pelo processo, por os.open, open ou io.open."""
    seen = []
    real_os_open = os.open
    real_open = io.open

    def spy_os_open(path, flags, *args, **kwargs):
        seen.append(os.path.abspath(os.fspath(path)))
        return real_os_open(path, flags, *args, **kwargs)

    def spy_open(file, *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)):
            seen.append(os.path.abspath(os.fspath(file)))
        return real_open(file, *args, **kwargs)

    with mock.patch("os.open", spy_os_open), mock.patch("io.open", spy_open), mock.patch(
        "builtins.open", spy_open
    ):
        yield seen


# Os modos em que um registro do projeto é lido.
RECORD_MODES = ((), ("--aplicar",), ("--atualizar",), ("--atualizar", "--aplicar"))


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.kit = MiniKit(self.tmp / "kit")
        self.dest = self.tmp / "projeto"
        self.dest.mkdir()

    def install(self, *args):
        code, out, _ = run_cli(str(self.dest), "--aplicar", *args, kit_root=self.kit.root)
        self.assertIn(code, (installer.EXIT_OK, installer.EXIT_MERGE), out)
        return out


class ContentHashTests(unittest.TestCase):
    def test_line_endings_do_not_change_the_hash_of_a_text_file(self):
        self.assertEqual(installer.content_hash(b"a\r\nb\r\n"), installer.content_hash(b"a\nb\n"))
        self.assertEqual(installer.content_hash(b"a\nb\n"), hashlib.sha256(b"a\nb\n").hexdigest())
        self.assertNotEqual(installer.content_hash(b"a\nb\n"), installer.content_hash(b"a\nc\n"))

    def test_a_file_with_a_null_byte_is_hashed_byte_for_byte(self):
        self.assertNotEqual(installer.content_hash(b"\0a\r\n"), installer.content_hash(b"\0a\n"))
        self.assertEqual(installer.content_hash(b"\0a\r\n"), hashlib.sha256(b"\0a\r\n").hexdigest())

    def test_reading_in_pieces_gives_the_same_hash(self):
        whole = b"um\r\ndois\r\n\rtres\r"
        for cut in range(len(whole) + 1):
            with self.subTest(cut=cut):
                hasher = installer.ContentHasher()
                hasher.update(whole[:cut])
                hasher.update(whole[cut:])
                self.assertEqual(hasher.hexdigest(), installer.content_hash(whole))
        hasher = installer.ContentHasher()
        hasher.update(b"texto\r")
        hasher.update(b"\0binario\n")
        self.assertEqual(hasher.hexdigest(), hashlib.sha256(b"texto\r\0binario\n").hexdigest())


class RecordWriteTests(TempCase):
    def test_the_record_has_a_fixed_name_and_place(self):
        self.assertEqual(installer.RECORD_REL, RECORD)

    def test_the_plan_writes_no_record(self):
        code, out, _ = run_cli(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertEqual(list(self.dest.iterdir()), [])
        self.assertIn(RECORD, out)
        code, data, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(data["registro"]["caminho"], RECORD)
        self.assertFalse(data["registro"]["encontrado"])
        self.assertFalse(data["registro"]["gravado"])
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_apply_records_each_installed_file_the_adapters_and_the_kit_version(self):
        out = self.install("--adaptador", "stacks/demo")
        self.assertIn(f"Registro gravado em {RECORD}", out)
        record = read_record(self.dest)
        self.assertEqual(record["formato"], 1)
        self.assertIsInstance(record["descricao"], str)
        self.assertEqual(record["adaptadores"], ["stacks/demo"])
        self.assertEqual(record["kit"], {"versao": "v1", "commit": self.kit.head()})
        installed = project_files(self.dest) - {RECORD}
        self.assertEqual(installed, INSTALLED_BY_DEFAULT | {"adapters/stacks/demo/adapter.json", "adapters/stacks/demo/regras.md"})
        self.assertEqual(set(record["arquivos"]), installed)
        for rel, digest in record["arquivos"].items():
            self.assertEqual(digest, lf_hash((self.dest / rel).read_bytes()), rel)

    def test_the_record_keeps_equal_files_and_leaves_out_what_the_kit_did_not_install(self):
        write(self.dest, "docs/guia.md", MINI_FILES["docs/guia.md"])
        write(self.dest, "docs/extra.md", b"do projeto\n")
        write(self.dest, "AGENTS.md", b"# do projeto\n")
        write(self.dest, "CLAUDE.md", b"# claude do projeto\n")
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        files = read_record(self.dest)["arquivos"]
        self.assertEqual(files["docs/guia.md"], lf_hash(MINI_FILES["docs/guia.md"]))
        self.assertIn("processes/fluxo.md", files)
        for rel in ("docs/extra.md", "AGENTS.md", "CLAUDE.md"):
            self.assertNotIn(rel, files)

    def test_the_record_is_stable_and_not_rewritten_when_nothing_changes(self):
        self.install()
        path = self.dest / RECORD
        first = path.read_bytes()
        before = path.stat()
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        after = path.stat()
        self.assertEqual(path.read_bytes(), first)
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))
        self.assertTrue(first.endswith(b"\n"))
        data = json.loads(first)
        self.assertEqual(list(data["arquivos"]), sorted(data["arquivos"]))
        self.assertEqual(list(self.dest.rglob(".install-kit-*")), [])

    def test_a_kit_without_git_records_no_version(self):
        kit = MiniKit(self.tmp / "kit-sem-git", history=False)
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertEqual(read_record(self.dest)["kit"], {"versao": None, "commit": None})

    def test_nothing_installed_writes_no_record(self):
        for rel in INSTALLED_BY_DEFAULT:
            write(self.dest, rel, b"do projeto\n")
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        self.assertFalse(os.path.lexists(self.dest / ".symbiote-ai"))

    def test_an_interrupted_apply_records_what_was_copied(self):
        real = installer._write_new_file
        done = []

        def write_then_stop(*args, **kwargs):
            if len(done) == 2:
                raise KeyboardInterrupt
            real(*args, **kwargs)
            done.append(args)

        with mock.patch.object(installer, "_write_new_file", write_then_stop):
            code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_INTERRUPTED, out)
        self.assertEqual(len(read_record(self.dest)["arquivos"]), 2)
        self.install()
        self.assertEqual(set(read_record(self.dest)["arquivos"]), INSTALLED_BY_DEFAULT)

    def test_the_record_is_written_with_the_usual_file_permissions(self):
        if os.name != "posix":
            self.skipTest("permissões POSIX")
        self.install()
        mode = stat.S_IMODE((self.dest / RECORD).stat().st_mode)
        current = os.umask(0)
        os.umask(current)
        self.assertEqual(mode, 0o666 & ~current)

    def test_no_list_of_the_manifest_may_cover_the_record(self):
        base = {"version": 1, "install": ["a.md"], "kit_only": [], "adapters": [], "merge": []}
        for key, entry in (
            ("install", RECORD),
            ("install", ".symbiote-ai/*"),
            ("install", ".symbiote-ai/**"),
            ("install", ".*/instalacao.json"),
            ("merge", RECORD),
        ):
            with self.subTest(key=key, entry=entry):
                problems = installer.manifest_problems(dict(base, **{key: [entry]}))
                self.assertTrue(any("registro" in problem for problem in problems), problems)
        self.assertEqual(installer.manifest_problems(base), [])


class RecordInInstallModeTests(TempCase):
    def setUp(self):
        super().setUp()
        self.install()

    def test_a_file_the_project_removed_is_not_brought_back(self):
        (self.dest / "docs" / "extra.md").unlink()
        (self.dest / "AGENTS.md").unlink()
        code, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        for rel in ("docs/extra.md", "AGENTS.md"):
            self.assertEqual(files[rel]["situacao"], installer.STATUS_REMOVED, rel)
            self.assertEqual(files[rel]["situacao"], "removido_pelo_projeto")
            self.assertTrue(files[rel]["kit_traz"])
        self.assertEqual(data["contagem"]["removido_pelo_projeto"], 2)
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertIn("Removidos pelo projeto (2)", out)
        self.assertFalse(os.path.lexists(self.dest / "docs" / "extra.md"))
        self.assertFalse(os.path.lexists(self.dest / "AGENTS.md"))
        self.assertIn("docs/extra.md", read_record(self.dest)["arquivos"])

    def test_without_the_record_a_removed_file_is_new_again(self):
        (self.dest / RECORD).unlink()
        (self.dest / "docs" / "extra.md").unlink()
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_NEW)

    def test_a_file_that_left_the_kit_is_reported_and_kept(self):
        self.kit.remove("docs/extra.md")
        self.kit.commit("tira o extra")
        code, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        item = files["docs/extra.md"]
        self.assertEqual(item["situacao"], installer.STATUS_LEFT)
        self.assertEqual(item["situacao"], "saiu_do_kit")
        self.assertFalse(item["kit_traz"])
        self.assertIn("não traz mais", item["motivo"])
        self.assertIn("não mexeu", item["motivo"])
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertIn("Saíram do kit (1)", out)
        self.assertEqual((self.dest / "docs" / "extra.md").read_bytes(), MINI_FILES["docs/extra.md"])
        self.assertIn("docs/extra.md", read_record(self.dest)["arquivos"])

        (self.dest / "docs" / "extra.md").write_bytes(b"mexido\n")
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertIn("o projeto mexeu", files["docs/extra.md"]["motivo"])

        # Sem o arquivo no kit e no projeto, não há o que informar, mas ele fica no registro, para não voltar.
        (self.dest / "docs" / "extra.md").unlink()
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertNotIn("docs/extra.md", files)
        self.install()
        self.assertIn("docs/extra.md", read_record(self.dest)["arquivos"])
        self.kit.write("docs/extra.md", b"extra de volta\n")
        self.kit.commit("o extra volta")
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_REMOVED)
        self.install()
        self.assertFalse(os.path.lexists(self.dest / "docs" / "extra.md"))

    def test_a_renamed_file_is_one_that_left_and_one_new(self):
        git(self.kit.root, "mv", "docs/extra.md", "docs/outro.md")
        self.kit.commit("renomeia")
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_LEFT)
        self.assertEqual(files["docs/outro.md"]["situacao"], installer.STATUS_NEW)

    def test_a_customized_file_without_a_new_kit_version_is_not_a_conflict(self):
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        code, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CUSTOMIZED)
        self.assertEqual(files["docs/guia.md"]["situacao"], "personalizado")
        self.assertEqual(data["contagem"]["personalizado"], 1)
        self.install()
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), b"guia do projeto\n")

    def test_line_endings_alone_do_not_make_a_file_different(self):
        crlf = MINI_FILES["docs/guia.md"].replace(b"\n", b"\r\n")
        write(self.dest, "docs/guia.md", crlf)
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_SAME)
        self.install()
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), crlf)

    def test_a_merge_file_reports_a_new_kit_version_and_is_kept(self):
        self.kit.write("AGENTS.md", b"# instrucoes do kit v2\n")
        self.kit.commit("v2 do AGENTS")
        code, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_MERGE)
        self.assertEqual(files["AGENTS.md"]["situacao"], installer.STATUS_MERGE)
        self.assertIn("o kit mudou", files["AGENTS.md"]["motivo"])
        run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual((self.dest / "AGENTS.md").read_bytes(), MINI_FILES["AGENTS.md"])
        self.assertEqual(read_record(self.dest)["arquivos"]["AGENTS.md"], lf_hash(MINI_FILES["AGENTS.md"]))

    def test_a_changed_kit_file_is_still_a_conflict_in_install_mode(self):
        self.kit.write("docs/guia.md", b"guia v2\n")
        self.kit.commit("v2 do guia")
        code, _, files = run_json(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
        self.assertEqual(read_record(self.dest)["arquivos"]["docs/guia.md"], lf_hash(MINI_FILES["docs/guia.md"]))


class RecordAdapterTests(TempCase):
    def setUp(self):
        super().setUp()
        self.install("--adaptador", "stacks/demo")

    def test_the_record_adapters_are_used_when_none_is_given(self):
        code, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["adaptadores"], ["stacks/demo"])
        self.assertEqual(data["adaptadores_origem"], "registro")
        self.assertEqual(files["adapters/stacks/demo/regras.md"]["situacao"], installer.STATUS_SAME)

    def test_the_same_adapter_list_is_accepted(self):
        code, out, _ = run_cli(str(self.dest), "--adaptador", "stacks/demo", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)

    def test_a_different_adapter_list_needs_the_explicit_option(self):
        before = snapshot(self.dest)
        for extra in (["--adaptador", "cloud/nuvem"], ["--adaptador", "stacks/demo", "--adaptador", "cloud/nuvem"]):
            with self.subTest(extra=extra):
                code, out, err = run_cli(str(self.dest), "--aplicar", *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_ERROR, out)
                self.assertIn("--trocar-adaptadores", err)
                self.assertIn("stacks/demo", err)
        self.assertEqual(snapshot(self.dest), before)

    def test_switching_adapters_keeps_the_files_of_the_old_one(self):
        args = ("--adaptador", "cloud/nuvem", "--trocar-adaptadores")
        code, data, files = run_json(str(self.dest), *args, kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["adaptadores"], ["cloud/nuvem"])
        old = files["adapters/stacks/demo/regras.md"]
        self.assertEqual(old["situacao"], installer.STATUS_LEFT)
        self.assertIn("stacks/demo", old["motivo"])
        self.assertIn("escolha", old["motivo"])
        self.assertEqual(files["adapters/cloud/nuvem/checks.md"]["situacao"], installer.STATUS_NEW)
        self.install(*args)
        record = read_record(self.dest)
        self.assertEqual(record["adaptadores"], ["cloud/nuvem"])
        self.assertIn("adapters/stacks/demo/regras.md", record["arquivos"])
        self.assertTrue((self.dest / "adapters" / "stacks" / "demo" / "regras.md").is_file())
        _, data, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(data["adaptadores"], ["cloud/nuvem"])

    def test_the_explicit_option_alone_clears_the_adapters(self):
        self.install("--trocar-adaptadores")
        self.assertEqual(read_record(self.dest)["adaptadores"], [])

    def test_a_recorded_adapter_that_left_the_kit_is_reported(self):
        self.kit.remove("adapters/stacks/demo")
        self.kit.commit("tira o adaptador demo")
        code, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["adaptadores"], [])
        self.assertEqual(data["adaptadores_fora_do_kit"], ["stacks/demo"])
        self.assertEqual(files["adapters/stacks/demo/regras.md"]["situacao"], installer.STATUS_LEFT)
        self.assertIn("não existe mais no kit", files["adapters/stacks/demo/regras.md"]["motivo"])
        self.install()
        self.assertEqual(read_record(self.dest)["adaptadores"], ["stacks/demo"])


class RemovedMarkTests(TempCase):
    """A marca do arquivo que o projeto tirou vale enquanto o registro acompanha o caminho.

    Para um arquivo do núcleo do kit, sempre. Para um arquivo de adaptador,
    enquanto o adaptador está no registro.
    """

    DEMO = "adapters/stacks/demo/regras.md"

    def setUp(self):
        super().setUp()
        self.install("--adaptador", "stacks/demo")

    def remove_from_kit_then_bring_back(self, rel, *, back=b"de volta\n"):
        self.kit.remove(rel)
        self.kit.commit(f"tira {rel}")
        for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(saida=extra):
                code, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                self.assertIn(rel, read_record(self.dest)["arquivos"])
        self.kit.write(rel, back)
        self.kit.commit(f"traz {rel} de volta")

    def assert_does_not_come_back(self, rel):
        for extra in ((), ("--atualizar",), ("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(volta=extra):
                code, data, files = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                self.assertEqual(files[rel]["situacao"], installer.STATUS_REMOVED)
                self.assertIn("não o traz de volta", files[rel]["motivo"])
                self.assertFalse(os.path.lexists(self.dest / rel))
                self.assertIn(rel, read_record(self.dest)["arquivos"])

    def test_a_core_file_the_project_removed_does_not_come_back_when_its_path_returns(self):
        (self.dest / "docs" / "extra.md").unlink()
        self.remove_from_kit_then_bring_back("docs/extra.md")
        self.assert_does_not_come_back("docs/extra.md")
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertIn("Removidos pelo projeto (1)", out)

    def test_an_adapter_file_mark_lasts_while_the_adapter_is_in_the_record(self):
        (self.dest / self.DEMO).unlink()
        self.remove_from_kit_then_bring_back(self.DEMO)
        self.assert_does_not_come_back(self.DEMO)
        _, data, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertIn("enquanto o adaptador", files[self.DEMO]["motivo"])
        _, out, _ = run_cli(str(self.dest), kit_root=self.kit.root)
        self.assertIn("--trocar-adaptadores", out.split("Removidos pelo projeto", 1)[1])

    def test_the_marks_of_an_adapter_leave_the_record_with_it(self):
        # A pessoa tira o adaptador e apaga os arquivos dele; depois, escolhe o adaptador de novo.
        files_of_demo = ["adapters/stacks/demo/adapter.json", self.DEMO]
        for rel in files_of_demo:
            (self.dest / rel).unlink()
        code, data, _ = run_json(str(self.dest), "--trocar-adaptadores", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["removidos_que_saem_do_registro"], files_of_demo)
        _, out, _ = run_cli(str(self.dest), "--trocar-adaptadores", kit_root=self.kit.root)
        self.assertIn("Saem do registro no --aplicar (2)", out)
        self.assertIn("voltam como novos", out)
        out = self.install("--trocar-adaptadores")
        self.assertIn("Saíram do registro (2)", out)
        record = read_record(self.dest)
        self.assertEqual(record["adaptadores"], [])
        for rel in files_of_demo:
            self.assertNotIn(rel, record["arquivos"])
        # Sem nada a esquecer, a lista fica vazia.
        _, data, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(data["removidos_que_saem_do_registro"], [])
        args = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        _, _, files = run_json(str(self.dest), *args, kit_root=self.kit.root)
        for rel in files_of_demo:
            self.assertEqual(files[rel]["situacao"], installer.STATUS_NEW)
        self.install(*args)
        for rel in files_of_demo:
            self.assertEqual((self.dest / rel).read_bytes(), MINI_FILES[rel])

    def test_an_adapter_chosen_again_brings_back_the_files_it_had_when_it_left(self):
        # O adaptador sai com os arquivos ainda no projeto, que ficam como saiu do kit. A pessoa apaga a
        # pasta à mão, porque o instalador nunca apaga, e escolhe o adaptador de novo: tudo volta como novo.
        files_of_demo = ["adapters/stacks/demo/adapter.json", self.DEMO]
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        for removed_before in ((), (self.DEMO,)):
            for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
                with self.subTest(apagado_antes=removed_before, modo=extra):
                    dest = self.tmp / f"projeto-{len(removed_before)}-{len(extra)}"
                    dest.mkdir()
                    code, out, _ = run_cli(str(dest), "--aplicar", "--adaptador", "stacks/demo", kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK, out)
                    for rel in removed_before:
                        (dest / rel).unlink()
                    code, out, _ = run_cli(str(dest), *extra, "--trocar-adaptadores", kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK, out)
                    self.assertEqual(read_record(dest)["adaptadores"], [])
                    shutil.rmtree(dest / "adapters")
                    code, data, files = run_json(str(dest), *extra[:-1], *back, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    for rel in files_of_demo:
                        self.assertEqual(files[rel]["situacao"], installer.STATUS_NEW, rel)
                    _, out, _ = run_cli(str(dest), *extra[:-1], *back, kit_root=self.kit.root)
                    self.assertNotIn("Removidos pelo projeto", out)
                    code, data, files = run_json(str(dest), *extra, *back, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    record = read_record(dest)
                    self.assertEqual(record["adaptadores"], ["stacks/demo"])
                    for rel in files_of_demo:
                        self.assertTrue(files[rel]["copiado"], rel)
                        self.assertEqual((dest / rel).read_bytes(), MINI_FILES[rel])
                        self.assertEqual(record["arquivos"][rel], lf_hash(MINI_FILES[rel]))

    def test_a_failed_copy_of_an_adapter_chosen_again_does_not_turn_into_a_mark(self):
        # O hash antigo de um arquivo do adaptador que estava fora do registro não marca nada: se a cópia
        # falha ou é interrompida, ele não passa para o registro novo, e o arquivo segue como novo.
        files_of_demo = ["adapters/stacks/demo/adapter.json", self.DEMO]
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        real = installer._write_new_file

        def fail(*args, **kwargs):
            if args[2] == self.DEMO:
                raise installer._Blocked("falha simulada")
            real(*args, **kwargs)

        def stop(*args, **kwargs):
            if args[2] == self.DEMO:
                raise KeyboardInterrupt
            real(*args, **kwargs)

        for name, broken in (("falha", fail), ("interrupcao", stop)):
            with self.subTest(copia=name):
                dest = self.tmp / f"projeto-{name}"
                dest.mkdir()
                code, out, _ = run_cli(str(dest), "--aplicar", "--adaptador", "stacks/demo", kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                code, out, _ = run_cli(str(dest), "--aplicar", "--trocar-adaptadores", kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                shutil.rmtree(dest / "adapters")
                with mock.patch.object(installer, "_write_new_file", broken):
                    code, out, _ = run_cli(str(dest), "--aplicar", *back, kit_root=self.kit.root)
                self.assertIn(code, (installer.EXIT_PENDING, installer.EXIT_INTERRUPTED), out)
                record = read_record(dest)
                self.assertEqual(record["adaptadores"], ["stacks/demo"])
                self.assertNotIn(self.DEMO, record["arquivos"])
                code, data, files = run_json(str(dest), kit_root=self.kit.root)
                self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_NEW)
                self.assertEqual(code, installer.EXIT_OK)
                code, out, _ = run_cli(str(dest), "--aplicar", kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                for rel in files_of_demo:
                    self.assertEqual((dest / rel).read_bytes(), MINI_FILES[rel])

    def leave_with_the_files_kept(self, dest):
        """Instala o demo num projeto novo e o tira da escolha, com os arquivos dele ainda no projeto."""
        dest.mkdir()
        code, out, _ = run_cli(str(dest), "--aplicar", "--adaptador", "stacks/demo", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        code, out, _ = run_cli(str(dest), "--aplicar", "--trocar-adaptadores", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)

    def test_a_blocked_return_of_an_adapter_does_not_turn_into_a_mark(self):
        # O adaptador sai com os arquivos no projeto, e algo no caminho impede que eles voltem quando ele é
        # escolhido de novo. O hash antigo não passa para o registro novo: tirado o bloqueio, os arquivos
        # voltam como novos, em vez de ficarem como removidos pelo projeto.
        files_of_demo = ["adapters/stacks/demo/adapter.json", self.DEMO]
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        outside = self.tmp / "fora"
        write(outside, "alvo.md", b"fora do projeto\n")

        def replace_with_a_file(dest, rel):
            target = Path(dest, *rel.split("/"))
            shutil.rmtree(target)
            target.write_bytes(b"no caminho\n")
            return target.unlink

        def folder_is_a_link(dest):
            target = dest / "adapters" / "stacks" / "demo"
            shutil.rmtree(target)
            try_symlink(target, outside, is_dir=True)
            return target.unlink

        def files_are_replaced(dest, make, remove):
            for rel in files_of_demo:
                (dest / rel).unlink()
                make(dest / rel)

            def undo():
                for rel in files_of_demo:
                    remove(dest / rel)

            return undo

        obstructions = (
            ("a pasta do adaptador é um arquivo", lambda dest: replace_with_a_file(dest, "adapters/stacks/demo")),
            ("uma pasta acima é um arquivo", lambda dest: replace_with_a_file(dest, "adapters/stacks")),
            ("a pasta do adaptador é um link", folder_is_a_link),
            (
                "cada arquivo é um link",
                lambda dest: files_are_replaced(dest, lambda path: try_symlink(path, outside / "alvo.md"), os.unlink),
            ),
            ("cada arquivo é uma pasta", lambda dest: files_are_replaced(dest, os.mkdir, os.rmdir)),
        )
        for number, (name, obstruct) in enumerate(obstructions):
            for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
                with self.subTest(bloqueio=name, modo=extra):
                    dest = self.tmp / f"projeto-{number}-{len(extra)}"
                    self.leave_with_the_files_kept(dest)
                    undo = obstruct(dest)
                    code, _, files = run_json(str(dest), *extra, *back, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_PENDING)
                    record = read_record(dest)
                    self.assertEqual(record["adaptadores"], ["stacks/demo"])
                    for rel in files_of_demo:
                        self.assertEqual(files[rel]["situacao"], installer.STATUS_BLOCKED, rel)
                        self.assertNotIn(rel, record["arquivos"])
                    undo()
                    code, _, files = run_json(str(dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    record = read_record(dest)
                    for rel in files_of_demo:
                        self.assertTrue(files[rel]["copiado"], rel)
                        self.assertEqual((dest / rel).read_bytes(), MINI_FILES[rel])
                        self.assertEqual(record["arquivos"][rel], lf_hash(MINI_FILES[rel]))

    def test_an_adapter_file_the_kit_does_not_give_back_does_not_turn_into_a_mark(self):
        # O adaptador sai, o projeto apaga a pasta dele e o escolhe de novo, mas o kit não entrega um dos
        # arquivos: ilegível, link simbólico, numa pasta que é link ou fora daquela versão do kit. O hash
        # antigo desse arquivo não passa para o registro novo, e ele volta como novo quando o kit o entrega.
        below = "adapters/stacks/demo/sub/mais.md"
        self.kit.write(below, b"mais v1\n")
        self.kit.commit("o demo ganha uma subpasta")
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        outside = self.tmp / "fora"
        outside.mkdir()
        demo = self.kit.root / self.DEMO
        sub = self.kit.root / "adapters" / "stacks" / "demo" / "sub"

        def unreadable():
            if os.name != "posix" or not hasattr(os, "geteuid") or os.geteuid() == 0:
                raise unittest.SkipTest("precisa de permissões POSIX e de um usuário que não seja root")
            demo.chmod(0)
            self.addCleanup(demo.chmod, 0o644)
            return lambda: demo.chmod(0o644)

        # O link nasce com outro nome e só depois toma o lugar: sem links no sistema, o kit fica inteiro.
        def file_is_a_link():
            write(outside, "regras.md", MINI_FILES[self.DEMO])
            link = demo.with_name("regras-link.md")
            try_symlink(link, outside / "regras.md")
            os.replace(link, demo)

            def undo():
                demo.unlink()
                demo.write_bytes(MINI_FILES[self.DEMO])

            return undo

        def folder_is_a_link():
            link = sub.with_name("sub-link")
            try_symlink(link, outside / "sub", is_dir=True)
            shutil.move(sub, outside / "sub")
            os.replace(link, sub)

            def undo():
                sub.unlink()
                shutil.move(outside / "sub", sub)

            return undo

        def left_the_kit():
            self.kit.remove(self.DEMO)
            self.kit.commit("tira as regras do demo")

            def undo():
                self.kit.write(self.DEMO, MINI_FILES[self.DEMO])
                self.kit.commit("traz as regras do demo de volta")

            return undo

        cases = (
            ("ilegível", self.DEMO, unreadable, installer.EXIT_PENDING),
            ("link", self.DEMO, file_is_a_link, installer.EXIT_PENDING),
            ("pasta que é link", below, folder_is_a_link, installer.EXIT_PENDING),
            ("fora do kit", self.DEMO, left_the_kit, installer.EXIT_OK),
        )
        for number, (name, rel, break_kit, expected) in enumerate(cases):
            for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
                with self.subTest(kit=name, modo=extra):
                    dest = self.tmp / f"projeto-{number}-{len(extra)}"
                    self.leave_with_the_files_kept(dest)
                    self.assertIn(rel, read_record(dest)["arquivos"])
                    shutil.rmtree(dest / "adapters")
                    fix_kit = break_kit()
                    try:
                        code, out, _ = run_cli(str(dest), *extra, *back, kit_root=self.kit.root)
                        self.assertEqual(code, expected, out)
                        record = read_record(dest)
                        self.assertEqual(record["adaptadores"], ["stacks/demo"])
                        self.assertNotIn(rel, record["arquivos"])
                    finally:
                        fix_kit()
                    code, _, files = run_json(str(dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    self.assertTrue(files[rel]["copiado"])
                    self.assertEqual((dest / rel).read_bytes(), (self.kit.root / rel).read_bytes())
                    self.assertIn(rel, read_record(dest)["arquivos"])

    @unittest.skipUnless(
        os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
        "precisa de permissões POSIX e de um usuário que não seja root",
    )
    def test_a_returning_adapter_file_the_project_cannot_read_keeps_its_hash(self):
        # O arquivo que o projeto tem, mesmo sem leitura, continua comparado com o registro quando o
        # adaptador volta: o hash antigo só fica de fora quando o arquivo falta.
        self.install("--trocar-adaptadores")
        path = write(self.dest, self.DEMO, b"regras do projeto\n")
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        code, out, _ = run_cli(str(self.dest), "--aplicar", *back, kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        record = read_record(self.dest)
        self.assertEqual(record["adaptadores"], ["stacks/demo"])
        self.assertEqual(record["arquivos"][self.DEMO], lf_hash(MINI_FILES[self.DEMO]))
        path.chmod(0o644)
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_CUSTOMIZED)
        self.assertEqual(path.read_bytes(), b"regras do projeto\n")

    @unittest.skipUnless(
        os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
        "precisa de permissões POSIX e de um usuário que não seja root",
    )
    def test_a_returning_adapter_behind_a_folder_the_project_cannot_read_keeps_its_hashes(self):
        # Uma pasta sem leitura no caminho, quando o adaptador volta: o instalador não sabe se os arquivos
        # estão lá, e o registro não muda o que diz deles. Com a leitura de volta, o arquivo que o projeto
        # mexeu segue personalizado e, se o projeto o apagar, a marca vale como num adaptador que não saiu.
        files_of_demo = ["adapters/stacks/demo/adapter.json", self.DEMO]
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        for number, folder in enumerate(("adapters/stacks/demo", "adapters/stacks")):
            for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
                with self.subTest(pasta=folder, modo=extra):
                    dest = self.tmp / f"projeto-{number}-{len(extra)}"
                    self.leave_with_the_files_kept(dest)
                    write(dest, self.DEMO, b"regras do projeto\n")
                    unreadable = Path(dest, *folder.split("/"))
                    unreadable.chmod(0)
                    self.addCleanup(unreadable.chmod, 0o755)
                    try:
                        code, _, files = run_json(str(dest), *extra, *back, kit_root=self.kit.root)
                    finally:
                        unreadable.chmod(0o755)
                    self.assertEqual(code, installer.EXIT_PENDING)
                    record = read_record(dest)
                    self.assertEqual(record["adaptadores"], ["stacks/demo"])
                    for rel in files_of_demo:
                        self.assertEqual(files[rel]["situacao"], installer.STATUS_BLOCKED, rel)
                        self.assertEqual(record["arquivos"][rel], lf_hash(MINI_FILES[rel]), rel)
                    code, _, files = run_json(str(dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_CUSTOMIZED)
                    self.assertEqual(files[files_of_demo[0]]["situacao"], installer.STATUS_SAME)
                    self.assertEqual((dest / self.DEMO).read_bytes(), b"regras do projeto\n")
                    (dest / self.DEMO).unlink()
                    code, _, files = run_json(str(dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(code, installer.EXIT_OK)
                    self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_REMOVED)
                    self.assertFalse(os.path.lexists(dest / self.DEMO))
                    self.assertIn(self.DEMO, read_record(dest)["arquivos"])

    @unittest.skipUnless(
        os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
        "precisa de permissões POSIX e de um usuário que não seja root",
    )
    def test_a_file_missing_behind_an_unreadable_folder_comes_back_when_the_adapter_is_chosen_again(self):
        # O limite da regra: o arquivo que de fato faltava na pasta sem leitura fica como removido pelo
        # projeto quando a leitura volta, e tirar o adaptador e escolhê-lo de novo o traz como novo.
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(modo=extra):
                dest = self.tmp / f"projeto-{len(extra)}"
                self.leave_with_the_files_kept(dest)
                (dest / self.DEMO).unlink()
                folder = dest / "adapters" / "stacks" / "demo"
                folder.chmod(0)
                self.addCleanup(folder.chmod, 0o755)
                try:
                    code, _, _ = run_json(str(dest), *extra, *back, kit_root=self.kit.root)
                finally:
                    folder.chmod(0o755)
                self.assertEqual(code, installer.EXIT_PENDING)
                code, _, files = run_json(str(dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_REMOVED)
                code, _, _ = run_json(str(dest), *extra, "--trocar-adaptadores", kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                code, _, files = run_json(str(dest), *extra, *back, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                self.assertTrue(files[self.DEMO]["copiado"])
                self.assertEqual((dest / self.DEMO).read_bytes(), MINI_FILES[self.DEMO])

    @unittest.skipUnless(
        os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
        "precisa de permissões POSIX e de um usuário que não seja root",
    )
    def test_an_untouched_file_behind_an_unreadable_folder_is_still_updated_with_the_record_as_proof(self):
        # O mesmo, com um kit sem histórico e --confiar-no-registro: o arquivo que o projeto não mexeu
        # segue com o hash do registro e é trocado pela versão nova do kit quando a leitura volta.
        self.install("--trocar-adaptadores")
        self.kit.write(self.DEMO, b"regras v2\n")
        self.kit.commit("v2 das regras do demo")
        kit = copy_without_git(self.kit.root, self.tmp / "kit-sem-git")
        update = ("--atualizar", "--confiar-no-registro", "--aplicar")
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        folder = self.dest / "adapters" / "stacks" / "demo"
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o755)
        try:
            code, _, files = run_json(str(self.dest), *update, *back, kit_root=kit)
        finally:
            folder.chmod(0o755)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_BLOCKED)
        self.assertEqual(read_record(self.dest)["arquivos"][self.DEMO], lf_hash(MINI_FILES[self.DEMO]))
        code, _, files = run_json(str(self.dest), *update, kit_root=kit)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_UPDATABLE)
        self.assertTrue(files[self.DEMO]["copiado"])
        self.assertEqual((self.dest / self.DEMO).read_bytes(), b"regras v2\n")
        self.assertEqual(read_record(self.dest)["arquivos"][self.DEMO], lf_hash(b"regras v2\n"))

    def test_a_kept_adapter_file_is_still_compared_with_the_record_when_the_adapter_comes_back(self):
        # O adaptador sai, a pessoa muda um arquivo dele que ficou no projeto e o escolhe de novo:
        # o arquivo é do projeto e fica como está.
        self.install("--trocar-adaptadores")
        write(self.dest, self.DEMO, b"regras do projeto\n")
        back = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                code, _, files = run_json(str(self.dest), *extra, *back, kit_root=self.kit.root)
                self.assertEqual(files[self.DEMO]["situacao"], installer.STATUS_CUSTOMIZED)
                self.assertEqual(files["adapters/stacks/demo/adapter.json"]["situacao"], installer.STATUS_SAME)
        self.install(*back)
        self.assertEqual((self.dest / self.DEMO).read_bytes(), b"regras do projeto\n")

    def test_a_core_mark_stays_when_the_adapters_change(self):
        (self.dest / "docs" / "extra.md").unlink()
        self.kit.remove("docs/extra.md")
        self.kit.commit("tira o extra")
        self.install("--trocar-adaptadores")
        self.assertIn("docs/extra.md", read_record(self.dest)["arquivos"])


def valid_record(**overrides):
    data = {
        "formato": 1,
        "descricao": "registro de teste",
        "kit": {"versao": None, "commit": None},
        "adaptadores": [],
        "arquivos": {"docs/guia.md": lf_hash(MINI_FILES["docs/guia.md"])},
    }
    data.update(overrides)
    return json.dumps(data).encode("utf-8")


class UntrustedRecordTests(TempCase):
    def setUp(self):
        super().setUp()
        self.outside = self.tmp / "fora"
        self.outside.mkdir()
        write(self.outside, "segredo.md", b"fora do projeto\n")

    def assert_refused(self, raw, *, says=RECORD):
        if raw is not None:
            write(self.dest, RECORD, raw)
        before = snapshot(self.tmp)
        for extra in RECORD_MODES:
            with self.subTest(modo=extra):
                with opened_paths() as seen:
                    code, out, err = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_ERROR, out)
                self.assertIn(RECORD, err)
                self.assertIn(says, err)
                self.assertNotIn("Traceback", err)
                self.assertFalse([p for p in seen if p.startswith(str(self.outside))], seen)
                code, out, _ = run_cli(str(self.dest), *extra, "--json", kit_root=self.kit.root)
                data = json.loads(out)
                self.assertEqual(data["codigo_saida"], installer.EXIT_ERROR)
                self.assertIn(RECORD, data["erro"])
        self.assertEqual(snapshot(self.tmp), before)

    def test_a_record_that_is_not_json_is_a_clear_error(self):
        for raw in (b"{", b"", b"\xff\xfe{}", b"[]", b"null", b'"registro"', b"1"):
            with self.subTest(raw=raw):
                self.assert_refused(raw)

    def test_a_record_with_a_wrong_format_number_is_refused(self):
        for value in ("1", True, 0, -1, 1.0, None):
            with self.subTest(formato=value):
                self.assert_refused(valid_record(formato=value))

    def test_a_record_of_a_newer_format_asks_for_a_newer_kit(self):
        self.assert_refused(valid_record(formato=2), says="mais novo")

    def test_a_huge_format_number_does_not_flood_the_message(self):
        with self.assertRaises(installer.RecordError) as caught:
            installer.parse_record(valid_record(formato=int("9" * 3000)))
        self.assertIn("mais novo", str(caught.exception))
        self.assertLess(len(str(caught.exception)), 500)

    def test_a_record_with_missing_unknown_or_repeated_keys_is_refused(self):
        data = json.loads(valid_record())
        for key in ("formato", "kit", "adaptadores", "arquivos"):
            with self.subTest(falta=key):
                broken = dict(data)
                del broken[key]
                self.assert_refused(json.dumps(broken).encode("utf-8"))
        self.assert_refused(valid_record(extra=1))
        repeated = b'{"formato": 1, "kit": {"versao": null, "commit": null}, "adaptadores": [], "arquivos": {"a.md": "%s", "a.md": "%s"}}' % (
            b"0" * 64,
            b"1" * 64,
        )
        self.assert_refused(repeated)
        self.assert_refused(b'{"formato": 1, "kit": {"versao": NaN, "commit": null}, "adaptadores": [], "arquivos": {}}')

    def test_a_record_with_bad_hashes_is_refused(self):
        for value in ("abc", "A" * 64, "g" * 64, 12, None, ["0" * 64]):
            with self.subTest(hash=value):
                self.assert_refused(valid_record(arquivos={"docs/guia.md": value}))
        self.assert_refused(valid_record(arquivos=[]))

    def test_record_paths_that_leave_the_destination_or_touch_git_are_refused(self):
        bad = (
            "../fora/segredo.md",
            "docs/../../fora/segredo.md",
            str(self.outside / "segredo.md"),
            "/fora/segredo.md",
            "C:/fora/segredo.md",
            "docs\\..\\..\\fora\\segredo.md",
            "docs//guia.md",
            "./docs/guia.md",
            "docs/./guia.md",
            "",
            ".git/config",
            "docs/.GIT/config",
            ".git./config",
            "git~1/config",
            "docs/\x1b[31mguia.md",
            "docs/guia\n.md",
            RECORD,
            ".symbiote-ai/outro.json",
            # Num disco sem diferença de maiúsculas, como o padrão do macOS e do Windows, é a mesma pasta.
            ".SYMBIOTE-AI/instalacao.json",
            ".Symbiote-AI/outro.json",
            ".symbiote-ai./instalacao.json",
            ".env",
            "app/.env.local",
            "package.json",
            # Os dois pontos marcam a letra de unidade. Os outros nomes que o Windows não grava como
            # estão têm teste próprio: um instalador anterior os aceitava no registro.
            "docs/visao:geral.md",
        )
        for path in bad:
            with self.subTest(caminho=path):
                self.assert_refused(valid_record(arquivos={path: "0" * 64}))

    def test_record_adapters_and_kit_fields_are_checked(self):
        for value in (["../stacks/demo"], ["stacks"], ["stacks/demo/extra"], ["stacks/*"], [3], ["stacks/demo", "stacks/demo"], "stacks/demo"):
            with self.subTest(adaptadores=value):
                self.assert_refused(valid_record(adaptadores=value))
        for value in ({"versao": "v1\x1b[2J", "commit": None}, {"versao": None, "commit": "zz"}, {"versao": 1, "commit": None}, [], {"versao": None}, {"versao": None, "commit": None, "x": 1}):
            with self.subTest(kit=value):
                self.assert_refused(valid_record(kit=value))
        # O kit de uma aplicação que não pôde ser conferida tem a mesma forma e é opcional.
        for value in ({"versao": "v1\x1b[2J", "commit": None}, {"versao": None, "commit": "zz"}, {"versao": None}, None, "v2", []):
            with self.subTest(kit_nao_conferido=value):
                self.assert_refused(valid_record(kit_nao_conferido=value))

    def test_the_mark_of_a_kit_without_history_is_read(self):
        commit = "a" * 40
        write(self.dest, RECORD, valid_record(kit={"versao": "v3", "commit": commit}, kit_nao_conferido={"versao": None, "commit": None}))
        record = installer.read_record(self.dest, self.kit.root)
        self.assertEqual(record.kit, installer.KitVersion("v3", commit))
        self.assertEqual(record.unchecked, installer.KitVersion(None, None))
        write(self.dest, RECORD, valid_record())
        self.assertIsNone(installer.read_record(self.dest, self.kit.root).unchecked)

    def test_a_huge_record_is_refused(self):
        raw = valid_record() + b" " * installer.RECORD_MAX_BYTES
        self.assert_refused(raw, says="grande")

    def test_a_record_nested_too_deep_is_a_clear_error(self):
        nested = b'{"formato": 1, "x": ' + b"[" * 200000 + b"]" * 200000 + b"}"
        self.assert_refused(nested, says="aninhado")

    def test_record_text_that_is_not_utf8_is_refused(self):
        # Um escape \ud800 ou \udc80 no JSON vira um caractere que não existe em UTF-8.
        for overrides in (
            {"arquivos": {"docs/\ud800.md": "0" * 64}},
            {"arquivos": {"docs/\udc80.md": "0" * 64}},
            {"adaptadores": ["stacks/\ud800"]},
            {"kit": {"versao": "v1\udc80", "commit": None}},
        ):
            with self.subTest(registro=overrides):
                self.assert_refused(valid_record(**overrides), says="UTF-8")

    def test_a_record_that_is_a_link_is_not_followed(self):
        target = write(self.outside, "registro.json", valid_record())
        (self.dest / ".symbiote-ai").mkdir()
        try_symlink(self.dest / RECORD, target)
        self.assert_refused(None, says="link")

    def test_a_record_folder_that_is_a_link_is_not_followed(self):
        try_symlink(self.dest / ".symbiote-ai", self.outside, is_dir=True)
        write(self.outside, "instalacao.json", valid_record())
        self.assert_refused(None, says="link")

    def test_a_record_folder_that_is_a_file_is_refused(self):
        write(self.dest, ".symbiote-ai", b"x\n")
        self.assert_refused(None, says="não é uma pasta")

    @unittest.skipUnless(
        os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
        "precisa de permissões POSIX e de um usuário que não seja root",
    )
    def test_an_unreadable_record_is_a_clear_error(self):
        path = write(self.dest, RECORD, valid_record())
        path.chmod(0)
        self.addCleanup(path.chmod, 0o644)
        self.assert_refused(None, says="não foi possível ler")

    def test_a_record_that_disagrees_with_the_project_never_replaces_the_file(self):
        # O registro diz que o kit instalou o conteúdo que o projeto tem; o kit nunca publicou esse conteúdo.
        write(self.dest, "docs/guia.md", b"do projeto\n")
        write(self.dest, RECORD, valid_record(arquivos={"docs/guia.md": lf_hash(b"do projeto\n")}))
        for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(modo=extra):
                code, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_PENDING, out)
                self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), b"do projeto\n")


class PathsTheRecordRefusesTests(TempCase):
    """A seleção dos arquivos do kit usa a mesma validação de caminho que o leitor do registro."""

    # O registro recusa cada um destes; os que o disco aceita entram no kit de teste.
    BAD = (
        "extras/visao:geral.md",
        "extras/a\\b.md",
        "extras/CON",
        "extras/con.md",
        "extras/Nul.txt",
        "extras/aux .md",
        "extras/com1.md",
        "extras/LPT9.md",
        f"extras/com{chr(0xB9)}.md",
        "extras/CONOUT$",
        "extras/guia.md.",
        "extras/pasta./guia.md",
        "extras/pasta /guia.md",
        "extras/a<b.md",
        "extras/a>b.md",
        'extras/a"b.md',
        "extras/a|b.md",
        "extras/a?b.md",
        "extras/a*b.md",
        "extras/a\x01b.md",
        ".Symbiote-AI/nota.md",
    )
    GOOD = (
        "extras/console.md",
        "extras/con-texto.md",
        "extras/aux_arquivo.md",
        "extras/com10.md",
        "extras/lpt.md",
        "extras/nulo.md",
        "extras/.oculto.md",
        "extras/com espaco.md",
        "extras/[slug]/page.tsx",
        "extras/v1.2.md",
    )

    def kit_with(self, names, *, history):
        kit = MiniKit(self.tmp / f"kit-nomes-{history}", history=False)
        manifest = dict(MINI_MANIFEST, install=MINI_MANIFEST["install"] + ["extras/**", ".Symbiote-AI/*"])
        kit.write("scripts/install-manifest.json", json.dumps(manifest).encode("utf-8"))
        created = []
        for rel in names:
            try:
                kit.write(rel, b"conteudo\n")
            except (OSError, ValueError):
                continue  # o disco não aceita o nome
            created.append(rel)
        if history:
            kit.history = True
            git(kit.root, "-c", "init.defaultBranch=main", "init", "-q")
            kit.commit("v1 com nomes")
        return kit, created

    def test_the_record_path_rule_refuses_names_windows_cannot_write(self):
        for rel in self.BAD:
            with self.subTest(caminho=rel):
                self.assertIsNotNone(installer.record_path_problem(rel))
        for rel in self.GOOD:
            with self.subTest(caminho=rel):
                self.assertIsNone(installer.record_path_problem(rel))

    def test_a_path_the_record_refuses_is_blocked_before_any_copy(self):
        for history in (False, True):
            with self.subTest(historico=history):
                dest = self.tmp / f"projeto-{history}"
                dest.mkdir()
                kit, created = self.kit_with(self.BAD + self.GOOD, history=history)
                bad = [rel for rel in created if rel in self.BAD]
                if os.name == "posix":
                    self.assertIn("extras/visao:geral.md", bad)
                code, data, files = run_json(str(dest), kit_root=kit.root)
                self.assertEqual(code, installer.EXIT_PENDING)
                for rel in bad:
                    if rel not in files:
                        continue  # o git não rastreia todo nome; fora da lista, ele não vai para o projeto
                    self.assertEqual(files[rel]["situacao"], installer.STATUS_BLOCKED, rel)
                    self.assertIn("o registro de instalação recusa este caminho", files[rel]["motivo"])
                self.assertTrue(any(rel in files for rel in bad))
                code, data, files = run_json(str(dest), "--aplicar", kit_root=kit.root)
                self.assertEqual(code, installer.EXIT_PENDING)
                record = read_record(dest)
                for rel in bad:
                    self.assertNotIn(rel, record["arquivos"])
                    self.assertFalse(files.get(rel, {}).get("copiado"), rel)
                copied = {item["caminho"] for item in data["arquivos"] if item["copiado"]}
                self.assertTrue({rel for rel in created if rel in self.GOOD} <= copied)
                self.assertFalse(os.path.lexists(dest / ".symbiote-ai" / "nota.md"))
                # O plano seguinte lê o registro que o --aplicar gravou.
                for extra in ((), ("--atualizar",)):
                    code, _, _ = run_json(str(dest), *extra, kit_root=kit.root)
                    self.assertNotEqual(code, installer.EXIT_ERROR)

    def test_the_installer_never_writes_a_record_it_would_refuse(self):
        self.install()
        before = (self.dest / RECORD).read_bytes()
        # O nome que o leitor só põe de lado, num registro de um instalador anterior, também não é gravado.
        for rel in ("docs/visao:geral.md", "docs/aux.md", "docs/fim."):
            with self.subTest(caminho=rel):
                with mock.patch.dict(os.environ, ISOLATED_GIT):
                    plan = installer.build_plan(self.kit.root, self.dest, [])
                    # Um caminho recusado que escapasse da seleção não chega ao registro.
                    plan.entries.append(installer.Entry(rel, installer.STATUS_SAME, kit_hash="0" * 64))
                    installer.apply_plan(plan)
                self.assertFalse(plan.record_written)
                self.assertIn("recusaria", plan.record_error)
                self.assertEqual(plan.exit_code, installer.EXIT_PENDING)
                self.assertEqual((self.dest / RECORD).read_bytes(), before)

    # Nomes que o instalador aceitava no registro antes de recusar o que o Windows não grava como está.
    EARLIER = (
        "docs/con.md",
        "docs/aux.md",
        "docs/CON",
        "docs/nul.md",
        "docs/com1.txt",
        "docs/a?b.md",
        "docs/a|b.md",
        'docs/a"b.md',
        "docs/a<b.md",
        "docs/a*b.md",
        "docs/fim.",
        "docs/pasta /guia.md",
    )

    def test_a_record_of_an_earlier_installer_with_names_windows_cannot_write_is_still_read(self):
        # O registro gravado por um instalador anterior continua sendo lido: esses caminhos ficam de lado,
        # o instalador não os usa, e o registro seguinte sai sem eles. Os arquivos ficam no projeto.
        self.install("--adaptador", "stacks/demo")
        record = read_record(self.dest)
        record["arquivos"].update({rel: "0" * 64 for rel in self.EARLIER})
        record["adaptadores"].append("stacks/aux")
        write(self.dest, RECORD, json.dumps(record).encode("utf-8"))
        kept = []
        for rel in self.EARLIER:
            try:
                write(self.dest, rel, b"do projeto\n")
            except (OSError, ValueError):
                continue  # o disco não aceita o nome
            kept.append(rel)
        before = snapshot(self.dest)
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                with opened_paths() as seen:
                    code, data, files = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                self.assertEqual(data["registro"]["caminhos_recusados"], sorted(self.EARLIER))
                self.assertEqual(data["registro"]["adaptadores_recusados"], ["stacks/aux"])
                self.assertEqual(data["adaptadores"], ["stacks/demo"])
                for rel in self.EARLIER:
                    self.assertNotIn(rel, files)
                    self.assertFalse([p for p in seen if p.endswith(os.path.join(*rel.split("/")))], rel)
                _, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertIn("que este instalador não aceita mais", out)
                self.assertIn("docs/aux.md", out)
                self.assertIn("stacks/aux", out)
        self.assertEqual(snapshot(self.dest), before)
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        record = read_record(self.dest)
        for rel in self.EARLIER:
            self.assertNotIn(rel, record["arquivos"])
        self.assertEqual(record["adaptadores"], ["stacks/demo"])
        for rel in kept:
            self.assertEqual((self.dest / rel).read_bytes(), b"do projeto\n")
        code, data, _ = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["registro"]["caminhos_recusados"], [])
        self.assertEqual(data["registro"]["adaptadores_recusados"], [])

    def test_the_kit_file_of_such_a_name_stays_blocked_with_an_earlier_record(self):
        # O kit ainda traz o arquivo: ele continua bloqueado no plano, e o registro sai sem ele.
        kit, created = self.kit_with(("extras/aux.md",), history=True)
        if created != ["extras/aux.md"]:
            self.skipTest("o disco não grava um arquivo chamado aux.md, como no Windows")
        write(self.dest, "extras/aux.md", b"conteudo\n")
        write(self.dest, RECORD, valid_record(arquivos={"extras/aux.md": lf_hash(b"conteudo\n")}))
        for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(modo=extra):
                code, data, files = run_json(str(self.dest), *extra, kit_root=kit.root)
                self.assertEqual(code, installer.EXIT_PENDING)
                self.assertEqual(files["extras/aux.md"]["situacao"], installer.STATUS_BLOCKED)
                self.assertNotIn("extras/aux.md", read_record(self.dest)["arquivos"])
                self.assertEqual((self.dest / "extras" / "aux.md").read_bytes(), b"conteudo\n")

    def test_an_adapter_whose_name_the_record_refuses_cannot_be_chosen(self):
        kit, created = self.kit_with(("adapters/stacks/nul/adapter.json", "adapters/stacks/nul/regras.md"), history=False)
        stacks = kit.root / "adapters" / "stacks"
        if len(created) != 2 or "nul" not in os.listdir(stacks):
            self.skipTest("o disco não grava uma pasta chamada nul, como no Windows")
        code, out, err = run_cli(str(self.dest), "--adaptador", "stacks/nul", kit_root=kit.root)
        self.assertEqual(code, installer.EXIT_ERROR, out)
        self.assertIn("stacks/nul", err)
        self.assertIn("registro de instalação", err)

    def test_help_says_such_a_path_is_blocked(self):
        _, out, _ = run_cli("--help")
        self.assertIn("cujo caminho o registro não aceita", out)
        self.assertIn("fica bloqueado", out)
        self.assertIn("instalador anterior", " ".join(out.split()))


GUIA_V2 = b"guia v2\nlinha dois\nlinha tres\n"
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003  # junction


@contextlib.contextmanager
def windows_junction(path):
    """Faz o lstat ver a pasta como junction, como no Windows, onde ela não é S_ISLNK."""
    real_lstat = os.lstat
    junction = os.fspath(path)

    def lstat(target, *args, **kwargs):
        if os.fspath(target) == junction:
            return types.SimpleNamespace(
                st_mode=stat.S_IFDIR | 0o755,
                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY,
                st_reparse_tag=IO_REPARSE_TAG_MOUNT_POINT,
            )
        return real_lstat(target, *args, **kwargs)

    with mock.patch("os.lstat", lstat):
        yield


def copy_without_git(source, target):
    """Uma cópia do kit sem a pasta .git, como a de um kit baixado em zip."""
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
    return target


class UpdateTests(TempCase):
    """O kit instalou a versão 1; depois, o kit mudou o docs/guia.md."""

    def setUp(self):
        super().setUp()
        self.install()
        self.kit.write("docs/guia.md", GUIA_V2)
        self.kit.commit("v2 do guia")

    def update(self, *args, kit_root=None, env=None):
        return run_json(str(self.dest), "--atualizar", *args, kit_root=kit_root or self.kit.root, env=env)

    def guia(self):
        return (self.dest / "docs" / "guia.md").read_bytes()

    def forget_record(self):
        (self.dest / RECORD).unlink()

    def test_the_update_plan_writes_nothing(self):
        before = snapshot(self.dest)
        code, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertIn("Plano de atualização do Symbiote-AI", out)
        self.assertIn("Atualizáveis (1)", out)
        self.assertIn("--atualizar --aplicar", out)
        self.update()
        self.assertEqual(snapshot(self.dest), before)
        self.forget_record()
        before = snapshot(self.dest)
        self.update()
        self.assertEqual(snapshot(self.dest), before)

    def test_an_untouched_file_changed_in_the_kit_is_replaced_with_the_record_as_proof(self):
        code, data, files = self.update()
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["operacao"], "atualizar")
        self.assertEqual(data["modo"], "plano")
        item = files["docs/guia.md"]
        self.assertEqual(item["situacao"], installer.STATUS_UPDATABLE)
        self.assertEqual(item["situacao"], "atualizavel")
        self.assertIn("registro", item["motivo"])
        self.assertFalse(item["copiado"])
        self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])

        code, data, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertTrue(files["docs/guia.md"]["copiado"])
        self.assertEqual(data["contagem"]["trocado"], 1)
        self.assertEqual(data["contagem"]["copiado"], 0)
        self.assertEqual(self.guia(), GUIA_V2)
        record = read_record(self.dest)
        self.assertEqual(record["arquivos"]["docs/guia.md"], lf_hash(GUIA_V2))
        self.assertEqual(record["kit"]["commit"], self.kit.head())
        self.assertEqual(list(self.dest.rglob(".install-kit-*")), [])

        code, out, _ = run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertIn("Resumo: copiados 0, trocados 0,", out)

    def test_the_replaced_file_keeps_the_mode_of_the_project_file(self):
        if os.name != "posix":
            self.skipTest("permissões POSIX")
        # O projeto deu permissão de execução ao guia, e a prova de intocado não olha a permissão.
        (self.dest / "docs" / "guia.md").chmod(0o750)
        self.kit.write("scripts/tarefa.sh", b"#!/bin/sh\necho v2\n")
        self.kit.commit("v2 da tarefa")
        # Um kit extraído sem o bit de execução, como o de um zip aberto por uma ferramenta que não o guarda.
        kit = copy_without_git(self.kit.root, self.tmp / "kit-sem-modo")
        (kit / "scripts" / "tarefa.sh").chmod(0o644)
        code, _, files = run_json(str(self.dest), "--atualizar", "--aplicar", "--confiar-no-registro", kit_root=kit)
        self.assertEqual(code, installer.EXIT_OK)
        for rel, mode in (("docs/guia.md", 0o750), ("scripts/tarefa.sh", 0o755)):
            with self.subTest(arquivo=rel):
                self.assertTrue(files[rel]["copiado"])
                self.assertEqual(stat.S_IMODE((self.dest / rel).stat().st_mode), mode)

    def test_the_replaced_file_gains_the_execution_the_kit_file_has(self):
        if os.name != "posix":
            self.skipTest("permissões POSIX")
        (self.dest / "scripts" / "tarefa.sh").chmod(0o640)
        self.kit.write("scripts/tarefa.sh", b"#!/bin/sh\necho v2\n")
        self.kit.commit("v2 da tarefa")
        _, _, files = self.update()
        self.assertIn("permissão de execução", files["scripts/tarefa.sh"]["motivo"])
        self.assertNotIn("permissão de execução", files["docs/guia.md"]["motivo"])
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertTrue(files["scripts/tarefa.sh"]["copiado"])
        self.assertEqual(stat.S_IMODE((self.dest / "scripts" / "tarefa.sh").stat().st_mode), 0o750)

    def test_the_update_copies_new_kit_files(self):
        self.kit.write("docs/novo.md", b"novo\n")
        self.kit.commit("novo")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertTrue(files["docs/novo.md"]["copiado"])
        self.assertIn("docs/novo.md", read_record(self.dest)["arquivos"])

    def test_a_file_the_project_changed_is_a_conflict_and_the_plan_says_the_kit_has_a_new_version(self):
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        code, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        self.assertIn("Conflitos (1)", out)
        self.assertIn("versão nova", out)
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_PENDING)
        item = files["docs/guia.md"]
        self.assertEqual(item["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("o projeto mexeu", item["motivo"])
        self.assertIn("versão nova", item["motivo"])
        self.assertFalse(item["copiado"])
        self.assertEqual(self.guia(), b"guia do projeto\n")
        self.assertEqual(read_record(self.dest)["arquivos"]["docs/guia.md"], lf_hash(MINI_FILES["docs/guia.md"]))

    def test_without_the_record_the_kit_history_proves_an_untouched_file(self):
        self.forget_record()
        code, data, files = self.update()
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["historico_do_kit"], "disponivel")
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_UPDATABLE)
        self.assertIn("histórico", files["docs/guia.md"]["motivo"])
        self.update("--aplicar")
        self.assertEqual(self.guia(), GUIA_V2)
        self.assertEqual(read_record(self.dest)["arquivos"]["docs/guia.md"], lf_hash(GUIA_V2))

    def test_without_the_record_a_content_the_kit_never_published_is_a_conflict(self):
        self.forget_record()
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("nenhuma versão", files["docs/guia.md"]["motivo"])
        self.assertEqual(self.guia(), b"guia do projeto\n")

    def test_without_the_record_a_removed_file_comes_back_and_the_plan_explains(self):
        self.forget_record()
        (self.dest / "docs" / "extra.md").unlink()
        code, data, files = self.update()
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_NEW)
        self.assertIn("sem registro", files["docs/extra.md"]["motivo"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertIn("apagou de propósito", out)

    def test_a_record_hash_the_kit_never_published_proves_nothing(self):
        # O projeto mexeu no arquivo, e o registro foi mudado para o hash do conteúdo mexido.
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        record = read_record(self.dest)
        record["arquivos"]["docs/guia.md"] = lf_hash(b"guia do projeto\n")
        write(self.dest, RECORD, json.dumps(record).encode("utf-8"))
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("nunca publicou", files["docs/guia.md"]["motivo"])
        self.assertEqual(self.guia(), b"guia do projeto\n")

    def test_with_history_the_option_changes_nothing(self):
        _, without, _ = self.update()
        _, trusting, _ = self.update("--confiar-no-registro")
        self.assertFalse(without["confiar_no_registro"])
        self.assertTrue(trusting["confiar_no_registro"])
        self.assertEqual(trusting["historico_do_kit"], "disponivel")
        self.assertEqual(trusting["arquivos"], without["arquivos"])
        self.assertEqual(trusting["contagem"], without["contagem"])
        self.assertEqual(trusting["contagem"]["so_pelo_registro"], 0)
        _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=self.kit.root)
        self.assertIn("--confiar-no-registro não muda nada", out)

    def test_with_history_the_option_never_accepts_a_record_the_kit_never_published(self):
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        record = read_record(self.dest)
        record["arquivos"]["docs/guia.md"] = lf_hash(b"guia do projeto\n")
        write(self.dest, RECORD, json.dumps(record).encode("utf-8"))
        code, data, files = self.update("--aplicar", "--confiar-no-registro")
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertTrue(data["confiar_no_registro"])
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("nunca publicou", files["docs/guia.md"]["motivo"])
        self.assertEqual(self.guia(), b"guia do projeto\n")

    def test_a_history_the_git_cannot_read_is_not_skipped_by_the_option(self):
        # O kit tem histórico, mas o git falhou ao lê-lo: a opção não vale, e nada é trocado só pelo registro.
        with mock.patch.object(installer, "kit_versions", return_value=None):
            code, data, files = self.update("--aplicar", "--confiar-no-registro")
            _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["historico_do_kit"], "falhou")
        self.assertEqual(data["contagem"]["so_pelo_registro"], 0)
        item = files["docs/guia.md"]
        self.assertEqual(item["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("não conseguiu ler o histórico", item["motivo"])
        self.assertFalse(item["copiado"])
        self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])
        self.assertIn("--confiar-no-registro não vale", out)

    def test_an_unreadable_git_listing_blocks_the_plan_and_apply(self):
        write(self.kit.root, "docs/local-only.md", b"segue apenas no clone do kit\n")
        before = snapshot(self.dest)
        index = self.kit.root / ".git" / "index"
        good_index = index.read_bytes()
        cases = [
            ({"PATH": str(self.tmp / "sem-git")}, None, "git não está no PATH"),
            ({"LC_ALL": "C"}, b"lixo", "index file"),
        ]
        owner = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "LC_ALL": "C"}
        probe = subprocess.run([GIT, "-C", str(self.kit.root), "ls-files"], capture_output=True, env=git_env(owner))
        if b"dubious ownership" in probe.stderr:
            cases.append((owner, None, "dubious ownership"))
        for env, broken_index, message in cases:
            if broken_index is not None:
                index.write_bytes(broken_index)
            try:
                for options in (
                    (),
                    ("--aplicar",),
                    ("--atualizar",),
                    ("--atualizar", "--aplicar", "--confiar-no-registro"),
                ):
                    with self.subTest(options=options, message=message):
                        code, data, files = run_json(str(self.dest), *options, kit_root=self.kit.root, env=env)
                        self.assertEqual(code, installer.EXIT_ERROR)
                        self.assertIn(message, data["erro"])
                        self.assertEqual(files, {})
                        self.assertEqual(snapshot(self.dest), before)
                        code, out, err = run_cli(str(self.dest), *options, kit_root=self.kit.root, env=env)
                        self.assertEqual(code, installer.EXIT_ERROR)
                        self.assertEqual(out, "")
                        self.assertIn(message, err)
                        self.assertIn("Nada foi gravado.", err)
                        self.assertEqual(snapshot(self.dest), before)
            finally:
                index.write_bytes(good_index)

    def test_a_kit_extracted_from_zip_can_be_listed_without_git(self):
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        dest = self.tmp / "projeto-vazio"
        dest.mkdir()
        code, data, files = run_json(str(dest), kit_root=kit, env={"PATH": str(self.tmp / "sem-git")})
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["lista_do_kit"], installer.LISTING_FOLDERS)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_NEW)
        self.assertEqual(list(dest.iterdir()), [])

    def test_an_invalid_git_folder_does_not_use_the_parent_repository(self):
        parent = self.tmp / "repo-pai"
        parent.mkdir()
        git(parent, "init", "--quiet")
        kit = copy_without_git(self.kit.root, parent / "kit-invalido")
        (kit / ".git").mkdir()
        before = snapshot(self.dest)
        code, data, files = run_json(str(self.dest), "--aplicar", kit_root=kit)
        self.assertEqual(code, installer.EXIT_ERROR)
        self.assertIn("repositório pai", data["erro"])
        self.assertEqual(files, {})
        self.assertEqual(snapshot(self.dest), before)

    def test_only_a_kit_without_the_git_folder_is_a_kit_without_git(self):
        self.assertEqual(installer.history_state(self.kit.root, installer.LISTING_FOLDERS), installer.HISTORY_FAILED)
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        self.assertEqual(installer.history_state(kit, installer.LISTING_FOLDERS), installer.HISTORY_NO_GIT)
        # O arquivo .git de uma worktree também diz que o histórico pode existir.
        write(kit, ".git", b"gitdir: ../nenhum\n")
        self.assertEqual(installer.history_state(kit, installer.LISTING_FOLDERS), installer.HISTORY_FAILED)
        self.assertNotIn("git não respondeu", installer.HISTORY_TEXT[installer.HISTORY_NO_GIT])

    def test_an_unborn_branch_is_history_empty_and_accepts_trust_record(self):
        # 1) Clone recém-inicializado, com arquivos no índice mas ainda sem commit.
        unborn = copy_without_git(self.kit.root, self.tmp / "kit-sem-commit")
        git(unborn, "init", "--quiet")
        git(unborn, "add", "-A")

        # 2) Ramo órfão num clone que já tinha commits em outro ramo.
        orphan = self.tmp / "kit-orfao"
        shutil.copytree(self.kit.root, orphan)
        git(orphan, "checkout", "--quiet", "--orphan", "ramo-vazio")

        with mock.patch.dict(os.environ, ISOLATED_GIT):
            self.assertEqual(installer.history_state(unborn, installer.LISTING_GIT), installer.HISTORY_EMPTY)
            self.assertEqual(installer.history_state(orphan, installer.LISTING_GIT), installer.HISTORY_EMPTY)

        for label, kit in (("inicial", unborn), ("orfao", orphan)):
            with self.subTest(caso=label):
                code, data, files = self.update("--confiar-no-registro", kit_root=kit)
                self.assertEqual(code, installer.EXIT_OK)
                self.assertEqual(data["historico_do_kit"], installer.HISTORY_EMPTY)
                self.assertEqual(data["contagem"]["so_pelo_registro"], 1)
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_UPDATABLE)
                self.assertIn("--confiar-no-registro", files["docs/guia.md"]["motivo"])

        code, data, files = self.update("--aplicar", "--confiar-no-registro", kit_root=unborn)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["historico_do_kit"], installer.HISTORY_EMPTY)
        self.assertTrue(files["docs/guia.md"]["copiado"])
        self.assertEqual(self.guia(), GUIA_V2)

    def test_an_unreadable_head_commit_is_history_failed_and_refuses_trust_record(self):
        head_commit = git(self.kit.root, "rev-parse", "HEAD")
        head_ref = git(self.kit.root, "symbolic-ref", "HEAD")
        blob_oid = git(self.kit.root, "rev-parse", "HEAD:docs/guia.md")

        def make_broken(name, break_fn):
            broken = self.tmp / name
            shutil.copytree(self.kit.root, broken)
            return break_fn(broken) or broken

        def remove_head_object(root):
            obj = root / ".git" / "objects" / head_commit[:2] / head_commit[2:]
            obj.chmod(stat.S_IWRITE | stat.S_IREAD)
            obj.unlink()

        def corrupt_head_object(root):
            obj = root / ".git" / "objects" / head_commit[:2] / head_commit[2:]
            obj.chmod(stat.S_IWRITE | stat.S_IREAD)
            obj.write_bytes(b"objeto corrompido")

        def corrupt_head_ref(root):
            (root / ".git" / Path(*head_ref.split("/"))).write_bytes(b"lixo\n")

        def empty_head_ref(root):
            (root / ".git" / Path(*head_ref.split("/"))).write_bytes(b"")

        def detached_missing_object(root):
            git(root, "checkout", "--quiet", "--detach", head_commit)
            remove_head_object(root)

        def ref_to_blob(root):
            (root / ".git" / Path(*head_ref.split("/"))).write_text(f"{blob_oid}\n", encoding="utf-8")

        def symref_outside_heads(root):
            (root / ".git" / "HEAD").write_text("ref: refs/tags/nao-existe\n", encoding="utf-8")

        def chained_broken_symref(root):
            (root / ".git" / "HEAD").write_text("ref: refs/heads/ramo-indireto\n", encoding="utf-8")
            (root / ".git" / "refs" / "heads" / "ramo-indireto").write_text(
                "ref: refs/heads/ramo-ausente\n", encoding="utf-8"
            )

        def deleted_branch_ref_with_history(root):
            (root / ".git" / Path(*head_ref.split("/"))).unlink()

        def deleted_packed_refs(root):
            git(root, "pack-refs", "--all")
            (root / ".git" / "packed-refs").unlink()

        def refs_heads_became_file(root):
            shutil.rmtree(root / ".git" / "refs" / "heads")
            (root / ".git" / "refs" / "heads").write_text("nao e pasta\n", encoding="utf-8")

        def branch_ref_became_directory(root):
            ref_path = root / ".git" / Path(*head_ref.split("/"))
            ref_path.unlink()
            ref_path.mkdir()

        def worktree_with_deleted_branch(root):
            wt = self.tmp / "kit-wt-perdida"
            git(root, "worktree", "add", "--quiet", "-b", "ramo-wt", str(wt))
            (root / ".git" / "refs" / "heads" / "ramo-wt").unlink()
            return wt

        # Sem reflog, só a leitura da ref separa a ref quebrada da ref ausente.
        def corrupt_ref_without_reflog(root):
            corrupt_head_ref(root)
            (root / ".git" / "logs" / Path(*head_ref.split("/"))).unlink()

        def refs_heads_file_without_reflog(root):
            refs_heads_became_file(root)
            shutil.rmtree(root / ".git" / "logs")

        cases = [
            ("objeto-ausente", remove_head_object),
            ("objeto-corrompido", corrupt_head_object),
            ("ref-corrompida", corrupt_head_ref),
            ("ref-vazia", empty_head_ref),
            ("head-destacado-ausente", detached_missing_object),
            ("ref-para-blob", ref_to_blob),
            ("symref-fora-de-heads", symref_outside_heads),
            ("symref-encadeada-quebrada", chained_broken_symref),
            ("ref-apagada-com-historico", deleted_branch_ref_with_history),
            ("packed-refs-apagado", deleted_packed_refs),
            ("refs-heads-arquivo", refs_heads_became_file),
            ("ref-virou-pasta", branch_ref_became_directory),
            ("worktree-ramo-apagado", worktree_with_deleted_branch),
            ("ref-corrompida-sem-reflog", corrupt_ref_without_reflog),
            ("refs-heads-arquivo-sem-reflog", refs_heads_file_without_reflog),
        ]
        for name, break_fn in cases:
            with self.subTest(caso=name):
                broken = make_broken(f"kit-{name}", break_fn)
                with mock.patch.dict(os.environ, ISOLATED_GIT):
                    self.assertEqual(installer.history_state(broken, installer.LISTING_GIT), installer.HISTORY_FAILED)
                code, data, files = self.update("--aplicar", "--confiar-no-registro", kit_root=broken)
                _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=broken)
                self.assertEqual(code, installer.EXIT_PENDING)
                self.assertEqual(data["historico_do_kit"], installer.HISTORY_FAILED)
                self.assertEqual(data["contagem"]["so_pelo_registro"], 0)
                item = files["docs/guia.md"]
                self.assertEqual(item["situacao"], installer.STATUS_CONFLICT)
                self.assertIn("não conseguiu ler o histórico", item["motivo"])
                self.assertFalse(item["copiado"])
                self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])
                self.assertIn("--confiar-no-registro não vale", out)

        # Falhas de execução ou códigos inesperados em qualquer etapa respondem "falhou", nunca "sem_commit".
        unborn = copy_without_git(self.kit.root, self.tmp / "kit-falha-simulada")
        git(unborn, "init", "--quiet")
        git(unborn, "add", "-A")
        real_run_git = installer._run_git

        for label, target_prefix, fake_result in (
            ("timeout-em-head", ("rev-parse", "--verify", "--quiet", "HEAD^{commit}"), None),
            (
                "erro-128-em-head",
                ("rev-parse", "--verify", "--quiet", "HEAD^{commit}"),
                subprocess.CompletedProcess(["git"], 128, b"", b"fatal: erro"),
            ),
            ("timeout-em-symbolic-ref", ("symbolic-ref",), None),
            ("timeout-em-show-ref", ("show-ref",), None),
            ("timeout-em-reflog", ("reflog",), None),
        ):
            with self.subTest(simulado=label):
                def fail_step(root, *args, _prefix=target_prefix, _result=fake_result, **kwargs):
                    if args[: len(_prefix)] == _prefix:
                        return _result
                    return real_run_git(root, *args, **kwargs)

                with mock.patch.dict(os.environ, ISOLATED_GIT), mock.patch.object(
                    installer, "_run_git", side_effect=fail_step
                ):
                    self.assertEqual(installer.history_state(unborn, installer.LISTING_GIT), installer.HISTORY_FAILED)

        # Compatibilidade com Git anterior ao 2.43 (sem --no-recurse nem --exists: código 129).
        def legacy_git(root, *args, **kwargs):
            if "--no-recurse" in args or "--exists" in args:
                return subprocess.CompletedProcess(["git", *args], 129, b"", b"error: unknown option")
            return real_run_git(root, *args, **kwargs)

        legacy_cases = (
            ("symref-encadeada-quebrada", chained_broken_symref),
            ("ref-apagada-com-historico", deleted_branch_ref_with_history),
            ("packed-refs-apagado", deleted_packed_refs),
            ("ref-corrompida-sem-reflog", corrupt_ref_without_reflog),
            ("refs-heads-arquivo-sem-reflog", refs_heads_file_without_reflog),
        )
        with mock.patch.dict(os.environ, ISOLATED_GIT), mock.patch.object(
            installer, "_run_git", side_effect=legacy_git
        ):
            self.assertEqual(installer.history_state(unborn, installer.LISTING_GIT), installer.HISTORY_EMPTY)
            for name, break_fn in legacy_cases:
                with self.subTest(legado=name):
                    broken = make_broken(f"kit-legado-{name}", break_fn)
                    self.assertEqual(installer.history_state(broken, installer.LISTING_GIT), installer.HISTORY_FAILED)

    def test_the_option_without_update_is_a_usage_error(self):
        before = snapshot(self.dest)
        for extra in ((), ("--aplicar",)):
            with self.subTest(modo=extra):
                code, out, err = run_cli(str(self.dest), "--confiar-no-registro", *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_ERROR, out)
                self.assertIn("--confiar-no-registro só vale com --atualizar", err)
                code, data, _ = run_json(str(self.dest), "--confiar-no-registro", *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_ERROR)
                self.assertEqual(data["codigo_saida"], installer.EXIT_ERROR)
                self.assertIn("--atualizar", data["erro"])
        self.assertEqual(snapshot(self.dest), before)
        with mock.patch.dict(os.environ, ISOLATED_GIT), self.assertRaises(installer.UsageError):
            installer.build_plan(self.kit.root, self.dest, [], trust_record=True)

    def test_help_documents_the_option_to_trust_the_record(self):
        code, out, _ = run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("--confiar-no-registro", out)
        self.assertIn("sem histórico", out)

    def test_merge_files_are_never_replaced(self):
        self.kit.write("AGENTS.md", b"# instrucoes do kit v2\n")
        self.kit.commit("v2 do AGENTS")
        for forget in (False, True):
            with self.subTest(sem_registro=forget):
                if forget:
                    self.forget_record()
                code, _, files = self.update("--aplicar")
                self.assertEqual(files["AGENTS.md"]["situacao"], installer.STATUS_MERGE)
                self.assertFalse(files["AGENTS.md"]["copiado"])
                self.assertEqual((self.dest / "AGENTS.md").read_bytes(), MINI_FILES["AGENTS.md"])
        self.assertEqual(code, installer.EXIT_MERGE)

    def test_the_merge_warning_says_the_kit_changed(self):
        self.kit.write("AGENTS.md", b"# instrucoes do kit v2\n")
        self.kit.commit("v2 do AGENTS")
        _, _, files = self.update()
        self.assertIn("o kit mudou", files["AGENTS.md"]["motivo"])
        self.assertIn("nunca é trocado", files["AGENTS.md"]["motivo"])

    def test_a_removed_file_is_not_brought_back_by_the_update(self):
        (self.dest / "docs" / "extra.md").unlink()
        self.kit.write("docs/extra.md", b"extra v2\n")
        self.kit.commit("v2 do extra")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_REMOVED)
        self.assertFalse(os.path.lexists(self.dest / "docs" / "extra.md"))

    def test_a_file_that_left_the_kit_is_never_deleted_by_the_update(self):
        self.kit.remove("docs/extra.md")
        self.kit.commit("tira o extra")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_LEFT)
        self.assertTrue((self.dest / "docs" / "extra.md").is_file())

    def test_a_path_the_kit_never_published_is_not_offered_for_removal(self):
        # O registro cita um arquivo do projeto que o kit nunca publicou, como num registro mudado à mão.
        write(self.dest, "app.py", b"print('projeto')\n")
        record = read_record(self.dest)
        record["arquivos"]["app.py"] = lf_hash(b"print('projeto')\n")
        write(self.dest, RECORD, json.dumps(record).encode("utf-8"))
        self.kit.remove("docs/extra.md")
        self.kit.commit("tira o extra")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        app = files["app.py"]
        self.assertEqual(app["situacao"], installer.STATUS_LEFT)
        self.assertIn("nunca publicou", app["motivo"])
        self.assertNotIn("não mexeu", app["motivo"])
        self.assertNotIn("não traz mais", app["motivo"])
        # O arquivo que o kit publicou e tirou continua com o motivo de antes.
        self.assertIn("não traz mais", files["docs/extra.md"]["motivo"])
        self.assertNotIn("nunca publicou", files["docs/extra.md"]["motivo"])
        self.assertEqual((self.dest / "app.py").read_bytes(), b"print('projeto')\n")

    def test_the_update_uses_the_record_adapters(self):
        dest = self.tmp / "com-adaptador"
        dest.mkdir()
        run_cli(str(dest), "--aplicar", "--adaptador", "stacks/demo", kit_root=self.kit.root)
        self.kit.write("adapters/stacks/demo/regras.md", b"regras v2\n")
        self.kit.commit("v2 das regras")
        code, data, files = run_json(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["adaptadores"], ["stacks/demo"])
        self.assertEqual(files["adapters/stacks/demo/regras.md"]["situacao"], installer.STATUS_UPDATABLE)
        code, _, err = run_cli(str(dest), "--atualizar", "--adaptador", "cloud/nuvem", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_ERROR)
        self.assertIn("--trocar-adaptadores", err)

    def test_the_plan_shows_the_adapters_the_project_already_has(self):
        dest = self.tmp / "com-adaptador"
        dest.mkdir()
        run_cli(str(dest), "--aplicar", "--adaptador", "stacks/demo", kit_root=self.kit.root)
        (dest / RECORD).unlink()
        code, data, _ = run_json(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(data["adaptadores"], [])
        self.assertEqual(data["adaptadores_no_projeto"], ["stacks/demo"])
        _, out, _ = run_cli(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertIn("O projeto já tem adaptadores do kit fora da escolha: stacks/demo", out)
        self.assertIn("acrescente --adaptador stacks/demo", out)
        # Aplicado sem a opção, o registro fica sem o adaptador, e o plano diz como incluí-lo.
        run_cli(str(dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(read_record(dest)["adaptadores"], [])
        _, out, _ = run_cli(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertIn("fora da escolha: stacks/demo", out)
        self.assertIn("--trocar-adaptadores", out)
        args = ("--adaptador", "stacks/demo", "--trocar-adaptadores")
        code, out, _ = run_cli(str(dest), "--atualizar", "--aplicar", *args, kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        _, data, _ = run_json(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(data["adaptadores"], ["stacks/demo"])
        self.assertEqual(data["adaptadores_no_projeto"], ["stacks/demo"])
        _, out, _ = run_cli(str(dest), "--atualizar", kit_root=self.kit.root)
        self.assertNotIn("fora da escolha", out)

    def test_line_endings_do_not_hide_an_untouched_file(self):
        write(self.dest, "docs/guia.md", MINI_FILES["docs/guia.md"].replace(b"\n", b"\r\n"))
        for forget in (False, True):
            with self.subTest(sem_registro=forget):
                if forget:
                    self.forget_record()
                _, _, files = self.update()
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_UPDATABLE)
        self.update("--aplicar")
        self.assertEqual(self.guia(), GUIA_V2)

    def test_a_change_beyond_line_endings_is_never_replaced(self):
        changed = MINI_FILES["docs/guia.md"].replace(b"dois", b"2").replace(b"\n", b"\r\n")
        write(self.dest, "docs/guia.md", changed)
        for forget in (False, True):
            with self.subTest(sem_registro=forget):
                if forget:
                    self.forget_record()
                code, _, files = self.update("--aplicar")
                self.assertEqual(code, installer.EXIT_PENDING)
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
                self.assertEqual(self.guia(), changed)

    def test_a_space_or_a_lone_carriage_return_is_a_change_and_never_replaced(self):
        # Só o par CRLF vale como LF. Um espaço no fim da linha ou um CR solto é mudança do projeto.
        record = (self.dest / RECORD).read_bytes()
        for changed in (b"guia v1 \nlinha dois\n", b"guia\r v1\nlinha dois\n", b"guia v1\rlinha dois\r"):
            for forget in (False, True):
                with self.subTest(conteudo=changed, sem_registro=forget):
                    write(self.dest, RECORD, record)
                    if forget:
                        self.forget_record()
                    write(self.dest, "docs/guia.md", changed)
                    code, _, files = self.update("--aplicar")
                    self.assertEqual(code, installer.EXIT_PENDING)
                    self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
                    self.assertEqual(self.guia(), changed)

    def test_a_record_that_becomes_a_link_after_the_plan_is_not_followed(self):
        outside = write(self.tmp, "fora/registro.json", b"fora do projeto\n")
        with mock.patch.dict(os.environ, ISOLATED_GIT):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            (self.dest / RECORD).unlink()
            try_symlink(self.dest / RECORD, outside)
            installer.apply_plan(plan)
        self.assertEqual(self.guia(), GUIA_V2)
        self.assertFalse(plan.record_written)
        self.assertIn("link simbólico", plan.record_error)
        self.assertEqual(plan.exit_code, installer.EXIT_PENDING)
        self.assertIn("O registro de instalação não foi gravado", installer.render_text(plan))
        self.assertEqual(installer.render_json(plan)["registro"]["erro"], plan.record_error)
        self.assertTrue((self.dest / RECORD).is_symlink())
        self.assertEqual(outside.read_bytes(), b"fora do projeto\n")

    def test_the_new_version_with_other_line_endings_is_equal(self):
        crlf = GUIA_V2.replace(b"\n", b"\r\n")
        write(self.dest, "docs/guia.md", crlf)
        _, _, files = self.update("--aplicar")
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_SAME)
        self.assertEqual(self.guia(), crlf)

    def test_a_customized_file_without_a_new_kit_version_is_kept(self):
        write(self.dest, "processes/fluxo.md", b"fluxo do projeto\n")
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(files["processes/fluxo.md"]["situacao"], installer.STATUS_CUSTOMIZED)
        self.assertEqual((self.dest / "processes" / "fluxo.md").read_bytes(), b"fluxo do projeto\n")

    def test_a_file_changed_after_the_plan_is_not_replaced(self):
        with mock.patch.dict(os.environ, ISOLATED_GIT):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            write(self.dest, "docs/guia.md", b"mexido depois do plano\n")
            installer.apply_plan(plan)
        entry = {e.path: e for e in plan.entries}["docs/guia.md"]
        self.assertEqual(entry.status, installer.STATUS_BLOCKED)
        self.assertIn("depois do plano", entry.reason)
        self.assertFalse(entry.copied)
        self.assertEqual(self.guia(), b"mexido depois do plano\n")
        self.assertEqual(plan.exit_code, installer.EXIT_PENDING)

    def test_a_kit_file_changed_after_the_plan_is_not_used(self):
        with mock.patch.dict(os.environ, ISOLATED_GIT):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            self.kit.write("docs/guia.md", b"guia v3\n")
            installer.apply_plan(plan)
        entry = {e.path: e for e in plan.entries}["docs/guia.md"]
        self.assertEqual(entry.status, installer.STATUS_BLOCKED)
        self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])

    def test_a_link_in_place_of_an_updatable_file_is_not_followed(self):
        outside = write(self.tmp, "fora/guia.md", MINI_FILES["docs/guia.md"])
        (self.dest / "docs" / "guia.md").unlink()
        try_symlink(self.dest / "docs" / "guia.md", outside)
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertEqual(outside.read_bytes(), MINI_FILES["docs/guia.md"])
        self.assertTrue((self.dest / "docs" / "guia.md").is_symlink())

    def test_a_link_put_in_place_after_the_plan_is_not_followed(self):
        outside = write(self.tmp, "fora/guia.md", MINI_FILES["docs/guia.md"])
        with mock.patch.dict(os.environ, ISOLATED_GIT):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            (self.dest / "docs" / "guia.md").unlink()
            try_symlink(self.dest / "docs" / "guia.md", outside)
            installer.apply_plan(plan)
        self.assertEqual({e.path: e.status for e in plan.entries}["docs/guia.md"], installer.STATUS_BLOCKED)
        self.assertEqual(outside.read_bytes(), MINI_FILES["docs/guia.md"])
        self.assertTrue((self.dest / "docs" / "guia.md").is_symlink())

    def test_a_folder_replaced_by_a_link_after_the_plan_is_not_followed(self):
        outside = self.tmp / "fora"
        with mock.patch.dict(os.environ, ISOLATED_GIT):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            (self.dest / "docs").rename(outside)
            try_symlink(self.dest / "docs", outside, is_dir=True)
            before = snapshot(outside)
            installer.apply_plan(plan)
        self.assertEqual({e.path: e.status for e in plan.entries}["docs/guia.md"], installer.STATUS_BLOCKED)
        self.assertEqual(snapshot(outside), before)

    def test_a_windows_junction_is_not_followed(self):
        junction = self.dest / "docs"
        with mock.patch.dict(os.environ, ISOLATED_GIT), windows_junction(junction):
            plan = installer.build_plan(self.kit.root, self.dest, [], update=True)
            installer.apply_plan(plan)
        self.assertEqual({e.path: e.status for e in plan.entries}["docs/guia.md"], installer.STATUS_BLOCKED)
        self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])

    def test_a_failed_replacement_keeps_the_original_whole(self):
        def failing_replace(*args, **kwargs):
            raise OSError(errno.EIO, "falha simulada")

        with mock.patch("os.replace", failing_replace):
            code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertIn("falha simulada", files["docs/guia.md"]["motivo"])
        self.assertEqual(self.guia(), MINI_FILES["docs/guia.md"])
        self.assertEqual(list(self.dest.rglob(".install-kit-*")), [])

    def test_the_update_never_deletes_and_twice_gives_the_same_result(self):
        self.kit.write("docs/extra.md", b"extra v2\n")
        self.kit.remove("processes/fluxo.md")
        self.kit.commit("v2 do extra, sem o fluxo")
        write(self.dest, "docs/extra.md", b"extra do projeto\n")
        write(self.dest, "local.md", b"do projeto\n")
        before = project_files(self.dest)
        first_code, _, _ = self.update("--aplicar")
        first = snapshot(self.dest)
        self.assertTrue(before <= project_files(self.dest))
        second_code, data, _ = self.update("--aplicar")
        self.assertEqual(snapshot(self.dest), first)
        self.assertEqual(first_code, second_code)
        self.assertEqual(first_code, installer.EXIT_PENDING)
        self.assertEqual(data["contagem"]["trocado"], 0)
        self.assertEqual(data["contagem"]["copiado"], 0)

    def test_the_project_git_folder_is_untouched(self):
        write(self.dest, ".git/HEAD", b"ref: refs/heads/main\n")
        before = snapshot(self.dest / ".git")
        self.update("--aplicar")
        self.assertEqual(snapshot(self.dest / ".git"), before)

    def test_an_interrupted_update_keeps_each_file_whole_and_records_what_was_done(self):
        self.kit.write("processes/fluxo.md", b"fluxo v2\n")
        self.kit.commit("v2 do fluxo")
        real = installer._replace_kit_file
        done = []

        def replace_then_stop(*args, **kwargs):
            if len(done) == 1:
                raise KeyboardInterrupt
            real(*args, **kwargs)
            done.append(args)

        with mock.patch.object(installer, "_replace_kit_file", replace_then_stop):
            code, data, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_INTERRUPTED)
        self.assertTrue(data["interrompido"])
        self.assertEqual(data["contagem"]["trocado"], 1)
        self.assertEqual(self.guia(), GUIA_V2)
        self.assertEqual((self.dest / "processes" / "fluxo.md").read_bytes(), MINI_FILES["processes/fluxo.md"])
        record = read_record(self.dest)["arquivos"]
        self.assertEqual(record["docs/guia.md"], lf_hash(GUIA_V2))
        self.assertEqual(record["processes/fluxo.md"], lf_hash(MINI_FILES["processes/fluxo.md"]))
        code, _, files = self.update("--aplicar")
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual((self.dest / "processes" / "fluxo.md").read_bytes(), b"fluxo v2\n")

    def test_exit_codes_in_update_mode(self):
        self.assertEqual(self.update()[0], installer.EXIT_OK)
        self.kit.write("AGENTS.md", b"# instrucoes do kit v2\n")
        self.kit.commit("v2 do AGENTS")
        self.assertEqual(self.update()[0], installer.EXIT_MERGE)
        write(self.dest, "docs/guia.md", b"guia do projeto\n")
        self.assertEqual(self.update()[0], installer.EXIT_PENDING)

    def test_the_json_output_of_the_update(self):
        code, data, _ = self.update()
        self.assertEqual(data["codigo_saida"], code)
        self.assertEqual(data["historico_do_kit"], "disponivel")
        self.assertTrue(data["registro"]["encontrado"])
        self.assertEqual(data["registro"]["arquivos"], len(INSTALLED_BY_DEFAULT))
        self.assertEqual(data["kit_versao"]["commit"], self.kit.head())
        for key in ("atualizavel", "trocado", "removido_pelo_projeto", "saiu_do_kit", "personalizado"):
            self.assertIn(key, data["contagem"])
        for item in data["arquivos"]:
            self.assertEqual(set(item), {"caminho", "situacao", "copiado", "kit_traz", "motivo"})
        _, install_data, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(install_data["operacao"], "instalar")
        # Com registro, o histórico é consultado também sem --atualizar, para comparar o kit com o registro.
        self.assertEqual(install_data["historico_do_kit"], "disponivel")
        self.forget_record()
        _, install_data, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(install_data["historico_do_kit"], "nao_consultado")

    def test_the_install_plan_points_to_the_update_mode(self):
        code, out, _ = run_cli(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        self.assertIn("--atualizar", out)

    def test_help_documents_the_update_mode(self):
        code, out, _ = run_cli("--help")
        self.assertEqual(code, 0)
        for text in ("--atualizar", "--trocar-adaptadores", RECORD, "não atualiza um kit já instalado", "histórico"):
            self.assertIn(text, out)


class ExecutionBitOfEqualFilesTests(TempCase):
    """O conteúdo é igual ao do kit, mas o arquivo do kit é executável e o do projeto não, como um .sh que perdeu a permissão."""

    TASK = "scripts/tarefa.sh"

    def setUp(self):
        super().setUp()
        if os.name != "posix":
            self.skipTest("permissões POSIX")
        write(self.dest, self.TASK, MINI_FILES[self.TASK])
        (self.dest / self.TASK).chmod(0o644)

    def mode(self, root):
        return stat.S_IMODE((root / self.TASK).stat().st_mode)

    def test_the_plan_signals_it_and_never_changes_the_mode(self):
        for extra in ((), ("--aplicar",), ("--atualizar",), ("--atualizar", "--aplicar")):
            with self.subTest(modo=extra):
                code, _, files = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK)
                item = files[self.TASK]
                self.assertEqual(item["situacao"], installer.STATUS_SAME)
                self.assertFalse(item["copiado"])
                for word in ("o arquivo do kit é executável e este não", "não muda a permissão", "chmod +x"):
                    self.assertIn(word, item["motivo"])
                code, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                self.assertIn(f"= {self.TASK} (o arquivo do kit é executável e este não", out)
                self.assertEqual(self.mode(self.dest), 0o644)
        # Os outros iguais seguem sem motivo.
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_SAME)
        self.assertEqual(files["docs/guia.md"]["motivo"], "")

    def test_nothing_is_signaled_when_the_project_file_runs_or_the_kit_file_does_not(self):
        for kit_mode, project_mode in ((0o755, 0o755), (0o755, 0o700), (0o644, 0o755), (0o644, 0o644)):
            with self.subTest(kit=oct(kit_mode), projeto=oct(project_mode)):
                (self.kit.root / self.TASK).chmod(kit_mode)
                (self.dest / self.TASK).chmod(project_mode)
                for extra in ((), ("--atualizar",)):
                    _, _, files = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(files[self.TASK]["situacao"], installer.STATUS_SAME)
                    self.assertEqual(files[self.TASK]["motivo"], "")

    def test_without_the_execution_bit_as_on_windows_nothing_is_signaled(self):
        with mock.patch.object(installer, "_execution_bit_exists", return_value=False):
            for extra in ((), ("--atualizar",)):
                with self.subTest(modo=extra):
                    _, _, files = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                    self.assertEqual(files[self.TASK]["situacao"], installer.STATUS_SAME)
                    self.assertEqual(files[self.TASK]["motivo"], "")
                    _, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                    self.assertNotIn("executável", out)

    def test_the_replacement_and_the_equal_file_give_the_same_warning(self):
        # O atualizável ganha a execução na troca; o igual fica como está. Os dois avisos falam da mesma permissão.
        self.install()
        self.kit.write(self.TASK, b"#!/bin/sh\necho v2\n")
        self.kit.commit("v2 da tarefa")
        (self.dest / self.TASK).chmod(0o644)
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(files[self.TASK]["situacao"], installer.STATUS_UPDATABLE)
        self.assertIn("permissão de execução do arquivo do kit", files[self.TASK]["motivo"])
        with mock.patch.object(installer, "_execution_bit_exists", return_value=False):
            _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertNotIn("permissão de execução", files[self.TASK]["motivo"])
        run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(self.mode(self.dest), 0o755)
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(files[self.TASK]["situacao"], installer.STATUS_SAME)
        self.assertEqual(files[self.TASK]["motivo"], "")

    def test_in_the_same_plan_the_equal_warning_does_not_contradict_the_replacement(self):
        # O atualizável ganha a execução na troca. O aviso do igual fala só do igual, que nada grava.
        self.install()
        self.kit.write(self.TASK, b"#!/bin/sh\necho v2\n")
        self.kit.commit("v2 da tarefa")
        (self.kit.root / "docs" / "extra.md").chmod(0o755)
        (self.dest / self.TASK).chmod(0o644)
        (self.dest / "docs" / "extra.md").chmod(0o644)
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(files[self.TASK]["situacao"], installer.STATUS_UPDATABLE)
        self.assertIn(installer.GAINS_EXECUTION, files[self.TASK]["motivo"])
        equal = files["docs/extra.md"]
        self.assertEqual(equal["situacao"], installer.STATUS_SAME)
        self.assertIn("o conteúdo é igual", equal["motivo"])
        self.assertNotIn("de um arquivo que já existe", equal["motivo"])


# Roda o instalador num processo próprio, com o kit de teste no lugar do kit do repositório.
RUN_WITH_KIT = (
    "import importlib.util, sys\n"
    "spec = importlib.util.spec_from_file_location('instalador', sys.argv[1])\n"
    "module = importlib.util.module_from_spec(spec)\n"
    "sys.modules['instalador'] = module\n"
    "spec.loader.exec_module(module)\n"
    "raise SystemExit(module.main(sys.argv[3:], kit_root=sys.argv[2]))\n"
)
# Um caractere que a cp1252 de um console do Windows não tem.
OUTSIDE_CP1252 = chr(0x0151)


class JsonEncodingTests(TempCase):
    """O --json sai em UTF-8, com os acentos como estão, qualquer que seja a codificação do terminal."""

    NAME = "docs/coração.md"

    def setUp(self):
        super().setUp()
        self.kit.write(self.NAME, b"do kit\n")
        self.kit.commit("arquivo com acento")
        self.dest = self.tmp / f"projeto-ação-{OUTSIDE_CP1252}"
        self.dest.mkdir()
        write(self.dest, self.NAME, b"do projeto\n")

    def run_redirected(self, *args):
        """Roda num console em cp1252, com a saída redirecionada para um arquivo."""
        output = self.tmp / "saida.json"
        env = git_env({"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
        with output.open("wb") as handle:
            result = subprocess.run(
                [sys.executable, "-B", "-c", RUN_WITH_KIT, str(INSTALLER_PATH), str(self.kit.root), *args],
                stdout=handle,
                stderr=subprocess.PIPE,
                env=env,
                cwd=self.tmp,
                timeout=120,
            )
        return result.returncode, output.read_bytes(), result.stderr.decode("utf-8", errors="replace")

    def test_the_json_keeps_the_accents_as_they_are(self):
        code, out, _ = run_cli(str(self.dest), "--json", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING)
        for word in (self.NAME, "conteúdo", f"projeto-ação-{OUTSIDE_CP1252}"):
            self.assertIn(word, out)
        self.assertNotIn("\\u00", out)
        files = {item["caminho"]: item for item in json.loads(out)["arquivos"]}
        self.assertIn("conteúdo", files[self.NAME]["motivo"])
        code, out, _ = run_cli(str(self.tmp / "não-existe"), "--json", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_ERROR)
        self.assertIn("não-existe", out)
        self.assertIn("não-existe", json.loads(out)["erro"])

    def test_the_json_is_utf8_even_in_a_cp1252_console(self):
        code, raw, err = self.run_redirected(str(self.dest), "--json")
        self.assertEqual(code, installer.EXIT_PENDING, err)
        self.assertNotIn("Traceback", err)
        text = raw.decode("utf-8")
        for word in (self.NAME, "conteúdo", f"projeto-ação-{OUTSIDE_CP1252}"):
            self.assertIn(word, text)
        data = json.loads(text)
        self.assertEqual(data["destino"], str(self.dest))
        files = {item["caminho"]: item for item in data["arquivos"]}
        self.assertEqual(files[self.NAME]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("conteúdo", files[self.NAME]["motivo"])
        # O erro de uso também sai em UTF-8.
        missing = self.tmp / f"não-existe-{OUTSIDE_CP1252}"
        code, raw, err = self.run_redirected(str(missing), "--json")
        self.assertEqual(code, installer.EXIT_ERROR, err)
        self.assertNotIn("Traceback", err)
        self.assertIn(str(missing), json.loads(raw.decode("utf-8"))["erro"])

    def test_a_name_that_is_not_utf8_comes_out_escaped(self):
        # Um nome que não é UTF-8 chega do git ou do disco com um substituto solto, que o UTF-8 não grava.
        name = "docs/a" + chr(0xDCFF) + ".md"
        text = installer._json_text({"caminho": name, "motivo": "conteúdo"})
        self.assertIn("conteúdo", text)
        self.assertEqual(json.loads(text.encode("utf-8").decode("utf-8"))["caminho"], name)


class UpdateWithoutHistoryTests(TempCase):
    """O kit sem histórico do git: baixado em zip ou num clone raso."""

    def setUp(self):
        super().setUp()
        self.install()
        self.kit.write("docs/guia.md", GUIA_V2)
        self.kit.commit("v2 do guia")

    def test_without_history_the_record_alone_replaces_nothing(self):
        # Sem o histórico, um registro mudado à mão seria a única prova: sozinho, ele não troca nada.
        self.kit.write("docs/novo.md", b"novo\n")
        self.kit.write("AGENTS.md", b"# instrucoes do kit v2\n")
        self.kit.commit("v2 com um arquivo novo e o AGENTS")
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=kit)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["historico_do_kit"], "sem_git")
        self.assertFalse(data["confiar_no_registro"])
        self.assertEqual(data["contagem"]["so_pelo_registro"], 1)
        self.assertEqual(data["contagem"][installer.STATUS_UPDATABLE], 0)
        item = files["docs/guia.md"]
        self.assertEqual(item["situacao"], installer.STATUS_CONFLICT)
        for word in ("registro", "clone do kit com histórico", "--confiar-no-registro"):
            self.assertIn(word, item["motivo"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=kit)
        self.assertIn("Histórico do kit: indisponível", out)
        self.assertIn("sozinho, não troca nenhum arquivo", out)
        self.assertIn("Aviso: sem o histórico do kit, só o registro prova", out)
        self.assertIn("clone do kit com histórico", out)
        self.assertIn("--confiar-no-registro", out)

        code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", kit_root=kit)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertFalse(files["docs/guia.md"]["copiado"])
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
        self.assertEqual(read_record(self.dest)["arquivos"]["docs/guia.md"], lf_hash(MINI_FILES["docs/guia.md"]))
        # O que não depende do registro segue igual: o novo entra, o igual fica, a fusão fica e nada sai.
        self.assertTrue(files["docs/novo.md"]["copiado"])
        self.assertEqual((self.dest / "docs" / "novo.md").read_bytes(), b"novo\n")
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_SAME)
        self.assertEqual(files["AGENTS.md"]["situacao"], installer.STATUS_MERGE)
        self.assertEqual((self.dest / "AGENTS.md").read_bytes(), MINI_FILES["AGENTS.md"])
        self.assertTrue(INSTALLED_BY_DEFAULT <= project_files(self.dest))

    def test_with_the_option_a_kit_without_git_still_updates_with_the_record(self):
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        code, data, files = run_json(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=kit)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["historico_do_kit"], "sem_git")
        self.assertTrue(data["confiar_no_registro"])
        self.assertEqual(data["contagem"]["so_pelo_registro"], 1)
        item = files["docs/guia.md"]
        self.assertEqual(item["situacao"], installer.STATUS_UPDATABLE)
        self.assertIn("não pôde ser conferido", item["motivo"])
        self.assertIn("--confiar-no-registro", item["motivo"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=kit)
        self.assertIn("Histórico do kit: indisponível", out)
        self.assertIn("a prova de que o projeto não mexeu é só o registro", out)
        self.assertIn("não pode ser conferido", out)
        self.assertIn("Aviso: com --confiar-no-registro", out)
        _, out, _ = run_cli(str(self.dest), "--atualizar", "--aplicar", "--confiar-no-registro", kit_root=kit)
        self.assertIn("Trocados pela versão do kit (1)", out)
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), GUIA_V2)

    def test_a_shallow_or_partial_clone_needs_the_option_too(self):
        shallow = self.tmp / "clone-raso"
        subprocess.run(
            [GIT, "clone", "-q", "--depth", "1", self.kit.root.as_uri(), str(shallow)],
            check=True,
            capture_output=True,
            env=git_env(),
        )
        partial = self.tmp / "clone-parcial"
        subprocess.run(
            [GIT, "clone", "-q", self.kit.root.as_uri(), str(partial)], check=True, capture_output=True, env=git_env()
        )
        git(partial, "config", "extensions.partialClone", "origin")
        for state, clone in (("raso", shallow), ("parcial", partial)):
            with self.subTest(historico=state):
                code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", kit_root=clone)
                self.assertEqual(data["historico_do_kit"], state)
                self.assertEqual(code, installer.EXIT_PENDING)
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
                self.assertIn("--confiar-no-registro", files["docs/guia.md"]["motivo"])
                self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
                _, data, files = run_json(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=clone)
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_UPDATABLE)
                self.assertTrue(data["confiar_no_registro"])

    def test_without_the_record_the_option_changes_nothing(self):
        (self.dest / RECORD).unlink()
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", "--confiar-no-registro", kit_root=kit)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertTrue(data["confiar_no_registro"])
        self.assertEqual(data["contagem"]["so_pelo_registro"], 0)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("sem registro e sem o histórico", files["docs/guia.md"]["motivo"])
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
        (self.dest / RECORD).unlink()
        _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=kit)
        self.assertIn("Sem registro, --confiar-no-registro não muda nada", out)

    def test_without_record_and_without_history_what_differs_is_a_conflict(self):
        (self.dest / RECORD).unlink()
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", kit_root=kit)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("histórico", files["docs/guia.md"]["motivo"])
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=kit)
        self.assertIn("Aviso", out)
        self.assertIn("não há como provar", out)

    def test_a_shallow_clone_has_no_history(self):
        clone = self.tmp / "clone-raso"
        subprocess.run(
            [GIT, "clone", "-q", "--depth", "1", self.kit.root.as_uri(), str(clone)],
            check=True,
            capture_output=True,
            env=git_env(),
        )
        (self.dest / RECORD).unlink()
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=clone)
        self.assertEqual(data["historico_do_kit"], "raso")
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertEqual(code, installer.EXIT_PENDING)
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=clone)
        self.assertIn("raso", out)

    def test_a_partial_clone_has_no_history(self):
        # Um clone parcial marca a falta de objetos de uma destas formas; o git buscaria o que falta na rede.
        (self.dest / RECORD).unlink()
        for key, value in (("extensions.partialClone", "origin"), ("remote.origin.promisor", "true")):
            with self.subTest(config=key):
                clone = self.tmp / f"clone-{key}"
                subprocess.run(
                    [GIT, "clone", "-q", self.kit.root.as_uri(), str(clone)],
                    check=True,
                    capture_output=True,
                    env=git_env(),
                )
                git(clone, "config", key, value)
                code, data, files = run_json(str(self.dest), "--atualizar", kit_root=clone)
                self.assertEqual(data["historico_do_kit"], "parcial")
                self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_CONFLICT)
                self.assertEqual(code, installer.EXIT_PENDING)

    def test_a_partial_clone_stays_partial_with_git_config_in_the_environment(self):
        # Com o GIT_CONFIG posto, o git config --local para com erro. O instalador tira a variável do
        # ambiente, e a configuração do clone continua dizendo que ele é parcial.
        clone = self.tmp / "clone-parcial"
        subprocess.run(
            [GIT, "clone", "-q", self.kit.root.as_uri(), str(clone)], check=True, capture_output=True, env=git_env()
        )
        git(clone, "config", "extensions.partialClone", "origin")
        config = write(self.tmp, "config-de-fora", b"[symbiote]\n\tmarca = 1\n")
        with mock.patch.dict(os.environ, {**ISOLATED_GIT, "GIT_CONFIG": str(config)}):
            self.assertEqual(installer.history_state(clone, installer.LISTING_GIT), installer.HISTORY_PARTIAL)

    def test_a_partial_mark_in_a_file_included_by_the_clone_config_counts(self):
        # Um arquivo incluído pela configuração do clone faz parte dela: a marca de clone parcial nele conta.
        contents = {
            "extensions.partialClone": b"[extensions]\n\tpartialClone = origin\n",
            "remote.origin.promisor": b'[remote "origin"]\n\tpromisor = true\n',
        }
        for key, content in contents.items():
            with self.subTest(config=key):
                clone = self.tmp / f"clone-com-include-{key}"
                subprocess.run(
                    [GIT, "clone", "-q", self.kit.root.as_uri(), str(clone)], check=True, capture_output=True, env=git_env()
                )
                write(clone / ".git", "parcial.config", content)
                git(clone, "config", "include.path", "parcial.config")
                with mock.patch.dict(os.environ, ISOLATED_GIT):
                    self.assertEqual(installer.history_state(clone, installer.LISTING_GIT), installer.HISTORY_PARTIAL)


class KitAgainstRecordTests(TempCase):
    """O kit que atualiza diante do commit do kit que gravou o registro.

    O v2 muda o guia; o v3 volta o guia ao conteúdo do v1 e muda o fluxo. O
    projeto foi atualizado até o v3.
    """

    def setUp(self):
        super().setUp()
        self.install()
        self.kit.write("docs/guia.md", GUIA_V2)
        self.kit.commit("v2 do guia")
        git(self.kit.root, *COMMITTER, "tag", "v2")
        self.kit.write("docs/guia.md", MINI_FILES["docs/guia.md"])
        self.kit.write("processes/fluxo.md", b"fluxo v3\n")
        self.kit.commit("v3")
        code, out, _ = run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.v3 = read_record(self.dest)["kit"]
        self.assertEqual(self.v3["commit"], self.kit.head())

    def clone_at(self, tag):
        clone = self.tmp / f"clone-{tag}"
        subprocess.run(
            [GIT, "clone", "-q", self.kit.root.as_uri(), str(clone)], check=True, capture_output=True, env=git_env()
        )
        git(clone, "checkout", "-q", tag)
        return clone

    def test_the_same_or_a_newer_kit_is_said_so(self):
        _, data, _ = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(data["kit_frente_ao_registro"], "mesmo_commit")
        self.kit.write("docs/extra.md", b"extra v4\n")
        self.kit.commit("v4")
        _, data, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(data["kit_frente_ao_registro"], "mais_novo")
        self.assertIn("versão nova", files["docs/extra.md"]["motivo"])
        # Com registro, o modo de instalar também compara o kit com o commit do registro.
        _, install, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(install["kit_frente_ao_registro"], "mais_novo")
        (self.dest / RECORD).unlink()
        _, install, _ = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertEqual(install["kit_frente_ao_registro"], "nao_consultado")

    def test_an_older_kit_with_history_replaces_nothing_and_says_why(self):
        old = self.clone_at("v2")
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=old)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
        # O guia do projeto é o do v1, que o v2 também publicou: sem a regra, ele voltaria ao v2.
        for rel in ("docs/guia.md", "processes/fluxo.md"):
            with self.subTest(arquivo=rel):
                self.assertEqual(files[rel]["situacao"], installer.STATUS_CONFLICT)
                self.assertIn("mais antigo ou de outro ramo", files[rel]["motivo"])
                self.assertNotIn("versão nova", files[rel]["motivo"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=old)
        self.assertIn("Aviso: o commit do kit que gravou o registro não está no histórico deste kit", out)
        self.assertIn(f"O registro foi gravado pelo kit {self.v3['versao']}", out)
        self.assertIn("Não funda nada deste kit", out)
        before = snapshot(self.dest)
        code, _, files = run_json(str(self.dest), "--atualizar", "--aplicar", kit_root=old)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(snapshot(self.dest), before)

    def test_a_project_change_with_an_older_kit_does_not_say_the_kit_is_newer(self):
        write(self.dest, "processes/fluxo.md", b"fluxo do projeto\n")
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.clone_at("v2"))
        reason = files["processes/fluxo.md"]["motivo"]
        self.assertIn("o projeto mexeu", reason)
        self.assertIn("mais antigo ou de outro ramo", reason)
        self.assertNotIn("versão nova", reason)

    def test_a_kit_without_history_warns_it_cannot_tell_which_is_newer(self):
        # O zip do v2 é mais antigo que o v3 do registro: com a opção, ele voltaria o fluxo à versão dele.
        old = copy_without_git(self.clone_at("v2"), self.tmp / "zip-v2")
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=old)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["kit_frente_ao_registro"], "desconhecido")
        self.assertEqual(files["processes/fluxo.md"]["situacao"], installer.STATUS_CONFLICT)
        _, out, _ = run_cli(str(self.dest), "--atualizar", kit_root=old)
        self.assertIn("um kit mais antigo voltaria", out)
        code, data, files = run_json(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=old)
        self.assertEqual(data["kit_frente_ao_registro"], "desconhecido")
        item = files["processes/fluxo.md"]
        self.assertEqual(item["situacao"], installer.STATUS_UPDATABLE)
        self.assertIn("não pôde ser conferido", item["motivo"])
        self.assertIn("versão diferente", item["motivo"])
        self.assertNotIn("versão nova", item["motivo"])
        _, out, _ = run_cli(str(self.dest), "--atualizar", "--confiar-no-registro", kit_root=old)
        self.assertIn("não há como saber", out)
        self.assertIn("um kit mais antigo voltaria", out)

    def test_the_option_does_not_override_an_older_kit_with_history(self):
        old = self.clone_at("v2")
        before = snapshot(self.dest)
        code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", "--confiar-no-registro", kit_root=old)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
        for rel in ("docs/guia.md", "processes/fluxo.md"):
            with self.subTest(arquivo=rel):
                self.assertEqual(files[rel]["situacao"], installer.STATUS_CONFLICT)
                self.assertIn("mais antigo ou de outro ramo", files[rel]["motivo"])
        self.assertEqual(snapshot(self.dest), before)

    def test_a_run_that_copies_or_replaces_nothing_keeps_the_kit_of_the_record(self):
        same = copy_without_git(self.kit.root, self.tmp / "zip-v3")
        for extra in (("--aplicar",), ("--atualizar", "--aplicar")):
            with self.subTest(modo=extra):
                code, out, _ = run_cli(str(self.dest), *extra, kit_root=same)
                self.assertEqual(code, installer.EXIT_OK, out)
                self.assertEqual(read_record(self.dest)["kit"], self.v3)
        # Um kit sem versão que copia um arquivo mantém o commit do registro e se anota à parte.
        write(same, "docs/novo.md", b"novo\n")
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=same)
        self.assertEqual(code, installer.EXIT_OK, out)
        record = read_record(self.dest)
        self.assertEqual(record["kit"], self.v3)
        self.assertEqual(record["kit_nao_conferido"], {"versao": None, "commit": None})


class OlderKitWritesNothingTests(TempCase):
    """Um kit mais antigo ou de outro ramo que o do registro não grava nada no projeto.

    O v2 traz o antigo.md e muda o guia; o v3 tira o antigo.md, volta o guia
    ao conteúdo do v1 e muda o fluxo. O projeto foi instalado com o v3.
    """

    def setUp(self):
        super().setUp()
        self.kit.write("docs/antigo.md", b"antigo v2\n")
        self.kit.write("docs/guia.md", GUIA_V2)
        self.kit.commit("v2")
        git(self.kit.root, *COMMITTER, "tag", "v2")
        self.kit.remove("docs/antigo.md")
        self.kit.write("docs/guia.md", MINI_FILES["docs/guia.md"])
        self.kit.write("processes/fluxo.md", b"fluxo v3\n")
        self.kit.commit("v3")
        git(self.kit.root, *COMMITTER, "tag", "v3")
        self.install()
        self.v3 = read_record(self.dest)["kit"]
        self.assertEqual(self.v3["commit"], self.kit.head())

    def clone_at(self, tag):
        clone = self.tmp / f"clone-{tag}"
        subprocess.run(
            [GIT, "clone", "-q", self.kit.root.as_uri(), str(clone)], check=True, capture_output=True, env=git_env()
        )
        git(clone, "checkout", "-q", tag)
        return clone

    def assert_nothing_written(self, kit, modes):
        before = snapshot(self.dest)
        for extra in modes:
            # Duas vezes: a segunda execução não pode se achar no mesmo commit do registro.
            for run in (1, 2):
                with self.subTest(modo=extra, execucao=run):
                    code, data, files = run_json(str(self.dest), *extra, kit_root=kit)
                    self.assertEqual(code, installer.EXIT_PENDING)
                    self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
                    self.assertEqual(data["contagem"]["copiado"], 0)
                    self.assertEqual(data["contagem"]["trocado"], 0)
                    self.assertFalse(data["registro"]["gravado"])
                    self.assertEqual(snapshot(self.dest), before)
        self.assertEqual(read_record(self.dest)["kit"], self.v3)
        return files

    def test_an_older_kit_copies_and_replaces_nothing_in_either_mode(self):
        old = self.clone_at("v2")
        files = self.assert_nothing_written(old, (("--atualizar", "--aplicar"), ("--aplicar",)))
        item = files["docs/antigo.md"]
        self.assertEqual(item["situacao"], installer.STATUS_BLOCKED)
        self.assertIn("mais antigo ou de outro ramo", item["motivo"])
        self.assertIn("use um kit que tenha", item["motivo"])
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
        self.assertFalse(os.path.lexists(self.dest / "docs" / "antigo.md"))
        # O kit do registro segue valendo.
        code, data, _ = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertEqual(data["kit_frente_ao_registro"], "mesmo_commit")

    def test_a_kit_of_another_branch_copies_and_replaces_nothing(self):
        git(self.kit.root, "checkout", "-q", "-b", "lado", "v1")
        self.kit.write("docs/lado.md", b"so no ramo\n")
        self.kit.write("docs/extra.md", b"extra do ramo\n")
        self.kit.commit("ramo com um arquivo novo e o extra mudado")
        git(self.kit.root, "checkout", "-q", "main")
        files = self.assert_nothing_written(self.clone_at("lado"), (("--atualizar", "--aplicar"), ("--aplicar",)))
        self.assertEqual(files["docs/lado.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertEqual((self.dest / "docs" / "extra.md").read_bytes(), MINI_FILES["docs/extra.md"])

    def test_an_older_kit_with_nothing_to_write_still_says_why(self):
        # O projeto foi ao v4, que só traz um arquivo novo; com o v3, todo o resto é igual.
        self.kit.write("docs/v4.md", b"v4\n")
        self.kit.commit("v4")
        self.install()
        old = self.clone_at("v3")
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=old)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
        self.assertEqual(files["docs/v4.md"]["situacao"], installer.STATUS_LEFT)
        before = (self.dest / RECORD).read_bytes()
        for extra in (("--aplicar",), ("--atualizar", "--aplicar"), ("--aplicar", "--trocar-adaptadores", "--adaptador", "stacks/demo")):
            with self.subTest(modo=extra):
                code, out, _ = run_cli(str(self.dest), *extra, kit_root=old)
                self.assertEqual(code, installer.EXIT_PENDING, out)
                self.assertIn("O registro de instalação ficou como está", out)
                self.assertEqual((self.dest / RECORD).read_bytes(), before)
        self.assertFalse(os.path.lexists(self.dest / "adapters"))

    def test_the_plan_says_why_and_what_to_do_in_both_modes(self):
        old = self.clone_at("v2")
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                _, out, _ = run_cli(str(self.dest), *extra, kit_root=old)
                self.assertIn("Aviso: o commit do kit que gravou o registro não está no histórico deste kit", out)
                self.assertIn("Nada deste kit é gravado no projeto", out)
                self.assertIn("use um kit que tenha esse commit", out)
                self.assertIn(f"O registro foi gravado pelo kit {self.v3['versao']}", out)
                self.assertIn("Não funda nada deste kit", out)
                self.assertIn("o --aplicar também não grava nada", out)
        _, out, _ = run_cli("--help")
        self.assertIn("nada é gravado, com ou sem --atualizar", out)

    def test_a_kit_without_history_keeps_the_reference_against_an_older_kit(self):
        # Sem histórico, a relação com o registro não pode ser calculada. A aplicação a partir desse kit
        # não pode apagar o commit do registro, que protege contra a volta a uma versão antiga.
        full_v2 = self.clone_at("v2")
        zip_v2 = copy_without_git(full_v2, self.tmp / "zip-v2")
        shallow_v2 = self.tmp / "raso-v2"
        subprocess.run(
            [GIT, "clone", "-q", "--depth", "1", "--branch", "v2", self.kit.root.as_uri(), str(shallow_v2)],
            check=True,
            capture_output=True,
            env=git_env(),
        )
        v2_commit = git(self.kit.root, "rev-parse", "v2^{commit}")
        for name, kit, extra, unchecked in (
            ("zip", zip_v2, ("--aplicar",), {"versao": None, "commit": None}),
            ("raso", shallow_v2, ("--atualizar", "--aplicar"), v2_commit),
        ):
            with self.subTest(kit=name):
                dest = self.tmp / f"projeto-{name}"
                dest.mkdir()
                code, out, _ = run_cli(str(dest), "--aplicar", kit_root=self.kit.root)
                self.assertEqual(code, installer.EXIT_OK, out)
                code, data, files = run_json(str(dest), *extra, kit_root=kit)
                self.assertEqual(data["kit_frente_ao_registro"], "desconhecido")
                self.assertTrue(files["docs/antigo.md"]["copiado"])
                record = read_record(dest)
                self.assertEqual(record["kit"], self.v3)
                if isinstance(unchecked, dict):
                    self.assertEqual(record["kit_nao_conferido"], unchecked)
                else:
                    self.assertEqual(record["kit_nao_conferido"]["commit"], unchecked)
                _, data, _ = run_json(str(dest), kit_root=self.kit.root)
                self.assertEqual(data["registro"]["kit"], self.v3)
                self.assertEqual(data["registro"]["kit_nao_conferido"], record["kit_nao_conferido"])
                _, out, _ = run_cli(str(dest), kit_root=self.kit.root)
                self.assertIn("A última aplicação veio de um kit que não pôde ser conferido", out)
                # O kit antigo com histórico continua reconhecido como antigo e não grava nada.
                for run in (1, 2):
                    code, data, _ = run_json(str(dest), "--atualizar", "--aplicar", kit_root=full_v2)
                    self.assertEqual(code, installer.EXIT_PENDING)
                    self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
                    self.assertEqual((dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
                self.assertEqual(read_record(dest)["kit"], self.v3)

    def test_a_shallow_or_partial_clone_that_proves_the_kit_older_writes_nothing(self):
        # O clone tem o commit do registro, e o HEAD do kit está no histórico dele. Essa resposta do git
        # vale num clone raso ou parcial como num completo: o kit é mais antigo.
        shallow = self.tmp / "raso-com-v3"
        subprocess.run(
            [GIT, "clone", "-q", "--depth", "2", self.kit.root.as_uri(), str(shallow)],
            check=True,
            capture_output=True,
            env=git_env(),
        )
        git(shallow, "checkout", "-q", "HEAD~1")
        partial = self.clone_at("v2")
        git(partial, "config", "extensions.partialClone", "origin")
        v2_commit = git(self.kit.root, "rev-parse", "v2^{commit}")
        for state, kit in (("raso", shallow), ("parcial", partial)):
            with self.subTest(historico=state):
                self.assertEqual(git(kit, "rev-parse", "HEAD"), v2_commit)
                _, data, _ = run_json(str(self.dest), "--atualizar", kit_root=kit)
                self.assertEqual(data["historico_do_kit"], state)
                files = self.assert_nothing_written(
                    kit, (("--aplicar",), ("--atualizar", "--aplicar", "--confiar-no-registro"))
                )
                self.assertEqual(files["docs/antigo.md"]["situacao"], installer.STATUS_BLOCKED)
                self.assertFalse(os.path.lexists(self.dest / "docs" / "antigo.md"))
                self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), MINI_FILES["docs/guia.md"])
                self.assertNotIn("kit_nao_conferido", read_record(self.dest))
                for extra in ((), ("--atualizar", "--confiar-no-registro")):
                    _, out, _ = run_cli(str(self.dest), *extra, kit_root=kit)
                    self.assertIn("Aviso: o commit do kit que gravou o registro não está no histórico deste kit", out)
                    self.assertNotIn("não há como saber", out)

    def test_a_rewritten_record_commit_has_a_documented_way_out(self):
        # O commit do registro foi reescrito, como num amend, e não existe em kit nenhum: até um kit mais
        # novo aparece como mais antigo ou de outro ramo. O plano aponta a saída, e ela funciona.
        git(self.kit.root, "tag", "-d", "v3")
        git(self.kit.root, *COMMITTER, "commit", "-q", "--amend", "--no-verify", "-m", "v3 reescrito")
        self.kit.write("docs/v4.md", b"v4\n")
        self.kit.commit("v4")
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["kit_frente_ao_registro"], "mais_antigo_ou_outro_ramo")
        self.assertEqual(files["docs/v4.md"]["situacao"], installer.STATUS_BLOCKED)
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                _, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertIn("Se esse commit foi reescrito", out)
                self.assertIn("O kit diante do registro", out)
        _, out, _ = run_cli("--help")
        self.assertIn("reescrito", out)
        # A saída: depois de conferir o projeto, o commit do registro vira null, e o kit seguinte grava o dele.
        record = read_record(self.dest)
        record["kit"]["commit"] = None
        write(self.dest, RECORD, json.dumps(record).encode("utf-8"))
        code, data, files = run_json(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertTrue(files["docs/v4.md"]["copiado"])
        self.assertEqual(read_record(self.dest)["kit"]["commit"], self.kit.head())
        _, data, _ = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(data["kit_frente_ao_registro"], "mesmo_commit")

    def test_help_says_how_a_kit_without_history_keeps_the_reference(self):
        _, out, _ = run_cli("--help")
        for word in ("mantém o commit do registro", "kit_nao_conferido", "só avança", "clone raso ou parcial"):
            with self.subTest(palavra=word):
                self.assertIn(word, " ".join(out.split()))

    def test_the_plan_says_the_kit_without_history_keeps_the_reference(self):
        zip_v2 = copy_without_git(self.clone_at("v2"), self.tmp / "zip-v2")
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                _, out, _ = run_cli(str(self.dest), *extra, kit_root=zip_v2)
                self.assertIn("não há como saber se ele é mais novo", out)
                self.assertIn("mantém no registro o commit do kit que o gravou", out)

    def test_a_newer_kit_with_history_clears_the_unchecked_mark(self):
        zip_v2 = copy_without_git(self.clone_at("v2"), self.tmp / "zip-v2")
        run_cli(str(self.dest), "--aplicar", kit_root=zip_v2)
        self.assertIn("kit_nao_conferido", read_record(self.dest))
        # Um kit sem histórico que não grava nada mantém a marca.
        run_cli(str(self.dest), "--aplicar", kit_root=zip_v2)
        self.assertIn("kit_nao_conferido", read_record(self.dest))
        self.kit.write("docs/v4.md", b"v4\n")
        self.kit.commit("v4")
        code, out, _ = run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        record = read_record(self.dest)
        self.assertEqual(record["kit"]["commit"], self.kit.head())
        self.assertNotIn("kit_nao_conferido", record)


class KitLocalChangesTests(TempCase):
    """O kit com mudança que não foi para commit: o que vai para o projeto não é o que o kit publicou."""

    def setUp(self):
        super().setUp()
        self.install()

    def test_a_change_that_is_not_committed_is_reported_and_marked_in_the_record(self):
        self.kit.write("docs/guia.md", b"rascunho local\n")
        # Um arquivo novo só no índice também não foi publicado.
        self.kit.write("docs/novo.md", b"novo no indice\n")
        git(self.kit.root, "add", "docs/novo.md")
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                _, data, _ = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(data["kit_mudancas_locais"], ["docs/guia.md", "docs/novo.md"])
                self.assertEqual(data["kit_versao"]["commit"], self.kit.head())
                self.assertIn("com mudanças locais", data["kit_versao"]["versao"])
                _, out, _ = run_cli(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertIn("mudança local que não foi para commit", out)
                self.assertIn("docs/novo.md", out)
        code, out, _ = run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_OK, out)
        record = read_record(self.dest)["kit"]
        self.assertEqual(record["commit"], self.kit.head())
        self.assertIn("com mudanças locais", record["versao"])

    def test_a_clean_kit_has_no_local_change(self):
        # Só o carimbo de tempo ou só o fim de linha, como num checkout com core.autocrlf, não contam.
        later = (self.kit.root / "docs" / "extra.md").stat().st_mtime + 10
        os.utime(self.kit.root / "docs" / "extra.md", (later, later))
        self.kit.write("docs/guia.md", MINI_FILES["docs/guia.md"].replace(b"\n", b"\r\n"))
        for extra in ((), ("--atualizar",)):
            with self.subTest(modo=extra):
                _, data, _ = run_json(str(self.dest), *extra, kit_root=self.kit.root)
                self.assertEqual(data["kit_mudancas_locais"], [])
                self.assertEqual(data["kit_versao"]["versao"], "v1")
        kit = copy_without_git(self.kit.root, self.tmp / "kit-em-zip")
        _, data, _ = run_json(str(self.dest), kit_root=kit)
        self.assertEqual(data["kit_mudancas_locais"], [])


class KitCloneIsReadOnlyTests(TempCase):
    def setUp(self):
        super().setUp()
        self.install()
        self.kit.write("docs/guia.md", GUIA_V2)
        self.kit.commit("v2 do guia")

    def test_the_history_lookup_does_not_change_the_kit_clone(self):
        # Um arquivo rastreado só com o carimbo de tempo mudado: o git status ou o
        # git diff da árvore regravariam o índice.
        index = self.kit.root / ".git" / "index"
        git(self.kit.root, "status", "--porcelain")
        later = index.stat().st_mtime + 10
        os.utime(self.kit.root / "README.md", (later, later))
        before = snapshot(self.kit.root)
        index_before = index.stat()
        (self.dest / RECORD).unlink()
        for extra in ((), ("--aplicar",), ("--json",), ("--aplicar", "--json")):
            run_cli(str(self.dest), "--atualizar", *extra, kit_root=self.kit.root)
        self.assertEqual(snapshot(self.kit.root), before)
        index_after = index.stat()
        self.assertEqual((index_after.st_mtime_ns, index_after.st_size), (index_before.st_mtime_ns, index_before.st_size))

    def test_hook_variables_and_machine_config_do_not_change_the_lookup(self):
        other = self.tmp / "outro"
        other.mkdir()
        git(other, "-c", "init.defaultBranch=main", "init", "-q")
        write(other, "docs/guia.md", b"outro\n")
        git(other, "add", "-A")
        git(other, *COMMITTER, "commit", "-q", "--no-verify", "-m", "outro")
        config = write(
            self.tmp,
            "gitconfig",
            b"[color]\n\tui = always\n[log]\n\tshowSignature = true\n\tdiffMerges = first-parent\n"
            b"[diff]\n\trelative = true\n\tnoprefix = true\n[core]\n\tquotePath = true\n",
        )
        env = {
            "GIT_DIR": str(other / ".git"),
            "GIT_WORK_TREE": str(other),
            "GIT_INDEX_FILE": str(other / ".git" / "index"),
            "GIT_CONFIG_GLOBAL": str(config),
        }
        (self.dest / RECORD).unlink()
        code, data, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root, env=env)
        self.assertEqual(data["historico_do_kit"], "disponivel")
        self.assertEqual(files["docs/guia.md"]["situacao"], installer.STATUS_UPDATABLE)
        self.assertEqual(data["kit_versao"]["commit"], self.kit.head())

    def lookup_with(self, env):
        """O plano de atualizar sem registro, com o guia do v1 no projeto e as variáveis de quem chama."""
        _, data, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root, env=env)
        return data["historico_do_kit"], files["docs/guia.md"]["situacao"]

    def test_an_object_missing_from_the_kit_clone_is_not_read_from_another_folder(self):
        # Um GIT_ALTERNATE_OBJECT_DIRECTORIES vindo do ambiente não muda os objetos que o instalador lê
        # do clone do kit: a versão do v1 do guia, que falta no clone, não conta, e o guia fica como conflito.
        others = self.tmp / "outros.git"
        git(self.tmp, "init", "-q", "--bare", str(others))
        blob = git(self.kit.root, "rev-parse", "v1:docs/guia.md")
        stored = self.tmp / "guia-v1"
        stored.write_bytes(MINI_FILES["docs/guia.md"])
        self.assertEqual(git(others, "hash-object", "-w", "--", str(stored)), blob)
        (self.kit.root / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
        (self.dest / RECORD).unlink()
        expected = self.lookup_with({})
        self.assertEqual(expected, ("disponivel", installer.STATUS_CONFLICT))
        self.assertEqual(self.lookup_with({"GIT_ALTERNATE_OBJECT_DIRECTORIES": str(others / "objects")}), expected)

    def test_a_graft_file_does_not_change_the_kit_history(self):
        # Um arquivo de enxertos vindo do ambiente não muda o histórico do kit: a versão do v1 do guia conta.
        grafts = write(self.tmp, "enxertos", (self.kit.head() + "\n").encode("ascii"))
        (self.dest / RECORD).unlink()
        expected = ("disponivel", installer.STATUS_UPDATABLE)
        self.assertEqual(self.lookup_with({}), expected)
        self.assertEqual(self.lookup_with({"GIT_GRAFT_FILE": str(grafts)}), expected)

    def test_a_shallow_file_does_not_make_the_kit_look_shallow(self):
        shallow = write(self.tmp, "raso", (self.kit.head() + "\n").encode("ascii"))
        (self.dest / RECORD).unlink()
        self.assertEqual(self.lookup_with({"GIT_SHALLOW_FILE": str(shallow)}), ("disponivel", installer.STATUS_UPDATABLE))

    def test_config_from_the_environment_does_not_make_the_kit_look_partial(self):
        # A configuração vinda do ambiente, por qualquer das três variáveis, não muda o estado do histórico do kit.
        config = write(self.tmp, "config-de-fora", b'[extensions]\n\tpartialClone = origin\n[remote "origin"]\n\tpromisor = true\n')
        cases = {
            "GIT_CONFIG": {"GIT_CONFIG": str(config)},
            "GIT_CONFIG_COUNT": {
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "remote.origin.promisor",
                "GIT_CONFIG_VALUE_0": "true",
            },
            "GIT_CONFIG_PARAMETERS": {"GIT_CONFIG_PARAMETERS": "'extensions.partialclone'='origin'"},
        }
        (self.dest / RECORD).unlink()
        for name, env in cases.items():
            with self.subTest(variavel=name):
                self.assertEqual(self.lookup_with(env), ("disponivel", installer.STATUS_UPDATABLE))

    def test_global_or_system_config_does_not_change_the_history_state(self):
        # O estado do histórico depende só da configuração do clone do kit.
        contents = {
            "extensions.partialClone": b"[extensions]\n\tpartialClone = origin\n",
            "remote.origin.promisor": b'[remote "origin"]\n\tpromisor = true\n',
        }
        (self.dest / RECORD).unlink()
        expected = self.lookup_with({})
        self.assertEqual(expected, ("disponivel", installer.STATUS_UPDATABLE))
        for key, content in contents.items():
            config = str(write(self.tmp, f"config-{key}", content))
            scopes = {
                "GIT_CONFIG_GLOBAL": {"GIT_CONFIG_GLOBAL": config},
                "GIT_CONFIG_SYSTEM": {"GIT_CONFIG_NOSYSTEM": "0", "GIT_CONFIG_SYSTEM": config},
            }
            for name, env in scopes.items():
                with self.subTest(chave=key, variavel=name):
                    self.assertEqual(self.lookup_with(env), expected)

    def test_a_version_that_only_exists_in_a_merged_branch_counts(self):
        git(self.kit.root, "checkout", "-q", "-b", "lado")
        self.kit.write("docs/extra.md", b"extra do ramo\n")
        self.kit.commit("extra no ramo")
        self.kit.write("docs/extra.md", b"extra v3\n")
        self.kit.commit("extra v3 no ramo")
        git(self.kit.root, "checkout", "-q", "main")
        git(self.kit.root, *COMMITTER, "merge", "-q", "--no-ff", "--no-edit", "lado")
        (self.dest / RECORD).unlink()
        write(self.dest, "docs/extra.md", b"extra do ramo\n")
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_UPDATABLE)

    def test_a_version_that_only_exists_in_a_merge_commit_counts(self):
        # O primeiro merge resolve com um conteúdo que nenhum dos lados tinha, e o segundo o troca.
        # Nenhum commit comum mostra esse conteúdo, nem como o lado de antes de uma mudança.
        base = self.kit.head()
        git(self.kit.root, "checkout", "-q", "-b", "lado")
        self.kit.write("docs/extra.md", b"extra do ramo\n")
        self.kit.commit("extra no ramo")
        git(self.kit.root, "checkout", "-q", "-b", "outro", base)
        self.kit.write("docs/extra.md", b"extra v4\n")
        self.kit.commit("extra v4 no outro ramo")
        git(self.kit.root, "checkout", "-q", "main")
        for branch, content in (("lado", b"extra resolvido no merge\n"), ("outro", b"extra v4\n")):
            git(self.kit.root, *COMMITTER, "merge", "-q", "--no-ff", "--no-commit", "-s", "ours", branch)
            self.kit.write("docs/extra.md", content)
            self.kit.commit(f"merge do {branch}")
        self.assertEqual((self.kit.root / "docs" / "extra.md").read_bytes(), b"extra v4\n")
        (self.dest / RECORD).unlink()
        write(self.dest, "docs/extra.md", b"extra resolvido no merge\n")
        _, _, files = run_json(str(self.dest), "--atualizar", kit_root=self.kit.root)
        self.assertEqual(files["docs/extra.md"]["situacao"], installer.STATUS_UPDATABLE)

    def test_every_git_call_runs_without_locks_network_prompt_or_hook_variables(self):
        calls = []
        real_run = subprocess.run

        def spy(args, *rest, **kwargs):
            calls.append((list(args), kwargs.get("env") or {}))
            return real_run(args, *rest, **kwargs)

        env = {name: str(self.tmp / "outro" / name) for name in installer.GIT_REDIRECT_VARS}
        with mock.patch.object(installer.subprocess, "run", spy):
            run_cli(str(self.dest), "--atualizar", "--aplicar", kit_root=self.kit.root, env=env)
        position = 3 + len(installer.GIT_READ_CONFIG)
        commands = {args[position] for args, _ in calls}
        self.assertTrue({"ls-files", "ls-tree", "log", "cat-file", "merge-base"} <= commands, commands)
        for args, git_env_used in calls:
            with self.subTest(comando=args[position]):
                self.assertEqual(git_env_used.get("GIT_OPTIONAL_LOCKS"), "0")
                self.assertEqual(git_env_used.get("GIT_NO_LAZY_FETCH"), "1")
                self.assertEqual(git_env_used.get("GIT_TERMINAL_PROMPT"), "0")
                self.assertFalse(installer.GIT_REDIRECT_VARS & set(git_env_used))


class ZipOfTheRealKitTests(unittest.TestCase):
    """O kit de verdade, baixado como o zip que o git archive gera, sem histórico."""

    def setUp(self):
        if GIT is None:
            raise unittest.SkipTest("git indisponível")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.repo = self.tmp / "repositorio"
        shutil.copytree(
            REPO_ROOT, self.repo, ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store")
        )
        git(self.repo, "-c", "init.defaultBranch=main", "init", "-q")
        git(self.repo, "add", "-A")
        git(self.repo, *COMMITTER, "commit", "-q", "--no-verify", "-m", "v1")

    def zip_kit(self, name):
        archive = self.tmp / f"{name}.zip"
        git(self.repo, "archive", "--format=zip", f"--prefix=Symbiote-AI-{name}/", "-o", str(archive), "HEAD")
        folder = self.tmp / f"zip-{name}"
        folder.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(folder)
        return folder / f"Symbiote-AI-{name}"

    def test_install_and_update_from_a_zip(self):
        dest = self.tmp / "projeto"
        dest.mkdir()
        kit_v1 = self.zip_kit("v1")
        code, out, _ = run_cli(str(dest), "--aplicar", kit_root=kit_v1)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertIn("Aviso", out)
        self.assertEqual(read_record(dest)["kit"], {"versao": None, "commit": None})
        self.assertTrue((dest / "processes" / "simbiose.md").is_file())
        self.assertFalse((dest / "scripts" / "install-kit.py").exists())

        e2e = self.repo / "docs" / "e2e.md"
        e2e.write_bytes(e2e.read_bytes() + b"\nLinha nova da versao 2.\n")
        git(self.repo, *COMMITTER, "commit", "-q", "--no-verify", "-am", "v2")
        kit_v2 = self.zip_kit("v2")
        installed = (dest / "docs" / "e2e.md").read_bytes()
        # Sem o histórico do kit, o registro sozinho não troca nada.
        code, data, files = run_json(str(dest), "--atualizar", kit_root=kit_v2)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(data["historico_do_kit"], "sem_git")
        self.assertFalse(data["confiar_no_registro"])
        self.assertEqual(files["docs/e2e.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("--confiar-no-registro", files["docs/e2e.md"]["motivo"])
        changed = [rel for rel, item in files.items() if item["situacao"] != installer.STATUS_SAME]
        self.assertEqual(changed, ["docs/e2e.md"])
        code, out, _ = run_cli(str(dest), "--atualizar", "--aplicar", kit_root=kit_v2)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        self.assertEqual((dest / "docs" / "e2e.md").read_bytes(), installed)
        # Com a opção, o registro vale como prova, como antes.
        code, data, files = run_json(str(dest), "--atualizar", "--confiar-no-registro", kit_root=kit_v2)
        self.assertEqual(code, installer.EXIT_OK)
        self.assertTrue(data["confiar_no_registro"])
        self.assertEqual(files["docs/e2e.md"]["situacao"], installer.STATUS_UPDATABLE)
        changed = [rel for rel, item in files.items() if item["situacao"] != installer.STATUS_SAME]
        self.assertEqual(changed, ["docs/e2e.md"])
        code, out, _ = run_cli(str(dest), "--atualizar", "--aplicar", "--confiar-no-registro", kit_root=kit_v2)
        self.assertEqual(code, installer.EXIT_OK, out)
        self.assertEqual((dest / "docs" / "e2e.md").read_bytes(), e2e.read_bytes())

        (dest / RECORD).unlink()
        e2e.write_bytes(e2e.read_bytes() + b"\nLinha nova da versao 3.\n")
        git(self.repo, *COMMITTER, "commit", "-q", "--no-verify", "-am", "v3")
        kit_v3 = self.zip_kit("v3")
        code, data, files = run_json(str(dest), "--atualizar", "--aplicar", kit_root=kit_v3)
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(files["docs/e2e.md"]["situacao"], installer.STATUS_CONFLICT)
        self.assertIn("histórico", files["docs/e2e.md"]["motivo"])


class UpdateDocsTests(unittest.TestCase):
    """Os textos explicam o registro e o modo de atualizar."""

    ROOT = REPO_ROOT

    def text(self, path):
        return (self.ROOT / path).read_text(encoding="utf-8")

    def section(self, path, heading):
        import re

        text = self.text(path)
        found = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{2,3}} |\Z)", text, re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(found, f"{path}: seção '{heading}' não encontrada")
        return found.group(1)

    def test_readmes_show_how_to_update_a_project(self):
        for path, apply_heading, update_heading in (
            ("README.md", "### Aplicar o kit a um projeto", "### Atualizar um projeto que já tem o kit"),
            ("README.en.md", "### Apply the kit to a project", "### Update a project that already has the kit"),
        ):
            with self.subTest(path=path):
                import re

                self.assertIn(RECORD, self.section(path, apply_heading))
                update = self.section(path, update_heading)
                self.assertRegex(update, r"python3 scripts/install-kit\.py \S+ --atualizar +#")
                self.assertRegex(update, r"python3 scripts/install-kit\.py \S+ --atualizar --aplicar +#")
                self.assertIn("integrar", update)
                self.assertTrue(re.search(r"\bzip\b", update))
                self.assertIn("`--adaptador stacks/react`", update)

    def test_kit_only_lists_cite_the_installer_and_the_install_list(self):
        for path, heading, words in (
            ("README.md", "### Aplicar o kit a um projeto", ("o próprio instalador", "a lista de instalação")),
            ("README.en.md", "### Apply the kit to a project", ("the installer itself", "the install list")),
            ("processes/simbiose.md", "## Passo 3 — Instalar o kit no projeto novo", ("o próprio instalador", "a lista de instalação")),
            ("scripts/README.md", "### A lista de instalação", ("o próprio instalador", "esta lista")),
        ):
            for word in words:
                with self.subTest(path=path, word=word):
                    self.assertIn(word, self.section(path, heading))

    def test_scripts_readme_documents_the_record_and_the_update_mode(self):
        text = self.text("scripts/README.md")
        installer_part = text.split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        usage = self.section_in(installer_part, "### Uso")
        self.assertIn("--atualizar --aplicar", usage)
        states = self.section_in(installer_part, "### O que o plano mostra")
        for state in ("atualizável", "personalizado", "removido pelo projeto", "saiu do kit"):
            self.assertIn(f"| {state} |", states)
        record = self.section_in(installer_part, "### O registro de instalação")
        for word in (RECORD, "formato", "SHA-256", "CRLF", "código 2", "--trocar-adaptadores"):
            self.assertIn(word, record)
        update = self.section_in(installer_part, "### O modo de atualizar")
        for word in ("Pelo registro", "Pelo histórico do kit", "zip", "clone raso", "nem regrava o índice"):
            self.assertIn(word, update)
        codes = self.section_in(installer_part, "### Códigos de saída")
        self.assertIn("registro de instalação ilegível", codes)
        self.assertIn("atualizáveis a trocar", codes)
        guarantees = self.section_in(installer_part, "### Garantias")
        self.assertNotIn("Não atualiza um kit já instalado", guarantees)
        self.assertIn("Nunca apaga", guarantees)

    def test_integrar_has_the_update_procedure(self):
        update = self.section("processes/integrar.md", "## Atualizar um projeto que já tem o kit")
        for word in ("--atualizar", "--aplicar", "aprovação", "Política de automação", "trecho a trecho", "registro de instalação"):
            self.assertIn(word, update)
        # O --aplicar monta o plano de novo: o kit e o projeto não podem mudar depois da aprovação.
        for word in ("entre o plano e o `--aplicar`", "confira o resumo do `--aplicar` com o plano aprovado"):
            self.assertIn(word, update)
        self.assertIn("entre o plano e o `--aplicar`", self.section("processes/integrar.md", "## Passo 4 — Aplicar (após aprovação)"))
        self.assertIn("atualizar-um-projeto-que-já-tem-o-kit", self.section("processes/integrar.md", "## Passo 1 — Detectar o contexto do projeto"))

    def test_simbiose_routes_a_project_that_has_the_kit_to_the_update(self):
        text = self.text("processes/simbiose.md")
        self.assertIn("integrar.md#atualizar-um-projeto-que-já-tem-o-kit", text)
        self.assertIn(RECORD, self.section("processes/simbiose.md", "## Passo 3 — Instalar o kit no projeto novo"))

    def test_security_says_how_a_fix_reaches_a_project(self):
        text = self.text("SECURITY.md")
        self.assertNotIn("Rodar o instalador de novo não basta", text)
        self.assertNotIn("Running the installer again is not enough", text)
        portuguese, english = text.split("\n# Security policy", 1)
        for half in (portuguese, english):
            self.assertIn("--atualizar --aplicar", half)
            self.assertIn(RECORD, half)

    def test_the_texts_say_exactly_what_the_installer_replaces(self):
        # Sem --atualizar, o instalador regrava o próprio registro; com --atualizar, troca os atualizáveis.
        for path, old in (
            ("README.md", "nunca sobrescreve nem atualiza um kit já instalado"),
            ("README.en.md", "never overwrites a file or updates an already installed kit"),
            ("processes/simbiose.md", "nunca sobrescreve nem apaga arquivos"),
            ("scripts/README.md", "Se nada foi instalado, ele não é criado"),
            ("scripts/README.md", "Sem `--atualizar`, nunca sobrescreve. "),
        ):
            with self.subTest(path=path, old=old):
                self.assertNotIn(old, self.text(path))
        for path, new in (
            ("README.md", "fora o próprio registro"),
            ("README.en.md", "apart from its own record"),
            ("processes/simbiose.md", "sem `--atualizar`, não troca nenhum arquivo do projeto"),
            ("scripts/README.md", "copia um arquivo ou encontra um igual ao do kit"),
        ):
            with self.subTest(path=path, new=new):
                self.assertIn(new, self.text(path))

    def test_the_texts_explain_that_the_record_alone_replaces_nothing_without_history(self):
        option = "--confiar-no-registro"
        text = self.text("scripts/README.md")
        installer_part = text.split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        update = self.section_in(installer_part, "### O modo de atualizar")
        for word in (option, "clone do kit com histórico", "sozinho, não troca nenhum arquivo"):
            self.assertIn(word, update)
        self.assertNotIn("faz esse arquivo passar por intocado e ser trocado;", update)
        self.assertIn(option, self.section_in(installer_part, "### Uso"))
        self.assertIn(option, self.section_in(installer_part, "### Garantias"))
        output = installer_part.split("### Códigos de saída", 1)[1]
        self.assertIn("`confiar_no_registro`", output)
        self.assertIn("`contagem.so_pelo_registro`", output)
        for path, heading, old in (
            ("README.md", "### Atualizar um projeto que já tem o kit", "só vale a prova do registro"),
            ("README.en.md", "### Update a project that already has the kit", "only the record counts as proof"),
        ):
            with self.subTest(path=path):
                section = self.section(path, heading)
                self.assertIn(option, section)
                self.assertNotIn(old, section)
        integrar = self.section("processes/integrar.md", "## Atualizar um projeto que já tem o kit")
        self.assertIn(option, integrar)
        self.assertIn("clone do kit com histórico", self.section("processes/simbiose.md", "## Passo 3 — Instalar o kit no projeto novo"))
        portuguese, english = self.text("SECURITY.md").split("\n# Security policy", 1)
        for half in (portuguese, english):
            self.assertIn(option, half)

    def test_the_readmes_name_the_partial_clone_too(self):
        # O clone parcial também não tem histórico, como o zip e o clone raso.
        for path, heading, word in (
            ("README.md", "### Atualizar um projeto que já tem o kit", "clone raso ou parcial"),
            ("README.en.md", "### Update a project that already has the kit", "shallow or partial clone"),
        ):
            with self.subTest(path=path):
                self.assertIn(word, self.section(path, heading))

    def test_the_texts_say_the_option_never_covers_a_kit_with_git_that_fails(self):
        # A lista ilegível bloqueia o plano. Uma falha posterior no histórico bloqueia a opção.
        portuguese, english = self.text("SECURITY.md").split("\n# Security policy", 1)
        for path, text, words in (
            ("SECURITY.md", portuguese, ("clone raso ou parcial", "pasta `.git`")),
            ("SECURITY.md (en)", english, ("shallow or partial clone", "`.git` folder")),
            (
                "processes/integrar.md",
                self.section("processes/integrar.md", "## Atualizar um projeto que já tem o kit"),
                ("clone raso ou parcial", "código 2 antes de montar o plano", "consulta posterior ao histórico"),
            ),
        ):
            for word in words:
                with self.subTest(path=path, word=word):
                    self.assertIn(word, text)
        installer_part = self.text("scripts/README.md").split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        update = self.section_in(installer_part, "### O modo de atualizar")
        for word in ("código 2 antes de montar o plano", "fora do PATH", "outro dono", "índice", "consulta posterior"):
            with self.subTest(path="scripts/README.md", word=word):
                self.assertIn(word, update)
        output = installer_part.split("### Códigos de saída", 1)[1]
        for word in ("só num ramo ainda sem commit", "commit de `HEAD`"):
            with self.subTest(path="scripts/README.md", word=word):
                self.assertIn(word, output)

    def test_scripts_readme_says_an_equal_file_keeps_its_permission(self):
        text = self.text("scripts/README.md")
        installer_part = text.split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        states = self.section_in(installer_part, "### O que o plano mostra")
        equal = next(line for line in states.splitlines() if line.startswith("| igual |"))
        self.assertIn("executável", equal)
        self.assertIn("permissão", equal)
        self.assertIn("Num igual", self.section_in(installer_part, "### O modo de atualizar"))

    def test_the_texts_say_the_rules_for_an_older_kit_removed_files_and_refused_paths(self):
        installer_part = self.text("scripts/README.md").split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        record = self.section_in(installer_part, "### O registro de instalação")
        self.assertNotIn("Um arquivo que saiu do kit e que o projeto também tirou sai do registro", record)
        for word in (
            "mesmo quando o caminho também sai do kit",
            "enquanto o adaptador está no registro",
            "`kit_nao_conferido`",
            "nunca grava um registro que ele mesmo recusa ler",
            "`CON`",
        ):
            with self.subTest(secao="registro", palavra=word):
                self.assertIn(word, record)
        kit = self.section_in(installer_part, "### O kit diante do registro")
        for word in ("com ou sem `--atualizar`", "não grava nenhum arquivo nem o registro", "`kit_nao_conferido`", "só avança"):
            with self.subTest(secao="kit diante do registro", palavra=word):
                self.assertIn(word, kit)
        self.assertIn("mais antigo ou de outro ramo", self.section_in(installer_part, "### Códigos de saída"))
        self.assertIn("`removidos_que_saem_do_registro`", installer_part.split("### Códigos de saída", 1)[1])
        self.assertIn("recusa", self.section_in(installer_part, "### A lista de instalação"))
        for path, heading, words in (
            ("README.md", "### Atualizar um projeto que já tem o kit", ("não volta", "mais antigo ou de outro ramo")),
            ("README.en.md", "### Update a project that already has the kit", ("does not come back", "another branch")),
        ):
            for word in words:
                with self.subTest(path=path, palavra=word):
                    self.assertIn(word, self.section(path, heading))
        integrar = self.section("processes/integrar.md", "## Atualizar um projeto que já tem o kit")
        for word in ("o `--aplicar` não grava nada", "**bloqueados:**", "`--trocar-adaptadores` e escolhê-lo de novo"):
            with self.subTest(path="processes/integrar.md", palavra=word):
                self.assertIn(word, integrar)
        self.assertIn("mais antigo ou de outro ramo", self.section("processes/simbiose.md", "## Passo 3 — Instalar o kit no projeto novo"))
        portuguese, english = self.text("CONTRIBUTING.md").split("\n# Contributing", 1)
        self.assertIn("`CON`", self.section_in(portuguese, "### Lista de instalação"))
        self.assertIn("`CON`", self.section_in(english, "### Install list"))

    def test_the_texts_explain_the_rewritten_commit_the_earlier_record_and_the_adapter_chosen_again(self):
        installer_part = self.text("scripts/README.md").split("## Instalador do kit", 1)[1].split("\n## ", 1)[0]
        record = self.section_in(installer_part, "### O registro de instalação")
        for word in (
            "instalador anterior",
            "`registro.caminhos_recusados`",
            "`registro.adaptadores_recusados`",
            "sem pôr nada de lado",
            "voltam como novos quando o adaptador é escolhido de novo",
        ):
            with self.subTest(secao="registro", palavra=word):
                self.assertIn(word, record)
        # O nome que só o Windows não grava não torna mais o registro inválido.
        self.assertNotIn("com um nome que o Windows não grava como está, com mais de 4 MiB", record)
        kit = self.section_in(installer_part, "### O kit diante do registro")
        for word in ("reescrito", "`null`", "clone raso ou parcial", "o git acha o kit no histórico dele"):
            with self.subTest(secao="kit diante do registro", palavra=word):
                self.assertIn(word, kit)
        self.assertIn("`caminhos_recusados`", installer_part.split("### Códigos de saída", 1)[1])
        for path, heading, word in (
            ("README.md", "### Atualizar um projeto que já tem o kit", "reescrito"),
            ("README.en.md", "### Update a project that already has the kit", "rewritten"),
        ):
            with self.subTest(path=path):
                section = self.section(path, heading)
                self.assertIn(word, section)
                self.assertIn("scripts/README.md#o-kit-diante-do-registro", section)
        integrar = self.section("processes/integrar.md", "## Atualizar um projeto que já tem o kit")
        for word in ("reescrito", "não aceita mais", "inclusive os que o usuário apagou depois de tirá-lo"):
            with self.subTest(path="processes/integrar.md", palavra=word):
                self.assertIn(word, integrar)

    def test_contributing_reserves_the_record_folder_in_both_halves(self):
        portuguese, english = self.text("CONTRIBUTING.md").split("\n# Contributing", 1)
        self.assertIn("`.symbiote-ai/`", self.section_in(portuguese, "### Lista de instalação"))
        self.assertIn("`.symbiote-ai/`", self.section_in(english, "### Install list"))

    def section_in(self, text, heading):
        start = text.index(heading)
        rest = text[start + len(heading) :]
        end = min((rest.find(mark) for mark in ("\n## ", "\n### ") if rest.find(mark) >= 0), default=len(rest))
        return rest[:end]


if __name__ == "__main__":
    unittest.main()
