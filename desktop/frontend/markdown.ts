import katex from "katex";
import { Marked, type Tokens } from "marked";
import type { Plugin } from "vite";

export type Heading = { id: string; text: string; depth: number };

const slug = (text: string) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");

/** Markdown with $formulas$ to HTML and MathML. A formula that cannot be read stops the build. */
export function render(source: string): { html: string; headings: Heading[] } {
  const headings: Heading[] = [];
  const math = (text: string, displayMode: boolean) => katex.renderToString(text, { displayMode, output: "mathml", throwOnError: true });
  const marked = new Marked({
    extensions: [
      {
        name: "formula", level: "block",
        start: (src) => src.match(/^\$\$/m)?.index,
        tokenizer: (src) => {
          const found = /^\$\$\s*([\s\S]+?)\s*\$\$(?:\n|$)/.exec(src);
          return found ? { type: "formula", raw: found[0], text: found[1] } : undefined;
        },
        renderer: (token) => `<div class="formula">${math(token.text as string, true)}</div>\n`,
      },
      {
        name: "symbol", level: "inline",
        start: (src) => src.match(/\$/)?.index,
        tokenizer: (src) => {
          const found = /^\$([^$\n]+)\$/.exec(src);
          return found ? { type: "symbol", raw: found[0], text: found[1] } : undefined;
        },
        renderer: (token) => math(token.text as string, false),
      },
    ],
    renderer: {
      heading({ tokens, text, depth }: Tokens.Heading) {
        const plain = text.replace(/[`*_]/g, "");
        let id = slug(plain);
        for (let n = 2; headings.some((h) => h.id === id); n++) id = `${slug(plain)}-${n}`;
        headings.push({ id, text: plain, depth });
        return `<h${depth} id="${id}">${this.parser.parseInline(tokens)}</h${depth}>\n`;
      },
    },
  });
  return { html: marked.parse(source, { async: false }), headings };
}

/** `import { html, headings } from "guide.md"`. The conversion happens at build time. */
export const markdown = (): Plugin => ({
  name: "spectra-markdown",
  enforce: "pre",
  transform(code, id) {
    if (!id.endsWith(".md")) return null;
    const { html, headings } = render(code);
    return { code: `export const html = ${JSON.stringify(html)};\nexport const headings = ${JSON.stringify(headings)};`, map: null };
  },
});
