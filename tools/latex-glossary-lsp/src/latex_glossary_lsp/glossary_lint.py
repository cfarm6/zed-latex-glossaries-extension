from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from lsprotocol.types import Position, Range

from latex_glossary_lsp.parser import (
    GlossaryEntry,
    _parse_braced_argument,
    _skip_optional_square_brackets,
    offset_to_position,
)


def _expand_dash_variants(text: str) -> list[str]:
    value = text.strip()
    if not value or "-" not in value:
        return [value] if value else []
    return [value, value.replace("-", " ")]


def entry_spelling_variants(entry: GlossaryEntry) -> list[tuple[str, bool]]:
    """Return literal spellings to lint against as (text, case_sensitive)."""
    variants: list[tuple[str, bool]] = []
    seen: set[tuple[str, bool]] = set()

    def add(text: str, case_sensitive: bool) -> None:
        value = text.strip()
        if value and (value, case_sensitive) not in seen:
            seen.add((value, case_sensitive))
            variants.append((value, case_sensitive))

    if entry.entry_type == "acronym":
        add(entry.short, True)
        for text in _expand_dash_variants(entry.description):
            add(text, False)
    elif entry.entry_type == "symbol":
        for text in _expand_dash_variants(entry.key):
            add(text, False)
        if len(entry.description.split()) >= 2 or len(entry.description) >= 12:
            for text in _expand_dash_variants(entry.description):
                add(text, False)
    else:
        add(entry.key, False)
    return variants


REFERENCE_COMMANDS = frozenset(
    {
        "gls",
        "glspl",
        "Gls",
        "Glspl",
        "acrshort",
        "acrlong",
        "acrfull",
        "Acrshort",
        "Acrlong",
        "Acrfull",
    }
)
DEFINITION_COMMANDS = frozenset({"newacronym", "newglossaryentry"})
SECTION_HEADING_COMMANDS = frozenset(
    {
        "section",
        "subsection",
        "subsubsection",
        "subparagraph",
    }
)


@dataclass(frozen=True)
class SpellingViolation:
    line: int
    start_character: int
    end_character: int
    key: str
    matched_text: str
    entry_type: str

    @property
    def replacement(self) -> str:
        return f"\\gls{{{self.key}}}"


def _blank_range(text: list[str], start: int, end: int) -> None:
    for index in range(start, min(end, len(text))):
        text[index] = " "


def _read_command_name(source: str, index: int) -> tuple[str | None, int]:
    if index >= len(source) or source[index] != "\\":
        return None, index

    cursor = index + 1
    if cursor < len(source) and source[cursor].isalpha():
        start = cursor
        while cursor < len(source) and source[cursor].isalpha():
            cursor += 1
        return source[start:cursor], cursor

    return None, index + 1


def _mask_optional_square_bracket_content(
    source: str,
    masked: list[str],
    cursor: int,
) -> int:
    while cursor < len(source) and source[cursor].isspace():
        cursor += 1
    if cursor >= len(source) or source[cursor] != "[":
        return cursor

    open_index = cursor
    cursor = _skip_optional_square_brackets(source, cursor)
    if cursor > open_index + 1:
        _blank_range(masked, open_index + 1, cursor - 1)
    return cursor


def _mask_braced_content(source: str, masked: list[str], cursor: int) -> int:
    while cursor < len(source) and source[cursor].isspace():
        cursor += 1
    if cursor >= len(source) or source[cursor] != "{":
        return cursor

    open_index = cursor
    _, cursor = _parse_braced_argument(source, cursor)
    if cursor > open_index + 1:
        _blank_range(masked, open_index + 1, cursor - 1)
    return cursor


