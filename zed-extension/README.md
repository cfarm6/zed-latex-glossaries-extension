# Dissertation Glossary Snippets

Syncs LaTeX glossaries package entries into Zed snippets through `glossary-snippet-lsp`.

## Requirements

Install the language server so Zed can find `glossary-snippet-lsp` on PATH:

```bash
uv tool install 'git+https://github.com/cfarm6/dissertation.git#subdirectory=tools/glossary-snippet-lsp'
```

Launch Zed from a shell that can run `glossary-snippet-lsp`.

## Configuration

The language server reads these optional `glossary-snippet-lsp` settings:

```json
{
  "glossary-snippet-lsp": {
    "acronymsFile": "src/acronyms.tex",
    "symbolsFile": "src/symbols.tex",
    "snippetsFile": "~/.config/zed/snippets/latex.json"
  }
}
```

## Local check

```bash
cd zed-extension
cargo build --target wasm32-wasip1 --release
```

Then in Zed, use **Extensions → Install Dev Extension**, select `zed-extension/`, open a LaTeX project with `src/acronyms.tex`, save a `.tex` file, and confirm `~/.config/zed/snippets/latex.json` contains generated `gls · ...` snippets.
