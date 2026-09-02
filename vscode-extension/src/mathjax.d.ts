declare module "mathjax" {
  interface MathJaxRuntime {
    init(config: { loader: { load: string[] } }): Promise<void>;
    tex2svgPromise(
      latex: string,
      options: { display: boolean },
    ): Promise<unknown>;
    startup: {
      adaptor: {
        serializeXML(node: unknown): string;
      };
    };
  }

  const MathJax: MathJaxRuntime;
  export default MathJax;
}
