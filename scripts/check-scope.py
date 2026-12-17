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
import unicodedata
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
FENCE_RE = re.compile(r"^[ \t]*(?P<fence>`{3,}|~{3,})(?P<info>.*)$")
HEADING_RE = re.compile(r"^[ \t]{0,3}(?P<level>#{1,6})(?:[ \t]+(?P<title>.*?))?(?:[ \t]+#+)?[ \t]*$")
DRIVE_RE = re.compile(r"^[A-Za-z]:")
# Os substitutos que o Python usa para os bytes de um nome que não é UTF-8.
LONE_SURROGATE_RE = re.compile(f"[{chr(0xD800)}-{chr(0xDFFF)}]")
EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]+$")
# Os colchetes valem como texto: muitos frameworks usam rotas como app/[slug]/page.tsx.
WILDCARD_CHARS = frozenset("*?")
# Estas variáveis fazem o git ler objetos, histórico, índice, árvore de trabalho ou
# configuração de fora do repositório conferido. Num gancho do git, as primeiras
# apontariam o git para outro repositório. A lista é a mesma do install-kit.py: este
# script vai sozinho para o projeto, por isso ela está escrita nos dois, e um teste
# confere que são iguais.
GIT_REDIRECT_VARS = frozenset(
    {
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_GRAFT_FILE",
        "GIT_SHALLOW_FILE",
        "GIT_CONFIG",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_COUNT",
    }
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
  Só os itens do primeiro nível contam; subitens e blocos de código não.
  Num plano com várias listas, vale a união delas. Com --secao, só as
  listas da seção cujo título começa com o texto dado. Um texto que é o
  começo de mais de um título é erro de uso; o título inteiro vale mesmo
  quando é o começo de outro.

Só informa: não desfaz nem muda nada, nem nos arquivos nem no git.

Códigos de saída:
  0  nenhum arquivo mudado fora da lista (pode haver item da lista não tocado)
  1  há arquivo mudado fora da lista
  2  erro de uso: story, pasta, base ou seção que não existe, seção que
     casa com mais de um título, ou git indisponível
  3  a story (ou a seção) não tem a lista, ou a lista não tem nenhum caminho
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
    sections: list[str] = field(default_factory=list)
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
        where = self.story
        if self.sections:
            where = f"{_quoted(self.sections)} de {self.story}"
        if not self.scope.label_found:
            return f"Não achei a lista de arquivos em {where}. {FORMAT_HINT}"
        return f"O campo {LABEL} em {where} não tem nenhum caminho entre crases. {FORMAT_HINT}"

    @property
    def exit_code(self) -> int:
        if not self.list_found:
            return EXIT_NO_LIST
        return EXIT_OUT_OF_SCOPE if self.outside else EXIT_OK


def _width(indent: str) -> int:
    return len(indent.expandtabs(4))


def _nfc(text: str) -> str:
    """Compõe os acentos (NFC): a story pode vir em NFD, e o git pode devolver os nomes na outra forma."""
    return unicodedata.normalize("NFC", text)


def normalize_entry(raw: str) -> tuple[str | None, str]:
    """Devolve o caminho normalizado, ou None e o motivo de ignorá-lo."""
    value = _nfc(raw.strip().replace("\\", "/"))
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


def _indent(line: str) -> int:
    return _width(line[: len(line) - len(line.lstrip(" \t"))])


def _opens_fence(line: str) -> str | None:
    """Devolve a cerca que abre um bloco de código (``` ou ~~~), ou None."""
    match = FENCE_RE.match(line)
    if match is None:
        return None
    fence = match.group("fence")
    if fence[0] == "`" and "`" in match.group("info"):
        return None
    return fence


def _closes_fence(fence: str, line: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= len(fence) and set(stripped) == {fence[0]}


def parse_scope_list(text: str) -> ScopeList:
    """Lê todos os campos de lista de arquivos do texto e junta os caminhos, sem repetir.

    O que está dentro de um bloco de código não conta.
    """
    scope = ScopeList()
    lines = text.splitlines()
    index = 0
    fence = None
    while index < len(lines):
        line = lines[index]
        index += 1
        if fence is not None:
            if _closes_fence(fence, line):
                fence = None
            continue
        fence = _opens_fence(line)
        label = None if fence is not None else LABEL_RE.match(line)
        if label is None:
            continue
        scope.label_found = True
        if CODE_RE.search(label.group("rest")):
            scope.warnings.append(
                f"caminhos na própria linha do campo não são lidos; ponha um por item, abaixo do campo: "
                f"{label.group('rest').strip()}"
            )
        index = _read_list(scope, lines, index, _width(label.group("indent")))
    return scope


def _read_list(scope: ScopeList, lines: list[str], index: int, depth: int) -> int:
    """Lê os itens do primeiro nível abaixo do campo e devolve a linha onde a lista acabou.

    A lista vai até a primeira linha com texto na indentação do campo ou à
    esquerda dela, como o campo seguinte, um título ou um parágrafo. Linhas em
    branco, linhas que continuam um item, subitens e blocos de código dentro
    da lista não a interrompem. Só o primeiro nível traz caminhos.
    """
    items: list[tuple[bool, list[str]]] = []  # (é subitem, linhas do texto)
    item_depth: int | None = None
    fence = None
    while index < len(lines):
        line = lines[index]
        if fence is None and line.strip() and _indent(line) <= depth:
            break
        index += 1
        if fence is not None:
            if _closes_fence(fence, line):
                fence = None
            continue
        if not line.strip():
            continue
        fence = _opens_fence(line)
        if fence is not None:
            continue
        item = ITEM_RE.match(line)
        if item is None:
            if items:
                items[-1][1].append(line.strip())
            continue
        width = _width(item.group("indent"))
        if item_depth is None:
            item_depth = width
        items.append((width > item_depth, [item.group("text").strip()]))
    for is_sub_item, pieces in items:
        text = " ".join(pieces)
        if not is_sub_item:
            _add_item(scope, text)
        elif CODE_RE.search(text):
            scope.warnings.append(
                f"subitem não é lido como caminho; ponha cada caminho num item logo abaixo do campo: {text}"
            )
    _warn_if_interrupted(scope, lines, index, depth)
    return index


def _warn_if_interrupted(scope: ScopeList, lines: list[str], index: int, depth: int) -> None:
    """Avisa quando uma linha de texto parou a lista e ainda há itens indentados depois dela."""
    if index >= len(lines) or ITEM_RE.match(lines[index]) or HEADING_RE.match(lines[index]):
        return
    following = next((line for line in lines[index + 1 :] if line.strip()), "")
    item = ITEM_RE.match(following)
    if item is not None and _width(item.group("indent")) > depth:
        scope.warnings.append(
            f"a lista parou na linha {index + 1} ({lines[index].strip()}); "
            "os itens indentados depois dela não foram lidos"
        )


def _quoted(items: list[str]) -> str:
    return ", ".join(f"'{item}'" for item in items)


def _title_key(text: str) -> str:
    return " ".join(_nfc(text).casefold().split())


def _title_matches(title: str, wanted: str) -> bool:
    """O título começa com o texto pedido, até o fim de uma palavra: 'Task 1' não pega 'Task 10'."""
    title, wanted = _title_key(title), _title_key(wanted)
    if not title.startswith(wanted):
        return False
    rest = title[len(wanted) :]
    return not rest or not rest[0].isalnum()


def _headings(lines: list[str]) -> list[tuple[int, int, str]]:
    """Os títulos com # fora dos blocos de código, como (linha, nível, texto)."""
    found = []
    fence = None
    for number, line in enumerate(lines):
        if fence is not None:
            if _closes_fence(fence, line):
                fence = None
            continue
        fence = _opens_fence(line)
        heading = None if fence is not None else HEADING_RE.match(line)
        if heading is not None:
            found.append((number, len(heading.group("level")), (heading.group("title") or "").strip()))
    return found


def select_sections(text: str, titles: list[str], story: str) -> str:
    """Deixa no texto só as seções pedidas.

    Uma seção vai do título até o título seguinte do mesmo nível ou acima. As
    outras linhas ficam em branco, para que os avisos citem a linha do arquivo.
    """
    lines = text.splitlines()
    headings = _headings(lines)
    keep = [False] * len(lines)
    for wanted in titles:
        if not _title_key(wanted):
            raise UsageError("--secao vazia; passe o começo do título da task ou da fase")
        matched = [position for position, (_, _, title) in enumerate(headings) if _title_matches(title, wanted)]
        # O título inteiro vale mesmo quando é o começo de outro, como 'Task 3' e 'Task 3.1'.
        exact = [position for position in matched if _title_key(headings[position][2]) == _title_key(wanted)]
        if len(exact) == 1:
            matched = exact
        if not matched:
            raise UsageError(f"nenhum título de {story} começa com '{wanted}'; o título é a linha que começa com #")
        if len(matched) > 1:
            found = ", ".join(f"'{headings[position][2]}' (linha {headings[position][0] + 1})" for position in matched)
            raise UsageError(
                f"'{wanted}' é o começo de mais de um título de {story}: {found}; "
                "passe um começo que só um deles tenha, e repita --secao para juntar seções"
            )
        position = matched[0]
        start, level, _ = headings[position]
        end = next((line for line, other, _ in headings[position + 1 :] if other <= level), len(lines))
        keep[start:end] = [True] * (end - start)
    return "\n".join(line if kept else "" for line, kept in zip(lines, keep))


def _looks_like_path(text: str) -> bool:
    """Um trecho sem espaço, com barra ou extensão, como src/a.py ou README.md."""
    text = text.strip().replace("\\", "/")
    return bool(text) and not any(char.isspace() for char in text) and ("/" in text or bool(EXTENSION_RE.search(text)))


def _add_item(scope: ScopeList, text: str) -> None:
    code = CODE_RE.search(text)
    if code is None:
        scope.warnings.append(f"item sem caminho entre crases, ignorado: {text}")
        return
    if any(_looks_like_path(other) for other in CODE_RE.findall(text)[1:]):
        scope.warnings.append(
            f"item com mais de um caminho entre crases, só o primeiro é lido; ponha um por item: {text}"
        )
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


def entry_matches(entry: str, path: str) -> bool:
    """Diz se o arquivo mudado (caminho a partir da raiz) é coberto pelo item da lista.

    Um item que termina em / é uma pasta e cobre a própria pasta (um submódulo,
    por exemplo) e tudo dentro dela. Um item sem curinga cobre o próprio
    caminho e o que fica abaixo dele, sem olhar o disco: arquivo e pasta não
    dividem o mesmo nome, e a pasta pode ter sido apagada no ramo. '*' não
    atravessa '/'; '**' cobre qualquer número de pastas e, no fim, o que vier
    abaixo.
    """
    entry, path = _nfc(entry), _nfc(path)
    is_folder = entry.endswith("/") or not has_wildcard(entry)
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


def check(
    story: str,
    base: str,
    repo: str | Path = ".",
    *,
    uncommitted: bool = False,
    sections: list[str] | None = None,
) -> Result:
    """Compara sem gravar nada. Erro de uso sobe como UsageError."""
    text = _read_story(story)
    sections = list(sections or [])
    if sections:
        text = select_sections(text, sections, story)
    scope = parse_scope_list(text)
    git = _git_executable()
    top = _toplevel(git, Path(repo))
    base_commit = _base_commit(git, top, base)
    changed = _changed_files(git, top, base_commit, uncommitted)
    result = Result(story, top, base, base_commit, uncommitted, scope, changed, sections)
    if not result.list_found:
        return result

    def covered(path: str) -> bool:
        return any(entry_matches(entry, path) for entry in scope.entries)

    result.in_list = [path for path in changed if covered(path)]
    result.outside = [path for path in changed if not covered(path)]
    result.untouched = [
        entry for entry in scope.entries if not any(entry_matches(entry, path) for path in changed)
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
        *([f"  Seções: {_quoted(result.sections)}"] if result.sections else []),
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
        "secoes": list(result.sections),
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
    parser.add_argument(
        "--secao",
        action="append",
        default=[],
        metavar="TÍTULO",
        help="lê só as listas da seção cujo título começa com este texto, até o título seguinte do mesmo nível ou acima; o texto precisa ser o começo de um título só, ou um título inteiro; repita a opção para mais de uma seção",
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


def _json_text(data: object, indent: int | None = 2) -> str:
    """O JSON com os acentos como estão.

    Um nome que não é UTF-8 válido chega do git com um substituto solto, que o
    UTF-8 não grava: ele sai escapado, como num JSON em ASCII.
    """
    text = json.dumps(data, indent=indent, ensure_ascii=False)
    return LONE_SURROGATE_RE.sub(lambda found: f"\\u{ord(found.group()):04x}", text) + "\n"


def _print_json(data: object, indent: int | None = 2) -> None:
    """Escreve o JSON em UTF-8, qualquer que seja a codificação do terminal, como a cp1252 de um console do Windows."""
    stream = sys.stdout
    if stream is None:
        return
    text = _json_text(data, indent)
    buffer = getattr(stream, "buffer", None)
    if buffer is None:
        stream.write(text)
        return
    stream.flush()
    buffer.write(text.encode("utf-8"))
    buffer.flush()


def _fail(message: str, as_json: bool, code: int = EXIT_ERROR) -> int:
    if as_json:
        _print_json({"versao": 1, "erro": message, "codigo_saida": code}, indent=None)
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
        result = check(args.story, args.base, args.repo, uncommitted=args.nao_commitados, sections=args.secao)
    except UsageError as exc:
        return _fail(str(exc), args.json)
    except KeyboardInterrupt:
        return _fail("interrompido com Ctrl-C; nada foi mudado", args.json, EXIT_INTERRUPTED)
    if args.json:
        _print_json(render_json(result))
    else:
        sys.stdout.write(render_text(result))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
