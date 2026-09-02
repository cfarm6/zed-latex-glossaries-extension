from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from lsprotocol.types import (
    INITIALIZE,
    INITIALIZED,
    TEXT_DOCUMENT_CODE_ACTION,
    TEXT_DOCUMENT_COMPLETION,
    TEXT_DOCUMENT_DEFINITION,
    TEXT_DOCUMENT_DID_CHANGE,
    TEXT_DOCUMENT_DID_CLOSE,
    TEXT_DOCUMENT_DID_OPEN,
    TEXT_DOCUMENT_DID_SAVE,
    TEXT_DOCUMENT_FORMATTING,
    TEXT_DOCUMENT_HOVER,
    TEXT_DOCUMENT_WILL_SAVE_WAIT_UNTIL,
    WORKSPACE_DID_CHANGE_CONFIGURATION,
    WORKSPACE_DID_CHANGE_WATCHED_FILES,
    ApplyWorkspaceEditParams,
    CodeAction,
    CodeActionKind,
    CodeActionParams,
    CompletionItem,
    CompletionItemKind,
    CompletionParams,
    ConfigurationItem,
    ConfigurationParams,
    DefinitionParams,
    Diagnostic,
    DiagnosticSeverity,
    DidChangeConfigurationParams,
    DidChangeTextDocumentParams,
    DidChangeWatchedFilesParams,
    DidChangeWatchedFilesRegistrationOptions,
    DidCloseTextDocumentParams,
    DidOpenTextDocumentParams,
    DidSaveTextDocumentParams,
    DocumentFormattingParams,
    FileChangeType,
    FileSystemWatcher,
    Hover,
    HoverParams,
    InitializeParams,
    InsertTextFormat,
    Location,
    MarkupContent,
    MarkupKind,
    OptionalVersionedTextDocumentIdentifier,
    Position,
    PublishDiagnosticsParams,
    Range,
    Registration,
    RegistrationParams,
    SaveOptions,
    TextDocumentEdit,
    TextDocumentSyncKind,
    TextEdit,
    WillSaveTextDocumentParams,
    WorkspaceEdit,
)
from pygls.lsp.server import LanguageServer

from latex_glossary_lsp.acronym_formatter import (
    format_acronyms_content,
    format_acronyms_file,
)
from latex_glossary_lsp.glossary_lint import (
    find_glossary_reference_at_position,
    find_spelling_violations,
    find_undefined_references,
)
from latex_glossary_lsp.parser import (
    GlossaryEntry,
    parse_acronyms,
    parse_symbols,
)
from latex_glossary_lsp.symbol_formatter import (
    format_symbols_content,
    format_symbols_file,
)

logger = logging.getLogger(__name__)

MATH_SYMBOL_HOVER = "latex-glossary-lsp/mathSymbolHover"


WATCHED_FILE_PATTERNS = (
    "**/*.tex",
    "src/acronyms.tex",
    "src/symbols.tex",
)


@dataclass
class GlossaryConfig:
    acronyms_file: str = "src/acronyms.tex"
    symbols_file: str = "src/symbols.tex"


class GlossarySnippetLanguageServer(LanguageServer):
    def __init__(self) -> None:
        super().__init__(
            "latex-glossary-lsp",
            "v0.1.0",
            text_document_sync_kind=TextDocumentSyncKind.Incremental,
        )
        self.config = GlossaryConfig()
        self.workspace_root: Path | None = None
        self.glossary_entries: list[GlossaryEntry] = []
        self.entry_definitions: dict[str, Location] = {}


server = GlossarySnippetLanguageServer()


def _uri_to_path(uri: str) -> Path:
    parsed = urlparse(uri)
    return Path(unquote(parsed.path))


def _resolve_workspace_root(params: InitializeParams) -> Path | None:
    if params.workspace_folders:
        return _uri_to_path(params.workspace_folders[0].uri)
    if params.root_uri:
        return _uri_to_path(params.root_uri)
    if params.root_path:
        return Path(params.root_path)
    return None


def _update_config_from_dict(options: dict[str, Any] | None) -> None:
    if not isinstance(options, dict):
        return

    nested = options.get("latex-glossary-lsp")
    if isinstance(nested, dict):
        options = nested

    if "acronymsFile" in options:
        server.config.acronyms_file = str(options["acronymsFile"])
    if "symbolsFile" in options:
        server.config.symbols_file = str(options["symbolsFile"])


