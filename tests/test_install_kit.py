import contextlib
import errno
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER_PATH = REPO_ROOT / "scripts" / "install-kit.py"
VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate-kit.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


installer = load_module("install_kit_under_test", INSTALLER_PATH)
validator = load_module("validate_kit_for_installer_tests", VALIDATOR_PATH)

KIT_OWN_FILES = (
    "README.md",
    "README.en.md",
    "LICENSE",
    "NOTICE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    ".gitignore",
    ".claude-plugin/marketplace.json",
    ".claude-plugin/plugin.json",
    ".github/workflows/ci.yml",
    "adapters/README.md",
    "docs/brand/symbiote-ai.png",
    "i18n/i18n.json",
    "scripts/validate-kit.py",
    "scripts/install-kit.py",
    "scripts/install-manifest.json",
)


def run_cli(*args, kit_root=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = installer.main(list(args), kit_root=kit_root)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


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
                result[rel] = ("file", full.read_bytes(), stat.S_IMODE(full.stat().st_mode))
    return result


def copy_kit(target):
    shutil.copytree(
        REPO_ROOT,
        target,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store"),
    )
    return target


def write_files(root, rels, content=b"SEGREDO=1\n"):
    for rel in rels:
        path = Path(root, *rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def git_kit(target, forced=()):
    """Copia o kit e faz dele um checkout git; os arquivos de forced são criados e rastreados à força."""
    git = shutil.which("git")
    if git is None:
        raise unittest.SkipTest("git indisponível")
    kit = copy_kit(target)
    write_files(kit, forced)
    # Num gancho do git, estas variáveis apontariam o comando para outro repositório.
    redirect = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")
    env = {key: value for key, value in os.environ.items() if key not in redirect}
    commands = [["init", "-q"], ["add", "-A"]]
    if forced:
        commands.append(["add", "-f", "--", *forced])
    for args in commands:
        subprocess.run([git, "-C", str(kit), *args], check=True, capture_output=True, env=env)
    return kit


def statuses(plan):
    return {entry.path: entry.status for entry in plan.entries}


def filesystem_modes():
    """O sistema de arquivos com hard link e sem ele (FAT, alguns compartilhamentos de rede)."""

    def no_hard_links(*args, **kwargs):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    yield "com hard link", contextlib.nullcontext()
    yield "sem hard link", mock.patch("os.link", no_hard_links)


def try_symlink(link, target, *, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as exc:  # Windows sem permissão de criar links
        raise unittest.SkipTest(f"symlinks indisponíveis: {exc}") from exc


# Etiquetas de ponto de reanálise do Windows usadas nos testes.
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003  # junction
IO_REPARSE_TAG_SYMLINK = 0xA000000C
IO_REPARSE_TAG_DEDUP = 0x80000013  # não aponta para outro caminho


def fake_stat(mode, attributes=0, tag=None):
    values = {"st_mode": mode, "st_file_attributes": attributes}
    if tag is not None:
        values["st_reparse_tag"] = tag
    return types.SimpleNamespace(**values)


@contextlib.contextmanager
def windows_junction(path):
    """Faz o lstat ver a pasta como junction, como no Windows, onde ela não é S_ISLNK."""
    real_lstat = os.lstat
    junction = os.fspath(path)

    def lstat(target, *args, **kwargs):
        if os.fspath(target) == junction:
            return fake_stat(
                stat.S_IFDIR | 0o755,
                stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY,
                IO_REPARSE_TAG_MOUNT_POINT,
            )
        return real_lstat(target, *args, **kwargs)

    with mock.patch("os.lstat", lstat):
        yield


class PlanTests(unittest.TestCase):
    def test_plan_mode_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            code, out, _ = run_cli(str(dest))
            self.assertEqual(list(dest.iterdir()), [])
            self.assertEqual(code, installer.EXIT_OK, out)
            self.assertIn("Nada foi gravado", out)

            (dest / "docs").mkdir()
            (dest / "docs" / "e2e.md").write_bytes(b"do projeto\n")
            (dest / "AGENTS.md").write_bytes(b"# instrucoes do projeto\n")
            (dest / ".gitignore").write_bytes(b"node_modules/\n")
            before = snapshot(dest)
            run_cli(str(dest), "--adaptador", "stacks/react")
            run_cli(str(dest), "--json")
            self.assertEqual(snapshot(dest), before)

    def test_conflict_with_the_same_size_is_still_a_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            kit_bytes = (REPO_ROOT / "docs" / "e2e.md").read_bytes()
            altered = bytes([kit_bytes[0] ^ 1]) + kit_bytes[1:]
            (dest / "docs").mkdir()
            (dest / "docs" / "e2e.md").write_bytes(altered)
            plan = installer.apply_plan(installer.build_plan(REPO_ROOT, dest, []))
            self.assertEqual(statuses(plan)["docs/e2e.md"], installer.STATUS_CONFLICT)
            self.assertEqual((dest / "docs" / "e2e.md").read_bytes(), altered)

    def test_plan_classifies_new_equal_conflict_and_pending_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "docs").mkdir()
            shutil.copyfile(REPO_ROOT / "docs" / "workflow.md", dest / "docs" / "workflow.md")
            (dest / "docs" / "e2e.md").write_bytes(b"e2e do projeto\n")
            (dest / "AGENTS.md").write_bytes(b"# instrucoes do projeto\n")
            (dest / "CLAUDE.md").write_bytes(b"# claude do projeto\n")
            (dest / ".gitignore").write_bytes(b"dist/\n")

            plan = installer.build_plan(REPO_ROOT, dest, [])
            found = statuses(plan)
            self.assertEqual(found["docs/workflow.md"], installer.STATUS_SAME)
            self.assertEqual(found["docs/e2e.md"], installer.STATUS_CONFLICT)
            self.assertEqual(found["AGENTS.md"], installer.STATUS_MERGE)
            self.assertEqual(found["CLAUDE.md"], installer.STATUS_MERGE)
            self.assertEqual(found[".gitignore"], installer.STATUS_MERGE)
            self.assertEqual(found["processes/simbiose.md"], installer.STATUS_NEW)
            self.assertEqual(found["GEMINI.md"], installer.STATUS_NEW)

            code, out, _ = run_cli(str(dest))
            self.assertEqual(code, installer.EXIT_PENDING)
            for name in ("docs/workflow.md", "docs/e2e.md", "AGENTS.md", "CLAUDE.md", "processes/simbiose.md"):
                self.assertIn(name, out)
            self.assertRegex(out, r"novos \d+, iguais 1, conflitos 1, fusões pendentes 3, bloqueados 0")

    def test_plan_lists_every_install_file_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = installer.build_plan(REPO_ROOT, Path(tmp), [])
            code, out, _ = run_cli(tmp)
            self.assertEqual(code, installer.EXIT_OK)
            self.assertTrue(plan.entries)
            for entry in plan.entries:
                self.assertEqual(entry.status, installer.STATUS_NEW, entry.path)
                self.assertIn(entry.path, out)

    def test_kit_own_files_are_never_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            planned = set(statuses(installer.build_plan(REPO_ROOT, Path(tmp), [])))
            for name in KIT_OWN_FILES:
                self.assertNotIn(name, planned)
            self.assertFalse([p for p in planned if p.startswith(("tests/", "i18n/", "adapters/"))])
            self.assertIn("scripts/sync-7pace.sh", planned)
            self.assertIn(".claude/PROJECT_REFERENCE.md", planned)
            self.assertIn(".claude/integrations/timetracking/.env.example", planned)


class ApplyTests(unittest.TestCase):
    def test_apply_copies_only_new_files_and_keeps_conflicts_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            conflict = b"conte\xfado do projeto\r\nsem utf-8\x00\n"
            (dest / "docs").mkdir()
            (dest / "docs" / "e2e.md").write_bytes(conflict)
            (dest / "AGENTS.md").write_bytes(b"# do projeto\n")
            (dest / "src").mkdir()
            (dest / "src" / "app.py").write_bytes(b"print('oi')\n")
            (dest / "package.json").write_bytes(b'{"name": "projeto"}\n')

            code, out, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_PENDING, out)
            self.assertEqual((dest / "docs" / "e2e.md").read_bytes(), conflict)
            self.assertEqual((dest / "AGENTS.md").read_bytes(), b"# do projeto\n")
            self.assertEqual((dest / "src" / "app.py").read_bytes(), b"print('oi')\n")
            self.assertEqual((dest / "package.json").read_bytes(), b'{"name": "projeto"}\n')
            self.assertEqual(
                (dest / "processes" / "simbiose.md").read_bytes(),
                (REPO_ROOT / "processes" / "simbiose.md").read_bytes(),
            )
            self.assertTrue((dest / "GEMINI.md").is_file())
            if os.name == "posix":
                self.assertTrue(os.access(dest / "scripts" / "sync-7pace.sh", os.X_OK))
            self.assertIn("Copiados", out)
            self.assertIn("docs/e2e.md", out)

    def test_second_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / ".gitignore").write_bytes(b"dist/\n")
            (dest / "docs").mkdir()
            (dest / "docs" / "e2e.md").write_bytes(b"do projeto\n")
            first_code, _, _ = run_cli(str(dest), "--aplicar")
            first = snapshot(dest)
            second_code, out, _ = run_cli(str(dest), "--aplicar", "--json")
            self.assertEqual(snapshot(dest), first)
            self.assertEqual(first_code, second_code)
            data = json.loads(out)
            self.assertEqual(data["contagem"]["copiado"], 0)
            self.assertEqual(data["contagem"]["novo"], 0)
            plan_code, _, _ = run_cli(str(dest))
            self.assertEqual(plan_code, first_code)
            self.assertEqual(snapshot(dest), first)


