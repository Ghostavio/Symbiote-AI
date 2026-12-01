#!/usr/bin/env python3
"""Confere a pasta wiki/ do kit, a fonte do Wiki do GitHub.

O workflow .github/workflows/wiki.yml copia wiki/ para o Wiki byte a byte, sem
converter nada. Por isso as páginas usam endereços completos, e este script
confere, sem ler o Markdown de verdade, só pelo texto cru:

a. wiki/ só tem arquivos comuns na raiz, com nome de página;
b. Home.md, _Sidebar.md e _Footer.md existem, e toda outra página tem link na
   _Sidebar.md fora de comentário HTML e de bloco de código cercado;
c. cada endereço https://github.com/<repositório>/ do texto aponta para uma
   página de wiki/, ou para um arquivo ou uma pasta que existe, na main;
d. nenhum destino de link é relativo, nem dentro de bloco de código.

Sai com 0 sem problema, 1 com a lista dos problemas e 2 em erro de uso. Não
escreve nada. Só usa a biblioteca padrão.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote

KIT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORIO_PADRAO = "Ghostavio/Symbiote-AI"
USO = """Uso: python3 scripts/check-wiki.py [--raiz <raiz do kit>] [--repositorio DONO/NOME]

Confere a pasta wiki/, que o workflow do Wiki copia para o Wiki do GitHub sem
mudar nada. O padrão da --raiz é a pasta acima de scripts/, e o do
--repositorio, Ghostavio/Symbiote-AI. Sai com 0 sem problema, 1 com a lista
dos problemas e 2 em erro de uso."""

# Letras sem acento, números e hífen, começando por letra ou número; mais as duas especiais.
NOME_DE_PAGINA = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9-]*|_Sidebar|_Footer)\.md")
RESERVADOS = {"con", "prn", "aux", "nul"} | {f"{nome}{n}" for nome in ("com", "lpt") for n in range(1, 10)}
OBRIGATORIAS = ("Home.md", "_Sidebar.md", "_Footer.md")
PERMITIDOS = ("https://", "http://", "mailto:", "#")
FORMA_DO_REPOSITORIO = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")

# Os destinos de link no texto cru: link ou imagem em linha, atributos href, src e srcset, e definição
# de referência, que começa a linha depois só de espaço, > ou marcador de lista, com rótulo que pode ter
# escape e quebra de linha. A nota de rodapé [^1]: não é link.
EM_LINHA = re.compile(r"\]\(\s*(<[^>\n]*>|[^\s)]*)")
REFERENCIA = re.compile(r"(?m)^(?:[ \t>]|[-+*][ \t]|\d{1,9}[.)][ \t])*\[(?!\^)(?:\\.|[^\\\[\]])+\]:[ \t]*\n?[ \t>]*(<[^>\n]*>|\S+)")
ATRIBUTO = re.compile(r"""\b(href|srcset|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)
LINK_DO_WIKI = re.compile(r"\[\[[^\n]*?\]\]")
# O que o Wiki não mostra: comentário HTML e bloco de código cercado por três crases ou três tis ou mais.
# Sem fecho, os dois vão até o fim do texto, como no GitHub.
OCULTO = re.compile(r"<!--.*?(?:-->|\Z)|^ {0,3}(?P<cerca>(?P<letra>[`~])(?P=letra){2,}).*?"
                    r"(?:^ {0,3}(?P=cerca)(?P=letra)*[ \t]*$|\Z)", re.DOTALL | re.MULTILINE)
CODIGO = "A conferência lê o texto cru, e isso vale também dentro de bloco de código."


def mostrar(texto: str) -> str:
    """O texto com cada caractere de controle ou quebra de linha trocado por <U+XXXX>."""
    return "".join(f"<U+{ord(c):04X}>" if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in texto)


def linha_de(texto: str, posicao: int) -> int:
    return texto.count("\n", 0, posicao) + 1


