#!/usr/bin/env python3
"""Validate repository consistency for Symbiote-AI.

Checks:
1. Wrapper parity & target integrity across:
   - processes/<name>.md (canonical procedures, plus optional alias_of redirects)
   - .claude/skills/<name>/SKILL.md (Claude Code)
   - .agents/skills/<name>/SKILL.md (Antigravity, Gemini CLI, Codex, Agent Skills)
   - .cursor/rules/<name>.mdc (excluding alwaysApply context rules)
   - AGENTS.md and GEMINI.md (including Antigravity's 24 KB per-file rule cap)
   - .github/copilot-instructions.md
2. Local relative markdown links across all .md and .mdc files.
3. Shell scripts under scripts/ and .claude/integrations/: shebang, executable
   bit, and bash syntax check (bash -n, plus /bin/bash -n when available).
4. Optional adapters under adapters/<category>/<id>/: manifest schema, matching
   category/id, detection signals, referenced files, optional JSON/skills, and
   portability of adapter skill bodies (no local file links that break when
   copied to processes/<name>.md).
5. Optional i18n manifest under i18n/i18n.json: locale schema, non-symlink
   paths inside the repo, reciprocal links between canonical and translated
   READMEs, and H2 section count checks against canonical pt-BR docs
   (semantic section correspondence and switcher placement are checked in review).
6. Optional install manifest under scripts/install-manifest.json: every tracked
   file (git ls-files, or a walk outside git) is classified in exactly one of
   install, kit_only and adapters, and every install entry still matches a file.
   The manifest format, the matching rules and the file listing come from
   scripts/install-kit.py, so the validator and the installer read the same list.
7. Optional release version consistency (automatically checked on kit repos with
   scripts/install-manifest.json, or explicitly against --release-tag vX.Y.Z):
   CHANGELOG.md, install.sh, .claude-plugin/plugin.json,
   .claude-plugin/marketplace.json, README.md, and README.en.md all agree on the
   same released version tag.
"""

from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_YAML_BLOCK_HEADER_RE = re.compile(
    r"^([|>])(?:([+-])([1-9])?|([1-9])([+-])?)?(?:[ \t]+#.*|[ \t]*)$"
)
_YAML_PLAIN_KEY_RE = re.compile(
    r"^([^\s#&*!%@`?\[\]{},'\"](?:.*?[^ \t])?)[ \t]*:(?:[ \t]+(.*)|[ \t]*)$"
)
_YAML_AFTER_KEY_RE = re.compile(r"^[ \t]*:(?:[ \t]+(.*)|[ \t]*)$")
_YAML_TRAILING_COMMENT_RE = re.compile(r"^[ \t]*(?:#.*)?$")
_YAML_PLAIN_NULLS = frozenset({"null", "Null", "NULL", "~"})
_YAML_UNSUPPORTED_VALUE_PREFIXES = ("&", "*", "!", "%", "@", "`")
_YAML_DOUBLE_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\u0085",
    "_": "\u00a0",
    "L": "\u2028",
    "P": "\u2029",
}
_BLOCKQUOTE_STEP_RE = re.compile(r"^ {0,3}>[ \t]?")
_LIST_MARKER_RE = re.compile(r"^([ \t]*)([-+*]|\d{1,9}[.)])(?:([ \t]+)(.*)|[ \t]*)$")
_FENCE_BODY_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
_BLOCK_START_RE = re.compile(r"^[ \t]*(?:`{3,}|~{3,}|#{1,6}(?:[ \t]|$))")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
INLINE_CODE_RE = re.compile(r"(?P<ticks>`+)(?!`)(?:(?!(?P=ticks))[^\n])+?(?P=ticks)")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_LINK_DEST_RE = re.compile(
    r"\]\(\s*(<[^<>\n]+>|[^\s()]+)(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?\s*\)"
)
REF_LINK_DEF_RE = re.compile(
    r"(?m)^(?:[ \t>]|[-+*][ \t]|\d{1,9}[.)][ \t])*\[(?!\^)((?:\\.|[^\\\[\]])+)\]:"
    r"[ \t]*(?:\n[ \t>]*)?(<[^<>\n]*>|[^\s<>]+)"
    r"(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*$"
)
HTML_TAG_RE = re.compile(r"<[A-Za-z][^<>\n]*>")
HTML_LINK_ATTR_RE = re.compile(
    r"""(?<=[\s/])(href|srcset|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""",
    re.IGNORECASE,
)
UPPER_PLACEHOLDER_RE = re.compile(r"\A[A-Z0-9_]+\Z")
URI_SCHEME_RE = re.compile(r"\A([A-Za-z][A-Za-z0-9+.-]+):")
MAX_RULE_BYTES = 24_000
ADAPTER_CATEGORIES = {
    "stacks": "stack",
    "cloud": "cloud",
    "observability": "observability",
}
ADAPTER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
ADAPTER_DETECT_KEYS = ("files", "packages", "directories")
LOCALE_CODE_RE = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
H2_HEADING_RE = re.compile(r"(?m)^## [^\r\n]+")


def _decode_yaml_double_escape(text: str, pos: int) -> tuple[str, int] | None:
    if pos >= len(text):
        return None
    ch = text[pos]
    if ch in _YAML_DOUBLE_ESCAPES:
        return _YAML_DOUBLE_ESCAPES[ch], pos + 1
    if ch in ("x", "u", "U"):
        width = {"x": 2, "u": 4, "U": 8}[ch]
        hex_str = text[pos + 1 : pos + 1 + width]
        if len(hex_str) != width or not all(c in "0123456789abcdefABCDEF" for c in hex_str):
            return None
        try:
            return chr(int(hex_str, 16)), pos + 1 + width
        except ValueError:
            return None
    return None


def _is_yaml_doc_marker(line: str) -> bool:
    return line in ("---", "...") or line.startswith(("--- ", "---\t", "... ", "...\t"))


def _strip_yaml_plain_comment(text: str) -> tuple[str, bool]:
    for idx, ch in enumerate(text):
        if ch == "#" and (idx == 0 or text[idx - 1] in (" ", "\t")):
            return text[:idx].rstrip(" \t"), True
    return text.rstrip(" \t"), False


def _has_yaml_plain_mapping_colon(text: str) -> bool:
    return text.endswith(":") or ": " in text or ":\t" in text


def _parse_yaml_mapping_key_line(line: str) -> tuple[str, str] | None:
    if not line or line[0] in (" ", "\t") or line == "-" or line.startswith(("- ", "-\t")):
        return None
    if line.startswith('"'):
        out: list[str] = []
        pos = 1
        while pos < len(line):
            ch = line[pos]
            if ch == "\\":
                decoded = _decode_yaml_double_escape(line, pos + 1)
                if decoded is None:
                    return None
                val, pos = decoded
                out.append(val)
            elif ch == '"':
                match = _YAML_AFTER_KEY_RE.match(line[pos + 1 :])
                if not match:
                    return None
                return "".join(out), (match.group(1) or "")
            else:
                out.append(ch)
                pos += 1
        return None
    if line.startswith("'"):
        out = []
        pos = 1
        while pos < len(line):
            ch = line[pos]
            if ch == "'":
                if pos + 1 < len(line) and line[pos + 1] == "'":
                    out.append("'")
                    pos += 2
                else:
                    match = _YAML_AFTER_KEY_RE.match(line[pos + 1 :])
                    if not match:
                        return None
                    return "".join(out), (match.group(1) or "")
            else:
                out.append(ch)
                pos += 1
        return None
    match = _YAML_PLAIN_KEY_RE.match(line)
    if not match:
        return None
    return match.group(1), (match.group(2) or "")


def _is_yaml_mapping_line(stripped: str) -> bool:
    if stripped == "?" or stripped.startswith(("? ", "?\t")):
        return True
    if stripped.startswith(('"', "'")):
        return _parse_yaml_mapping_key_line(stripped) is not None
    plain, _ = _strip_yaml_plain_comment(stripped)
    return _has_yaml_plain_mapping_colon(plain)


def _fold_yaml_block_lines(lines: list[str]) -> str:
    parts: list[str] = []
    prev_kind: str | None = None
    empty_count = 0
    for line in lines:
        if line == "":
            empty_count += 1
            continue
        kind = "more" if line[0] in (" ", "\t") else "normal"
        if prev_kind is None:
            if empty_count:
                parts.append("\n" * empty_count)
        elif prev_kind == "normal" and kind == "normal":
            parts.append(" " if empty_count == 0 else "\n" * empty_count)
        else:
            parts.append("\n" * (empty_count + 1))
        parts.append(line)
        prev_kind = kind
        empty_count = 0
    return "".join(parts)


