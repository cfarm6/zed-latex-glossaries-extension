# VSCode user-snippet integration

## Verified facts

- A language-specific user snippet is JSON named for the language identifier; VSCode illustrates JavaScript as `Code/User/snippets/javascript.json`. VSCode creates and refreshes these files through **Snippets: Configure Snippets**. [VSCode: Snippets](https://code.visualstudio.com/docs/editing/userdefinedsnippets)
- VSCode's documented extension snippet mechanism is a static `contributes.snippets` entry that names a JSON file packaged with the extension. It does not expose an API for replacing that contribution with content generated after activation. [VSCode: Snippet Guide](https://code.visualstudio.com/api/language-extensions/snippet-guide)
- User-data locations are not invariant: VSCode supports `--user-data-dir`, and Portable Mode overrides it. Hard-coding the usual Linux/macOS/Windows paths would therefore miss supported installations. [VSCode: Command-line interface](https://code.visualstudio.com/docs/configure/command-line#_advanced-cli-options)

## Consequence

The public extension API does not provide a portable user-snippet directory or a supported dynamic-snippet-file registration point. The previously proposed client-side default of resolving and writing `latex.json` is not portable across all supported desktop VSCode configurations.

## Decision

The Wayfinder map selected standard LSP snippet completions for both editors. The decision and migration scope live in [Decide: VSCode generated-snippet delivery](https://github.com/cfarm6/zed-latex-glossaries-extension/issues/5); this note preserves only the supporting facts.
