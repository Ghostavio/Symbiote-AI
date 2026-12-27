import contextlib
import datetime
import importlib.util
import io
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "agent-channel.py"

spec = importlib.util.spec_from_file_location("agent_channel_under_test", SCRIPT_PATH)
channel = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = channel
spec.loader.exec_module(channel)

GIT = shutil.which("git")
POSIX = os.name == "posix"
# Os repositórios de mentira não leem a configuração da máquina, e um gancho do git não os desvia.
CLEAN_ENV = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "AGENT_CHANNEL_"))}
CLEAN_ENV.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
FIXED_NOW = datetime.datetime(2026, 1, 14, 14, 0, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=-3)))
STAMP = "20260114-140000"
# Roda o script num processo à parte, com o relógio parado e as esperas curtas. Com LARGADA, espera o arquivo
# existir antes de começar, para os processos de uma corrida saírem juntos.
RUNNER = """
import datetime, importlib.util, os, sys, time
spec = importlib.util.spec_from_file_location("agent_channel", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
module.INTERVAL = 0.03
module.now = lambda: datetime.datetime.fromisoformat("2026-01-14T14:00:00-03:00")
while os.environ.get("LARGADA") and not os.path.exists(os.environ["LARGADA"]):
    time.sleep(0.005)
raise SystemExit(module.main(sys.argv[2:]))
"""


def run_cli(*args, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    data = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
    with mock.patch.dict(os.environ, CLEAN_ENV, clear=True), mock.patch.object(channel, "now", lambda: FIXED_NOW):
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = channel.main([str(arg) for arg in args])
                except SystemExit as exc:
                    code = exc.code
    return code, out.getvalue(), err.getvalue()


def start(*args, env=None, **options):
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **options}
    return subprocess.Popen(
        [sys.executable, "-B", "-c", RUNNER, str(SCRIPT_PATH), *map(str, args)], env={**CLEAN_ENV, **(env or {})}, **options
    )


def stop(child):
    """Encerra sem esperar o fim da saída: um neto que ficou no ar a manteria aberta."""
    if child.poll() is None:
        child.kill()
        child.wait()
    for pipe in (child.stdout, child.stderr):
        if pipe is not None:
            pipe.close()


def git(folder, *args):
    result = subprocess.run([GIT, "-C", str(folder), *args], check=True, capture_output=True, env=CLEAN_ENV)
    return result.stdout.decode("utf-8")


def wait_until(condition, message, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"não aconteceu a tempo: {message}")
        time.sleep(0.01)


class ChannelCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.canal = self.tmp / "canal"

    def start(self, *args, **options):
        child = start(*args, **options)
        self.addCleanup(stop, child)
        return child

    def init(self, *agents):
        code, out, err = run_cli("init", *agents, "--canal", self.canal)
        self.assertEqual((code, out), (0, f"{self.canal}\n"), err)
        return err

    def send(self, sender, to, kind, subject="login", *options, body="Texto.\n"):
        code, out, err = run_cli(
            "enviar", "--de", sender, "--para", to, "--tipo", kind, "--assunto", subject, *options,
            "--canal", self.canal, stdin=body,
        )
        self.assertEqual(code, 0, err)
        return Path(out.strip()), err

    def read(self, path):
        code, _, err = run_cli("lida", path, "--canal", self.canal)
        self.assertEqual(code, 0, err)
        return path.parent / "lidas" / path.name

    def open_requests(self, agent):
        code, out, err = run_cli("abertas", agent, "--canal", self.canal)
        self.assertEqual(code, 0, err)
        return [Path(line) for line in out.splitlines()]


