# LaTeX Glossary Snippets

A Zed editor extension paired with a Python language server that
turns LaTeX [`glossaries`](https://ctan.org/pkg/glossaries) package
entries into Zed snippets and keeps the source files sorted on
save.

- **Snippets** — `\newacronym{key}{...}{...}` in
  `src/acronyms.tex` and `\newglossaryentry{key}{type=symbols,...}`
  in `src/symbols.tex` become `gls · ...` snippets in
  `~/.config/zed/snippets/latex.json`. Acronyms with both `plural={...}`
  and `longplural={...}` options also get `glspl · ...` snippets.
- **Hover** — `\gls{key}` (and `\Gls`, `\glspl`, `\acrfull`, …)
  shows the short form and long description.
- **Go to definition** — Ctrl/Cmd-click jumps to the
  `\newacronym` / `\newglossaryentry`; missing keys offer a stub
  via code action.
- **Sort on save** — `acronyms.tex` sorts by short form,
  `symbols.tex` by tag (skipped while stub placeholders are
  unfilled).
- **Diagnostics** — undefined `\gls{key}` references are `Error`s.

The repo has two parts:

- [`zed-extension/`](zed-extension/) — Rust extension that bridges
  Zed and the language server (compiled to WASM).
- [`tools/latex-glossary-lsp/`](tools/latex-glossary-lsp/) —
  Python LSP server that parses glossary files, generates
  snippets, and answers hover / definition / code-action requests.

## Install

The extension shells out to a `latex-glossary-lsp` binary on
`PATH`, so install the server first.

### 1. Install the language server

Requires Python ≥ 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv tool install 'git+https://github.com/cfarm6/zed-latex-glossaries-extension.git#subdirectory=tools/latex-glossary-lsp'
```

Launch Zed from a shell where `latex-glossary-lsp` resolves
(usually `~/.local/bin/` after `uv tool install`).

For an editable install while developing the server locally:

```bash
git clone https://github.com/cfarm6/zed-latex-glossaries-extension.git
cd zed-latex-glossaries-extension
python -m pip install -e tools/latex-glossary-lsp
```

### 2. Build and install the Zed extension

Requires Rust and the `wasm32-wasip1` target
(`rustup target add wasm32-wasip1`).

```bash
cd zed-extension
cargo build --target wasm32-wasip1 --release
```

In Zed: **Extensions → Install Dev Extension** → pick
`zed-extension/`. Reload the extension (toggle off/on or restart
Zed) after each rebuild.

To verify: open a LaTeX project with `src/acronyms.tex`, save a
`.tex` file, and confirm `~/.config/zed/snippets/latex.json`
contains `gls · ...` snippets.

## Configure

Create `.zed/settings.json` in your LaTeX project if the defaults
(`src/acronyms.tex`, `src/symbols.tex`,
`~/.config/zed/snippets/latex.json`) don't match your layout:

```json
{
  "lsp": {
    "latex-glossary-lsp": {
      "settings": {
        "acronymsFile": "src/acronyms.tex",
        "symbolsFile": "src/symbols.tex",
        "snippetsFile": "~/.config/zed/snippets/latex.json"
      }
    }
  }
}
```

The keys map directly to the language server's config block. The
server only touches snippets whose description starts with
`(glossary)`, so manual entries in the snippets file are
preserved.

## Develop

- LSP server tests:
  [`tools/latex-glossary-lsp/README.md`](tools/latex-glossary-lsp/README.md#run-the-tests).
- Rebuilding the extension: see
  [`zed-extension/README.md`](zed-extension/README.md).
