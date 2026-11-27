import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EmptyState, ErrorState, Skeleton } from "../States";

describe("UI states", () => {
  it("renders a contextual empty state with CTA", () => {
    render(<EmptyState title="Sin documentos" description="Importa el primero" action={<button>Importar</button>} />);
    expect(screen.getByText("Sin documentos")).toBeInTheDocument();
    expect(screen.getByText("Importa el primero")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Importar" })).toBeInTheDocument();
  });

  it("renders a recoverable error and calls retry", async () => {
    const retry = vi.fn();
    render(<ErrorState error={new Error("fallo de red")} onRetry={retry} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("fallo de red")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Reintentar/ }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("exposes skeleton as loading status", () => {
    render(<Skeleton className="h-4 w-10" />);
    expect(screen.getByLabelText("Cargando")).toBeInTheDocument();
  });
});
