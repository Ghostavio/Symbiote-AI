#!/usr/bin/env python3
"""Instala o Symbiote-AI num projeto, com o plano primeiro.

A lista do que vai para o projeto fica em scripts/install-manifest.json.
Sem --aplicar, o script só mostra o plano: o que é novo, o que já existe
igual, o que está em conflito e o que fica para a fusão do processo
integrar. Com --aplicar, copia só os arquivos novos. Nunca sobrescreve,
nunca apaga e não atualiza um kit já instalado.

Usa só a biblioteca padrão e roda em Linux, macOS e Windows.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import fnmatch
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_REL = "scripts/install-manifest.json"
MANIFEST_VERSION = 1
MANIFEST_KEYS = ("install", "kit_only", "adapters", "merge")
CLASS_KEYS = ("install", "kit_only", "adapters")
ADAPTERS_DIR = "adapters"

EXIT_OK = 0
EXIT_PENDING = 1
EXIT_ERROR = 2
EXIT_MERGE = 3
EXIT_INTERRUPTED = 130

TEMP_PREFIX = ".install-kit-"

STATUS_NEW = "novo"
STATUS_SAME = "igual"
STATUS_CONFLICT = "conflito"
STATUS_MERGE = "fusao_pendente"
STATUS_BLOCKED = "bloqueado"
STATUSES = (STATUS_NEW, STATUS_SAME, STATUS_CONFLICT, STATUS_MERGE, STATUS_BLOCKED)

SKIPPED_DIR_NAMES = frozenset({".git", "__pycache__"})
SKIPPED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
# Fora de um checkout git, a lista vem das pastas do kit. Aí ficam de fora
# também as pastas de dependências e os nomes comuns de arquivo de segredo.
WALK_SKIPPED_DIR_NAMES = frozenset({"node_modules"})
WALK_SECRET_NAMES = frozenset({".dev.vars", ".envrc"})
WALK_SECRET_PATTERNS = ("*.pem", "credentials*.json")
# Num gancho do git, estas variáveis apontariam o git para outro repositório.
GIT_REDIRECT_VARS = frozenset(
    {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"}
)
LISTING_GIT = "git"
LISTING_FOLDERS = "pastas"
WILDCARD_CHARS = frozenset("*?[")
PACKAGE_MANIFEST_NAMES = frozenset(
    {
        "package.json",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
        "bun.lock",
        "bun.lockb",
        "deno.json",
        "deno.jsonc",
        "pyproject.toml",
        "requirements.txt",
        "setup.py",
        "setup.cfg",
        "Pipfile",
        "Pipfile.lock",
        "poetry.lock",
        "uv.lock",
        "go.mod",
        "go.sum",
        "Cargo.toml",
        "Cargo.lock",
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "Gemfile",
        "Gemfile.lock",
        "composer.json",
        "composer.lock",
        "mix.exs",
        "mix.lock",
        "Package.swift",
        "pubspec.yaml",
        "packages.config",
        "Directory.Packages.props",
    }
)
PACKAGE_MANIFEST_SUFFIXES = (".csproj", ".fsproj", ".vbproj", ".sln")
# No Windows, junction e link simbólico são pontos de reanálise cuja etiqueta
# tem este bit: eles apontam para outro caminho.
REPARSE_TAG_NAME_SURROGATE = 0x20000000

EPILOG = """\
Como funciona:
  Sem --aplicar, mostra o plano e não grava nada.
  Com --aplicar, copia só os arquivos novos. Nunca sobrescreve e nunca apaga.
  Não existe opção de forçar.

  O instalador não atualiza um kit já instalado: um arquivo que já existe
  nunca é trocado. Conflitos e fusões pendentes ficam para o processo
  integrar, com a sua aprovação. AGENTS.md, CLAUDE.md, GEMINI.md, as
  instruções do Copilot, as configurações das ferramentas e o .gitignore
  do projeto nunca são sobrescritos.

  A lista do que vai para o projeto fica em scripts/install-manifest.json.

Códigos de saída:
  0  sem conflito, bloqueio nem fusão pendente; no plano, pode haver arquivos novos a copiar
  1  há conflito ou arquivo bloqueado
  2  erro de uso ou destino recusado; nada foi gravado
  3  sem conflito, mas com fusão pendente
  130  interrompido com Ctrl-C; o resumo mostra o que já foi copiado
"""


class UsageError(Exception):
    """Erro de uso ou destino recusado. Nada é gravado."""


class ManifestError(Exception):
    """O manifesto de instalação do kit está ausente ou inválido."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class _Blocked(Exception):
    """Um caminho do destino não pode ser gravado com segurança."""


@dataclass(frozen=True)
class Manifest:
    install: tuple[str, ...]
    kit_only: tuple[str, ...]
    adapters: tuple[str, ...]
    merge: tuple[str, ...]