def ler_pasta(wiki: Path, anotar) -> dict[str, str | None]:
    """Regra a: as páginas de wiki/, pelo nome, com o texto; None se o texto não é UTF-8."""
    paginas: dict[str, str | None] = {}
    vistos: dict[str, str] = {}
    for entrada in sorted(os.scandir(wiki), key=lambda item: item.name):
        nome = entrada.name
        if entrada.is_symlink():
            erro = "é um link simbólico; o Wiki só recebe arquivos comuns"
        elif entrada.is_dir():
            erro = "é uma pasta; as páginas ficam na raiz de wiki/, sem subpasta"
        elif not entrada.is_file():
            erro = "não é um arquivo comum"
        elif not NOME_DE_PAGINA.fullmatch(nome):
            erro = "nome fora da regra: use letras sem acento, números e hífen, começando por letra ou número, e .md no fim"
        elif nome[:-3].lower() in RESERVADOS:
            erro = "nome que o Windows reserva"
        elif nome.lower() in vistos:
            erro = f"só difere de wiki/{vistos[nome.lower()]} por maiúsculas"
        else:
            erro = None
        if erro:
            anotar(f"wiki/{nome}", 0, erro)
            continue
        vistos[nome.lower()] = nome
        dados = Path(entrada.path).read_bytes()
        try:
            paginas[nome] = dados.decode("utf-8")
        except UnicodeDecodeError as exc:
            anotar(f"wiki/{nome}", dados.count(b"\n", 0, exc.start) + 1, "não está em UTF-8")
            paginas[nome] = None
    return paginas


def conferir_endereco(raiz: Path, paginas: dict, repo: str, resto: str) -> str | None:
    """Regra c: o problema de um endereço https://github.com/<repo>/<resto>, ou None."""
    caminho = re.split(r"[?#]", resto, maxsplit=1)[0]
    tipo, barra, depois = caminho.partition("/")
    if tipo == "wiki":
        nome = unquote(depois) if barra else "Home"
        if f"{nome}.md" not in paginas:
            return f'a página "{nome}" não existe em wiki/ (as maiúsculas contam)'
        return None
    if tipo not in ("blob", "tree", "raw"):
        return None
    ramo, _, interno = depois.partition("/")
    if ramo != "main":
        return f'{tipo} em "{ramo}": use main, como em https://github.com/{repo}/{tipo}/main/<caminho>'
    partes = [parte for parte in unquote(interno).split("/") if parte]
    if ".." in partes:
        return f'o caminho "{interno}" tem ..; aponte direto para o arquivo ou a pasta'
    if ".git" in partes:
        return f'o caminho "{interno}" entra na pasta .git'
    atual = raiz
    for parte in partes:
        if not atual.is_dir() or parte not in os.listdir(atual):
            return f'"{interno}" não existe no repositório (as maiúsculas contam)'
        atual = atual / parte
        if atual.is_symlink():
            return f'"{interno}" passa por um link simbólico'
    if tipo == "tree" and not atual.is_dir():
        return f'"{interno}" não é uma pasta; para um arquivo, use blob'
    if tipo != "tree" and not atual.is_file():
        return f'"{interno}" não é um arquivo; para uma pasta, use tree'
    return None


def destinos(texto: str):
    """Regra d: cada destino de link do texto cru, com a posição dele."""
    for padrao in (EM_LINHA, REFERENCIA):
        for achado in padrao.finditer(texto):
            yield achado.start(1), achado.group(1)
    for achado in ATRIBUTO.finditer(texto):
        valor = achado.group(achado.lastindex)
        candidatos = [item.split()[0] for item in valor.split(",") if item.strip()]
        for destino in candidatos if achado.group(1).lower() == "srcset" else [valor]:
            yield achado.start(achado.lastindex), destino


def conferir_texto(raiz: Path, paginas: dict, repo: str, nome: str, texto: str, anotar) -> None:
    caminho = f"wiki/{nome}"
    # Como no GitHub, CRLF e CR sozinho também terminam a linha.
    texto = re.sub(r"\r\n?", "\n", texto)
    for posicao, destino in destinos(texto):
        if destino.startswith("<") and destino.endswith(">"):
            destino = destino[1:-1]
        if not destino.startswith(PERMITIDOS):
            anotar(caminho, linha_de(texto, posicao),
                   f'destino relativo "{destino}": use o endereço completo, que começa com https://. {CODIGO}')
    for achado in LINK_DO_WIKI.finditer(texto):
        anotar(caminho, linha_de(texto, achado.start()),
               f'link do Wiki "{achado.group()}": use o endereço completo, num link [texto](https://...). {CODIGO}')
    for posicao, resto in enderecos_do_repo(repo, texto):
        problema = conferir_endereco(raiz, paginas, repo, resto)
        if problema:
            anotar(caminho, linha_de(texto, posicao), problema)


