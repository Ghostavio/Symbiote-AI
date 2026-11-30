#!/usr/bin/env python3
"""Compara os arquivos mudados com a lista de arquivos da story ou do plano.

Lê o campo **Arquivos a criar/editar:** do modelo de story
(templates/story.template.md) e os arquivos que mudaram desde a base, e
mostra os mudados que estão fora da lista e os da lista que não foram
tocados. Com --nao-commitados, conta também o que ainda não foi commitado.

Só informa: não desfaz nem muda nada, nem nos arquivos nem no git. Quem
decide se um arquivo fora da lista é desvio ou esquecimento da lista é a
pessoa.

Usa só a biblioteca padrão e precisa do git.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

LABEL = "**Arquivos a criar/editar:**"
TEMPLATE_REL = "templates/story.template.md"

EXIT_OK = 0
EXIT_OUT_OF_SCOPE = 1
EXIT_ERROR = 2
EXIT_NO_LIST = 3
EXIT_INTERRUPTED = 130

LABEL_RE = re.compile(r"^(?P<indent>[ \t]*)[-*+][ \t]+\*\*Arquivos a criar/editar:\*\*(?P<rest>.*)$")
ITEM_RE = re.compile(r"^(?P<indent>[ \t]*)[-*+][ \t]+(?P<text>.*)$")
CODE_RE = re.compile(r"`([^`\n]*)`")
DRIVE_RE = re.compile(r"^[A-Za-z]:")
# Os colchetes valem como texto: muitos frameworks usam rotas como app/[slug]/page.tsx.
WILDCARD_CHARS = frozenset("*?")
# Num gancho do git, estas variáveis apontariam o git para outro repositório.
GIT_REDIRECT_VARS = frozenset(
    {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"}
)

FORMAT_HINT = (
    f"A checagem lê o campo {LABEL} do modelo de story ({TEMPLATE_REL}), "
    "com um item por caminho, entre crases, logo abaixo do campo."
)

EPILOG = f"""\
Formato da lista:
  O campo {LABEL} do modelo de story, com um item por caminho, entre
  crases, relativo à raiz do repositório:

    - {LABEL}
      - `src/pedidos/cancelar.py`
      - `src/pedidos/testes/`
      - `docs/**/*.md`

  Uma pasta termina em / e cobre tudo dentro dela. Valem os curingas *
  (dentro de um trecho do caminho), ? e ** (qualquer número de pastas).
  Os colchetes valem como texto, como em app/[slug]/page.tsx.
  Num plano com várias listas, vale a união delas.

Só informa: não desfaz nem muda nada, nem nos arquivos nem no git.

Códigos de saída:
  0  nenhum arquivo mudado fora da lista (pode haver item da lista não tocado)
  1  há arquivo mudado fora da lista
  2  erro de uso: story, pasta ou base que não existe, ou git indisponível
  3  a story não tem a lista, ou a lista não tem nenhum caminho
  130  interrompido com Ctrl-C