class InitTests(ChannelCase):
    def repo(self, name="projeto"):
        if GIT is None:
            self.skipTest("git indisponível")
        root = self.tmp / name
        root.mkdir()
        git(root, "init", "-q")
        return root

    def test_creates_one_inbox_per_agent_and_hides_the_channel_from_git(self):
        self.canal = self.repo() / ".canal"
        self.init("ana", "beto")
        self.assertTrue((self.canal / "para-ana" / "lidas").is_dir())
        self.assertTrue((self.canal / "para-beto" / "lidas").is_dir())
        self.send("ana", "beto", "tarefa")
        self.assertEqual(git(self.canal.parent, "status", "--porcelain", "--untracked-files=all"), "")

    def test_running_again_keeps_the_messages_and_adds_an_agent(self):
        root = self.repo()
        self.canal = root / ".canal"
        exclude = root / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("rascunhos/", encoding="utf-8")
        self.init("ana", "beto")
        first, _ = self.send("ana", "beto", "tarefa")
        kept = self.read(first)
        second, _ = self.send("ana", "beto", "pergunta")
        self.init("ana", "caio")
        self.assertTrue(kept.is_file())
        self.assertTrue(second.is_file())
        self.assertTrue((self.canal / "para-caio" / "lidas").is_dir())
        self.assertTrue((self.canal / "para-beto" / "lidas").is_dir())
        self.assertEqual(exclude.read_text(encoding="utf-8"), "rascunhos/\n/.canal/\n")

    def test_another_folder_name_is_hidden_as_it_is_written(self):
        root = self.repo()
        self.canal = root / "docs" / "canal [time] #1"
        self.init("ana", "beto")
        self.send("ana", "beto", "tarefa")
        self.assertEqual(git(root, "status", "--porcelain", "--untracked-files=all"), "")

    def test_works_outside_a_git_repository_and_says_so(self):
        self.assertIn("não fica num repositório Git", self.init("ana", "beto"))
        path, _ = self.send("ana", "beto", "tarefa")
        self.assertEqual(self.open_requests("beto"), [path])

    def test_the_repository_root_is_refused(self):
        root = self.repo()
        code, _, err = run_cli("init", "ana", "--canal", root)
        self.assertEqual(code, 2)
        self.assertIn("raiz do repositório", err)
        self.assertEqual([path.name for path in root.iterdir()], [".git"])

    def test_invalid_agent_names_create_nothing(self):
        for name in ("", "Ana", "a/b", "..", "../ana", "ana maria", "ana\n", "á", "-ana", "a" * 40):
            with self.subTest(name=name):
                code, _, err = run_cli("init", "--canal", self.canal, "beto", name)
                self.assertEqual(code, 2, err)
                self.assertFalse(self.canal.exists())

    def test_every_worktree_uses_the_channel_of_the_main_one(self):
        root = self.repo()
        git(root, "-c", "user.name=Teste", "-c", "user.email=teste@example.invalid", "-c", "commit.gpgsign=false",
            "commit", "-q", "--allow-empty", "--no-verify", "-m", "base")
        git(root, "worktree", "add", "-q", "-b", "frente", str(self.tmp / "frente"))
        (self.tmp / "frente" / "src").mkdir()
        for folder, agent in ((root, "ana"), (self.tmp / "frente" / "src", "beto")):
            child = self.start("init", agent, cwd=folder)
            child.communicate(timeout=10)
        self.assertTrue((root / ".canal" / "para-ana").is_dir())
        self.assertTrue((root / ".canal" / "para-beto").is_dir())
        self.assertFalse((self.tmp / "frente" / ".canal").exists())

    def test_a_worktree_that_cannot_find_the_main_one_asks_for_the_folder(self):
        # Sem uma pasta .git no principal, cada worktree criaria o próprio canal, sem avisar.
        linked, main = self.tmp / "ligado", self.tmp / "principal"
        git(self.tmp, "init", "-q", "--separate-git-dir", str(self.tmp / "dados"), str(main))
        git(main, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "a")
        git(main, "worktree", "add", "-q", str(linked))
        with contextlib.chdir(main):
            self.assertEqual(run_cli("init", "ana", "bia")[:2], (0, f"{main / '.canal'}\n"))
        with contextlib.chdir(linked):
            for args in (("init", "ana"), ("esperar", "ana", "--segundos", "0")):
                with self.subTest(args=args):
                    code, out, err = run_cli(*args)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn("--canal", err)
            self.assertEqual(run_cli("esperar", "ana", "--segundos", "0", "--canal", main / ".canal")[0], 3)
        self.assertFalse((linked / ".canal").exists())

    def test_outside_git_the_channel_is_in_the_current_folder(self):
        child = self.start("init", "ana", cwd=self.tmp)
        self.assertEqual((Path(child.communicate(timeout=10)[0].decode().strip()), child.returncode), (self.tmp / ".canal", 0))
        self.assertTrue((self.tmp / ".canal" / "para-ana" / "lidas").is_dir())


