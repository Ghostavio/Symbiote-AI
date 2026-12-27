#!/usr/bin/env python3
"""Canal de mensagens, em arquivos, entre agentes de IA que trabalham no mesmo repositório.

Cada agente tem uma pasta: o que está solto nela não foi lido, e o que foi lido
fica em lidas/. O processo está em processes/equipe-de-agentes.md.

O script grava, lista e move mensagens, e nunca executa o que está nelas. Ele
não prova quem mandou: quem grava na pasta escreve o nome que quiser.

Usa só a biblioteca padrão. O git, se houver, só diz onde fica o repositório.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import itertools
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

CLOSED_BY = {"tarefa": "entrega", "revisao": "parecer", "pergunta": "resposta"}
KINDS = (*CLOSED_BY, *CLOSED_BY.values(), "aviso")
AGENT_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
SUBJECT_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,59}")
REPLY_PREFIX = "Responde:"
INTERVAL = 0.5  # segundos de sono entre duas conferidas
HELD_VAR = "AGENT_CHANNEL_FILA"  # diz ao comando que ele já está dentro da fila
# Num gancho do git, estas variáveis apontariam o git para outro repositório.
GIT_REDIRECT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")

EPILOG = """\
A pasta do canal é .canal/, na raiz do repositório. Num worktree, vale a do
repositório principal, para todos usarem o mesmo canal. Fora do git, vale a
pasta atual. Para outra, use --canal PASTA depois do comando.

tarefa fecha com entrega, revisao com parecer e pergunta com resposta.
aviso não pede fecho. A ajuda de um comando sai com: agent-channel.py enviar --help

Códigos de saída:
  0    feito; no esperar, há mensagem não lida
  2    erro de uso, ou falha ao ler ou gravar
  3    só no esperar: o prazo acabou sem mensagem nova
  130  interrompido com Ctrl-C
