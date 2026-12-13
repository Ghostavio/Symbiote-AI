#!/usr/bin/env python3
"""Instala o Symbiote-AI num projeto, com o plano primeiro.

A lista do que vai para o projeto fica em scripts/install-manifest.json.
Sem --aplicar, o script só mostra o plano: o que é novo, o que já existe
igual, o que está em conflito e o que fica para a fusão do processo
integrar. Com --aplicar, copia só os arquivos novos e grava no projeto o
registro de instalação (.symbiote-ai/instalacao.json), com o hash de cada
arquivo que o kit instalou. Fora o registro, nunca troca um arquivo que já
existe, e nunca apaga.

Com --atualizar, o plano mostra também os arquivos que o projeto não mexeu e
que mudaram no kit, e o --aplicar os troca. O arquivo intocado se prova pelo
registro, conferido com o histórico do git do kit, ou, sem ele, por uma
versão que o kit já publicou, lida nesse histórico, só para leitura. Num kit
sem histórico, o registro sozinho só troca um arquivo com
--confiar-no-registro. Um arquivo que o projeto mexeu nunca é trocado.

O registro vem do projeto e é lido como entrada não confiável: um registro
ilegível, de formato mais novo ou com caminho que sai do projeto é um erro,
e nada é gravado.

Usa só a biblioteca padrão e roda em Linux, macOS e Windows.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import fnmatch
import hashlib
import json
import os
import re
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

# O registro do que o instalador gravou no projeto. Fica numa pasta com o nome
# do kit, fora das pastas das ferramentas de IA e de qualquer lista do kit.
RECORD_DIR = ".symbiote-ai"
RECORD_NAME = "instalacao.json"
RECORD_REL = f"{RECORD_DIR}/{RECORD_NAME}"
RECORD_FORMAT = 1
RECORD_MAX_BYTES = 4 * 1024 * 1024
# O kit de uma aplicação que não pôde ser conferida com o commit do registro, como
# um kit sem histórico. Opcional: o registro sem ela continua valendo.
RECORD_UNCHECKED_KEY = "kit_nao_conferido"
RECORD_KEYS = ("formato", "descricao", "kit", RECORD_UNCHECKED_KEY, "adaptadores", "arquivos")
RECORD_REQUIRED = ("formato", "kit", "adaptadores", "arquivos")
RECORD_KIT_KEYS = ("versao", "commit")
RECORD_DESCRIPTION = (
    "Registro do que o instalador do Symbiote-AI (scripts/install-kit.py do kit) gravou neste projeto: "
    "o hash SHA-256 de cada arquivo como o kit o instalou (num arquivo de texto, com o fim de linha CRLF "
    "lido como LF), os adaptadores escolhidos e a versão do kit. Versione este arquivo com o projeto e não "
    "o edite à mão: o instalador o usa para saber o que já instalou e o que o projeto mexeu."
)
HASH_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"[0-9a-f]{7,64}")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Os substitutos que o Python usa para os bytes de um nome que não é UTF-8.
LONE_SURROGATE_RE = re.compile(f"[{chr(0xD800)}-{chr(0xDFFF)}]")
GIT_SHORT_NAME_RE = re.compile(r"git~[1-9][0-9]*")
# Nomes que o Windows reserva para dispositivos, com ou sem extensão, em
# maiúsculas ou minúsculas; os dígitos incluem o 1, o 2 e o 3 sobrescritos.
WINDOWS_DEVICE_DIGITS = "0123456789" + chr(0xB9) + chr(0xB2) + chr(0xB3)
WINDOWS_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{prefix}{digit}" for prefix in ("com", "lpt") for digit in WINDOWS_DEVICE_DIGITS}
)
# Fora a barra invertida e os dois pontos, que têm mensagem própria.
WINDOWS_FORBIDDEN_CHARS = frozenset('<>"|?*')
MAX_LABEL = 200
MAX_PROBLEMS_SHOWN = 10
READ_CHUNK = 1024 * 1024

EXIT_OK = 0
EXIT_PENDING = 1
EXIT_ERROR = 2
EXIT_MERGE = 3
EXIT_INTERRUPTED = 130

TEMP_PREFIX = ".install-kit-"

STATUS_NEW = "novo"
STATUS_UPDATABLE = "atualizavel"
STATUS_SAME = "igual"
STATUS_CUSTOMIZED = "personalizado"
STATUS_CONFLICT = "conflito"
STATUS_MERGE = "fusao_pendente"
STATUS_REMOVED = "removido_pelo_projeto"
STATUS_LEFT = "saiu_do_kit"
STATUS_BLOCKED = "bloqueado"
STATUSES = (
    STATUS_NEW,
    STATUS_UPDATABLE,
    STATUS_SAME,
    STATUS_CUSTOMIZED,
    STATUS_CONFLICT,
    STATUS_MERGE,
    STATUS_REMOVED,
    STATUS_LEFT,
    STATUS_BLOCKED,
)

ADAPTERS_FROM_RECORD = "registro"
ADAPTERS_FROM_OPTION = "opcao"
ADAPTERS_DEFAULT = "padrao"

# O histórico do git do kit, que prova o arquivo intocado num projeto sem registro.
HISTORY_UNUSED = "nao_consultado"
HISTORY_OK = "disponivel"
HISTORY_NO_GIT = "sem_git"
HISTORY_SHALLOW = "raso"
HISTORY_PARTIAL = "parcial"
HISTORY_EMPTY = "sem_commit"
HISTORY_FAILED = "falhou"
HISTORY_TEXT = {
    HISTORY_NO_GIT: "o kit não é um checkout git, como um kit baixado em zip",
    HISTORY_SHALLOW: "o clone do kit é raso, com o histórico cortado",
    HISTORY_PARTIAL: "o clone do kit é parcial, sem todos os arquivos das versões antigas",
    HISTORY_EMPTY: "o kit ainda não tem commit",
    HISTORY_FAILED: "o git não conseguiu ler o histórico do kit",
}
# O kit não tem histórico. "falhou" fica de fora: ali o histórico pode existir,
# e a opção que aceita o registro sozinho não vale.
HISTORY_ABSENT = frozenset({HISTORY_NO_GIT, HISTORY_SHALLOW, HISTORY_PARTIAL, HISTORY_EMPTY})
TRUST_OPTION = "--confiar-no-registro"

# O kit que atualiza diante do commit do kit que gravou o registro.
RELATION_UNUSED = "nao_consultado"
RELATION_SAME = "mesmo_commit"
RELATION_NEWER = "mais_novo"
RELATION_OLDER = "mais_antigo_ou_outro_ramo"
RELATION_UNKNOWN = "desconhecido"

REMOVED_REASON = "o registro diz que o kit já instalou este arquivo, e o projeto o tirou; o instalador não o traz de volta"
REMOVED_ADAPTER_REASON = (
    "o registro diz que o kit já instalou este arquivo do adaptador, e o projeto o tirou; o instalador não o traz "
    "de volta enquanto o adaptador estiver no registro"
)
CUSTOMIZED_REASON = "o projeto mexeu, e o kit não mudou este arquivo desde a instalação; fica como está"
CONFLICT_REASON = (
    "existe com conteúdo diferente e fica como está; compare com o arquivo do kit e decida no plano do integrar"
)
NO_RECORD_NEW_REASON = (
    "sem registro, o instalador não sabe se o projeto apagou este arquivo de propósito; confira antes de aplicar"
)
KIT_NEWER = "o kit tem versão nova"
KIT_OTHER = "o kit tem versão diferente"
KIT_BEHIND = "o commit do kit que gravou o registro não está no histórico deste kit, que é mais antigo ou de outro ramo"
KEPT_FOR_BEHIND = "fica como está: use um kit que tenha esse commit"
BLOCKED_KIT_BEHIND = f"{KIT_BEHIND}; nada deste kit é copiado: use um kit que tenha esse commit"
MERGE_KIT_BEHIND = (
    f"o projeto já tem este arquivo, e {KIT_BEHIND}; não funda nada deste kit: use um kit que tenha esse commit"
)
CONFLICT_UNRECORDED_KIT_BEHIND = f"o registro não cita este arquivo, e {KIT_BEHIND}; {KEPT_FOR_BEHIND}"
BY_RECORD = "o projeto não mexeu, como prova o registro de instalação"
RECORD_UNCHECKED = "que não pôde ser conferido com o histórico do kit"
UPDATABLE_BY_HISTORY = (
    "o projeto não mexeu, como prova uma versão que o kit já publicou, lida no histórico do kit, "
    f"e {KIT_NEWER}"
)
MERGE_BY_HAND = "compare com o arquivo do kit e funda à mão pelo integrar, com a aprovação da pessoa"
ALTERED = "o projeto mexeu: o conteúdo difere do que o registro diz que o kit instalou"
CONFLICT_KIT_BEHIND = f"o registro diz que o projeto não mexeu, mas {KIT_BEHIND}; {KEPT_FOR_BEHIND}"
CONFLICT_UNPUBLISHED = (
    "o registro diz um conteúdo que este kit nunca publicou neste caminho, como num registro mudado à mão "
    f"ou gravado por um kit mais novo ou de outro ramo; na dúvida, fica como está; {KIT_OTHER}: {MERGE_BY_HAND}"
)
CONFLICT_NOT_PUBLISHED = (
    "sem registro, e o conteúdo não bate com nenhuma versão que o kit publicou: o projeto mexeu; "
    f"o kit tem versão nova: {MERGE_BY_HAND}"
)
CONFLICT_NO_PROOF = (
    "sem registro e sem o histórico do git do kit, não há como provar que o projeto não mexeu; "
    f"fica como está: {MERGE_BY_HAND}"
)
RECORD_CLAIM = "o registro diz que o projeto não mexeu"
CONFLICT_RECORD_ALONE = (
    f"{RECORD_CLAIM}, mas sem o histórico do kit ele não pode ser conferido e, sozinho, não troca o arquivo; "
    f"fica como está: use um clone do kit com histórico ou, se você confia no registro, rode de novo com {TRUST_OPTION}"
)
CONFLICT_HISTORY_UNREAD = (
    f"{RECORD_CLAIM}, mas o git não conseguiu ler o histórico do kit para conferir o registro; "
    "fica como está: rode o plano de novo e, se o erro continuar, confira o git do clone do kit"
)
LEFT_TAIL = "fica como está, e o instalador nunca apaga"
PATH_REFUSED_TAIL = "o arquivo não é copiado: o nome precisa mudar no kit"
LEFT_NEVER_PUBLISHED = (
    "o kit nunca publicou este caminho, que só o registro cita, como num registro mudado à mão: "
    f"o arquivo é do projeto; {LEFT_TAIL}"
)

SKIPPED_DIR_NAMES = frozenset({".git", "__pycache__"})
SKIPPED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
# Fora de um checkout git, a lista vem das pastas do kit. Aí ficam de fora
# também as pastas de dependências e os nomes comuns de arquivo de segredo.
WALK_SKIPPED_DIR_NAMES = frozenset({"node_modules"})
WALK_SECRET_NAMES = frozenset({".dev.vars", ".envrc"})
WALK_SECRET_PATTERNS = ("*.pem", "credentials*.json")
# Estas variáveis fazem o git ler objetos, histórico, índice, árvore de trabalho ou
# configuração de fora do clone do kit. Num gancho do git, as primeiras apontariam
# o git para outro repositório. Saem também o GIT_ALTERNATE_OBJECT_DIRECTORIES, os
# arquivos de enxertos e de clone raso e a configuração passada por variável de
# ambiente, que vale acima do .git/config do clone. É a lista do git rev-parse
# --local-env-vars, sem as que não mudam o que o instalador lê.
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
# O git roda no clone do kit só para ler. Estas configurações valem só para a
# chamada e deixam a saída no formato que o script lê, qualquer que seja a
# configuração da máquina.
GIT_READ_CONFIG = (
    "-c",
    "color.ui=never",
    "-c",
    "log.showSignature=false",
    "-c",
    "log.diffMerges=separate",
    "-c",
    "diff.relative=false",
)
GIT_TIMEOUT = 60
LOCAL_CHANGES_MARK = ", com mudanças locais"
EXEC_BITS = 0o111
READ_BITS = 0o444
GAINS_EXECUTION = "ganha a permissão de execução do arquivo do kit"
LACKS_EXECUTION = (
    "o arquivo do kit é executável e este não; como o conteúdo é igual, o instalador não grava nada e não muda "
    "a permissão: se ele precisa rodar, use chmod +x"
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

EPILOG = f"""\
Como funciona:
  Sem --aplicar, mostra o plano e não grava nada.
  Com --aplicar, copia os arquivos novos e grava o registro de instalação,
  {RECORD_REL}, com o hash de cada arquivo que o kit instalou.
  Nunca apaga. Não existe opção de forçar.

  Sem --atualizar, o instalador não atualiza um kit já instalado: um arquivo
  que já existe nunca é trocado, e só o registro é regravado quando muda.
  Com --atualizar, o --aplicar troca só os arquivos que o projeto não mexeu
  e que mudaram no kit. O arquivo intocado se prova pelo registro,
  conferido com as versões que o kit publicou, lidas no histórico do git
  do kit, ou, num projeto sem registro, por uma dessas versões. Num kit sem
  histórico (baixado em zip, ou clone raso ou parcial), o registro não pode
  ser conferido e, sozinho, não troca nenhum arquivo: use um clone do kit
  com histórico, ou acrescente --confiar-no-registro para aceitar o
  registro como única prova. Sem registro e sem histórico, o que difere
  fica como conflito.

  Com um kit mais antigo ou de outro ramo que o que gravou o registro,
  nada é gravado, com ou sem --atualizar: nem arquivo novo, nem trocado,
  nem o registro. Use um kit que tenha o commit do registro. Num clone
  raso ou parcial, o kit conta como mais antigo quando o git o acha no
  histórico do commit do registro. Quando a relação não pode ser
  calculada, como num kit sem histórico, o --aplicar mantém o commit do
  registro, que protege contra a volta a uma versão antiga, e anota à
  parte a versão deste kit, em kit_nao_conferido. O commit do registro só
  avança. Se ele foi reescrito (amend, rebase ou squash) e não existe em
  kit nenhum, veja "O kit diante do registro" no scripts/README.md.

  Conflitos e fusões pendentes ficam para o processo integrar, com a sua
  aprovação. AGENTS.md, CLAUDE.md, GEMINI.md, as instruções do Copilot, as
  configurações das ferramentas e o .gitignore do projeto nunca são
  trocados. Um arquivo que o registro diz que o kit instalou e que o
  projeto tirou não volta, mesmo que o caminho saia do kit e volte depois.
  No arquivo de um adaptador, essa marca vale enquanto o adaptador está no
  registro: ao tirá-lo com --trocar-adaptadores, as marcas dos arquivos
  dele saem junto, e uma nova escolha do adaptador traz como novos todos
  os arquivos dele que faltam no projeto.

  Com registro, os adaptadores são os dele. Para mudar, liste com
  --adaptador todos os que o projeto deve ter e acrescente
  --trocar-adaptadores. Sem registro, o padrão é nenhum, e o plano mostra
  os adaptadores do kit que o projeto já tem.

  A lista do que vai para o projeto fica em scripts/install-manifest.json.
  Um arquivo do kit cujo caminho o registro não aceita, como um nome com
  dois pontos ou barra invertida, com espaço ou ponto no fim, com < > " | ? *
  ou com um nome que o Windows reserva (CON, NUL, COM1...), fica bloqueado
  e não é copiado. Num registro gravado por um instalador anterior, um
  caminho com espaço ou ponto no fim, com < > " | ? * ou com um nome
  reservado fica de lado: o instalador não o usa, e o registro seguinte
  sai sem ele.

