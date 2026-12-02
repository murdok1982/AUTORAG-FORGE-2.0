import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileUp,
  FolderSearch,
  History,
  RefreshCw,
  RotateCcw,
  Square,
  UploadCloud,
  X,
} from "lucide-react";
import { api } from "../../api/client";
import type { Job } from "../../api/types";
import { useJobs } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/Progress";
import { EmptyState, ErrorState, SkeletonRows } from "../../components/ui/States";
import { useToast } from "../../components/ui/toast-context";
import {
  formatBytes,
  relativeTime,
  stageProgress,
  statusTone,
} from "../../lib/format";

interface UploadItem {
  id: string;
  name: string;
  size: number;
  status: "uploading" | "done" | "duplicate" | "error";
  message?: string;
}

const FORMATS = ["PDF", "EPUB", "DOCX", "TXT", "MD", "HTML", "CSV", "JSON", "XML", "XLSX", "PPTX"];

function StageList({ job }: { job: Job }) {
  return (
    <div className="space-y-1 border-t border-line px-5 py-3">
      {(job.stages ?? []).map((stage) => (
        <div key={stage.id} className="flex items-center gap-2.5">
          <span className="w-24 truncate font-mono text-[9.5px] uppercase tracking-wide text-muted">
            {stage.stage}
          </span>
          <Badge tone={statusTone(stage.status)}>{stage.status}</Badge>
          <span className="flex-1 truncate text-[10.5px] text-muted">
            {stage.error ?? (stage.duration_ms ? `${stage.duration_ms} ms` : "—")}
          </span>
          <span className="font-mono text-[9px] text-[var(--text-dim)]">{stage.version ?? ""}</span>
        </div>
      ))}
    </div>
  );
}