def enderecos_do_repo(repo: str, texto: str):
    """Cada endereço https://github.com/<repo>/ do texto, com a posição e o resto do caminho.

    Como no GitHub, o dono e o nome valem com qualquer caixa, a barra de tabela separa
    a célula, e a pontuação e os *, _ e ~ do fim ficam fora do endereço."""
    padrao = re.compile(r"https://github\.com/(?i:" + re.escape(repo) + r")/([^\s<>()\[\]\"'`|]*)")
    for achado in padrao.finditer(texto):
        yield achado.start(), achado.group(1).rstrip(".,;:!?*_~")


def paginas_na_barra(repo: str, texto: str) -> set[str]:
    """Regra b: as páginas com link visível na _Sidebar.md, fora de comentário HTML e de bloco cercado."""
    nomes = set()
    for _, resto in enderecos_do_repo(repo, OCULTO.sub("", re.sub(r"\r\n?", "\n", texto))):
        caminho = re.split(r"[?#]", resto, maxsplit=1)[0]
        tipo, barra, depois = caminho.partition("/")
        if tipo == "wiki":
            nomes.add(f"{unquote(depois) if barra else 'Home'}.md")
    return nomes


def check(raiz, repo: str) -> list[str]:
    """Confere wiki/ da raiz dada e devolve os problemas, um por linha, em ordem de arquivo e linha."""
    raiz = Path(raiz)
    wiki = raiz / "wiki"
    problemas: list[tuple[str, int, str]] = []

    def anotar(caminho: str, linha: int, mensagem: str) -> None:
        problemas.append((caminho, linha, mensagem))

    if wiki.is_symlink():
        anotar("wiki", 0, "é um link simbólico; use uma pasta comum")
    elif not wiki.is_dir():
        anotar("wiki", 0, "a pasta não existe")
    else:
        paginas = ler_pasta(wiki, anotar)
        for nome in OBRIGATORIAS:
            if nome not in paginas:
                anotar(f"wiki/{nome}", 0, "falta a página, que o Wiki exige")
        na_barra = paginas_na_barra(repo, paginas.get("_Sidebar.md") or "")
        for nome, texto in paginas.items():
            if nome not in OBRIGATORIAS and nome not in na_barra:
                anotar(f"wiki/{nome}", 0, "a página não tem link na _Sidebar.md")
            if texto is not None:
                conferir_texto(raiz, paginas, repo, nome, texto, anotar)
    problemas.sort(key=lambda item: item[:2])
    return [
        f"{mostrar(caminho)}:{linha}: {mostrar(mensagem)}" if linha else f"{mostrar(caminho)}: {mostrar(mensagem)}"
        for caminho, linha, mensagem in problemas
    ]


def erro_de_uso(mensagem: str) -> int:
    print(f"check-wiki.py: erro de uso: {mostrar(mensagem)}", file=sys.stderr)
    print(USO.splitlines()[0], file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    opcoes = {"--raiz": str(KIT_ROOT), "--repositorio": REPOSITORIO_PADRAO}
    while args:
        nome, igual, valor = args.pop(0).partition("=")
        if nome in ("-h", "--help", "--ajuda") and not igual:
            print(USO)
            return 0
        if nome not in opcoes:
            return erro_de_uso(f"opção desconhecida: {nome}")
        if not igual:
            if not args:
                return erro_de_uso(f"falta o valor de {nome}")
            valor = args.pop(0)
        opcoes[nome] = valor
    raiz, repo = Path(opcoes["--raiz"]), opcoes["--repositorio"]
    if not FORMA_DO_REPOSITORIO.fullmatch(repo):
        return erro_de_uso(f'o --repositorio tem a forma DONO/NOME, e veio "{repo}"')
    if not raiz.is_dir():
        return erro_de_uso(f"a raiz não é uma pasta: {raiz}")
    problemas = check(raiz, repo)
    for linha in problemas:
        print(linha)
    if problemas:
        print(f"{len(problemas)} problema{'s' if len(problemas) > 1 else ''} em wiki/.")
        return 1
    print("wiki/ sem problemas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