Códigos de saída:
  0  sem conflito, bloqueio nem fusão pendente; no plano, pode haver arquivos novos a copiar ou atualizáveis a trocar
  1  há conflito ou arquivo bloqueado, o kit é mais antigo ou de outro ramo que o do registro,
     ou o registro não pôde ser gravado
  2  erro de uso, destino recusado, registro de instalação ilegível ou falha ao listar o checkout do kit.
     Nada foi gravado.
  3  sem conflito, mas com fusão pendente
  130  interrompido com Ctrl-C; o resumo mostra o que já foi copiado ou trocado
"""


class UsageError(Exception):
    """Erro de uso ou destino recusado. Nada é gravado."""


class KitListingError(UsageError):
    """Os arquivos rastreados do checkout do kit não puderam ser listados."""


class RecordError(Exception):
    """O registro de instalação do projeto não pode ser usado. Nada é gravado."""

    def __init__(self, detail: str) -> None:
        super().__init__(f"o registro de instalação {RECORD_REL} {detail}")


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
    kit_hash: str = ""
    found_hash: str = ""
    # Só o registro prova que o projeto não mexeu, sem o histórico do kit para conferi-lo.
    record_only: bool = False


@dataclass(frozen=True)
class KitVersion:
    versao: str | None = None
    commit: str | None = None

    def as_json(self) -> dict[str, str | None]:
        return {"versao": self.versao, "commit": self.commit}

    def label(self) -> str:
        if self.commit is None:
            return "versão desconhecida"
        short = self.commit[:12]
        if self.versao and not self.commit.startswith(self.versao):
            return f"{self.versao} ({short})"
        return short

    def with_local_changes(self) -> KitVersion:
        """A mesma versão, marcada como modificada: o que vai para o projeto não é o que o commit publicou."""
        if self.commit is None:
            return self
        versao = f"{self.versao or self.commit[:12]}{LOCAL_CHANGES_MARK}"
        if _label_problem(versao):
            versao = f"{self.commit[:12]}{LOCAL_CHANGES_MARK}"
        return KitVersion(versao, self.commit)


@dataclass
class Record:
    files: dict[str, str]
    adapters: list[str]
    kit: KitVersion
    # O kit da última aplicação, quando ele não pôde ser conferido com o commit de kit.
    unchecked: KitVersion | None = None
    # Os caminhos e adaptadores com um nome que o Windows não grava como está, que um instalador
    # anterior aceitava: o instalador não os usa, e o registro seguinte sai sem eles.
    refused_paths: list[str] = field(default_factory=list)
    refused_adapters: list[str] = field(default_factory=list)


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
    kit_version: KitVersion = field(default_factory=KitVersion)
    record: Record | None = None
    record_adapters: list[str] = field(default_factory=list)
    adapter_source: str = ADAPTERS_DEFAULT
    missing_adapters: list[str] = field(default_factory=list)
    project_adapters: list[str] = field(default_factory=list)
    record_written: bool = False
    record_error: str = ""
    # Os arquivos que o projeto tirou e cuja marca sai do registro, porque o adaptador deles saiu da escolha.
    dropped_marks: list[str] = field(default_factory=list)
    update: bool = False
    trust_record: bool = False
    history: str = HISTORY_UNUSED
    kit_relation: str = RELATION_UNUSED
    kit_local_changes: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        result = {status: 0 for status in STATUSES}
        for entry in self.entries:
            result[entry.status] += 1
        result["copiado"] = sum(1 for entry in self.entries if entry.copied and entry.status == STATUS_NEW)
        result["trocado"] = sum(1 for entry in self.entries if entry.copied and entry.status == STATUS_UPDATABLE)
        result["so_pelo_registro"] = sum(1 for entry in self.entries if entry.record_only)
        return result

    @property
    def trusts_record_alone(self) -> bool:
        """A opção --confiar-no-registro vale: há registro, e o kit não tem histórico para conferi-lo."""
        return self.trust_record and self.record is not None and self.history in HISTORY_ABSENT

    @property
    def kit_behind(self) -> bool:
        """O kit é mais antigo ou de outro ramo que o que gravou o registro: nada dele vai para o projeto."""
        return self.record is not None and self.kit_relation == RELATION_OLDER

    @property
    def exit_code(self) -> int:
        if self.interrupted:
            return EXIT_INTERRUPTED
        found = {entry.status for entry in self.entries}
        if STATUS_CONFLICT in found or STATUS_BLOCKED in found or self.record_error or self.kit_behind:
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


def is_git_name(part: str) -> bool:
    """Diz se o trecho do caminho aponta para uma pasta .git.

    Vale também em maiúsculas, com ponto ou espaço no fim e no nome curto do
    Windows (GIT~1), que levam à mesma pasta em alguns sistemas de arquivos.
    """
    name = part.lower().rstrip(". ")
    return name == ".git" or GIT_SHORT_NAME_RE.fullmatch(name) is not None


class ContentHasher:
    """SHA-256 do conteúdo de um arquivo, lido aos pedaços.

    Num arquivo de texto, o fim de linha CRLF vale como LF, porque o git do
    projeto pode converter um no outro. Um arquivo com byte nulo é binário e
    vale byte a byte.
    """

    def __init__(self) -> None:
        self._raw = hashlib.sha256()
        self._text = hashlib.sha256()
        self._held = b""
        self._binary = False

    def update(self, chunk: bytes) -> None:
        self._raw.update(chunk)
        if self._binary:
            return
        if b"\0" in chunk:
            self._binary = True
            return
        data = self._held + chunk
        # Um \r no fim do pedaço espera o pedaço seguinte, que pode começar com \n.
        self._held = b"\r" if data.endswith(b"\r") else b""
        if self._held:
            data = data[:-1]
        self._text.update(data.replace(b"\r\n", b"\n"))

    def hexdigest(self) -> str:
        if self._binary:
            return self._raw.hexdigest()
        final = self._text.copy()
        final.update(self._held)
        return final.hexdigest()


def content_hash(data: bytes) -> str:
    hasher = ContentHasher()
    hasher.update(data)
    return hasher.hexdigest()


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
        (any(is_git_name(s) for s in segments), "não pode apontar para a pasta .git"),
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
    if key in ("install", "merge") and (first == RECORD_DIR or match(entry, RECORD_REL)):
        problems.append(f"{key}: '{entry}' cobre o registro de instalação {RECORD_REL}, que é do projeto")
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


def _git_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECT_VARS}
    # Sem as travas opcionais, o git não regrava o índice do clone do kit.
    env["GIT_OPTIONAL_LOCKS"] = "0"
    # Num clone parcial, o git não busca na rede o objeto que falta.
    env["GIT_NO_LAZY_FETCH"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _run_git(root: Path, *args: str, data: bytes | None = None) -> subprocess.CompletedProcess[bytes] | None:
    """Roda um comando de leitura do git no kit, ou devolve None se o git não rodou."""
    git = shutil.which("git")
    if git is None or not _has_git_folder(root):
        return None
    try:
        return subprocess.run(
            [git, "-C", str(root), *GIT_READ_CONFIG, *args],
            input=data,
            capture_output=True,
            check=False,
            timeout=GIT_TIMEOUT,
            env=_git_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _git(root: Path, *args: str, data: bytes | None = None) -> bytes | None:
    """Roda um comando de leitura do git no kit e devolve a saída, ou None se ele falhou."""
    result = _run_git(root, *args, data=data)
    if result is None or result.returncode != 0:
        return None
    return result.stdout


def _git_text(root: Path, *args: str) -> str | None:
    out = _git(root, *args)
    if out is None:
        return None
    return out.decode("utf-8", errors="replace").strip()


def _git_files(root: Path) -> list[str]:
    """Lista os rastreados do próprio checkout, ou descreve a falha."""
    if shutil.which("git") is None:
        raise KitListingError("o kit é um checkout Git, mas o git não está no PATH. Instale ou habilite o Git.")

    result = _run_git(root, "rev-parse", "--show-prefix")
    if result is not None and result.returncode == 0:
        if result.stdout.rstrip(b"\r\n"):
            raise KitListingError("o Git encontrou um repositório pai com os metadados .git do kit inválidos.")
        result = _run_git(root, "ls-files", "-z")
    if result is None or result.returncode != 0:
        message = "não foi possível listar os arquivos rastreados do kit."
        if result is not None:
            detail = result.stderr.decode("utf-8", errors="replace").strip().partition("\n")[0].rstrip()
            if detail:
                message = f"{message} {detail}"
        raise KitListingError(message)

    names = result.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    return sorted(name for name in names if name)


def kit_version(kit_root: Path, listing: str) -> KitVersion:
    """O commit do kit e o nome que o git describe dá a ele, ou nada fora do git."""
    if listing != LISTING_GIT:
        return KitVersion()
    commit = _git_text(kit_root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if commit is None or not COMMIT_RE.fullmatch(commit):
        return KitVersion()
    described = _git_text(kit_root, "describe", "--tags", "--always", "HEAD")
    if described is not None and _label_problem(described):
        described = None
    return KitVersion(described or None, commit)


def _has_git_folder(kit_root: Path) -> bool:
    """Diz se o kit tem a pasta .git, ou o arquivo .git de uma worktree, mesmo que o git não consiga lê-la."""
    return os.path.lexists(kit_root / ".git")


def _git_path(kit_root: Path, rel: str) -> Path | None:
    """Resolve um caminho interno do repositório via git rev-parse --git-path."""
    result = _run_git(kit_root, "rev-parse", "--git-path", rel)
    if result is None or result.returncode != 0:
        return None
    try:
        raw = result.stdout.rstrip(b"\r\n").decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not raw or "\n" in raw or "\r" in raw:
        return None
    return kit_root / raw


def _direct_head_ref(kit_root: Path) -> str | None:
    """Devolve o alvo direto de HEAD sem seguir symrefs encadeadas, ou None se não for ramo."""
    result = _run_git(kit_root, "symbolic-ref", "--no-recurse", "--quiet", "--", "HEAD")
    if result is None:
        return None
    if result.returncode == 0:
        try:
            ref = result.stdout.rstrip(b"\r\n").decode("utf-8")
        except UnicodeDecodeError:
            return None
    elif result.returncode == 129:
        # Git anterior ao 2.41 sem --no-recurse (formato files): lê o alvo direto do arquivo HEAD.
        head_path = _git_path(kit_root, "HEAD")
        if head_path is None:
            return None
        try:
            content = head_path.read_bytes().rstrip(b"\r\n").decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        if not content.startswith("ref: "):
            return None
        ref = content[5:].strip()
    else:
        return None
    if not ref.startswith("refs/heads/") or len(ref) == len("refs/heads/") or "\n" in ref or "\r" in ref:
        return None
    return ref


def _ref_is_absent(kit_root: Path, ref: str) -> bool:
    """Confirma que a referência não existe, distinguindo ausência de erro ou ref quebrada.

    git show-ref --exists (Git 2.43+) devolve 2 quando a ref não existe, 0 quando existe
    e 1 num erro ou ref ilegível; um nome inválido também dá 2, e quem chama o recusa
    no reflog exists (128). Num Git mais antigo (129), --verify --quiet dá 1 tanto na
    ref ausente quanto na ilegível, e o lstat do caminho solto separa as duas.
    """
    exists = _run_git(kit_root, "show-ref", "--exists", "--", ref)
    if exists is None:
        return False
    if exists.returncode == 2:
        return True
    if exists.returncode != 129:
        return False
    verify = _run_git(kit_root, "show-ref", "--verify", "--quiet", "--", ref)
    if verify is None or verify.returncode != 1:
        return False
    ref_path = _git_path(kit_root, ref)
    if ref_path is None:
        return False
    try:
        os.lstat(ref_path)
        return False
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _is_unborn_head(kit_root: Path) -> bool:
    """Diz se HEAD aponta direto para um ramo ainda sem commit, sem ref quebrada nem reflog."""
    ref = _direct_head_ref(kit_root)
    if ref is None:
        return False
    if not _ref_is_absent(kit_root, ref):
        return False
    # Um ramo que já teve commit mantém reflog mesmo se o arquivo da ref foi apagado,
    # a menos que o reflog também tenha sumido ou nunca tenha sido gravado
    # (core.logAllRefUpdates=false): aí a ref perdida parece um ramo sem commit.
    reflog = _run_git(kit_root, "reflog", "exists", "--", ref)
    return reflog is not None and reflog.returncode == 1


def history_state(kit_root: Path, listing: str) -> str:
    """Diz se o histórico do git do kit está inteiro e pode provar uma versão publicada.

    Depois da listagem, uma falha ao consultar o histórico é "falhou".
    Sem a lista do git, só um kit sem metadados .git é "sem_git".
    """
    if listing != LISTING_GIT:
        return HISTORY_FAILED if _has_git_folder(kit_root) else HISTORY_NO_GIT
    shallow = _git_text(kit_root, "rev-parse", "--is-shallow-repository")
    if shallow == "true":
        return HISTORY_SHALLOW
    if shallow != "false":
        return HISTORY_FAILED
    # Só a configuração do clone do kit, com os arquivos que ela inclui, diz se ele é parcial.
    if _git_text(kit_root, "config", "--local", "--includes", "--get", "extensions.partialClone"):
        return HISTORY_PARTIAL
    promisors = _git_text(kit_root, "config", "--local", "--includes", "--get-regexp", r"^remote\..*\.promisor$")
    if promisors and any(line.split()[-1].lower() == "true" for line in promisors.splitlines() if line.split()):
        return HISTORY_PARTIAL
    head = _run_git(kit_root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    if head is None:
        return HISTORY_FAILED
    if head.returncode == 0:
        commit = head.stdout.decode("utf-8", errors="replace").strip()
        return HISTORY_OK if COMMIT_RE.fullmatch(commit) else HISTORY_FAILED
    if head.returncode == 1 and _is_unborn_head(kit_root):
        return HISTORY_EMPTY
    return HISTORY_FAILED


def kit_relation(kit_root: Path, history: str, recorded: str | None, current: str | None) -> str:
    """Diz se o kit é o do commit que gravou o registro, mais novo, mais antigo ou de outro ramo.

    Só lê: git merge-base --is-ancestor. Sem o histórico inteiro, como num
    clone raso ou parcial, valem só as duas respostas positivas, que provam
    um caminho real entre os commits: o commit do registro está no histórico
    do kit, que é mais novo, ou o kit está no histórico do commit do
    registro, que o clone tem, e é mais antigo. As outras ficam como
    desconhecido.
    """
    if recorded is None or current is None:
        return RELATION_UNKNOWN
    if current == recorded:
        return RELATION_SAME
    result = _run_git(kit_root, "merge-base", "--is-ancestor", recorded, "HEAD")
    if result is not None and result.returncode == 0:
        return RELATION_NEWER
    if result is not None and history == HISTORY_OK:
        return RELATION_OLDER
    behind = _run_git(kit_root, "merge-base", "--is-ancestor", "HEAD", recorded)
    if behind is not None and behind.returncode == 0:
        return RELATION_OLDER
    return RELATION_UNKNOWN


def _blobs_by_path(raw_log: bytes, wanted: set[str]) -> dict[str, set[str]]:
    """Lê a saída de git log --raw -z e junta, por caminho, os objetos de cada versão do arquivo."""
    tokens = raw_log.split(b"\0")
    found: dict[str, set[str]] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index].lstrip(b"\n")
        index += 1
        if not token.startswith(b":") or index >= len(tokens):
            continue
        parents = len(token) - len(token.lstrip(b":"))
        fields = token[parents:].split(b" ")
        modes = fields[: parents + 1]
        objects = fields[parents + 1 : 2 * parents + 2]
        path = tokens[index].decode("utf-8", errors="surrogateescape")
        index += 1
        if path not in wanted:
            continue
        for mode, object_id in zip(modes, objects):
            # Só arquivos comuns (100644 e 100755); o objeto só de zeros é a falta do arquivo.
            if mode.startswith(b"100") and object_id.strip(b"0"):
                found.setdefault(path, set()).add(object_id.decode("ascii", errors="replace"))
    return found


def _blob_hashes(kit_root: Path, object_ids: list[str]) -> dict[str, str] | None:
    """O hash do conteúdo de cada objeto, lido com git cat-file --batch."""
    out = _git(kit_root, "cat-file", "--batch", data=("\n".join(object_ids) + "\n").encode("ascii"))
    if out is None:
        return None
    hashes: dict[str, str] = {}
    position = 0
    for _ in object_ids:
        end = out.find(b"\n", position)
        if end < 0:
            return None
        header = out[position:end].split(b" ")
        position = end + 1
        if len(header) == 2 and header[1] == b"missing":
            continue
        if len(header) != 3 or not header[2].isdigit():
            return None
        size = int(header[2])
        if header[1] == b"blob":
            hashes[header[0].decode("ascii", errors="replace")] = content_hash(out[position : position + size])
        position += size + 1
    return hashes


def kit_versions(kit_root: Path, paths: set[str]) -> dict[str, set[str]] | None:
    """Para cada caminho, o hash de cada versão que o kit já publicou dele, no histórico do HEAD.

    Só lê: git log e git cat-file, sem as travas opcionais, não regravam o
    índice nem mudam nada no clone do kit. Devolve None se o git falhar.
    """
    raw_log = _git(
        kit_root, "log", "-m", "--root", "--no-renames", "--raw", "--no-abbrev", "--format=", "-z", "--no-color", "HEAD"
    )
    if raw_log is None:
        return None
    blobs = _blobs_by_path(raw_log, paths)
    object_ids = sorted({object_id for found in blobs.values() for object_id in found})
    hashes = _blob_hashes(kit_root, object_ids) if object_ids else {}
    if hashes is None:
        return None
    return {path: {hashes[o] for o in blobs.get(path, ()) if o in hashes} for path in paths}


def _head_blobs(kit_root: Path) -> dict[str, str] | None:
    """O objeto de cada arquivo comum no HEAD do kit, lido com git ls-tree."""
    out = _git(kit_root, "ls-tree", "-r", "-z", "--full-tree", "HEAD")
    if out is None:
        return None
    blobs: dict[str, str] = {}
    for item in out.split(b"\0"):
        meta, tab, path = item.partition(b"\t")
        fields = meta.split(b" ")
        if tab and len(fields) == 3 and fields[0].startswith(b"100") and fields[1] == b"blob":
            blobs[path.decode("utf-8", errors="surrogateescape")] = fields[2].decode("ascii", errors="replace")
    return blobs


def kit_local_changes(kit_root: Path, kit_hashes: dict[str, str]) -> list[str] | None:
    """Os arquivos do kit que diferem do HEAD: mudança local que não foi para commit.

    Compara o hash do conteúdo, que não conta o fim de linha, com o do objeto
    no HEAD. Só lê: git ls-tree e git cat-file. Não usa git status, git diff
    nem git describe --dirty, que podem regravar o índice. Devolve None se o
    git falhar.
    """
    blobs = _head_blobs(kit_root)
    if blobs is None:
        return None
    objects = sorted({blobs[rel] for rel in kit_hashes if rel in blobs})
    hashes = _blob_hashes(kit_root, objects) if objects else {}
    if hashes is None:
        return None
    return sorted(rel for rel, digest in kit_hashes.items() if hashes.get(blobs.get(rel, "")) != digest)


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

    Num checkout git, valem os arquivos rastreados (LISTING_GIT); se a lista
    falhar, o plano é recusado. Num kit fora do git, como um zip extraído,
    a lista vem das pastas (LISTING_FOLDERS).
    O validate-kit.py usa a mesma lista para conferir a classificação.
    """
    kit_root = Path(kit_root)
    if not _has_git_folder(kit_root):
        return _walk_files(kit_root), LISTING_FOLDERS

    return _git_files(kit_root), LISTING_GIT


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
        # Um arquivo rastreado que falta no disco é mudança local do kit: o plano o bloqueia com o motivo.
        elif exact and (kind == "file" or (kind == "absent" and listing == LISTING_GIT)):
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
        # O registro guarda a escolha: um nome que ele recusa nunca entra nela.
        problem = _adapter_problem(value)
        if problem:
            raise UsageError(f"o adaptador '{raw}' {problem}; ele não pode ser escolhido")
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
    kind, reason = _look(dest_root, rel, kit_root)
    return ("blocked" if kind == "unreadable" else kind), reason