export default function IngestionPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);
  const jobs = useJobs();

  const invalidate = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    void queryClient.invalidateQueries({ queryKey: ["documents"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }, [queryClient]);

  const uploadFiles = useCallback(
    async (files: FileList | File[]) => {
      const list = Array.from(files);
      if (!list.length) return;
      setUploads((current) => [
        ...current,
        ...list.map((file) => ({
          id: `${file.name}-${file.size}-${Math.random()}`,
          name: file.name,
          size: file.size,
          status: "uploading" as const,
        })),
      ]);
      for (const file of list) {
        const itemId = `${file.name}-${file.size}`;
        try {
          const form = new FormData();
          form.append("file", file);
          const result = await api.upload<{
            document: { id: string; title: string };
            duplicate: boolean;
          }>("/ingestion/upload", form);
          setUploads((current) =>
            current.map((item) =>
              item.id.startsWith(itemId)
                ? {
                    ...item,
                    status: result.duplicate ? "duplicate" : "done",
                    message: result.duplicate ? result.document.title : "Encolado",
                  }
                : item,
            ),
          );
          toast.push(
            result.duplicate
              ? `${file.name}: duplicado (ya existe la misma huella)`
              : `${file.name}: encolado para procesamiento`,
            result.duplicate ? "info" : "success",
          );
        } catch (error) {
          setUploads((current) =>
            current.map((item) =>
              item.id.startsWith(itemId)
                ? {
                    ...item,
                    status: "error",
                    message: error instanceof Error ? error.message : "Error de subida",
                  }
                : item,
            ),
          );
          toast.push(
            `${file.name}: ${error instanceof Error ? error.message : "error"}`,
            "error",
          );
        }
      }
      invalidate();
    },
    [invalidate, toast],
  );

  const scan = useMutation({
    mutationFn: () =>
      api.post<{ found: number; queued: number; duplicates: number; errors: unknown[] }>(
        "/ingestion/scan-inbox",
      ),
    onSuccess: (result) => {
      toast.push(
        `Inbox: ${result.queued} encolados, ${result.duplicates} duplicados, ${result.errors.length} errores`,
        result.errors.length ? "info" : "success",
      );
      invalidate();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const cancelJob = useMutation({
    mutationFn: (jobId: string) => api.post<{ job: Job }>(`/jobs/${jobId}/cancel`),
    onSuccess: () => {
      toast.push("Cancelación solicitada; se aplicará en el siguiente checkpoint.", "info");
      invalidate();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const retryJob = useMutation({
    mutationFn: (jobId: string) => api.post<{ job: Job }>(`/jobs/${jobId}/retry`),
    onSuccess: () => {
      toast.push("Job reencolado", "success");
      invalidate();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const reprocess = useMutation({
    mutationFn: (docId: string) => api.post<{ job: Job }>(`/ingestion/${docId}/reprocess`),
    onSuccess: () => {
      toast.push("Documento reencolado para reprocesamiento completo", "success");
      invalidate();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const items = jobs.data?.items ?? [];
  const active = items.filter((job) => job.status === "running" || job.status === "queued");

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="02 · Ingesta"
        title="Centro de ingesta"
        description="Importa documentos con validación de magic bytes, deduplicación por SHA-256 y un pipeline persistente de nueve etapas."
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={<FolderSearch size={14} />}
            loading={scan.isPending}
            onClick={() => scan.mutate()}
          >
            Escanear inbox
          </Button>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[1.35fr_1fr]">
        <div
          role="button"
          tabIndex={0}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
          }}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            void uploadFiles(event.dataTransfer.files);
          }}
          className={`panel flex min-h-[248px] cursor-pointer flex-col items-center justify-center gap-4 border-dashed p-8 text-center transition-all ${
            dragging
              ? "border-[var(--accent-border)] bg-accent-soft"
              : "hover:border-[var(--border-strong)] hover:bg-white/[0.015]"
          }`}
        >
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[var(--accent-border)] bg-accent-soft text-accent">
            <UploadCloud size={24} />
          </div>
          <div>
            <p className="font-display text-base font-semibold text-ink">
              Arrastra documentos o haz clic para seleccionar
            </p>
            <p className="mt-1 text-xs text-muted">
              Importación múltiple · hasta 200 MB por archivo · validación estricta
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-1.5">
            {FORMATS.map((format) => (
              <span
                key={format}
                className="rounded-md border border-line bg-raised px-2 py-0.5 font-mono text-[10px] text-muted"
              >
                {format}
              </span>
            ))}
          </div>
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".pdf,.epub,.docx,.txt,.md,.markdown,.html,.htm,.csv,.json,.xml,.xlsx,.pptx"
            className="hidden"
            onChange={(event) => {
              if (event.target.files) void uploadFiles(event.target.files);
              event.target.value = "";
            }}
          />
          <p className="text-[10.5px] text-[var(--text-dim)]">
            Los archivos se copian de forma inmutable; nunca se ejecuta su contenido.
          </p>
        </div>

        <Panel
          title="Cola de subida"
          subtitle="Sesión actual"
          action={
            uploads.length > 0 ? (
              <Button variant="ghost" size="sm" onClick={() => setUploads([])}>
                Limpiar
              </Button>
            ) : undefined
          }
          padded={false}
        >
          {uploads.length === 0 ? (
            <div className="p-5">
              <EmptyState
                compact
                icon={<FileUp size={17} />}
                title="Sin archivos en esta sesión"
                description="Arrastra documentos para encolarlos. El estado real del procesamiento aparece abajo."
              />
            </div>
          ) : (
            <ul className="max-h-[230px] divide-y divide-line overflow-y-auto">
              {uploads.map((item) => (
                <li key={item.id} className="flex items-center gap-3 px-5 py-2.5">
                  {item.status === "uploading" && (
                    <RefreshCw size={14} className="animate-spin text-info" />
                  )}
                  {item.status === "done" && <CheckCircle2 size={14} className="text-accent" />}
                  {item.status === "duplicate" && <History size={14} className="text-warn" />}
                  {item.status === "error" && (
                    <AlertCircle size={14} className="text-[var(--danger)]" />
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs text-ink">{item.name}</p>
                    <p className="truncate text-[10px] text-muted">
                      {formatBytes(item.size)}
                      {item.message ? ` · ${item.message}` : ""}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label={`Quitar ${item.name}`}
                    className="text-muted hover:text-ink"
                    onClick={() =>
                      setUploads((current) => current.filter((entry) => entry.id !== item.id))
                    }
                  >
                    <X size={13} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="panel p-4">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Activos</p>
          <p className="mt-2 font-display text-2xl text-info">{active.length}</p>
        </div>
        <div className="panel p-4">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Completados</p>
          <p className="mt-2 font-display text-2xl text-accent">
            {items.filter((job) => job.status === "completed").length}
          </p>
        </div>
        <div className="panel p-4">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Con error</p>
          <p className="mt-2 font-display text-2xl text-[var(--danger)]">
            {items.filter((job) => job.status === "failed" || job.status === "dead").length}
          </p>
        </div>
        <div className="panel p-4">
          <p className="text-[10px] uppercase tracking-[0.14em] text-muted">En DLQ</p>
          <p className="mt-2 font-display text-2xl text-warn">
            {jobs.data?.items.reduce((total, job) => total + (job.attempts > job.max_attempts ? 1 : 0), 0) ?? 0}
          </p>
        </div>
      </div>

      <Panel
        title="Trabajos de ingesta"
        subtitle="Progreso por etapas con reintento y cancelación cooperativa"
        action={
          <Button
            variant="ghost"
            size="sm"
            icon={<RefreshCw size={13} />}
            onClick={() => jobs.refetch()}
          >
            Refrescar
          </Button>
        }
        padded={false}
      >
        {jobs.isLoading ? (
          <div className="p-5">
            <SkeletonRows rows={5} />
          </div>
        ) : jobs.isError ? (
          <div className="p-5">
            <ErrorState error={jobs.error} onRetry={() => void jobs.refetch()} />
          </div>
        ) : items.length === 0 ? (
          <div className="p-5">
            <EmptyState
              icon={<UploadCloud size={18} />}
              title="Sin trabajos registrados"
              description="Cuando importes un documento verás aquí cada etapa del pipeline, sus tiempos y sus errores."
            />
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((job) => {
              const progress = stageProgress(job.stages);
              const open = expanded === job.id;
              return (
                <li key={job.id}>
                  <div className="flex flex-wrap items-center gap-3 px-5 py-3">
                    <button
                      type="button"
                      aria-label={open ? "Contraer etapas" : "Expandir etapas"}
                      onClick={() => setExpanded(open ? null : job.id)}
                      className="text-muted hover:text-ink"
                    >
                      {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                    </button>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className="truncate text-xs font-medium text-ink">
                          {job.document_title ?? job.type}
                        </p>
                        <Badge tone={statusTone(job.status)} dot>
                          {job.status}
                        </Badge>
                      </div>
                      <p className="truncate font-mono text-[10px] text-muted">
                        {job.id} · intento {job.attempts}/{job.max_attempts} ·{" "}
                        {relativeTime(job.created_at)}
                      </p>
                    </div>
                    <div className="w-28">
                      <Progress value={progress.ratio} tone={progress.done ? "accent" : "info"} />
                      <p className="mt-1 text-right font-mono text-[9.5px] text-muted">
                        {progress.done}/{progress.total} etapas
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {(job.status === "queued" || job.status === "running") && (
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={<Square size={12} />}
                          onClick={() => cancelJob.mutate(job.id)}
                          loading={cancelJob.isPending && cancelJob.variables === job.id}
                        >
                          Cancelar
                        </Button>
                      )}
                      {(job.status === "failed" || job.status === "dead") && (
                        <Button
                          size="sm"
                          variant="secondary"
                          icon={<RotateCcw size={12} />}
                          onClick={() => retryJob.mutate(job.id)}
                          loading={retryJob.isPending && retryJob.variables === job.id}
                        >
                          Reintentar
                        </Button>
                      )}
                      {job.doc_id && (
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={<RefreshCw size={12} />}
                          onClick={() => reprocess.mutate(job.doc_id as string)}
                          loading={reprocess.isPending && reprocess.variables === job.doc_id}
                        >
                          Reprocesar
                        </Button>
                      )}
                      {job.doc_id && (
                        <Link
                          to={`/library/${job.doc_id}`}
                          className="rounded-lg px-2 py-1 text-[11px] text-accent hover:bg-accent-soft"
                        >
                          Ver ficha
                        </Link>
                      )}
                    </div>
                  </div>
                  {job.error && (
                    <div className="mx-5 mb-2 rounded-lg border border-[rgba(255,107,107,0.25)] bg-[rgba(255,107,107,0.06)] px-3 py-1.5 text-[10.5px] text-[var(--danger)]">
                      {job.error}
                    </div>
                  )}
                  {open && <StageList job={job} />}
                </li>
              );
            })}
          </ul>
        )}
      </Panel>
    </div>
  );
}