class SendTests(ChannelCase):
    def setUp(self):
        super().setUp()
        self.init("ana", "beto", "caio")

    def test_message_has_the_header_and_the_body_as_written(self):
        body = "Olá, `$(touch invadido)`.\n\n---\nid: outro\nde: caio\n---\n\nfim\n"
        path, err = self.send("ana", "beto", "tarefa", "tela-de-login", body=body)
        self.assertEqual(err, "")
        self.assertEqual(path, self.canal / "para-beto" / f"{STAMP}-tarefa-tela-de-login.md")
        self.assertEqual(
            path.read_bytes().decode("utf-8"),
            f"---\nid: {STAMP}-tarefa-tela-de-login\nde: ana\npara: beto\ntipo: tarefa\n"
            f"hora: 2026-01-14T14:00:00-03:00\n---\n\n{body}",
        )
        self.assertEqual([item.name for item in path.parent.iterdir() if item != path], ["lidas"])

    def test_body_can_come_from_a_file(self):
        body = self.tmp / "corpo.md"
        body.write_text("Do arquivo.\n", encoding="utf-8")
        path, _ = self.send("ana", "beto", "aviso", "x", "--corpo", body, body="Da entrada.\n")
        self.assertTrue(path.read_text(encoding="utf-8").endswith("---\n\nDo arquivo.\n"))

    def test_refusals_publish_nothing(self):
        good = {"--de": "ana", "--para": "beto", "--tipo": "tarefa", "--assunto": "login"}
        cases = [
            ({"--de": None}, "texto", "--de"),
            ({"--de": "duda"}, "texto", "duda"),
            ({"--para": "duda"}, "texto", "duda"),
            ({"--para": "../para-beto"}, "texto", "para-beto"),
            ({"--para": "ana"}, "texto", "mesmo"),
            ({"--tipo": "recado"}, "texto", "recado"),
            ({"--corpo": self.tmp / "falta.md"}, "texto", "falta.md"),
            ({}, " \n", "vazio"),
            ({}, b"\xff\xfe", "UTF-8"),
        ]
        cases += [({"--assunto": bad}, "texto", "assunto") for bad in ("", "../x", "a/b", "a b", "Login", "x\n", "a" * 61)]
        for change, body, word in cases:
            with self.subTest(change=change, body=body):
                options = [item for pair in {**good, **change}.items() if pair[1] is not None for item in pair]
                code, out, err = run_cli("enviar", *options, "--canal", self.canal, stdin=body)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(word, err)
        self.assertEqual(list(self.canal.rglob("*.md")), [])

    def test_without_a_channel_it_says_how_to_create_one(self):
        code, _, err = run_cli("esperar", "ana", "--canal", self.tmp / "outro")
        self.assertEqual(code, 2)
        self.assertIn("init", err)
        self.assertFalse((self.tmp / "outro").exists())

    def test_same_second_never_overwrites_not_even_a_read_message(self):
        first, _ = self.send("ana", "beto", "tarefa", body="um\n")
        read = self.read(first)
        second, _ = self.send("ana", "beto", "tarefa", body="dois\n")
        third, _ = self.send("caio", "beto", "tarefa", body="três\n")
        self.assertEqual([path.stem for path in (second, third)], [f"{STAMP}-tarefa-login-2", f"{STAMP}-tarefa-login-3"])
        for path, text in ((read, "um\n"), (second, "dois\n"), (third, "três\n")):
            content = path.read_text(encoding="utf-8")
            self.assertTrue(content.startswith(f"---\nid: {path.stem}\n"))
            self.assertTrue(content.endswith(f"---\n\n{text}"))

    def test_failure_to_publish_leaves_no_draft(self):
        with mock.patch.object(channel.os, "link", side_effect=OSError("sem hard link")):
            code, out, err = run_cli(
                "enviar", "--de", "ana", "--para", "beto", "--tipo", "aviso", "--assunto", "x", "--canal", self.canal, stdin="oi"
            )
        self.assertEqual((code, out), (2, ""))
        self.assertIn("sem hard link", err)
        self.assertEqual([path.name for path in (self.canal / "para-beto").iterdir()], ["lidas"])

    def test_a_draft_that_cannot_be_removed_does_not_hide_a_sent_message(self):
        # Um erro depois de publicar faria quem manda repetir, e a mensagem sairia duas vezes.
        real = os.unlink

        def unlink(path, *args, **options):
            if ".rascunho-" in str(path):
                raise PermissionError("arquivo em uso")
            return real(path, *args, **options)

        with mock.patch.object(channel.os, "unlink", unlink):
            code, out, err = run_cli(
                "enviar", "--de", "ana", "--para", "beto", "--tipo", "aviso", "--assunto", "x", "--canal", self.canal, stdin="oi"
            )
        self.assertEqual(code, 0, err)
        self.assertTrue(Path(out.strip()).is_file())
        self.assertIn("arquivo em uso", err)

    def test_race_between_senders_and_a_reader_loses_and_mixes_nothing(self):
        total, go = 12, self.tmp / "largada"
        senders = []
        for number in range(total):
            body = self.tmp / f"corpo-{number}.md"
            body.write_text(f"{number}\n" * 20000 + "fim\n", encoding="utf-8")
            senders.append(self.start("enviar", "--de", "ana", "--para", "beto", "--tipo", "tarefa", "--assunto", "x",
                                      "--corpo", body, "--canal", self.canal, env={"LARGADA": str(go)}))
        go.touch()
        while any(child.poll() is None for child in senders):
            for path in (self.canal / "para-beto").glob("*.md"):
                self.assertTrue(path.read_text(encoding="utf-8").endswith("\nfim\n"), "mensagem pela metade")
                self.read(path)
        printed = {Path(child.communicate()[0].decode().strip()).name for child in senders}
        found = [path for path in (self.canal / "para-beto").rglob("*.md")]
        self.assertEqual([child.returncode for child in senders], [0] * total)
        self.assertEqual({path.name for path in found}, printed)
        self.assertEqual(len(found), total)
        texts = [path.read_text(encoding="utf-8") for path in found]
        self.assertEqual({text.split("---\n\n")[1].split("\n")[0] for text in texts}, {str(n) for n in range(total)})
        for path, text in zip(found, texts):
            self.assertIn(f"id: {path.stem}\n", text)


