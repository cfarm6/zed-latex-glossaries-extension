from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from lsprotocol.types import Position, Range


@dataclass(frozen=True)
class GlossaryEntry:
    key: str
    short: str
    description: str
    entry_type: str  # "acronym" or "symbol"
    range: Range | None = None
    plural: str = ""
    longplural: str = ""
    math_latex: str = ""

def offset_to_position(source: str, offset: int) -> Position:
    line = 0
    character = 0
    for index, char in enumerate(source):
        if index >= offset:
            return Position(line=line, character=character)
        if char == "\n":
            line += 1
            character = 0
        else:
            character += 1
    return Position(line=line, character=character)


_UNWRAP_COMMANDS = (
    "ensuremath",
    "ce",
    "gls",
    "glspl",
    "acrshort",
    "acrlong",
    "acrfull",
    "text",
    "mathrm",
    "mathscr",
    "vec",
    "tilde",
)


def _find_command_outside_comments(
    content: str,
    command: str,
    search_from: int,
) -> int:
    index = search_from
    while True:
        index = content.find(command, index)
        if index == -1:
            return -1

        line_start = content.rfind("\n", 0, index) + 1
        cursor = line_start
        while True:
            percent = content.find("%", cursor, index)
            if percent == -1:
                return index
            backslashes = 0
            escaped_cursor = percent - 1
            while escaped_cursor >= line_start and content[escaped_cursor] == "\\":
                backslashes += 1
                escaped_cursor -= 1
            if backslashes % 2 == 0:
                index += len(command)
                break
            cursor = percent + 1


def _unwrap_latex_command(text: str, command: str) -> str:
    prefix = f"\\{command}"
    result: list[str] = []
    index = 0

    while index < len(text):
        start = text.find(prefix, index)
        if start == -1:
            result.append(text[index:])
            break

        result.append(text[index:start])
        cursor = start + len(prefix)

        while cursor < len(text) and text[cursor].isspace():
            cursor += 1

        if cursor >= len(text) or text[cursor] != "{":
            result.append(text[start:cursor])
            index = cursor
            continue

        argument, cursor = _parse_braced_argument(text, cursor)
        result.append(_strip_latex_markup_inner(argument))
        index = cursor

    return "".join(result)


def _strip_latex_markup_inner(text: str) -> str:
    result = text.strip()
    for command in _UNWRAP_COMMANDS:
        if f"\\{command}" in result:
            result = _unwrap_latex_command(result, command)
    result = result.replace("{", "").replace("}", "")
    result = re.sub(r"\s+", " ", result).strip()
    return result


def strip_latex_markup(text: str) -> str:
    """Simplify LaTeX markup for display in snippet descriptions."""
    result = text.strip()
    previous = None
    while previous != result:
        previous = result
        result = _strip_latex_markup_inner(result)
    return result


def _find_matching_brace(text: str, open_index: int) -> int:
    """Return index of closing brace matching ``text[open_index]`` (must be ``{``)."""
    if open_index >= len(text) or text[open_index] != "{":
        raise ValueError(f"Expected '{{' at index {open_index}")

    depth = 0
    for index in range(open_index, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    raise ValueError(f"Unbalanced braces starting at index {open_index}")


def _parse_braced_argument(text: str, start: int) -> tuple[str, int]:
    """Parse a single braced argument beginning at ``start``."""
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != "{":
        raise ValueError(f"Expected '{{' at index {start}")

    close_index = _find_matching_brace(text, start)
    content = text[start + 1 : close_index]
    return content, close_index + 1



def _ensuremath_argument(text: str) -> str:
    value = text.strip()
    prefix = r"\ensuremath"
    if not value.startswith(prefix):
        return ""

    try:
        argument, cursor = _parse_braced_argument(value, len(prefix))
    except ValueError:
        return ""

    return argument if not value[cursor:].strip() else ""


def _extract_glossary_field(body: str, field: str) -> str | None:
    """Extract ``field=value`` from a ``\\newglossaryentry`` body."""
    pattern = re.compile(
        rf"(?:^|[,\s]){re.escape(field)}\s*=\s*(\{{)",
        re.MULTILINE,
    )
    match = pattern.search(body)
    if not match:
        return None

    open_index = match.start(1)
    value, _ = _parse_braced_argument(body, open_index)
    return value


def _parse_optional_square_brackets(
    text: str,
    start: int,
) -> tuple[str | None, int]:
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != "[":
        return None, start

    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    raise ValueError("Unbalanced optional arguments in acronym definition")


def _skip_optional_square_brackets(text: str, start: int) -> int:
    return _parse_optional_square_brackets(text, start)[1]


def parse_acronyms(content: str) -> list[GlossaryEntry]:
    entries: list[GlossaryEntry] = []
    command = r"\newacronym"
    search_from = 0

    while True:
        start = _find_command_outside_comments(content, command, search_from)
        if start == -1:
            break

        try:
            cursor = start + len(command)
            optional, cursor = _parse_optional_square_brackets(content, cursor)
            key, cursor = _parse_braced_argument(content, cursor)
            short, cursor = _parse_braced_argument(content, cursor)
            long_form, cursor = _parse_braced_argument(content, cursor)
        except ValueError:
            search_from = start + len(command)
            continue

        plural = _extract_glossary_field(optional or "", "plural") or ""
        longplural = _extract_glossary_field(optional or "", "longplural") or ""
        entries.append(
            GlossaryEntry(
                key=key.strip(),
                short=strip_latex_markup(short),
                description=strip_latex_markup(long_form),
                plural=strip_latex_markup(plural),
                longplural=strip_latex_markup(longplural),
                entry_type="acronym",
                range=Range(
                    start=offset_to_position(content, start),
                    end=offset_to_position(content, cursor),
                ),
            )
        )
        search_from = cursor

    return entries


def parse_symbols(content: str) -> list[GlossaryEntry]:
    entries: list[GlossaryEntry] = []
    command = r"\newglossaryentry"
    search_from = 0

    while True:
        start = _find_command_outside_comments(content, command, search_from)
        if start == -1:
            break

        try:
            cursor = start + len(command)
            key, cursor = _parse_braced_argument(content, cursor)
            body, cursor = _parse_braced_argument(content, cursor)
        except ValueError:
            search_from = start + len(command)
            continue

        name = _extract_glossary_field(body, "name") or ""
        description = _extract_glossary_field(body, "description") or ""

        entries.append(
            GlossaryEntry(
                key=key.strip(),
                short=strip_latex_markup(name),
                description=strip_latex_markup(description),
                entry_type="symbol",
                math_latex=_ensuremath_argument(name),
                range=Range(
                    start=offset_to_position(content, start),
                    end=offset_to_position(content, cursor),
                ),
            )
        )
        search_from = cursor

    return entries



def parse_acronyms_file(path: Path) -> list[GlossaryEntry]:
    return parse_acronyms(path.read_text(encoding="utf-8"))


def parse_symbols_file(path: Path) -> list[GlossaryEntry]:
    return parse_symbols(path.read_text(encoding="utf-8"))
