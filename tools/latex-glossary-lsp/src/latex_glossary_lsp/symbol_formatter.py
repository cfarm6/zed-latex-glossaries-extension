from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from latex_glossary_lsp.parser import (
    _find_command_outside_comments,
    _parse_braced_argument,
)

_SYMBOL_COMMAND = r"\newglossaryentry"


@dataclass(frozen=True)
class SymbolBlock:
    text: str
    sort_key: str
    start: int
    end: int


def _parse_symbol_block(content: str, start: int) -> tuple[SymbolBlock, int]:
    if not content.startswith(_SYMBOL_COMMAND, start):
        raise ValueError(f"Expected {_SYMBOL_COMMAND!r} at index {start}")

    cursor = start + len(_SYMBOL_COMMAND)
    key, cursor = _parse_braced_argument(content, cursor)
    _body, cursor = _parse_braced_argument(content, cursor)

    text = content[start:cursor]
    sort_key = key.strip().casefold()
    return SymbolBlock(text=text, sort_key=sort_key, start=start, end=cursor), cursor


def parse_symbol_blocks(content: str) -> list[SymbolBlock]:
    blocks: list[SymbolBlock] = []
    search_from = 0

    while True:
        start = _find_command_outside_comments(
            content, _SYMBOL_COMMAND, search_from
        )
        if start == -1:
            break
        try:
            block, cursor = _parse_symbol_block(content, start)
        except ValueError:
            search_from = start + len(_SYMBOL_COMMAND)
            continue
        blocks.append(block)
        search_from = cursor

    return blocks


def format_symbols_content(content: str) -> str:
    blocks = parse_symbol_blocks(content)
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


def format_symbols_file(path: Path) -> bool:
    """Sort symbols in ``path`` by glossary tag. Returns True if rewritten."""
    original = path.read_text(encoding="utf-8")
    formatted = format_symbols_content(original)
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