# Roda o instalador e mata o processo, sem limpeza, logo depois de criar o
# n-ésimo arquivo, como um kill ou uma queda de energia no meio da cópia.
# Com um quarto argumento, o sistema de arquivos não aceita hard link.
KILL_SCRIPT = """\
import errno, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("instalador", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules["instalador"] = module
spec.loader.exec_module(module)
real_open = os.open
created = [0]

def no_hard_links(*args, **kwargs):
    raise OSError(errno.EOPNOTSUPP, "Operation not supported")

if len(sys.argv) > 4:
    os.link = no_hard_links

def open_then_die(path, flags, *args, **kwargs):
    descriptor = real_open(path, flags, *args, **kwargs)
    if flags & os.O_CREAT:
        created[0] += 1
        if created[0] == int(sys.argv[3]):
            os._exit(9)
    return descriptor

os.open = open_then_die
module.main([sys.argv[2], "--aplicar"])
"""


class InterruptionTests(unittest.TestCase):
    def interrupt_after(self, copies):
        real = installer._write_new_file
        done = []

        def write(*args, **kwargs):
            if len(done) == copies:
                raise KeyboardInterrupt
            real(*args, **kwargs)
            done.append(args)

        return mock.patch.object(installer, "_write_new_file", write)

    def kill_and_check(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            script = Path(tmp) / "morre.py"
            script.write_text(KILL_SCRIPT, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(script), str(INSTALLER_PATH), str(dest), *args],
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 9, result.stderr)
            copied = [p for p in dest.rglob("*") if p.is_file() and not p.name.startswith(".install-kit-")]
            self.assertTrue(copied)
            for path in copied:
                rel = path.relative_to(dest).as_posix()
                self.assertEqual(path.read_bytes(), (REPO_ROOT / rel).read_bytes(), rel)
            code, out, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_OK, out)

    def test_killed_install_never_leaves_a_partial_kit_file(self):
        self.kill_and_check("10")

    def test_killed_install_without_hard_links_never_leaves_a_partial_kit_file(self):
        # Morre logo depois de criar um arquivo, num ponto par e num ímpar da contagem,
        # para cair tanto no temporário quanto em qualquer arquivo criado com o nome definitivo.
        for kill_at in ("10", "11"):
            with self.subTest(kill_at=kill_at):
                self.kill_and_check(kill_at, "sem-hard-link")

    def test_ctrl_c_during_apply_reports_what_was_copied(self):
        for as_json in (True, False):
            with self.subTest(json=as_json), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp)
                args = [str(dest), "--aplicar"] + (["--json"] if as_json else [])
                with self.interrupt_after(4):
                    try:
                        code, out, _ = run_cli(*args)
                    except KeyboardInterrupt:
                        self.fail("o Ctrl-C escapou do instalador, sem resumo")
                self.assertEqual(code, installer.EXIT_INTERRUPTED)
                if as_json:
                    data = json.loads(out)
                    self.assertTrue(data["interrompido"])
                    self.assertEqual(data["contagem"]["copiado"], 4)
                    self.assertEqual(data["codigo_saida"], installer.EXIT_INTERRUPTED)
                else:
                    self.assertIn("Interrompido", out)
                    self.assertIn("Resumo: copiados 4,", out)
                self.assertEqual(list(dest.rglob(".install-kit-*")), [])
                code, out, _ = run_cli(str(dest), "--aplicar")
                self.assertEqual(code, installer.EXIT_OK, out)
                self.assertIn("iguais 4,", out)

    def test_ctrl_c_during_the_plan_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(installer, "_scan_kit", side_effect=KeyboardInterrupt):
                try:
                    code, out, err = run_cli(tmp, "--aplicar", "--json")
                except KeyboardInterrupt:
                    self.fail("o Ctrl-C escapou do instalador")
            self.assertEqual(code, installer.EXIT_INTERRUPTED)
            self.assertIn("nada foi gravado", json.loads(out)["erro"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_filesystem_without_hard_links_still_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)

            def no_hard_links(*args, **kwargs):
                raise PermissionError(errno.EPERM, "Operation not permitted")

            with mock.patch("os.link", no_hard_links):
                code, out, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_OK, out)
            self.assertEqual(
                (dest / "processes" / "simbiose.md").read_bytes(),
                (REPO_ROOT / "processes" / "simbiose.md").read_bytes(),
            )
            self.assertEqual(list(dest.rglob(".install-kit-*")), [])

    def test_without_hard_links_or_a_rename_that_refuses_to_overwrite_the_file_is_blocked(self):
        def no_hard_links(*args, **kwargs):
            raise OSError(errno.EOPNOTSUPP, "Operation not supported")

        # ENOTSUP: a troca de nome sem substituir não existe aqui (exFAT no macOS);
        # EINVAL: o sistema de arquivos não aceita a opção (Linux).
        for err in (errno.ENOTSUP, errno.EINVAL):
            with self.subTest(errno=errno.errorcode[err]), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp)
                unsupported = mock.Mock(side_effect=OSError(err, os.strerror(err)))
                with mock.patch("os.link", no_hard_links), mock.patch.object(
                    installer, "_rename_no_replace", unsupported
                ):
                    code, out, _ = run_cli(str(dest), "--aplicar")
                self.assertEqual(code, installer.EXIT_PENDING, out)
                self.assertIn("Resumo: copiados 0,", out)
                self.assertIn("não aceita hard link nem troca de nome que recuse sobrescrever", out)
                self.assertIn("copie este arquivo do kit à mão", out)
                self.assertEqual([p for p in dest.rglob("*") if not p.is_dir()], [])

    def test_other_rename_failures_are_reported_as_write_failures(self):
        def no_hard_links(*args, **kwargs):
            raise OSError(errno.EOPNOTSUPP, "Operation not supported")

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            failing = mock.Mock(side_effect=OSError(errno.EIO, "falha simulada"))
            with mock.patch("os.link", no_hard_links), mock.patch.object(installer, "_rename_no_replace", failing):
                code, out, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_PENDING, out)
            self.assertIn("falha ao gravar: falha simulada", out)
            self.assertEqual([p for p in dest.rglob("*") if not p.is_dir()], [])

    def test_rename_without_replace_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.tmp").write_bytes(b"do kit\n")
            try:
                installer._rename_no_replace(folder / "a.tmp", folder / "novo.md")
            except OSError as exc:
                if exc.errno == errno.ENOTSUP:
                    self.skipTest(f"troca de nome sem substituir indisponível aqui: {exc}")
                raise
            self.assertEqual((folder / "novo.md").read_bytes(), b"do kit\n")
            self.assertFalse(os.path.lexists(folder / "a.tmp"))

            (folder / "b.tmp").write_bytes(b"do kit\n")
            (folder / "existe.md").write_bytes(b"do projeto\n")
            with self.assertRaises(FileExistsError):
                installer._rename_no_replace(folder / "b.tmp", folder / "existe.md")
            self.assertEqual((folder / "existe.md").read_bytes(), b"do projeto\n")

            missing = folder / "nao-existe.md"
            try_symlink(folder / "link.md", missing)
            with self.assertRaises(FileExistsError):
                installer._rename_no_replace(folder / "b.tmp", folder / "link.md")
            self.assertTrue((folder / "link.md").is_symlink())
            self.assertFalse(missing.exists())
            self.assertEqual((folder / "b.tmp").read_bytes(), b"do kit\n")

    def test_failed_copy_leaves_no_partial_file(self):
        real = shutil.copymode
        failing = REPO_ROOT / "processes" / "simbiose.md"

        def copymode(src, dst, *args, **kwargs):
            # Com e sem hard link, a falha vem no temporário, antes de o arquivo ser publicado.
            if Path(src) == failing:
                self.assertTrue(Path(dst).name.startswith(".install-kit-"), dst)
                raise OSError(errno.EIO, "falha simulada")
            return real(src, dst, *args, **kwargs)

        for name, mode in filesystem_modes():
            with self.subTest(mode=name), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp)
                with mode, mock.patch("shutil.copymode", copymode):
                    code, out, _ = run_cli(str(dest), "--aplicar")
                self.assertEqual(code, installer.EXIT_PENDING, out)
                self.assertIn("falha simulada", out)
                self.assertFalse(os.path.lexists(dest / "processes" / "simbiose.md"))
                self.assertTrue((dest / "processes" / "integrar.md").is_file())
                self.assertEqual(list(dest.rglob(".install-kit-*")), [])