def _apply_workspace_configuration(
    ls: GlossarySnippetLanguageServer, config: Any
) -> None:
    if isinstance(config, list):
        for item in config:
            _apply_workspace_configuration(ls, item)
        return
    if isinstance(config, dict):
        _update_config_from_dict(config)


def _request_workspace_configuration(ls: GlossarySnippetLanguageServer) -> None:
    def handle_configuration(config: Any) -> None:
        try:
            _apply_workspace_configuration(ls, config)
            _load_glossary_entries(ls)
            _refresh_glossary_diagnostics(ls)
            logger.info("Loaded latex-glossary-lsp workspace configuration")
        except Exception:
            logger.exception(
                "Failed to apply latex-glossary-lsp workspace configuration"
            )

    try:
        ls.workspace_configuration(
            ConfigurationParams(
                items=[ConfigurationItem(section="latex-glossary-lsp")],
            ),
            callback=handle_configuration,
        )
    except Exception:
        logger.exception("Failed to request latex-glossary-lsp workspace configuration")


def _configured_file_paths(
    ls: GlossarySnippetLanguageServer, relative_file: str
) -> list[Path]:
    if ls.workspace_root is None:
        return []

    configured = Path(relative_file)
    candidates = [
        (ls.workspace_root / configured).resolve(),
        (ls.workspace_root / configured.name).resolve(),
    ]

    unique: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


def _is_configured_file_uri(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    relative_file: str,
) -> bool:
    try:
        file_path = _uri_to_path(uri).resolve()
    except OSError:
        return False

    configured = Path(relative_file).as_posix()
    actual = file_path.as_posix()
    if actual.endswith(configured):
        return True

    return file_path in _configured_file_paths(ls, relative_file)


def _is_acronyms_uri(ls: GlossarySnippetLanguageServer, uri: str) -> bool:
    return _is_configured_file_uri(ls, uri, ls.config.acronyms_file)


def _is_symbols_uri(ls: GlossarySnippetLanguageServer, uri: str) -> bool:
    return _is_configured_file_uri(ls, uri, ls.config.symbols_file)


def _is_glossary_source_uri(ls: GlossarySnippetLanguageServer, uri: str) -> bool:
    return _is_acronyms_uri(ls, uri) or _is_symbols_uri(ls, uri)


def _read_document_text(ls: GlossarySnippetLanguageServer, uri: str, path: Path) -> str:
    try:
        return ls.workspace.get_text_document(uri).source
    except Exception:
        return path.read_text(encoding="utf-8")


def _full_document_range(text: str) -> Range:
    if not text:
        return Range(start=Position(0, 0), end=Position(0, 0))

    lines = text.splitlines()
    if text.endswith(("\n", "\r")):
        end = Position(line=len(lines), character=0)
    else:
        end = Position(line=len(lines) - 1, character=len(lines[-1]))
    return Range(start=Position(0, 0), end=end)


def _format_glossary_text(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    original: str,
) -> str | None:
    if _is_acronyms_uri(ls, uri):
        formatted = format_acronyms_content(original)
    elif _is_symbols_uri(ls, uri):
        formatted = format_symbols_content(original)
    else:
        return None

    if _has_unfilled_stub(original):
        return None

    if formatted == original:
        return None
    return formatted


def _format_edits_for_uri(
    ls: GlossarySnippetLanguageServer,
    uri: str,
) -> list[TextEdit]:
    if not _is_glossary_source_uri(ls, uri):
        return []

    path = _uri_to_path(uri)
    original = _read_document_text(ls, uri, path)
    formatted = _format_glossary_text(ls, uri, original)
    if formatted is None:
        return []

    return [TextEdit(range=_full_document_range(original), new_text=formatted)]


def _write_formatted_glossary_file(
    ls: GlossarySnippetLanguageServer, uri: str, path: Path
) -> None:
    if _is_acronyms_uri(ls, uri):
        format_acronyms_file(path)
    elif _is_symbols_uri(ls, uri):
        format_symbols_file(path)


