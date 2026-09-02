# LaTeX Workshop equation-hover rendering

Research date: 2026-09-02. Upstream inspected at commit [`ef88a895`](https://github.com/James-Yu/LaTeX-Workshop/commit/ef88a895568630edc472ba563384ec7e24007d08) (LaTeX Workshop v10.18.1).

## Decision

**No — this extension cannot reuse LaTeX Workshop’s equation-hover renderer.**

LaTeX Workshop does not export a public extension API, and none of its registered commands accept arbitrary TeX and return rendered SVG/markdown. Math rendering is internal to LaTeX Workshop’s own `HoverProvider` and math-preview panel.

## Renderer pipeline (LaTeX Workshop)

End-to-end path for equation hovers:

```mermaid
flowchart TD
  A["registerHoverProvider(latexSymbolSelector, lw.preview.provider)"] --> B["HoverProvider.provideHover"]
  B --> C{"latex-workshop.hover.preview.enabled?"}
  C -->|yes| D["lw.parser.find.tex(document, position)"]
  D -->|math found| E["onMath(document, tex, macros)"]
  E --> F["renderCursor → mathjaxify → stripTeX"]
  F --> G["lw.preview.mathjax.typeset(tex, {scale, color})"]
  G --> H["workerpool → mathjax/mathjax.js worker"]
  H --> I["mathjax-full: TeX input → SVG output"]
  I --> J["svg2DataUrl → base64 data URI"]
  J --> K["vscode.Hover(MarkdownString with ![equation](data:...))"]
```

### 1. Provider registration

In [`src/main.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/main.ts), `registerProviders()` registers the hover provider:

```typescript
vscode.languages.registerHoverProvider(latexSymbolSelector, lw.preview.provider)
```

`latexSymbolSelector` covers `latex`, `latex-expl3`, `pweave`, `jlweave`, `rsweave`, and `context` documents ([`src/main.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/main.ts)).

### 2. Hover dispatch

[`src/preview/hover.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover.ts) exports `provider` (a `HoverProvider` instance). When `latex-workshop.hover.preview.enabled` is true, it calls `lw.parser.find.tex(document, position)` and, if math is found, delegates to `onMath`.

### 3. Math detection

`lw.parser.find.tex` is `findTeX` from [`src/parse/find.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/parse/find.ts). It locates:

- `\begin{...}...\end{...}` environments (align, equation, matrix, etc.)
- `\[...\]`, `\(...\)`, `$$...$$` display math
- inline `$...$` and `\(...\)`

Returns a `TeXMathEnv` `{ texString, range, envname }`.

### 4. Math → SVG → hover markdown

[`src/preview/hover/onmath.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/onmath.ts):

1. Optionally inserts a cursor marker via `renderCursor` (when cursor preview is enabled).
2. Normalizes TeX with `mathjaxify` and `stripTeX` ([`src/preview/hover/utils.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/utils.ts)).
3. Prepends document macro definitions from `lw.parser.find.macro`.
4. Calls `lw.preview.mathjax.typeset(typesetArg, { scale, color })`.
5. Wraps the SVG in a markdown image: `![equation](data:image/svg+xml;base64,...)` inside `addDummyCodeBlock(...)` for hover width.
6. Returns `new vscode.Hover(new vscode.MarkdownString(...), tex.range)`.

A parallel path exists for reference hovers with math (`ref2svg` / `tex2svg` in [`src/preview/hover/onref.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/onref.ts)); same `typeset` backend.

### 5. MathJax worker

[`src/preview/mathjax.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/mathjax.ts) exposes only `{ typeset }` on a `workerpool` proxy to [`src/preview/mathjax/mathjax.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/mathjax/mathjax.ts). The worker uses `mathjax-full` (`TeX` input, `SVG` output), injects theme color and scale into SVG `<style>`, and returns raw SVG XML. Timeout: 3 seconds.

Internal wiring groups helpers under `lw.preview` ([`src/preview/index.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/index.ts)):

```typescript
export const preview = {
  provider,
  mathjax: { ref2svg, tex2svg, typeset: mathjax.typeset },
  mathpreview,
  // ...
}
```

These symbols are module-internal; they are not returned from `activate()`.

## Public API and commands

### Extension exports (`activate` return value)

