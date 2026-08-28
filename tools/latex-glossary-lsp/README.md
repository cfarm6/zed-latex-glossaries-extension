# Glossary Snippet LSP

Python language server that parses LaTeX
[`glossaries`](https://ctan.org/pkg/glossaries) package files
(`src/acronyms.tex` and `src/symbols.tex`) and keeps the Zed
snippets file in sync. See the [root README](../../README.md) for
installation.

## Behaviour

On every save of a `.tex` file in the workspace, the server
regenerates `~/.config/zed/snippets/latex.json` with one `gls · ...`
snippet per `\newacronym{key}{...}{...}` and
`\newglossaryentry{key}{type=symbols,...}` entry. Acronym entries
that provide both `plural={...}` and `longplural={...}` options also
get a `glspl · ...` snippet. Snippets whose description starts with
`(glossary)` are owned by the server; manual snippets are preserved.

- For acronyms, the prefix lists the key, the short form, and the
  long form (e.g. `["pdms", "PDMS", "polydimethylsiloxane"]`),
  including spaced variants when the long form contains dashes.
- Plural acronym prefixes list the key, the `plural` option, and the
  `longplural` option. They expand to `\glspl{key}`.
- For symbols, the prefix is the tag, plus a spaced variant when
  the tag contains dashes (e.g. `["ipr-iao", "ipr iao"]`).

Generated snippets expand to `\gls{key}` or `\glspl{key}`.

If the saved file is `acronyms.tex`, the server sorts its
`\newacronym` entries by short form. If it is `symbols.tex`, the
server sorts its `\newglossaryentry` entries by tag. Sorting is
skipped while the file still contains any `__GLOSSARY_*_HERE__`
stub placeholder, so the cursor stays on the entry you're
completing.

After every change, the server re-lints all open `.tex` files:
any `\gls{key}` whose key isn't in the current `acronyms.tex` or
`symbols.tex` is reported as an `Error` diagnostic on the
`\command{key}` span.

On hover over `\gls{key}` (or `\Gls`, `\glspl`, `\acrfull`, …), the
server returns a Markdown pop-up: `**PDMS** — polydimethylsiloxane`,
followed by `acronym` — `pdms`.

Ctrl/Cmd-click (`textDocument/definition`) jumps to the matching
`\newacronym` / `\newglossaryentry`. If no definition exists, the
code-action menu offers two stubs: a `\newacronym` for
`acronyms.tex` or a `\newglossaryentry{ type=symbols, ... }` for
`symbols.tex`.

## Run the tests

```bash
cd tools/latex-glossary-lsp
PYTHONPATH=src python -m unittest discover -s tests
```

## Troubleshooting

If sort-on-save does not run, reload the language server and
check its log for `Sorting glossary source before save` or
`Formatting glossary source`.