class ManifestTests(unittest.TestCase):
    def test_manifest_classifies_every_tracked_file_of_the_kit(self):
        errors = validator.validate_install_manifest(REPO_ROOT)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_each_kit_file_belongs_to_exactly_one_class(self):
        manifest = installer.load_manifest(REPO_ROOT)
        files, _ = installer.kit_files(REPO_ROOT)
        self.assertTrue(files)
        for rel in files:
            with self.subTest(rel=rel):
                self.assertEqual(len(installer.classes_of(rel, manifest)), 1)

    def test_manifest_rejects_unsafe_entries(self):
        base = {"version": 1, "install": ["a.md"], "kit_only": [], "adapters": [], "merge": []}
        bad_install = [
            "../fora.md",
            "/absoluto.md",
            ".git/config",
            "docs/**/x.md",
            "docs//x.md",
            "docs\\x.md",
            "C:/x.md",
            "package.json",
            "app/pyproject.toml",
            ".env",
            "config/.env.local",
            "adapters/stacks/react/adapter.json",
        ]
        for entry in bad_install:
            with self.subTest(entry=entry):
                data = dict(base, install=[entry])
                self.assertTrue(installer.manifest_problems(data), entry)
        self.assertTrue(installer.manifest_problems(dict(base, merge=["*.md"])))
        self.assertTrue(installer.manifest_problems(dict(base, adapters=["outros/*/**"])))
        self.assertTrue(installer.manifest_problems(dict(base, extra=[])))
        self.assertTrue(installer.manifest_problems(dict(base, version=2)))
        self.assertTrue(installer.manifest_problems(dict(base, kit_only=["a.md"])))
        self.assertEqual(installer.manifest_problems(base), [])

    def test_pattern_matching_is_by_segment(self):
        self.assertTrue(installer.match("processes/*.md", "processes/simbiose.md"))
        self.assertFalse(installer.match("processes/*.md", "x/processes/simbiose.md"))
        self.assertFalse(installer.match("processes/*.md", "processes/sub/simbiose.md"))
        self.assertTrue(installer.match("tests/**", "tests/a/b.py"))
        self.assertFalse(installer.match("tests/**", "tests"))
        self.assertTrue(installer.match("adapters/*/*/**", "adapters/stacks/react/adapter.json"))
        self.assertFalse(installer.match("adapters/*/*/**", "adapters/README.md"))


