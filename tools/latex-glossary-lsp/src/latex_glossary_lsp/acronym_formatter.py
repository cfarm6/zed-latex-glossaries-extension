from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from latex_glossary_lsp.parser import (
    _find_command_outside_comments,
    _parse_braced_argument,
    strip_latex_markup,
)

_ACRONYM_COMMAND = r"\newacronym"


@dataclass(frozen=True)
class AcronymBlock:
    text: str
    sort_key: str
    start: int
    end: int


def _skip_optional_square_brackets(text: str, start: int) -> int:
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != "[":
        return start

    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return index + 1
    raise ValueError("Unbalanced optional arguments in acronym definition")


def _parse_acronym_block(content: str, start: int) -> tuple[AcronymBlock, int]:
    if not content.startswith(_ACRONYM_COMMAND, start):
        raise ValueError(f"Expected {_ACRONYM_COMMAND!r} at index {start}")

    cursor = start + len(_ACRONYM_COMMAND)
    cursor = _skip_optional_square_brackets(content, cursor)
    _key, cursor = _parse_braced_argument(content, cursor)
    short, cursor = _parse_braced_argument(content, cursor)
    _long_form, cursor = _parse_braced_argument(content, cursor)

    text = content[start:cursor]
    sort_key = strip_latex_markup(short).casefold()
    return AcronymBlock(text=text, sort_key=sort_key, start=start, end=cursor), cursor


def parse_acronym_blocks(content: str) -> list[AcronymBlock]:
    blocks: list[AcronymBlock] = []
    search_from = 0

    while True:
        start = _find_command_outside_comments(
            content, _ACRONYM_COMMAND, search_from
        )
        if start == -1:
            break
        try:
            block, cursor = _parse_acronym_block(content, start)
        except ValueError:
            search_from = start + len(_ACRONYM_COMMAND)
            continue
        blocks.append(block)
        search_from = cursor

    return blocks


def format_acronyms_content(content: str) -> str:
    blocks = parse_acronym_blocks(content)
    if not blocks:
        return content

    prefix = content[: blocks[0].start]
    suffix = content[blocks[-1].end :]
    gaps = [
        content[previous.end : current.start]
        for previous, current in zip(blocks, blocks[1:])
    ]

    sorted_blocks = sorted(blocks, key=lambda block: block.sort_key)
    body = sorted_blocks[0].text
    for gap, block in zip(gaps, sorted_blocks[1:]):
        body += gap + block.text

    return prefix + body + suffix


def format_acronyms_file(path: Path) -> bool:
    """Sort acronyms in ``path`` by acronym short form. Returns True if rewritten."""
    original = path.read_text(encoding="utf-8")
    formatted = format_acronyms_content(original)
    if formatted == original:
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(formatted)
        os.replace(temp_path, path)
    except Exception:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise

    return True
