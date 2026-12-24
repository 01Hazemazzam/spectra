import { describe, expect, it } from "vitest";
import { WORKSPACES } from "../registry";
import { DOCUMENTS } from "./documents";

describe("documentation", () => {
  it("renders every document, formulas included", () => {
    for (const d of DOCUMENTS) {
      expect(d.headings.filter((h) => h.depth === 1)).toHaveLength(1);
      expect(new Set(d.headings.map((h) => h.id)).size).toBe(d.headings.length);
      expect(d.html.replace(/<annotation[\s\S]*?<\/annotation>/g, "")).not.toMatch(/\$|\\[a-z]+/);
    }
    expect(DOCUMENTS.find((d) => d.id === "theory")!.html).toContain('<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">');
  });
  it("explains every laboratory in the guide", () => {
    const names = DOCUMENTS[0]!.headings.map((h) => h.text);
    for (const w of WORKSPACES.filter((w) => !["overview", "documentation", "settings"].includes(w.id))) expect(names).toContain(w.name);
  });
});
