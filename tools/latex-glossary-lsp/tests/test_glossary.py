"""Tests for the glossary language server."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from latex_glossary_lsp.parser import (
    GlossaryEntry,
    parse_acronyms,
    parse_symbols,
    strip_latex_markup,
)


class ParserTests(unittest.TestCase):
    def test_nested_acronym_braces(self) -> None:
        content = r"\newacronym{cdft}{cDFT}{constrained {\gls{dft}}}"
        entry = parse_acronyms(content)[0]
        self.assertEqual(entry.key, "cdft")
        self.assertEqual(entry.short, "cDFT")
        self.assertEqual(entry.description, "constrained dft")

    def test_parses_acronym_plural_fields(self) -> None:
        content = (
            r"\newacronym[plural={CPUs},longplural={central processing units}]"
            r"{cpu}{CPU}{central processing unit}"
        )
        entry = parse_acronyms(content)[0]
        self.assertEqual(entry.plural, "CPUs")
        self.assertEqual(entry.longplural, "central processing units")

    def test_symbol_entry(self) -> None:
        content = r"""
\newglossaryentry{carrier}{
  type=symbols,
  name={\ensuremath{\mathscr{C}}},
  description={carrier},
  sort=C
}
"""
        entry = parse_symbols(content)[0]
        self.assertEqual(entry.key, "carrier")
        self.assertIn("C", entry.short)
        self.assertEqual(entry.math_latex, r"\mathscr{C}")
        self.assertEqual(entry.description, "carrier")


    def test_ignores_commented_and_malformed_definitions(self) -> None:
        content = (
            "% \\newacronym{commented}{C}{commented}\n"
            r"\newacronym{valid}{V}{valid}"
            "\n"
            r"\newacronym{broken}{B}{"
        )
        entries = parse_acronyms(content)
        self.assertEqual([entry.key for entry in entries], ["valid"])

        symbols = parse_symbols(
            "% \\newglossaryentry{commented}{name={C},description={commented}}\n"
            r"\newglossaryentry{valid}{name={V},description={valid}}"
            "\n"
            r"\newglossaryentry{broken}{name={"
        )
        self.assertEqual([entry.key for entry in symbols], ["valid"])

    def test_strip_ce_command(self) -> None:
        self.assertEqual(strip_latex_markup(r"\ce{SiO2}"), "SiO2")


class CompletionTests(unittest.TestCase):
    def test_completion_item_inserts_gls_snippet(self) -> None:
        from lsprotocol.types import CompletionItemKind, InsertTextFormat

        from latex_glossary_lsp.server import _completion_items_for_entry

        entry = GlossaryEntry(
            key="pdms",
            short="PDMS",
            description="polydimethylsiloxane",
            entry_type="acronym",
        )

        items = _completion_items_for_entry(entry)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].label, "gls · pdms")
        self.assertEqual(items[0].detail, "PDMS — polydimethylsiloxane")
        self.assertEqual(items[0].filter_text, "pdms")
        self.assertEqual(items[0].insert_text, r"\gls{pdms}$0")
        self.assertEqual(items[0].insert_text_format, InsertTextFormat.Snippet)
        self.assertEqual(items[0].kind, CompletionItemKind.Snippet)

    def test_completion_items_include_plural_acronym_only(self) -> None:
        from latex_glossary_lsp.server import _completion_items_for_entry

        acronym = GlossaryEntry(
            key="cpu",
            short="CPU",
            description="central processing unit",
            entry_type="acronym",
            plural="CPUs",
            longplural="central processing units",
        )
        symbol = GlossaryEntry(
            key="cpu",
            short="CPU",
            description="central processing unit",
            entry_type="symbol",
            plural="CPUs",
            longplural="central processing units",
        )

        self.assertEqual(
            [item.insert_text for item in _completion_items_for_entry(acronym)],
            [r"\gls{cpu}$0", r"\glspl{cpu}$0"],
        )
        self.assertEqual(
            [item.insert_text for item in _completion_items_for_entry(symbol)],
            [r"\gls{cpu}$0"],
        )

    def test_completion_returns_items_for_tex_only(self) -> None:
        from lsprotocol.types import CompletionParams, Position, TextDocumentIdentifier

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            completion,
        )

        ls = GlossarySnippetLanguageServer()
        ls.glossary_entries = [
            GlossaryEntry(
                key="pdms",
                short="PDMS",
                description="polydimethylsiloxane",
                entry_type="acronym",
            )
        ]

        tex_items = completion(
            ls,
            CompletionParams(
                text_document=TextDocumentIdentifier(uri="file:///project/main.tex"),
                position=Position(line=0, character=0),
            ),
        )
        other_items = completion(
            ls,
            CompletionParams(
                text_document=TextDocumentIdentifier(uri="file:///project/notes.md"),
                position=Position(line=0, character=0),
            ),
        )

        self.assertEqual([item.label for item in tex_items or []], ["gls · pdms"])
        self.assertIsNone(other_items)



class ServerHandlerTests(unittest.TestCase):
    def test_initialized_accepts_none_notification_param(self) -> None:
        from lsprotocol.types import INITIALIZED

        from latex_glossary_lsp.server import server

        handler = server.protocol.fm.features[INITIALIZED]
        handler(None)

    def test_workspace_configuration_reloads_configured_entries(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _request_workspace_configuration,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "report"
            report.mkdir()
            (report / "acronyms.tex").write_text(
                r"\newacronym{foo}{FOO}{configured acronym}",
                encoding="utf-8",
            )
            (report / "symbols.tex").write_text("", encoding="utf-8")

            ls = GlossarySnippetLanguageServer()
            ls.workspace_root = root

            def fake_workspace_configuration(params, callback):
                self.assertEqual(params.items[0].section, "latex-glossary-lsp")
                callback(
                    {
                        "acronymsFile": "report/acronyms.tex",
                        "symbolsFile": "report/symbols.tex",
                    }
                )

            ls.workspace_configuration = fake_workspace_configuration

            with (
                patch("latex_glossary_lsp.server.server", ls),
                patch("latex_glossary_lsp.server._refresh_glossary_diagnostics"),
            ):
                _request_workspace_configuration(ls)

            self.assertEqual([entry.key for entry in ls.glossary_entries], ["foo"])

    def test_acronyms_uri_matches_configured_and_basename_paths(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _is_acronyms_uri,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/project")
        ls.config.acronyms_file = "src/acronyms.tex"

        self.assertTrue(
            _is_acronyms_uri(ls, "file:///project/src/acronyms.tex"),
        )
        self.assertTrue(
            _is_acronyms_uri(ls, "file:///project/src/acronyms.tex"),
        )
        ls.workspace_root = Path("/project/src")
        self.assertTrue(
            _is_acronyms_uri(ls, "file:///project/src/acronyms.tex"),
        )
        self.assertFalse(
            _is_acronyms_uri(ls, "file:///project/src/symbols.tex"),
        )

    def test_symbols_uri_matches_with_suffix_when_workspace_root_is_wrong(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _is_symbols_uri,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/incorrect/root")
        ls.config.symbols_file = "src/symbols.tex"

        self.assertTrue(
            _is_symbols_uri(
                ls,
                "file:///home/carson/project/src/symbols.tex",
            ),
        )

    def test_symbols_uri_matches_configured_path(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _is_symbols_uri,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/project")
        ls.config.symbols_file = "src/symbols.tex"

        self.assertTrue(
            _is_symbols_uri(ls, "file:///project/src/symbols.tex"),
        )
        self.assertFalse(
            _is_symbols_uri(ls, "file:///project/src/acronyms.tex"),
        )

    def test_refresh_glossary_diagnostics_uses_text_document_values(self) -> None:
        from lsprotocol.types import TextDocumentItem, TextDocumentSyncKind
        from pygls.workspace import Workspace

        workspace = Workspace("file:///project", TextDocumentSyncKind.Incremental)
        workspace.put_text_document(
            TextDocumentItem(
                uri="file:///project/src/ch/intro.tex",
                language_id="latex",
                version=1,
                text="Approximating DFT with machine learning.",
            )
        )

        for key in workspace.text_documents:
            self.assertIsInstance(key, str)

        documents = list(workspace.text_documents.values())
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].uri, "file:///project/src/ch/intro.tex")


    def test_full_document_range_handles_trailing_newline(self) -> None:
        from latex_glossary_lsp.server import _full_document_range

        result = _full_document_range("first\nsecond\n")
        self.assertEqual(result.start.line, 0)
        self.assertEqual(result.start.character, 0)
        self.assertEqual(result.end.line, 2)
        self.assertEqual(result.end.character, 0)

    def test_workspace_edit_path_constructs_protocol_params(self) -> None:
        from unittest.mock import MagicMock

        from latex_glossary_lsp.server import _apply_full_document_text

        ls = MagicMock()
        _apply_full_document_text(ls, "file:///project/a.tex", "a\n", "b\n")
        params = ls.workspace_apply_edit.call_args.args[0]
        edit = params.edit.document_changes[0].edits[0]
        self.assertEqual(edit.new_text, "b\n")
        self.assertEqual((edit.range.end.line, edit.range.end.character), (1, 0))

    def test_load_entries_prefers_unsaved_glossary_document(self) -> None:
        from unittest.mock import MagicMock, patch

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _load_glossary_entries,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            acronyms = root / "src/acronyms.tex"
            acronyms.write_text(
                r"\newacronym{disk}{DISK}{disk entry}",
                encoding="utf-8",
            )
            (root / "src/symbols.tex").write_text("", encoding="utf-8")

            ls = GlossarySnippetLanguageServer()
            ls.workspace_root = root
            document = MagicMock(source=r"\newacronym{open}{OPEN}{open entry}")
            workspace = MagicMock()
            workspace.get_text_document.return_value = document
            with patch.object(
                type(ls),
                "workspace",
                new_callable=lambda: property(lambda self: workspace),
            ):
                _load_glossary_entries(ls)

        self.assertEqual([entry.key for entry in ls.glossary_entries], ["open"])

    def test_did_change_refreshes_all_open_documents(self) -> None:
        from unittest.mock import MagicMock, patch

        from lsprotocol.types import (
            DidChangeTextDocumentParams,
            TextDocumentIdentifier,
        )
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            did_change,
        )

        ls = GlossarySnippetLanguageServer()
        params = DidChangeTextDocumentParams(
            text_document=TextDocumentIdentifier(uri="file:///project/ch/intro.tex"),
            content_changes=[],
        )
        with patch(
            "latex_glossary_lsp.server._refresh_glossary_diagnostics"
        ) as refresh:
            did_change(ls, params)
        refresh.assert_called_once_with(ls)

class HoverContentTests(unittest.TestCase):
    def test_hover_markdown_uses_short_and_description(self) -> None:
        from latex_glossary_lsp.server import _hover_markdown_for_entry

        entry = GlossaryEntry(
            key="pdms",
            short="PDMS",
            description="polydimethylsiloxane",
            entry_type="acronym",
        )
        self.assertEqual(
            _hover_markdown_for_entry(entry),
            "**PDMS** — polydimethylsiloxane\n\n`acronym` — `pdms`",
        )

    def test_hover_markdown_falls_back_to_key_when_short_blank(self) -> None:
        from latex_glossary_lsp.server import _hover_markdown_for_entry

        entry = GlossaryEntry(
            key="pdms",
            short="",
            description="",
            entry_type="symbol",
        )
        self.assertEqual(
            _hover_markdown_for_entry(entry),
            "**pdms**\n\n`symbol` — `pdms`",
        )


    def test_math_symbol_hover_returns_latex_and_reference_range(self) -> None:
        from types import SimpleNamespace
        from lsprotocol.types import Position

        from latex_glossary_lsp.server import (
            _math_symbol_hover_data,
            math_symbol_hover,
        )

        ls = SimpleNamespace(
            config=SimpleNamespace(
                acronyms_file="src/acronyms.tex",
                symbols_file="src/symbols.tex",
            ),
            glossary_entries=[
                GlossaryEntry(
                    key="carrier",
                    short="C",
                    description="carrier",
                    entry_type="symbol",
                    math_latex=r"\mathscr{C}",
                )
            ],
            workspace=SimpleNamespace(
                get_text_document=lambda _: SimpleNamespace(
                    source=r"\gls{carrier}"
                )
            ),
            workspace_root=None,
        )
        self.assertEqual(
            _math_symbol_hover_data(
                ls,
                "file:///project/chapter.tex",
                Position(line=0, character=6),
            ),
            {
                "description": "carrier",
                "key": "carrier",
                "latex": r"\mathscr{C}",
                "range": {
                    "end": {"character": 13, "line": 0},
                    "start": {"character": 0, "line": 0},
                },
            },
        )
        self.assertEqual(
            math_symbol_hover(
                ls,
                SimpleNamespace(
                    text_document=SimpleNamespace(
                        uri="file:///project/chapter.tex"
                    ),
                    position=SimpleNamespace(line=0, character=6),
                ),
            ),
            _math_symbol_hover_data(
                ls,
                "file:///project/chapter.tex",
                Position(line=0, character=6),
            ),
        )

    def test_entry_for_key_finds_matching_entry(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _entry_for_key,
        )

        ls = GlossarySnippetLanguageServer()
        ls.glossary_entries = [
            GlossaryEntry(
                key="pdms",
                short="PDMS",
                description="polydimethylsiloxane",
                entry_type="acronym",
            ),
            GlossaryEntry(
                key="dft",
                short="DFT",
                description="density functional theory",
                entry_type="acronym",
            ),
        ]
        self.assertEqual(_entry_for_key(ls, "dft").short, "DFT")
        self.assertIsNone(_entry_for_key(ls, "missing"))


class DefinitionHandlerTests(unittest.TestCase):
    def test_definition_jumps_to_existing_entry(self) -> None:
        from unittest.mock import MagicMock, patch

        from lsprotocol.types import (
            DefinitionParams,
            Location,
            Position,
            Range,
            TextDocumentIdentifier,
        )

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            definition,
        )

        ls = GlossarySnippetLanguageServer()
        target = Location(
            uri="file:///project/src/acronyms.tex",
            range=Range(
                start=Position(line=2, character=0),
                end=Position(line=2, character=45),
            ),
        )
        ls.entry_definitions = {"pdms": target}

        text_doc = MagicMock()
        text_doc.source = r"See \gls{pdms} here."
        fake_ws = MagicMock()
        fake_ws.get_text_document.return_value = text_doc

        with patch.object(
            type(ls), "workspace", new_callable=lambda: property(lambda self: fake_ws)
        ):
            result = definition(
                ls,
                DefinitionParams(
                    text_document=TextDocumentIdentifier(
                        uri="file:///project/ch/intro.tex"
                    ),
                    position=Position(line=0, character=8),
                ),
            )
        self.assertEqual(result, target)

    def test_definition_returns_none_for_unknown_key(self) -> None:
        from unittest.mock import MagicMock, patch

        from lsprotocol.types import (
            DefinitionParams,
            Position,
            TextDocumentIdentifier,
        )

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            definition,
        )

        ls = GlossarySnippetLanguageServer()
        ls.entry_definitions = {}

        text_doc = MagicMock()
        text_doc.source = r"See \gls{missing} here."
        fake_ws = MagicMock()
        fake_ws.get_text_document.return_value = text_doc

        with patch.object(
            type(ls), "workspace", new_callable=lambda: property(lambda self: fake_ws)
        ):
            result = definition(
                ls,
                DefinitionParams(
                    text_document=TextDocumentIdentifier(
                        uri="file:///project/ch/intro.tex"
                    ),
                    position=Position(line=0, character=8),
                ),
            )
        self.assertIsNone(result)


class CodeActionHandlerTests(unittest.TestCase):
    def test_code_action_offers_acronym_and_symbol_for_unknown_key(self) -> None:
        from unittest.mock import MagicMock, patch

        from lsprotocol.types import (
            CodeActionParams,
            Position,
            Range,
            TextDocumentIdentifier,
        )

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            code_action,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ls = GlossarySnippetLanguageServer()
            ls.workspace_root = root
            ls.entry_definitions = {}

            text_doc = MagicMock()
            text_doc.source = r"See \gls{newkey} here."
            fake_ws = MagicMock()
            fake_ws.get_text_document.return_value = text_doc

            with patch.object(
                type(ls),
                "workspace",
                new_callable=lambda: property(lambda self: fake_ws),
            ):
                actions = code_action(
                    ls,
                    CodeActionParams(
                        text_document=TextDocumentIdentifier(
                            uri="file:///project/ch/intro.tex"
                        ),
                        range=Range(
                            start=Position(line=0, character=8),
                            end=Position(line=0, character=8),
                        ),
                        context=None,
                    ),
                )

        self.assertIsNotNone(actions)
        assert actions is not None
        self.assertEqual(len(actions), 2)
        titles = sorted(a.title for a in actions)
        self.assertEqual(
            titles,
            [
                "Define 'newkey' as acronym in src/acronyms.tex",
                "Define 'newkey' as symbol in src/symbols.tex",
            ],
        )
        for action in actions:
            change = action.edit.document_changes[0]
            self.assertTrue(change.text_document.uri.endswith(".tex"))
            self.assertIn("newkey", change.edits[0].new_text)

    def test_code_action_skips_known_key(self) -> None:
        from unittest.mock import MagicMock, patch

        from lsprotocol.types import (
            CodeActionParams,
            Position,
            Range,
            TextDocumentIdentifier,
        )

        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            code_action,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/project")
        ls.entry_definitions = {"pdms": MagicMock()}

        text_doc = MagicMock()
        text_doc.source = r"See \gls{pdms} here."
        fake_ws = MagicMock()
        fake_ws.get_text_document.return_value = text_doc

        with patch.object(
            type(ls), "workspace", new_callable=lambda: property(lambda self: fake_ws)
        ):
            actions = code_action(
                ls,
                CodeActionParams(
                    text_document=TextDocumentIdentifier(
                        uri="file:///project/ch/intro.tex"
                    ),
                    range=Range(
                        start=Position(line=0, character=8),
                        end=Position(line=0, character=8),
                    ),
                    context=None,
                ),
            )
        self.assertIsNone(actions)

    def test_acronym_entry_template_uses_key(self) -> None:
        from latex_glossary_lsp.server import _acronym_entry_template

        rendered = _acronym_entry_template("foo")
        self.assertTrue(rendered.startswith("\\newacronym{foo}"))
        self.assertIn("__GLOSSARY_SHORT_HERE__", rendered)

    def test_symbol_entry_template_uses_key(self) -> None:
        from latex_glossary_lsp.server import _symbol_entry_template

        rendered = _symbol_entry_template("foo")
        self.assertIn("\\newglossaryentry{foo}", rendered)
        self.assertIn("sort={foo},", rendered)
        self.assertIn("__GLOSSARY_NAME_HERE__", rendered)
        self.assertIn("__GLOSSARY_DESCRIPTION_HERE__", rendered)


class UnfilledStubSortTests(unittest.TestCase):
    def test_has_unfilled_stub_detects_each_placeholder(self) -> None:
        from latex_glossary_lsp.server import _has_unfilled_stub

        for marker in (
            "__GLOSSARY_SHORT_HERE__",
            "__GLOSSARY_LONG_HERE__",
            "__GLOSSARY_NAME_HERE__",
            "__GLOSSARY_DESCRIPTION_HERE__",
        ):
            self.assertTrue(_has_unfilled_stub(f"x = {marker}"))

    def test_has_unfilled_stub_returns_false_when_no_placeholder(self) -> None:
        from latex_glossary_lsp.server import _has_unfilled_stub

        self.assertFalse(
            _has_unfilled_stub(r"\newacronym{pdms}{PDMS}{polydimethylsiloxane}")
        )

    def test_format_glossary_text_skips_sort_when_stub_unfilled(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _format_glossary_text,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/project")
        ls.config.acronyms_file = "src/acronyms.tex"
        ls.config.symbols_file = "src/symbols.tex"

        unsorted_with_stub = (
            r"\newacronym{zz}{ZZ}{zulu}" + "\n"
            r"\newacronym{aa}{__GLOSSARY_SHORT_HERE__}{__GLOSSARY_LONG_HERE__}" + "\n"
        )
        uri = (ls.workspace_root / ls.config.acronyms_file).as_uri()
        result = _format_glossary_text(ls, uri, unsorted_with_stub)
        self.assertIsNone(result)

    def test_format_glossary_text_sorts_when_no_stub(self) -> None:
        from latex_glossary_lsp.server import (
            GlossarySnippetLanguageServer,
            _format_glossary_text,
        )

        ls = GlossarySnippetLanguageServer()
        ls.workspace_root = Path("/project")
        ls.config.acronyms_file = "src/acronyms.tex"
        ls.config.symbols_file = "src/symbols.tex"

        unsorted = (
            r"\newacronym{zz}{ZZ}{zulu}" + "\n"
            r"\newacronym{aa}{AA}{alpha}" + "\n"
        )
        uri = (ls.workspace_root / ls.config.acronyms_file).as_uri()
        result = _format_glossary_text(ls, uri, unsorted)
        self.assertIsNotNone(result)
        self.assertIn(r"\newacronym{aa}", result or "")
        self.assertLess(
            (result or "").index(r"\newacronym{aa}"),
            (result or "").index(r"\newacronym{zz}"),
        )


if __name__ == "__main__":
    unittest.main()
