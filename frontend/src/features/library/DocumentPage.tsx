import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileText,
  GitCompareArrows,
  Globe2,
  Hash,
  Languages,
  Loader2,
  Network,
  RefreshCw,
  Tags,
  Trash2,
} from "lucide-react";
import { api, download } from "../../api/client";
import type { Chunk } from "../../api/types";
import { useDocument } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Fields";
import { Modal } from "../../components/ui/Modal";
import { Panel } from "../../components/ui/Panel";
import { EmptyState, ErrorState, SkeletonRows } from "../../components/ui/States";
import { useToast } from "../../components/ui/toast-context";
import {
  formatBytes,
  formatDate,
  relativeTime,
  statusTone,
  truncate,
} from "../../lib/format";

const TABS = [
  { id: "summary", label: "Resumen" },
  { id: "viewer", label: "Visor" },
  { id: "entities", label: "Entidades" },
  { id: "connections", label: "Conexiones" },
  { id: "glossary", label: "Glosario" },
] as const;

type TabId = (typeof TABS)[number]["id"];

function TextViewer({ docId, page }: { docId: string; page: number }) {
  const content = useQuery({
    queryKey: ["page-content", docId, page],
    queryFn: () =>
      api.get<{ content: string; page: number; total_pages: number }>(
        `/documents/${docId}/content?page=${page}`,
      ),
  });
  if (content.isLoading) return <SkeletonRows rows={7} />;
  if (content.isError) {
    return <ErrorState error={content.error} onRetry={() => void content.refetch()} />;
  }
  return (
    <div className="prose-doc whitespace-pre-wrap rounded-xl border border-line bg-[var(--bg-deep)] p-5">
      {content.data?.content || "Esta página no contiene texto extraído."}
    </div>
  );
}