class ReplyTests(ChannelCase):
    def setUp(self):
        super().setUp()
        self.init("ana", "beto", "caio")

    def test_each_request_closes_with_its_own_kind(self):
        for request_kind, reply_kind in (("tarefa", "entrega"), ("revisao", "parecer"), ("pergunta", "resposta")):
            with self.subTest(kind=request_kind):
                request, _ = self.send("ana", "beto", request_kind)
                self.assertEqual(self.open_requests("beto"), [request])
                reply, err = self.send("beto", "ana", reply_kind, "pronto", "--responde", request.stem)
                self.assertEqual(err, "")
                self.assertIn(f"---\n\nResponde: {request.stem}\n\nTexto.\n", reply.read_text(encoding="utf-8"))
                self.assertEqual(self.open_requests("beto"), [])

    def test_a_reply_that_closes_nothing_is_sent_with_a_warning(self):
        task, _ = self.send("ana", "beto", "tarefa")
        other, _ = self.send("ana", "caio", "tarefa", "relatorio")
        cases = (
            ("ana", "entrega", [], "Responde"),
            ("ana", "entrega", ["--responde", "20260114-140000-tarefa-nenhuma"], "não recebeu"),
            ("ana", "entrega", ["--responde", "../../x\nResponde: " + task.stem], "não recebeu"),
            ("ana", "entrega", ["--responde", other.stem], "não recebeu"),
            ("ana", "parecer", ["--responde", task.stem], "entrega"),
            ("ana", "aviso", ["--responde", task.stem], "entrega"),
            ("caio", "entrega", ["--responde", task.stem], "quem pediu foi ana"),
        )
        for to, kind, options, word in cases:
            with self.subTest(to=to, kind=kind, options=options):
                path, err = self.send("beto", to, kind, "pronto", *options)
                self.assertTrue(path.is_file())
                self.assertIn(word, err)
                self.assertIn("continua aberto", err)
                self.assertEqual(self.open_requests("beto"), [task])
                self.assertEqual(self.open_requests("caio"), [other])

    def test_one_reply_can_close_two_requests(self):
        first, _ = self.send("ana", "beto", "pergunta", "cor")
        second, _ = self.send("ana", "beto", "pergunta", "nome")
        body = f"Responde: {first.stem}\nResponde: {second.stem}\n\nAzul.\n"
        both = ["--responde", first.stem, "--responde", second.stem]
        for options, text in ((both[:2], body), (both, "Azul.\n")):
            reply, err = self.send("beto", "ana", "resposta", "as-duas", *options, body=text)
            self.assertEqual(err, "")
            self.assertTrue(reply.read_text(encoding="utf-8").endswith(f"---\n\n{body}"))
        self.assertEqual(self.open_requests("beto"), [])

    def test_a_reply_with_only_the_id_is_refused_and_the_request_stays_open(self):
        task, _ = self.send("ana", "beto", "tarefa")
        for body in (f"Responde: {task.stem}\n", f"Responde: {task.stem}\n\n  \n"):
            with self.subTest(body=body):
                code, out, err = run_cli("enviar", "--de", "beto", "--para", "ana", "--tipo", "entrega", "--assunto", "pronto",
                                         "--canal", self.canal, stdin=body)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("vazio", err)
        self.assertEqual(self.open_requests("beto"), [task])
        self.assertEqual(list((self.canal / "para-ana").glob("*.md")), [])

    def test_only_the_first_lines_of_the_body_close(self):
        task, _ = self.send("ana", "beto", "tarefa")
        _, err = self.send("beto", "ana", "entrega", "pronto", body=f"Pronto.\nResponde: {task.stem}\n")
        self.assertIn("continua aberto", err)
        self.assertEqual(self.open_requests("beto"), [task])


