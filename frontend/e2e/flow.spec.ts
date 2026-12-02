import { test, expect } from "@playwright/test";

const MARKER = `E2E-${Date.now()}`;
const DOCUMENT = `# GraphRAG y conocimiento ${MARKER}

GraphRAG influye en Knowledge Graph y mejora la precisión del sistema.
GraphRAG conecta entidades de distintos documentos y conserva la evidencia.
Knowledge Graph organiza conceptos y relaciones verificables.
La recuperación híbrida combina BM25 y vectores para responder consultas.
`;

test("flujo completo: dashboard, ingesta, biblioteca, chat, grafo e índice", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByText("La biblioteca está vacía")).toBeVisible();

  await page.goto("/ingestion");
  await expect(page.getByRole("heading", { name: "Centro de ingesta" })).toBeVisible();
  const input = page.locator('input[type="file"]');
  await input.setInputFiles({
    name: `grafo-${MARKER}.md`,
    mimeType: "text/markdown",
    buffer: Buffer.from(DOCUMENT, "utf-8"),
  });
  await expect(page.getByText(`grafo-${MARKER}.md`).first()).toBeVisible();

  await expect
    .poll(
      async () => {
        const response = await page.request.get("/api/v1/documents?page_size=50");
        const body = (await response.json()) as {
          items: Array<{ title: string }>;
        };
        return body.items.filter((item) => item.title.includes(MARKER)).length;
      },
      { timeout: 90_000, intervals: [1000, 2000, 3000] },
    )
    .toBeGreaterThan(0);

  await page.goto("/library");
  await expect(page.getByText(`GraphRAG y conocimiento ${MARKER}`).first()).toBeVisible();
  await page.getByText(`GraphRAG y conocimiento ${MARKER}`).first().click();
  await expect(page.getByRole("heading", { name: `GraphRAG y conocimiento ${MARKER}` })).toBeVisible();
  await page.getByRole("button", { name: "Visor" }).click();
  await expect(page.getByText("recuperación híbrida", { exact: false }).first()).toBeVisible();

  await page.goto("/chat");
  await expect(page.getByRole("heading", { name: "Knowledge Chat" })).toBeVisible();
  await page.getByLabel("Pregunta").fill("¿Qué relación tiene GraphRAG con Knowledge Graph?");
  await page.getByRole("button", { name: "Enviar" }).click();
  await expect(page.getByTestId("citations-verified")).toContainText("citas verificadas", {
    timeout: 60_000,
  });
  await expect(page.getByText("CIT-").first()).toBeVisible();

  await page.goto("/graph");
  await expect(page.getByRole("heading", { name: "Knowledge Graph" })).toBeVisible();
  const canvas = page.getByTestId("graph-canvas");
  await expect(canvas).toBeVisible();
  await expect
    .poll(async () => Number(await canvas.getAttribute("data-nodes")), { timeout: 30_000 })
    .toBeGreaterThan(0);
  await canvas.locator("canvas").first().click({ position: { x: 200, y: 160 } });

  await page.goto("/master-index");
  await expect(page.getByRole("heading", { name: "Taxonomía global" })).toBeVisible();
  await expect(page.getByText("Temas", { exact: true })).toBeVisible();

  await page.goto("/system");
  await expect(page.getByRole("heading", { name: "System Control" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Motores" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Backups" })).toBeVisible();
});
