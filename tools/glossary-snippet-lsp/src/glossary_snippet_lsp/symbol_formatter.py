from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from glossary_snippet_lsp.parser import _parse_braced_argument

_SYMBOL_COMMAND = r"\newglossaryentry"


@dataclass(frozen=True)
class SymbolBlock:
    text: str
    sort_key: str


def _parse_symbol_block(content: str, start: int) -> tuple[SymbolBlock, int]:
    if not content.startswith(_SYMBOL_COMMAND, start):
        raise ValueError(f"Expected {_SYMBOL_COMMAND!r} at index {start}")

    cursor = start + len(_SYMBOL_COMMAND)
    key, cursor = _parse_braced_argument(content, cursor)
    _body, cursor = _parse_braced_argument(content, cursor)

    text = content[start:cursor].strip()
    sort_key = key.strip().casefold()
    return SymbolBlock(text=text, sort_key=sort_key), cursor


def parse_symbol_blocks(content: str) -> list[SymbolBlock]:
    blocks: list[SymbolBlock] = []
    search_from = 0

    while True:
        start = content.find(_SYMBOL_COMMAND, search_from)
        if start == -1:
            break
        block, cursor = _parse_symbol_block(content, start)
        blocks.append(block)
        search_from = cursor

    return blocks


def format_symbols_content(content: str) -> str:
    blocks = parse_symbol_blocks(content)
    if not blocks:
        return content

    first_start = content.find(_SYMBOL_COMMAND)
    last_block = blocks[-1]
    last_end = content.rfind(last_block.text) + len(last_block.text)

    prefix = content[:first_start]
    suffix = content[last_end:].lstrip("\n\r")

    sorted_blocks = sorted(blocks, key=lambda block: block.sort_key)
    body = "\n\n".join(block.text for block in sorted_blocks)
    if body:
        body += "\n"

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
