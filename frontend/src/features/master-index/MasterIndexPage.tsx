import { useState } from "react";
import { Link } from "react-router-dom";
import {
  BookMarked,
  ChevronRight,
  Compass,
  GitCompareArrows,
  Layers,
  Network,
  Sparkles,
  Users,
} from "lucide-react";
import { useMasterIndex, useTopic } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Modal } from "../../components/ui/Modal";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { EmptyState, ErrorState, Skeleton, SkeletonRows } from "../../components/ui/States";


const TABS = [
  { id: "topics", label: "Temas", icon: Layers },
  { id: "bridges", label: "Puentes", icon: Network },
  { id: "contradictions", label: "Contradicciones", icon: GitCompareArrows },
  { id: "authors", label: "Autores", icon: Users },
] as const;

type TabId = (typeof TABS)[number]["id"];

function TopicModal({ topicId, onClose }: { topicId: string | null; onClose: () => void }) {
  const topic = useTopic(topicId);
  return (
    <Modal open={Boolean(topicId)} onClose={onClose} title={topic.data?.topic.name ?? "Tema"}>
      {topic.isLoading ? (
        <SkeletonRows rows={5} />
      ) : topic.isError ? (
        <ErrorState error={topic.error} onRetry={() => void topic.refetch()} />
      ) : topic.data ? (
        <div className="space-y-4">
          <p className="text-[11.5px] leading-relaxed text-muted">
            {topic.data.topic.description ?? "Tema derivado de las entidades del corpus."}
          </p>
          <div>
            <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">
              Documentos ({topic.data.documents.length})
            </p>
            <div className="space-y-1">
              {topic.data.documents.map((document) => (
                <Link
                  key={document.id}
                  to={`/library/${document.id}`}
                  onClick={onClose}
                  className="flex items-center justify-between gap-2 rounded-md border border-line px-2.5 py-2 text-[11px] hover:border-[var(--border-strong)]"
                >
                  <span className="truncate text-ink">{document.title}</span>
                  <span className="shrink-0 font-mono text-[9px] text-muted">
                    peso {document.weight.toFixed(1)}
                  </span>
                </Link>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">
              Entidades relacionadas
            </p>
            <div className="flex flex-wrap gap-1">
              {topic.data.entities.map((entity) => (
                <Badge key={entity.id} tone="neutral">
                  {entity.name} · {entity.mentions}
                </Badge>
              ))}
            </div>
          </div>
          {topic.data.children.length > 0 && (
            <div>
              <p className="mb-1.5 text-[9.5px] uppercase tracking-[0.14em] text-muted">
                Subtemas
              </p>
              <div className="flex flex-wrap gap-1">
                {topic.data.children.map((child) => (
                  <Badge key={child.id} tone="accent">
                    {child.name}
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : null}
    </Modal>
  );
}

export default function MasterIndexPage() {
  const { data, isLoading, isError, error, refetch } = useMasterIndex();
  const [tab, setTab] = useState<TabId>("topics");
  const [topicId, setTopicId] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="space-y-4">
        <PageHeader eyebrow="06 · Índice maestro" title="Taxonomía global" />
        <div className="grid gap-3 sm:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="panel p-4">
              <Skeleton className="h-3 w-24" />
              <Skeleton className="mt-2 h-2.5 w-full" />
              <Skeleton className="mt-1.5 h-2.5 w-3/4" />
            </div>
          ))}
        </div>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <PageHeader eyebrow="06 · Índice maestro" title="Taxonomía global" />
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    );
  }

  const hasData =
    data.topics_total > 0 ||
    data.bridge_entities.length > 0 ||
    data.contradictions.length > 0 ||
    data.authors.length > 0;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="06 · Índice maestro"
        title="Taxonomía global"
        description="Temas, entidades puente, contradicciones y autores que emergen del corpus completo. Todo el índice se reconstruye desde SQLite."
        actions={
          <>
            <Badge tone="accent">{data.topics_total} temas</Badge>
            <Badge tone="info">{data.bridge_entities.length} puentes</Badge>
            <Badge tone="danger">{data.contradictions.length} contradicciones</Badge>
          </>
        }
      />

      {!hasData ? (
        <EmptyState
          icon={<BookMarked size={20} />}
          title="El índice maestro aún no tiene contenido"
          description="Procesa documentos con el pipeline completo. Los temas se derivan de entidades y el análisis cruzado de afirmaciones."
          action={
            <Button variant="primary" size="sm">
              <Link to="/ingestion">Importar documentos</Link>
            </Button>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap gap-1.5 border-b border-line pb-2">
            {TABS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11.5px] font-medium transition-colors ${
                  tab === item.id
                    ? "bg-accent-soft text-accent"
                    : "text-muted hover:bg-white/[0.03] hover:text-ink"
                }`}
              >
                <item.icon size={12} />
                {item.label}
              </button>
            ))}
          </div>

          {tab === "topics" && (
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {data.taxonomy.map((topic) => (
                <button
                  key={topic.id}
                  type="button"
                  onClick={() => setTopicId(topic.id)}
                  className="panel group p-4 text-left transition-all hover:-translate-y-0.5 hover:border-[var(--border-strong)]"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="flex h-7 w-7 items-center justify-center rounded-md border border-[var(--accent-border)] bg-accent-soft text-accent">
                      <Layers size={13} />
                    </span>
                    <span className="font-mono text-[10px] text-muted">{topic.docs} docs</span>
                  </div>
                  <h3 className="mt-2 font-display text-sm font-semibold text-ink group-hover:text-accent-hover">
                    {topic.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-[10.5px] leading-relaxed text-muted">
                    {topic.sample_docs ?? topic.description ?? "Tema del corpus"}
                  </p>
                  {topic.children.length > 0 && (
                    <p className="mt-2 text-[9.5px] text-[var(--text-dim)]">
                      {topic.children.length} subtemas
                    </p>
                  )}
                  <span className="mt-2 flex items-center gap-1 text-[10px] text-accent">
                    Explorar <ChevronRight size={11} />
                  </span>
                </button>
              ))}
              {data.taxonomy.length === 0 && (
                <div className="sm:col-span-2 xl:col-span-3">
                  <EmptyState
                    compact
                    title="Sin temas registrados"
                    description="Los temas se crean durante la etapa MASTER_INDEX del pipeline."
                  />
                </div>
              )}
            </div>
          )}

          {tab === "bridges" && (
            <Panel
              title="Entidades puente"
              subtitle="Conectan documentos distintos del corpus"
              padded={false}
            >
              {data.bridge_entities.length === 0 ? (
                <div className="p-5">
                  <EmptyState
                    compact
                    icon={<Network size={17} />}
                    title="Sin puentes entre documentos"
                    description="Importa documentos con temas compartidos para que emerjan entidades conectoras."
                  />
                </div>
              ) : (
                <ul className="divide-y divide-line">
                  {data.bridge_entities.map((entity) => (
                    <li key={entity.id} className="flex items-center gap-3 px-5 py-3">
                      <span className="flex h-7 w-7 items-center justify-center rounded-md border border-line bg-raised text-[var(--text-dim)]">
                        <Network size={12} />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-xs font-medium text-ink">{entity.name}</p>
                        <p className="text-[10px] text-muted">
                          {entity.type} · {entity.mention_count} menciones ·{" "}
                          {entity.relation_count} relaciones
                        </p>
                      </div>
                      <Badge tone="accent">{entity.doc_count} documentos</Badge>
                      <Link
                        to={`/graph?entity=${entity.id}`}
                        className="text-[10.5px] text-accent hover:underline"
                      >
                        Ver en grafo
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}

          {tab === "contradictions" && (
            <Panel title="Contradicciones" subtitle="Afirmaciones enfrentadas con evidencia">
              {data.contradictions.length === 0 ? (
                <EmptyState
                  compact
                  icon={<GitCompareArrows size={17} />}
                  title="Sin contradicciones detectadas"
                  description="El análisis cruzado compara afirmaciones entre documentos relacionados."
                />
              ) : (
                <div className="space-y-2">
                  {data.contradictions.map((insight) => (
                    <div key={insight.id} className="panel-soft p-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="danger">{insight.classification}</Badge>
                        <span className="text-[10px] text-muted">
                          confianza {(insight.confidence * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        <blockquote className="rounded-md border-l-2 border-[var(--danger)]/50 bg-white/[0.02] px-3 py-2 text-[11px] leading-relaxed text-muted">
                          {insight.claim_a}
                        </blockquote>
                        <blockquote className="rounded-md border-l-2 border-[var(--info)]/50 bg-white/[0.02] px-3 py-2 text-[11px] leading-relaxed text-muted">
                          {insight.claim_b}
                        </blockquote>
                      </div>
                      <p className="mt-2 text-[10.5px] text-muted">{insight.explanation}</p>
                      <p className="mt-1 text-[9.5px] text-[var(--text-dim)]">
                        {insight.doc_a_title ?? insight.doc_a} ↔{" "}
                        {insight.doc_b_title ?? insight.doc_b}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </Panel>
          )}

          {tab === "authors" && (
            <Panel title="Autores" subtitle="Distribución del corpus" padded={false}>
              {data.authors.length === 0 ? (
                <div className="p-5">
                  <EmptyState
                    compact
                    icon={<Users size={17} />}
                    title="Sin autores detectados"
                    description="Los metadatos EPUB/DOCX y el análisis permiten identificar autores."
                  />
                </div>
              ) : (
                <ul className="divide-y divide-line">
                  {data.authors.map((author) => (
                    <li key={author.author} className="flex items-center gap-3 px-5 py-2.5">
                      <Compass size={13} className="text-[var(--text-dim)]" />
                      <span className="flex-1 text-xs text-ink">{author.author}</span>
                      <Badge tone="neutral">{author.n} obras</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}

          <div className="panel flex items-center gap-3 p-4">
            <Sparkles size={16} className="shrink-0 text-accent" />
            <p className="text-[11px] leading-relaxed text-muted">
              El índice maestro se actualiza al completar MASTER_INDEX y puede reconstruirse
              desde Control → Reconstruir grafo. No se inventan temas: cada entrada deriva de
              entidades mencionadas con evidencia.
            </p>
          </div>
        </>
      )}

      <TopicModal topicId={topicId} onClose={() => setTopicId(null)} />
    </div>
  );
}