def _maybe_format_glossary_file(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    reason: str = "",
) -> None:
    if not _is_glossary_source_uri(ls, uri):
        return

    path = _uri_to_path(uri)
    try:
        original = _read_document_text(ls, uri, path)
        formatted = _format_glossary_text(ls, uri, original)
        if formatted is None:
            return

        _write_formatted_glossary_file(ls, uri, path)
        _apply_full_document_text(ls, uri, original, formatted)
        logger.info("Sorted glossary source %s (%s)", path.name, reason or "format")
    except Exception:
        logger.exception("Failed to sort glossary source for %s (%s)", uri, reason)


def _apply_full_document_text(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    original: str,
    formatted: str,
) -> None:
    edit = TextEdit(range=_full_document_range(original), new_text=formatted)
    ls.workspace_apply_edit(
        ApplyWorkspaceEditParams(
            edit=WorkspaceEdit(
                document_changes=[
                    TextDocumentEdit(
                        text_document=OptionalVersionedTextDocumentIdentifier(
                            uri=uri,
                            version=None,
                        ),
                        edits=[edit],
                    )
                ]
            )
        )
    )


def _load_glossary_entries(ls: GlossarySnippetLanguageServer) -> list[GlossaryEntry]:
    if ls.workspace_root is None:
        return []

    entries: list[GlossaryEntry] = []
    definitions: dict[str, Location] = {}

    configured_files = (
        (ls.config.acronyms_file, parse_acronyms),
        (ls.config.symbols_file, parse_symbols),
    )
    for relative_file, parser in configured_files:
        path = (ls.workspace_root / relative_file).resolve()
        uri = path.as_uri()
        try:
            text = _read_document_text(ls, uri, path)
        except OSError:
            continue

        try:
            parsed_entries = parser(text)
        except ValueError:
            logger.exception("Failed to parse glossary source %s", path)
            continue

        for entry in parsed_entries:
            entries.append(entry)
            if entry.range is not None:
                definitions[entry.key] = Location(uri=uri, range=entry.range)

    ls.glossary_entries = entries
    ls.entry_definitions = definitions
    return entries


def _is_lintable_tex_uri(ls: GlossarySnippetLanguageServer, uri: str) -> bool:
    if not uri.endswith(".tex"):
        return False
    return not _is_glossary_source_uri(ls, uri)


def _diagnostics_for_text(
    ls: GlossarySnippetLanguageServer,
    text: str,
) -> list[Diagnostic]:
    violations = find_spelling_violations(text, ls.glossary_entries)
    diagnostics: list[Diagnostic] = []

    for violation in violations:
        entry_label = "acronym" if violation.entry_type == "acronym" else "symbol"
        diagnostics.append(
            Diagnostic(
                range=Range(
                    start=Position(violation.line, violation.start_character),
                    end=Position(violation.line, violation.end_character),
                ),
                message=(
                    f"Use {violation.replacement} instead of spelling out this "
                    f"glossary {entry_label}."
                ),
                severity=DiagnosticSeverity.Error,
                source="latex-glossary-lsp",
                code="glossary-spelled-out",
            )
        )

    for undefined in find_undefined_references(text, ls.glossary_entries):
        diagnostics.append(
            Diagnostic(
                range=undefined.range,
                message=(
                    f"Glossary entry '{undefined.key}' is not defined. "
                    f"Add \\newacronym{{{undefined.key}}}{{SHORT}}{{long form}} "
                    f"to acronyms.tex or a \\newglossaryentry to symbols.tex."
                ),
                severity=DiagnosticSeverity.Error,
                source="latex-glossary-lsp",
                code="glossary-undefined-reference",
            )
        )

    return diagnostics


_STUB_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "__GLOSSARY_SHORT_HERE__",
    "__GLOSSARY_LONG_HERE__",
    "__GLOSSARY_NAME_HERE__",
    "__GLOSSARY_DESCRIPTION_HERE__",
)


def _has_unfilled_stub(content: str) -> bool:
    return any(marker in content for marker in _STUB_PLACEHOLDER_MARKERS)


def _acronym_entry_template(key: str) -> str:
    return (
        f"\\newacronym{{{key}}}{{__GLOSSARY_SHORT_HERE__}}{{__GLOSSARY_LONG_HERE__}}\n"
    )


def _symbol_entry_template(key: str) -> str:
    return (
        f"\\newglossaryentry{{{key}}}\n"
        "{\n"
        "  type=symbols,\n"
        f"  sort={{{key}}},\n"
        "  name={__GLOSSARY_NAME_HERE__},\n"
        "  description={__GLOSSARY_DESCRIPTION_HERE__},\n"
        "}\n\n"
    )


