"""Tests for glossary snippet LSP."""

from __future__ import annotations

import json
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
from latex_glossary_lsp.snippets import (
    GLOSSARY_DESCRIPTION_PREFIX,
    entry_to_snippets,
    sync_snippets,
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


class SnippetPrefixTests(unittest.TestCase):
    def test_acronym_prefix_includes_key_short_and_long_form(self) -> None:
        entry = GlossaryEntry(
            key="pdms",
            short="PDMS",
            description="polydimethylsiloxane",
            entry_type="acronym",
        )
        snippet = entry_to_snippets(entry)["gls · pdms"]
        self.assertEqual(
            snippet["prefix"],
            ["pdms", "PDMS", "polydimethylsiloxane"],
        )

    def test_acronym_prefix_includes_dash_and_space_full_name_variants(self) -> None:
        entry = GlossaryEntry(
            key="d-a",
            short="DA",
            description="donor-acceptor",
            entry_type="acronym",
        )
        snippet = entry_to_snippets(entry)["gls · d-a"]
        self.assertEqual(
            snippet["prefix"],
            ["d-a", "DA", "donor-acceptor", "donor acceptor"],
        )

    def test_plural_snippet_requires_both_plural_fields(self) -> None:
        with_plural = GlossaryEntry(
            key="cpu",
            short="CPU",
            description="central processing unit",
            entry_type="acronym",
            plural="CPUs",
            longplural="central processing units",
        )
        without_longplural = GlossaryEntry(
            key="cpu",
            short="CPU",
            description="central processing unit",
            entry_type="acronym",
            plural="CPUs",
        )

        snippets = entry_to_snippets(with_plural)
        self.assertEqual(snippets["glspl · cpu"]["body"], [r"\glspl{cpu}$0"])
        self.assertEqual(
            snippets["glspl · cpu"]["prefix"],
            ["cpu", "CPUs", "central processing units"],
        )
        self.assertNotIn("glspl · cpu", entry_to_snippets(without_longplural))

    def test_plural_snippet_only_supports_acronyms(self) -> None:
        entry = GlossaryEntry(
            key="cpu",
            short="CPU",
            description="central processing unit",
            entry_type="symbol",
            plural="CPUs",
            longplural="central processing units",
        )
        self.assertNotIn("glspl · cpu", entry_to_snippets(entry))

    def test_symbol_prefix_is_tag_with_dash_variants(self) -> None:
        entry = GlossaryEntry(
            key="ipr-iao",
            short="IPR_IAO",
            description="inverse participation ratio",
            entry_type="symbol",
        )
        snippet = entry_to_snippets(entry)["gls · ipr-iao"]
        self.assertEqual(snippet["prefix"], ["ipr-iao", "ipr iao"])

    def test_symbol_prefix_without_dash_is_single_tag(self) -> None:
        entry = GlossaryEntry(
            key="carrier",
            short="C",
            description="carrier",
            entry_type="symbol",
        )
        snippet = entry_to_snippets(entry)["gls · carrier"]
        self.assertEqual(snippet["prefix"], "carrier")


class SnippetSyncTests(unittest.TestCase):
    def test_sync_writes_zed_object_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src/acronyms.tex").write_text(
                r"\newacronym{foo}{FOO}{a test acronym}",
                encoding="utf-8",
            )
            (root / "src/symbols.tex").write_text("", encoding="utf-8")

            merged = sync_snippets(
                root,
                {
                    "acronymsFile": "src/acronyms.tex",
                    "symbolsFile": "src/symbols.tex",
                    "snippetsFile": ".zed/snippets/latex.json",
                },
            )

            self.assertIn("gls · foo", merged)
            snippet = merged["gls · foo"]
            self.assertEqual(snippet["prefix"], ["foo", "FOO", "a test acronym"])
            self.assertEqual(snippet["body"], ["\\gls{foo}$0"])
            self.assertTrue(
                snippet["description"].startswith(GLOSSARY_DESCRIPTION_PREFIX)
            )

            on_disk = json.loads((root / ".zed/snippets/latex.json").read_text())
            self.assertEqual(on_disk, merged)

    def test_sync_preserves_manual_snippets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snippets_dir = root / ".zed/snippets"
            snippets_dir.mkdir(parents=True)
            snippets_path = snippets_dir / "latex.json"
            snippets_path.write_text(
                json.dumps(
                    {
                        "Manual snippet": {
                            "prefix": "manual",
                            "body": ["keep me$0"],
                            "description": "user-authored",
                        },
                        "gls · old": {
                            "prefix": "gls-old",
                            "body": ["\\gls{old}$0"],
                            "description": "(glossary) OLD — stale",
                        },
                    }
                ),
                encoding="utf-8",
            )
            (root / "src").mkdir()
            (root / "src/acronyms.tex").write_text(
                r"\newacronym{new}{NEW}{fresh}",
                encoding="utf-8",
            )
            (root / "src/symbols.tex").write_text("", encoding="utf-8")

            merged = sync_snippets(
                root,
                {
                    "acronymsFile": "src/acronyms.tex",
                    "symbolsFile": "src/symbols.tex",
                    "snippetsFile": ".zed/snippets/latex.json",
                },
            )

            self.assertIn("Manual snippet", merged)
            self.assertNotIn("gls · old", merged)
            self.assertIn("gls · new", merged)


    def test_sync_preserves_generated_snippets_from_other_workspaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root_a = base / "project-a"
            root_b = base / "project-b"
            for root in (root_a, root_b):
                (root / "src").mkdir(parents=True)
                (root / "src/symbols.tex").write_text("", encoding="utf-8")
            (root_a / "src/acronyms.tex").write_text(
                r"\newacronym{a}{A}{project a}",
                encoding="utf-8",
            )
            (root_b / "src/acronyms.tex").write_text(
                r"\newacronym{b}{B}{project b}",
                encoding="utf-8",
            )
            shared = base / "latex.json"
            config = {
                "acronymsFile": "src/acronyms.tex",
                "symbolsFile": "src/symbols.tex",
                "snippetsFile": str(shared),
            }

            sync_snippets(root_a, config)
            merged = sync_snippets(root_b, config)
            self.assertIn("gls · a", merged)
            self.assertIn("gls · b", merged)

            (root_a / "src/acronyms.tex").write_text("", encoding="utf-8")
            merged = sync_snippets(root_a, config)
            self.assertNotIn("gls · a", merged)
            self.assertIn("gls · b", merged)

class ServerHandlerTests(unittest.TestCase):
    def test_initialized_accepts_none_notification_param(self) -> None:
        from lsprotocol.types import INITIALIZED

        from latex_glossary_lsp.server import server

        handler = server.protocol.fm.features[INITIALIZED]
        handler(None)

    def test_workspace_configuration_syncs_with_configured_paths(self) -> None:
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
                        "snippetsFile": str(root / ".zed/snippets/latex.json"),
                    }
                )

            ls.workspace_configuration = fake_workspace_configuration

            with (
                patch("latex_glossary_lsp.server.server", ls),
                patch("latex_glossary_lsp.server._refresh_glossary_diagnostics"),
            ):
                _request_workspace_configuration(ls)

            snippets = json.loads((root / ".zed/snippets/latex.json").read_text())
            self.assertIn("gls · foo", snippets)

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