class AdapterTests(unittest.TestCase):
    def test_no_adapter_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = installer.build_plan(REPO_ROOT, Path(tmp), [])
            self.assertEqual(plan.adapters, [])
            self.assertFalse([e.path for e in plan.entries if e.path.startswith("adapters/")])
            self.assertIn("stacks/react", plan.available_adapters)

    def test_only_chosen_adapters_are_planned_and_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            code, out, _ = run_cli(
                str(dest), "--aplicar", "--adaptador", "adapters/stacks/react/", "--adaptador", "cloud/aws"
            )
            self.assertEqual(code, installer.EXIT_OK, out)
            copied = sorted(
                p.relative_to(dest / "adapters").as_posix()
                for p in (dest / "adapters").rglob("*")
                if p.is_file()
            )
            self.assertIn("stacks/react/adapter.json", copied)
            self.assertIn("cloud/aws/review-checks.md", copied)
            self.assertFalse([p for p in copied if not p.startswith(("stacks/react/", "cloud/aws/"))])
            self.assertFalse((dest / "adapters" / "README.md").exists())

    def test_unknown_or_unsafe_adapter_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            for raw in ("stacks/vue", "../stacks/react", "stacks/../cloud/aws", "react", "/stacks/react"):
                with self.subTest(raw=raw):
                    code, _, err = run_cli(tmp, "--aplicar", "--adaptador", raw)
                    self.assertEqual(code, installer.EXIT_ERROR)
                    self.assertIn("stacks/react", err)
                    self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_dotnet_adapter_skills_are_selectively_installed(self):
        dotnet_skills = ("dotnet-gen-entity", "dotnet-gen-controller", "dotnet-gen-service", "dotnet-gen-test")

        def assert_no_global_dotnet_leak(dest: Path) -> None:
            for skill in dotnet_skills:
                self.assertFalse((dest / "processes" / f"{skill}.md").exists(), skill)
                self.assertFalse((dest / ".agents" / "skills" / skill / "SKILL.md").exists(), skill)
                self.assertFalse((dest / ".claude" / "skills" / skill / "SKILL.md").exists(), skill)
                self.assertFalse((dest / ".cursor" / "rules" / f"{skill}.mdc").exists(), skill)
            self.assertNotIn("dotnet-gen-", (dest / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertNotIn(
                "dotnet-gen-", (dest / ".github" / "copilot-instructions.md").read_text(encoding="utf-8")
            )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            dest_none = tmp_path / "sem-adaptador"
            dest_none.mkdir()
            code, out, _ = run_cli(str(dest_none), "--aplicar")
            self.assertEqual(code, installer.EXIT_OK, out)
            self.assertFalse((dest_none / "adapters" / "stacks" / "dotnet").exists())
            assert_no_global_dotnet_leak(dest_none)

            dest_react = tmp_path / "apenas-react"
            dest_react.mkdir()
            code, out, _ = run_cli(str(dest_react), "--aplicar", "--adaptador", "stacks/react")
            self.assertEqual(code, installer.EXIT_OK, out)
            self.assertTrue((dest_react / "adapters" / "stacks" / "react" / "adapter.json").is_file())
            self.assertFalse((dest_react / "adapters" / "stacks" / "dotnet").exists())
            assert_no_global_dotnet_leak(dest_react)

            dest_dotnet = tmp_path / "com-dotnet"
            dest_dotnet.mkdir()
            code, out, _ = run_cli(str(dest_dotnet), "--aplicar", "--adaptador", "stacks/dotnet")
            self.assertEqual(code, installer.EXIT_OK, out)
            dotnet_dest = dest_dotnet / "adapters" / "stacks" / "dotnet"
            for rel in ("adapter.json", "conventions.md", "review-checks.md", "editor-settings.json"):
                self.assertTrue((dotnet_dest / rel).is_file(), rel)
            for skill in dotnet_skills:
                self.assertTrue((dotnet_dest / "skills" / skill / "SKILL.md").is_file(), skill)
            assert_no_global_dotnet_leak(dest_dotnet)


class KitListingTests(unittest.TestCase):
    LOCAL_FILES = (
        "adapters/cloud/cloudflare/.dev.vars",
        "adapters/cloud/cloudflare/.envrc",
        "adapters/cloud/cloudflare/credentials.json",
        "adapters/cloud/cloudflare/node_modules/pkg/index.js",
        "processes/rascunho-local.md",
        ".claude/skills/pessoal/SKILL.md",
    )

    def test_git_kit_installs_only_tracked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = git_kit(Path(tmp) / "kit")
            write_files(kit, self.LOCAL_FILES)
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            code, out, _ = run_cli(str(dest), "--aplicar", "--adaptador", "cloud/cloudflare", kit_root=kit)
            self.assertEqual(code, installer.EXIT_OK, out)
            for rel in self.LOCAL_FILES:
                self.assertNotIn(rel, out)
                self.assertFalse(os.path.lexists(dest / rel), rel)
            self.assertTrue((dest / "adapters" / "cloud" / "cloudflare" / "adapter.json").is_file())
            self.assertNotIn("Aviso", out)
            _, out, _ = run_cli(str(dest), "--json", kit_root=kit)
            self.assertEqual(json.loads(out)["lista_do_kit"], "git")

    def test_tracked_env_file_in_a_chosen_adapter_is_not_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            secrets = ("adapters/cloud/aws/.env", "adapters/cloud/aws/.env.local")
            kit = git_kit(Path(tmp) / "kit", forced=secrets)
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            plan = installer.apply_plan(installer.build_plan(kit, dest, ["cloud/aws"]))
            for rel in secrets:
                self.assertNotIn(rel, statuses(plan))
                self.assertFalse(os.path.lexists(dest / rel), rel)
            self.assertTrue((dest / "adapters" / "cloud" / "aws" / "review-checks.md").is_file())

    def test_untracked_adapter_is_not_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = git_kit(Path(tmp) / "kit")
            write_files(kit, ["adapters/stacks/local/adapter.json"], b"{}\n")
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            code, _, err = run_cli(str(dest), "--adaptador", "stacks/local", kit_root=kit)
            self.assertEqual(code, installer.EXIT_ERROR)
            self.assertIn("adaptador desconhecido", err)

    def test_kit_outside_git_uses_the_folders_with_a_warning_and_skips_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = copy_kit(Path(tmp) / "kit")
            secrets = (
                "adapters/cloud/aws/.env",
                "adapters/cloud/aws/.env.local",
                "adapters/cloud/aws/.dev.vars",
                "adapters/cloud/aws/.envrc",
                "adapters/cloud/aws/credentials.json",
                "adapters/cloud/aws/credentials-prod.json",
                "adapters/cloud/aws/chave.pem",
                "adapters/cloud/aws/node_modules/pkg/index.js",
            )
            write_files(kit, secrets)
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            code, out, _ = run_cli(str(dest), "--aplicar", "--adaptador", "cloud/aws", kit_root=kit)
            self.assertEqual(code, installer.EXIT_OK, out)
            self.assertIn("Aviso", out)
            for rel in secrets:
                self.assertNotIn(rel, out)
                self.assertFalse(os.path.lexists(dest / rel), rel)
            self.assertTrue((dest / "adapters" / "cloud" / "aws" / "review-checks.md").is_file())
            _, out, _ = run_cli(str(dest), "--json", "--adaptador", "cloud/aws", kit_root=kit)
            self.assertEqual(json.loads(out)["lista_do_kit"], "pastas")


class SafetyTests(unittest.TestCase):
    def test_refuses_missing_destination_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nao-existe"
            code, _, err = run_cli(str(missing), "--aplicar")
            self.assertEqual(code, installer.EXIT_ERROR)
            self.assertIn("não existe", err)
            self.assertFalse(missing.exists())
            arquivo = Path(tmp) / "arquivo.txt"
            arquivo.write_text("x", encoding="utf-8")
            code, _, err = run_cli(str(arquivo), "--aplicar")
            self.assertEqual(code, installer.EXIT_ERROR)
            self.assertIn("não é uma pasta", err)

    def test_refuses_the_kit_and_folders_inside_it(self):
        for target in (REPO_ROOT, REPO_ROOT / "docs", REPO_ROOT / "adapters" / "stacks"):
            with self.subTest(target=target):
                code, _, err = run_cli(str(target))
                self.assertEqual(code, installer.EXIT_ERROR)
                self.assertIn("kit", err)
        with tempfile.TemporaryDirectory() as tmp:
            kit = copy_kit(Path(tmp) / "kit")
            before = snapshot(kit)
            for target in (kit, kit / "processes", kit / "scripts"):
                code, _, _ = run_cli(str(target), "--aplicar", kit_root=kit)
                self.assertEqual(code, installer.EXIT_ERROR)
            self.assertEqual(snapshot(kit), before)

    def test_refuses_a_git_folder_as_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            git_dir = Path(tmp) / ".git"
            git_dir.mkdir()
            code, _, err = run_cli(str(git_dir), "--aplicar")
            self.assertEqual(code, installer.EXIT_ERROR)
            self.assertIn(".git", err)
            self.assertEqual(list(git_dir.iterdir()), [])

    def test_never_writes_inside_the_kit_when_it_lives_in_the_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            kit = copy_kit(dest / "docs")
            before = snapshot(kit)
            plan = installer.build_plan(kit, dest, [])
            self.assertEqual(statuses(plan)["docs/workflow.md"], installer.STATUS_BLOCKED)
            installer.apply_plan(plan)
            self.assertEqual(snapshot(kit), before)
            self.assertTrue((dest / "processes" / "simbiose.md").is_file())

    def test_symlinked_directory_in_destination_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            dest = Path(tmp)
            outside = Path(outside_tmp)
            try_symlink(dest / "docs", outside, is_dir=True)
            code, _, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_PENDING)
            self.assertEqual(list(outside.iterdir()), [])
            plan = installer.build_plan(REPO_ROOT, dest, [])
            self.assertEqual(statuses(plan)["docs/workflow.md"], installer.STATUS_BLOCKED)

    def test_windows_junction_in_destination_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp).resolve()
            junction = dest / "docs"
            junction.mkdir()
            with windows_junction(junction):
                plan = installer.build_plan(REPO_ROOT, dest, [])
                found = statuses(plan)
                for rel in ("docs/workflow.md", "docs/e2e.md"):
                    self.assertEqual(found[rel], installer.STATUS_BLOCKED, rel)
                installer.apply_plan(plan)
            self.assertEqual(list(junction.iterdir()), [])
            self.assertTrue((dest / "processes" / "simbiose.md").is_file())

    def test_reparse_points_that_point_elsewhere_count_as_links(self):
        reparse = stat.FILE_ATTRIBUTE_REPARSE_POINT
        self.assertTrue(installer._stat_is_link(fake_stat(stat.S_IFLNK | 0o777)))
        self.assertTrue(installer._stat_is_link(fake_stat(stat.S_IFDIR, reparse, IO_REPARSE_TAG_MOUNT_POINT)))
        self.assertTrue(installer._stat_is_link(fake_stat(stat.S_IFREG, reparse, IO_REPARSE_TAG_SYMLINK)))
        self.assertTrue(installer._stat_is_link(fake_stat(stat.S_IFDIR, reparse)))
        self.assertFalse(installer._stat_is_link(fake_stat(stat.S_IFREG, reparse, IO_REPARSE_TAG_DEDUP)))
        self.assertFalse(installer._stat_is_link(fake_stat(stat.S_IFDIR)))
        self.assertFalse(installer._stat_is_link(fake_stat(stat.S_IFREG, stat.FILE_ATTRIBUTE_ARCHIVE)))

    def test_symlinked_file_in_destination_is_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside_tmp:
            dest = Path(tmp)
            target = Path(outside_tmp) / "alvo.md"
            target.write_bytes(b"fora do destino\n")
            (dest / "processes").mkdir()
            try_symlink(dest / "processes" / "simbiose.md", target)
            try_symlink(dest / "AGENTS.md", target)
            code, _, _ = run_cli(str(dest), "--aplicar")
            self.assertEqual(code, installer.EXIT_PENDING)
            self.assertEqual(target.read_bytes(), b"fora do destino\n")
            found = statuses(installer.build_plan(REPO_ROOT, dest, []))
            self.assertEqual(found["processes/simbiose.md"], installer.STATUS_BLOCKED)
            self.assertEqual(found["AGENTS.md"], installer.STATUS_MERGE)

    def test_git_folder_of_the_project_is_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / ".git" / "refs").mkdir(parents=True)
            (dest / ".git" / "HEAD").write_bytes(b"ref: refs/heads/main\n")
            before = snapshot(dest / ".git")
            plan = installer.build_plan(REPO_ROOT, dest, [])
            self.assertFalse([e.path for e in plan.entries if ".git" in e.path.split("/")])
            installer.apply_plan(plan)
            self.assertEqual(snapshot(dest / ".git"), before)

    def test_env_files_are_never_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = copy_kit(Path(tmp) / "kit")
            secrets = (
                ".claude/integrations/timetracking/.env",
                ".claude/integrations/timetracking/.env.local",
                "docs/.env",
                ".env",
            )
            for rel in secrets:
                (kit / rel).write_text("TOKEN=segredo\n", encoding="utf-8")
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            plan = installer.build_plan(kit, dest, [])
            planned = set(statuses(plan))
            for rel in secrets:
                self.assertNotIn(rel, planned)
            self.assertIn(".claude/integrations/timetracking/.env.example", planned)
            installer.apply_plan(plan)
            leaked = [p for p in dest.rglob(".env*") if p.name != ".env.example"]
            self.assertEqual(leaked, [])

    def test_kit_symlinks_are_not_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = copy_kit(Path(tmp) / "kit")
            outside = Path(tmp) / "fora.md"
            outside.write_text("fora do kit\n", encoding="utf-8")
            (kit / "docs" / "e2e.md").unlink()
            try_symlink(kit / "docs" / "e2e.md", outside)
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            plan = installer.build_plan(kit, dest, [])
            self.assertEqual(statuses(plan)["docs/e2e.md"], installer.STATUS_BLOCKED)
            installer.apply_plan(plan)
            self.assertFalse(os.path.lexists(dest / "docs" / "e2e.md"))

    def test_symlinked_folder_in_the_kit_is_not_copied(self):
        for make_kit in (copy_kit, git_kit):
            with self.subTest(kit=make_kit.__name__), tempfile.TemporaryDirectory() as tmp:
                kit = make_kit(Path(tmp) / "kit")
                outside = Path(tmp) / "fora"
                shutil.copytree(kit / "templates", outside)
                shutil.rmtree(kit / "templates")
                try_symlink(kit / "templates", outside, is_dir=True)
                dest = Path(tmp) / "projeto"
                dest.mkdir()
                code, out, _ = run_cli(str(dest), "--aplicar", kit_root=kit)
                self.assertEqual(code, installer.EXIT_PENDING, out)
                self.assertIn("x templates/ (a pasta do kit é um link simbólico", out)
                self.assertFalse(os.path.lexists(dest / "templates"))

    def test_a_tracked_kit_file_missing_from_the_folder_is_blocked(self):
        # O arquivo rastreado que foi apagado do clone é mudança local do kit: sem o bloqueio, o
        # instalador seguia sem ele e não dizia nada.
        with tempfile.TemporaryDirectory() as tmp:
            kit = git_kit(Path(tmp) / "kit")
            (kit / "docs" / "e2e.md").unlink()
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            code, out, _ = run_cli(str(dest), "--aplicar", kit_root=kit)
            self.assertEqual(code, installer.EXIT_PENDING, out)
            self.assertIn("x docs/e2e.md (não foi possível ler o arquivo do kit: ", out)
            self.assertFalse(os.path.lexists(dest / "docs" / "e2e.md"))
            self.assertTrue((dest / "AGENTS.md").is_file())

    def test_package_manifest_in_a_chosen_adapter_is_not_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit = copy_kit(Path(tmp) / "kit")
            write_files(kit, ["adapters/stacks/react/package.json"], b'{"name": "do-kit"}\n')
            dest = Path(tmp) / "projeto"
            dest.mkdir()
            plan = installer.apply_plan(installer.build_plan(kit, dest, ["stacks/react"]))
            entry = {e.path: e for e in plan.entries}["adapters/stacks/react/package.json"]
            self.assertEqual(entry.status, installer.STATUS_BLOCKED)
            self.assertIn("manifesto de pacote", entry.reason)
            self.assertFalse(os.path.lexists(dest / "adapters" / "stacks" / "react" / "package.json"))
            self.assertTrue((dest / "adapters" / "stacks" / "react" / "adapter.json").is_file())

    def test_paths_inside_a_git_folder_are_refused_at_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / ".git").mkdir()
            self.assertEqual(installer._inspect(dest, "docs/.git/config", REPO_ROOT)[0], "blocked")
            with self.assertRaises(installer._Blocked):
                installer._write_new_file(REPO_ROOT / "docs" / "e2e.md", dest, ".git/hooks/pre-commit")
            self.assertEqual(list((dest / ".git").iterdir()), [])