"""


class UsageError(Exception):
    """Erro de uso. Nada foi comparado."""


@dataclass
class ScopeList:
    label_found: bool = False
    entries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Result:
    story: str
    repo: Path
    base: str
    base_commit: str
    uncommitted: bool
    scope: ScopeList
    changed: list[str]
    in_list: list[str] = field(default_factory=list)
    outside: list[str] = field(default_factory=list)
    untouched: list[str] = field(default_factory=list)

    @property
    def list_found(self) -> bool:
        return bool(self.scope.entries)

    @property
    def reason(self) -> str:
        if self.list_found:
            return ""
        if not self.scope.label_found:
            return f"Não achei a lista de arquivos em {self.story}. {FORMAT_HINT}"
        return f"O campo {LABEL} de {self.story} não tem nenhum caminho entre crases. {FORMAT_HINT}"

    @property
    def exit_code(self) -> int:
        if not self.list_found:
            return EXIT_NO_LIST
        return EXIT_OUT_OF_SCOPE if self.outside else EXIT_OK


def _width(indent: str) -> int:
    return len(indent.expandtabs(4))


def normalize_entry(raw: str) -> tuple[str | None, str]:
    """Devolve o caminho normalizado, ou None e o motivo de ignorá-lo."""
    value = raw.strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    if not value:
        return None, "caminho vazio"
    if value.startswith("/") or DRIVE_RE.match(value):
        return None, "caminho absoluto; use um caminho relativo à raiz do repositório"
    segments = value.rstrip("/").split("/")
    if ".." in segments:
        return None, "sai da raiz do repositório"
    if any(segment in ("", ".") for segment in segments):
        return None, "tem trecho vazio ou '.'"
    return value, ""


def parse_scope_list(text: str) -> ScopeList:
    """Lê todos os campos de lista de arquivos do texto e junta os caminhos, sem repetir."""
    scope = ScopeList()
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        label = LABEL_RE.match(lines[index])
        index += 1
        if not label:
            continue
        scope.label_found = True
        if CODE_RE.search(label.group("rest")):
            scope.warnings.append(
                f"caminhos na própria linha do campo não são lidos; ponha um por item, abaixo do campo: "
                f"{label.group('rest').strip()}"
            )
        depth = _width(label.group("indent"))
        while index < len(lines):
            item = ITEM_RE.match(lines[index])
            if not item or _width(item.group("indent")) <= depth:
                break
            _add_item(scope, item.group("text").strip())
            index += 1
    return scope


def _add_item(scope: ScopeList, text: str) -> None:
    code = CODE_RE.search(text)
    if code is None:
        scope.warnings.append(f"item sem caminho entre crases, ignorado: {text}")
        return
    raw = code.group(1).strip()
    if raw.startswith("<") and raw.endswith(">"):
        scope.warnings.append(f"'{raw}' é um marcador do modelo, ainda não preenchido")
        return
    entry, problem = normalize_entry(raw)
    if entry is None:
        scope.warnings.append(f"'{code.group(1)}' ignorado: {problem}")
    elif entry not in scope.entries:
        scope.entries.append(entry)


def has_wildcard(entry: str) -> bool:
    return any(char in WILDCARD_CHARS for char in entry)


def _match_parts(pattern: list[str], parts: list[str]) -> bool:
    if not pattern:
        return not parts
    head, rest = pattern[0], pattern[1:]
    if head == "**":
        if not rest:
            return bool(parts)
        return any(_match_parts(rest, parts[start:]) for start in range(len(parts) + 1))
    if not parts:
        return False
    # No fnmatch, '[[]' é um '[' literal; o ']' sozinho já é literal.
    return fnmatch.fnmatchcase(parts[0], head.replace("[", "[[]")) and _match_parts(rest, parts[1:])


def entry_matches(entry: str, path: str, folders: frozenset[str] | set[str] = frozenset()) -> bool:
    """Diz se o arquivo mudado (caminho a partir da raiz) é coberto pelo item da lista.

    Um item que termina em / é uma pasta e cobre a própria pasta (um submódulo,
    por exemplo) e tudo dentro dela. Um item sem barra no fim e sem curinga
    também é pasta quando está em folders. '*' não atravessa '/'; '**' cobre
    qualquer número de pastas e, no fim, o que vier abaixo.
    """
    is_folder = entry.endswith("/") or (not has_wildcard(entry) and entry in folders)
    pattern = entry.rstrip("/").split("/")
    parts = path.split("/")
    if is_folder:
        return _match_parts(pattern, parts) or _match_parts([*pattern, "**"], parts)
    return _match_parts(pattern, parts)


def _git_executable() -> str:
    git = shutil.which("git")
    if git is None:
        raise UsageError("o git não foi encontrado no PATH")
    return git


def _git(git: str, repo: Path, *args: str) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    # Sem as travas opcionais, o git status não regrava o índice. O git diff da
    # árvore de trabalho regrava mesmo assim, e por isso o script não o usa.
    env["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        return subprocess.run(
            [git, "-C", str(repo), *args],
            capture_output=True,
            check=False,
            timeout=120,
            env=env,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UsageError(f"o git não respondeu ({exc})") from exc


def _first_line(data: bytes) -> str:
    text = data.decode("utf-8", errors="replace").strip()
    return text.splitlines()[0] if text else "sem mensagem do git"


def _names(data: bytes) -> list[str]:
    return [name for name in data.decode("utf-8", errors="surrogateescape").split("\0") if name]


def _toplevel(git: str, repo: Path) -> Path:
    if not repo.is_dir():
        raise UsageError(f"a pasta do repositório não existe ou não é uma pasta: {repo}")
    result = _git(git, repo, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        raise UsageError(f"a pasta {repo} não fica num repositório git ({_first_line(result.stderr)})")
    return Path(os.fsdecode(result.stdout.strip()))


def _base_commit(git: str, top: Path, base: str) -> str:
    if not base.strip() or base.startswith("-"):
        raise UsageError(f"base inválida: '{base}'")
    head = _git(git, top, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head.returncode != 0:
        raise UsageError("o repositório ainda não tem commit no HEAD")
    found = _git(git, top, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    if found.returncode != 0:
        raise UsageError(f"a base '{base}' não existe neste repositório; use um ramo, uma tag ou um commit")
    common = _git(git, top, "merge-base", found.stdout.decode().strip(), "HEAD")
    if common.returncode != 0:
        raise UsageError(f"a base '{base}' e o HEAD não têm nenhum commit em comum")
    return common.stdout.decode().strip()


def _status_paths(data: bytes) -> list[str]:
    """Lê os caminhos dos registros do git status --porcelain=v1 -z."""
    records = _names(data)
    paths: list[str] = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if len(record) < 4 or record[2] != " ":
            raise UsageError(f"o git status devolveu um registro que o script não entende: {record!r}")
        paths.append(record[3:])
        # Com --no-renames não há renomeação; se houver, o registro seguinte é o caminho antigo.
        if record[0] in "RC" and index < len(records):
            paths.append(records[index])
            index += 1
    return paths


def _run_git(git: str, top: Path, args: list[str]) -> bytes:
    result = _git(git, top, *args)
    if result.returncode != 0:
        raise UsageError(f"o git {args[0]} falhou ({_first_line(result.stderr)})")
    return result.stdout


def _changed_files(git: str, top: Path, base_commit: str, uncommitted: bool) -> list[str]:
    found = set(_names(_run_git(git, top, ["diff", "--name-only", "-z", "--no-renames", base_commit, "HEAD"])))
    if uncommitted:
        # O índice, a árvore de trabalho e os arquivos novos que o .gitignore não ignora.
        # O git status não conta o arquivo que só mudou de carimbo de tempo.
        status = ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"]
        found.update(_status_paths(_run_git(git, top, status)))
    return sorted(found)


def _read_story(story: str) -> str:
    try:
        return Path(story).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise UsageError(f"a story ou o plano não existe: {story}") from None
    except (OSError, UnicodeDecodeError) as exc:
        reason = getattr(exc, "strerror", None) or str(exc)
        raise UsageError(f"não foi possível ler {story}: {reason}") from None


def check(story: str, base: str, repo: str | Path = ".", *, uncommitted: bool = False) -> Result:
    """Compara sem gravar nada. Erro de uso sobe como UsageError."""
    scope = parse_scope_list(_read_story(story))
    git = _git_executable()
    top = _toplevel(git, Path(repo))
    base_commit = _base_commit(git, top, base)
    changed = _changed_files(git, top, base_commit, uncommitted)
    result = Result(story, top, base, base_commit, uncommitted, scope, changed)
    if not result.list_found:
        return result
    folders = {
        entry
        for entry in scope.entries
        if not entry.endswith("/") and not has_wildcard(entry) and top.joinpath(*entry.split("/")).is_dir()
    }

    def covered(path: str) -> bool:
        return any(entry_matches(entry, path, folders) for entry in scope.entries)

    result.in_list = [path for path in changed if covered(path)]
    result.outside = [path for path in changed if not covered(path)]
    result.untouched = [
        entry for entry in scope.entries if not any(entry_matches(entry, path, folders) for path in changed)
    ]
    return result


def _section(lines: list[str], title: str, mark: str, items: list[str]) -> None:
    if not items:
        return
    lines.extend(["", title])
    lines.extend(f"  {mark} {item}" for item in items)


def render_text(result: Result) -> str:
    compared = "os commits desde a base"
    if result.uncommitted:
        compared += " e o que ainda não foi commitado"
    lines = [
        "Checagem de escopo",
        f"  Story ou plano: {result.story}",
        f"  Repositório: {result.repo}",
        f"  Base: {result.base} (último commit em comum com o HEAD: {result.base_commit[:12]})",
        f"  Compara: {compared}",
    ]
    if not result.list_found:
        lines.extend(["", result.reason])
        _section(lines, f"Avisos ({len(result.scope.warnings)}):", "?", result.scope.warnings)
        lines.extend(["", "Nada a comparar. Nada foi mudado no repositório."])
        return "\n".join(lines) + "\n"
    if not result.changed:
        lines.extend(["", "Nenhum arquivo mudou desde a base."])
    _section(lines, f"Fora da lista ({len(result.outside)}), mudaram sem estar na story:", "!", result.outside)
    _section(lines, f"Da lista e não tocados ({len(result.untouched)}):", "-", result.untouched)
    _section(lines, f"Na lista e mudados ({len(result.in_list)}):", "=", result.in_list)
    _section(lines, f"Avisos ({len(result.scope.warnings)}):", "?", result.scope.warnings)
    lines.extend(
        [
            "",
            f"Resumo: mudados {len(result.changed)}, na lista {len(result.in_list)}, "
            f"fora da lista {len(result.outside)}, da lista e não tocados {len(result.untouched)}.",
        ]
    )
    if result.outside:
        lines.append(
            "Um arquivo fora da lista pode ser desvio do escopo ou esquecimento da lista: quem decide é a pessoa."
        )
    lines.append("Nada foi mudado no repositório.")
    return "\n".join(lines) + "\n"


def render_json(result: Result) -> dict:
    return {
        "versao": 1,
        "story": result.story,
        "repositorio": str(result.repo),
        "base": result.base,
        "base_commit": result.base_commit,
        "nao_commitados": result.uncommitted,
        "lista_encontrada": result.list_found,
        "motivo": result.reason,
        "lista": list(result.scope.entries),
        "mudados": list(result.changed),
        "na_lista": list(result.in_list),
        "fora_da_lista": list(result.outside),
        "nao_tocados": list(result.untouched),
        "avisos": list(result.scope.warnings),
        "codigo_saida": result.exit_code,
    }


class _Parser(argparse.ArgumentParser):
    """Erro de uso vira UsageError, para o main responder em JSON quando pedido."""

    def error(self, message: str):  # type: ignore[override]
        raise UsageError(message)


def _wants_json(argv: list[str]) -> bool:
    # O argparse aceita a opção abreviada, como --js.
    return any(len(arg) >= 3 and "--json".startswith(arg) for arg in argv)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="check-scope.py",
        description=(
            "Compara os arquivos mudados com a lista da story ou do plano. "
            "Só informa: não desfaz nem muda nada."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("story", help=f"arquivo da story ou do plano, com o campo {LABEL}")
    parser.add_argument(
        "--base",
        required=True,
        metavar="REF",
        help="ramo, tag ou commit de onde o trabalho saiu (ex.: main); conta o que mudou depois do último commit em comum com o HEAD",
    )
    parser.add_argument(
        "--nao-commitados",
        action="store_true",
        help="conta também o que não foi commitado: o índice, a árvore de trabalho e os arquivos novos que o .gitignore não ignora",
    )
    parser.add_argument("--repo", default=".", metavar="PASTA", help="pasta do repositório; o padrão é a pasta atual")
    parser.add_argument("--json", action="store_true", help="saída estruturada, para scripts e agentes")
    return parser


def _prepare_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        with contextlib.suppress(OSError, ValueError):
            reconfigure(errors="replace")


def _fail(message: str, as_json: bool, code: int = EXIT_ERROR) -> int:
    if as_json:
        print(json.dumps({"versao": 1, "erro": message, "codigo_saida": code}, ensure_ascii=False))
    print(f"Erro: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    _prepare_output()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        parser.print_usage(sys.stderr)
        return _fail(f"uso inválido ({exc}); veja --help", _wants_json(argv))
    try:
        result = check(args.story, args.base, args.repo, uncommitted=args.nao_commitados)
    except UsageError as exc:
        return _fail(str(exc), args.json)
    except KeyboardInterrupt:
        return _fail("interrompido com Ctrl-C; nada foi mudado", args.json, EXIT_INTERRUPTED)
    if args.json:
        print(json.dumps(render_json(result), indent=2, ensure_ascii=False))
    else:
        sys.stdout.write(render_text(result))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
