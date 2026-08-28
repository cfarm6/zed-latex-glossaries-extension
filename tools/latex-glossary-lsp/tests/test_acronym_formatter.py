"""Tests for acronym file sorting."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from latex_glossary_lsp.acronym_formatter import (
    format_acronyms_content,
    format_acronyms_file,
    parse_acronym_blocks,
)


class AcronymFormatterTests(unittest.TestCase):
    def test_sorts_by_acronym_short_form(self) -> None:
        content = (
            r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}" + "\n"
            r"\newacronym{d-a}{DA}{donor-acceptor}" + "\n"
            r"\newacronym{dp}{DP}{Degree of Polymerization}" + "\n"
        )
        formatted = format_acronyms_content(content)
        blocks = [block.text for block in parse_acronym_blocks(formatted)]
        self.assertEqual(
            blocks,
            [
                r"\newacronym{d-a}{DA}{donor-acceptor}",
                r"\newacronym{dp}{DP}{Degree of Polymerization}",
                r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}",
            ],
        )

    def test_preserves_inter_entry_comments(self) -> None:
        content = (
            r"\newacronym{z}{Z}{zulu}" + "\n"
            "% keep this comment\n"
            r"\newacronym{a}{A}{alpha}" + "\n"
        )
        formatted = format_acronyms_content(content)
        self.assertIn("% keep this comment", formatted)
        self.assertLess(
            formatted.index(r"\newacronym{a}"),
            formatted.index(r"\newacronym{z}"),
        )

    def test_preserves_optional_square_bracket_arguments(self) -> None:
        content = (
            r"\newacronym{z}{ZZ}{zulu}" + "\n"
            r"\newacronym[longplural={polymer nanocomposites},shortplural={PNCs}]{pnc}{PNC}{polymer-nanocomposite}"
            + "\n"
        )
        formatted = format_acronyms_content(content)
        self.assertIn(
            r"\newacronym[longplural={polymer nanocomposites},shortplural={PNCs}]{pnc}{PNC}{polymer-nanocomposite}",
            formatted,
        )
        blocks = parse_acronym_blocks(formatted)
        self.assertEqual([block.sort_key for block in blocks], ["pnc", "zz"])

    def test_format_file_writes_only_when_changed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "acronyms.tex"
            path.write_text(
                r"\newacronym{b}{B}{bravo}" + "\n",
                encoding="utf-8",
            )
            self.assertFalse(format_acronyms_file(path))
            path.write_text(
                r"\newacronym{b}{B}{bravo}" + "\n"
                r"\newacronym{a}{A}{alpha}" + "\n",
                encoding="utf-8",
            )
            self.assertTrue(format_acronyms_file(path))
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                r"\newacronym{a}{A}{alpha}" + "\n"
                r"\newacronym{b}{B}{bravo}" + "\n",
            )


if __name__ == "__main__":
    unittest.main()
