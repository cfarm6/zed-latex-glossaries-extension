import MathJax from "mathjax";

let initialized: Promise<void> | undefined;

async function initialize(): Promise<void> {
  initialized ??= MathJax.init({
    loader: { load: ["input/tex", "output/svg"] },
  });
  await initialized;
}

export async function renderMathSvg(
  latex: string,
  color: string,
): Promise<string> {
  await initialize();
  const node = await MathJax.tex2svgPromise(latex, { display: false });
  const rendered = MathJax.startup.adaptor.serializeXML(node);
  const start = rendered.indexOf("<svg");
  const end = rendered.lastIndexOf("</svg>");
  if (start === -1 || end === -1) {
    throw new Error("MathJax did not return SVG output");
  }
  const svg = rendered.slice(start, end + "</svg>".length);
  const styled = svg.replace(
    /<svg([^>]*)style="([^"]*)"/,
    (_match, attributes, style) =>
      `<svg${attributes}style="color:${color};${style}"`,
  );
  return styled === svg
    ? svg.replace("<svg ", `<svg style="color:${color};" `)
    : styled;
}

