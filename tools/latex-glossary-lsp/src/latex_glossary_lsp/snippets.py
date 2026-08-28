from __future__ import annotations

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from latex_glossary_lsp.parser import GlossaryEntry, parse_acronyms_file, parse_symbols_file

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

def _acronym_prefix_candidates(
    entry: GlossaryEntry,
    plural: bool = False,
) -> list[str]:
    if plural:
        candidates = [entry.key]
        candidates.extend(_expand_dash_variants(entry.plural))
        candidates.extend(_expand_dash_variants(entry.longplural))
        return candidates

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

def _entry_prefix(entry: GlossaryEntry, plural: bool = False) -> str | list[str]:
    if entry.entry_type == "acronym":
        prefixes = _unique_prefixes(*_acronym_prefix_candidates(entry, plural))
    elif entry.entry_type == "symbol":
        prefixes = _unique_prefixes(*_symbol_prefix_candidates(entry))
    else:
        prefixes = _unique_prefixes(entry.key)

    if len(prefixes) == 1:
        return prefixes[0]
    return prefixes


def _snippet(
    entry: GlossaryEntry,
    command: str,
    prefix: str | list[str],
    short: str,
    description: str,
) -> dict[str, Any]:
    return {
        "prefix": prefix,
        "body": [f"\\{command}{{{entry.key}}}$0"],
        "description": f"{GLOSSARY_DESCRIPTION_PREFIX} {short} — {description}",
    }


def entry_to_snippets(entry: GlossaryEntry) -> dict[str, dict[str, Any]]:
    """Return one or more Zed snippet objects keyed by display name."""
    snippets = {
        f"gls · {entry.key}": _snippet(
            entry,
            "gls",
            _entry_prefix(entry),
            entry.short,
            entry.description,
        )
    }
    if entry.entry_type == "acronym" and entry.plural and entry.longplural:
        snippets[f"glspl · {entry.key}"] = _snippet(
            entry,
            "glspl",
            _entry_prefix(entry, plural=True),
            entry.plural,
            entry.longplural,
        )
    return snippets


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


def _workspace_registry_path(snippets_path: Path) -> Path:
    return snippets_path.with_name(
        f".{snippets_path.name}.latex-glossary-workspaces.json"
    )


def _read_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        loaded = json.load(handle)
    if not isinstance(loaded, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return loaded


@contextmanager
def _snippet_file_lock(path: Path) -> Iterator[None]:
    lock_path = path.with_name(f".{path.name}.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a", encoding="utf-8") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(lock, fcntl.LOCK_UN)


def _merge_workspace_snippets(
    existing_path: Path,
    registry: dict[str, dict[str, dict[str, Any]]],
    stale_names: set[str],
) -> dict[str, dict[str, Any]]:
    existing = _read_json_object(existing_path)
    managed_names = stale_names | {
        name
        for snippets in registry.values()
        for name in snippets
    }
    kept = {
        name: snippet
        for name, snippet in existing.items()
        if not (
            name in managed_names
            or str(snippet.get("description", "")).startswith(
                GLOSSARY_DESCRIPTION_PREFIX
            )
        )
    }
    generated = {
        name: snippet
        for workspace in sorted(registry)
        for name, snippet in registry[workspace].items()
    }
    return {**kept, **generated}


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
    registry_path = _workspace_registry_path(snippets_path)
    workspace_key = str(workspace_root.resolve())

    with _snippet_file_lock(snippets_path):
        raw_registry = _read_json_object(registry_path)
        registry = {
            workspace: snippets
            for workspace, snippets in raw_registry.items()
            if isinstance(snippets, dict)
        }
        stale_names = set(registry.get(workspace_key, {}))
        registry[workspace_key] = new_snippets
        merged = _merge_workspace_snippets(
            snippets_path,
            registry,
            stale_names,
        )
        _write_json_atomic(registry_path, registry)
        _write_json_atomic(snippets_path, merged)
    return merged