@dataclass
class Entry:
    path: str
    status: str
    reason: str = ""
    shipped: bool = True
    copied: bool = False


@dataclass
class Plan:
    kit_root: Path
    dest_root: Path
    adapters: list[str]
    available_adapters: list[str]
    entries: list[Entry] = field(default_factory=list)
    kit_only: list[str] = field(default_factory=list)
    listing: str = LISTING_GIT
    applied: bool = False
    interrupted: bool = False

    def counts(self) -> dict[str, int]:
        result = {status: 0 for status in STATUSES}
        for entry in self.entries:
            result[entry.status] += 1
        result["copiado"] = sum(1 for entry in self.entries if entry.copied)
        return result

    @property
    def exit_code(self) -> int:
        if self.interrupted:
            return EXIT_INTERRUPTED
        found = {entry.status for entry in self.entries}
        if STATUS_CONFLICT in found or STATUS_BLOCKED in found:
            return EXIT_PENDING
        if STATUS_MERGE in found:
            return EXIT_MERGE
        return EXIT_OK


@dataclass
class _KitScan:
    files: list[str]
    file_links: list[str]
    dir_links: list[str]
    listing: str


def is_env_file(name: str) -> bool:
    """Diz se o nome é de um arquivo .env (o modelo .env.example é a exceção)."""
    return name == ".env" or (name.startswith(".env.") and name != ".env.example")


def is_package_manifest(name: str) -> bool:
    return name in PACKAGE_MANIFEST_NAMES or name.endswith(PACKAGE_MANIFEST_SUFFIXES)


def pattern_problem(pattern: object, *, wildcards: bool = True) -> str | None:
    """Devolve o problema de uma entrada do manifesto, ou None se ela for válida."""
    if not isinstance(pattern, str) or not pattern.strip():
        return "precisa ser um caminho não vazio"
    segments = pattern.split("/")
    checks = (
        (pattern != pattern.strip(), "tem espaço no começo ou no fim"),
        ("\\" in pattern or ":" in pattern, "precisa usar barra normal (/) e não pode ter letra de unidade"),
        (pattern.startswith("/"), "precisa ser relativo à raiz do kit"),
        (any(s in ("", ".", "..") for s in segments), "tem trecho vazio, '.' ou '..'"),
        (".git" in segments, "não pode apontar para a pasta .git"),
        (segments == ["**"], "'**' sozinho cobriria o kit inteiro"),
        (
            "**" in segments[:-1] or any("**" in s and s != "**" for s in segments),
            "'**' só vale como último trecho",
        ),
        (
            not wildcards and any(char in WILDCARD_CHARS for char in pattern),
            "precisa ser um caminho exato, sem curingas",
        ),
    )
    return next((message for failed, message in checks if failed), None)


def _entry_problems(key: str, entry: str) -> list[str]:
    name = entry.rsplit("/", 1)[-1]
    first = entry.split("/", 1)[0]
    problems: list[str] = []
    if key == "install":
        if is_env_file(name):
            problems.append(f"install: '{entry}' é um arquivo .env e não pode ser instalado")
        if is_package_manifest(name):
            problems.append(f"install: '{entry}' é um manifesto de pacote e não pode ser instalado")
        if first == ADAPTERS_DIR:
            problems.append(f"install: '{entry}' fica em adapters/; adaptadores vão na lista adapters")
    if key == "adapters" and (first != ADAPTERS_DIR or len(entry.split("/")) < 4):
        problems.append(f"adapters: '{entry}' precisa ficar dentro de adapters/<categoria>/<id>/")
    return problems


def manifest_problems(data: object) -> list[str]:
    """Confere a estrutura do manifesto e devolve a lista de problemas."""
    if not isinstance(data, dict):
        return ["o manifesto precisa ser um objeto JSON"]
    problems: list[str] = []
    unknown = sorted(set(data) - {"version", "description", *MANIFEST_KEYS})
    if unknown:
        problems.append(f"chave desconhecida: {', '.join(unknown)}")
    if data.get("version") != MANIFEST_VERSION:
        problems.append(f"'version' precisa ser {MANIFEST_VERSION}")
    if "description" in data and not isinstance(data["description"], str):
        problems.append("'description' precisa ser um texto")
    owner: dict[str, str] = {}
    for key in MANIFEST_KEYS:
        entries = data.get(key)
        if isinstance(entries, list):
            problems.extend(_list_problems(key, entries, owner))
        else:
            problems.append(f"'{key}' precisa ser uma lista de caminhos")
    return problems


