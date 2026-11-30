"""Testes do registro de instalação do scripts/install-kit.py.

Os testes usam um kit pequeno, montado numa pasta temporária com a própria
lista de instalação e, quando pedem histórico, com um repositório git de
mentira. Os repositórios não leem a configuração global nem a do sistema.
"""

import contextlib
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
import unittest
from unittest import mock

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
# Os repositórios de mentira não leem a configuração global nem a do sistema.
ISOLATED_GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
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
RECORD_MODES = ((), ("--aplicar",))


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

        # Sem o arquivo no kit e no projeto, não há o que informar, e ele sai do registro.
        (self.dest / "docs" / "extra.md").unlink()
        _, _, files = run_json(str(self.dest), kit_root=self.kit.root)
        self.assertNotIn("docs/extra.md", files)
        self.install()
        self.assertNotIn("docs/extra.md", read_record(self.dest)["arquivos"])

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
            ".env",
            "app/.env.local",
            "package.json",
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

    def test_a_huge_record_is_refused(self):
        raw = valid_record() + b" " * installer.RECORD_MAX_BYTES
        self.assert_refused(raw, says="grande")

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
        # O registro diz que o kit instalou o conteúdo que o projeto tem; o kit não tem esse conteúdo.
        write(self.dest, "docs/guia.md", b"do projeto\n")
        write(self.dest, RECORD, valid_record(arquivos={"docs/guia.md": lf_hash(b"do projeto\n")}))
        code, out, _ = run_cli(str(self.dest), "--aplicar", kit_root=self.kit.root)
        self.assertEqual(code, installer.EXIT_PENDING, out)
        self.assertEqual((self.dest / "docs" / "guia.md").read_bytes(), b"do projeto\n")


if __name__ == "__main__":
    unittest.main()