def _parse_yaml_block_scalar(
    header: str, lines: list[str], next_idx: int
) -> tuple[str, int] | None:
    match = _YAML_BLOCK_HEADER_RE.match(header)
    if not match:
        return None
    style = match.group(1)
    chomp = match.group(2) or match.group(5) or ""
    indent_str = match.group(3) or match.group(4)
    explicit_indent = int(indent_str) if indent_str else None

    raw_lines: list[str] = []
    idx = next_idx
    block_indent = 0

    if explicit_indent is not None:
        block_indent = explicit_indent
        while idx < len(lines):
            line = lines[idx]
            if line.strip(" ") == "":
                raw_lines.append(line)
                idx += 1
            else:
                lead_spaces = len(line) - len(line.lstrip(" "))
                if lead_spaces >= block_indent:
                    raw_lines.append(line)
                    idx += 1
                else:
                    break
    else:
        max_blank_spaces = 0
        while idx < len(lines) and lines[idx].strip(" ") == "":
            max_blank_spaces = max(max_blank_spaces, len(lines[idx]))
            raw_lines.append(lines[idx])
            idx += 1
        if idx < len(lines):
            lead_spaces = len(lines[idx]) - len(lines[idx].lstrip(" "))
            if lead_spaces >= 1:
                if max_blank_spaces > lead_spaces:
                    return None
                block_indent = lead_spaces
                while idx < len(lines):
                    line = lines[idx]
                    if line.strip(" ") == "":
                        raw_lines.append(line)
                        idx += 1
                    else:
                        ls = len(line) - len(line.lstrip(" "))
                        if ls >= block_indent:
                            raw_lines.append(line)
                            idx += 1
                        else:
                            break

    if block_indent == 0:
        return ("\n" * len(raw_lines) if chomp == "+" else ""), idx

    stripped = [
        line[block_indent:] if len(line) >= block_indent else ""
        for line in raw_lines
    ]
    trailing_empty = 0
    while stripped and stripped[-1] == "":
        stripped.pop()
        trailing_empty += 1

    if not stripped:
        return ("\n" * trailing_empty if chomp == "+" else ""), idx

    body = "\n".join(stripped) if style == "|" else _fold_yaml_block_lines(stripped)
    if chomp == "-":
        return body, idx
    if chomp == "+":
        return body + "\n" + ("\n" * trailing_empty), idx
    return body + "\n", idx


def _parse_yaml_double_quoted(
    first_text: str, lines: list[str], start_idx: int
) -> tuple[str, int] | None:
    out: list[str] = []
    trimmable_from = 0
    line_idx = start_idx
    cur = first_text
    pos = 1

    while True:
        while pos < len(cur):
            ch = cur[pos]
            if ch == "\\":
                if pos + 1 == len(cur):
                    line_idx += 1
                    if line_idx >= len(lines):
                        return None
                    cur = lines[line_idx]
                    if _is_yaml_doc_marker(cur):
                        return None
                    pos = len(cur) - len(cur.lstrip(" \t"))
                    trimmable_from = len(out)
                    continue
                decoded = _decode_yaml_double_escape(cur, pos + 1)
                if decoded is None:
                    return None
                val, pos = decoded
                out.append(val)
                trimmable_from = len(out)
            elif ch == '"':
                if not _YAML_TRAILING_COMMENT_RE.match(cur[pos + 1 :]):
                    return None
                return "".join(out), line_idx + 1
            else:
                out.append(ch)
                if ch not in (" ", "\t"):
                    trimmable_from = len(out)
                pos += 1

        del out[trimmable_from:]
        empty_lines = 0
        while True:
            line_idx += 1
            if line_idx >= len(lines):
                return None
            cur = lines[line_idx]
            if _is_yaml_doc_marker(cur):
                return None
            stripped = cur.lstrip(" \t")
            if stripped == "":
                empty_lines += 1
                continue
            out.append(" " if empty_lines == 0 else "\n" * empty_lines)
            trimmable_from = len(out)
            pos = len(cur) - len(stripped)
            break


def _parse_yaml_single_quoted(
    first_text: str, lines: list[str], start_idx: int
) -> tuple[str, int] | None:
    out: list[str] = []
    trimmable_from = 0
    line_idx = start_idx
    cur = first_text
    pos = 1

    while True:
        while pos < len(cur):
            ch = cur[pos]
            if ch == "'":
                if pos + 1 < len(cur) and cur[pos + 1] == "'":
                    out.append("'")
                    trimmable_from = len(out)
                    pos += 2
                else:
                    if not _YAML_TRAILING_COMMENT_RE.match(cur[pos + 1 :]):
                        return None
                    return "".join(out), line_idx + 1
            else:
                out.append(ch)
                if ch not in (" ", "\t"):
                    trimmable_from = len(out)
                pos += 1

        del out[trimmable_from:]
        empty_lines = 0
        while True:
            line_idx += 1
            if line_idx >= len(lines):
                return None
            cur = lines[line_idx]
            if _is_yaml_doc_marker(cur):
                return None
            stripped = cur.lstrip(" \t")
            if stripped == "":
                empty_lines += 1
                continue
            out.append(" " if empty_lines == 0 else "\n" * empty_lines)
            trimmable_from = len(out)
            pos = len(cur) - len(stripped)
            break


def _parse_yaml_plain_scalar(
    first_text: str, lines: list[str], start_idx: int
) -> tuple[str, int] | None:
    first_part, has_comment = _strip_yaml_plain_comment(first_text)
    if _has_yaml_plain_mapping_colon(first_part):
        return None
    parts = [first_part]
    idx = start_idx + 1
    if not has_comment:
        pending_empty = 0
        while idx < len(lines):
            line = lines[idx]
            stripped = line.lstrip(" \t")
            if stripped == "":
                pending_empty += 1
                idx += 1
                continue
            if line[0] != " ":
                break
            if stripped.startswith("#"):
                break
            cont_part, cont_comment = _strip_yaml_plain_comment(stripped)
            if _has_yaml_plain_mapping_colon(cont_part):
                return None
            parts.append(" " if pending_empty == 0 else "\n" * pending_empty)
            parts.append(cont_part)
            pending_empty = 0
            idx += 1
            if cont_comment:
                break
    raw = "".join(parts)
    if raw in _YAML_PLAIN_NULLS:
        return "", idx
    return raw, idx


def _skip_yaml_flow_collection(
    first_text: str, lines: list[str], start_idx: int
) -> int | None:
    stack: list[str] = []
    in_double = False
    in_single = False
    line_idx = start_idx
    cur = first_text

    while True:
        pos = 0
        while pos < len(cur):
            ch = cur[pos]
            if in_double:
                if ch == "\\":
                    pos += 2
                    continue
                if ch == '"':
                    in_double = False
            elif in_single:
                if ch == "'":
                    if pos + 1 < len(cur) and cur[pos + 1] == "'":
                        pos += 2
                        continue
                    in_single = False
            else:
                if ch == "#" and (pos == 0 or cur[pos - 1] in (" ", "\t")):
                    break
                if ch == '"':
                    in_double = True
                elif ch == "'":
                    in_single = True
                elif ch == "[":
                    stack.append("]")
                elif ch == "{":
                    stack.append("}")
                elif ch in ("]", "}"):
                    if not stack or stack[-1] != ch:
                        return None
                    stack.pop()
                    if not stack:
                        if not _YAML_TRAILING_COMMENT_RE.match(cur[pos + 1 :]):
                            return None
                        return line_idx + 1
            pos += 1

        line_idx += 1
        if line_idx >= len(lines):
            return None
        cur = lines[line_idx]


def _skip_yaml_indented_block(
    lines: list[str], start_idx: int, allow_zero_seq: bool = False
) -> int:
    idx = start_idx
    while idx < len(lines):
        line = lines[idx]
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        if line[0] in (" ", "\t"):
            idx += 1
            continue
        if allow_zero_seq and (line == "-" or line.startswith(("- ", "-\t"))):
            idx += 1
            continue
        break
    return idx


def _parse_yaml_scalar_value(
    rest: str, lines: list[str], line_idx: int
) -> tuple[str | None, int] | None:
    """Parse a YAML value starting at `rest` on `lines[line_idx]`.

    Returns:
      - (scalar_str, next_idx) for a scalar string (or "" for null/empty)
      - (None, next_idx) for a valid non-scalar collection (sequence/mapping)
      - None if the YAML syntax is invalid or uses unsupported constructs
    """
    if rest[0] in ("|", ">"):
        parsed = _parse_yaml_block_scalar(rest, lines, line_idx + 1)
        return parsed if parsed is not None else None
    if rest.startswith('"'):
        parsed = _parse_yaml_double_quoted(rest, lines, line_idx)
        return parsed if parsed is not None else None
    if rest.startswith("'"):
        parsed = _parse_yaml_single_quoted(rest, lines, line_idx)
        return parsed if parsed is not None else None
    if rest[0] in ("[", "{"):
        next_idx = _skip_yaml_flow_collection(rest, lines, line_idx)
        return (None, next_idx) if next_idx is not None else None
    if rest[0] in _YAML_UNSUPPORTED_VALUE_PREFIXES:
        return None
    if rest in ("-", "?") or rest.startswith(("- ", "-\t", "? ", "?\t")):
        return None
    parsed = _parse_yaml_plain_scalar(rest, lines, line_idx)
    return parsed if parsed is not None else None


def _dedent_yaml_mapping_lines(lines: list[str]) -> list[str] | None:
    base_indent: int | None = None
    for line in lines:
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        base_indent = len(line) - len(line.lstrip(" "))
        if line[base_indent : base_indent + 1] == "\t":
            return None
        break

    if not base_indent:
        return lines

    prefix = " " * base_indent
    dedented: list[str] = []
    for line in lines:
        if line.startswith(prefix):
            dedented.append(line[base_indent:])
            continue
        stripped = line.lstrip(" \t")
        if not stripped:
            dedented.append("" if line.strip(" ") == "" else line.lstrip(" "))
            continue
        if stripped.startswith("#"):
            dedented.append(stripped)
            continue
        return None
    return dedented


