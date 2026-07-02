from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from glossary_snippet_lsp.parser import GlossaryEntry, parse_acronyms_file, parse_symbols_file

GLOSSARY_DESCRIPTION_PREFIX = "(glossary)"
DEFAULT_SNIPPETS_FILE = str(Path.home() / ".config/zed/snippets/latex.json")


def resolve_snippets_path(workspace_root: Path, snippets_file: str) -> Path:
    path = Path(snippets_file).expanduser()
    if path.is_absolute():
        return path
    return workspace_root / path


def _unique_prefixes(*candidates: str) -> list[str]:
    prefixes: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        value = candidate.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        prefixes.append(value)
    return prefixes


def _expand_dash_variants(text: str) -> list[str]:
    value = text.strip()
    if not value:
        return []
    if "-" not in value:
        return [value]
    spaced = value.replace("-", " ")
    if spaced == value:
        return [value]
    return [value, spaced]


def _acronym_prefix_candidates(entry: GlossaryEntry) -> list[str]:
    candidates = [entry.key, entry.short]
    candidates.extend(_expand_dash_variants(entry.description))
    return candidates


def _symbol_prefix_candidates(entry: GlossaryEntry) -> list[str]:
    return _expand_dash_variants(entry.key)


def entry_spelling_variants(entry: GlossaryEntry) -> list[tuple[str, bool]]:
    """Return literal spellings to lint against as (text, case_sensitive)."""
    variants: list[tuple[str, bool]] = []
    seen: set[tuple[str, bool]] = set()

    def add(text: str, case_sensitive: bool) -> None:
        value = text.strip()
        if not value:
            return
        key = (value, case_sensitive)
        if key in seen:
            return
        seen.add(key)
        variants.append(key)

    if entry.entry_type == "acronym":
        add(entry.short, True)
        for candidate in _expand_dash_variants(entry.description):
            add(candidate, False)
        return variants

    if entry.entry_type == "symbol":
        for candidate in _expand_dash_variants(entry.key):
            add(candidate, False)
        description = entry.description.strip()
        if description and (
            len(description.split()) >= 2 or len(description) >= 12
        ):
            for candidate in _expand_dash_variants(description):
                add(candidate, False)
        return variants

    add(entry.key, False)
    return variants


def _entry_prefix(entry: GlossaryEntry) -> str | list[str]:
    if entry.entry_type == "acronym":
        prefixes = _unique_prefixes(*_acronym_prefix_candidates(entry))
    elif entry.entry_type == "symbol":
        prefixes = _unique_prefixes(*_symbol_prefix_candidates(entry))
    else:
        prefixes = _unique_prefixes(entry.key)

    if len(prefixes) == 1:
        return prefixes[0]
    return prefixes


def entry_to_snippets(entry: GlossaryEntry) -> dict[str, dict[str, Any]]:
    """Return one or more Zed snippet objects keyed by display name."""
    snippet = {
        "prefix": _entry_prefix(entry),
        "body": [f"\\gls{{{entry.key}}}$0"],
        "description": (
            f"{GLOSSARY_DESCRIPTION_PREFIX} {entry.short} — {entry.description}"
        ),
    }
    return {f"gls · {entry.key}": snippet}


def generate_snippets(entries: list[GlossaryEntry]) -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for entry in entries:
        merged.update(entry_to_snippets(entry))
    return merged


def merge_snippets(
    existing_path: Path,
    new_snippets: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    existing: dict[str, dict[str, Any]] = {}
    if existing_path.is_file():
        with existing_path.open(encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError(f"Expected JSON object in {existing_path}")
        existing = loaded

    kept = {
        name: snippet
        for name, snippet in existing.items()
        if not str(snippet.get("description", "")).startswith(GLOSSARY_DESCRIPTION_PREFIX)
    }
    return {**kept, **new_snippets}


def _write_json_atomic(path: Path, data: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temp_path, path)
    except Exception:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


class SnippetConfig:
    def __init__(
        self,
        acronyms_file: str = "src/acronyms.tex",
        symbols_file: str = "src/symbols.tex",
        snippets_file: str = DEFAULT_SNIPPETS_FILE,
    ) -> None:
        self.acronyms_file = acronyms_file
        self.symbols_file = symbols_file
        self.snippets_file = snippets_file

    @classmethod
    def from_mapping(cls, options: dict[str, Any] | SnippetConfig) -> SnippetConfig:
        if isinstance(options, SnippetConfig):
            return options

        return cls(
            acronyms_file=str(options.get("acronymsFile", "src/acronyms.tex")),
            symbols_file=str(options.get("symbolsFile", "src/symbols.tex")),
            snippets_file=str(options.get("snippetsFile", DEFAULT_SNIPPETS_FILE)),
        )


def sync_snippets(
    workspace_root: Path,
    config: SnippetConfig | dict[str, Any],
) -> dict[str, dict[str, Any]]:
    resolved = SnippetConfig.from_mapping(config)
    acronyms_path = workspace_root / resolved.acronyms_file
    symbols_path = workspace_root / resolved.symbols_file
    snippets_path = resolve_snippets_path(workspace_root, resolved.snippets_file)

    entries: list[GlossaryEntry] = []
    if acronyms_path.is_file():
        entries.extend(parse_acronyms_file(acronyms_path))
    if symbols_path.is_file():
        entries.extend(parse_symbols_file(symbols_path))

    entries.sort(key=lambda entry: (entry.entry_type, entry.key))
    new_snippets = generate_snippets(entries)
    merged = merge_snippets(snippets_path, new_snippets)
    _write_json_atomic(snippets_path, merged)
    return merged