def _look(dest_root: Path, rel: str, kit_root: Path) -> tuple[str, str]:
    """O mesmo que _inspect, com o caminho que não pôde ser lido à parte, como unreadable.

    Num caminho unreadable, como numa pasta sem permissão, não se sabe o que há.
    """
    parts = rel.split("/")
    if any(is_git_name(part) for part in parts):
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
            return "unreadable", f"não foi possível ler {shown}: {_reason(exc)}"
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


def _open_flags() -> int:
    # Sem seguir link no último trecho e sem esperar por um pipe trocado no lugar do arquivo.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    return flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def _read_regular(path: Path, limit: int) -> bytes | None:
    """Lê um arquivo comum até passar do limite; devolve None se ali não houver um arquivo comum."""
    descriptor = os.open(path, _open_flags())
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        chunks: list[bytes] = []
        total = 0
        while total <= limit:
            chunk = os.read(descriptor, READ_CHUNK)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _hash_regular(path: Path) -> str | None:
    """O hash do conteúdo de um arquivo comum, lido aos pedaços, ou None se ali não houver um."""
    descriptor = os.open(path, _open_flags())
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        hasher = ContentHasher()
        while True:
            chunk = os.read(descriptor, READ_CHUNK)
            if not chunk:
                return hasher.hexdigest()
            hasher.update(chunk)
    finally:
        os.close(descriptor)


