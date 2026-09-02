import { execFileSync } from "node:child_process";

const npx = process.platform === "win32" ? "npx.cmd" : "npx";
const files = execFileSync(npx, ["--no-install", "vsce", "ls"], {
  encoding: "utf8",
}).split(/\r?\n/);

if (!files.includes("node_modules/vscode-languageclient/node.js")) {
  throw new Error("VSIX omits vscode-languageclient, so it cannot activate.");
}