No pesado, o código é o do comando, ou 128 + o número do sinal que o encerrou.
Uma falha do próprio script sai com 2 e uma linha "Erro:" ou "error:" no erro padrão.
"""


class UsageError(Exception):
    """Erro de uso. Nada foi publicado nem movido."""


class Message(NamedTuple):
    path: Path
    id: str
    sender: str
    kind: str
    replies: list[str]


def now() -> datetime.datetime:
    return datetime.datetime.now().astimezone()


def say(text: str) -> None:
    """Recado para quem lê. A saída padrão fica só com caminhos, ou com a saída do comando do pesado."""
    print(f"agent-channel: {text}", file=sys.stderr, flush=True)


def try_lock(handle) -> bool:
    """Trava do sistema operacional: some sozinha quando o arquivo fecha ou o processo morre."""
    try:
        if fcntl:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except (BlockingIOError, PermissionError):
        return False
    return True


@contextlib.contextmanager
def locked(folder: Path):
    """Um processo por vez mexe na pasta, por milésimos: publicar, mover ou pegar a senha."""
    with open(folder / ".trava", "ab") as handle:
        while not try_lock(handle):
            time.sleep(0.01)
        yield


# --- Pasta do canal ---


def git_lines(folder: Path, *args: str) -> list[str]:
    """As linhas da resposta do git, ou nenhuma sem git ou fora de um repositório."""
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    try:
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, env=env, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return os.fsdecode(result.stdout).splitlines() if result.returncode == 0 else []


def channel_path(option: str | None) -> Path:
    here = Path.cwd()
    if option:
        return (here / option).resolve()
    found = git_lines(here, "rev-parse", "--show-toplevel", "--git-common-dir", "--git-dir")
    if not found:
        return here / ".canal"
    common = (here / found[1]).resolve()
    if common.name == ".git":
        return common.parent / ".canal"
    if (here / found[2]).resolve() != common:  # cada worktree criaria o próprio canal, sem ninguém notar
        raise UsageError("o git não diz onde fica o repositório principal deste worktree; diga a pasta do canal com --canal")
    return Path(found[0]) / ".canal"


def inboxes(channel: Path) -> dict[str, Path]:
    return {path.name[len("para-"):]: path for path in sorted(channel.glob("para-*")) if (path / "lidas").is_dir()}


def open_channel(option: str | None, *agents: str) -> tuple[Path, list[Path]]:
    """O canal e a pasta de cada agente pedido, que precisa existir."""
    channel = channel_path(option)
    boxes = inboxes(channel)
    if not boxes:
        raise UsageError(f"não há canal em {channel}; crie com o init ou diga a pasta com --canal")
    for agent in agents:
        if agent not in boxes:
            raise UsageError(f"'{agent}' não está no canal, que tem {', '.join(boxes)}; o init acrescenta um agente")
    return channel, [boxes[agent] for agent in agents]


def check_name(pattern: re.Pattern, value: str, what: str) -> None:
    if not pattern.fullmatch(value):
        raise UsageError(f"{what} inválido ou longo demais: {value!r}; use letras minúsculas sem acento, números e hífen")


# --- Mensagens ---


def split_replies(body: str) -> tuple[list[str], str]:
    """Separa as linhas 'Responde: <id>' do começo do corpo. Mais abaixo, elas são só texto."""
    ids, lines = [], body.lstrip("\r\n").splitlines(keepends=True)
    while lines and lines[0].startswith(REPLY_PREFIX):
        ids.append(lines.pop(0)[len(REPLY_PREFIX):].strip())
    return ids, "".join(lines).lstrip("\r\n")


def unread(folder: Path) -> list[Path]:
    """As mensagens soltas na pasta, da mais antiga à mais nova. Um rascunho termina em .tmp e não entra."""
    return sorted((path for path in folder.glob("*.md") if path.is_file()), key=lambda path: path.stem)


def received(inbox: Path) -> list[Message]:
    """Tudo o que o agente recebeu, lido ou não."""
    messages = []
    for path in unread(inbox) + unread(inbox / "lidas"):
        head, _, body = path.read_text(encoding="utf-8", errors="replace").partition("\n---\n")
        fields = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
        messages.append(Message(path, path.stem, fields.get("de", ""), fields.get("tipo", ""), split_replies(body)[0]))
    return messages


def why_open(request: Message | None, kind: str, to: str) -> str:
    """Por que a mensagem não fecha o pedido; vazio se fecha. É a mesma regra no enviar e no abertas."""
    if request is None:
        return "quem manda não recebeu pedido com este id"
    if CLOSED_BY.get(request.kind) != kind:
        return f"'{kind}' não fecha '{request.kind}', que fecha com '{CLOSED_BY.get(request.kind, 'nada')}'"
    return "" if request.sender == to else f"quem pediu foi {request.sender}, e não {to}"


def publish(inbox: Path, base: str, render) -> Path:
    """Publica a mensagem inteira, ou nada, com um id que não existe nem entre as lidas."""
    handle, draft = tempfile.mkstemp(dir=inbox, prefix=".rascunho-", suffix=".tmp")
    os.close(handle)
    try:
        for number in itertools.count(1):
            message_id = base if number == 1 else f"{base}-{number}"
            if (inbox / "lidas" / f"{message_id}.md").exists():
                continue
            with open(draft, "wb") as file:
                file.write(render(message_id).encode("utf-8"))
                file.flush()
                os.fsync(file.fileno())
            with contextlib.suppress(FileExistsError):
                os.link(draft, inbox / f"{message_id}.md")  # falha se o nome já existe: nunca sobrescreve
                return inbox / f"{message_id}.md"
    finally:
        try:
            os.unlink(draft)
        except OSError as exc:  # a mensagem pode já ter saído: um erro aqui faria quem manda repetir
            say(f"AVISO: não consegui apagar o rascunho {draft}: {exc}")


# --- Comandos ---


def cmd_init(args) -> int:
    for agent in args.agentes:
        check_name(AGENT_RE, agent, "agente")
    channel = channel_path(args.canal)
    channel.mkdir(parents=True, exist_ok=True)
    found = git_lines(channel, "rev-parse", "--is-inside-work-tree", "--show-prefix", "--git-path", "info/exclude")
    in_git = bool(found) and found[0] == "true"
    if in_git and not found[1]:
        raise UsageError("o canal não pode ser a raiz do repositório; escolha uma pasta só dele")
    for agent in args.agentes:
        (channel / f"para-{agent}" / "lidas").mkdir(parents=True, exist_ok=True)
    if in_git:
        exclude, line = channel / found[2], "/" + re.sub(r"([\\*?\[\] ])", r"\\\1", found[1])
        text = os.fsdecode(exclude.read_bytes()) if exclude.exists() else ""
        if line not in text.splitlines():
            exclude.parent.mkdir(exist_ok=True)
            with open(exclude, "ab") as file:
                file.write(os.fsencode(("" if not text or text.endswith("\n") else "\n") + line + "\n"))
    else:
        say("esta pasta não fica num repositório Git, ou o git não respondeu: confira se ela não vai para um commit")
    say(f"agentes no canal: {', '.join(inboxes(channel))}")
    print(channel)
    return 0


def read_body(source: str | None) -> str:
    if source is None and sys.stdin.isatty():
        raise UsageError("falta o corpo; use --corpo ARQUIVO ou a entrada padrão")
    try:
        body = (Path(source).read_bytes() if source else sys.stdin.buffer.read()).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UsageError("o corpo não está em UTF-8") from None
    if not body.strip():
        raise UsageError("o corpo está vazio")
    return body


def cmd_enviar(args) -> int:
    channel, (mine, inbox) = open_channel(args.canal, args.de, args.para)
    if args.de == args.para:
        raise UsageError("quem manda e quem recebe são o mesmo agente")
    check_name(SUBJECT_RE, args.assunto, "assunto")
    written, body = split_replies(read_body(args.corpo))
    if not body.strip():  # um texto cortado logo depois da referência fecharia o pedido sem dizer nada
        raise UsageError(f"o corpo está vazio: só há linhas '{REPLY_PREFIX}'")
    # O split põe cada id numa linha só; o dict tira os repetidos sem mudar a ordem.
    replies = list(dict.fromkeys(filter(None, (" ".join(text.split()) for text in [*args.responde, *written]))))
    opening = "".join(f"{REPLY_PREFIX} {reply}\n" for reply in replies) + ("\n" if replies else "")
    with locked(channel):
        moment = now()
        header = f"de: {args.de}\npara: {args.para}\ntipo: {args.tipo}\nhora: {moment.isoformat(timespec='seconds')}"
        base = f"{moment:%Y%m%d-%H%M%S}-{args.tipo}-{args.assunto}"
        requests = {message.id: message for message in received(mine)} if replies else {}
        print(publish(inbox, base, lambda new_id: f"---\nid: {new_id}\n{header}\n---\n\n{opening}{body}"))
    for reply in replies:
        reason = why_open(requests.get(reply), args.tipo, args.para)
        if reason:
            say(f"AVISO: enviada, mas não fecha {reply}: {reason}. O pedido continua aberto")
    if args.tipo in CLOSED_BY.values() and not replies:
        say(f"AVISO: enviada sem '{REPLY_PREFIX} <id>', não fecha nada. O pedido continua aberto")
    return 0


def cmd_esperar(args) -> int:
    _, (inbox,) = open_channel(args.canal, args.agente)
    deadline = time.monotonic() + args.segundos
    while not (found := unread(inbox)):
        left = deadline - time.monotonic()
        if left <= 0:
            say(f"nada novo para {args.agente}")
            return 3
        time.sleep(min(INTERVAL, left))
    print(*found, sep="\n")
    return 0


def cmd_lida(args) -> int:
    channel, _ = open_channel(args.canal)
    path = Path(args.arquivo).resolve()
    target = path.parent / "lidas" / path.name
    with locked(channel):
        if path.parent not in inboxes(channel).values() or path not in unread(path.parent):
            raise UsageError(f"não é uma mensagem não lida deste canal: {args.arquivo}")
        if target.exists():
            raise UsageError(f"já existe uma lida com este nome: {target}")
        path.rename(target)
    print(target)
    return 0


def cmd_abertas(args) -> int:
    channel, (inbox,) = open_channel(args.canal, args.agente)
    with locked(channel):
        messages = received(inbox)
        boxes = inboxes(channel).items()
        sent = [(to, message) for to, box in boxes for message in received(box) if message.sender == args.agente]
    pending = [
        request for request in messages if request.kind in CLOSED_BY
        and not any(request.id in reply.replies and not why_open(request, reply.kind, to) for to, reply in sent)
    ]
    for request in pending:
        print(request.path)
    for message in messages:
        if message.kind not in KINDS:
            say(f"AVISO: cabeçalho que não entendi, leia à mão: {message.path}")
    if not pending:
        say(f"nenhum pedido aberto para {args.agente}")
    return 0


# --- Fila dos comandos pesados ---
# Quem chega cria uma senha numerada e a mantém travada. A vez é de quem não tem senha viva na
# frente. Se o dono morre, o sistema solta a trava, e quem está atrás apaga a senha.


def take_ticket(queue: Path):
    with locked(queue):
        number = max((int(path.stem) for path in queue.glob("*.senha")), default=0) + 1
        handle = open(queue / f"{number:06d}.senha", "xb")
        try_lock(handle)
    return number, handle


def ahead(queue: Path, number: int) -> int:
    """Quantas senhas vivas há na frente. Apaga as mortas."""
    alive = 0
    for path in queue.glob("*.senha"):
        if int(path.stem) < number:
            try:
                with open(path, "rb") as handle:
                    dead = try_lock(handle)
                if dead:
                    path.unlink()
                alive += not dead
            except FileNotFoundError:
                pass  # saiu da fila agora
            except PermissionError:
                alive += 1  # no Windows, outro processo ainda está com o arquivo aberto
    return alive


def running() -> dict[int, int]:
    """O pai de cada processo vivo, pelo ps do POSIX. Vazio se o ps não existe ou não responde."""
    try:
        result = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,stat="], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return {}
    rows = (line.split() for line in result.stdout.splitlines())
    return {int(pid): int(parent) for pid, parent, state, *_ in rows if not state.startswith("Z")}


def family(root: int) -> list[int]:
    """O processo e tudo o que nasceu dele, os pais antes dos filhos."""
    parents, found = running(), [root]
    if not parents:
        say("AVISO: sem o ps, o pedido para encerrar só chega ao comando. Confira se algo que ele iniciou ficou rodando")
    for current in found:  # a lista cresce durante a volta
        found += [pid for pid, parent in parents.items() if parent == current]
    return found


def run_command(command: list[str], queue: Path, handle=None) -> int:
    # O comando herda a trava: se só este script morrer, a fila espera o comando terminar.
    keep = {"pass_fds": (handle.fileno(),)} if fcntl and handle else {}
    asked: list[int] = []  # sinais que chegaram e ainda não foram repassados
    stopped: set[int] = set()
    child = None

    def forward(number: int) -> None:
        # Um shell que recebe o sinal morre e deixa o build rodando. Por isso o sinal vai a todos,
        # e primeiro ao pai: ao contrário, ele veria o filho cair e passaria ao comando seguinte.
        for pid in family(child.pid):
            stopped.add(pid)
            with contextlib.suppress(ProcessLookupError, PermissionError):
                child.send_signal(number) if pid == child.pid else os.kill(pid, number)

    def on_signal(number, _frame) -> None:
        forward(number) if child else asked.append(number)

    for name in ("SIGTERM", "SIGHUP"):  # antes de o comando nascer: um sinal na hora errada o deixaria sozinho
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)
    child = subprocess.Popen(command, env={**os.environ, HELD_VAR: str(queue)}, **keep)
    while True:
        try:
            while asked:
                forward(asked.pop(0))
            code = child.wait()
            while stopped & running().keys():  # a fila só anda quando o último deles sair
                time.sleep(INTERVAL)
            return code if code >= 0 else 128 - code
        except KeyboardInterrupt:
            pass  # o Ctrl-C também chegou ao comando, e é ele quem decide como sair


def cmd_pesado(args) -> int:
    if not args.comando:
        raise UsageError("falta o comando depois de --, como em: pesado -- npm test")
    program = shutil.which(args.comando[0])
    if program is None:
        raise UsageError(f"comando não encontrado: {args.comando[0]}")
    command = [program, *args.comando[1:]]
    queue = Path(args.fila).resolve() if args.fila else open_channel(args.canal)[0] / "fila"
    if os.environ.get(HELD_VAR) == str(queue):
        return run_command(command, queue)  # já está dentro de um pesado: esperaria por si mesmo
    queue.mkdir(parents=True, exist_ok=True)
    number, handle = take_ticket(queue)
    try:
        last = 0
        while count := ahead(queue, number):
            if count != last:
                say(f"esperando a vez na fila, {count} na frente. É espera, não é falha")
            last = count
            time.sleep(INTERVAL)
        if last:
            say("chegou a vez")
        return run_command(command, queue, handle)
    finally:
        with locked(queue), contextlib.suppress(OSError):  # ninguém pega um número enquanto esta senha sai
            if fcntl:  # solta de propósito: um serviço que o comando deixou no ar também herdou a trava
                fcntl.flock(handle, fcntl.LOCK_UN)
            handle.close()
            os.unlink(handle.name)


def build_parser() -> argparse.ArgumentParser:
    style = {"formatter_class": argparse.RawDescriptionHelpFormatter, "allow_abbrev": False}
    parser = argparse.ArgumentParser(prog="agent-channel.py", description=__doc__, epilog=EPILOG, **style)
    commands = parser.add_subparsers(required=True, metavar="COMANDO")

    def add(run, name: str, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text, **style)
        command.add_argument("--canal", metavar="PASTA", help="pasta do canal; o padrão é .canal/ na raiz do repositório")
        command.set_defaults(run=run)
        return command

    init = add(cmd_init, "init", "cria o canal, ou acrescenta agentes a ele, e o esconde do git")
    init.add_argument("agentes", nargs="+", metavar="AGENTE")
    send = add(cmd_enviar, "enviar", "publica uma mensagem, com o corpo do --corpo ou da entrada padrão")
    send.add_argument("--de", required=True, metavar="AGENTE", help="quem manda; nunca é adivinhado")
    send.add_argument("--para", required=True, metavar="AGENTE", help="quem recebe")
    send.add_argument("--tipo", required=True, choices=KINDS)
    send.add_argument("--assunto", required=True, help="letras minúsculas sem acento, números e hífen; até 60")
    send.add_argument("--responde", action="append", default=[], metavar="ID", help="pedido que ela fecha; pode repetir")
    send.add_argument("--corpo", metavar="ARQUIVO", help="arquivo com o texto, em UTF-8")
    wait = add(cmd_esperar, "esperar", "volta assim que houver mensagem não lida, com a lista")
    wait.add_argument("agente")
    wait.add_argument("--segundos", type=int, default=100, metavar="N", help="prazo; 0 só confere (padrão: 100)")
    add(cmd_lida, "lida", "move uma mensagem para lidas/").add_argument("arquivo")
    add(cmd_abertas, "abertas", "lista os pedidos sem fecho que o agente recebeu, lidos ou não").add_argument("agente")
    heavy = add(cmd_pesado, "pesado", "roda um comando por vez, por ordem de chegada: pesado -- COMANDO...")
    heavy.add_argument("--fila", metavar="PASTA", help="fila em outra pasta, para dividir a máquina entre projetos")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    # O que vem depois do -- é do comando do pesado, e o argparse não olha.
    cut = argv.index("--") if "--" in argv else len(argv)
    parser = build_parser()
    args = parser.parse_args(argv[:cut])
    args.comando = argv[cut + 1:]
    if args.comando and args.run is not cmd_pesado:
        parser.error("o -- só vale no pesado")
    try:
        return args.run(args)
    except (UsageError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        say("interrompido com Ctrl-C")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