def _file_end_position(text: str) -> Position:
    return _full_document_range(text).end


def _build_definition_code_action(
    *,
    title: str,
    file_uri: str,
    template: str,
) -> CodeAction:
    path = _uri_to_path(file_uri)
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    end = _file_end_position(text)
    return CodeAction(
        title=title,
        kind=CodeActionKind.QuickFix,
        edit=WorkspaceEdit(
            document_changes=[
                TextDocumentEdit(
                    text_document=OptionalVersionedTextDocumentIdentifier(
                        uri=file_uri,
                        version=None,
                    ),
                    edits=[
                        TextEdit(
                            range=Range(start=end, end=end),
                            new_text=template,
                        )
                    ],
                )
            ]
        ),
    )


def _hover_markdown_for_entry(entry: GlossaryEntry) -> str:
    label = entry.short.strip() or entry.key
    description = entry.description.strip()
    kind = entry.entry_type

    if description and description != label:
        body = f"**{label}** — {description}"
    else:
        body = f"**{label}**"
    return f"{body}\n\n`{kind}` — `{entry.key}`"


def _entry_for_key(
    ls: GlossarySnippetLanguageServer,
    key: str,
) -> GlossaryEntry | None:
    for entry in ls.glossary_entries:
        if entry.key == key:
            return entry
    return None


def _completion_items_for_entry(entry: GlossaryEntry) -> list[CompletionItem]:
    commands = [("gls", entry.short, entry.description)]
    if entry.entry_type == "acronym" and entry.plural and entry.longplural:
        commands.append(("glspl", entry.plural, entry.longplural))

    return [
        CompletionItem(
            label=f"{command} · {entry.key}",
            detail=f"{short} — {description}",
            kind=CompletionItemKind.Snippet,
            insert_text=f"\\{command}{{{entry.key}}}$0",
            insert_text_format=InsertTextFormat.Snippet,
            filter_text=entry.key,
        )
        for command, short, description in commands
    ]


@server.feature(TEXT_DOCUMENT_COMPLETION)
def completion(
    ls: GlossarySnippetLanguageServer,
    params: CompletionParams,
) -> list[CompletionItem] | None:
    if not params.text_document.uri.endswith(".tex"):
        return None
    return [
        item
        for entry in ls.glossary_entries
        for item in _completion_items_for_entry(entry)
    ]


def _publish_glossary_diagnostics(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    text: str | None = None,
) -> None:
    if not _is_lintable_tex_uri(ls, uri):
        return

    if text is None:
        try:
            text = ls.workspace.get_text_document(uri).source
        except Exception:
            return

    ls.text_document_publish_diagnostics(
        PublishDiagnosticsParams(
            uri=uri,
            diagnostics=_diagnostics_for_text(ls, text),
        )
    )


def _refresh_glossary_diagnostics(ls: GlossarySnippetLanguageServer) -> None:
    for document in ls.workspace.text_documents.values():
        _publish_glossary_diagnostics(ls, document.uri, document.source)


def _path_matches_config(relative_path: str) -> bool:
    return relative_path in {
        server.config.acronyms_file,
        server.config.symbols_file,
    }


def _relative_path_from_uri(uri: str) -> str | None:
    if server.workspace_root is None:
        return None

    file_path = _uri_to_path(uri)
    try:
        return file_path.relative_to(server.workspace_root).as_posix()
    except ValueError:
        return None


@server.feature(INITIALIZE)
def initialize(ls: GlossarySnippetLanguageServer, params: InitializeParams) -> None:
    ls.workspace_root = _resolve_workspace_root(params)

    if params.initialization_options and isinstance(
        params.initialization_options, dict
    ):
        _update_config_from_dict(params.initialization_options)

    _load_glossary_entries(ls)


@server.feature(WORKSPACE_DID_CHANGE_CONFIGURATION)
def did_change_configuration(
    ls: GlossarySnippetLanguageServer,
    params: DidChangeConfigurationParams,
) -> None:
    settings = params.settings
    if isinstance(settings, dict):
        _update_config_from_dict(settings)
        _load_glossary_entries(ls)
        _refresh_glossary_diagnostics(ls)