def _shown(value: object) -> str:
    """Um valor do registro pronto para a mensagem, sem caractere de controle."""
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (RecursionError, ValueError):
        text = "(valor aninhado demais)"
    return text[:MAX_LABEL]


def _is_utf8(value: str) -> bool:
    """Diz se o texto existe em UTF-8. Um escape solto no JSON, como \\ud800, não existe."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _label_problem(value: object, pattern: re.Pattern[str] | None = None) -> bool:
    if value is None:
        return False
    if not isinstance(value, str) or not value or len(value) > MAX_LABEL or CONTROL_RE.search(value):
        return True
    if not _is_utf8(value):
        return True
    return pattern is not None and pattern.fullmatch(value) is None


def _windows_reserved(segment: str) -> bool:
    """Diz se o trecho é um nome que o Windows reserva para um dispositivo, como CON, nul.md ou COM1.txt."""
    return segment.split(".", 1)[0].rstrip(" ").lower() in WINDOWS_RESERVED_NAMES


def _path_safety_problem(rel: object) -> str | None:
    """O problema de um caminho que sai do projeto, toca o .git, o registro, um .env ou um manifesto de pacote.

    Um registro com um caminho assim é inválido: o instalador sai com o código 2.
    """
    if not isinstance(rel, str) or not rel:
        return "precisa ser um caminho não vazio"
    if CONTROL_RE.search(rel):
        return "tem caractere de controle"
    if not _is_utf8(rel):
        return "não é um texto UTF-8 válido"
    segments = rel.split("/")
    checks = (
        (rel != rel.strip(), "tem espaço no começo ou no fim"),
        ("\\" in rel, "tem barra invertida; o caminho usa a barra normal (/)"),
        (":" in rel, "tem dois pontos, que o Windows não aceita num nome e que marcam a letra de unidade"),
        (rel.startswith("/"), "precisa ser relativo à pasta do projeto"),
        (any(s in ("", ".", "..") for s in segments), "tem trecho vazio, '.' ou '..'"),
        (any(is_git_name(s) for s in segments), "aponta para uma pasta .git"),
        # Em maiúsculas ou com ponto no fim, é a mesma pasta num disco sem diferença de maiúsculas.
        (segments[0].lower().rstrip(". ") == RECORD_DIR, f"fica em {RECORD_DIR}/, a pasta do registro"),
        (is_env_file(segments[-1]), "é um arquivo .env, que o instalador nunca instala"),
        (is_package_manifest(segments[-1]), "é um manifesto de pacote, que o instalador nunca instala"),
    )
    return next((message for failed, message in checks if failed), None)


def _path_portability_problem(rel: str) -> str | None:
    """O problema de um nome que o Windows não grava como está, ou None.

    Um instalador anterior aceitava esses nomes no registro. O leitor põe de
    lado o caminho assim, que o instalador não usa, em vez de recusar o
    registro inteiro.
    """
    segments = rel.split("/")
    checks = (
        (
            any(char in WINDOWS_FORBIDDEN_CHARS for char in rel),
            'tem um caractere que o Windows não aceita num nome: < > " | ? *',
        ),
        # O Windows tira o espaço e o ponto do fim: o nome levaria a outro arquivo.
        (any(s != s.rstrip(". ") for s in segments), "tem um trecho com espaço ou ponto no fim"),
        (
            any(_windows_reserved(s) for s in segments),
            "tem um trecho com um nome que o Windows reserva, como CON, NUL, AUX, COM1 ou LPT1",
        ),
    )
    return next((message for failed, message in checks if failed), None)


def record_path_problem(rel: object) -> str | None:
    """Devolve o problema de um caminho do registro, ou None se ele for seguro.

    A mesma regra vale para os arquivos do kit que o instalador leva ao
    projeto: um caminho que o registro recusa nunca é copiado nem gravado no
    registro. Ela recusa também o que o Windows não grava como está, para o
    registro ser o mesmo em Linux, macOS e Windows.
    """
    problem = _path_safety_problem(rel)
    if problem is None and isinstance(rel, str):
        problem = _path_portability_problem(rel)
    return problem


def _adapter_problem(value: object, *, portable: bool = True) -> str | None:
    """O problema do nome de um adaptador. Com portable=False, o nome que só o Windows não grava passa."""
    if not isinstance(value, str):
        return "precisa ser um texto"
    if not _is_utf8(value):
        return "não é um texto UTF-8 válido"
    if len(value.split("/")) != 2 or any(char in WILDCARD_CHARS for char in value):
        return "precisa ser <categoria>/<id>"
    problem = record_path_problem(value) if portable else _path_safety_problem(value)
    if problem:
        return f"tem um nome que o registro de instalação não aceita: o caminho {problem}"
    return None


def _kit_problems(kit: object, key: str = "kit") -> list[str]:
    if not isinstance(kit, dict):
        return [f"'{key}' precisa ser um objeto com versao e commit"]
    if sorted(kit) != sorted(RECORD_KIT_KEYS):
        return [f"'{key}' precisa ter só as chaves versao e commit"]
    problems = []
    if _label_problem(kit["versao"]):
        problems.append(f"'{key}.versao' precisa ser um texto UTF-8 curto, sem caractere de controle, ou null")
    if _label_problem(kit["commit"], COMMIT_RE):
        problems.append(f"'{key}.commit' precisa ser um commit em hexadecimal, ou null")
    return problems


@dataclass
class _SetAside:
    """Os caminhos e adaptadores do registro que o leitor põe de lado: o Windows não grava o nome como está."""

    files: list[str] = field(default_factory=list)
    adapters: list[str] = field(default_factory=list)


def _record_adapter_problems(adapters: object, aside: _SetAside | None) -> list[str]:
    if not isinstance(adapters, list):
        return ["'adaptadores' precisa ser uma lista"]
    problems = []
    seen: set[str] = set()
    for value in adapters:
        problem = _adapter_problem(value, portable=aside is None)
        if problem:
            problems.append(f"adaptador {_shown(value)} {problem}")
        elif value in seen:
            problems.append(f"adaptador {_shown(value)} aparece duas vezes")
        else:
            seen.add(value)
            if aside is not None and _path_portability_problem(value):
                aside.adapters.append(value)
    return problems


def _record_file_problems(files: object, aside: _SetAside | None) -> list[str]:
    if not isinstance(files, dict):
        return ["'arquivos' precisa ser um objeto de caminho para hash"]
    problems = []
    for rel, digest in files.items():
        problem = record_path_problem(rel) if aside is None else _path_safety_problem(rel)
        if problem:
            problems.append(f"caminho {_shown(rel)} {problem}")
        elif aside is not None and _path_portability_problem(rel):
            aside.files.append(rel)
        if not isinstance(digest, str) or HASH_RE.fullmatch(digest) is None:
            problems.append(f"o hash de {_shown(rel)} precisa ser um SHA-256 em hexadecimal minúsculo")
    return problems


def record_problems(data: object, aside: _SetAside | None = None) -> list[str]:
    """Confere a estrutura do registro e devolve a lista de problemas.

    Sem aside, o nome que o Windows não grava como está também é um problema.
    Com aside, o caminho ou o adaptador com esse nome vai para ele.
    """
    if not isinstance(data, dict):
        return ["precisa ser um objeto JSON"]
    problems: list[str] = []
    unknown = sorted(set(data) - set(RECORD_KEYS))
    if unknown:
        problems.append(f"chave desconhecida: {', '.join(_shown(key) for key in unknown)}")
    missing = [key for key in RECORD_REQUIRED if key not in data]
    if missing:
        problems.append(f"falta a chave: {', '.join(missing)}")
    formato = data.get("formato")
    if "formato" in data and (type(formato) is not int or formato < 1):
        problems.append("'formato' precisa ser um número inteiro")
    if "descricao" in data and not isinstance(data["descricao"], str):
        problems.append("'descricao' precisa ser um texto")
    if "kit" in data:
        problems.extend(_kit_problems(data["kit"]))
    if RECORD_UNCHECKED_KEY in data:
        problems.extend(_kit_problems(data[RECORD_UNCHECKED_KEY], RECORD_UNCHECKED_KEY))
    if "adaptadores" in data:
        problems.extend(_record_adapter_problems(data["adaptadores"], aside))
    if "arquivos" in data:
        problems.extend(_record_file_problems(data["arquivos"], aside))
    return problems


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"a chave {_shown(key)} aparece duas vezes")
        result[key] = value
    return result


def _no_constant(name: str) -> object:
    raise ValueError(f"o valor {name} não é JSON")


def parse_record(raw: bytes, *, strict: bool = False) -> Record:
    """Lê o registro do projeto. Qualquer problema vira RecordError.

    Um caminho ou adaptador com um nome que o Windows não grava como está,
    que um instalador anterior aceitava, fica de lado: ele sai de files e de
    adapters, e o instalador não o usa. Com strict, ele é um problema, como
    na conferência do registro novo antes de gravá-lo.
    """
    if len(raw) > RECORD_MAX_BYTES:
        raise RecordError(f"é grande demais (mais de {RECORD_MAX_BYTES // (1024 * 1024)} MiB)")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys, parse_constant=_no_constant)
    except RecursionError:
        raise RecordError("não é um JSON válido (aninhado demais)") from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise RecordError(f"não é um JSON válido ({exc})") from None
    formato = data.get("formato") if isinstance(data, dict) else None
    if type(formato) is int and formato > RECORD_FORMAT:
        raise RecordError(
            f"é de um formato mais novo ({_shown(formato)}) do que este instalador lê ({RECORD_FORMAT}); "
            "use um kit mais novo"
        )
    aside = None if strict else _SetAside()
    try:
        problems = record_problems(data, aside)
    except RecursionError:
        raise RecordError("é inválido (aninhado demais)") from None
    if problems:
        shown = problems[:MAX_PROBLEMS_SHOWN]
        if len(problems) > len(shown):
            shown.append(f"e mais {len(problems) - len(shown)}")
        raise RecordError(f"é inválido: {'; '.join(shown)}")
    aside = aside or _SetAside()
    aside_files, aside_adapters = set(aside.files), set(aside.adapters)
    kit = data["kit"]
    unchecked = data.get(RECORD_UNCHECKED_KEY)
    return Record(
        {rel: digest for rel, digest in data["arquivos"].items() if rel not in aside_files},
        [adapter for adapter in data["adaptadores"] if adapter not in aside_adapters],
        KitVersion(kit["versao"], kit["commit"]),
        KitVersion(unchecked["versao"], unchecked["commit"]) if unchecked is not None else None,
        sorted(aside.files),
        sorted(aside.adapters),
    )


def read_record(dest_root: Path, kit_root: Path) -> Record | None:
    """O registro de instalação do projeto, ou None quando ele não existe."""
    kind, reason = _inspect(dest_root, RECORD_REL, kit_root)
    if kind == "absent":
        return None
    if kind == "link":
        raise RecordError("é um link simbólico, e o instalador não segue links")
    if kind == "blocked":
        raise RecordError(f"não pode ser usado: {reason}")
    try:
        raw = _read_regular(dest_root / RECORD_DIR / RECORD_NAME, RECORD_MAX_BYTES)
    except OSError as exc:
        raise RecordError(f"não pode ser usado: não foi possível ler: {_reason(exc)}") from None
    if raw is None:
        raise RecordError("não pode ser usado: não é um arquivo comum")
    return parse_record(raw)


def _merge_reason(rel: str, *, shipped: bool, kit_changed: bool = False, untouched: bool = False) -> str:
    if rel == ".gitignore":
        return "o .gitignore é do projeto; confira se ele ignora .env e .env.*, mantendo !.env.example"
    if not shipped:
        return "o kit não traz este arquivo; o integrar decide com você como ligá-lo aos processos do kit"
    if kit_changed and untouched:
        return (
            "o kit mudou este arquivo desde a instalação, e o projeto não mexeu nele; mesmo assim ele "
            "nunca é trocado: o integrar funde a versão nova, com a sua aprovação"
        )
    if kit_changed:
        return (
            "o kit mudou este arquivo desde a instalação, e o projeto também; o integrar funde a versão "
            "nova do kit, com a sua aprovação"
        )
    return "o projeto já tem este arquivo; o integrar funde com a versão do kit, com a sua aprovação"


def _plan_file(kit_root: Path, dest_root: Path, rel: str, manifest: Manifest, record: Record | None = None) -> Entry:
    if is_package_manifest(rel.rsplit("/", 1)[-1]):
        return Entry(rel, STATUS_BLOCKED, "manifesto de pacote: o instalador não mexe nesses arquivos")
    # A mesma regra do leitor do registro: o instalador nunca grava um registro que ele mesmo recusa ler.
    problem = record_path_problem(rel)
    if problem:
        reason = f"o registro de instalação recusa este caminho, que {problem}; {PATH_REFUSED_TAIL}"
        return Entry(rel, STATUS_BLOCKED, reason)
    try:
        source = (kit_root / rel).read_bytes()
    except OSError as exc:
        return Entry(rel, STATUS_BLOCKED, f"não foi possível ler o arquivo do kit: {_reason(exc)}")
    kit_hash = content_hash(source)
    recorded = record.files.get(rel) if record is not None else None
    kind, reason = _inspect(dest_root, rel, kit_root)
    is_merge = rel in manifest.merge
    if kind == "absent":
        # A marca vale enquanto o registro acompanha o caminho: o adaptador que já tinha saído do
        # registro e é escolhido de novo traz todos os arquivos dele como novos.
        if recorded is not None and record is not None and _keeps_mark(rel, record.adapters):
            reason = REMOVED_REASON if adapter_of(rel) is None else REMOVED_ADAPTER_REASON
            return Entry(rel, STATUS_REMOVED, reason, kit_hash=kit_hash)
        return Entry(rel, STATUS_NEW, kit_hash=kit_hash)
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
        found = _hash_regular(dest_root / rel)
    except OSError as exc:
        return Entry(rel, STATUS_BLOCKED, f"não foi possível ler o arquivo do projeto: {_reason(exc)}")
    if found is None:
        return Entry(rel, STATUS_BLOCKED, "já existe com esse nome algo que não é um arquivo")
    entry = Entry(rel, STATUS_SAME, kit_hash=kit_hash, found_hash=found)
    if found == kit_hash:
        if _lacks_execution(kit_root, dest_root, rel):
            entry.reason = LACKS_EXECUTION
        return entry
    if is_merge:
        entry.status = STATUS_MERGE
        kit_changed = recorded is not None and recorded != kit_hash
        entry.reason = _merge_reason(rel, shipped=True, kit_changed=kit_changed, untouched=found == recorded)
    elif recorded is not None and recorded == kit_hash:
        entry.status, entry.reason = STATUS_CUSTOMIZED, CUSTOMIZED_REASON
    else:
        entry.status, entry.reason = STATUS_CONFLICT, CONFLICT_REASON
    return entry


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


def _left_cause(rel: str, plan: Plan, manifest: Manifest) -> str:
    adapter = adapter_of(rel)
    if adapter is not None and adapter in plan.missing_adapters:
        return f"o adaptador {adapter} não existe mais no kit"
    if adapter is not None and adapter not in plan.adapters:
        return f"o adaptador {adapter} não está mais na escolha"
    if classes_of(rel, manifest) == ["kit_only"]:
        return "o kit não instala mais este arquivo"
    return "o kit não traz mais este arquivo"


def _left_state(plan: Plan, rel: str, kind: str, reason: str, recorded: str) -> str:
    if kind == "link":
        return "o projeto tem um link simbólico aqui"
    if kind != "file":
        return reason
    try:
        found = _hash_regular(plan.dest_root / rel)
    except OSError as exc:
        return f"não foi possível ler o arquivo do projeto: {_reason(exc)}"
    if found == recorded:
        return "o projeto não mexeu nele"
    if found is None:
        return "já existe com esse nome algo que não é um arquivo"
    return "o projeto mexeu nele"


def _left_entries(plan: Plan, manifest: Manifest) -> list[Entry]:
    """Os arquivos do registro que o kit não instala mais e que o projeto ainda tem."""
    if plan.record is None:
        return []
    planned = {entry.path for entry in plan.entries}
    blocked_dirs = tuple(entry.path for entry in plan.entries if entry.path.endswith("/"))
    entries: list[Entry] = []
    for rel, recorded in sorted(plan.record.files.items()):
        if rel in planned or rel.startswith(blocked_dirs):
            continue
        kind, reason = _inspect(plan.dest_root, rel, plan.kit_root)
        if kind == "absent":
            continue
        cause = _left_cause(rel, plan, manifest)
        state = _left_state(plan, rel, kind, reason, recorded)
        entries.append(Entry(rel, STATUS_LEFT, f"{cause}; {state}; {LEFT_TAIL}", shipped=False))
    return entries


def _choose_adapters(plan: Plan, raw: list[str], replace: bool) -> None:
    """Escolhe os adaptadores: os do registro, ou os de --adaptador sem registro ou com --trocar-adaptadores."""
    available = plan.available_adapters
    if plan.record is None or replace:
        plan.adapters = normalize_adapters(raw, available)
        plan.adapter_source = ADAPTERS_FROM_OPTION if raw or replace else ADAPTERS_DEFAULT
        plan.record_adapters = list(plan.adapters)
        return
    recorded = list(plan.record.adapters)
    if raw and sorted(normalize_adapters(raw, available)) != sorted(recorded):
        listing = ", ".join(recorded) or "nenhum"
        raise UsageError(
            f"o registro de instalação {RECORD_REL} tem os adaptadores: {listing}. Para mudar, liste com "
            "--adaptador todos os que o projeto deve ter e acrescente --trocar-adaptadores"
        )
    plan.adapters = [adapter for adapter in recorded if adapter in available]
    plan.missing_adapters = [adapter for adapter in recorded if adapter not in available]
    plan.adapter_source = ADAPTERS_FROM_RECORD
    plan.record_adapters = recorded


def _adapters_in_project(dest_root: Path, kit_root: Path, available: list[str]) -> list[str]:
    """Os adaptadores do kit que o projeto já tem: adapters/<categoria>/<id>/adapter.json, sem seguir links."""
    found = []
    for adapter in available:
        kind, _ = _inspect(dest_root, f"{ADAPTERS_DIR}/{adapter}/adapter.json", kit_root)
        if kind == "file":
            found.append(adapter)
    return found


def _kit_side(plan: Plan) -> str:
    """O que o plano pode dizer da versão do kit: nova só quando o histórico ou o commit do registro provam."""
    if plan.history == HISTORY_OK or plan.kit_relation in (RELATION_SAME, RELATION_NEWER):
        return KIT_NEWER
    return KIT_OTHER


def _prove_by_record(plan: Plan, entry: Entry, recorded: str, published: set[str] | None) -> None:
    behind = plan.kit_relation == RELATION_OLDER
    if entry.found_hash != recorded:
        tail = f"{KIT_BEHIND}; {KEPT_FOR_BEHIND}" if behind else f"{_kit_side(plan)}: {MERGE_BY_HAND}"
        entry.reason = f"{ALTERED}; {tail}"
    elif behind:
        entry.reason = CONFLICT_KIT_BEHIND
    elif published is None:
        _accept_record_alone(plan, entry)
    elif recorded not in published:
        entry.reason = CONFLICT_UNPUBLISHED
    else:
        entry.status, entry.reason = STATUS_UPDATABLE, f"{BY_RECORD}, e {_kit_side(plan)}"


def _accept_record_alone(plan: Plan, entry: Entry) -> None:
    """Sem o histórico do kit, o registro é a única prova e não pode ser conferido.

    Sozinho, ele não troca o arquivo. Só a opção --confiar-no-registro o aceita,
    e só num kit sem histórico: se o histórico existe e o git não conseguiu
    lê-lo, a opção não vale.
    """
    if plan.history not in HISTORY_ABSENT:
        entry.reason = CONFLICT_HISTORY_UNREAD
        return
    entry.record_only = True
    if not plan.trust_record:
        entry.reason = CONFLICT_RECORD_ALONE
        return
    entry.status = STATUS_UPDATABLE
    entry.reason = f"{BY_RECORD} aceito com {TRUST_OPTION}, {RECORD_UNCHECKED}; {_kit_side(plan)}"


def _prove_untouched(plan: Plan, entry: Entry, recorded: str | None, published: set[str] | None) -> None:
    """Decide se um arquivo diferente do kit é atualizável ou conflito.

    Com o arquivo no registro, vale o registro, conferido com o histórico do kit,
    e nunca com um kit mais antigo ou de outro ramo que o que gravou o registro.
    Num kit sem histórico, o registro sozinho só vale com --confiar-no-registro.
    Sem registro, vale uma versão que o kit já publicou. Na dúvida, fica como
    conflito.
    """
    if recorded is not None:
        _prove_by_record(plan, entry, recorded, published)
    elif plan.kit_behind:
        entry.reason = CONFLICT_UNRECORDED_KIT_BEHIND
    elif published is None:
        entry.reason = CONFLICT_NO_PROOF
    elif entry.found_hash in published:
        entry.status, entry.reason = STATUS_UPDATABLE, UPDATABLE_BY_HISTORY
    else:
        entry.reason = CONFLICT_NOT_PUBLISHED


def _plan_update(plan: Plan) -> None:
    plan.update = True
    if plan.record is None:
        for entry in plan.entries:
            if entry.status == STATUS_NEW:
                entry.reason = NO_RECORD_NEW_REASON
    pending = [entry for entry in plan.entries if entry.status == STATUS_CONFLICT and entry.found_hash]
    left = [entry for entry in plan.entries if entry.status == STATUS_LEFT]
    versions: dict[str, set[str]] | None = None
    if (pending or left) and plan.history == HISTORY_OK:
        versions = kit_versions(plan.kit_root, {entry.path for entry in pending + left})
        if versions is None:
            plan.history = HISTORY_FAILED
    recorded = plan.record.files if plan.record is not None else {}
    for entry in pending:
        published = versions.get(entry.path, set()) if versions is not None else None
        _prove_untouched(plan, entry, recorded.get(entry.path), published)
        if entry.status == STATUS_UPDATABLE and _gains_execution(plan.kit_root, plan.dest_root, entry.path):
            entry.reason = f"{entry.reason}; {GAINS_EXECUTION}"
    # Um caminho do registro que o kit nunca publicou é do projeto: o plano não o trata como do kit.
    for entry in left:
        if versions is not None and not versions.get(entry.path):
            entry.reason = LEFT_NEVER_PUBLISHED


def _hold_back(plan: Plan) -> None:
    """Com um kit mais antigo ou de outro ramo que o do registro, nada dele vai para o projeto.

    Nos dois modos, com ou sem --atualizar: o novo fica bloqueado, e o
    --aplicar não grava arquivo nem registro. Sem isso, o kit copiaria um
    arquivo que a versão do registro já tirou e gravaria o commit dele no
    registro, e a execução seguinte o veria como o mesmo commit.
    """
    for entry in plan.entries:
        if entry.status in (STATUS_NEW, STATUS_UPDATABLE):
            entry.status, entry.reason = STATUS_BLOCKED, BLOCKED_KIT_BEHIND
        elif entry.status == STATUS_MERGE and entry.kit_hash:
            entry.reason = MERGE_KIT_BEHIND


def build_plan(
    kit_root: Path,
    dest_root: str | Path,
    adapters: list[str] | tuple[str, ...] = (),
    *,
    replace_adapters: bool = False,
    update: bool = False,
    trust_record: bool = False,
) -> Plan:
    """Monta o plano sem gravar nada. Com update, prova o que o projeto não mexeu.

    Com trust_record, num kit sem histórico, o registro sozinho prova o arquivo
    intocado. Ela só vale com update.
    """
    if trust_record and not update:
        raise UsageError(
            f"{TRUST_OPTION} só vale com --atualizar: sem ele, o instalador não troca nenhum arquivo que já existe"
        )
    kit_root = Path(kit_root).resolve()
    manifest = load_manifest(kit_root)
    dest = check_destination(dest_root, kit_root)
    record = read_record(dest, kit_root)
    scan = _scan_kit(kit_root, manifest)
    plan = Plan(kit_root, dest, [], _adapters_in(scan), listing=scan.listing, record=record, trust_record=trust_record)
    _choose_adapters(plan, list(adapters), replace_adapters)
    plan.project_adapters = _adapters_in_project(dest, kit_root, plan.available_adapters)
    plan.kit_version = kit_version(kit_root, scan.listing)
    selected = [rel for rel in scan.files if _wanted(rel, manifest, plan.adapters)]
    plan.entries = [_plan_file(kit_root, dest, rel, manifest, record) for rel in selected]
    if plan.kit_version.commit is not None:
        changed = kit_local_changes(kit_root, {entry.path: entry.kit_hash for entry in plan.entries if entry.kit_hash})
        if changed:
            plan.kit_local_changes = changed
            plan.kit_version = plan.kit_version.with_local_changes()
    plan.entries += _link_entries(scan, manifest, plan.adapters)
    planned = {entry.path for entry in plan.entries}
    plan.entries += _merge_only_entries(dest, kit_root, manifest, planned)
    plan.entries += _left_entries(plan, manifest)
    plan.entries.sort(key=lambda entry: entry.path)
    plan.kit_only = _kit_only_shown(scan.files, manifest)
    # Com registro, o kit é comparado com o commit que o gravou nos dois modos.
    if update or record is not None:
        plan.history = history_state(kit_root, scan.listing)
    if record is not None:
        plan.kit_relation = kit_relation(kit_root, plan.history, record.kit.commit, plan.kit_version.commit)
    if update:
        _plan_update(plan)
    if plan.kit_behind:
        _hold_back(plan)
    else:
        _, plan.dropped_marks = _absent_marks(plan)
    return plan


def _write_new_file(src: Path, dest_root: Path, rel: str, expected_hash: str = "") -> None:
    parts = rel.split("/")
    if any(is_git_name(part) for part in parts):
        raise _Blocked("fica dentro de uma pasta .git")
    if _is_link(src):
        raise _Blocked("o arquivo do kit é um link simbólico")
    try:
        data = src.read_bytes()
    except OSError as exc:
        raise _Blocked(f"não foi possível ler o arquivo do kit: {_reason(exc)}") from exc
    if expected_hash and content_hash(data) != expected_hash:
        raise _Blocked("o arquivo do kit mudou depois do plano; rode o plano de novo")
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


def _default_mode() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def _replace_atomically(data: bytes, target: Path, mode: int) -> None:
    """Grava num temporário da mesma pasta e troca o destino de uma vez.

    O os.replace troca a entrada da pasta: o destino fica com o conteúdo antigo
    ou com o novo, inteiro, e um link ou hard link no lugar não é seguido.
    """
    descriptor, name = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".tmp", dir=target.parent)
    temporary = Path(name)
    try:
        with open(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(temporary)


def _keeps_mark(rel: str, adapters: list[str]) -> bool:
    """Diz se o registro ainda acompanha o caminho.

    No núcleo do kit, sempre; num adaptador, enquanto ele está no registro.
    """
    adapter = adapter_of(rel)
    return adapter is None or adapter in adapters


def _absent_marks(plan: Plan) -> tuple[list[str], list[str]]:
    """Os caminhos do registro que faltam no kit e no projeto: os que ficam como marca e os que saem.

    A marca do arquivo que o projeto tirou fica, para ele não voltar se o
    caminho voltar ao kit. Ela sai só com o adaptador do arquivo, quando ele
    sai do registro: uma nova escolha explícita do adaptador traz os arquivos
    como novos. O caminho numa pasta do kit que é link também fica.
    """
    if plan.record is None:
        return [], []
    planned = {entry.path for entry in plan.entries}
    blocked_dirs = tuple(entry.path for entry in plan.entries if entry.path.endswith("/"))
    kept: list[str] = []
    dropped: list[str] = []
    for rel in sorted(plan.record.files):
        if rel in planned:
            continue
        if (blocked_dirs and rel.startswith(blocked_dirs)) or _keeps_mark(rel, plan.record_adapters):
            kept.append(rel)
        else:
            dropped.append(rel)
    return kept, dropped


def _carries_old_hash(plan: Plan, rel: str) -> bool:
    """Diz se o hash do registro anterior passa para o registro novo.

    Passa sempre, menos num arquivo de um adaptador que estava fora do
    registro e volta a ele nesta execução. Fora do registro, esse hash não
    marcava nada; com o adaptador de volta, ele marcaria como removido pelo
    projeto um arquivo que só falta porque não pôde ser posto no lugar, por
    outra coisa no caminho, um arquivo do kit que não foi entregue ou uma
    cópia que falhou, e o arquivo não voltaria. Por isso ele só passa quando
    o projeto tem o arquivo, que segue comparado com o registro, ou quando o
    caminho não pôde ser lido, como numa pasta sem permissão: sem saber se o
    arquivo está lá, o registro mantém o que dizia dele.
    """
    adapter = adapter_of(rel)
    returning = (
        plan.record is not None
        and adapter is not None
        and adapter in plan.record_adapters
        and adapter not in plan.record.adapters
    )
    if not returning:
        return True
    kind, _ = _look(plan.dest_root, rel, plan.kit_root)
    return kind in ("file", "unreadable")


def _record_files(plan: Plan) -> dict[str, str]:
    """Os arquivos do registro novo: o que o kit instalou e o projeto ainda tem como o kit o deixou.

    Copiados e iguais entram com o hash do kit. Os demais guardam o hash do
    registro anterior, inclusive os que o projeto tirou, para não voltarem,
    mesmo quando o caminho saiu do kit. A exceção é o adaptador escolhido de
    novo, em _carries_old_hash.
    """
    old = plan.record.files if plan.record is not None else {}
    files: dict[str, str] = {}
    carried: list[str] = []
    for entry in plan.entries:
        if entry.path.endswith("/"):
            continue
        if entry.kit_hash and (entry.copied or entry.status == STATUS_SAME):
            files[entry.path] = entry.kit_hash
        elif entry.path in old:
            carried.append(entry.path)
    kept, _ = _absent_marks(plan)
    for rel in carried + kept:
        if _carries_old_hash(plan, rel):
            files[rel] = old[rel]
    return dict(sorted(files.items()))


def _record_kit(plan: Plan) -> tuple[KitVersion, KitVersion | None]:
    """O kit do registro e, à parte, o kit não conferido da última aplicação.

    O commit do registro só avança: ele passa a ser o do kit que copiou ou
    trocou um arquivo quando esse kit contém o commit do registro, ou quando o
    registro ainda não tem commit. Um kit cuja relação com o registro não pôde
    ser calculada, como um kit sem histórico, mantém o commit do registro, que
    protege contra a volta a uma versão antiga, e fica anotado à parte até que
    um kit conferido copie ou troque um arquivo. Uma execução que não grava
    nenhum arquivo mantém os dois como estavam.
    """
    record = plan.record
    if record is None:
        return plan.kit_version, None
    if not any(entry.copied for entry in plan.entries):
        return record.kit, record.unchecked
    if record.kit.commit is None or plan.kit_relation in (RELATION_SAME, RELATION_NEWER):
        return plan.kit_version, None
    return record.kit, plan.kit_version


def _record_payload(plan: Plan, files: dict[str, str]) -> bytes:
    kit, unchecked = _record_kit(plan)
    data: dict[str, object] = {"formato": RECORD_FORMAT, "descricao": RECORD_DESCRIPTION, "kit": kit.as_json()}
    if unchecked is not None:
        data[RECORD_UNCHECKED_KEY] = unchecked.as_json()
    data["adaptadores"] = sorted(plan.record_adapters)
    data["arquivos"] = files
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _write_record(plan: Plan, payload: bytes) -> bool:
    """Grava o registro se ele mudou. Devolve True quando gravou."""
    kind, reason = _inspect(plan.dest_root, RECORD_REL, plan.kit_root)
    target = plan.dest_root / RECORD_DIR / RECORD_NAME
    mode = _default_mode()
    if kind == "file":
        if _read_regular(target, RECORD_MAX_BYTES) == payload:
            return False
        mode = stat.S_IMODE(os.lstat(target).st_mode)
    elif kind == "link":
        raise _Blocked("o registro virou um link simbólico depois do plano")
    elif kind == "blocked":
        raise _Blocked(reason)
    parent = _make_parents(plan.dest_root, [RECORD_DIR])
    _replace_atomically(payload, parent / RECORD_NAME, mode)
    return True


def _save_record(plan: Plan) -> None:
    files = _record_files(plan)
    if plan.record is None and not files:
        return
    payload = _record_payload(plan, files)
    # O registro novo passa pelo mesmo leitor que o confere na próxima execução, sem pôr nada de lado.
    try:
        parse_record(payload, strict=True)
    except RecordError as exc:
        plan.record_error = f"o próprio instalador recusaria o registro novo, e o anterior ficou como estava ({exc})"
        return
    try:
        plan.record_written = _write_record(plan, payload)
    except _Blocked as exc:
        plan.record_error = str(exc)
    except OSError as exc:
        plan.record_error = f"falha ao gravar: {_reason(exc)}"


def _copy_new(plan: Plan, entry: Entry) -> None:
    try:
        _write_new_file(plan.kit_root / entry.path, plan.dest_root, entry.path, entry.kit_hash)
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


def _replaced_mode(project_mode: int, kit_mode: int) -> int:
    """A permissão do arquivo trocado: a do projeto, mais a execução quando o arquivo do kit a tem e o do projeto não.

    A prova de intocado não olha a permissão, então a troca não desfaz a que o
    projeto deu. A execução entra onde o projeto já dá leitura.
    """
    if kit_mode & EXEC_BITS and not project_mode & EXEC_BITS:
        return project_mode | ((project_mode & READ_BITS) >> 2)
    return project_mode


def _execution_bit_exists() -> bool:
    """O bit de execução só existe em POSIX; no Windows, a permissão não diz se um arquivo roda."""
    return os.name == "posix"


def _modes(kit_root: Path, dest_root: Path, rel: str) -> tuple[int, int] | None:
    """A permissão do arquivo do kit e a do arquivo do projeto, sem seguir links; None sem o bit de execução."""
    if not _execution_bit_exists():
        return None
    try:
        return stat.S_IMODE(os.lstat(kit_root / rel).st_mode), stat.S_IMODE(os.lstat(dest_root / rel).st_mode)
    except OSError:
        return None


def _gains_execution(kit_root: Path, dest_root: Path, rel: str) -> bool:
    """Diz se a troca vai dar ao arquivo do projeto a permissão de execução do arquivo do kit."""
    modes = _modes(kit_root, dest_root, rel)
    if modes is None:
        return False
    kit_mode, project_mode = modes
    return _replaced_mode(project_mode, kit_mode) != project_mode


def _lacks_execution(kit_root: Path, dest_root: Path, rel: str) -> bool:
    """Diz se o arquivo do kit é executável e o do projeto, igual a ele, não é.

    Num arquivo igual, o instalador não grava nada nem muda a permissão: o plano só avisa.
    """
    modes = _modes(kit_root, dest_root, rel)
    if modes is None:
        return False
    kit_mode, project_mode = modes
    return bool(kit_mode & EXEC_BITS) and not project_mode & EXEC_BITS


def _replace_kit_file(plan: Plan, entry: Entry) -> None:
    """Troca um arquivo atualizável pelo do kit, depois de conferir de novo os dois lados."""
    parts = entry.path.split("/")
    if any(is_git_name(part) for part in parts):
        raise _Blocked("fica dentro de uma pasta .git")
    src = plan.kit_root.joinpath(*parts)
    if _is_link(src):
        raise _Blocked("o arquivo do kit é um link simbólico")
    try:
        data = src.read_bytes()
        kit_mode = stat.S_IMODE(os.stat(src).st_mode)
    except OSError as exc:
        raise _Blocked(f"não foi possível ler o arquivo do kit: {_reason(exc)}") from exc
    if content_hash(data) != entry.kit_hash:
        raise _Blocked("o arquivo do kit mudou depois do plano; rode o plano de novo")
    kind, reason = _inspect(plan.dest_root, entry.path, plan.kit_root)
    if kind != "file":
        detail = reason or "não é mais um arquivo"
        raise _Blocked(f"o caminho mudou depois do plano e ficou como está ({detail})")
    target = plan.dest_root.joinpath(*parts)
    try:
        found = _hash_regular(target)
        project_mode = stat.S_IMODE(os.lstat(target).st_mode)
    except OSError as exc:
        raise _Blocked(f"não foi possível ler o arquivo do projeto: {_reason(exc)}") from exc
    if found != entry.found_hash:
        raise _Blocked("o projeto mudou o arquivo depois do plano, e ele ficou como está")
    _replace_atomically(data, target, _replaced_mode(project_mode, kit_mode))


def _replace(plan: Plan, entry: Entry) -> None:
    try:
        _replace_kit_file(plan, entry)
    except _Blocked as exc:
        entry.status = STATUS_BLOCKED
        entry.reason = str(exc)
    except OSError as exc:
        entry.status = STATUS_BLOCKED
        entry.reason = f"falha ao gravar: {_reason(exc)}"
    else:
        entry.copied = True


def apply_plan(plan: Plan) -> Plan:
    """Copia os arquivos novos, troca os atualizáveis (com --atualizar) e grava o registro. Nunca apaga.

    Com Ctrl-C no meio, para e grava o registro do que já copiou ou trocou.
    Com um kit mais antigo ou de outro ramo que o do registro, não grava nada,
    nem o registro.
    """
    if plan.kit_behind:
        plan.applied = True
        return plan
    try:
        for entry in plan.entries:
            if entry.copied:
                continue
            if entry.status == STATUS_NEW:
                _copy_new(plan, entry)
            elif entry.status == STATUS_UPDATABLE and plan.update:
                _replace(plan, entry)
    except KeyboardInterrupt:
        plan.interrupted = True
    plan.applied = True
    _save_record(plan)
    return plan


def _section(lines: list[str], title: str, mark: str, entries: list[Entry], *, reasons: bool) -> None:
    if not entries:
        return
    lines.extend(["", title])
    for entry in entries:
        suffix = f" ({entry.reason})" if reasons and entry.reason else ""
        lines.append(f"  {mark} {entry.path}{suffix}")


def _version_line(plan: Plan) -> str:
    if plan.kit_version.commit is not None:
        return f"  Versão do kit: {plan.kit_version.label()}"
    if plan.listing == LISTING_FOLDERS:
        return "  Versão do kit: desconhecida (o kit não é um checkout git)"
    return "  Versão do kit: desconhecida (o kit ainda não tem commit, ou o git não respondeu)"


def _record_line(plan: Plan) -> str:
    if plan.record is None:
        later = "" if plan.applied else "; o --aplicar o cria"
        return f"  Registro: {RECORD_REL} ainda não existe{later}"
    count = len(plan.record.files)
    return f"  Registro: {RECORD_REL}, com {count} arquivo{'s' if count != 1 else ''}, do kit {plan.record.kit.label()}"


def _unchecked_lines(plan: Plan) -> list[str]:
    """A marca de que a última aplicação veio de um kit que não pôde ser conferido com o commit do registro."""
    if plan.record is None or plan.record.unchecked is None:
        return []
    label = plan.record.unchecked.label()
    return [
        f"    A última aplicação veio de um kit que não pôde ser conferido com esse commit: {label}.",
        "    O registro mantém o commit acima como a referência contra a volta a uma versão antiga.",
    ]


def _name_list(names: list[str]) -> str:
    shown = [name[:MAX_LABEL] for name in names[:MAX_PROBLEMS_SHOWN]]
    more = f" e mais {len(names) - len(shown)}" if len(names) > len(shown) else ""
    return ", ".join(shown) + more


def _refused_lines(plan: Plan) -> list[str]:
    """Os caminhos e adaptadores do registro que um instalador anterior aceitava e que este põe de lado."""
    record = plan.record
    if record is None:
        return []
    lines = [
        f"    O registro cita {kind} que este instalador não aceita mais: {_name_list(names)}."
        for kind, names in (("caminhos", record.refused_paths), ("adaptadores", record.refused_adapters))
        if names
    ]
    if lines:
        lines.append("    O Windows não grava esses nomes como estão, e um instalador anterior os aceitava. Este")
        lines.append("    não os usa, e o registro seguinte sai sem eles. Os arquivos ficam no projeto como estão.")
    return lines


def _adapter_lines(plan: Plan) -> list[str]:
    chosen = ", ".join(plan.adapters) or "nenhum"
    if plan.adapter_source == ADAPTERS_FROM_RECORD:
        chosen += " (do registro)"
    elif plan.record is not None:
        before = ", ".join(plan.record.adapters) or "nenhum"
        chosen += f" (trocados com --trocar-adaptadores; o registro tinha: {before})"
    lines = [f"  Adaptadores: {chosen}"]
    if plan.missing_adapters:
        lines.append(f"  Adaptadores do registro que não existem mais no kit: {', '.join(plan.missing_adapters)}")
    outside = [a for a in plan.project_adapters if a not in plan.adapters]
    if outside:
        lines.append(f"  O projeto já tem adaptadores do kit fora da escolha: {', '.join(outside)}.")
        if plan.record is None:
            options = " ".join(f"--adaptador {a}" for a in outside)
            lines.append(f"    Sem registro, o instalador não os escolhe sozinho. Para atualizá-los, acrescente {options}.")
        else:
            lines.append("    Para incluí-los, liste com --adaptador todos os que o projeto deve ter e acrescente")
            lines.append("    --trocar-adaptadores.")
    others = [a for a in plan.available_adapters if a not in plan.adapters and a not in outside]
    if others:
        lines.append(f"  Outros adaptadores (--adaptador <categoria>/<id>): {', '.join(others)}")
    return lines


def _record_proof_lines(plan: Plan) -> list[str]:
    """O que o registro prova num kit sem o histórico para conferi-lo."""
    if plan.record is None:
        return [f"    Sem registro, {TRUST_OPTION} não muda nada."] if plan.trust_record else []
    if plan.trusts_record_alone:
        return [
            f"    Com {TRUST_OPTION}, a prova de que o projeto não mexeu é só o registro,",
            "    que não pode ser conferido com as versões que o kit publicou.",
        ]
    lines = ["    Sem o histórico, o registro não pode ser conferido e, sozinho, não troca nenhum arquivo."]
    if plan.trust_record:
        lines.append(f"    {TRUST_OPTION} não vale: o kit tem a pasta .git, e o histórico pode existir. Confira o git")
        lines.append("    do clone do kit e rode o plano de novo.")
    return lines


def _record_alone_lines(plan: Plan) -> list[str]:
    """O aviso dos arquivos que só o registro prova, sem o histórico do kit."""
    alone = [entry for entry in plan.entries if entry.record_only]
    if not alone:
        return []
    if plan.trusts_record_alone:
        return [
            "",
            f"Aviso: com {TRUST_OPTION}, {len(alone)} arquivo(s) têm só o registro como prova, sem conferência",
            "  com as versões que o kit publicou. Um registro mudado à mão faria o instalador trocar um arquivo",
            "  que o projeto mexeu. Confira o registro pelo histórico do git do projeto antes de aplicar.",
        ]
    return [
        "",
        f"Aviso: sem o histórico do kit, só o registro prova que o projeto não mexeu em {len(alone)} arquivo(s),",
        "  e ele não pode ser conferido. Esses arquivos ficam como conflito. Para trocá-los, use um",
        f"  clone do kit com histórico ou, se você confia no registro, rode de novo com {TRUST_OPTION}.",
        "  Antes de usar a opção, confira o registro pelo histórico do git do projeto e a versão do kit:",
        "  um kit mais antigo voltaria esses arquivos para a versão dele.",
    ]


def _history_lines(plan: Plan) -> list[str]:
    if not plan.update:
        return []
    if plan.history == HISTORY_OK:
        lines = ["  Histórico do kit: disponível"]
        if plan.trust_record:
            lines.append(f"    {TRUST_OPTION} não muda nada: o registro é conferido com as versões que o kit publicou.")
        return lines
    text = HISTORY_TEXT.get(plan.history, HISTORY_TEXT[HISTORY_FAILED])
    lines = [f"  Histórico do kit: indisponível ({text})"]
    lines.extend(_record_proof_lines(plan))
    lines.extend(_record_alone_lines(plan))
    unproven = [
        entry
        for entry in plan.entries
        if entry.status == STATUS_CONFLICT and entry.found_hash and entry.reason == CONFLICT_NO_PROOF
    ]
    if unproven:
        lines.extend(
            [
                "",
                "Aviso: sem o histórico do kit e sem registro, não há como provar que um arquivo diferente",
                f"  do kit está intocado. Ele fica como conflito ({len(unproven)} neste plano). Um clone",
                "  completo do kit tem o histórico que prova as versões que o kit já publicou.",
            ]
        )
    return lines


def _relation_lines(plan: Plan) -> list[str]:
    """O aviso quando o kit não é, com certeza, o que gravou o registro ou um mais novo."""
    if plan.record is None:
        return []
    recorded = plan.record.kit
    where = f"pelo kit {recorded.label()}" if recorded.commit is not None else "por um kit de versão desconhecida"
    if plan.kit_behind:
        return [
            "",
            "Aviso: o commit do kit que gravou o registro não está no histórico deste kit, que é mais",
            "  antigo ou de outro ramo. Nada deste kit é gravado no projeto: os novos ficam bloqueados, o que",
            "  difere do kit fica como conflito, e o --aplicar não grava nenhum arquivo nem o registro. Para",
            f"  instalar ou atualizar, use um kit que tenha esse commit. O registro foi gravado {where}.",
            "  Se esse commit foi reescrito (amend, rebase ou squash) e não existe em kit nenhum, veja a",
            '  saída em "O kit diante do registro", no scripts/README.md do kit.',
        ]
    if plan.kit_relation != RELATION_UNKNOWN:
        return []
    # Sem o histórico, só o registro aceito com --confiar-no-registro torna um arquivo atualizável.
    keeps = recorded.commit is not None and any(e.status in (STATUS_NEW, STATUS_UPDATABLE) for e in plan.entries)
    if not keeps and not plan.trusts_record_alone:
        return []
    lines = [
        "",
        "Aviso: sem o histórico deste kit, não há como saber se ele é mais novo que o kit que gravou",
        "  o registro.",
    ]
    if plan.trusts_record_alone:
        lines.append("  Confira a versão do kit antes de aplicar: um kit mais antigo voltaria os atualizáveis")
        lines.append("  para a versão dele.")
    if keeps:
        lines.append("  O --aplicar mantém no registro o commit do kit que o gravou, como a referência contra")
        lines.append("  a volta a uma versão antiga, e anota à parte o kit desta aplicação, que não pôde ser")
        lines.append("  conferido.")
    lines.append(f"  O registro foi gravado {where}.")
    return lines


def _local_change_lines(plan: Plan) -> list[str]:
    changed = plan.kit_local_changes
    if not changed:
        return []
    names = _name_list(changed)
    return [
        "",
        f"Aviso: o kit tem mudança local que não foi para commit em {len(changed)} arquivo(s): {names}.",
        "  O --aplicar grava no projeto a versão da pasta do kit, que o kit nunca publicou, e o registro",
        "  marca a versão do kit como modificada. Para levar só o que o kit publicou, faça o commit no",
        "  kit ou desfaça a mudança antes de aplicar.",
    ]


def _header(plan: Plan) -> list[str]:
    if plan.update:
        title = "Atualização do Symbiote-AI" if plan.applied else "Plano de atualização do Symbiote-AI"
    else:
        title = "Instalação do Symbiote-AI" if plan.applied else "Plano de instalação do Symbiote-AI"
    lines = [title, f"  Kit: {plan.kit_root}", _version_line(plan), f"  Destino: {plan.dest_root}"]
    lines.append(_record_line(plan))
    lines.extend(_unchecked_lines(plan))
    lines.extend(_refused_lines(plan))
    lines.extend(_adapter_lines(plan))
    lines.extend(_history_lines(plan))
    lines.extend(_relation_lines(plan))
    lines.extend(_local_change_lines(plan))
    if plan.listing == LISTING_FOLDERS:
        lines.extend(
            [
                "",
                "Aviso: o kit não é um checkout git. A lista veio das pastas do kit,",
                "  e um arquivo deixado nelas que não é do kit também entra. Ficam de fora .env, .dev.vars,",
                "  .envrc, *.pem, credentials*.json e node_modules/. Confira os arquivos novos antes de aplicar.",
            ]
        )
    return lines


def _copy_sections(plan: Plan, lines: list[str], group) -> None:
    if plan.applied:
        copied = [entry for entry in group(STATUS_NEW) if entry.copied]
        _section(lines, f"Copiados ({len(copied)}):", "+", copied, reasons=False)
        replaced = [entry for entry in group(STATUS_UPDATABLE) if entry.copied]
        if plan.update:
            _section(lines, f"Trocados pela versão do kit ({len(replaced)}):", "^", replaced, reasons=False)
        if plan.interrupted:
            left = [entry for entry in group(STATUS_NEW) + group(STATUS_UPDATABLE) if not entry.copied]
            _section(
                lines, f"Não copiados nem trocados, por causa da interrupção ({len(left)}):", "-", left, reasons=False
            )
        return
    new = group(STATUS_NEW)
    if plan.update:
        _section(lines, f"Novos ({len(new)}), copiados só com --aplicar:", "+", new, reasons=False)
        if new and plan.record is None:
            lines.append("  Sem registro, um arquivo que o projeto apagou de propósito também aparece como novo.")
            lines.append("  Confira a lista antes de aplicar.")
        updatable = group(STATUS_UPDATABLE)
        _section(
            lines,
            f"Atualizáveis ({len(updatable)}), o projeto não mexeu e o kit mudou; trocados só com --aplicar:",
            "^",
            updatable,
            reasons=True,
        )
        return
    _section(lines, f"Novos ({len(new)}), copiados só com --aplicar:", "+", new, reasons=False)


def _conflict_section(plan: Plan, lines: list[str], conflicts: list[Entry]) -> None:
    behind = "  Não funda nada deste kit: use um kit que tenha o commit do registro e rode o plano de novo."
    if plan.update:
        _section(
            lines,
            f"Conflitos ({len(conflicts)}), diferentes do arquivo do kit; ficam como estão:",
            "!",
            conflicts,
            reasons=True,
        )
        if conflicts and plan.kit_behind:
            lines.append(behind)
        elif conflicts:
            lines.append("  Compare cada um com o arquivo do kit e funda à mão pelo integrar, com a aprovação da pessoa.")
        return
    _section(
        lines,
        f"Conflitos ({len(conflicts)}), existem com conteúdo diferente e ficam como estão:",
        "!",
        conflicts,
        reasons=False,
    )
    if conflicts and plan.kit_behind:
        lines.append(behind)
    elif conflicts:
        lines.append("  Compare cada um com o arquivo do kit e decida no plano do integrar.")
        lines.append("  Sem --atualizar, o instalador não troca arquivo que já existe. Num projeto que já tem o kit,")
        lines.append("  o plano com --atualizar mostra quais o projeto não mexeu e podem ser trocados.")


def _dropped_mark_lines(plan: Plan) -> list[str]:
    """Os arquivos que o projeto tirou e cuja marca sai do registro com o adaptador deles."""
    dropped = plan.dropped_marks
    if not dropped or (plan.applied and not plan.record_written):
        return []
    count = len(dropped)
    if plan.applied:
        title = f"Saíram do registro ({count}): o projeto os tirou, e o adaptador deles saiu da escolha;"
    else:
        title = f"Saem do registro no --aplicar ({count}): o projeto os tirou, e o adaptador deles sai da escolha;"
    lines = ["", title, "  se o adaptador voltar com --adaptador e --trocar-adaptadores, eles voltam como novos:"]
    lines.extend(f"  - {rel}" for rel in dropped)
    return lines


def _body(plan: Plan) -> list[str]:
    lines: list[str] = []

    def group(status: str) -> list[Entry]:
        return [entry for entry in plan.entries if entry.status == status]

    _copy_sections(plan, lines, group)
    same = group(STATUS_SAME)
    _section(lines, f"Iguais ({len(same)}), nada a fazer:", "=", same, reasons=True)
    customized = group(STATUS_CUSTOMIZED)
    _section(
        lines,
        f"Personalizados ({len(customized)}), o projeto mexeu e o kit não mudou desde a instalação; ficam como estão:",
        "*",
        customized,
        reasons=False,
    )
    _conflict_section(plan, lines, group(STATUS_CONFLICT))
    merges = group(STATUS_MERGE)
    _section(
        lines,
        f"Fusões pendentes ({len(merges)}), ficam como estão para o integrar fundir com a sua aprovação:",
        "~",
        merges,
        reasons=True,
    )
    removed = group(STATUS_REMOVED)
    _section(
        lines,
        f"Removidos pelo projeto ({len(removed)}), o kit já os instalou e não os traz de volta:",
        "-",
        removed,
        reasons=False,
    )
    if any(adapter_of(entry.path) is not None for entry in removed):
        lines.append("  O arquivo de um adaptador volta como novo só depois que o adaptador sai do registro, com")
        lines.append("  --trocar-adaptadores, e é escolhido de novo.")
    lines.extend(_dropped_mark_lines(plan))
    left = group(STATUS_LEFT)
    _section(lines, f"Saíram do kit ({len(left)}), ficam como estão; o instalador nunca apaga:", "?", left, reasons=True)
    blocked = group(STATUS_BLOCKED)
    _section(lines, f"Bloqueados ({len(blocked)}), nada foi gravado neles:", "x", blocked, reasons=True)
    return lines


def _summary(plan: Plan) -> str:
    counts = plan.counts()
    parts = [f"copiados {counts['copiado']}" if plan.applied else f"novos {counts[STATUS_NEW]}"]
    if plan.update:
        parts.append(f"trocados {counts['trocado']}" if plan.applied else f"atualizáveis {counts[STATUS_UPDATABLE]}")
    parts += [
        f"iguais {counts[STATUS_SAME]}",
        f"conflitos {counts[STATUS_CONFLICT]}",
        f"fusões pendentes {counts[STATUS_MERGE]}",
        f"bloqueados {counts[STATUS_BLOCKED]}",
    ]
    extras = (
        ("personalizados", STATUS_CUSTOMIZED),
        ("removidos pelo projeto", STATUS_REMOVED),
        ("saíram do kit", STATUS_LEFT),
    )
    parts += [f"{label} {counts[status]}" for label, status in extras if plan.update or counts[status]]
    return f"Resumo: {', '.join(parts)}."


def _record_result(plan: Plan) -> str:
    if plan.kit_behind:
        return "O registro de instalação ficou como está: o kit é mais antigo ou de outro ramo que o que o gravou."
    if plan.record_error:
        return f"O registro de instalação não foi gravado: {plan.record_error}."
    if plan.record_written:
        return f"Registro gravado em {RECORD_REL}."
    if plan.record is not None:
        return "O registro de instalação já estava em dia."
    return "Nada foi instalado, e o registro de instalação não foi criado."


def _closing(plan: Plan) -> list[str]:
    lines: list[str] = []
    if plan.interrupted and plan.update:
        lines.append(
            "Interrompido com Ctrl-C: a atualização parou no meio, e cada arquivo copiado ou trocado está inteiro. "
            "Rode de novo com --atualizar --aplicar para terminar; o que já foi feito aparece como igual."
        )
    elif plan.interrupted:
        lines.append(
            "Interrompido com Ctrl-C: a cópia parou no meio, e cada arquivo copiado está inteiro. "
            "Rode de novo com --aplicar para copiar o resto; o que já foi copiado aparece como igual."
        )
    if not plan.applied and plan.kit_behind:
        lines.append(
            "Nada foi gravado. Com este kit, o --aplicar também não grava nada: use um kit que tenha o commit "
            "do registro."
        )
        return lines
    if not plan.applied and plan.update:
        trust = f" {TRUST_OPTION}" if plan.trust_record else ""
        lines.append(
            "Nada foi gravado. Para copiar os novos, trocar os atualizáveis e gravar o registro, "
            f"rode de novo com --atualizar --aplicar{trust}."
        )
        return lines
    if not plan.applied:
        lines.append(
            "Nada foi gravado. Para copiar só os arquivos novos e gravar o registro, rode de novo com --aplicar."
        )
        return lines
    lines.append(_record_result(plan))
    if plan.kit_behind:
        lines.append("Nada deste kit foi gravado no projeto, e nenhum arquivo foi apagado.")
    elif plan.update:
        lines.append("Só os arquivos atualizáveis foram trocados, e nenhum arquivo foi apagado.")
    elif plan.record_written and plan.record is not None:
        lines.append("Fora o registro de instalação, nenhum arquivo que já existia foi alterado ou apagado.")
    else:
        lines.append("Nenhum arquivo que já existia foi alterado ou apagado.")
    return lines


def render_text(plan: Plan) -> str:
    lines = _header(plan)
    lines.extend(_body(plan))
    if plan.kit_only:
        lines.extend(["", "Ficam só no kit e não são instalados: " + ", ".join(plan.kit_only) + "."])
    if any(e.path.endswith(".env.example") and e.status in (STATUS_NEW, STATUS_SAME) for e in plan.entries):
        lines.append(
            "Segredos: o kit traz arquivos .env.example. Antes de criar um .env, "
            "confira se o .gitignore do projeto o ignora."
        )
    lines.extend(["", _summary(plan)])
    lines.extend(_closing(plan))
    return "\n".join(lines) + "\n"


def _record_json(plan: Plan) -> dict:
    record = plan.record
    return {
        "caminho": RECORD_REL,
        "encontrado": record is not None,
        "arquivos": len(record.files) if record is not None else 0,
        "kit": record.kit.as_json() if record is not None else None,
        RECORD_UNCHECKED_KEY: record.unchecked.as_json() if record is not None and record.unchecked else None,
        "adaptadores": list(record.adapters) if record is not None else None,
        "caminhos_recusados": list(record.refused_paths) if record is not None else [],
        "adaptadores_recusados": list(record.refused_adapters) if record is not None else [],
        "gravado": plan.record_written,
        "erro": plan.record_error,
    }


def render_json(plan: Plan) -> dict:
    return {
        "versao": 1,
        "modo": "aplicar" if plan.applied else "plano",
        "operacao": "atualizar" if plan.update else "instalar",
        "historico_do_kit": plan.history,
        "confiar_no_registro": plan.trust_record,
        "kit_frente_ao_registro": plan.kit_relation,
        "kit": str(plan.kit_root),
        "kit_versao": plan.kit_version.as_json(),
        "kit_mudancas_locais": list(plan.kit_local_changes),
        "destino": str(plan.dest_root),
        "registro": _record_json(plan),
        "adaptadores": list(plan.adapters),
        "adaptadores_origem": plan.adapter_source,
        "adaptadores_fora_do_kit": list(plan.missing_adapters),
        "adaptadores_no_projeto": list(plan.project_adapters),
        "adaptadores_disponiveis": list(plan.available_adapters),
        "removidos_que_saem_do_registro": list(plan.dropped_marks),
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
        help=(
            "copia os arquivos novos, troca os atualizáveis quando há --atualizar e grava o registro; "
            "nunca apaga"
        ),
    )
    parser.add_argument(
        "--atualizar",
        action="store_true",
        help=(
            "modo de atualizar: mostra também os arquivos que o projeto não mexeu e que mudaram no kit, "
            "que o --aplicar troca"
        ),
    )
    parser.add_argument(
        TRUST_OPTION,
        action="store_true",
        help=(
            "só com --atualizar: num kit sem histórico do git (zip, clone raso ou parcial), aceita o registro de "
            "instalação como única prova de que o projeto não mexeu num arquivo; com histórico, não muda nada"
        ),
    )
    parser.add_argument(
        "--adaptador",
        action="append",
        default=[],
        metavar="CATEGORIA/ID",
        help=(
            "inclui um adaptador de adapters/ (ex.: stacks/react); repita para mais de um; "
            "o padrão é nenhum, ou os do registro de instalação"
        ),
    )
    parser.add_argument(
        "--trocar-adaptadores",
        action="store_true",
        help="troca os adaptadores do registro pelos de --adaptador (nenhum, se não houver)",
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


def _json_text(data: object, indent: int | None = 2) -> str:
    """O JSON com os acentos como estão.

    Um nome que não é UTF-8 válido chega do git ou do disco com um substituto
    solto, que o UTF-8 não grava: ele sai escapado, como num JSON em ASCII.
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
        plan = build_plan(
            kit,
            args.destino,
            args.adaptador,
            replace_adapters=args.trocar_adaptadores,
            update=args.atualizar,
            trust_record=args.confiar_no_registro,
        )
    except KitListingError as exc:
        return _fail(f"{exc} Confira o checkout do kit e rode o plano de novo. Nada foi gravado.", args.json)
    except UsageError as exc:
        return _fail(str(exc), args.json)
    except RecordError as exc:
        return _fail(
            f"{exc}. Nada foi gravado. Confira o arquivo pelo histórico do git do projeto antes de rodar de novo",
            args.json,
        )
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
        _print_json(render_json(plan))
    else:
        sys.stdout.write(render_text(plan))
    return plan.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
