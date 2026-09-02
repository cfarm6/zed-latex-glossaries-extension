# Glossary LSP

Python language server for LaTeX [`glossaries`](https://ctan.org/pkg/glossaries) files. Zed and VSCode use the same LSP protocol features; the server does not write editor snippet files.

## Behaviour

- `\newacronym` and `\newglossaryentry` entries become LSP snippet completions that insert `\gls{key}`. Acronyms with both plural fields also insert `\glspl{key}`.
- Undefined references and spelled-out glossary terms are error diagnostics.
- Hover, definition navigation, and code actions expose glossary entries and create missing stubs.
- `acronyms.tex` sorts by short form and `symbols.tex` by tag on save; sorting pauses while a generated stub is unfilled.

## Run the tests

```bash
cd tools/latex-glossary-lsp
uv run --frozen python -m unittest discover -s tests
```

