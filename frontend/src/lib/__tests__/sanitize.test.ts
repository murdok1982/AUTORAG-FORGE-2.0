import { describe, expect, it } from "vitest";
import { sanitize } from "hast-util-sanitize";
import type { Element, Root } from "hast";

import { markdownSchema } from "../sanitize";

type Schema = NonNullable<Parameters<typeof sanitize>[1]>;

const schema = markdownSchema as Schema;

function root(children: Root["children"]): Root {
  return { type: "root", children };
}

function element(
  tagName: string,
  properties: Element["properties"],
  text = "x",
): Element {
  return {
    type: "element",
    tagName,
    properties,
    children: [{ type: "text", value: text }],
  };
}

describe("markdownSchema", () => {
  it("elimina scripts y manejadores de eventos", () => {
    const tree = root([
      element("script", {}, "alert(1)"),
      element("div", { onclick: "alert(1)" }, "texto"),
    ]);
    const output = JSON.stringify(sanitize(tree, schema));
    expect(output).not.toContain("script");
    expect(output).not.toContain("onclick");
  });

  it("elimina URLs javascript: y estilos inline", () => {
    const tree = root([
      element("a", { href: "javascript:alert(1)" }, "enlace"),
      element("span", { style: "color:red" }, "texto"),
    ]);
    const output = JSON.stringify(sanitize(tree, schema));
    expect(output).not.toContain("javascript:");
    expect(output).not.toContain("style");
  });

  it("conserva clases KaTeX y enlaces http(s)", () => {
    const tree = root([
      element("span", { className: ["katex-display"] }, "fórmula"),
      element("a", { href: "https://example.org/doc" }, "fuente"),
    ]);
    const output = JSON.stringify(sanitize(tree, schema));
    expect(output).toContain("katex-display");
    expect(output).toContain("https://example.org/doc");
  });

  it("conserva bloques de código con lenguaje", () => {
    const tree = root([
      element("code", { className: ["language-python"] }, "print(1)"),
    ]);
    const output = JSON.stringify(sanitize(tree, schema));
    expect(output).toContain("language-python");
  });
});