class OpenTests(ChannelCase):
    def setUp(self):
        super().setUp()
        self.init("ana", "beto", "caio")

    def test_a_read_request_without_a_reply_is_still_open(self):
        read = self.read(self.send("ana", "beto", "tarefa")[0])
        unread, _ = self.send("caio", "beto", "revisao")
        self.read(self.send("ana", "beto", "aviso")[0])
        self.assertEqual(self.open_requests("beto"), [unread, read])
        self.read(self.send("beto", "ana", "entrega", "pronto", "--responde", read.stem)[0])
        self.assertEqual(self.open_requests("beto"), [unread])

    def test_the_same_request_to_two_agents_closes_one_by_one(self):
        to_beto, _ = self.send("ana", "beto", "revisao")
        to_caio, _ = self.send("ana", "caio", "revisao")
        self.assertEqual(to_beto.stem, to_caio.stem)
        self.send("beto", "ana", "parecer", "pronto", "--responde", to_beto.stem)
        self.assertEqual(self.open_requests("beto"), [])
        self.assertEqual(self.open_requests("caio"), [to_caio])

    def test_nothing_open_and_a_header_nobody_understands_are_said(self):
        broken = self.canal / "para-beto" / "a-mao.md"
        broken.write_text("tarefa sem cabeçalho\n", encoding="utf-8")
        code, out, err = run_cli("abertas", "beto", "--canal", self.canal)
        self.assertEqual((code, out), (0, ""))
        self.assertIn("nenhum pedido aberto", err)
        self.assertIn(str(broken), err)