def _list_problems(key: str, entries: list[object], owner: dict[str, str]) -> list[str]:
    """Confere uma lista do manifesto; owner registra em que lista cada entrada já apareceu."""
    problems: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        problem = pattern_problem(entry, wildcards=key != "merge")
        if problem:
            problems.append(f"{key}: '{entry}' {problem}")
            continue
        if entry in seen:
            problems.append(f"{key}: '{entry}' aparece duas vezes")
        seen.add(entry)
        if key in CLASS_KEYS and entry in owner:
            problems.append(f"'{entry}' aparece em {owner[entry]} e em {key}")
        elif key in CLASS_KEYS:
            owner[entry] = key
        problems.extend(_entry_problems(key, entry))
    return problems


def load_manifest(kit_root: Path) -> Manifest:
    path = Path(kit_root) / MANIFEST_REL
    if _is_link(path) or not path.is_file():
        raise ManifestError([f"{MANIFEST_REL} não encontrado em {kit_root}"])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ManifestError([f"não foi possível ler o manifesto ({exc})"]) from exc
    problems = manifest_problems(data)
    if problems:
        raise ManifestError(problems)
    return Manifest(*(tuple(data[key]) for key in MANIFEST_KEYS))


def match(pattern: str, rel: str) -> bool:
    """Compara trecho a trecho. '*' não atravessa '/'; '**' no fim cobre o que vier abaixo."""
    wanted = pattern.split("/")
    parts = rel.split("/")
    if wanted[-1] == "**":
        wanted = wanted[:-1]
        if len(parts) <= len(wanted):
            return False
        parts = parts[: len(wanted)]
    elif len(parts) != len(wanted):
        return False
    return all(fnmatch.fnmatchcase(part, want) for part, want in zip(parts, wanted))


def may_match_below(pattern: str, rel_dir: str) -> bool:
    """Diz se algum arquivo dentro da pasta rel_dir pode casar com o padrão."""
    wanted = pattern.split("/")
    parts = rel_dir.split("/")
    if wanted[-1] == "**":
        wanted = wanted[:-1]
    elif len(parts) >= len(wanted):
        return False
    return all(fnmatch.fnmatchcase(part, want) for part, want in zip(parts, wanted))


def classes_of(rel: str, manifest: Manifest) -> list[str]:
    """Devolve as listas (install, kit_only, adapters) que cobrem o arquivo."""
    return [key for key in CLASS_KEYS if any(match(p, rel) for p in getattr(manifest, key))]


def adapter_of(rel: str) -> str | None:
    parts = rel.split("/")
    if len(parts) >= 4 and parts[0] == ADAPTERS_DIR:
        return f"{parts[1]}/{parts[2]}"
    return None


def _stat_is_link(st: os.stat_result) -> bool:
    """Diz se o lstat é de um link simbólico ou, no Windows, de uma junction.

    No Windows, a junction não aparece como link no st_mode, e o Path.is_junction
    só existe a partir do Python 3.12. O lstat marca as duas como ponto de
    reanálise, e a etiqueta diz se ele aponta para outro caminho. Sem a etiqueta,
    o ponto de reanálise conta como link.
    """
    if stat.S_ISLNK(st.st_mode):
        return True
    if not getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    tag = getattr(st, "st_reparse_tag", None)
    return tag is None or bool(tag & REPARSE_TAG_NAME_SURROGATE)


def _probe(path: Path) -> str:
    """Olha o caminho sem seguir links: absent, link, dir, file ou other.

    Um erro de leitura que não seja "não existe" sobe como OSError.
    """
    try:
        st = os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "absent"
    if _stat_is_link(st):
        return "link"
    if stat.S_ISDIR(st.st_mode):
        return "dir"
    if stat.S_ISREG(st.st_mode):
        return "file"
    return "other"


def _is_link(path: Path) -> bool:
    try:
        return _probe(path) == "link"
    except OSError:
        return False


def _reason(exc: OSError) -> str:
    return exc.strerror or str(exc)