def parse_frontmatter(text: str) -> dict[str, str] | None:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return None
    lines = _dedent_yaml_mapping_lines(re.split(r"\r?\n", match.group(1)))
    if lines is None:
        return None
    fields: dict[str, str] = {}
    idx = 0

    while idx < len(lines):
        line = lines[idx]
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue

        parsed_key = _parse_yaml_mapping_key_line(line)
        if parsed_key is None:
            return None
        key, raw_rest = parsed_key
        rest = raw_rest.lstrip(" \t")

        if not rest or rest.startswith("#"):
            probe = idx + 1
            while probe < len(lines):
                p_stripped = lines[probe].lstrip(" \t")
                if not p_stripped or p_stripped.startswith("#"):
                    probe += 1
                    continue
                break

            if probe >= len(lines):
                fields[key] = ""
                idx = probe
                continue

            next_line = lines[probe]
            if next_line == "-" or next_line.startswith(("- ", "-\t")):
                idx = _skip_yaml_indented_block(lines, probe, allow_zero_seq=True)
                continue
            if next_line[0] not in (" ", "\t"):
                fields[key] = ""
                idx = probe
                continue

            first_stripped = next_line.lstrip(" \t")
            if first_stripped == "-" or first_stripped.startswith(("- ", "-\t")):
                idx = _skip_yaml_indented_block(lines, probe)
                continue
            if _is_yaml_mapping_line(first_stripped):
                idx = _skip_yaml_indented_block(lines, probe)
                continue

            parsed_val = _parse_yaml_scalar_value(first_stripped, lines, probe)
            if parsed_val is None:
                return None
            val, idx = parsed_val
            if val is not None:
                fields[key] = val
            continue

        parsed_val = _parse_yaml_scalar_value(rest, lines, idx)
        if parsed_val is None:
            return None
        val, idx = parsed_val
        if val is not None:
            fields[key] = val

    return fields


def _has_angle_brackets(value: str) -> bool:
    return "<" in value or ">" in value


def _leading_indent(line: str, start_col: int = 0) -> int:
    col = start_col
    for ch in line:
        if ch == " ":
            col += 1
        elif ch == "\t":
            col += 4 - (col % 4)
        else:
            break
    return col - start_col


def _strip_blockquotes(line: str, max_depth: int | None = None) -> tuple[int, str]:
    depth = 0
    rest = line
    while max_depth is None or depth < max_depth:
        match = _BLOCKQUOTE_STEP_RE.match(rest)
        if not match:
            break
        depth += 1
        rest = rest[match.end() :]
    return depth, rest


def _parse_list_marker(line: str, active_container_indent: int) -> tuple[int, int, str] | None:
    match = _LIST_MARKER_RE.match(line)
    if not match:
        return None
    prefix, symbol, sep, after = match.group(1), match.group(2), match.group(3) or "", match.group(4) or ""
    marker_indent = _leading_indent(prefix)
    if marker_indent > active_container_indent + 3:
        return None
    if not after.strip(" \t"):
        content_indent = marker_indent + len(symbol) + 1
    else:
        after_symbol = marker_indent + len(symbol)
        sep_width = _leading_indent(sep, start_col=after_symbol)
        content_indent = after_symbol + (1 if sep_width > 4 else sep_width)
    return marker_indent, content_indent, after


def _strip_code_blocks(text: str) -> str:
    """Remove GFM fenced code blocks (tracking list/quote containers & indent) and 4-space code blocks."""
    normalized = re.sub(r"\r\n?", "\n", text)
    out: list[str] = []
    in_fence: tuple[str, int, int, int] | None = None
    quote_depth_ctx = 0
    list_indents: list[int] = []
    prev_blank = True
    in_indented_code = False

    for line in normalized.split("\n"):
        if in_fence is not None:
            fence_char, fence_len, fence_container, fence_qdepth = in_fence
            qdepth, after_q = _strip_blockquotes(line, max_depth=fence_qdepth)
            if qdepth < fence_qdepth:
                in_fence = None
                list_indents = []
                in_indented_code = False
                quote_depth_ctx = qdepth
            else:
                if not after_q.strip(" \t"):
                    out.append("")
                    continue
                indent = _leading_indent(after_q)
                if fence_container > 0 and indent < fence_container:
                    in_fence = None
                    while list_indents and list_indents[-1] > indent:
                        list_indents.pop()
                else:
                    stripped_after = after_q.lstrip(" \t")
                    if indent <= fence_container + 3 and re.fullmatch(
                        rf"{re.escape(fence_char)}{{{fence_len},}}[ \t]*", stripped_after
                    ):
                        in_fence = None
                        prev_blank = False
                    out.append("")
                    continue

        qdepth, after_q = _strip_blockquotes(line)
        if qdepth != quote_depth_ctx:
            list_indents = []
            in_indented_code = False
            quote_depth_ctx = qdepth

        if not after_q.strip(" \t"):
            prev_blank = True
            out.append("")
            continue

        indent = _leading_indent(after_q)
        while (
            list_indents
            and indent < list_indents[-1]
            and (
                prev_blank
                or _LIST_MARKER_RE.match(after_q)
                or _BLOCK_START_RE.match(after_q)
            )
        ):
            list_indents.pop()

        container_indent = list_indents[-1] if list_indents else 0

        if indent >= container_indent + 4 and (in_indented_code or prev_blank):
            in_indented_code = True
            prev_blank = False
            out.append("")
            continue

        in_indented_code = False

        fence_match = _FENCE_BODY_RE.match(after_q)
        if fence_match and indent <= container_indent + 3:
            fence_str = fence_match.group(2)
            info = fence_match.group(3)
            if fence_str[0] == "~" or "`" not in info:
                in_fence = (fence_str[0], len(fence_str), container_indent, qdepth)
                prev_blank = False
                out.append("")
                continue

        remaining = after_q
        base_col = 0
        opened_fence_in_list = False
        while True:
            parsed = _parse_list_marker(remaining, container_indent - base_col)
            if parsed is None:
                break
            rel_marker_indent, rel_content_indent, after_marker = parsed
            abs_marker_indent = base_col + rel_marker_indent
            abs_content_indent = base_col + rel_content_indent
            while list_indents and list_indents[-1] > abs_marker_indent:
                list_indents.pop()
            list_indents.append(abs_content_indent)
            container_indent = abs_content_indent
            base_col = abs_content_indent
            remaining = after_marker
            inner_fence = _FENCE_BODY_RE.match(remaining)
            if inner_fence:
                inner_indent = _leading_indent(inner_fence.group(1))
                fence_str = inner_fence.group(2)
                info = inner_fence.group(3)
                if inner_indent <= 3 and (fence_str[0] == "~" or "`" not in info):
                    in_fence = (fence_str[0], len(fence_str), container_indent, qdepth)
                    opened_fence_in_list = True
                    break

        if opened_fence_in_list:
            prev_blank = False
            out.append("")
            continue

        prev_blank = False
        out.append(line)

    return "\n".join(out)


def strip_non_link_regions(text: str) -> str:
    text = _strip_code_blocks(text)
    text = INLINE_CODE_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    return text


def _is_external_target(target: str) -> bool:
    if target.startswith("//"):
        return True
    scheme_match = URI_SCHEME_RE.match(target)
    if scheme_match:
        return scheme_match.group(1).lower() != "file"
    return False


def _normalize_local_link_target(raw: str) -> str | None:
    raw = raw.strip()
    if not raw:
        return None
    if raw.startswith("<") and raw.endswith(">"):
        inner = raw[1:-1].strip()
        if not inner or UPPER_PLACEHOLDER_RE.fullmatch(inner):
            return None
        target = inner
    else:
        if "<" in raw and ">" in raw:
            return None
        target = raw
    if not target or target.startswith("#") or _is_external_target(target):
        return None
    return target


def extract_local_links(text: str) -> list[str]:
    cleaned = strip_non_link_regions(text)
    links: list[str] = []
    for match in MD_LINK_RE.finditer(cleaned):
        raw = match.group(1).strip()
        if not raw or raw.startswith("#") or _is_external_target(raw):
            continue
        if "<" in raw and ">" in raw:
            continue
        links.append(raw)
    return links


def extract_adapter_skill_local_links(text: str) -> list[str]:
    """Extract all GFM/HTML local link targets from an adapter SKILL.md outside code/comments."""
    cleaned = strip_non_link_regions(text)
    links: list[str] = []
    for match in INLINE_LINK_DEST_RE.finditer(cleaned):
        target = _normalize_local_link_target(match.group(1))
        if target is not None:
            links.append(target)
    for match in REF_LINK_DEF_RE.finditer(cleaned):
        target = _normalize_local_link_target(match.group(2))
        if target is not None:
            links.append(target)
    for tag_match in HTML_TAG_RE.finditer(cleaned):
        tag_text = tag_match.group(0)
        for attr_match in HTML_LINK_ATTR_RE.finditer(tag_text):
            attr_name = attr_match.group(1).lower()
            value = next(g for g in attr_match.groups()[1:] if g is not None)
            candidates = (
                [item.split()[0] for item in value.split(",") if item.strip()]
                if attr_name == "srcset"
                else [value]
            )
            for candidate in candidates:
                target = _normalize_local_link_target(candidate)
                if target is not None:
                    links.append(target)
    return links


def _resolved_local_targets(source_file: Path, content: str) -> set[Path]:
    return {
        (source_file.parent / target.split("#", 1)[0]).resolve()
        for target in extract_local_links(content)
        if target.split("#", 1)[0] and not target.startswith("/")
    }