class ChangeBetweenPlanAndApplyTests(unittest.TestCase):
    """O destino muda depois do plano e antes do --aplicar, com e sem hard link no sistema de arquivos."""

    def modes(self):
        return filesystem_modes()

    def test_file_created_after_the_plan_is_kept(self):
        for name, mode in self.modes():
            with self.subTest(mode=name), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp)
                plan = installer.build_plan(REPO_ROOT, dest, [])
                (dest / "docs").mkdir()
                (dest / "docs" / "e2e.md").write_bytes(b"criado depois do plano\n")
                with mode:
                    installer.apply_plan(plan)
                entry = {e.path: e for e in plan.entries}["docs/e2e.md"]
                self.assertEqual(entry.status, installer.STATUS_BLOCKED)
                self.assertIn("passou a existir", entry.reason)
                self.assertEqual((dest / "docs" / "e2e.md").read_bytes(), b"criado depois do plano\n")
                self.assertEqual(list(dest.rglob(".install-kit-*")), [])

    def test_link_created_at_the_target_after_the_plan_is_not_followed(self):
        for name, mode in self.modes():
            with self.subTest(mode=name), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "projeto"
                dest.mkdir()
                target = Path(tmp) / "alvo.md"
                target.write_bytes(b"fora do destino\n")
                missing = Path(tmp) / "nao-existe.md"
                plan = installer.build_plan(REPO_ROOT, dest, [])
                (dest / "docs").mkdir()
                try_symlink(dest / "docs" / "e2e.md", target)
                try_symlink(dest / "docs" / "workflow.md", missing)
                with mode:
                    installer.apply_plan(plan)
                found = statuses(plan)
                self.assertEqual(found["docs/e2e.md"], installer.STATUS_BLOCKED)
                self.assertEqual(found["docs/workflow.md"], installer.STATUS_BLOCKED)
                self.assertEqual(target.read_bytes(), b"fora do destino\n")
                self.assertFalse(missing.exists())

    def test_folder_replaced_by_a_link_after_the_plan_is_not_followed(self):
        for name, mode in self.modes():
            with self.subTest(mode=name), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "projeto"
                dest.mkdir()
                outside = Path(tmp) / "fora"
                outside.mkdir()
                plan = installer.build_plan(REPO_ROOT, dest, [])
                try_symlink(dest / "docs", outside, is_dir=True)
                with mode:
                    installer.apply_plan(plan)
                self.assertEqual(statuses(plan)["docs/workflow.md"], installer.STATUS_BLOCKED)
                self.assertEqual(list(outside.iterdir()), [])
                self.assertTrue((dest / "processes" / "simbiose.md").is_file())


