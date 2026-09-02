import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { renderMathSvg } = require("../out/math_renderer.js");
const svg = await renderMathSvg(String.raw`\mathscr{C}_{12}`, "#ffffff");

if (!svg.startsWith("<svg") || !svg.includes("color:#ffffff")) {
  throw new Error("MathJax did not produce themed SVG output");
}
if (!Buffer.from(svg).toString("base64")) {
  throw new Error("MathJax SVG did not encode as a hover image");
}
