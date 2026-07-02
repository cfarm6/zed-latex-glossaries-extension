# Glossary Snippet LSP

Syncs Zed LaTeX snippets from `src/acronyms.tex` and `src/symbols.tex`.

## Usage

1. **Install the language server**:

   ```bash
   uv tool install 'git+https://github.com/cfarm6/dissertation.git#subdirectory=tools/glossary-snippet-lsp'
   ```

   Launch Zed from a shell that can run `glossary-snippet-lsp`.

2. **Local editable install**:

   ```bash
   python -m pip install -e tools/glossary-snippet-lsp
   ```

3. **Run tests**:

   ```bash
   cd tools/glossary-snippet-lsp
   PYTHONPATH=src python -m unittest discover -s tests
   ```

4. **Install the dev extension** in Zed:
   - Build: `cd zed-extension && cargo build --target wasm32-wasip1 --release`
   - In Zed: **Extensions → Install Dev Extension** → select `zed-extension/`
   - Reload the extension after rebuilding (disable/re-enable or restart Zed)

   The extension starts `glossary-snippet-lsp` from PATH.

5. **Configure paths if needed** — add `.zed/settings.json` with `acronymsFile`, `symbolsFile`, and optional `snippetsFile` under `glossary-snippet-lsp`.

6. **Save `src/acronyms.tex` or `src/symbols.tex`** — with `format_on_save` enabled in [`.zed/settings.json`](../../.zed/settings.json), Zed calls this server's formatter before save. The server also handles `willSaveWaitUntil` so sorting runs even if the workspace root path does not match exactly. Acronyms sort by short form; symbols sort by tag.

7. **Save any `.tex` file** — the LSP watches saves and updates `~/.config/zed/snippets/latex.json` automatically.

8. **Hover any `\gls{key}` (or `\Gls`, `\glspl`, `\acrfull`, …) in a `.tex` file** — the server returns a Markdown preview showing the short form (the rendered symbol or acronym) and its long description, e.g. `**PDMS** — polydimethylsiloxane` with the `acronym` kind and key below. The preview appears beside the cursor in Zed's hover pop-up.

9. **Ctrl+click (or Cmd+click) any `\gls{key}` in a `.tex` file** — the server jumps to the matching `\newacronym{…}{…}{…}` or `\newglossaryentry{…}{…}` definition in `src/acronyms.tex` or `src/symbols.tex`. If the key has no definition yet, Zed shows a code-action menu with two options: append a `\newacronym{key}{__GLOSSARY_SHORT_HERE__}{__GLOSSARY_LONG_HERE__}` stub to `src/acronyms.tex`, or append a `\newglossaryentry{key}{ type=symbols, sort={key}, name={__GLOSSARY_NAME_HERE__}, description={__GLOSSARY_DESCRIPTION_HERE__} }` stub to `src/symbols.tex`. Pick one, replace the `__GLOSSARY_*_HERE__` placeholders with the real short / long / name / description (and tweak `sort={…}` to whatever ASCII label the glossary should sort the symbol under), save — the file sorts only once every placeholder is filled in, so the cursor stays on the new entry while you complete it.

10. **Undefined `\gls{key}` references get a red underline** — every `\gls{key}` whose key isn't in `acronyms.tex` or `symbols.tex` is reported as an `Error` diagnostic on the whole `\command{key}` span (the same severity as the existing "spelled out" check). The hover preview and the Ctrl+click code-action menu both still work, so you can either jump straight to a stub or hover to see the message.

If sort-on-save does not run, reload the language server and check its log for `Sorting glossary source before save` or `Formatting glossary source`.

Generated snippets expand to `\gls{key}`. For acronyms, the prefix is a list of the key, short form, and full name (e.g. `["pdms", "PDMS", "polydimethylsiloxane"]`), including spaced variants when the full name contains dashes. For symbols, the prefix is the tag plus a spaced variant when the tag contains dashes (e.g. `["ipr-iao", "ipr iao"]`). Manual snippets in the same file are preserved (any snippet whose description does not start with `(glossary)`).