def _validate_skill_dir(
    skills_dir: Path,
    rel_prefix: str,
    label: str,
    canonicals: dict[str, Path],
    canonical_aliases: dict[str, tuple[Path, str, str]],
    valid_aliases: dict[str, str],
) -> list[str]:
    errors: list[str] = []
    found: set[str] = set()
    aliases_found: set[str] = set()

    if not skills_dir.is_dir():
        return [f"Missing required directory: {rel_prefix}/"]

    for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        skill_name = skill_dir.name
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file():
            errors.append(f"{rel_prefix}/{skill_name}: missing SKILL.md")
            continue
        content = skill_file.read_text(encoding="utf-8")
        fm = parse_frontmatter(content)
        if not fm or fm.get("name") != skill_name or not fm.get("description", "").strip():
            errors.append(
                f"{rel_prefix}/{skill_name}/SKILL.md: invalid or incomplete frontmatter"
            )
            continue
        if _has_angle_brackets(fm["description"]):
            errors.append(
                f"{rel_prefix}/{skill_name}/SKILL.md: frontmatter description must not contain '<' or '>'"
            )

        alias_of = fm.get("alias_of", "").strip()
        if alias_of:
            if skill_name not in canonical_aliases:
                errors.append(
                    f"{rel_prefix}/{skill_name}/SKILL.md: alias_of '{alias_of}' "
                    f"has no canonical alias processes/{skill_name}.md"
                )
                continue
            canonical_target = canonical_aliases[skill_name][1]
            if alias_of != canonical_target:
                errors.append(
                    f"{rel_prefix}/{skill_name}/SKILL.md: alias_of '{alias_of}' "
                    f"disagrees with processes/{skill_name}.md (expected '{canonical_target}')"
                )
                continue
            if canonical_target not in canonicals:
                continue
            aliases_found.add(skill_name)
            expected_rel = f"processes/{canonical_target}.md"
            expected_target = canonicals[canonical_target].resolve()
            if expected_target not in _resolved_local_targets(skill_file, content):
                errors.append(
                    f"{rel_prefix}/{skill_name}/SKILL.md: must link directly to {expected_rel}"
                )
        else:
            expected_rel = f"processes/{skill_name}.md"
            if skill_name in canonical_aliases:
                canonical_target = canonical_aliases[skill_name][1]
                errors.append(
                    f"{rel_prefix}/{skill_name}/SKILL.md: must declare "
                    f"alias_of: {canonical_target} to match processes/{skill_name}.md"
                )
            elif skill_name not in canonicals:
                errors.append(
                    f"{rel_prefix}/{skill_name}/SKILL.md: no matching canonical {expected_rel}"
                )
            else:
                found.add(skill_name)
                expected_target = canonicals[skill_name].resolve()
                if expected_target not in _resolved_local_targets(skill_file, content):
                    errors.append(
                        f"{rel_prefix}/{skill_name}/SKILL.md: must link directly to {expected_rel}"
                    )

    for name in sorted(canonicals):
        if name not in found:
            errors.append(f"Missing {label} wrapper: {rel_prefix}/{name}/SKILL.md")
    for alias_name in sorted(valid_aliases):
        if alias_name not in aliases_found:
            errors.append(f"Missing {label} alias wrapper: {rel_prefix}/{alias_name}/SKILL.md")

    return errors


def validate_wrappers(root: Path) -> list[str]:
    errors: list[str] = []
    processes_dir = root / "processes"
    claude_skills_dir = root / ".claude" / "skills"
    agents_skills_dir = root / ".agents" / "skills"
    cursor_rules_dir = root / ".cursor" / "rules"
    agents_file = root / "AGENTS.md"
    gemini_file = root / "GEMINI.md"
    copilot_file = root / ".github" / "copilot-instructions.md"

    if not processes_dir.is_dir():
        return ["Missing required directory: processes/"]

    canonicals: dict[str, Path] = {}
    canonical_aliases: dict[str, tuple[Path, str, str]] = {}
    for md_file in sorted(processes_dir.glob("*.md")):
        name = md_file.stem
        content = md_file.read_text(encoding="utf-8")
        fm = parse_frontmatter(content)
        if not fm:
            if FRONTMATTER_RE.match(content):
                errors.append(f"processes/{md_file.name}: invalid YAML frontmatter")
            else:
                errors.append(f"processes/{md_file.name}: missing YAML frontmatter")
            continue
        if fm.get("name") != name:
            errors.append(
                f"processes/{md_file.name}: frontmatter name '{fm.get('name', '')}' "
                f"does not match filename '{name}'"
            )
        description = fm.get("description", "")
        if not description.strip():
            errors.append(f"processes/{md_file.name}: missing frontmatter description")
        elif _has_angle_brackets(description):
            errors.append(
                f"processes/{md_file.name}: frontmatter description must not contain '<' or '>'"
            )

        alias_of = fm.get("alias_of", "").strip()
        if alias_of:
            canonical_aliases[name] = (md_file, alias_of, content)
        else:
            canonicals[name] = md_file

    # Validate canonical alias_of entries point directly to a primary canonical
    valid_aliases: dict[str, str] = {}
    for alias_name, (alias_file, target_name, content) in sorted(canonical_aliases.items()):
        if target_name not in canonicals:
            errors.append(
                f"processes/{alias_file.name}: alias_of '{target_name}' does not point "
                f"to a primary canonical processes/{target_name}.md"
            )
        else:
            valid_aliases[alias_name] = target_name
            expected_target = canonicals[target_name].resolve()
            if expected_target not in _resolved_local_targets(alias_file, content):
                errors.append(
                    f"processes/{alias_file.name}: alias must link directly to "
                    f"processes/{target_name}.md"
                )

    # Skill wrappers: Claude Code (.claude/skills) and open Agent Skills (.agents/skills)
    errors.extend(
        _validate_skill_dir(
            claude_skills_dir,
            ".claude/skills",
            "Claude Code",
            canonicals,
            canonical_aliases,
            valid_aliases,
        )
    )
    errors.extend(
        _validate_skill_dir(
            agents_skills_dir,
            ".agents/skills",
            "Agent Skills",
            canonicals,
            canonical_aliases,
            valid_aliases,
        )
    )

    # Cursor rule wrappers
    cursor_found: set[str] = set()
    cursor_aliases_found: set[str] = set()
    if cursor_rules_dir.is_dir():
        for rule_file in sorted(cursor_rules_dir.glob("*.mdc")):
            content = rule_file.read_text(encoding="utf-8")
            fm = parse_frontmatter(content)
            if fm is None:
                if FRONTMATTER_RE.match(content):
                    errors.append(f".cursor/rules/{rule_file.name}: invalid YAML frontmatter")
                else:
                    errors.append(f".cursor/rules/{rule_file.name}: missing frontmatter")
                continue
            if fm.get("alwaysApply", "").lower() == "true":
                continue
            rule_name = rule_file.stem
            description = fm.get("description", "")
            if not description.strip():
                errors.append(f".cursor/rules/{rule_file.name}: missing frontmatter description")
            elif _has_angle_brackets(description):
                errors.append(
                    f".cursor/rules/{rule_file.name}: frontmatter description must not contain '<' or '>'"
                )

            alias_of = fm.get("alias_of", "").strip()
            if alias_of:
                if rule_name not in canonical_aliases:
                    errors.append(
                        f".cursor/rules/{rule_file.name}: alias_of '{alias_of}' "
                        f"has no canonical alias processes/{rule_name}.md"
                    )
                    continue
                canonical_target = canonical_aliases[rule_name][1]
                if alias_of != canonical_target:
                    errors.append(
                        f".cursor/rules/{rule_file.name}: alias_of '{alias_of}' "
                        f"disagrees with processes/{rule_name}.md (expected '{canonical_target}')"
                    )
                    continue
                if canonical_target not in canonicals:
                    continue
                cursor_aliases_found.add(rule_name)
                expected_rel = f"processes/{canonical_target}.md"
                if expected_rel not in content:
                    errors.append(
                        f".cursor/rules/{rule_file.name}: does not reference {expected_rel}"
                    )
            else:
                expected_rel = f"processes/{rule_name}.md"
                if rule_name in canonical_aliases:
                    canonical_target = canonical_aliases[rule_name][1]
                    errors.append(
                        f".cursor/rules/{rule_file.name}: must declare "
                        f"alias_of: {canonical_target} to match processes/{rule_name}.md"
                    )
                elif rule_name not in canonicals:
                    errors.append(
                        f".cursor/rules/{rule_file.name}: no matching canonical {expected_rel}"
                    )
                else:
                    cursor_found.add(rule_name)
                    if expected_rel not in content:
                        errors.append(
                            f".cursor/rules/{rule_file.name}: does not reference {expected_rel}"
                        )
    else:
        errors.append("Missing required directory: .cursor/rules/")

    agents_text = agents_file.read_text(encoding="utf-8") if agents_file.is_file() else ""
    if not agents_file.is_file():
        errors.append("Missing required file: AGENTS.md")
    elif agents_file.stat().st_size > MAX_RULE_BYTES:
        errors.append(
            f"AGENTS.md: exceeds Antigravity {MAX_RULE_BYTES}-byte per-file rule cap"
        )

    if not gemini_file.is_file():
        errors.append("Missing required file: GEMINI.md")
    else:
        gemini_text = gemini_file.read_text(encoding="utf-8")
        if gemini_file.stat().st_size > MAX_RULE_BYTES:
            errors.append(
                f"GEMINI.md: exceeds Antigravity {MAX_RULE_BYTES}-byte per-file rule cap"
            )
        if agents_file.is_file() and agents_file.resolve() not in _resolved_local_targets(
            gemini_file, gemini_text
        ):
            errors.append("GEMINI.md: must link to AGENTS.md")

    copilot_text = copilot_file.read_text(encoding="utf-8") if copilot_file.is_file() else ""
    if not copilot_file.is_file():
        errors.append("Missing required file: .github/copilot-instructions.md")

    for name in sorted(canonicals):
        if name not in cursor_found:
            errors.append(f"Missing Cursor wrapper: .cursor/rules/{name}.mdc")
        if agents_file.is_file() and f"(processes/{name}.md)" not in agents_text:
            errors.append(f"AGENTS.md: missing link to processes/{name}.md")
        if copilot_file.is_file() and f"(../processes/{name}.md)" not in copilot_text:
            errors.append(
                f".github/copilot-instructions.md: missing link to ../processes/{name}.md"
            )

    for alias_name in sorted(valid_aliases):
        if alias_name not in cursor_aliases_found:
            errors.append(f"Missing Cursor alias wrapper: .cursor/rules/{alias_name}.mdc")

    return errors


