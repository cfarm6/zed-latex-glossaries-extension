# LaTeX Glossary Snippets

Language-server support for LaTeX [`glossaries`](https://ctan.org/pkg/glossaries) projects in Zed and VSCode.

- **Completions** — `\newacronym` and `\newglossaryentry` entries become `\gls{key}` LSP snippet completions. Acronyms with both `plural={...}` and `longplural={...}` also provide `\glspl{key}`.
- **Hover** — `\gls{key}` (and `\Gls`, `\glspl`, `\acrfull`, …) shows the short form and long description.
- **Go to definition** — Ctrl/Cmd-click jumps to the entry; missing keys offer a stub via code action.
- **Sort on save** — `acronyms.tex` sorts by short form and `symbols.tex` by tag; sorting pauses while a stub is unfilled.
- **Diagnostics** — undefined glossary references and spelled-out glossary terms are errors.

## Components

- [`tools/latex-glossary-lsp/`](tools/latex-glossary-lsp/) — shared Python language server.
- [`zed-extension/`](zed-extension/) — Zed WASM bridge.
- [`vscode-extension/`](vscode-extension/) — VSCode language client and local VSIX package.

## Install

Install the shared server once. It must be on `PATH` when the editor starts.

```bash
uv tool install 'git+https://github.com/cfarm6/zed-latex-glossaries-extension.git#subdirectory=tools/latex-glossary-lsp'
```

For local development:

```bash
uv tool install --editable tools/latex-glossary-lsp
```

### Zed

Build the extension (requires Rust and `wasm32-wasip1`):

```bash
cd zed-extension
rustup target add wasm32-wasip1
cargo build --target wasm32-wasip1 --release
```

In Zed, select **Extensions → Install Dev Extension**, choose `zed-extension/`, then reload the extension. Open a LaTeX project and trigger the `gls` completions with Ctrl/Cmd-Space.

### VSCode

Build a local VSIX (requires Node.js):

```bash
cd vscode-extension
npm install
npm run package
code --install-extension latex-glossary-lsp-0.1.0.vsix
```

Reload VSCode, open a `.tex` file, and trigger the `gls` completions with Ctrl/Cmd-Space. The VSIX can also be installed through **Extensions: Install from VSIX…**.

## Configure

Both clients default to `src/acronyms.tex` and `src/symbols.tex`.

Zed reads its LSP settings from `.zed/settings.json`:

```json
{
  "lsp": {
    "latex-glossary-lsp": {
      "settings": {
        "acronymsFile": "src/acronyms.tex",
        "symbolsFile": "src/symbols.tex"
      }
    }
  }
}
```

VSCode reads `.vscode/settings.json`:

```json
{
  "latex-glossary-lsp.acronymsFile": "src/acronyms.tex",
  "latex-glossary-lsp.symbolsFile": "src/symbols.tex"
}
```

## Develop

- LSP server tests: [`tools/latex-glossary-lsp/README.md`](tools/latex-glossary-lsp/README.md#run-the-tests).
- Rebuild the Zed extension: [`zed-extension/README.md`](zed-extension/README.md).
- Build the VSCode extension: `cd vscode-extension && npm run package`.
