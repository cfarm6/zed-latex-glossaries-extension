import * as vscode from "vscode";
import {
  LanguageClient,
  LanguageClientOptions,
  ServerOptions,
} from "vscode-languageclient/node";
import { renderMathSvg } from "./math_renderer";

const MATH_SYMBOL_HOVER = "latex-glossary-lsp/mathSymbolHover";

interface MathSymbolHover {
  description: string;
  key: string;
  latex: string;
  range: {
    end: { character: number; line: number };
    start: { character: number; line: number };
  };
}


async function renderedMathHover(
  document: vscode.TextDocument,
  position: vscode.Position,
): Promise<vscode.Hover | undefined> {
  const entry = await client?.sendRequest<MathSymbolHover | null>(
    MATH_SYMBOL_HOVER,
    {
      position,
      textDocument: { uri: document.uri.toString() },
    },
  );
  if (!entry) {
    return undefined;
  }

  const theme = vscode.window.activeColorTheme.kind;
  const color = theme === vscode.ColorThemeKind.Light ||
    theme === vscode.ColorThemeKind.HighContrastLight
    ? "#000000"
    : "#ffffff";
  const svg = await renderMathSvg(entry.latex, color);
  const contents = new vscode.MarkdownString(
    `![symbol](data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")})`,
  );
  contents.appendMarkdown("\n\n");
  contents.appendText(entry.description || entry.key);
  contents.appendMarkdown("\n\n`symbol` — `");
  contents.appendText(entry.key);
  contents.appendMarkdown("`");

  return new vscode.Hover(
    contents,
    new vscode.Range(
      entry.range.start.line,
      entry.range.start.character,
      entry.range.end.line,
      entry.range.end.character,
    ),
  );
}


let client: LanguageClient | undefined;
export function activate(context: vscode.ExtensionContext): void {
  const settings = vscode.workspace.getConfiguration("latex-glossary-lsp");
  const serverOptions: ServerOptions = { command: "latex-glossary-lsp" };
  const clientOptions: LanguageClientOptions = {
    documentSelector: [{ language: "latex", scheme: "file" }],
    initializationOptions: {
      acronymsFile: settings.get<string>("acronymsFile", "src/acronyms.tex"),
      symbolsFile: settings.get<string>("symbolsFile", "src/symbols.tex"),
    },
    synchronize: { configurationSection: "latex-glossary-lsp" },
    middleware: {
      provideHover: async (document, position, token, next) => {
        try {
          return await renderedMathHover(document, position) ?? next(
            document,
            position,
            token,
          );
        } catch {
          return next(document, position, token);
        }
      },
    },
  };
  client = new LanguageClient(
    "latex-glossary-lsp",
    "LaTeX Glossary LSP",
    serverOptions,
    clientOptions,
  );
  void client.start();
  context.subscriptions.push({ dispose: () => void client?.stop() });
}

export function deactivate(): Thenable<void> | undefined {
  return client?.stop();
}

