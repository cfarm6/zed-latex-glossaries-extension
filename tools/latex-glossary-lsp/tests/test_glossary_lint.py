"""Tests for spelled-out glossary linting."""

from __future__ import annotations

import unittest

from lsprotocol.types import Position

from latex_glossary_lsp.glossary_lint import (
    find_glossary_reference_at_position,
    find_spelling_violations,
    find_undefined_references,
)
from latex_glossary_lsp.parser import GlossaryEntry, parse_acronyms, parse_symbols


class GlossaryLintTests(unittest.TestCase):
    def setUp(self) -> None:
        self.entries = [
            *parse_acronyms(
                r"\newacronym{dft}{DFT}{density functional theory}"
                r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}"
            ),
            *parse_symbols(
                r"""
\newglossaryentry{reactant-state}{
  type=symbols,
  name={\ensuremath{DA_{r}}},
  description={Reactant state},
  sort={DAr}
}
"""
            ),
        ]

    def test_flags_spelled_out_acronym_short_form(self) -> None:
        violations = find_spelling_violations(
            "Approximating DFT with machine learning.",
            self.entries,
        )
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].key, "dft")
        self.assertEqual(violations[0].matched_text, "DFT")

    def test_flags_spelled_out_acronym_long_form(self) -> None:
        violations = find_spelling_violations(
            r"\glspl{pnc} reactant-state density functional theory",
            self.entries,
        )
        keys = {violation.key for violation in violations}
        self.assertIn("dft", keys)

    def test_ignores_correct_gls_usage(self) -> None:
        violations = find_spelling_violations(
            r"Using \gls{dft} and \glspl{pdms} is correct.",
            self.entries,
        )
        self.assertEqual(violations, [])

    def test_ignores_glossary_definition_files_content(self) -> None:
        violations = find_spelling_violations(
            r"\newacronym{dft}{DFT}{density functional theory}",
            self.entries,
        )
        self.assertEqual(violations, [])

    def test_flags_symbol_description(self) -> None:
        violations = find_spelling_violations(
            "The Reactant state energy is lower.",
            self.entries,
        )
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].key, "reactant-state")

    def test_ignores_symbol_key_when_gls_used(self) -> None:
        violations = find_spelling_violations(
            r"The \gls{reactant-state} energy is lower.",
            self.entries,
        )
        self.assertEqual(violations, [])

    def test_ignores_comments(self) -> None:
        violations = find_spelling_violations(
            "% DFT is spelled out in this comment\nUsing \\gls{dft}.",
            self.entries,
        )
        self.assertEqual(violations, [])

    def test_replacement_message_fragment(self) -> None:
        violations = find_spelling_violations("DFT", self.entries)
        self.assertEqual(violations[0].replacement, r"\gls{dft}")

    def test_ignores_section_heading_titles(self) -> None:
        violations = find_spelling_violations(
            r"\subsubsection{Density Functional Theory}",
            self.entries,
        )
        self.assertEqual(violations, [])

    def test_ignores_subsection_optional_and_required_titles(self) -> None:
        violations = find_spelling_violations(
            r"\subsection[Charge Transport]{Charge Transport}",
            [
                *parse_acronyms(r"\newacronym{charge-transport}{CT}{charge transport}"),
            ],
        )
        self.assertEqual(violations, [])

    def test_still_flags_terms_outside_section_headings(self) -> None:
        violations = find_spelling_violations(
            r"\subsubsection{Density Functional Theory}"
            "\n"
            r"Approximating DFT with machine learning.",
            self.entries,
        )
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].matched_text, "DFT")


    def test_ignores_malformed_reference_while_typing(self) -> None:
        self.assertEqual(
            find_undefined_references(r"See \gls{unfinished", self.entries),
            [],
        )
        self.assertEqual(
            find_spelling_violations(r"See \gls{unfinished", self.entries),
            [],
        )

class ReferenceFinderTests(unittest.TestCase):
    def test_finds_reference_at_cursor_on_key(self) -> None:
        ref = find_glossary_reference_at_position(
            r"See \gls{pdms} for details.",
            Position(line=0, character=8),
        )
        self.assertIsNotNone(ref)
        self.assertEqual(ref.command, "gls")
        self.assertEqual(ref.key, "pdms")
        self.assertEqual(ref.range.start, Position(line=0, character=4))
        self.assertEqual(ref.range.end, Position(line=0, character=14))

    def test_returns_none_outside_reference(self) -> None:
        ref = find_glossary_reference_at_position(
            r"No glossary here.",
            Position(line=0, character=0),
        )
        self.assertIsNone(ref)

    def test_returns_none_inside_comment(self) -> None:
        ref = find_glossary_reference_at_position(
            r"% \gls{pdms}",
            Position(line=0, character=6),
        )
        self.assertIsNone(ref)

    def test_returns_innermost_reference_for_nested_calls(self) -> None:
        ref = find_glossary_reference_at_position(
            r"\gls{outer \gls{inner}}",
            Position(line=0, character=16),
        )
        self.assertIsNotNone(ref)
        self.assertEqual(ref.key, "inner")

    def test_supports_optional_square_bracket_argument(self) -> None:
        ref = find_glossary_reference_at_position(
            r"\gls[format=hyperbf]{pdms}",
            Position(line=0, character=20),
        )
        self.assertIsNotNone(ref)
        self.assertEqual(ref.key, "pdms")

    def test_handles_literal_percent(self) -> None:
        ref = find_glossary_reference_at_position(
            r"50\% off \gls{pdms}",
            Position(line=0, character=14),
        )
        self.assertIsNotNone(ref)
        self.assertEqual(ref.key, "pdms")

    def test_supports_uppercase_forms(self) -> None:
        ref = find_glossary_reference_at_position(
            r"\Glspl{CT}",
            Position(line=0, character=7),
        )
        self.assertIsNotNone(ref)
        self.assertEqual(ref.command, "Glspl")
        self.assertEqual(ref.key, "CT")


class UndefinedReferenceTests(unittest.TestCase):
    def test_flags_undefined_gls_reference(self) -> None:
        entries = parse_acronyms(r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}")
        undefined = find_undefined_references(r"See \gls{missing} here.", entries)
        self.assertEqual(len(undefined), 1)
        self.assertEqual(undefined[0].key, "missing")

    def test_does_not_flag_known_keys(self) -> None:
        entries = parse_acronyms(r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}")
        undefined = find_undefined_references(
            r"See \gls{pdms} and \gls{pdms} again.",
            entries,
        )
        self.assertEqual(undefined, [])

    def test_flags_repeated_undefined_keys(self) -> None:
        entries = parse_acronyms(r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}")
        undefined = find_undefined_references(
            r"\gls{missing} and \gls{missing}.",
            entries,
        )
        self.assertEqual([u.key for u in undefined], ["missing", "missing"])

    def test_ignores_references_inside_comments(self) -> None:
        entries = parse_acronyms(r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}")
        undefined = find_undefined_references(r"% \gls{missing}", entries)
        self.assertEqual(undefined, [])

    def test_range_covers_whole_command(self) -> None:
        entries: list[GlossaryEntry] = []
        undefined = find_undefined_references(r"text \gls{foo} text", entries)
        self.assertEqual(len(undefined), 1)
        ref = undefined[0]
        self.assertEqual(
            (ref.range.start.line, ref.range.start.character),
            (0, 5),
        )
        self.assertEqual(
            (ref.range.end.line, ref.range.end.character),
            (0, 14),
        )


if __name__ == "__main__":
    unittest.main()
