import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import DashboardPage from "../DashboardPage";

const dashboard = {
  documents: {
    total: 0,
    ready: 0,
    pending: 0,
    errors: 0,
    by_status: {},
    by_format: {},
  },
  graph: {
    entities: 0,
    relations: 0,
    claims: 0,
    communities: 0,
    by_type: {},
    by_relation: {},
  },
  jobs: {
    total: 0,
    queued: 0,
    running: 0,
    errors: 0,
    by_status: {},
    stages: [],
    dead_letters: 0,
  },
  chunks: { total: 0, by_type: {} },
  queries: 0,
  conversations: 0,
  resources: {
    ram_total_mb: 16000,
    ram_available_mb: 9000,
    disk_free_gb: 400,
    disk_total_gb: 466,
    cpu_count: 8,
    load_1m: 0.4,
    vram_mb: null,
    vram_detectable: false,
    gpu_names: [],
    profile: "BALANCED",
  },
  engines: { qdrant: true, ollama: false, embeddings: "hash", worker: true },
  recent_documents: [],
  activity: [],
  outbox: { pending_total: 0 },
};

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        return new Response(JSON.stringify(dashboard), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );
  });

  it("consumes API metrics and shows the empty-library CTA", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("La biblioteca está vacía")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Documentos")).toBeInTheDocument();
    expect(screen.getByText("Chunks indexados")).toBeInTheDocument();
    expect(screen.getByText("Embeddings")).toBeInTheDocument();
  });
});
