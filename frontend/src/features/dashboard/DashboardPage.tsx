import { Link } from "react-router-dom";
import {
  ArrowUpRight,
  Boxes,
  Cpu,
  Database,
  FileStack,
  GitBranch,
  HardDrive,
  Layers,
  MessageSquareText,
  Network,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { useDashboard } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/Progress";
import { Stat } from "../../components/ui/Stat";
import {
  EmptyState,
  ErrorState,
  SkeletonRows,
  SkeletonStats,
} from "../../components/ui/States";
import {
  formatBytes,
  percent,
  relativeTime,
  statusTone,
} from "../../lib/format";

function EngineRow({
  name,
  status,
  detail,
}: {
  name: string;
  status: string;
  detail?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-2">
      <div className="min-w-0">
        <p className="text-xs font-medium capitalize text-ink">{name}</p>
        {detail && <p className="truncate text-[10.5px] text-muted">{detail}</p>}
      </div>
      <Badge tone={statusTone(status)} dot>
        {status}
      </Badge>
    </div>
  );
}

export default function DashboardPage() {
  const { data, isLoading, isError, error, refetch } = useDashboard();

  if (isLoading) {
    return (
      <div className="space-y-5">
        <PageHeader eyebrow="01 · Observatorio" title="Dashboard" description="Cargando el estado real de la plataforma…" />
        <SkeletonStats count={8} />
        <div className="grid gap-4 lg:grid-cols-3">
          {[0, 1, 2].map((index) => (
            <div key={index} className="panel p-5">
              <SkeletonRows rows={4} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="space-y-5">
        <PageHeader eyebrow="01 · Observatorio" title="Dashboard" />
        <ErrorState error={error} onRetry={() => void refetch()} />
      </div>
    );
  }

  if (!data) return null;
  const { documents, graph, jobs, chunks, resources, engines, activity, outbox } = data;
  const ramRatio = resources.ram_total_mb
    ? (resources.ram_total_mb - resources.ram_available_mb) / resources.ram_total_mb
    : 0;
  const diskRatio = resources.disk_total_gb
    ? (resources.disk_total_gb - resources.disk_free_gb) / resources.disk_total_gb
    : 0;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="01 · Observatorio"
        title="Dashboard"
        description="Estado real de la biblioteca, los motores y la cola de procesamiento. Todos los datos proceden de la API local."
        actions={
          <>
            <Button variant="secondary" size="sm" icon={<UploadCloud size={14} />}>
              <Link to="/ingestion">Importar</Link>
            </Button>
            <Button variant="primary" size="sm" icon={<MessageSquareText size={14} />}>
              <Link to="/chat">Consultar</Link>
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat
          label="Documentos"
          value={documents.total}
          hint={`${documents.ready} listos · ${documents.pending} en cola`}
          icon={<FileStack size={16} />}
          tone="accent"
        />
        <Stat
          label="Chunks indexados"
          value={chunks.total.toLocaleString("es-ES")}
          hint={`${Object.keys(chunks.by_type).length} tipos de fragmento`}
          icon={<Layers size={16} />}
        />
        <Stat
          label="Entidades"
          value={graph.entities.toLocaleString("es-ES")}
          hint={`${graph.relations} relaciones · ${graph.claims} claims`}
          icon={<Network size={16} />}
        />
        <Stat
          label="Comunidades"
          value={graph.communities}
          hint="Detectadas sobre el grafo persistente"
          icon={<GitBranch size={16} />}
        />
        <Stat
          label="Consultas"
          value={data.queries}
          hint={`${data.conversations} conversaciones`}
          icon={<MessageSquareText size={16} />}
        />
        <Stat
          label="Jobs en cola"
          value={jobs.queued + jobs.running}
          hint={`${jobs.errors} con error · ${jobs.dead_letters} en DLQ`}
          icon={<Database size={16} />}
          tone={jobs.errors > 0 ? "warning" : "default"}
        />
        <Stat
          label="Embeddings"
          value={data.engines.embeddings === "ollama" ? "Ollama" : "Hash"}
          hint={data.engines.embeddings === "ollama" ? "Modelo local semántico" : "Degradación determinista declarada"}
          icon={<Sparkles size={16} />}
          tone={data.engines.embeddings === "ollama" ? "accent" : "warning"}
        />
        <Stat
          label="Recursos"
          value={`${Math.round(ramRatio * 100)}%`}
          hint={`RAM ${formatBytes(resources.ram_available_mb * 1024 * 1024)} libres`}
          icon={<Cpu size={16} />}
        />
      </div>

      {documents.total === 0 ? (
        <EmptyState
          title="La biblioteca está vacía"
          description="Importa tu primera colección de PDF, EPUB, DOCX, TXT o Markdown. El pipeline de nueve etapas construirá el índice híbrido, el grafo y las citas verificables."
          icon={<Boxes size={20} />}
          action={
            <Button variant="primary" size="sm" icon={<UploadCloud size={14} />}>
              <Link to="/ingestion">Abrir centro de ingesta</Link>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          <Panel
            title="Actividad reciente"
            subtitle="Auditoría local de operaciones"
            className="lg:col-span-2"
            padded={false}
          >
            {activity.length === 0 ? (
              <div className="p-5 text-xs text-muted">Sin actividad registrada todavía.</div>
            ) : (
              <ul className="divide-y divide-line">
                {activity.slice(0, 8).map((entry) => (
                  <li key={entry.id} className="flex items-center gap-3 px-5 py-2.5">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent/70" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs text-ink">
                        {entry.action.replaceAll("_", " ")}
                      </p>
                      <p className="truncate font-mono text-[10px] text-muted">
                        {entry.target ?? "sistema"}
                      </p>
                    </div>
                    <span className="shrink-0 text-[10.5px] text-muted">
                      {relativeTime(entry.created_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Estado de motores" subtitle="Capacidades detectadas en tiempo real">
            <div className="divide-y divide-line">
              <EngineRow
                name="SQLite + FTS5"
                status="ok"
                detail="Fuente de verdad e índice léxico"
              />
              <EngineRow
                name="Qdrant local"
                status={engines.qdrant ? "ok" : "degraded"}
                detail={engines.qdrant ? "Almacenamiento embebido activo" : "Índice vectorial no disponible"}
              />
              <EngineRow
                name="Ollama"
                status={engines.ollama ? "ok" : "unavailable"}
                detail={engines.ollama ? "Inferencia local disponible" : "Modo extractivo activo"}
              />
              <EngineRow
                name="Worker"
                status={engines.worker ? "running" : "disabled"}
                detail="Cola persistente con leases"
              />
            </div>
            <div className="mt-4 space-y-3 border-t border-line pt-4">
              <Progress
                value={ramRatio}
                label={`RAM · ${formatBytes(resources.ram_available_mb * 1024 * 1024)} libres`}
                tone={ramRatio > 0.85 ? "danger" : "accent"}
              />
              <Progress
                value={diskRatio}
                label={`Disco · ${resources.disk_free_gb.toFixed(1)} GB libres`}
                tone={diskRatio > 0.9 ? "danger" : "info"}
              />
              <div className="flex items-center justify-between text-[10.5px] text-muted">
                <span className="flex items-center gap-1.5">
                  <HardDrive size={11} /> {resources.cpu_count} CPU · load {resources.load_1m}
                </span>
                <span className="font-mono uppercase">{resources.profile}</span>
              </div>
            </div>
          </Panel>

          <Panel title="Documentos recientes" subtitle="Últimas incorporaciones" padded={false}>
            <ul className="divide-y divide-line">
              {data.recent_documents.map((document) => (
                <li key={document.id}>
                  <Link
                    to={`/library/${document.id}`}
                    className="flex items-center gap-3 px-5 py-2.5 transition-colors hover:bg-white/[0.025]"
                  >
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-line bg-raised font-mono text-[9px] uppercase text-muted">
                      {document.format}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs text-ink">{document.title}</p>
                      <p className="truncate text-[10px] text-muted">
                        {document.page_count} pág · {relativeTime(document.created_at)}
                      </p>
                    </div>
                    <Badge tone={statusTone(document.status)}>{document.status}</Badge>
                  </Link>
                </li>
              ))}
              {data.recent_documents.length === 0 && (
                <li className="px-5 py-6 text-xs text-muted">Sin documentos todavía.</li>
              )}
            </ul>
          </Panel>

          <Panel title="Pipeline" subtitle="Etapas y salud de la cola">
            <div className="space-y-2.5">
              {[
                ["Validación", "VALIDATE"],
                ["Parsing + OCR", "PARSE"],
                ["Chunking", "CHUNK"],
                ["Indexación", "INDEX"],
                ["Cross-linking", "CROSSLINK"],
                ["Grafo", "GRAPH"],
                ["Resúmenes", "SUMMARIZE"],
                ["Análisis cruzado", "CROSS_ANALYZE"],
                ["Índice maestro", "MASTER_INDEX"],
              ].map(([label, key], index) => {
                const done = jobs.stages.find(
                  (stage) => stage.stage === key && stage.status === "done",
                )?.count;
                return (
                  <div key={key} className="flex items-center gap-3">
                    <span className="w-5 font-mono text-[9px] text-[var(--text-dim)]">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    <span className="flex-1 text-[11.5px] text-muted">{label}</span>
                    <span className="font-mono text-[10px] text-ink">
                      {done ?? 0}
                    </span>
                    <span className="h-1 w-10 overflow-hidden rounded-full bg-[var(--bg-deep)]">
                      <span
                        className={`block h-full ${done ? "bg-accent" : "bg-line"}`}
                        style={{ width: done ? "100%" : "0%" }}
                      />
                    </span>
                  </div>
                );
              })}
            </div>
            <div className="mt-4 flex items-center justify-between border-t border-line pt-3 text-[10.5px]">
              <span className="text-muted">Outbox vectorial</span>
              <span className="font-mono text-ink">
                {outbox.pending_total ?? 0} pendientes
              </span>
            </div>
          </Panel>

          <Panel title="Cobertura del corpus" subtitle="Distribución por formato y tipo">
            <div className="space-y-3">
              {Object.entries(documents.by_format).length === 0 && (
                <p className="text-xs text-muted">Sin formatos procesados.</p>
              )}
              {Object.entries(documents.by_format).map(([format, count]) => (
                <div key={format}>
                  <div className="mb-1 flex items-center justify-between text-[11px]">
                    <span className="uppercase text-muted">{format}</span>
                    <span className="font-mono text-ink">{count}</span>
                  </div>
                  <Progress value={documents.total ? count / documents.total : 0} />
                </div>
              ))}
            </div>
            <div className="mt-4 space-y-2 border-t border-line pt-3">
              {Object.entries(chunks.by_type)
                .slice(0, 4)
                .map(([type, count]) => (
                  <div key={type} className="flex items-center justify-between text-[11px]">
                    <span className="text-muted">{type}</span>
                    <span className="font-mono text-ink">{count}</span>
                  </div>
                ))}
            </div>
          </Panel>
        </div>
      )}

      <div className="panel flex flex-col items-start justify-between gap-3 p-4 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--accent-border)] bg-accent-soft text-accent">
            <Sparkles size={15} />
          </span>
          <div>
            <p className="text-xs font-medium text-ink">
              Embeddings activos: <span className="font-mono">{data.engines.embeddings}</span> ·{" "}
              {percent(1, 0)} local
            </p>
            <p className="text-[11px] text-muted">
              El índice se versiona por modelo y dimensión; cambiar de modelo exige reindexado
              explícito.
            </p>
          </div>
        </div>
        <Button variant="ghost" size="sm" icon={<ArrowUpRight size={13} />}>
          <Link to="/system">Abrir control del sistema</Link>
        </Button>
      </div>
    </div>
  );
}
