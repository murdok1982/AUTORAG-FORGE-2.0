import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Compass,
  Filter,
  GitBranch,
  Layers,
  Maximize2,
  Network,
  RefreshCw,
  Route,
  Search,
  Tags,
  UploadCloud,
} from "lucide-react";
import { api } from "../../api/client";
import type {
  EntityRecord,
  GraphEdge,
  GraphNode,
  TemporalHistoryItem,
} from "../../api/types";
import { useEntity, useGraph } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input, Select } from "../../components/ui/Fields";
import { Panel } from "../../components/ui/Panel";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/States";
import { truncate } from "../../lib/format";
import { formatValidity } from "../../lib/temporal";
import { GraphCanvas } from "./GraphCanvas";

const TYPE_LABELS: Record<string, string> = {
  person: "Persona",
  organization: "Organización",
  concept: "Concepto",
  theory: "Teoría",
  method: "Método",
  event: "Evento",
  work: "Obra",
};

const RELATION_LABELS: Record<string, string> = {
  cause: "Causa",
  influence: "Influencia",
  dependency: "Dependencia",
  contradiction: "Contradicción",
  association: "Asociación",
  hierarchy: "Jerarquía",
  comparison: "Comparación",
};

function EntityInspector({ entityId }: { entityId: string }) {
  const { data, isLoading, isError, error, refetch } = useEntity(entityId);
  const history = useQuery({
    queryKey: ["entity-history", entityId],
    queryFn: () =>
      api.get<{ items: TemporalHistoryItem[]; counts: Record<string, number> }>(
        `/entities/${entityId}/history`,
      ),
  });

  if (isLoading) {
    return (
      <div className="space-y-3 p-1">
        {Array.from({ length: 5 }).map((_, index) => (
          <Skeleton key={index} className="h-12 w-full" />
        ))}
      </div>
    );
  }
  if (isError || !data) {
    return <ErrorState error={error} onRetry={() => void refetch()} compact />;
  }
  const entity: EntityRecord = data;
  return (
    <div className="space-y-4">
      <div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="accent">{TYPE_LABELS[entity.type] ?? entity.type}</Badge>
          <Badge tone="neutral">{entity.mention_count} menciones</Badge>
          <Badge tone="info">conf. {(entity.confidence * 100).toFixed(0)}%</Badge>
        </div>
        <h2 className="mt-2 font-display text-lg font-semibold leading-tight text-ink">
          {entity.name}
        </h2>
        {entity.aliases && entity.aliases.length > 1 && (
          <p className="mt-1 text-[10.5px] text-muted">
            Alias: {entity.aliases.filter((alias) => alias !== entity.name).join(" · ")}
          </p>
        )}
        {entity.description && (
          <p className="mt-2 text-[11.5px] leading-relaxed text-muted">{entity.description}</p>
        )}
      </div>

      {entity.communities && entity.communities.length > 0 && (
        <div>
          <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">Comunidades</p>
          <div className="flex flex-wrap gap-1">
            {entity.communities.map((community) => (
              <Badge key={community.id} tone="neutral">
                {community.label} · {community.size}
              </Badge>
            ))}
          </div>
        </div>
      )}

      <div>
        <p className="mb-1.5 flex items-center gap-1 text-[9.5px] uppercase tracking-[0.14em] text-muted">
          <GitBranch size={10} /> Relaciones ({entity.relations?.length ?? 0})
        </p>
        <div className="space-y-1.5">
          {(entity.relations ?? []).slice(0, 8).map((relation) => {
            const outgoing = relation.source_entity_id === entity.id;
            return (
              <div key={relation.id} className="panel-soft p-2.5">
                <div className="flex items-center gap-1.5 text-[10.5px]">
                  <Badge tone="accent">{RELATION_LABELS[relation.relation_type] ?? relation.relation_type}</Badge>
                  <span className="truncate text-ink">
                    {outgoing ? relation.target_name : relation.source_name}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed text-muted">
                  {truncate(relation.excerpt, 150)}
                </p>
                {relation.valid_from && (
                  <p className="mt-1 font-mono text-[9px] text-[var(--text-dim)]">
                    vigente {formatValidity(relation.valid_from, relation.valid_to)}
                  </p>
                )}
              </div>
            );
          })}
          {(entity.relations ?? []).length === 0 && (
            <p className="text-[10.5px] text-muted">Sin relaciones tipadas.</p>
          )}
        </div>
      </div>

      <div>
        <p className="mb-1.5 flex items-center gap-1 text-[9.5px] uppercase tracking-[0.14em] text-muted">
          <Tags size={10} /> Menciones ({entity.mentions?.length ?? 0})
        </p>
        <div className="space-y-1.5">
          {(entity.mentions ?? []).slice(0, 5).map((mention) => (
            <div key={mention.id} className="rounded-md border border-line bg-white/[0.015] p-2">
              <p className="truncate text-[10px] font-medium text-ink">
                {mention.doc_title ?? mention.doc_id}
              </p>
              <p className="text-[9px] text-muted">
                p. {mention.page ?? "n/d"} · {mention.extractor_model}
              </p>
              <p className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-muted">
                {truncate(mention.excerpt, 130)}
              </p>
            </div>
          ))}
        </div>
      </div>

      {history.data && history.data.items.length > 0 && (
        <div>
          <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">
            Historial temporal
          </p>
          <div className="space-y-1">
            {history.data.items.slice(0, 6).map((item) => (
              <div key={`${item.kind}-${item.id}`} className="rounded-md border border-line p-2">
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={item.kind === "claim" ? "info" : "accent"}>
                    {item.kind === "claim" ? "afirmación" : "relación"}
                  </Badge>
                  <span className="font-mono text-[9px] text-[var(--text-dim)]">
                    {formatValidity(item.valid_from, item.valid_to, item.observed_at)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed text-muted">
                  {truncate(item.text, 140)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div>
        <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">Documentos</p>
        <div className="space-y-1">
          {(entity.documents ?? []).slice(0, 6).map((document) => (
            <Link
              key={document.id}
              to={`/library/${document.id}`}
              className="block truncate rounded-md border border-line px-2 py-1.5 text-[10.5px] text-muted hover:border-[var(--border-strong)] hover:text-ink"
            >
              {document.title}
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function GraphPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get("entity"));
  const [weighted, setWeighted] = useState<string>("");
  const [entityType, setEntityType] = useState("");
  const [relationType, setRelationType] = useState("");
  const [community, setCommunity] = useState("");
  const [search, setSearch] = useState("");
  const [asOf, setAsOf] = useState("");
  const [depth, setDepth] = useState(1);
  const [pathTarget, setPathTarget] = useState("");
  const graph = useGraph({
    entity_type: entityType,
    relation_type: relationType,
    community,
    q: weighted || undefined,
    as_of: asOf || undefined,
    limit: 400,
  });

  useEffect(() => {
    const timer = window.setTimeout(() => setWeighted(search.trim()), 350);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    if (!selectedId) return;
    setSearchParams((current) => {
      current.set("entity", selectedId);
      return current;
    });
  }, [selectedId, setSearchParams]);

  const subgraph = useQuery({
    queryKey: ["subgraph", selectedId, depth],
    queryFn: () =>
      api.get<{ nodes: GraphNode[]; edges: GraphEdge[]; stats: Record<string, number> }>(
        `/graph/subgraph?entity_id=${selectedId}&depth=${depth}`,
      ),
    enabled: Boolean(selectedId),
  });

  const pathQuery = useQuery({
    queryKey: ["graph-path", selectedId, pathTarget],
    queryFn: () =>
      api.get<{
        found: boolean;
        labels: string[];
        relations: Array<{ type: string; evidence: string; doc_id: string }>;
      }>(`/graph/path?source=${selectedId}&target=${pathTarget}`),
    enabled: Boolean(selectedId && pathTarget && selectedId !== pathTarget),
  });

  const onSelect = useCallback((nodeId: string | null) => {
    setSelectedId(nodeId);
    setPathTarget("");
  }, []);

  const nodes = useMemo(() => {
    if (!selectedId || !subgraph.data) return graph.data?.nodes ?? [];
    return subgraph.data.nodes;
  }, [graph.data, selectedId, subgraph.data]);

  const edges = useMemo(() => {
    if (!selectedId || !subgraph.data) return graph.data?.edges ?? [];
    return subgraph.data.edges;
  }, [graph.data, selectedId, subgraph.data]);

  const data = graph.data;
  const nodeOptions = data?.nodes ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-accent">
            05 · Grafo
          </p>
          <h1 className="font-display text-[26px] font-semibold leading-tight tracking-[-0.03em] text-ink sm:text-[30px]">
            Knowledge Graph
          </h1>
          <p className="mt-1 max-w-2xl text-[13px] text-muted">
            Entidades, relaciones tipadas y comunidades persistidas en SQLite. Cada arista
            conserva evidencia, documento y confianza.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="accent">{data?.stats.nodes ?? 0} nodos</Badge>
          <Badge tone="info">{data?.stats.edges ?? 0} aristas</Badge>
          <Badge tone="neutral">{data?.communities.length ?? 0} comunidades</Badge>
        </div>
      </div>

      <div className="panel flex flex-wrap items-center gap-2 p-3">
        <Input
          placeholder="Buscar entidad…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          leading={<Search size={13} />}
          className="w-52"
          aria-label="Buscar entidad"
        />
        <Select
          aria-label="Tipo de entidad"
          value={entityType}
          onChange={(event) => setEntityType(event.target.value)}
          className="w-36"
        >
          <option value="">Todos los tipos</option>
          {Object.entries(TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Tipo de relación"
          value={relationType}
          onChange={(event) => setRelationType(event.target.value)}
          className="w-40"
        >
          <option value="">Todas las relaciones</option>
          {Object.entries(RELATION_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Comunidad"
          value={community}
          onChange={(event) => setCommunity(event.target.value)}
          className="w-44"
        >
          <option value="">Todas las comunidades</option>
          {(data?.communities ?? []).map((item) => (
            <option key={item.id} value={item.id}>
              {item.label} ({item.size})
            </option>
          ))}
        </Select>
        <Input
          type="date"
          aria-label="Fecha de corte temporal"
          title="Ver el grafo tal como era en esta fecha"
          value={asOf}
          onChange={(event) => setAsOf(event.target.value)}
          className="w-40"
        />
        <div className="ml-auto flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="sm"
            icon={<Filter size={12} />}
            onClick={() => {
              setEntityType("");
              setRelationType("");
              setCommunity("");
              setSearch("");
              setAsOf("");
            }}
          >
            Limpiar
          </Button>
          <Button
            variant="secondary"
            size="sm"
            icon={<RefreshCw size={12} />}
            onClick={() => void graph.refetch()}
          >
            Refrescar
          </Button>
        </div>
      </div>

      {graph.isLoading ? (
        <div className="panel p-4">
          <Skeleton className="h-[58vh] w-full" />
        </div>
      ) : graph.isError ? (
        <ErrorState error={graph.error} onRetry={() => void graph.refetch()} />
      ) : (data?.nodes.length ?? 0) === 0 ? (
        <EmptyState
          icon={<Network size={20} />}
          title="El grafo está vacío"
          description="Importa y procesa documentos para extraer entidades, relaciones y afirmaciones con procedencia."
          action={
            <Button variant="primary" size="sm" icon={<UploadCloud size={14} />}>
              <Link to="/ingestion">Importar documentos</Link>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-3 xl:grid-cols-[1fr_330px]">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="flex items-center gap-1.5 text-[10.5px] text-muted">
                <Compass size={12} /> Rueda para zoom · arrastra para pan · clic en nodo para
                inspeccionar
              </p>
              {selectedId && (
                <div className="flex items-center gap-1.5">
                  <Select
                    aria-label="Profundidad del subgrafo"
                    value={String(depth)}
                    onChange={(event) => setDepth(Number(event.target.value))}
                    className="w-32"
                  >
                    <option value="1">Vecindario 1</option>
                    <option value="2">Vecindario 2</option>
                  </Select>
                  <Button
                    size="sm"
                    variant="ghost"
                    icon={<Maximize2 size={12} />}
                    onClick={() => setSelectedId(null)}
                  >
                    Grafo completo
                  </Button>
                </div>
              )}
            </div>
            <GraphCanvas
              nodes={nodes}
              edges={edges}
              selectedId={selectedId}
              onSelect={onSelect}
            />
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-white/[0.012] px-3 py-2">
              {Object.entries(TYPE_LABELS).map(([type, label]) => (
                <span key={type} className="flex items-center gap-1.5 text-[10px] text-muted">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{
                      backgroundColor:
                        {
                          person: "#6aa9ff",
                          organization: "#e6b455",
                          concept: "#3ddc97",
                          theory: "#b58cff",
                          method: "#ff9f6b",
                          event: "#ff6b6b",
                          work: "#7fe1e6",
                        }[type] ?? "#3ddc97",
                    }}
                  />
                  {label}
                </span>
              ))}
            </div>
          </div>

          <aside className="panel max-h-[calc(58vh+120px)] min-h-[420px] overflow-y-auto p-4">
            {selectedId ? (
              <div className="space-y-4">
                <EntityInspector entityId={selectedId} />
                <div className="border-t border-line pt-3">
                  <p className="mb-1.5 flex items-center gap-1 text-[9.5px] uppercase tracking-[0.14em] text-muted">
                    <Route size={10} /> Camino más corto
                  </p>
                  <Select
                    aria-label="Entidad destino"
                    value={pathTarget}
                    onChange={(event) => setPathTarget(event.target.value)}
                  >
                    <option value="">Selecciona destino…</option>
                    {nodeOptions
                      .filter((node) => node.id !== selectedId)
                      .map((node) => (
                        <option key={node.id} value={node.id}>
                          {node.label}
                        </option>
                      ))}
                  </Select>
                  {pathQuery.data && (
                    <div className="mt-2 rounded-md border border-line bg-white/[0.02] p-2">
                      {pathQuery.data.found ? (
                        <>
                          <p className="text-[10.5px] text-ink">
                            {pathQuery.data.labels.join(" → ")}
                          </p>
                          {pathQuery.data.relations.map((relation, index) => (
                            <p key={index} className="mt-1 text-[9.5px] text-muted">
                              {RELATION_LABELS[relation.type] ?? relation.type}:{" "}
                              {truncate(relation.evidence, 90)}
                            </p>
                          ))}
                        </>
                      ) : (
                        <p className="text-[10.5px] text-muted">No hay camino entre esas entidades.</p>
                      )}
                    </div>
                  )}
                </div>
                <div className="border-t border-line pt-3">
                  <p className="mb-1.5 flex items-center gap-1 text-[9.5px] uppercase tracking-[0.14em] text-muted">
                    <Layers size={10} /> Comunidad
                  </p>
                  <div className="space-y-1">
                    {(data?.communities ?? [])
                      .filter((item) =>
                        item.members.some((member) => member.id === selectedId),
                      )
                      .map((item) => (
                        <div key={item.id} className="rounded-md border border-line p-2">
                          <p className="text-[10.5px] text-ink">{item.label}</p>
                          <p className="text-[9.5px] text-muted">
                            {item.size} entidades · {item.summary}
                          </p>
                        </div>
                      ))}
                    {!(data?.communities ?? []).some((item) =>
                      item.members.some((member) => member.id === selectedId),
                    ) && (
                      <p className="text-[10.5px] text-muted">Sin comunidad asignada.</p>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex h-full min-h-[380px] flex-col items-center justify-center text-center">
                <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-line bg-raised text-muted">
                  <Network size={18} />
                </div>
                <p className="font-display text-sm font-semibold text-ink">Inspector de entidad</p>
                <p className="mt-1 max-w-[240px] text-[11px] leading-relaxed text-muted">
                  Selecciona un nodo para ver menciones, relaciones, evidencia y documentos
                  asociados.
                </p>
              </div>
            )}
          </aside>
        </div>
      )}

      <Panel title="Comunidades detectadas" subtitle="Agrupaciones por modularidad">
        {(data?.communities ?? []).length === 0 ? (
          <p className="text-xs text-muted">Sin comunidades calculadas todavía.</p>
        ) : (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {(data?.communities ?? []).slice(0, 9).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setCommunity(item.id)}
                className="panel-soft p-3 text-left transition-colors hover:border-[var(--border-strong)]"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate text-xs font-medium text-ink">{item.label}</p>
                  <Badge tone="neutral">{item.size}</Badge>
                </div>
                <p className="mt-1 line-clamp-2 text-[10px] text-muted">
                  {item.members
                    .slice(0, 5)
                    .map((member) => member.name)
                    .join(" · ")}
                </p>
                <p className="mt-1 font-mono text-[9px] text-[var(--text-dim)]">
                  {item.id}
                </p>
              </button>
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