def _git_files(root: Path) -> list[str] | None:
    """Os arquivos rastreados pelo git, ou None quando a pasta não é um checkout git."""
    git = shutil.which("git")
    if git is None or not os.path.lexists(root / ".git"):
        return None
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    try:
        result = subprocess.run(
            [git, "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            check=False,
            timeout=60,
            env=env,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    names = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    return sorted(name for name in names if name)


def _walk_files(root: Path) -> list[str]:
    """Os arquivos das pastas, sem entrar em link; uma pasta que é link entra como caminho."""
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        rel_base = base.relative_to(root).as_posix()
        prefix = "" if rel_base == "." else rel_base + "/"
        kept: list[str] = []
        for name in sorted(dirnames):
            if name in SKIPPED_DIR_NAMES or name in WALK_SKIPPED_DIR_NAMES:
                continue
            if _is_link(base / name):
                found.append(prefix + name)
            else:
                kept.append(name)
        dirnames[:] = kept
        found.extend(
            prefix + name
            for name in filenames
            if name not in SKIPPED_FILE_NAMES and not name.endswith(".pyc")
        )
    return sorted(found)


def kit_files(kit_root: Path) -> tuple[list[str], str]:
    """Lista os arquivos do kit e diz de onde a lista veio.

    Num checkout git, valem os arquivos rastreados (LISTING_GIT). Fora do git,
    por exemplo num kit baixado em zip, a lista vem das pastas (LISTING_FOLDERS).
    O validate-kit.py usa a mesma lista para conferir a classificação.
    """
    tracked = _git_files(Path(kit_root))
    if tracked is not None:
        return tracked, LISTING_GIT
    return _walk_files(Path(kit_root)), LISTING_FOLDERS


def _skipped_file(name: str, listing: str) -> bool:
    if name in SKIPPED_FILE_NAMES or is_env_file(name):
        return True
    if listing == LISTING_GIT:
        return False
    return name in WALK_SECRET_NAMES or any(fnmatch.fnmatchcase(name, p) for p in WALK_SECRET_PATTERNS)


def _link_prefix(root: Path, parts: list[str], cache: dict[str, bool]) -> str | None:
    """Devolve a primeira pasta do caminho que é link, ou None."""
    for index in range(1, len(parts) + 1):
        rel = "/".join(parts[:index])
        if rel not in cache:
            cache[rel] = _is_link(root.joinpath(*parts[:index]))
        if cache[rel]:
            return rel
    return None


def _scan_kit(kit_root: Path, manifest: Manifest) -> _KitScan:
    names, listing = kit_files(kit_root)
    patterns = [p for key in CLASS_KEYS for p in getattr(manifest, key)]
    scan = _KitScan([], [], [], listing)
    links: dict[str, bool] = {}
    skipped_dirs = SKIPPED_DIR_NAMES if listing == LISTING_GIT else SKIPPED_DIR_NAMES | WALK_SKIPPED_DIR_NAMES
    for rel in names:
        parts = rel.split("/")
        if any(part in skipped_dirs for part in parts[:-1]) or _skipped_file(parts[-1], listing):
            continue
        exact = any(match(p, rel) for p in patterns)
        if not exact and not any(may_match_below(p, rel) for p in patterns):
            continue
        prefix = _link_prefix(kit_root, parts[:-1], links)
        if prefix is not None:
            if prefix not in scan.dir_links:
                scan.dir_links.append(prefix)
            continue
        try:
            kind = _probe(kit_root.joinpath(*parts))
        except OSError:
            kind = "file"  # o plano tenta ler o arquivo e o bloqueia com o motivo
        if kind == "link":
            (scan.file_links if exact else scan.dir_links).append(rel)
        elif kind == "file" and exact:
            scan.files.append(rel)
    return scan


def _adapters_in(scan: _KitScan) -> list[str]:
    """Os adaptadores do kit: as pastas adapters/<categoria>/<id>/ com adapter.json."""
    found = set()
    for rel in scan.files:
        parts = rel.split("/")
        if len(parts) == 4 and parts[0] == ADAPTERS_DIR and parts[3] == "adapter.json":
            found.add(f"{parts[1]}/{parts[2]}")
    return sorted(found)


def normalize_adapters(raw_list: list[str], available: list[str]) -> list[str]:
    chosen: list[str] = []
    for raw in raw_list:
        value = raw.strip().replace("\\", "/")
        if value.startswith(ADAPTERS_DIR + "/"):
            value = value[len(ADAPTERS_DIR) + 1 :]
        value = value.rstrip("/")
        if value not in available:
            listing = ", ".join(available) or "nenhum"
            raise UsageError(
                f"adaptador desconhecido: '{raw}'. Use <categoria>/<id>, um destes: {listing}"
            )
        if value not in chosen:
            chosen.append(value)
    return chosen


def _same_or_inside(path: Path, base: Path) -> bool:
    for candidate in (path, *path.parents):
        try:
            if candidate.exists() and os.path.samefile(candidate, base):
                return True
        except OSError:
            continue
    return False


def check_destination(raw: str | Path, kit_root: Path) -> Path:
    path = Path(raw).expanduser()
    try:
        info = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        raise UsageError(f"o destino não existe: {raw}") from None
    except OSError as exc:
        raise UsageError(f"não foi possível ler o destino {raw}: {_reason(exc)}") from None
    if not stat.S_ISDIR(info.st_mode):
        raise UsageError(f"o destino não é uma pasta: {raw}")
    dest = path.resolve()
    if _same_or_inside(dest, kit_root):
        raise UsageError(
            "o destino é o próprio kit ou uma pasta dentro dele; indique a pasta do projeto"
        )
    if ".git" in dest.parts:
        raise UsageError("o destino fica dentro de uma pasta .git; indique a pasta do projeto")
    return dest


def _inspect(dest_root: Path, rel: str, kit_root: Path) -> tuple[str, str]:
    """Olha o caminho no destino sem seguir links: absent, file, link ou blocked."""
    parts = rel.split("/")
    if ".git" in parts:
        return "blocked", "fica dentro de uma pasta .git"
    if _same_or_inside(dest_root.joinpath(*parts), kit_root):
        return "blocked", "fica dentro da pasta do kit"
    current = dest_root
    for index, part in enumerate(parts):
        current = current / part
        shown = "/".join(parts[: index + 1])
        last = index == len(parts) - 1
        try:
            kind = _probe(current)
        except OSError as exc:
            return "blocked", f"não foi possível ler {shown}: {_reason(exc)}"
        if kind == "absent":
            return "absent", ""
        if kind == "link":
            if last:
                return "link", "é um link simbólico"
            return "blocked", f"o caminho passa pelo link simbólico {shown}"
        if last:
            if kind == "file":
                return "file", ""
            return "blocked", "já existe com esse nome algo que não é um arquivo"
        if kind != "dir":
            return "blocked", f"{shown} existe e não é uma pasta"
    return "absent", ""


def _merge_reason(rel: str, *, shipped: bool) -> str:
    if rel == ".gitignore":
        return "o .gitignore é do projeto; confira se ele ignora .env e .env.*, mantendo !.env.example"
    if shipped:
        return "o projeto já tem este arquivo; o integrar funde com a versão do kit, com a sua aprovação"
    return "o kit não traz este arquivo; o integrar decide com você como ligá-lo aos processos do kit"


def _plan_file(kit_root: Path, dest_root: Path, rel: str, manifest: Manifest) -> Entry:
    if is_package_manifest(rel.rsplit("/", 1)[-1]):
        return Entry(rel, STATUS_BLOCKED, "manifesto de pacote: o instalador não mexe nesses arquivos")
    try:
        source = (kit_root / rel).read_bytes()
    except OSError as exc:
        return Entry(rel, STATUS_BLOCKED, f"não foi possível ler o arquivo do kit: {_reason(exc)}")
    kind, reason = _inspect(dest_root, rel, kit_root)
    is_merge = rel in manifest.merge
    if kind == "absent":
        return Entry(rel, STATUS_NEW)
    if kind == "blocked":
        return Entry(rel, STATUS_BLOCKED, reason)
    if kind == "link":
        if is_merge:
            return Entry(
                rel,
                STATUS_MERGE,
                "o projeto já tem este caminho, como link simbólico; o instalador não segue links",
            )
        return Entry(rel, STATUS_BLOCKED, "o projeto tem um link simbólico aqui; o instalador não segue links")
    try:
        target = dest_root / rel
        same = target.stat().st_size == len(source) and target.read_bytes() == source
    except OSError as exc:
        return Entry(rel, STATUS_BLOCKED, f"não foi possível ler o arquivo do projeto: {_reason(exc)}")
    if same:
        return Entry(rel, STATUS_SAME)
    if is_merge:
        return Entry(rel, STATUS_MERGE, _merge_reason(rel, shipped=True))
    return Entry(
        rel,
        STATUS_CONFLICT,
        "existe com conteúdo diferente e fica como está; compare com o arquivo do kit e decida no plano do integrar",
    )


def _display_pattern(pattern: str) -> str:
    if pattern.endswith(("/**", "/*")):
        return pattern.rsplit("/", 1)[0] + "/"
    return pattern


def _wanted(rel: str, manifest: Manifest, chosen: list[str]) -> bool:
    classes = classes_of(rel, manifest)
    if classes == ["install"]:
        return True
    return classes == ["adapters"] and adapter_of(rel) in chosen


def _link_entries(scan: _KitScan, manifest: Manifest, chosen: list[str]) -> list[Entry]:
    entries = [
        Entry(rel, STATUS_BLOCKED, "o arquivo do kit é um link simbólico e não é copiado")
        for rel in scan.file_links
        if _wanted(rel, manifest, chosen)
    ]
    for rel in scan.dir_links:
        installs = any(may_match_below(p, rel) for p in manifest.install)
        if installs or adapter_of(rel + "/x") in chosen:
            entries.append(
                Entry(rel + "/", STATUS_BLOCKED, "a pasta do kit é um link simbólico; nada dentro dela é copiado")
            )
    return entries


def _merge_only_entries(dest: Path, kit_root: Path, manifest: Manifest, planned: set[str]) -> list[Entry]:
    """Arquivos de fusão que o kit não traz, mas que o projeto já tem."""
    entries: list[Entry] = []
    for rel in manifest.merge:
        if rel in planned:
            continue
        kind, reason = _inspect(dest, rel, kit_root)
        if kind in ("file", "link"):
            entries.append(Entry(rel, STATUS_MERGE, _merge_reason(rel, shipped=False), shipped=False))
        elif kind == "blocked":
            entries.append(Entry(rel, STATUS_BLOCKED, reason, shipped=False))
    return entries


def _kit_only_shown(files: list[str], manifest: Manifest) -> list[str]:
    shown = {
        pattern
        for rel in files
        if classes_of(rel, manifest) == ["kit_only"]
        for pattern in manifest.kit_only
        if match(pattern, rel)
    }
    return [_display_pattern(p) for p in manifest.kit_only if p in shown]


def build_plan(kit_root: Path, dest_root: str | Path, adapters: list[str] | tuple[str, ...] = ()) -> Plan:
    """Monta o plano sem gravar nada."""
    kit_root = Path(kit_root).resolve()
    manifest = load_manifest(kit_root)
    dest = check_destination(dest_root, kit_root)
    scan = _scan_kit(kit_root, manifest)
    available = _adapters_in(scan)
    chosen = normalize_adapters(list(adapters), available)
    selected = [rel for rel in scan.files if _wanted(rel, manifest, chosen)]
    entries = [_plan_file(kit_root, dest, rel, manifest) for rel in selected]
    entries += _link_entries(scan, manifest, chosen)
    planned = {entry.path for entry in entries}
    entries += _merge_only_entries(dest, kit_root, manifest, planned)
    entries.sort(key=lambda entry: entry.path)
    kit_only = _kit_only_shown(scan.files, manifest)
    return Plan(kit_root, dest, chosen, available, entries, kit_only, scan.listing)


def _write_new_file(src: Path, dest_root: Path, rel: str) -> None:
    parts = rel.split("/")
    if ".git" in parts:
        raise _Blocked("fica dentro de uma pasta .git")
    if _is_link(src):
        raise _Blocked("o arquivo do kit é um link simbólico")
    try:
        data = src.read_bytes()
    except OSError as exc:
        raise _Blocked(f"não foi possível ler o arquivo do kit: {_reason(exc)}") from exc
    parent = _make_parents(dest_root, parts[:-1])
    _publish(src, data, parent / parts[-1])


def _make_parents(dest_root: Path, parts: list[str]) -> Path:
    """Cria as pastas do caminho sem seguir links e devolve a última."""
    current = dest_root
    for index, part in enumerate(parts):
        current = current / part
        shown = "/".join(parts[: index + 1])
        kind = _probe(current)
        if kind == "absent":
            try:
                current.mkdir()
                continue
            except FileExistsError:
                kind = _probe(current)
        if kind == "link":
            raise _Blocked(f"o caminho passa pelo link simbólico {shown}")
        if kind != "dir":
            raise _Blocked(f"{shown} existe e não é uma pasta")
    return current


def _publish(src: Path, data: bytes, target: Path) -> None:
    """Grava num temporário da mesma pasta e publica com um link, que nunca sobrescreve.

    Assim o arquivo aparece inteiro ou não aparece, mesmo que o processo morra
    no meio da cópia. O fsync leva o conteúdo ao disco antes de o nome aparecer.
    Num sistema de arquivos sem esse tipo de link, publica com uma troca de nome
    que também falha se o destino existir, ou bloqueia o arquivo (_write_exclusive).
    """
    descriptor, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    try:
        with open(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        shutil.copymode(src, temporary)
        try:
            os.link(temporary, target)
        except FileExistsError:
            raise
        except OSError:
            _write_exclusive(temporary, target)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)


def _write_exclusive(temporary: Path, target: Path) -> None:
    """Publica o temporário sem hard link: troca de nome que falha se o destino existir.

    Gravar direto no destino deixaria um arquivo vazio ou parcial se o processo
    morresse no meio, e conferir se o destino existe antes de um os.rename comum
    abriria uma janela em que ele seria sobrescrito. Por isso, onde o sistema não
    oferece a troca de nome sem substituir, o arquivo fica bloqueado.
    """
    try:
        _rename_no_replace(temporary, target)
    except FileExistsError:
        raise
    except OSError as exc:
        if exc.errno not in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
        raise _Blocked(
            "o sistema de arquivos do projeto não aceita hard link nem troca de nome que recuse "
            "sobrescrever, e sem um dos dois a cópia poderia ficar pela metade se fosse interrompida; "
            "copie este arquivo do kit à mão ou instale com o projeto num disco que aceite hard link, "
            "como APFS, ext4 ou NTFS"
        ) from exc


def _rename_no_replace(old: Path, new: Path) -> None:
    """Troca o nome de old para new; sobe FileExistsError se new existir, mesmo link pendente.

    No Windows, o os.rename já falha quando o destino existe. No macOS e no Linux,
    ele substitui o destino, e a troca sem substituir só existe na libc:
    renamex_np com RENAME_EXCL (macOS 10.12) e renameat2 com RENAME_NOREPLACE
    (Linux 3.15, glibc 2.28). Onde ela falta, sobe OSError com ENOTSUP; o
    sistema de arquivos que não a aceita responde ENOTSUP (exFAT no macOS) ou
    EINVAL (Linux).
    """
    if os.name == "nt":
        os.rename(old, new)
        return
    missing = "troca de nome sem substituir indisponível"
    if sys.platform not in ("darwin", "linux"):
        raise OSError(errno.ENOTSUP, missing, os.fspath(new))
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        native = libc.renamex_np if sys.platform == "darwin" else libc.renameat2
    except (ImportError, OSError, AttributeError) as exc:
        raise OSError(errno.ENOTSUP, missing, os.fspath(new)) from exc
    if sys.platform == "darwin":
        native.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        arguments = (os.fsencode(old), os.fsencode(new), 0x4)  # RENAME_EXCL, de sys/stdio.h
    else:
        native.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        # AT_FDCWD (-100) e RENAME_NOREPLACE (1), de fcntl.h e linux/fs.h
        arguments = (-100, os.fsencode(old), -100, os.fsencode(new), 1)
    if native(*arguments) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), os.fspath(new))