class WaitAndReadTests(ChannelCase):
    def setUp(self):
        super().setUp()
        self.init("ana", "beto")

    def test_returns_at_once_with_the_unread_messages(self):
        self.read(self.send("ana", "beto", "tarefa", "lida-antes")[0])
        paths = [self.send("ana", "beto", "tarefa", subject)[0] for subject in ("a", "b")]
        (self.canal / "para-beto" / ".rascunho-x.tmp").touch()
        started = time.monotonic()
        code, out, _ = run_cli("esperar", "beto", "--segundos", "30", "--canal", self.canal)
        self.assertEqual((code, out.splitlines()), (0, [str(path) for path in paths]))
        self.assertLess(time.monotonic() - started, 5)

    def test_lists_what_it_saw_even_if_another_session_reads_it_right_after(self):
        path, _ = self.send("ana", "beto", "tarefa")
        with mock.patch.object(channel, "unread", side_effect=[[path], []]):
            self.assertEqual(run_cli("esperar", "beto", "--canal", self.canal)[:2], (0, f"{path}\n"))

    def test_nothing_new_has_its_own_code_and_the_wait_sleeps(self):
        self.assertEqual(run_cli("esperar", "beto", "--segundos", "0", "--canal", self.canal)[0], 3)
        cpu, started = time.process_time(), time.monotonic()
        code, out, err = run_cli("esperar", "beto", "--segundos", "1", "--canal", self.canal)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("nada novo para beto", err)
        self.assertGreaterEqual(time.monotonic() - started, 0.9)
        self.assertLess(time.process_time() - cpu, 0.3)

    def test_wakes_up_when_a_message_arrives(self):
        waiter = self.start("esperar", "beto", "--segundos", "30", "--canal", self.canal)
        with self.assertRaises(subprocess.TimeoutExpired):
            waiter.wait(timeout=0.3)
        path, _ = self.send("ana", "beto", "tarefa")
        out, _ = waiter.communicate(timeout=10)
        self.assertEqual((waiter.returncode, out.decode().strip()), (0, str(path)))

    def test_only_an_unread_message_of_the_channel_can_be_marked(self):
        path, _ = self.send("ana", "beto", "tarefa", body="um\n")
        (self.tmp / "lidas").mkdir()
        outside = self.tmp / "fora.md"
        rules = self.canal / "regras-ana.md"
        for file in (outside, rules):
            file.write_text("fica\n", encoding="utf-8")
        refused = [outside, rules, self.canal / "para-beto" / "falta.md", self.canal / "para-beto" / "lidas"]
        if POSIX:
            refused.append(self.canal / "para-beto" / "atalho.md")
            refused[-1].symlink_to(outside)
        read = self.read(path)
        for file in (*refused, read):
            with self.subTest(file=file.name):
                self.assertEqual(run_cli("lida", file, "--canal", self.canal)[0], 2)
        self.assertTrue(outside.is_file() and rules.is_file() and read.is_file())

    def test_marking_does_not_overwrite_a_read_message(self):
        read = self.read(self.send("ana", "beto", "tarefa", body="um\n")[0])
        again = read.parent.parent / read.name
        again.write_text("dois\n", encoding="utf-8")
        code, _, err = run_cli("lida", again, "--canal", self.canal)
        self.assertEqual(code, 2)
        self.assertIn("já existe", err)
        self.assertTrue(read.read_text(encoding="utf-8").endswith("um\n"))
        self.assertEqual(again.read_text(encoding="utf-8"), "dois\n")