export default function DocumentPage() {
  const { docId } = useParams<{ docId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const document = useDocument(docId);
  const [tab, setTab] = useState<TabId>("summary");
  const [page, setPage] = useState(Number(searchParams.get("page") ?? 1));
  const [confirmDelete, setConfirmDelete] = useState(false);
  const chunkId = searchParams.get("chunk");

  useEffect(() => {
    if (searchParams.get("page") || searchParams.get("chunk")) setTab("viewer");
  }, [searchParams]);

  const citation = useQuery({
    queryKey: ["citation-context", docId, chunkId],
    queryFn: () =>
      api.get<{ chunk: Chunk; page: number; page_content: string }>(
        `/documents/${docId}/citations/${chunkId}`,
      ),
    enabled: Boolean(docId && chunkId),
  });

  const reprocess = useMutation({
    mutationFn: () => api.post(`/ingestion/${docId}/reprocess`),
    onSuccess: () => {
      toast.push("Documento reencolado para reprocesamiento", "success");
      void queryClient.invalidateQueries({ queryKey: ["document", docId] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const remove = useMutation({
    mutationFn: () => api.delete(`/documents/${docId}`),
    onSuccess: () => {
      toast.push("Documento eliminado", "success");
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
      navigate("/library");
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const doc = document.data?.document;
  const detail = document.data;
  const totalPages = Math.max(1, doc?.page_count ?? 1);
  const chapterSummaries = useMemo(
    () => (detail?.summaries ?? []).filter((summary) => summary.kind === "chapter"),
    [detail],
  );

  if (document.isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonRows rows={2} />
        <div className="panel p-6">
          <SkeletonRows rows={8} />
        </div>
      </div>
    );
  }
  if (document.isError || !doc || !detail) {
    return (
      <div className="space-y-4">
        <Button variant="ghost" size="sm" icon={<ArrowLeft size={14} />}>
          <Link to="/library">Volver a la biblioteca</Link>
        </Button>
        <ErrorState error={document.error} onRetry={() => void document.refetch()} />
      </div>
    );
  }

  const goPage = (next: number) => {
    const clamped = Math.max(1, Math.min(totalPages, next));
    setPage(clamped);
    setSearchParams((current) => {
      current.set("page", String(clamped));
      current.delete("chunk");
      return current;
    });
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" icon={<ArrowLeft size={14} />}>
          <Link to="/library">Biblioteca</Link>
        </Button>
        <span className="font-mono text-[10px] text-[var(--text-dim)]">/</span>
        <span className="truncate font-mono text-[10px] text-muted">{doc.id}</span>
      </div>

      <header className="panel relative overflow-hidden p-5">
        <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[var(--accent-border)] to-transparent" />
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={statusTone(doc.status)} dot>
                {doc.status}
              </Badge>
              <Badge tone="neutral">{doc.format.toUpperCase()}</Badge>
              {doc.language && <Badge tone="info">{doc.language}</Badge>}
            </div>
            <h1 className="mt-2 font-display text-[25px] font-semibold leading-tight tracking-[-0.03em] text-ink">
              {doc.title}
            </h1>
            <p className="mt-1 text-xs text-muted">
              {doc.author ?? "Autor desconocido"} · {doc.page_count} páginas ·{" "}
              {formatBytes(doc.file_size)} · {relativeTime(doc.created_at)}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[10.5px] text-muted">
              <span className="flex items-center gap-1">
                <Languages size={11} /> {doc.language ?? "idioma no detectado"}
              </span>
              <span className="flex items-center gap-1 font-mono">
                <Hash size={11} /> {doc.sha256.slice(0, 16)}…
              </span>
              <span className="flex items-center gap-1">
                <FileText size={11} /> {detail.counts.chunks} chunks
              </span>
              <span className="flex items-center gap-1">
                <Network size={11} /> {detail.counts.entities} entidades
              </span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              icon={<Download size={13} />}
              onClick={() =>
                void download(`/documents/${doc.id}/export`, `${doc.title.slice(0, 60)}.md`)
              }
            >
              Dossier
            </Button>
            <Button
              variant="secondary"
              size="sm"
              icon={<RefreshCw size={13} />}
              loading={reprocess.isPending}
              onClick={() => reprocess.mutate()}
            >
              Reprocesar
            </Button>
            <Button
              variant="danger"
              size="sm"
              icon={<Trash2 size={13} />}
              onClick={() => setConfirmDelete(true)}
            >
              Eliminar
            </Button>
          </div>
        </div>
        {doc.error && (
          <div className="mt-3 rounded-lg border border-[rgba(255,107,107,0.3)] bg-[rgba(255,107,107,0.06)] px-3 py-2 text-[11px] text-[var(--danger)]">
            {doc.error}
          </div>
        )}
      </header>

      <div className="flex flex-wrap gap-1.5 border-b border-line pb-2">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`rounded-lg px-3 py-1.5 text-[11.5px] font-medium transition-colors ${
              tab === item.id
                ? "bg-accent-soft text-accent"
                : "text-muted hover:bg-white/[0.03] hover:text-ink"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === "summary" && (
        <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
          <Panel title="Resumen ejecutivo" subtitle="Modelo o extractor declarado">
            {detail.summaries.find((summary) => summary.kind === "executive") ? (
              <>
                <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-[#d8e5de]">
                  {detail.summaries.find((summary) => summary.kind === "executive")?.content}
                </p>
                <p className="mt-3 border-t border-line pt-2 font-mono text-[9.5px] text-muted">
                  {detail.summaries.find((summary) => summary.kind === "executive")?.model}
                </p>
              </>
            ) : (
              <EmptyState
                compact
                title="Resumen en preparación"
                description="El pipeline genera el resumen después de indexar y extraer el grafo."
              />
            )}
          </Panel>
          <Panel title="Ficha" subtitle="Metadatos verificables">
            <dl className="space-y-2 text-[11.5px]">
              {[
                ["Formato", doc.format.toUpperCase()],
                ["Páginas", String(doc.page_count)],
                ["Creado", formatDate(doc.created_at)],
                ["Actualizado", formatDate(doc.updated_at)],
                ["Parser", doc.parser_version ?? "—"],
                ["Chunking", doc.chunking_version ?? "—"],
                ["Embeddings", doc.embedding_version ?? "—"],
                ["Categoría", doc.category ?? "Sin categoría"],
              ].map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-3">
                  <dt className="text-muted">{label}</dt>
                  <dd className="max-w-[60%] break-words text-right font-mono text-[10.5px] text-ink">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel
            title="Capítulos"
            subtitle={`${chapterSummaries.length} resúmenes por sección`}
            className="lg:col-span-2"
          >
            {chapterSummaries.length === 0 ? (
              <EmptyState
                compact
                title="Sin capítulos detectados"
                description="El documento no contiene encabezados jerárquicos reconocibles."
              />
            ) : (
              <div className="space-y-3">
                {chapterSummaries.map((summary) => (
                  <div key={summary.id} className="panel-soft p-3">
                    <p className="text-xs font-medium text-ink">
                      {summary.chapter_title ?? "Capítulo"}
                    </p>
                    <p className="mt-1 text-[11.5px] leading-relaxed text-muted">
                      {summary.content}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Panel>
          {doc.summary && (
            <Panel title="Texto disponible" subtitle="Resumen de biblioteca" className="lg:col-span-2">
              <p className="text-[12px] leading-relaxed text-muted">{doc.summary}</p>
            </Panel>
          )}
        </div>
      )}

      {tab === "viewer" && (
        <div className="space-y-3">
          {citation.data && chunkId && (
            <div className="rounded-xl border border-[var(--accent-border)] bg-accent-soft p-3">
              <p className="font-mono text-[9.5px] uppercase tracking-[0.14em] text-accent">
                Evidencia citada · {chunkId}
              </p>
              <p className="mt-1.5 text-[11.5px] leading-relaxed text-ink">
                {citation.data.chunk.content}
              </p>
              <button
                type="button"
                className="mt-1 text-[10.5px] text-accent hover:underline"
                onClick={() => goPage(citation.data?.page ?? page)}
              >
                Ir a la página {citation.data.page}
              </button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-white/[0.012] px-3 py-2">
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="secondary"
                icon={<ChevronLeft size={13} />}
                disabled={page <= 1}
                onClick={() => goPage(page - 1)}
              >
                Anterior
              </Button>
              <div className="flex items-center gap-1.5">
                <Input
                  aria-label="Página"
                  type="number"
                  min={1}
                  max={totalPages}
                  value={page}
                  onChange={(event) => goPage(Number(event.target.value))}
                  className="w-20"
                />
                <span className="text-[10.5px] text-muted">/ {totalPages}</span>
              </div>
              <Button
                size="sm"
                variant="secondary"
                disabled={page >= totalPages}
                onClick={() => goPage(page + 1)}
              >
                Siguiente <ChevronRight size={13} />
              </Button>
            </div>
            <div className="flex items-center gap-2">
              <a
                href={`/api/v1/documents/${doc.id}/file`}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1.5 text-[10.5px] text-accent hover:underline"
              >
                <ExternalLink size={12} /> Abrir original
              </a>
              <Badge tone="neutral">{doc.format.toUpperCase()}</Badge>
            </div>
          </div>
          {doc.format === "pdf" ? (
            <div className="overflow-hidden rounded-xl border border-line bg-[var(--bg-deep)]">
              <iframe
                key={`${doc.id}-${page}`}
                title={`Visor de ${doc.title}`}
                src={`/api/v1/documents/${doc.id}/file#page=${page}`}
                className="h-[calc(100vh-340px)] min-h-[480px] w-full"
              />
            </div>
          ) : (
            <TextViewer docId={doc.id} page={page} />
          )}
          {detail.assets.length > 0 && (
            <Panel title="Figuras extraídas" subtitle="Assets por SHA-256">
              <div className="grid gap-2 sm:grid-cols-3">
                {detail.assets.slice(0, 9).map((asset) => (
                  <a
                    key={asset.id}
                    href={asset.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="panel-soft group overflow-hidden"
                  >
                    <img
                      src={asset.url}
                      alt={`Figura de la página ${asset.page ?? "?"}`}
                      className="h-28 w-full object-cover transition-transform group-hover:scale-[1.02]"
                      loading="lazy"
                    />
                    <p className="px-2 py-1.5 text-[9.5px] text-muted">
                      Página {asset.page ?? "?"} · {asset.kind}
                    </p>
                  </a>
                ))}
              </div>
            </Panel>
          )}
        </div>
      )}

      {tab === "entities" && (
        <Panel
          title="Entidades del documento"
          subtitle="Con menciones, tipo y evidencia de procedencia"
          action={
            <Button size="sm" variant="ghost" icon={<Network size={13} />}>
              <Link to="/graph">Abrir grafo</Link>
            </Button>
          }
        >
          {detail.entities.length === 0 ? (
            <EmptyState
              compact
              icon={<Tags size={17} />}
              title="Sin entidades extraídas"
              description="Activa Ollama para una extracción semántica más rica o reprocesa el documento."
            />
          ) : (
            <div className="grid gap-2 sm:grid-cols-2">
              {detail.entities.map((entity) => (
                <Link
                  key={entity.id}
                  to={`/graph?entity=${entity.id}`}
                  className="panel-soft flex items-start justify-between gap-3 p-3 transition-colors hover:border-[var(--border-strong)]"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-ink">{entity.name}</p>
                    <p className="mt-0.5 text-[10px] text-muted">
                      {entity.type} · {entity.mention_count} menciones
                    </p>
                    {entity.description && (
                      <p className="mt-1 line-clamp-2 text-[10.5px] text-muted">
                        {truncate(entity.description, 120)}
                      </p>
                    )}
                  </div>
                  <Network size={13} className="mt-1 shrink-0 text-[var(--text-dim)]" />
                </Link>
              ))}
            </div>
          )}
        </Panel>
      )}

      {tab === "connections" && (
        <Panel title="Análisis cruzado" subtitle="Coincidencias, matizaciones y contradicciones">
          {detail.insights.length === 0 ? (
            <EmptyState
              compact
              icon={<GitCompareArrows size={17} />}
              title="Sin conexiones analizadas"
              description="Importa más documentos relacionados y reprocesa para generar análisis cruzado."
            />
          ) : (
            <div className="space-y-2">
              {detail.insights.map((insight) => (
                <div key={insight.id} className="panel-soft p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      tone={
                        insight.classification === "contradicción"
                          ? "danger"
                          : insight.classification === "coincidencia"
                            ? "success"
                            : "warning"
                      }
                    >
                      {insight.classification}
                    </Badge>
                    <span className="text-[10px] text-muted">
                      confianza {(insight.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11.5px] leading-relaxed text-muted">
                    {insight.explanation}
                  </p>
                  <div className="mt-2 grid gap-2 text-[10.5px] sm:grid-cols-2">
                    <blockquote className="rounded-md border-l-2 border-line bg-white/[0.02] px-2 py-1.5 text-muted">
                      <span className="font-mono text-[9px] text-[var(--text-dim)]">
                        {insight.doc_a_title ?? insight.doc_a}
                      </span>
                      <br />
                      {truncate(insight.claim_a, 160)}
                    </blockquote>
                    <blockquote className="rounded-md border-l-2 border-line bg-white/[0.02] px-2 py-1.5 text-muted">
                      <span className="font-mono text-[9px] text-[var(--text-dim)]">
                        {insight.doc_b_title ?? insight.doc_b}
                      </span>
                      <br />
                      {truncate(insight.claim_b, 160)}
                    </blockquote>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      {tab === "glossary" && (
        <Panel title="Glosario" subtitle="Términos con definición extraída del documento">
          {detail.glossary.length === 0 ? (
            <EmptyState
              compact
              icon={<BookOpen size={17} />}
              title="Glosario vacío"
              description="El glosario se construye a partir de las entidades mencionadas y sus definiciones."
            />
          ) : (
            <dl className="grid gap-2 sm:grid-cols-2">
              {detail.glossary.map((entry) => (
                <div key={entry.term} className="panel-soft p-3">
                  <dt className="text-xs font-medium text-ink">{entry.term}</dt>
                  <dd className="mt-1 text-[10.5px] leading-relaxed text-muted">
                    {entry.definition}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </Panel>
      )}

      <Modal
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Eliminar documento"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(false)}>
              Cancelar
            </Button>
            <Button
              variant="danger"
              size="sm"
              loading={remove.isPending}
              onClick={() => remove.mutate()}
            >
              Eliminar definitivamente
            </Button>
          </>
        }
      >
        <p className="text-xs leading-relaxed text-muted">
          Se eliminarán la ficha, chunks, entidades, relaciones, citas y vectores asociados. El
          archivo inmutable también se borrará. Esta acción no se puede deshacer y queda
          registrada en la auditoría.
        </p>
      </Modal>

      {citation.isLoading && chunkId && (
        <div className="fixed bottom-4 right-4 flex items-center gap-2 rounded-lg border border-line bg-raised px-3 py-2 text-[10.5px] text-muted">
          <Loader2 size={12} className="animate-spin" /> Cargando evidencia citada…
        </div>
      )}
      {!doc.summary && doc.status === "READY" && (
        <p className="flex items-center gap-1.5 text-[10.5px] text-warn">
          <Globe2 size={11} /> Sin resumen generado. Reprocesa el documento para completar la
          etapa SUMMARIZE.
        </p>
      )}
    </div>
  );
}