def _mask_latex_command(source: str, masked: list[str], index: int) -> int:
    command, cursor = _read_command_name(source, index)
    if command is None:
        return index + 1

    start = index
    if command in REFERENCE_COMMANDS:
        cursor = _skip_optional_square_brackets(source, cursor)
        if cursor < len(source) and source[cursor] == "{":
            _, cursor = _parse_braced_argument(source, cursor)
        _blank_range(masked, start, cursor)
        return cursor

    if command in DEFINITION_COMMANDS:
        cursor = _skip_optional_square_brackets(source, cursor)
        while cursor < len(source) and source[cursor].isspace():
            cursor += 1
        while cursor < len(source) and source[cursor] == "{":
            _, cursor = _parse_braced_argument(source, cursor)
            while cursor < len(source) and source[cursor].isspace():
                cursor += 1
        _blank_range(masked, start, cursor)
        return cursor

    if command in SECTION_HEADING_COMMANDS:
        while cursor < len(source) and source[cursor].isspace():
            cursor += 1
        if cursor < len(source) and source[cursor] == "*":
            cursor += 1
        cursor = _mask_optional_square_bracket_content(source, masked, cursor)
        cursor = _mask_braced_content(source, masked, cursor)
        return cursor

    if command == "begin":
        while cursor < len(source) and source[cursor].isspace():
            cursor += 1
        if cursor < len(source) and source[cursor] == "{":
            environment, cursor = _parse_braced_argument(source, cursor)
            if environment.strip() in {"verbatim", "comment", "lstlisting"}:
                end_marker = f"\\end{{{environment.strip()}}}"
                end = source.find(end_marker, cursor)
                if end == -1:
                    _blank_range(masked, start, len(source))
                    return len(source)
                _blank_range(masked, start, end + len(end_marker))
                return end + len(end_marker)

    return cursor


def _mask_for_lint(source: str) -> str:
    masked = list(source)
    index = 0
    while index < len(source):
        char = source[index]

        if char == "%" and (index == 0 or source[index - 1] != "\\"):
            end = source.find("\n", index)
            if end == -1:
                end = len(source)
            _blank_range(masked, index, end)
            index = end
            continue

        if char == "$":
            delimiter = "$"
            end = index + 1
            if end < len(source) and source[end] == "$":
                delimiter = "$$"
                end += 1
            while end < len(source):
                found = source.find(delimiter, end)
                if found == -1:
                    end = len(source)
                    break
                if delimiter == "$" and found > 0 and source[found - 1] == "\\":
                    end = found + 1
                    continue
                end = found + len(delimiter)
                break
            _blank_range(masked, index, end)
            index = end
            continue
        if char == "\\":
            try:
                index = _mask_latex_command(source, masked, index)
            except ValueError:
                _blank_range(masked, index, len(source))
                index = len(source)
            continue

        index += 1

    return "".join(masked)


def _pattern_for_term(term: str, case_sensitive: bool) -> re.Pattern[str]:
    tokens = [re.escape(token) for token in re.split(r"[\s-]+", term.strip()) if token]
    if not tokens:
        raise ValueError("Cannot build pattern for empty glossary term")

    if len(tokens) == 1:
        body = tokens[0]
        left = r"(?<![A-Za-z0-9])" if case_sensitive else r"(?<![\w])"
        right = r"(?![A-Za-z0-9])" if case_sensitive else r"(?!\w)"
    else:
        body = r"[\s-]+".join(tokens)
        left = r"(?<![\w\\])"
        right = r"(?![\w])"

    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(rf"{left}{body}{right}", flags)


def _compile_spelling_patterns(
    entries: list[GlossaryEntry],
) -> list[tuple[re.Pattern[str], GlossaryEntry, str, bool]]:
    patterns: list[tuple[re.Pattern[str], GlossaryEntry, str, bool, int]] = []
    for entry in entries:
        for term, case_sensitive in entry_spelling_variants(entry):
            patterns.append(
                (
                    _pattern_for_term(term, case_sensitive),
                    entry,
                    term,
                    case_sensitive,
                    len(term),
                )
            )

    patterns.sort(key=lambda item: item[4], reverse=True)
    return [
        (pattern, entry, term, case_sensitive)
        for pattern, entry, term, case_sensitive, _ in patterns
    ]