@server.feature(INITIALIZED)
def initialized(
    ls: GlossarySnippetLanguageServer, _params: object | None = None
) -> None:
    _request_workspace_configuration(ls)
    ls.client_register_capability(
        RegistrationParams(
            registrations=[
                Registration(
                    id="glossary-snippet-watched-files",
                    method=WORKSPACE_DID_CHANGE_WATCHED_FILES,
                    register_options=DidChangeWatchedFilesRegistrationOptions(
                        watchers=[
                            FileSystemWatcher(glob_pattern=pattern)
                            for pattern in WATCHED_FILE_PATTERNS
                        ]
                    ),
                )
            ]
        )
    )

@server.feature(TEXT_DOCUMENT_DID_OPEN)
def did_open(
    ls: GlossarySnippetLanguageServer,
    params: DidOpenTextDocumentParams,
) -> None:
    uri = params.text_document.uri
    logger.debug("Opened %s", uri)
    if _is_glossary_source_uri(ls, uri):
        _load_glossary_entries(ls)
    _refresh_glossary_diagnostics(ls)


@server.feature(TEXT_DOCUMENT_DID_CHANGE)
def did_change(
    ls: GlossarySnippetLanguageServer,
    params: DidChangeTextDocumentParams,
) -> None:
    uri = params.text_document.uri
    if _is_glossary_source_uri(ls, uri):
        _load_glossary_entries(ls)
    _refresh_glossary_diagnostics(ls)


@server.feature(TEXT_DOCUMENT_DID_CLOSE)
def did_close(
    ls: GlossarySnippetLanguageServer,
    params: DidCloseTextDocumentParams,
) -> None:
    uri = params.text_document.uri
    logger.debug("Closed %s", uri)
    if _is_glossary_source_uri(ls, uri):
        _load_glossary_entries(ls)
    ls.text_document_publish_diagnostics(
        PublishDiagnosticsParams(uri=uri, diagnostics=[])
    )
    _refresh_glossary_diagnostics(ls)


@server.feature(TEXT_DOCUMENT_HOVER)
def hover(
    ls: GlossarySnippetLanguageServer,
    params: HoverParams,
) -> Hover | None:
    uri = params.text_document.uri
    if not _is_lintable_tex_uri(ls, uri):
        return None

    try:
        document = ls.workspace.get_text_document(uri)
        text = document.source
    except Exception:
        return None

    reference = find_glossary_reference_at_position(text, params.position)
    if reference is None:
        return None

    entry = _entry_for_key(ls, reference.key)
    if entry is None:
        return None

    return Hover(
        contents=MarkupContent(
            kind=MarkupKind.Markdown,
            value=_hover_markdown_for_entry(entry),
        ),
        range=reference.range,
    )


def _math_symbol_hover_data(
    ls: GlossarySnippetLanguageServer,
    uri: str,
    position: Position,
) -> dict[str, Any] | None:
    if not _is_lintable_tex_uri(ls, uri):
        return None

    try:
        text = ls.workspace.get_text_document(uri).source
    except Exception:
        return None

    reference = find_glossary_reference_at_position(text, position)
    if reference is None:
        return None

    entry = _entry_for_key(ls, reference.key)
    if entry is None or not entry.math_latex:
        return None

    return {
        "description": entry.description,
        "key": entry.key,
        "latex": entry.math_latex,
        "range": {
            "end": {
                "character": reference.range.end.character,
                "line": reference.range.end.line,
            },
            "start": {
                "character": reference.range.start.character,
                "line": reference.range.start.line,
            },
        },
    }


def _request_field(value: Any, *names: str) -> Any:
    for name in names:
        field = (
            value.get(name)
            if isinstance(value, dict)
            else getattr(value, name, None)
        )
        if field is not None:
            return field
    return None


@server.feature(MATH_SYMBOL_HOVER)
def math_symbol_hover(
    ls: GlossarySnippetLanguageServer,
    params: Any,
) -> dict[str, Any] | None:
    text_document = _request_field(params, "textDocument", "text_document")
    position = _request_field(params, "position")
    if text_document is None or position is None:
        return None

    uri = _request_field(text_document, "uri")
    line = _request_field(position, "line")
    character = _request_field(position, "character")
    if not isinstance(uri, str) or not isinstance(line, int) or not isinstance(character, int):
        return None

    return _math_symbol_hover_data(
        ls,
        uri,
        Position(line=line, character=character),
    )