def _declared_adapter_skill_files(root: Path) -> set[Path]:
    """Return resolved SKILL.md paths declared in adapters/*/*/adapter.json files.skills."""
    skill_files: set[Path] = set()
    adapters_root = root / "adapters"
    if not adapters_root.is_dir():
        return skill_files
    for category_dir_name in ADAPTER_CATEGORIES:
        category_dir = adapters_root / category_dir_name
        if not category_dir.is_dir():
            continue
        for adapter_dir in sorted(p for p in category_dir.iterdir() if p.is_dir()):
            manifest_path = adapter_dir / "adapter.json"
            if manifest_path.is_symlink() or not manifest_path.is_file():
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if not isinstance(manifest, dict):
                continue
            files = manifest.get("files")
            if not isinstance(files, dict) or not isinstance(files.get("skills"), list):
                continue
            for raw_skill in files["skills"]:
                resolved_skill = _resolve_inside_adapter(root, adapter_dir, raw_skill)
                if resolved_skill is None:
                    continue
                skill_md = resolved_skill / "SKILL.md"
                if not skill_md.is_symlink() and skill_md.is_file():
                    skill_files.add(skill_md.resolve())
    return skill_files


def validate_links(root: Path) -> list[str]:
    errors: list[str] = []
    adapter_skill_files = _declared_adapter_skill_files(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.parts:
            continue
        if path.suffix not in (".md", ".mdc"):
            continue
        if path.resolve() in adapter_skill_files:
            continue
        rel_file = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        for target in extract_local_links(text):
            target_path = target.split("#", 1)[0]
            if not target_path:
                continue
            if target_path.startswith("/"):
                errors.append(
                    f"{rel_file}: root-relative link '{target}' should be relative"
                )
                continue
            resolved = (path.parent / target_path).resolve()
            if not resolved.exists():
                errors.append(f"{rel_file}: broken local link '{target}'")
    return errors


def _bash_interpreters() -> list[str]:
    interpreters: list[str] = []
    found_bash = shutil.which("bash")
    if found_bash:
        interpreters.append(found_bash)
    if Path("/bin/bash").is_file() and "/bin/bash" not in interpreters:
        interpreters.append("/bin/bash")
    return interpreters


def validate_shell_scripts(root: Path) -> list[str]:
    errors: list[str] = []
    search_roots = [root / "scripts", root / ".claude" / "integrations"]
    interpreters = _bash_interpreters()
    if not interpreters:
        return ["No bash interpreter found to validate shell scripts"]

    scripts: list[Path] = []
    for base in search_roots:
        if base.is_dir():
            scripts.extend(sorted(base.rglob("*.sh")))

    for script in scripts:
        rel_script = script.relative_to(root).as_posix()
        first_line = script.read_text(encoding="utf-8").splitlines()[:1]
        if not first_line or not first_line[0].startswith("#!"):
            errors.append(f"{rel_script}: missing shebang line")
        if not os.access(script, os.X_OK):
            errors.append(f"{rel_script}: file is not executable (chmod +x)")
        for bash_bin in interpreters:
            result = subprocess.run(
                [bash_bin, "-n", str(script)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode != 0:
                detail = result.stderr.strip() or result.stdout.strip()
                errors.append(f"{rel_script}: '{bash_bin} -n' failed: {detail}")
    return errors


def _has_symlink_component(base: Path, rel: Path) -> bool:
    current = base
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _resolve_inside_adapter(root: Path, adapter_dir: Path, rel_path: object) -> Path | None:
    if not isinstance(rel_path, str) or not rel_path.strip():
        return None
    candidate = Path(rel_path)
    if candidate.is_absolute():
        return None
    if _has_symlink_component(adapter_dir, candidate):
        return None
    repo_root = root.resolve()
    adapter_root = adapter_dir.resolve()
    if not adapter_root.is_relative_to(repo_root):
        return None
    resolved = (adapter_root / candidate).resolve()
    if (
        not resolved.is_relative_to(adapter_root)
        or not resolved.is_relative_to(repo_root)
        or resolved == adapter_root
    ):
        return None
    return resolved


def validate_adapters(root: Path) -> list[str]:
    errors: list[str] = []
    repo_root = root.resolve()
    adapters_dir = root / "adapters"
    if not adapters_dir.exists() and not adapters_dir.is_symlink():
        return []
    if adapters_dir.is_symlink():
        return ["adapters: symlinks are not allowed for adapters directory"]
    if not adapters_dir.is_dir():
        return ["adapters: expected a directory"]

    for entry in sorted(adapters_dir.iterdir()):
        if entry.is_symlink():
            errors.append(
                f"adapters/{entry.name}: symlinks are not allowed inside adapters/"
            )
            continue
        if entry.is_file():
            if entry.name != "README.md":
                errors.append(
                    f"adapters/{entry.name}: unexpected file (only README.md and category directories are allowed)"
                )
            continue
        if entry.name not in ADAPTER_CATEGORIES:
            errors.append(
                f"adapters/{entry.name}: unsupported category directory "
                f"(expected one of {', '.join(sorted(ADAPTER_CATEGORIES))})"
            )
            continue

        expected_category = ADAPTER_CATEGORIES[entry.name]
        for adapter_dir in sorted(entry.iterdir()):
            rel_adapter = adapter_dir.relative_to(root).as_posix()
            if adapter_dir.is_symlink():
                errors.append(
                    f"{rel_adapter}: symlinks are not allowed for adapter directories"
                )
                continue
            if adapter_dir.is_file():
                if adapter_dir.name != "README.md":
                    errors.append(
                        f"{rel_adapter}: unexpected file inside category directory"
                    )
                continue
            if not adapter_dir.resolve().is_relative_to(repo_root):
                errors.append(
                    f"{rel_adapter}: adapter directory resolves outside repository root"
                )
                continue
            if not ADAPTER_ID_RE.match(adapter_dir.name):
                errors.append(
                    f"{rel_adapter}: invalid adapter id '{adapter_dir.name}' (use lowercase kebab-case)"
                )

            manifest_path = adapter_dir / "adapter.json"
            rel_manifest = manifest_path.relative_to(root).as_posix()
            if manifest_path.is_symlink():
                errors.append(f"{rel_manifest}: symlinks are not allowed for adapter.json")
                continue
            if not manifest_path.is_file():
                errors.append(f"{rel_adapter}: missing adapter.json")
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel_manifest}: invalid JSON ({exc.msg})")
                continue
            if not isinstance(manifest, dict):
                errors.append(f"{rel_manifest}: manifest must be a JSON object")
                continue

            adapter_id = manifest.get("id")
            if adapter_id != adapter_dir.name:
                errors.append(
                    f"{rel_manifest}: id '{adapter_id}' does not match directory '{adapter_dir.name}'"
                )
            if manifest.get("category") != expected_category:
                errors.append(
                    f"{rel_manifest}: category '{manifest.get('category')}' does not match "
                    f"parent directory '{entry.name}' (expected '{expected_category}')"
                )
            for field in ("name", "description"):
                value = manifest.get(field)
                if not isinstance(value, str) or not value.strip():
                    errors.append(f"{rel_manifest}: missing or invalid '{field}'")
            if "version" in manifest:
                version = manifest["version"]
                if not isinstance(version, str) or not version.strip():
                    errors.append(f"{rel_manifest}: 'version' must be a non-empty string")

            detect = manifest.get("detect")
            if not isinstance(detect, dict):
                errors.append(f"{rel_manifest}: missing or invalid 'detect' object")
            else:
                unknown_detect = sorted(set(detect) - set(ADAPTER_DETECT_KEYS))
                if unknown_detect:
                    errors.append(
                        f"{rel_manifest}: unsupported detect key(s): {', '.join(unknown_detect)}"
                    )
                has_signal = False
                for key in ADAPTER_DETECT_KEYS:
                    if key not in detect:
                        continue
                    items = detect[key]
                    if not isinstance(items, list) or not all(
                        isinstance(item, str) and item.strip() for item in items
                    ):
                        errors.append(
                            f"{rel_manifest}: detect.{key} must be a list of non-empty strings"
                        )
                    elif items:
                        has_signal = True
                if not has_signal:
                    errors.append(
                        f"{rel_manifest}: detect must declare at least one signal in files, packages, or directories"
                    )

            if "commands" in manifest:
                commands = manifest["commands"]
                if not isinstance(commands, dict) or not all(
                    isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip()
                    for k, v in commands.items()
                ):
                    errors.append(
                        f"{rel_manifest}: 'commands' must map non-empty strings to non-empty strings"
                    )

            files = manifest.get("files")
            if not isinstance(files, dict):
                errors.append(f"{rel_manifest}: missing or invalid 'files' object")
                continue

            for req_key in ("conventions", "review_checks"):
                raw_path = files.get(req_key)
                resolved = _resolve_inside_adapter(root, adapter_dir, raw_path)
                if resolved is None:
                    errors.append(
                        f"{rel_manifest}: files.{req_key} must be a non-symlink relative path inside the adapter directory"
                    )
                elif not resolved.is_file():
                    errors.append(
                        f"{rel_manifest}: files.{req_key} target '{raw_path}' does not exist"
                    )

            if "editor_settings" in files:
                raw_editor = files["editor_settings"]
                resolved_editor = _resolve_inside_adapter(root, adapter_dir, raw_editor)
                if resolved_editor is None:
                    errors.append(
                        f"{rel_manifest}: files.editor_settings must be a non-symlink relative path inside the adapter directory"
                    )
                elif not resolved_editor.is_file():
                    errors.append(
                        f"{rel_manifest}: files.editor_settings target '{raw_editor}' does not exist"
                    )
                else:
                    try:
                        parsed_editor = json.loads(resolved_editor.read_text(encoding="utf-8"))
                    except json.JSONDecodeError as exc:
                        errors.append(
                            f"{rel_adapter}/{raw_editor}: invalid JSON ({exc.msg})"
                        )
                    else:
                        if not isinstance(parsed_editor, dict):
                            errors.append(
                                f"{rel_adapter}/{raw_editor}: editor settings must be a JSON object"
                            )

            if "skills" in files:
                raw_skills = files["skills"]
                if not isinstance(raw_skills, list):
                    errors.append(f"{rel_manifest}: files.skills must be a list of relative paths")
                else:
                    seen_in_adapter: dict[str, str] = {}
                    for raw_skill in raw_skills:
                        resolved_skill = _resolve_inside_adapter(root, adapter_dir, raw_skill)
                        if resolved_skill is None:
                            errors.append(
                                f"{rel_manifest}: files.skills entry '{raw_skill}' must be a non-symlink path inside the adapter directory"
                            )
                            continue
                        skill_md = resolved_skill / "SKILL.md"
                        if skill_md.is_symlink():
                            errors.append(
                                f"{rel_adapter}/{raw_skill}/SKILL.md: symlinks are not allowed"
                            )
                            continue
                        if not resolved_skill.is_dir() or not skill_md.is_file():
                            errors.append(
                                f"{rel_manifest}: files.skills entry '{raw_skill}' must contain SKILL.md"
                            )
                            continue
                        skill_content = skill_md.read_text(encoding="utf-8")
                        fm = parse_frontmatter(skill_content)
                        if not fm or fm.get("name") != resolved_skill.name or not fm.get("description", "").strip():
                            errors.append(
                                f"{rel_adapter}/{raw_skill}/SKILL.md: invalid or incomplete frontmatter"
                            )
                            continue
                        if _has_angle_brackets(fm["description"]):
                            errors.append(
                                f"{rel_adapter}/{raw_skill}/SKILL.md: frontmatter description must not contain '<' or '>'"
                            )
                        skill_name = fm["name"]
                        skill_ref = f"{rel_adapter}/{raw_skill}/SKILL.md"
                        if skill_name in seen_in_adapter:
                            errors.append(
                                f"{skill_ref}: duplicate skill name '{skill_name}' within adapter "
                                f"(already declared at {seen_in_adapter[skill_name]})"
                            )
                        else:
                            seen_in_adapter[skill_name] = skill_ref
                        for target in extract_adapter_skill_local_links(skill_content):
                            errors.append(
                                f"{skill_ref}: local link '{target}' breaks when copied to "
                                f"processes/{skill_name}.md (reference sibling skills or docs by name instead)"
                            )

    return errors


def find_adapter_skill_collisions(
    root: Path, adapter_dirs: list[Path] | None = None
) -> list[str]:
    """Check selected adapters for skill name collisions against each other and processes/."""
    collisions: list[str] = []
    repo_root = root.resolve()
    processes_dir = root / "processes"
    existing_processes = (
        {p.stem for p in processes_dir.glob("*.md") if p.is_file()}
        if processes_dir.is_dir()
        else set()
    )

    if adapter_dirs is None:
        adapter_dirs = []
        adapters_dir = root / "adapters"
        if adapters_dir.is_dir() and not adapters_dir.is_symlink():
            for cat_dir in sorted(adapters_dir.iterdir()):
                if cat_dir.is_dir() and not cat_dir.is_symlink() and cat_dir.name in ADAPTER_CATEGORIES:
                    for item in sorted(cat_dir.iterdir()):
                        if item.is_dir() and not item.is_symlink():
                            adapter_dirs.append(item)

    seen_skills: dict[str, str] = {}
    for adapter_dir in adapter_dirs:
        if adapter_dir.is_symlink() or not adapter_dir.is_dir():
            continue
        if not adapter_dir.resolve().is_relative_to(repo_root):
            continue
        manifest_path = adapter_dir / "adapter.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(manifest, dict):
            continue
        files = manifest.get("files")
        if not isinstance(files, dict) or not isinstance(files.get("skills"), list):
            continue
        rel_adapter = adapter_dir.resolve().relative_to(repo_root).as_posix()
        for raw_skill in files["skills"]:
            resolved_skill = _resolve_inside_adapter(root, adapter_dir, raw_skill)
            if resolved_skill is None:
                continue
            skill_md = resolved_skill / "SKILL.md"
            if skill_md.is_symlink() or not skill_md.is_file():
                continue
            fm = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            if not fm or not fm.get("name"):
                continue
            skill_name = fm["name"]
            skill_ref = f"{rel_adapter}/{raw_skill}/SKILL.md"
            if skill_name in seen_skills:
                collisions.append(
                    f"{skill_ref}: skill name '{skill_name}' collides with "
                    f"{seen_skills[skill_name]} (both target processes/{skill_name}.md)"
                )
            else:
                seen_skills[skill_name] = skill_ref
            if skill_name in existing_processes:
                collisions.append(
                    f"{skill_ref}: skill name '{skill_name}' collides with existing "
                    f"processes/{skill_name}.md"
                )

    return collisions


def _resolve_inside_repo(root: Path, rel_path: object) -> Path | None:
    if not isinstance(rel_path, str) or not rel_path.strip():
        return None
    candidate = Path(rel_path)
    if candidate.is_absolute():
        return None
    if _has_symlink_component(root, candidate):
        return None
    repo_root = root.resolve()
    resolved = (repo_root / candidate).resolve()
    if not resolved.is_relative_to(repo_root) or resolved == repo_root:
        return None
    return resolved


def _count_h2_headings(text: str) -> int:
    cleaned = _strip_code_blocks(text)
    cleaned = INLINE_CODE_RE.sub("", cleaned)
    cleaned = HTML_COMMENT_RE.sub("", cleaned)
    return len(H2_HEADING_RE.findall(cleaned))


def validate_i18n(root: Path) -> list[str]:
    errors: list[str] = []
    i18n_dir = root / "i18n"
    if not i18n_dir.exists() and not i18n_dir.is_symlink():
        return []
    if i18n_dir.is_symlink():
        return ["i18n: symlinks are not allowed for i18n directory"]
    if not i18n_dir.is_dir():
        return ["i18n: expected a directory"]

    manifest_path = i18n_dir / "i18n.json"
    if manifest_path.is_symlink():
        return ["i18n/i18n.json: symlinks are not allowed for i18n.json"]
    if not manifest_path.is_file():
        return ["i18n: missing i18n.json manifest"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"i18n/i18n.json: invalid JSON ({exc.msg})"]
    if not isinstance(manifest, dict):
        return ["i18n/i18n.json: manifest must be a JSON object"]

    canonical_locale = manifest.get("canonical_locale")
    if not isinstance(canonical_locale, str) or not LOCALE_CODE_RE.match(canonical_locale):
        errors.append("i18n/i18n.json: invalid or missing 'canonical_locale'")
        canonical_locale = ""

    raw_canonical_readme = manifest.get("canonical_readme")
    canonical_readme = _resolve_inside_repo(root, raw_canonical_readme)
    canonical_readme_text = ""
    canonical_readme_targets: set[Path] = set()
    canonical_readme_h2 = 0
    if canonical_readme is None:
        errors.append(
            "i18n/i18n.json: 'canonical_readme' must be a non-symlink relative path inside the repository"
        )
    elif not canonical_readme.is_file():
        errors.append(
            f"i18n/i18n.json: canonical_readme '{raw_canonical_readme}' does not exist"
        )
    else:
        canonical_readme_text = canonical_readme.read_text(encoding="utf-8")
        canonical_readme_targets = _resolved_local_targets(canonical_readme, canonical_readme_text)
        canonical_readme_h2 = _count_h2_headings(canonical_readme_text)

    locales = manifest.get("locales")
    if not isinstance(locales, list) or not locales:
        errors.append("i18n/i18n.json: 'locales' must be a non-empty list")
        return errors

    seen_codes: set[str] = set()
    seen_targets: dict[Path, str] = {}
    if canonical_readme is not None:
        seen_targets[canonical_readme] = "canonical_readme"

    for idx, entry in enumerate(locales):
        prefix = f"i18n/i18n.json: locales[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: entry must be a JSON object")
            continue

        code = entry.get("code")
        if not isinstance(code, str) or not LOCALE_CODE_RE.match(code):
            errors.append(f"{prefix}: invalid or missing 'code'")
            code_label = f"locales[{idx}]"
        else:
            code_label = code
            lowered = code.lower()
            if canonical_locale and lowered == canonical_locale.lower():
                errors.append(
                    f"{prefix}: locale code '{code}' duplicates canonical_locale '{canonical_locale}'"
                )
            elif lowered in seen_codes:
                errors.append(f"{prefix}: duplicate locale code '{code}'")
            else:
                seen_codes.add(lowered)

        label = entry.get("label")
        if not isinstance(label, str) or not label.strip():
            errors.append(f"i18n/i18n.json ({code_label}): missing or invalid 'label'")

        raw_readme = entry.get("readme")
        locale_readme = _resolve_inside_repo(root, raw_readme)
        if locale_readme is None:
            errors.append(
                f"i18n/i18n.json ({code_label}): 'readme' must be a non-symlink relative path inside the repository"
            )
        elif not locale_readme.is_file():
            errors.append(
                f"i18n/i18n.json ({code_label}): readme '{raw_readme}' does not exist"
            )
        else:
            if locale_readme in seen_targets:
                errors.append(
                    f"i18n/i18n.json ({code_label}): readme '{raw_readme}' collides with {seen_targets[locale_readme]}"
                )
            else:
                seen_targets[locale_readme] = f"locale '{code_label}' readme"

            locale_readme_text = locale_readme.read_text(encoding="utf-8")
            if canonical_readme is not None and canonical_readme.is_file():
                if locale_readme not in canonical_readme_targets:
                    errors.append(
                        f"{raw_canonical_readme}: missing language switcher link to '{raw_readme}'"
                    )
                locale_targets = _resolved_local_targets(locale_readme, locale_readme_text)
                if canonical_readme not in locale_targets:
                    errors.append(
                        f"{raw_readme}: missing language switcher link back to '{raw_canonical_readme}'"
                    )
                locale_h2 = _count_h2_headings(locale_readme_text)
                if locale_h2 != canonical_readme_h2:
                    errors.append(
                        f"{raw_readme}: section count drift vs {raw_canonical_readme} "
                        f"(expected {canonical_readme_h2} '##' headings, found {locale_h2})"
                    )

        docs = entry.get("docs", [])
        if not isinstance(docs, list):
            errors.append(f"i18n/i18n.json ({code_label}): 'docs' must be a list")
            continue

        for doc_idx, doc_entry in enumerate(docs):
            doc_prefix = f"i18n/i18n.json ({code_label}).docs[{doc_idx}]"
            if not isinstance(doc_entry, dict):
                errors.append(f"{doc_prefix}: entry must be a JSON object")
                continue
            raw_source = doc_entry.get("source")
            raw_target = doc_entry.get("target")
            source_path = _resolve_inside_repo(root, raw_source)
            target_path = _resolve_inside_repo(root, raw_target)

            if source_path is None:
                errors.append(
                    f"{doc_prefix}: 'source' must be a non-symlink relative path inside the repository"
                )
            elif not source_path.is_file():
                errors.append(f"{doc_prefix}: source '{raw_source}' does not exist")

            if target_path is None:
                errors.append(
                    f"{doc_prefix}: 'target' must be a non-symlink relative path inside the repository"
                )
            elif not target_path.is_file():
                errors.append(f"{doc_prefix}: target '{raw_target}' does not exist")
            else:
                if target_path in seen_targets:
                    errors.append(
                        f"{doc_prefix}: target '{raw_target}' collides with {seen_targets[target_path]}"
                    )
                else:
                    seen_targets[target_path] = doc_prefix

            if (
                source_path is not None
                and target_path is not None
                and source_path.is_file()
                and target_path.is_file()
            ):
                if source_path == target_path:
                    errors.append(f"{doc_prefix}: source and target must be different files")
                else:
                    src_h2 = _count_h2_headings(source_path.read_text(encoding="utf-8"))
                    dst_h2 = _count_h2_headings(target_path.read_text(encoding="utf-8"))
                    if dst_h2 != src_h2:
                        errors.append(
                            f"{raw_target}: section count drift vs {raw_source} "
                            f"(expected {src_h2} '##' headings, found {dst_h2})"
                        )

    return errors


INSTALL_MANIFEST_REL = "scripts/install-manifest.json"
INSTALLER_PATH = Path(__file__).resolve().with_name("install-kit.py")


@functools.lru_cache(maxsize=1)
def _load_installer():
    if not INSTALLER_PATH.is_file():
        return None
    spec = importlib.util.spec_from_file_location("symbiote_install_kit", INSTALLER_PATH)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def validate_install_manifest(root: Path, tracked: list[str] | None = None) -> list[str]:
    manifest_path = root / INSTALL_MANIFEST_REL
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return []
    installer = _load_installer()
    if installer is None:
        return [f"{INSTALL_MANIFEST_REL}: scripts/install-kit.py not found next to the validator"]
    try:
        manifest = installer.load_manifest(root)
    except installer.ManifestError as exc:
        # The problem text comes from install-kit.py, whose messages are in Portuguese.
        return [f"{INSTALL_MANIFEST_REL}: invalid install manifest: {problem}" for problem in exc.problems]

    try:
        files = installer.kit_files(root)[0] if tracked is None else sorted(tracked)
    except installer.UsageError as exc:
        return [f"{INSTALL_MANIFEST_REL}: {exc}"]
    errors: list[str] = []
    for rel in files:
        classes = installer.classes_of(rel, manifest)
        if not classes:
            errors.append(
                f"{rel}: tracked file not classified in {INSTALL_MANIFEST_REL} "
                "(install, kit_only or adapters)"
            )
        elif len(classes) > 1:
            errors.append(
                f"{rel}: classified in more than one list of {INSTALL_MANIFEST_REL} "
                f"({', '.join(classes)})"
            )
        elif classes == ["install"] and installer.is_env_file(rel.rsplit("/", 1)[-1]):
            errors.append(f"{rel}: .env file cannot be installed")
        elif classes in (["install"], ["adapters"]) and (problem := installer.record_path_problem(rel)):
            # The installer blocks this file: the project's install record would refuse its path.
            errors.append(f"{rel}: the install record refuses this path ({problem}); rename the file")
    for pattern in manifest.install:
        if not any(installer.match(pattern, rel) for rel in files):
            errors.append(f"{INSTALL_MANIFEST_REL}: install entry '{pattern}' matches no tracked file")
    return errors


OFFICIAL_REPO_SLUG = "Ghostavio/Symbiote-AI"
RELEASE_TAG_RE = re.compile(r"\Av(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
CHANGELOG_RELEASE_RE = re.compile(
    r"^## \[((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))\]",
    re.MULTILINE,
)
CHANGELOG_COMPARE_HEAD_RE = re.compile(
    rf"\Ahttps://github\.com/{re.escape(OFFICIAL_REPO_SLUG)}/compare/([^\s]+)\.\.\.HEAD\Z"
)
CHANGELOG_RELEASE_URL_RE = re.compile(
    rf"\Ahttps://github\.com/{re.escape(OFFICIAL_REPO_SLUG)}/"
    r"(?:compare/(v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))\.\.\.|releases/tag/)"
    r"(v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))\Z"
)
INSTALL_SH_ANY_DEFAULT_VERSION_RE = re.compile(r"(?<![A-Za-z0-9_])DEFAULT_VERSION=")
INSTALL_SH_DEFAULT_VERSION_RE = re.compile(r'\ADEFAULT_VERSION="([^"\r\n]+)"\Z')
README_ANY_CURL_SH_RE = re.compile(r"^[ \t]*curl\b[^\n]*\|[ \t]*sh(?:[ \t]|$)")
README_INSTALL_CMD_RE = re.compile(
    rf"^[ \t]*curl[ \t]+-fsSL[ \t]+https://raw\.githubusercontent\.com/{re.escape(OFFICIAL_REPO_SLUG)}/([^\s/]+)/install\.sh[ \t]*\|[ \t]*sh(?:[ \t]|$)"
)
README_INSTALL_URL_RE = re.compile(
    rf"(https?://)?raw\.githubusercontent\.com/{re.escape(OFFICIAL_REPO_SLUG)}/([^/\s]+)/install\.sh(?=\s|$|[`'\"\)\]])"
)


def _strip_shell_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and not in_single:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or line[idx - 1] in " \t;|&()":
                return line[:idx]
    return line


def _read_release_text(root: Path, rel_path: str, errors: list[str]) -> str | None:
    rel = Path(rel_path)
    path = root / rel
    if _has_symlink_component(root, rel):
        errors.append(f"{rel_path}: symlinks are not allowed")
        return None
    if not path.is_file():
        errors.append(f"{rel_path}: missing required release file")
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{rel_path}: unreadable UTF-8 text ({exc})")
        return None


def _read_release_json(root: Path, rel_path: str, errors: list[str]) -> dict | None:
    raw = _read_release_text(root, rel_path, errors)
    if raw is None:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        errors.append(f"{rel_path}: invalid JSON ({exc.msg})")
        return None
    if not isinstance(parsed, dict):
        errors.append(f"{rel_path}: manifest must be a JSON object")
        return None
    return parsed


def _extract_reference_definitions(text: str) -> dict[str, list[str]]:
    cleaned = HTML_COMMENT_RE.sub("", INLINE_CODE_RE.sub("", _strip_code_blocks(text)))
    defs: dict[str, list[str]] = {}
    for match in REF_LINK_DEF_RE.finditer(cleaned):
        label = unicodedata.normalize("NFC", re.sub(r"\s+", " ", match.group(1).strip())).casefold()
        target = match.group(2).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        defs.setdefault(label, []).append(target)
    return defs


def validate_release_version(root: Path, release_tag: str | None = None) -> list[str]:
    """Check that all kit release artifacts agree on the latest CHANGELOG version (or release_tag)."""
    errors: list[str] = []
    if release_tag is not None and not RELEASE_TAG_RE.fullmatch(release_tag):
        return [f"--release-tag: invalid version tag '{release_tag}' (expected vX.Y.Z)"]

    kit_marker = root / INSTALL_MANIFEST_REL
    if release_tag is None and not kit_marker.exists() and not kit_marker.is_symlink():
        return []

    changelog_text = _read_release_text(root, "CHANGELOG.md", errors)
    cleaned_changelog: str | None = None
    releases: list[str] = []
    latest_version: str | None = None
    if changelog_text is not None:
        cleaned_changelog = unicodedata.normalize(
            "NFC", HTML_COMMENT_RE.sub("", INLINE_CODE_RE.sub("", _strip_code_blocks(changelog_text)))
        )
        releases = CHANGELOG_RELEASE_RE.findall(cleaned_changelog)
        if not releases:
            errors.append("CHANGELOG.md: no released version heading '## [X.Y.Z]' found")
        else:
            latest_version = releases[0]
            seen_headings: set[str] = set()
            reported_dups: set[str] = set()
            for ver in releases:
                if ver in seen_headings and ver not in reported_dups:
                    reported_dups.add(ver)
                    errors.append(f"CHANGELOG.md: duplicate release heading '## [{ver}]'")
                seen_headings.add(ver)

    if release_tag is not None:
        expected_tag = release_tag
        expected_version = release_tag[1:]
        if latest_version is not None and latest_version != expected_version:
            errors.append(
                f"CHANGELOG.md: latest release is 'v{latest_version}', expected '{expected_tag}'"
            )
    else:
        if latest_version is None:
            return errors
        expected_version = latest_version
        expected_tag = f"v{expected_version}"

    if changelog_text is not None and cleaned_changelog is not None:
        defs_by_label = _extract_reference_definitions(changelog_text)
        if not re.search(r"^## \[Não lançado\][ \t]*$", cleaned_changelog, re.MULTILINE):
            errors.append("CHANGELOG.md: missing '## [Não lançado]' heading")
        expected_unreleased_url = (
            f"https://github.com/{OFFICIAL_REPO_SLUG}/compare/{expected_tag}...HEAD"
        )
        unreleased_defs = defs_by_label.get(unicodedata.normalize("NFC", "não lançado"), [])
        if not unreleased_defs:
            errors.append(
                f"CHANGELOG.md: missing '[Não lançado]' comparison link pointing to '{expected_tag}...HEAD'"
            )
        elif len(unreleased_defs) > 1:
            errors.append("CHANGELOG.md: duplicate '[Não lançado]' reference link definition")
        elif unreleased_defs[0] != expected_unreleased_url:
            cmp_match = CHANGELOG_COMPARE_HEAD_RE.fullmatch(unreleased_defs[0])
            if cmp_match:
                errors.append(
                    f"CHANGELOG.md: [Não lançado] link compares from '{cmp_match.group(1)}', "
                    f"expected '{expected_tag}'"
                )
            else:
                errors.append(
                    f"CHANGELOG.md: [Não lançado] link points to '{unreleased_defs[0]}', "
                    f"expected '{expected_unreleased_url}'"
                )

        prev_version = (
            next((ver for ver in releases[1:] if ver != expected_version), None)
            if latest_version == expected_version
            else None
        )
        ver_defs = defs_by_label.get(expected_version.casefold(), [])
        if not ver_defs:
            if prev_version is not None:
                prev_tag = f"v{prev_version}"
                errors.append(
                    f"CHANGELOG.md: missing reference link '[{expected_version}]' comparing "
                    f"'{prev_tag}...{expected_tag}'"
                )
            else:
                errors.append(
                    f"CHANGELOG.md: missing reference link '[{expected_version}]' pointing to '{expected_tag}'"
                )
        elif len(ver_defs) > 1:
            errors.append(
                f"CHANGELOG.md: duplicate reference link definition for '[{expected_version}]'"
            )
        else:
            ver_url = ver_defs[0]
            if prev_version is not None:
                prev_tag = f"v{prev_version}"
                expected_ver_url = (
                    f"https://github.com/{OFFICIAL_REPO_SLUG}/compare/{prev_tag}...{expected_tag}"
                )
                if ver_url != expected_ver_url:
                    errors.append(
                        f"CHANGELOG.md: reference link '[{expected_version}]' points to '{ver_url}', "
                        f"expected '{expected_ver_url}'"
                    )
            else:
                url_match = CHANGELOG_RELEASE_URL_RE.fullmatch(ver_url)
                if (
                    not url_match
                    or url_match.group(2) != expected_tag
                    or url_match.group(1) == expected_tag
                ):
                    errors.append(
                        f"CHANGELOG.md: reference link '[{expected_version}]' points to '{ver_url}', "
                        f"expected link to '{expected_tag}'"
                    )

    install_sh_text = _read_release_text(root, "install.sh", errors)
    if install_sh_text is not None:
        assignment_count = 0
        canonical_versions: list[str] = []
        for raw_line in re.sub(r"\r\n?", "\n", install_sh_text).split("\n"):
            code_line = _strip_shell_comment(raw_line)
            matches = INSTALL_SH_ANY_DEFAULT_VERSION_RE.findall(code_line)
            if not matches:
                continue
            assignment_count += len(matches)
            canonical = INSTALL_SH_DEFAULT_VERSION_RE.fullmatch(raw_line)
            if canonical:
                canonical_versions.append(canonical.group(1))
        if assignment_count == 0:
            errors.append('install.sh: missing DEFAULT_VERSION="vX.Y.Z"')
        elif assignment_count > 1:
            errors.append("install.sh: multiple DEFAULT_VERSION assignments found")
        elif not canonical_versions:
            errors.append(
                'install.sh: DEFAULT_VERSION must be a standalone double-quoted assignment (DEFAULT_VERSION="vX.Y.Z")'
            )
        elif canonical_versions[0] != expected_tag:
            errors.append(
                f"install.sh: DEFAULT_VERSION is '{canonical_versions[0]}', expected '{expected_tag}'"
            )

    plugin_manifest = _read_release_json(root, ".claude-plugin/plugin.json", errors)
    if plugin_manifest is not None:
        plugin_version = plugin_manifest.get("version")
        if plugin_version != expected_version:
            errors.append(
                f".claude-plugin/plugin.json: version is '{plugin_version}', expected '{expected_version}'"
            )

    marketplace_manifest = _read_release_json(root, ".claude-plugin/marketplace.json", errors)
    if marketplace_manifest is not None:
        plugins = marketplace_manifest.get("plugins")
        if not isinstance(plugins, list) or len(plugins) != 1 or not isinstance(plugins[0], dict):
            errors.append(
                ".claude-plugin/marketplace.json: expected a single plugin object in 'plugins'"
            )
        else:
            source = plugins[0].get("source")
            if not isinstance(source, dict):
                errors.append(
                    ".claude-plugin/marketplace.json: plugins[0].source must be a JSON object"
                )
            else:
                if source.get("source") != "github" or source.get("repo") != OFFICIAL_REPO_SLUG:
                    errors.append(
                        f".claude-plugin/marketplace.json: plugins[0].source must target github '{OFFICIAL_REPO_SLUG}'"
                    )
                if source.get("ref") != expected_tag:
                    errors.append(
                        f".claude-plugin/marketplace.json: plugins[0].source.ref is '{source.get('ref')}', "
                        f"expected '{expected_tag}'"
                    )

    for readme_name in ("README.md", "README.en.md"):
        readme_text = _read_release_text(root, readme_name, errors)
        if readme_text is None:
            continue
        readme_visible = re.sub(r"\r\n?", "\n", readme_text)
        readme_visible = HTML_COMMENT_RE.sub("", INLINE_CODE_RE.sub("", readme_visible))
        cmd_tags: list[str] = []
        has_invalid_curl_sh = False
        for line in readme_visible.split("\n"):
            cmd_match = README_INSTALL_CMD_RE.match(line)
            if cmd_match:
                cmd_tags.append(cmd_match.group(1))
            elif README_ANY_CURL_SH_RE.match(line):
                has_invalid_curl_sh = True
        if not cmd_tags:
            errors.append(
                f"{readme_name}: missing valid one-line install.sh command pointing to '{expected_tag}'"
            )
        if has_invalid_curl_sh:
            errors.append(
                f"{readme_name}: invalid 'curl ... | sh' install command "
                f"(expected 'curl -fsSL https://raw.githubusercontent.com/{OFFICIAL_REPO_SLUG}/{expected_tag}/install.sh | sh')"
            )
        seen_bad: set[str] = set()
        for scheme, tag in README_INSTALL_URL_RE.findall(readme_visible):
            if scheme == "http://" and "http://" not in seen_bad:
                seen_bad.add("http://")
                errors.append(f"{readme_name}: install.sh URL must use https://")
            if tag != expected_tag and tag not in seen_bad:
                seen_bad.add(tag)
                errors.append(
                    f"{readme_name}: install.sh URL points to '{tag}', expected '{expected_tag}'"
                )
        for tag in cmd_tags:
            if tag != expected_tag and tag not in seen_bad:
                seen_bad.add(tag)
                errors.append(
                    f"{readme_name}: install.sh URL points to '{tag}', expected '{expected_tag}'"
                )

    return errors


def validate_repo(root: Path, release_tag: str | None = None) -> list[str]:
    errors: list[str] = []
    errors.extend(validate_wrappers(root))
    errors.extend(validate_links(root))
    errors.extend(validate_shell_scripts(root))
    errors.extend(validate_adapters(root))
    errors.extend(validate_i18n(root))
    errors.extend(validate_install_manifest(root))
    errors.extend(validate_release_version(root, release_tag=release_tag))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Symbiote-AI repository.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root directory (default: parent of scripts/).",
    )
    parser.add_argument(
        "--release-tag",
        default=None,
        help="Verify that CHANGELOG.md, install.sh, plugin/marketplace manifests, and READMEs match this release tag (vX.Y.Z).",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()

    errors = validate_repo(root, release_tag=args.release_tag)
    if errors:
        print(f"Validation failed with {len(errors)} issue(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: repository validation passed ({root})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