def apply_plan(plan: Plan) -> Plan:
    """Copia só os arquivos novos do plano. Nunca sobrescreve e nunca apaga."""
    for entry in plan.entries:
        if entry.status != STATUS_NEW or entry.copied:
            continue
        try:
            _write_new_file(plan.kit_root / entry.path, plan.dest_root, entry.path)
        except FileExistsError:
            entry.status = STATUS_BLOCKED
            entry.reason = "passou a existir durante a instalação e ficou como estava"
        except _Blocked as exc:
            entry.status = STATUS_BLOCKED
            entry.reason = str(exc)
        except OSError as exc:
            entry.status = STATUS_BLOCKED
            entry.reason = f"falha ao gravar: {_reason(exc)}"
        else:
            entry.copied = True
    plan.applied = True
    return plan


def _section(lines: list[str], title: str, mark: str, entries: list[Entry], *, reasons: bool) -> None:
    if not entries:
        return
    lines.extend(["", title])
    for entry in entries:
        suffix = f" ({entry.reason})" if reasons and entry.reason else ""
        lines.append(f"  {mark} {entry.path}{suffix}")


def render_text(plan: Plan) -> str:
    lines = ["Instalação do Symbiote-AI" if plan.applied else "Plano de instalação do Symbiote-AI"]
    lines.append(f"  Kit: {plan.kit_root}")
    lines.append(f"  Destino: {plan.dest_root}")
    lines.append(f"  Adaptadores: {', '.join(plan.adapters) or 'nenhum'}")
    others = [a for a in plan.available_adapters if a not in plan.adapters]
    if others:
        lines.append(f"  Outros adaptadores (--adaptador <categoria>/<id>): {', '.join(others)}")
    if plan.listing == LISTING_FOLDERS:
        lines.extend(
            [
                "",
                "Aviso: o kit não é um checkout git, ou o git não respondeu. A lista veio das pastas do kit,",
                "  e um arquivo deixado nelas que não é do kit também entra. Ficam de fora .env, .dev.vars,",
                "  .envrc, *.pem, credentials*.json e node_modules/. Confira os arquivos novos antes de aplicar.",
            ]
        )

    def group(status: str) -> list[Entry]:
        return [entry for entry in plan.entries if entry.status == status]

    if plan.applied:
        copied = [entry for entry in group(STATUS_NEW) if entry.copied]
        _section(lines, f"Copiados ({len(copied)}):", "+", copied, reasons=False)
        if plan.interrupted:
            left = [entry for entry in group(STATUS_NEW) if not entry.copied]
            _section(lines, f"Não copiados, por causa da interrupção ({len(left)}):", "-", left, reasons=False)
    else:
        new = group(STATUS_NEW)
        _section(lines, f"Novos ({len(new)}), copiados só com --aplicar:", "+", new, reasons=False)
    same = group(STATUS_SAME)
    _section(lines, f"Iguais ({len(same)}), nada a fazer:", "=", same, reasons=False)
    conflicts = group(STATUS_CONFLICT)
    _section(
        lines,
        f"Conflitos ({len(conflicts)}), existem com conteúdo diferente e ficam como estão:",
        "!",
        conflicts,
        reasons=False,
    )
    if conflicts:
        lines.append("  Compare cada um com o arquivo do kit e decida no plano do integrar.")
        lines.append("  O instalador não sobrescreve e não atualiza um kit já instalado.")
    merges = group(STATUS_MERGE)
    _section(
        lines,
        f"Fusões pendentes ({len(merges)}), ficam como estão para o integrar fundir com a sua aprovação:",
        "~",
        merges,
        reasons=True,
    )
    blocked = group(STATUS_BLOCKED)
    _section(lines, f"Bloqueados ({len(blocked)}), nada foi gravado neles:", "x", blocked, reasons=True)

    if plan.kit_only:
        lines.extend(["", "Ficam só no kit e não são instalados: " + ", ".join(plan.kit_only) + "."])
    if any(e.path.endswith(".env.example") and e.status in (STATUS_NEW, STATUS_SAME) for e in plan.entries):
        lines.append(
            "Segredos: o kit traz arquivos .env.example. Antes de criar um .env, "
            "confira se o .gitignore do projeto o ignora."
        )
    counts = plan.counts()
    first = f"copiados {counts['copiado']}" if plan.applied else f"novos {counts[STATUS_NEW]}"
    lines.extend(
        [
            "",
            f"Resumo: {first}, iguais {counts[STATUS_SAME]}, conflitos {counts[STATUS_CONFLICT]}, "
            f"fusões pendentes {counts[STATUS_MERGE]}, bloqueados {counts[STATUS_BLOCKED]}.",
        ]
    )
    if plan.interrupted:
        lines.append(
            "Interrompido com Ctrl-C: a cópia parou no meio, e cada arquivo copiado está inteiro. "
            "Rode de novo com --aplicar para copiar o resto; o que já foi copiado aparece como igual."
        )
    if plan.applied:
        lines.append("Nenhum arquivo que já existia foi alterado ou apagado.")
    else:
        lines.append("Nada foi gravado. Para copiar só os arquivos novos, rode de novo com --aplicar.")
    return "\n".join(lines) + "\n"