@server.feature(TEXT_DOCUMENT_DEFINITION)
def definition(
    ls: GlossarySnippetLanguageServer,
    params: DefinitionParams,
) -> Location | list[Location] | None:
    uri = params.text_document.uri
    if not _is_lintable_tex_uri(ls, uri):
        return None

    try:
        text = ls.workspace.get_text_document(uri).source
    except Exception:
        return None

    reference = find_glossary_reference_at_position(text, params.position)
    if reference is None:
        return None

    location = ls.entry_definitions.get(reference.key)
    if location is None:
        return None
    return location


@server.feature(TEXT_DOCUMENT_CODE_ACTION)
def code_action(
    ls: GlossarySnippetLanguageServer,
    params: CodeActionParams,
) -> list[CodeAction] | None:
    uri = params.text_document.uri
    if not _is_lintable_tex_uri(ls, uri):
        return None
    if ls.workspace_root is None:
        return None

    try:
        text = ls.workspace.get_text_document(uri).source
    except Exception:
        return None

    reference = find_glossary_reference_at_position(text, params.range.start)
    if reference is None:
        return None

    if reference.key in ls.entry_definitions:
        return None

    acronyms_uri = (ls.workspace_root / ls.config.acronyms_file).as_uri()
    symbols_uri = (ls.workspace_root / ls.config.symbols_file).as_uri()

    return [
        _build_definition_code_action(
            title=f"Define '{reference.key}' as acronym in {ls.config.acronyms_file}",
            file_uri=acronyms_uri,
            template=_acronym_entry_template(reference.key),
        ),
        _build_definition_code_action(
            title=f"Define '{reference.key}' as symbol in {ls.config.symbols_file}",
            file_uri=symbols_uri,
            template=_symbol_entry_template(reference.key),
        ),
    ]


@server.feature(TEXT_DOCUMENT_WILL_SAVE_WAIT_UNTIL)
def will_save_wait_until(
    ls: GlossarySnippetLanguageServer,
    params: WillSaveTextDocumentParams,
) -> list[TextEdit]:
    uri = params.text_document.uri
    edits = _format_edits_for_uri(ls, uri)
    if edits:
        logger.info(
            "Sorting glossary source before save via willSaveWaitUntil: %s",
            _uri_to_path(uri).name,
        )
    return edits


@server.feature(TEXT_DOCUMENT_FORMATTING)
def format_document(
    ls: GlossarySnippetLanguageServer,
    params: DocumentFormattingParams,
) -> list[TextEdit]:
    uri = params.text_document.uri
    edits = _format_edits_for_uri(ls, uri)
    if edits:
        logger.info(
            "Formatting glossary source via textDocument/formatting: %s",
            _uri_to_path(uri).name,
        )
    return edits


@server.feature(TEXT_DOCUMENT_DID_SAVE, SaveOptions(include_text=False))
def did_save(
    ls: GlossarySnippetLanguageServer,
    params: DidSaveTextDocumentParams,
) -> None:
    uri = params.text_document.uri
    relative_path = _relative_path_from_uri(uri)

    if _is_glossary_source_uri(ls, uri):
        _maybe_format_glossary_file(ls, uri, reason=f"didSave:{relative_path or uri}")

    if relative_path and relative_path.endswith(".tex"):
        _load_glossary_entries(ls)
        _refresh_glossary_diagnostics(ls)

    if _is_lintable_tex_uri(ls, uri):
        _publish_glossary_diagnostics(ls, uri)


@server.feature(WORKSPACE_DID_CHANGE_WATCHED_FILES)
def did_change_watched_files(
    ls: GlossarySnippetLanguageServer,
    params: DidChangeWatchedFilesParams,
) -> None:
    for change in params.changes:
        relative_path = _relative_path_from_uri(change.uri)
        if relative_path is None:
            continue

        if change.type in {FileChangeType.Created, FileChangeType.Changed} and (
            relative_path.endswith(".tex") or _path_matches_config(relative_path)
        ):
            if _is_glossary_source_uri(ls, change.uri):
                _maybe_format_glossary_file(
                    ls,
                    change.uri,
                    reason=f"didChangeWatchedFiles:{relative_path}",
                )
            _load_glossary_entries(ls)
            _refresh_glossary_diagnostics(ls)
            return


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    server.start_io()


if __name__ == "__main__":
    main()
