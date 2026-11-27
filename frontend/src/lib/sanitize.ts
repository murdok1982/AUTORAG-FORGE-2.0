import { defaultSchema } from "rehype-sanitize";

/**
 * Esquema de saneado para Markdown renderizado desde documentos y respuestas.
 * Bloquea scripts, manejadores de eventos, estilos y URLs peligrosas; permite
 * las clases que genera KaTeX para fórmulas.
 */
export const markdownSchema = {
  ...defaultSchema,
  tagNames: [
    ...(defaultSchema.tagNames ?? []),
    "span",
    "div",
    "math",
    "semantics",
    "annotation",
    "mrow",
    "mi",
    "mo",
    "mn",
    "msup",
    "msub",
    "mfrac",
    "msqrt",
    "mtable",
    "mtr",
    "mtd",
  ],
  attributes: {
    ...defaultSchema.attributes,
    span: [...(defaultSchema.attributes?.span ?? []), ["className", /^katex/]],
    div: [...(defaultSchema.attributes?.div ?? []), ["className", /^katex/]],
    code: [...(defaultSchema.attributes?.code ?? []), ["className", /^language-/]],
    math: ["xmlns", "display"],
    annotation: ["encoding"],
    a: [...(defaultSchema.attributes?.a ?? []), "target", "rel"],
  },
};
