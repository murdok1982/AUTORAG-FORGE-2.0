import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Markdown } from "../../components/Markdown";

describe("Markdown sanitization", () => {
  it("does not render script tags or event handlers", () => {
    const { container } = render(
      <Markdown
        content={
          '<script>window.__xss = 1</script>\n\n<img src=x onerror="window.__xss=2">\n\nTexto seguro'
        }
      />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.innerHTML).not.toContain("onerror");
    expect(screen.getByText(/Texto seguro/)).toBeInTheDocument();
  });

  it("neutralizes javascript links", () => {
    render(<Markdown content={"[peligroso](javascript:alert(1))"} />);
    const link = screen.getByText("peligroso").closest("a");
    expect(link?.getAttribute("href") ?? "").not.toContain("javascript:");
  });

  it("renders GFM tables and markdown structure", () => {
    const { container } = render(
      <Markdown content={"| a | b |\n| --- | --- |\n| 1 | 2 |\n\n**negrita**"} />,
    );
    expect(container.querySelector("table")).not.toBeNull();
    expect(screen.getByText("negrita").tagName).toBe("STRONG");
  });

  it("keeps citation markers as plain text", () => {
    render(<Markdown content={"Evidencia verificada [CIT-001]."} />);
    expect(screen.getByText(/CIT-001/)).toBeInTheDocument();
  });
});