def render_json(plan: Plan) -> dict:
    return {
        "versao": 1,
        "modo": "aplicar" if plan.applied else "plano",
        "kit": str(plan.kit_root),
        "destino": str(plan.dest_root),
        "adaptadores": list(plan.adapters),
        "adaptadores_disponiveis": list(plan.available_adapters),
        "lista_do_kit": plan.listing,
        "arquivos": [
            {
                "caminho": entry.path,
                "situacao": entry.status,
                "copiado": entry.copied,
                "kit_traz": entry.shipped,
                "motivo": entry.reason,
            }
            for entry in plan.entries
        ],
        "contagem": plan.counts(),
        "so_no_kit": list(plan.kit_only),
        "interrompido": plan.interrupted,
        "codigo_saida": plan.exit_code,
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
        prog="install-kit.py",
        description=(
            "Instala o Symbiote-AI num projeto. Sem --aplicar, só mostra o plano "
            "e não grava nada."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("destino", help="pasta do projeto, que precisa existir")
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="copia só os arquivos novos; nunca sobrescreve e nunca apaga",
    )
    parser.add_argument(
        "--adaptador",
        action="append",
        default=[],
        metavar="CATEGORIA/ID",
        help="inclui um adaptador de adapters/ (ex.: stacks/react); repita para mais de um; o padrão é nenhum",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="saída estruturada, para scripts e agentes",
    )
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
        print(json.dumps({"versao": 1, "erro": message, "codigo_saida": code}))
    print(f"Erro: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None, *, kit_root: Path | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    _prepare_output()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        parser.print_usage(sys.stderr)
        return _fail(f"uso inválido ({exc}); veja --help", _wants_json(argv))
    kit = Path(kit_root) if kit_root is not None else Path(__file__).resolve().parents[1]
    try:
        plan = build_plan(kit, args.destino, args.adaptador)
    except UsageError as exc:
        return _fail(str(exc), args.json)
    except ManifestError as exc:
        return _fail(f"o manifesto {MANIFEST_REL} do kit é inválido: {exc}", args.json)
    except OSError as exc:
        where = f" {exc.filename}" if exc.filename else ""
        return _fail(f"não foi possível ler{where}: {_reason(exc)}", args.json)
    except KeyboardInterrupt:
        return _fail("interrompido com Ctrl-C antes de gravar; nada foi gravado", args.json, EXIT_INTERRUPTED)
    if args.aplicar:
        try:
            apply_plan(plan)
        except KeyboardInterrupt:
            plan.applied = True
            plan.interrupted = True
    if args.json:
        print(json.dumps(render_json(plan), indent=2))
    else:
        sys.stdout.write(render_text(plan))
    return plan.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