[`src/main.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/main.ts) `activate()` initializes subsystems and returns **nothing**. Per the VS Code extension API, cross-extension access requires `activate` to `return` a public surface and consumers to declare `extensionDependencies` ([VS Code API: `extensions`](https://code.visualstudio.com/api/references/vscode-api#extensions)).

Verified in [`package.json`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/package.json):

- `"extensionDependencies"`: absent
- No documented extension API contribution

Therefore `vscode.extensions.getExtension('James-Yu.latex-workshop')?.exports` is not a supported integration point.

### Commands related to math preview

| Command | Accepts TeX input? | Returns rendered content? |
| --- | --- | --- |
| `latex-workshop.openMathPreviewPanel` | No — reads active editor via `getTexMath` | No — posts SVG to webview |
| `latex-workshop.closeMathPreviewPanel` | No | No |
| `latex-workshop.toggleMathPreviewPanel` | No | No |

Implementations in [`src/core/commands.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/core/commands.ts) delegate to `lw.preview.mathpreview.toggle(...)`. The panel updater in [`src/preview/math-preview-panel.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/math-preview-panel.ts) parses math from the **active LaTeX editor** and calls internal `tex2svg`; it does not accept arbitrary TeX from callers.

No other contributed command in `package.json` exposes `typeset`, `tex2svg`, or hover rendering.

### Configuration (read-only for third parties)

Hover/math settings exist under `latex-workshop.hover.preview.*` and `latex-workshop.mathpreviewpanel.*` in [`package.json`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/package.json). These tune LaTeX Workshop’s own providers; they do not expose a callable renderer.

## VS Code API surface relevant to glossary hovers

### Native hover provider

[`languages.registerHoverProvider`](https://code.visualstudio.com/api/references/vscode-api#languages.registerHoverProvider) — LaTeX Workshop uses this. Multiple providers run in parallel; results merge.

[`Hover`](https://code.visualstudio.com/api/references/vscode-api#Hover) content may be `MarkdownString`, `MarkupContent`, or arrays thereof. LaTeX Workshop uses `MarkdownString` with embedded `data:image/svg+xml;base64,...` images (see [`onmath.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/onmath.ts), [`utils.ts` `svg2DataUrl`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/utils.ts)).

### LSP hover (this repo’s path)

This project’s glossary server returns LSP `textDocument/hover` with [`MarkupContent`](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/#markupContent) (`kind: markdown`). Current builder in `tools/latex-glossary-lsp/src/latex_glossary_lsp/server.py` emits plain markdown (`**label** — description`); no images.

The VS Code client (`vscode-extension/src/extension.ts`) is a thin `LanguageClient` with no hover middleware.

LSP markdown follows GitHub Flavored Markdown; image syntax is valid in principle, but **this repo does not currently render math in LSP hovers**, and LaTeX Workshop cannot be called to do so.

## Minimal independent alternative

Smallest viable path to rendered math in glossary hovers **without** LaTeX Workshop:

1. **Keep the Python LSP responsible for glossary text** (entry label, description, key) — unchanged protocol.
2. **Add a small MathJax renderer in the VS Code extension** (mirror LaTeX Workshop’s pattern, not its code):
   - Dependency: `mathjax-full` + `workerpool` (same stack as LaTeX Workshop).
   - Port the minimal subset: `typeset(tex, {scale, color})` worker ([`mathjax/mathjax.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/mathjax/mathjax.ts)), `svg2DataUrl` ([`hover/utils.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/utils.ts)), and a thin `mathjaxify` for inline/display delimiters.
   - Use `LanguageClient` **middleware** `provideHover`: call the LSP hover, detect `$...$` / `\(...\)` fragments in the markdown, typeset them, inject `![...](data:image/svg+xml;base64,...)` into the returned `Hover`.
3. **Theme color**: match LaTeX Workshop — `#000000` for light theme, `#ffffff` for dark ([`getColor` in `hover/utils.ts`](https://github.com/James-Yu/LaTeX-Workshop/blob/ef88a895568630edc472ba563384ec7e24007d08/src/preview/hover/utils.ts)).

**Even smaller (no rendered math):** keep plain markdown from the LSP; users with LaTeX Workshop still get equation previews only when hovering **document math**, not glossary descriptions.

**Not recommended:** hard dependency on LaTeX Workshop via undeclared internals or `executeCommand` — no command accepts TeX and returns SVG; would break across releases.

## Historical note

Early hover-preview discussion ([PR #867](https://github.com/James-Yu/LaTeX-Workshop/pull/867)) considered `mathjax-node` SVG without webviews; LaTeX Workshop ultimately ships in-process `mathjax-full` SVG embedded in markdown hovers, with theme color chosen from `ColorThemeKind` rather than from the PDF viewer.
