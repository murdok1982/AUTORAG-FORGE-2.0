import { useEffect, useRef } from "react";
import cytoscape, { type Core, type ElementDefinition, type StylesheetCSS } from "cytoscape";
import type { GraphEdge, GraphNode } from "../../api/types";

const TYPE_COLORS: Record<string, string> = {
  person: "#6aa9ff",
  organization: "#e6b455",
  concept: "#3ddc97",
  theory: "#b58cff",
  method: "#ff9f6b",
  event: "#ff6b6b",
  work: "#7fe1e6",
};

const styles: StylesheetCSS[] = [
  {
    selector: "node",
    css: {
      "background-color": "#3ddc97",
      label: "data(label)",
      color: "#dbe9e1",
      "font-size": "8px",
      "font-family": "Inter, system-ui, sans-serif",
      "text-outline-color": "#0b0f0e",
      "text-outline-width": 2,
      "text-valign": "bottom",
      "text-margin-y": 4,
      width: "mapData(mentions, 1, 10, 14, 38)",
      height: "mapData(mentions, 1, 10, 14, 38)",
      "border-width": 1,
      "border-color": "#0b0f0e",
      "overlay-opacity": 0,
    },
  },
  ...Object.entries(TYPE_COLORS).map(([type, color]) => ({
    selector: `node[type = "${type}"]`,
    css: { "background-color": color },
  })),
  {
    selector: "node:selected",
    css: {
      "border-width": 3,
      "border-color": "#e6f0ea",
      "overlay-color": "#3ddc97",
      "overlay-opacity": 0.15,
      "overlay-padding": 8,
    },
  },
  {
    selector: "edge",
    css: {
      width: 1.1,
      "line-color": "#35463f",
      "target-arrow-color": "#4b6157",
      "target-arrow-shape": "triangle",
      "curve-style": "bezier",
      "arrow-scale": 0.8,
      opacity: 0.9,
    },
  },
  {
    selector: 'edge[type = "contradiction"]',
    css: { "line-color": "#ff6b6b", "target-arrow-color": "#ff6b6b" },
  },
  {
    selector: 'edge[type = "cause"], edge[type = "dependency"]',
    css: { "line-color": "#3ddc97", "target-arrow-color": "#3ddc97" },
  },
  {
    selector: 'edge[type = "influence"]',
    css: { "line-color": "#e6b455", "target-arrow-color": "#e6b455" },
  },
  {
    selector: "edge:selected",
    css: { width: 2.4, "line-color": "#e6f0ea", "target-arrow-color": "#e6f0ea" },
  },
];

interface GraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (nodeId: string | null) => void;
}

export function GraphCanvas({ nodes, edges, selectedId, onSelect }: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      style: styles,
      elements: [],
      layout: { name: "grid" },
      wheelSensitivity: 0.2,
      minZoom: 0.15,
      maxZoom: 4,
    });
    cyRef.current = cy;
    cy.on("tap", "node", (event) => onSelect(event.target.id()));
    cy.on("tap", (event) => {
      if (event.target === cy) onSelect(null);
    });
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [onSelect]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const elements: ElementDefinition[] = [
      ...nodes.map((node) => ({
        data: {
          id: node.id,
          label: node.label,
          type: node.type,
          mentions: node.mentions,
          community: node.community,
        },
      })),
      ...edges.map((edge) => ({
        data: {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          type: edge.type,
          confidence: edge.confidence,
        },
      })),
    ];
    cy.elements().remove();
    cy.add(elements);
    if (nodes.length > 0) {
      cy.layout({
        name: nodes.length > 140 ? "cose" : "cose",
        animate: false,
        randomize: true,
        nodeRepulsion: () => 9000,
        idealEdgeLength: () => 90,
        gravity: 0.35,
        padding: 30,
        fit: true,
      }).run();
    }
    cy.resize();
  }, [nodes, edges]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.$("node:selected").unselect();
    if (selectedId) {
      const node = cy.getElementById(selectedId);
      if (node.nonempty()) {
        node.select();
        cy.animate({ center: { eles: node }, zoom: Math.max(cy.zoom(), 1.1) }, { duration: 250 });
      }
    }
  }, [selectedId]);

  return (
    <div
      ref={containerRef}
      data-testid="graph-canvas"
      data-nodes={nodes.length}
      data-edges={edges.length}
      className="h-[58vh] min-h-[420px] w-full rounded-xl border border-line bg-[var(--bg-deep)]"
      aria-label={`Grafo de conocimiento con ${nodes.length} nodos y ${edges.length} aristas`}
    />
  );
}