@unittest.skipUnless(
    os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
    "precisa de permissões POSIX e de um usuário que não seja root",
)
class UnreadablePathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = Path(self.tmp.name) / "projeto"
        (self.dest / "docs").mkdir(parents=True)

    def lock(self, path, mode):
        path.chmod(mode)
        self.addCleanup(path.chmod, 0o755)

    def plan_json(self, *args):
        code, out, err = run_cli(str(self.dest), "--json", *args)
        self.assertNotIn("Traceback", err)
        data = json.loads(out)
        return code, {item["caminho"]: item for item in data["arquivos"]}

    def test_existing_file_in_a_folder_without_search_permission_is_blocked(self):
        (self.dest / "docs" / "workflow.md").write_bytes(b"do projeto\n")
        self.lock(self.dest / "docs", 0o600)
        code, planned = self.plan_json()
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(planned["docs/workflow.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertIn("não foi possível ler", planned["docs/workflow.md"]["motivo"])
        applied_code, applied = self.plan_json("--aplicar")
        self.assertEqual(applied_code, code)
        self.assertEqual(
            {rel: item["situacao"] for rel, item in applied.items()},
            {rel: item["situacao"] for rel, item in planned.items()},
        )
        (self.dest / "docs").chmod(0o755)
        self.assertEqual((self.dest / "docs" / "workflow.md").read_bytes(), b"do projeto\n")

    def test_folder_without_any_permission_is_blocked_without_traceback(self):
        self.lock(self.dest / "docs", 0o000)
        code, planned = self.plan_json()
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(planned["docs/aprendizados.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertEqual(planned["processes/simbiose.md"]["situacao"], installer.STATUS_NEW)

    def test_destination_that_cannot_be_read_is_a_clean_error(self):
        closed = Path(self.tmp.name) / "fechada"
        (closed / "projeto").mkdir(parents=True)
        self.lock(closed, 0o000)
        code, out, err = run_cli(str(closed / "projeto"), "--json")
        self.assertEqual(code, installer.EXIT_ERROR)
        self.assertNotIn("Traceback", err)
        self.assertIn("não foi possível ler", json.loads(out)["erro"])

    def test_unreadable_kit_file_is_blocked_in_the_plan(self):
        kit = copy_kit(Path(self.tmp.name) / "kit")
        self.lock(kit / "docs" / "e2e.md", 0o000)
        code, out, _ = run_cli(str(self.dest), "--json", kit_root=kit)
        found = {item["caminho"]: item for item in json.loads(out)["arquivos"]}
        self.assertEqual(code, installer.EXIT_PENDING)
        self.assertEqual(found["docs/e2e.md"]["situacao"], installer.STATUS_BLOCKED)
        self.assertIn("arquivo do kit", found["docs/e2e.md"]["motivo"])


class ExitCodeAndOutputTests(unittest.TestCase):
    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "vazio"
            empty.mkdir()
            self.assertEqual(run_cli(str(empty))[0], installer.EXIT_OK)

            merge_only = Path(tmp) / "com-gitignore"
            merge_only.mkdir()
            (merge_only / ".gitignore").write_bytes(b"dist/\n")
            self.assertEqual(run_cli(str(merge_only))[0], installer.EXIT_MERGE)

            conflict = Path(tmp) / "com-conflito"
            (conflict / "docs").mkdir(parents=True)
            (conflict / "docs" / "e2e.md").write_bytes(b"outro\n")
            self.assertEqual(run_cli(str(conflict))[0], installer.EXIT_PENDING)

            self.assertEqual(run_cli(str(Path(tmp) / "nao-existe"))[0], installer.EXIT_ERROR)
            self.assertEqual(run_cli(str(empty), "--forcar")[0], installer.EXIT_ERROR)
        self.assertEqual(
            (installer.EXIT_OK, installer.EXIT_PENDING, installer.EXIT_ERROR, installer.EXIT_MERGE),
            (0, 1, 2, 3),
        )

    def test_json_output_is_structured(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "AGENTS.md").write_bytes(b"# do projeto\n")
            code, out, _ = run_cli(str(dest), "--json")
            data = json.loads(out)
            self.assertEqual(data["modo"], "plano")
            self.assertEqual(data["codigo_saida"], code)
            self.assertEqual(code, installer.EXIT_MERGE)
            self.assertEqual(data["adaptadores"], [])
            counts = {}
            for item in data["arquivos"]:
                self.assertEqual(
                    set(item), {"caminho", "situacao", "copiado", "kit_traz", "motivo"}
                )
                counts[item["situacao"]] = counts.get(item["situacao"], 0) + 1
            for key in ("novo", "igual", "conflito", "fusao_pendente", "bloqueado"):
                self.assertEqual(data["contagem"][key], counts.get(key, 0), key)
            self.assertIn("README.md", data["so_no_kit"])

            code, out, _ = run_cli(str(dest / "nao-existe"), "--json")
            self.assertEqual(code, installer.EXIT_ERROR)
            data = json.loads(out)
            self.assertEqual(data["codigo_saida"], installer.EXIT_ERROR)
            self.assertIn("não existe", data["erro"])

    def test_usage_error_with_json_still_answers_in_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            for args in (["--json", "--forcar", tmp], ["--json"], [tmp, "--js", "--forcar"]):
                with self.subTest(args=args):
                    code, out, err = run_cli(*args)
                    self.assertEqual(code, installer.EXIT_ERROR)
                    data = json.loads(out)
                    self.assertEqual(data["codigo_saida"], installer.EXIT_ERROR)
                    self.assertTrue(data["erro"])
                    self.assertIn("usage", err)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_conflict_reason_carries_the_guidance(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "docs").mkdir()
            (dest / "docs" / "e2e.md").write_bytes(b"do projeto\n")
            code, out, _ = run_cli(str(dest), "--json")
            reason = {item["caminho"]: item["motivo"] for item in json.loads(out)["arquivos"]}["docs/e2e.md"]
            self.assertIn("compare com o arquivo do kit", reason)
            self.assertIn("integrar", reason)
            _, text, _ = run_cli(str(dest))
            self.assertIn("Compare cada um com o arquivo do kit", text)

    def test_help_explains_limits(self):
        code, out, _ = run_cli("--help")
        self.assertEqual(code, 0)
        self.assertIn("não atualiza um kit já instalado", out)
        self.assertIn("--aplicar", out)
        self.assertNotIn("--forcar", out)
        self.assertNotIn("--ferramenta", out)
        self.assertIn("pode haver arquivos novos a copiar", out)


class DocsTests(unittest.TestCase):
    def section(self, path, heading):
        text = (REPO_ROOT / path).read_text(encoding="utf-8")
        match = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{2,3}} )", text, re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(match, f"{path}: seção '{heading}' não encontrada")
        return match.group(1)

    def test_readmes_point_to_the_installer_plan_first(self):
        pt = self.section("README.md", "### Aplicar o kit a um projeto")
        en = self.section("README.en.md", "### Apply the kit to a project")
        for text in (pt, en):
            self.assertIn("scripts/install-kit.py", text)
            self.assertIn("--aplicar", text)
        self.assertNotIn("copie o conteúdo do kit", pt)
        self.assertNotIn("copy the kit contents", en)

    def test_docs_say_where_to_run_the_installer_and_who_merges(self):
        pt = self.section("README.md", "### Aplicar o kit a um projeto")
        en = self.section("README.en.md", "### Apply the kit to a project")
        self.assertIn("Na pasta do kit, rode:", pt)
        self.assertIn("From the kit folder, run:", en)
        self.assertIn("pelo procedimento `integrar`", pt)
        self.assertIn("through the `integrar` procedure", en)
        installer_docs = (REPO_ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
        usage = installer_docs.split("## Instalador do kit", 1)[1].split("### O que o plano mostra", 1)[0]
        self.assertIn("na pasta do kit", usage)
        self.assertIn("python3 <kit>/scripts/install-kit.py <projeto>", usage)

    def test_processes_use_the_installer_plan(self):
        step3 = self.section("processes/simbiose.md", "## Passo 3 — Instalar o kit no projeto novo")
        self.assertIn("install-kit.py", step3)
        self.assertIn("--aplicar", step3)
        integrar = (REPO_ROOT / "processes" / "integrar.md").read_text(encoding="utf-8")
        self.assertIn("install-kit.py", integrar)
        self.assertIn(".claude/PROJECT_REFERENCE.md", self.section("processes/integrar.md", "### 2.6 Ferramentas de IA em uso"))

    def test_guide_runs_the_kit_checks_in_the_kit_repository(self):
        # O guia vai para o projeto, mas o validador e os testes ficam só no kit.
        for path, where in (
            ("GUIA-DE-EXPANSAO.md", "No repositório do kit"),
            ("i18n/en/expansion-guide.md", "In the kit repository"),
        ):
            lines = [
                line
                for line in (REPO_ROOT / path).read_text(encoding="utf-8").splitlines()
                if "scripts/validate-kit.py" in line or "unittest discover" in line
            ]
            self.assertTrue(lines, path)
            for line in lines:
                self.assertIn(where, line, f"{path}: {line}")

    def test_integrar_has_a_step_that_resolves_the_installer_plan(self):
        plan = self.section("processes/integrar.md", "## Passo 3 — Apresentar o PLANO de adaptação")
        item9 = next(line for line in plan.splitlines() if line.startswith("9. "))
        self.assertIn("entram no item 3, com a proposta de fusão de cada arquivo", item9)
        apply = self.section("processes/integrar.md", "## Passo 4 — Aplicar (após aprovação)")
        first = next(line for line in apply.splitlines() if line.startswith("1. "))
        self.assertIn("Resolver os conflitos e as fusões pendentes do plano do instalador", first)
        self.assertIn("no item 1", apply.split("\n1. ", 1)[0])
        numbers = [int(line.split(".", 1)[0]) for line in apply.splitlines() if re.match(r"\d+\. ", line)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))


if __name__ == "__main__":
    unittest.main()
