"""Tests for symbol file sorting."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from glossary_snippet_lsp.symbol_formatter import (
    format_symbols_content,
    format_symbols_file,
    parse_symbol_blocks,
)


class SymbolFormatterTests(unittest.TestCase):
    def test_sorts_by_tag_name(self) -> None:
        content = (
            r"\newglossaryentry{zebra}{" + "\n"
            r"  type=symbols," + "\n"
            r"  name={Z}," + "\n"
            r"  description={last}" + "\n"
            r"}" + "\n\n"
            r"\newglossaryentry{alpha}{" + "\n"
            r"  type=symbols," + "\n"
            r"  name={A}," + "\n"
            r"  description={first}" + "\n"
            r"}" + "\n"
        )
        formatted = format_symbols_content(content)
        blocks = [block.text for block in parse_symbol_blocks(formatted)]
        self.assertEqual(len(blocks), 2)
        self.assertIn("alpha", blocks[0])
        self.assertIn("zebra", blocks[1])

    def test_sorts_tags_with_dashes_case_insensitively(self) -> None:
        content = (
            r"\newglossaryentry{Zebra-Tag}{" + "\n"
            r"  type=symbols," + "\n"
            r"  name={Z}," + "\n"
            r"  description={z}" + "\n"
            r"}" + "\n\n"
            r"\newglossaryentry{alpha-tag}{" + "\n"
            r"  type=symbols," + "\n"
            r"  name={A}," + "\n"
            r"  description={a}" + "\n"
            r"}" + "\n"
        )
        formatted = format_symbols_content(content)
        keys = [block.sort_key for block in parse_symbol_blocks(formatted)]
        self.assertEqual(keys, ["alpha-tag", "zebra-tag"])

    def test_format_file_writes_only_when_changed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "symbols.tex"
            path.write_text(
                r"\newglossaryentry{beta}{" + "\n"
                r"  type=symbols," + "\n"
                r"  name={B}," + "\n"
                r"  description={b}" + "\n"
                r"}" + "\n",
                encoding="utf-8",
            )
            self.assertFalse(format_symbols_file(path))

            path.write_text(
                path.read_text(encoding="utf-8")
                + r"\newglossaryentry{alpha}{" + "\n"
                r"  type=symbols," + "\n"
                r"  name={A}," + "\n"
                r"  description={a}" + "\n"
                r"}" + "\n",
                encoding="utf-8",
            )
            self.assertTrue(format_symbols_file(path))
            blocks = parse_symbol_blocks(path.read_text(encoding="utf-8"))
            self.assertEqual([block.sort_key for block in blocks], ["alpha", "beta"])


if __name__ == "__main__":
    unittest.main()