def find_spelling_violations(
    source: str,
    entries: list[GlossaryEntry],
) -> list[SpellingViolation]:
    if not entries or not source.strip():
        return []

    lint_text = _mask_for_lint(source)
    patterns = _compile_spelling_patterns(entries)
    violations: list[SpellingViolation] = []
    occupied = [False] * len(source)

    for pattern, entry, _term, _case_sensitive in patterns:
        for match in pattern.finditer(lint_text):
            start, end = match.span()
            if any(occupied[index] for index in range(start, end)):
                continue

            line = source.count("\n", 0, start)
            last_newline = source.rfind("\n", 0, start)
            start_character = start if last_newline == -1 else start - last_newline - 1
            end_character = start_character + (end - start)

            violations.append(
                SpellingViolation(
                    line=line,
                    start_character=start_character,
                    end_character=end_character,
                    key=entry.key,
                    matched_text=source[start:end],
                    entry_type=entry.entry_type,
                )
            )
            for index in range(start, end):
                occupied[index] = True

    violations.sort(key=lambda item: (item.line, item.start_character))
    return violations


@dataclass(frozen=True)
class GlossaryReference:
    command: str
    key: str
    range: Range


def _position_to_offset(source: str, position: Position) -> int:
    line, character = position.line, position.character
    offset = 0
    current_line = 0
    for index, char in enumerate(source):
        if current_line == line:
            return offset + character
        if char == "\n":
            current_line += 1
            offset = index + 1
    return offset + character


def _iter_references(source: str) -> Iterator[GlossaryReference]:
    r"""Yield every ``\gls{key}``-style reference in ``source``.

    Skips line comments and ``\%`` literals. For nested calls
    (``\gls{outer \gls{inner}}``) both the outer and inner are yielded.
    """
    if not source:
        return

    index = 0
    in_line_comment = False

    while index < len(source):
        char = source[index]

        if in_line_comment:
            if char == "\n":
                in_line_comment = False
            index += 1
            continue

        if char == "%" and (index == 0 or source[index - 1] != "\\"):
            in_line_comment = True
            index += 1
            continue

        if char != "\\":
            index += 1
            continue

        command, cursor = _read_command_name(source, index)
        if command is None or command not in REFERENCE_COMMANDS:
            index = max(cursor, index + 1)
            continue

        try:
            cursor = _skip_optional_square_brackets(source, cursor)
            if cursor >= len(source) or source[cursor] != "{":
                index = cursor
                continue

            arg_start = cursor
            key, arg_end = _parse_braced_argument(source, cursor)
        except ValueError:
            index = cursor + 1
            continue
        yield GlossaryReference(
            command=command,
            key=key.strip(),
            range=Range(
                start=offset_to_position(source, index),
                end=offset_to_position(source, arg_end),
            ),
        )
        index = arg_start + 1


def find_glossary_reference_at_position(
    source: str,
    position: Position,
) -> GlossaryReference | None:
    r"""Return the innermost ``\gls{key}``-style reference whose brace argument
    contains ``position``, or ``None``. Skips line comments and ``\%`` literals.
    """
    if not source:
        return None

    offset = _position_to_offset(source, position)
    if offset < 0 or offset > len(source):
        return None

    last: GlossaryReference | None = None
    for reference in _iter_references(source):
        start_offset = _position_to_offset(source, reference.range.start)
        end_offset = _position_to_offset(source, reference.range.end)
        if start_offset <= offset < end_offset:
            last = reference
    return last


@dataclass(frozen=True)
class UndefinedReference:
    key: str
    range: Range


def find_undefined_references(
    source: str,
    entries: list[GlossaryEntry],
) -> list[UndefinedReference]:
    """Return every ``\\gls{key}`` whose ``key`` is not present in ``entries``."""
    known_keys = {entry.key for entry in entries}
    return [
        UndefinedReference(key=reference.key, range=reference.range)
        for reference in _iter_references(source)
        if reference.key not in known_keys
    ]