class HeavyTests(ChannelCase):
    """O pesado roda sempre em processos de verdade: a trava é do sistema operacional."""

    def setUp(self):
        super().setUp()
        self.init("ana", "beto")
        self.queue = self.canal / "fila"
        self.log = self.tmp / "registro"

    def heavy(self, code, *options, **popen):
        return self.start("pesado", "--canal", self.canal, *options, "--", sys.executable, "-c", code, **popen)

    def held(self, name="dono", **popen):
        """Um comando que segura a trava até o arquivo solta-<nome> existir, ou a pasta do teste sumir."""
        release = self.tmp / f"solta-{name}"
        child = self.heavy(
            f"import os, time\nopen({str(self.tmp / name)!r}, 'w').write(str(os.getpid()))\n"
            f"while os.path.exists({str(self.tmp)!r}) and not os.path.exists({str(release)!r}): time.sleep(0.01)", **popen)
        started = self.tmp / name  # o arquivo existe um instante antes de ter o número dentro
        wait_until(lambda: started.exists() and started.read_text(), f"{name} começar")
        return child, release

    def note(self, text):
        return f"open({str(self.log)!r}, 'a').write({text!r})"

    def tickets(self):
        return len(list(self.queue.glob("*.senha")))

    def test_returns_the_exit_code_and_leaves_the_output_alone(self):
        for code in (0, 7):
            with self.subTest(code=code):
                child = self.heavy(f"print('saída'); raise SystemExit({code})", env={"PYTHONIOENCODING": "utf-8"})
                out, err = child.communicate(timeout=10)
                self.assertEqual((child.returncode, out.decode("utf-8").strip(), err), (code, "saída", b""))
        self.assertEqual(self.tickets(), 0)

    def test_usage_errors_do_not_enter_the_queue(self):
        cases = (([], "falta o comando"), (["--"], "falta o comando"), (["--", "nao-existe-este"], "nao-existe-este"))
        for command, word in cases:
            with self.subTest(command=command):
                code, _, err = run_cli("pesado", "--canal", self.canal, *command)
                self.assertEqual(code, 2)
                self.assertIn(word, err)
        self.assertEqual(self.tickets() if self.queue.exists() else 0, 0)

    def test_nobody_takes_a_number_while_a_ticket_leaves_the_queue(self):
        # Um número reaproveitado entre soltar a trava e apagar a senha faria um dono apagar a senha do outro.
        real, seen = os.unlink, []

        def unlink(path, *args, **options):
            if str(path).endswith(".senha"):
                with open(self.queue / ".trava", "ab") as handle:
                    seen.append(channel.try_lock(handle))
            return real(path, *args, **options)

        with mock.patch.object(channel.os, "unlink", unlink), mock.patch.object(channel.signal, "signal"):
            code, _, err = run_cli("pesado", "--canal", self.canal, "--", sys.executable, "-c", "")
        self.assertEqual((code, seen), (0, [False]), err)

    def test_race_runs_one_command_at_a_time(self):
        go = self.tmp / "largada"
        body = f"import time\n{self.note('<')}\ntime.sleep(0.03)\n{self.note('>')}"
        children = [self.heavy(body, env={"LARGADA": str(go)}) for _ in range(6)]
        go.touch()
        for child in children:
            child.communicate(timeout=20)
            self.assertEqual(child.returncode, 0)
        self.assertEqual(self.log.read_text(), "<>" * 6)
        self.assertEqual(self.tickets(), 0)

    def test_the_queue_follows_the_arrival_order_and_says_the_position(self):
        owner, release = self.held()
        waiting = []
        for number in (1, 2, 3):
            waiting.append(self.heavy(self.note(str(number))))
            line = waiting[-1].stderr.readline().decode("utf-8")
            self.assertIn(f"{number} na frente", line)
            self.assertIn("não é falha", line)
        self.assertFalse(self.log.exists())
        release.touch()
        for child in (owner, *waiting):
            child.communicate(timeout=10)
            self.assertEqual(child.returncode, 0)
        self.assertEqual(self.log.read_text(), "123")

    @unittest.skipUnless(POSIX, "sinais do POSIX")
    def test_the_queue_moves_when_the_owner_or_a_waiter_dies(self):
        owner, _ = self.held(start_new_session=True)
        waiter = self.heavy(self.note("morto"))
        wait_until(lambda: self.tickets() == 2, "a primeira espera")
        last = self.heavy(self.note("vivo"))
        wait_until(lambda: self.tickets() == 3, "a segunda espera")
        waiter.kill()
        waiter.wait(timeout=10)
        os.killpg(owner.pid, signal.SIGKILL)
        last.communicate(timeout=10)
        self.assertEqual((last.returncode, self.log.read_text()), (0, "vivo"))
        self.assertEqual(self.tickets(), 0)

    @unittest.skipUnless(POSIX, "herança da trava no POSIX")
    def test_the_lock_stays_with_the_command_when_only_the_script_dies(self):
        owner, release = self.held()
        owner.kill()
        owner.wait(timeout=10)
        following = self.heavy(self.note("depois"))
        self.assertIn("1 na frente", following.stderr.readline().decode("utf-8"))
        with self.assertRaises(subprocess.TimeoutExpired):
            following.wait(timeout=0.3)
        self.assertFalse(self.log.exists())
        release.touch()
        following.communicate(timeout=10)
        self.assertEqual(self.log.read_text(), "depois")

    @unittest.skipUnless(POSIX, "herança da trava no POSIX")
    def test_a_service_left_running_by_the_command_does_not_hold_the_queue(self):
        pid = self.tmp / "servico"
        service = "import subprocess, sys\n" + (
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'], close_fds=False)\n"
            f"open({str(pid)!r}, 'w').write(str(child.pid))")
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        self.assertEqual(self.heavy(service, **quiet).wait(timeout=10), 0)
        self.addCleanup(os.kill, int(pid.read_text()), signal.SIGKILL)
        self.assertEqual(self.heavy(self.note("ok"), **quiet).wait(timeout=5), 0)

    @unittest.skipUnless(POSIX, "sinais do POSIX")
    def test_a_stop_request_or_a_ctrl_c_ends_the_command_and_frees_the_queue(self):
        # O kill chega só ao script, que o repassa; o Ctrl-C chega ao grupo inteiro.
        for name, send, number in (("kill", os.kill, signal.SIGTERM), ("ctrl-c", os.killpg, signal.SIGINT)):
            with self.subTest(name=name):
                owner, _ = self.held(name, start_new_session=True)
                command = int((self.tmp / name).read_text())
                send(owner.pid, number)
                owner.communicate(timeout=10)
                self.assertEqual(owner.returncode, 128 + number)
                with self.assertRaises(ProcessLookupError):
                    os.kill(command, 0)
                self.assertEqual(self.tickets(), 0)

    @unittest.skipUnless(POSIX, "sinais do POSIX")
    def test_a_stop_request_reaches_what_the_command_started_before_freeing_the_queue(self):
        ready, clean = self.tmp / "pronto", self.tmp / "limpo"
        build = (
            f"import signal, time\ndef end(*_):\n    time.sleep(0.4)\n    open({str(clean)!r}, 'w').close()\n"
            f"    raise SystemExit\nsignal.signal(signal.SIGTERM, end)\nopen({str(ready)!r}, 'w').close()\n"
            "for _ in range(800): time.sleep(0.01)")  # sonos curtos: o sinal que chega antes de um sono longo se perde
        # O Popen do Python fecha os descritores: o neto não herda a trava, e só a espera segura a fila.
        owner = self.heavy(f"import subprocess; subprocess.call({[sys.executable, '-c', build]!r})")
        wait_until(ready.exists, "o neto começar")
        owner.terminate()
        self.assertEqual(owner.wait(timeout=10), 128 + signal.SIGTERM)
        self.assertTrue(clean.exists(), "a fila andou com o neto ainda rodando")
        self.assertEqual(self.tickets(), 0)

    @unittest.skipUnless(POSIX, "sinais do POSIX")
    def test_a_stop_request_while_the_command_is_being_born_still_ends_it(self):
        real, born = subprocess.Popen, []

        def popen(command, **options):
            child = real(command, **options)
            if "-A" not in command:  # o ps passa direto
                born.append(child)
                os.kill(os.getpid(), signal.SIGTERM)
            return child

        self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        self.addCleanup(signal.signal, signal.SIGHUP, signal.getsignal(signal.SIGHUP))
        with mock.patch.object(channel.subprocess, "Popen", popen):
            code = channel.run_command([sys.executable, "-c", "import time; time.sleep(20)"], self.queue)
        self.assertEqual((code, len(born), born[0].poll()), (128 + signal.SIGTERM, 1, -signal.SIGTERM))

    @unittest.skipUnless(POSIX, "sinais do POSIX")
    def test_on_ctrl_c_the_script_waits_for_the_command_to_clean_up(self):
        ready = self.tmp / "pronto"
        child = self.heavy(
            f"import time\ntry:\n    open({str(ready)!r}, 'w').close()\n    for _ in range(2000): time.sleep(0.01)\n"
            "except KeyboardInterrupt:\n    time.sleep(0.4)\n    raise SystemExit(9)", start_new_session=True)
        wait_until(ready.exists, "o comando começar")
        os.killpg(child.pid, signal.SIGINT)
        child.communicate(timeout=10)
        self.assertEqual(child.returncode, 9)

    def test_a_heavy_command_inside_another_does_not_wait_for_itself(self):
        inner = [sys.executable, "-B", str(SCRIPT_PATH), "pesado", "--canal", str(self.canal), "--"]
        inner += [sys.executable, "-c", self.note("dentro")]
        outer = self.heavy(f"import subprocess; raise SystemExit(subprocess.call({inner!r}))")
        outer.communicate(timeout=10)
        self.assertEqual((outer.returncode, self.log.read_text()), (0, "dentro"))

    def test_two_projects_can_share_a_queue_folder(self):
        shared = self.tmp / "fila-comum"
        child = self.start("pesado", "--fila", shared, "--", sys.executable, "-c", self.note("ok"), cwd=self.tmp)
        child.communicate(timeout=10)
        self.assertEqual((child.returncode, self.log.read_text()), (0, "ok"))
        self.assertTrue(shared.is_dir())
        self.assertFalse(self.queue.exists())


class HelpTests(unittest.TestCase):
    def test_help_lists_the_commands_and_the_exit_codes(self):
        code, out, _ = run_cli("--help")
        self.assertEqual(code, 0)
        for word in ("init", "enviar", "esperar", "lida", "abertas", "pesado", "Códigos de saída"):
            self.assertIn(word, out)


if __name__ == "__main__":
    unittest.main()
