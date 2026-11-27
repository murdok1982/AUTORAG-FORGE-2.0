import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Archive,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  FileClock,
  Gauge,
  KeyRound,
  Layers,
  Loader2,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  Wrench,
} from "lucide-react";
import { api, download, getSession, loginAdmin, logoutAdmin } from "../../api/client";
import type { SessionStatus } from "../../api/client";
import type { BackupManifest } from "../../api/types";
import {
  useBackups,
  useHealth,
  useIntegrity,
  useLogs,
  useModels,
  useResources,
  useSecurity,
  useSettings,
} from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input, Select, Toggle } from "../../components/ui/Fields";
import { Modal } from "../../components/ui/Modal";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { Progress } from "../../components/ui/Progress";
import { ErrorState, SkeletonRows } from "../../components/ui/States";
import { useToast } from "../../components/ui/toast-context";
import {
  formatBytes,
  formatDate,
  percent,
  statusTone,
} from "../../lib/format";

function statusLabel(status: string | undefined): string {
  if (!status) return "desconocido";
  return status;
}

export default function SystemPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const health = useHealth();
  const settings = useSettings();
  const models = useModels();
  const resources = useResources();
  const security = useSecurity();
  const logs = useLogs(250);
  const backups = useBackups();
  const integrity = useIntegrity();
  const [token, setToken] = useState("");
  const [session, setSession] = useState<SessionStatus | null>(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [profile, setProfile] = useState("BALANCED");
  const [chatModel, setChatModel] = useState("");
  const [embedModel, setEmbedModel] = useState("");
  const [vlmModel, setVlmModel] = useState("");
  const [rerankModel, setRerankModel] = useState("");
  const [ragTopK, setRagTopK] = useState(8);
  const [ocrEnabled, setOcrEnabled] = useState(true);
  const [vlmEnabled, setVlmEnabled] = useState("auto");
  const [restoreBackup, setRestoreBackup] = useState<BackupManifest | null>(null);
  const [restoreTarget, setRestoreTarget] = useState("");
  const [restoreReport, setRestoreReport] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    let active = true;
    getSession()
      .then((value) => {
        if (active) setSession(value);
      })
      .catch(() => {
        if (active) setSession(null);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleLogin() {
    setAuthBusy(true);
    try {
      await loginAdmin(token.trim());
      setToken("");
      setSession(await getSession());
      toast.push("Sesión administrativa iniciada (cookie HttpOnly)", "success");
      await queryClient.invalidateQueries();
    } catch (error) {
      toast.push(error instanceof Error ? error.message : "No se pudo iniciar sesión", "error");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogout() {
    setAuthBusy(true);
    try {
      await logoutAdmin();
      setSession(await getSession());
      toast.push("Sesión revocada", "info");
    } catch (error) {
      toast.push(error instanceof Error ? error.message : "No se pudo cerrar sesión", "error");
    } finally {
      setAuthBusy(false);
    }
  }

  useEffect(() => {
    const effective = settings.data?.effective;
    if (!effective) return;
    setProfile(effective.resource_profile);
    setChatModel(effective.chat_model);
    setEmbedModel(effective.embed_model);
    setVlmModel(effective.vlm_model);
    setRerankModel(effective.rerank_model);
    setRagTopK(effective.rag_top_k);
    setOcrEnabled(effective.ocr_enabled);
    setVlmEnabled(effective.vlm_enabled);
  }, [settings.data]);

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["health"] });
    void queryClient.invalidateQueries({ queryKey: ["settings"] });
    void queryClient.invalidateQueries({ queryKey: ["models"] });
    void queryClient.invalidateQueries({ queryKey: ["resources"] });
    void queryClient.invalidateQueries({ queryKey: ["logs"] });
    void queryClient.invalidateQueries({ queryKey: ["backups"] });
    void queryClient.invalidateQueries({ queryKey: ["integrity"] });
  };

  const saveSettings = useMutation({
    mutationFn: () =>
      api.patch<{ applied: Record<string, unknown>; reindex_required: boolean; message?: string }>(
        "/settings",
        {
          resource_profile: profile,
          rag_top_k: ragTopK,
          ocr_enabled: ocrEnabled,
          vlm_enabled: vlmEnabled,
          ...(chatModel ? { chat_model: chatModel } : {}),
          ...(embedModel ? { embed_model: embedModel } : {}),
          ...(vlmModel ? { vlm_model: vlmModel } : {}),
          ...(rerankModel ? { rerank_model: rerankModel } : {}),
        },
      ),
    onSuccess: (result) => {
      toast.push(
        result.reindex_required
          ? result.message ?? "Configuración guardada; requiere reindexado"
          : "Configuración aplicada y validada",
        result.reindex_required ? "info" : "success",
      );
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const refreshModels = useMutation({
    mutationFn: () => api.post<Record<string, unknown>>("/settings/models/refresh"),
    onSuccess: (result) => {
      toast.push(
        `Modelos refrescados: ${(result.models as string[] | undefined)?.length ?? 0} instalados`,
        "success",
      );
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const reloadEmbeddings = useMutation({
    mutationFn: () =>
      api.post<{ current: string; reindex_required: boolean }>("/settings/embeddings/reload"),
    onSuccess: (result) => {
      toast.push(
        result.reindex_required
          ? `Embeddings cambiados a ${result.current}; reindexa el corpus`
          : `Embeddings recargados: ${result.current}`,
        result.reindex_required ? "info" : "success",
      );
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const reconcile = useMutation({
    mutationFn: () => api.post<Record<string, unknown>>("/maintenance/reconcile"),
    onSuccess: (result) => {
      toast.push(
        result.consistent
          ? "Índices consistentes (SQLite/FTS/Qdrant)"
          : "Reconciliación ejecutada; revisa el informe",
        result.consistent ? "success" : "info",
      );
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const reindex = useMutation({
    mutationFn: () =>
      api.post<{ documents: number; vectors: number }>("/maintenance/reindex", {
        limit_documents: 50,
      }),
    onSuccess: (result) => {
      toast.push(`Reindexado: ${result.documents} documentos, ${result.vectors} vectores`, "success");
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const rebuildGraph = useMutation({
    mutationFn: () => api.post<Record<string, unknown>>("/maintenance/rebuild-graph"),
    onSuccess: () => {
      toast.push("Grafo y comunidades reconstruidos", "success");
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const backup = useMutation({
    mutationFn: () => api.post<BackupManifest>("/maintenance/backup", { verify: true }),
    onSuccess: (result) => {
      toast.push(
        `Backup ${result.backup_id} creado y verificado (${formatBytes(result.total_bytes)})`,
        "success",
      );
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const vacuum = useMutation({
    mutationFn: () => api.post<Record<string, number>>("/maintenance/vacuum"),
    onSuccess: () => {
      toast.push("SQLite compactado con VACUUM", "success");
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const restore = useMutation({
    mutationFn: () =>
      api.post<Record<string, unknown>>("/maintenance/restore", {
        backup_id: restoreBackup?.backup_id,
        target_dir: restoreTarget || undefined,
      }),
    onSuccess: (result) => {
      setRestoreReport(result);
      toast.push("Restauración aislada verificada", "success");
      invalidateAll();
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const data = health.data;
  const effective = settings.data?.effective;
  const installed = models.data?.installed ?? [];
  const engineEntries = Object.entries(data?.engines ?? {});
  const ramRatio =
    resources.data && resources.data.ram_total_mb
      ? (resources.data.ram_total_mb - resources.data.ram_available_mb) /
        resources.data.ram_total_mb
      : 0;
  const diskRatio =
    resources.data && resources.data.disk_total_gb
      ? (resources.data.disk_total_gb - resources.data.disk_free_gb) /
        resources.data.disk_total_gb
      : 0;

  const modelOptions = (role: string, current: string) => {
    const values = installed.map((model) => model.name);
    if (current && !values.includes(current)) values.unshift(current);
    return values.map((name) => (
      <option key={`${role}-${name}`} value={name}>
        {name}
      </option>
    ));
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="08 · Control"
        title="System Control"
        description="Estado de motores, recursos locales, modelos, mantenimiento, integridad y backups. Las acciones administrativas respetan el token configurado."
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              icon={<RefreshCw size={13} />}
              onClick={() => {
                invalidateAll();
                toast.push("Estado refrescado", "info");
              }}
            >
              Refrescar
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={<Download size={13} />}
              onClick={() => {
                void download(
                  "/system/export-diagnostics",
                  `autorag-diagnostics-${Date.now()}.zip`,
                ).catch((error: Error) => toast.push(error.message, "error"));
              }}
            >
              Diagnóstico
            </Button>
          </>
        }
      />

      {health.isLoading ? (
        <div className="panel p-5">
          <SkeletonRows rows={6} />
        </div>
      ) : health.isError ? (
        <ErrorState error={health.error} onRetry={() => void health.refetch()} />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <div className="panel p-4">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Estado</p>
              <p className="mt-2 flex items-center gap-2 font-display text-xl font-semibold text-ink">
                <span
                  className={`h-2 w-2 rounded-full ${
                    data?.status === "ok" ? "bg-accent" : "bg-warn"
                  }`}
                />
                {data?.status}
              </p>
              <p className="mt-1 text-[10px] text-muted">
                uptime {Math.round((data?.uptime_s ?? 0) / 60)} min · v{data?.version}
              </p>
            </div>
            <div className="panel p-4">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Embeddings</p>
              <p className="mt-2 truncate font-mono text-sm text-ink">
                {data?.embeddings.backend}
              </p>
              <p className="mt-1 truncate text-[10px] text-muted">{data?.embeddings.version}</p>
            </div>
            <div className="panel p-4">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Documentos</p>
              <p className="mt-2 font-display text-xl font-semibold text-ink">
                {data?.counts.documents ?? 0}
              </p>
              <p className="mt-1 text-[10px] text-muted">{data?.counts.chunks ?? 0} chunks</p>
            </div>
            <div className="panel p-4">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Outbox / DLQ</p>
              <p className="mt-2 font-display text-xl font-semibold text-ink">
                {data?.outbox.pending_total ?? 0}
              </p>
              <p className="mt-1 text-[10px] text-muted">{data?.dead_letters ?? 0} en dead-letter</p>
            </div>
          </div>

          <div className="grid gap-4 xl:grid-cols-3">
            <Panel title="Motores" subtitle="Capacidades detectadas" padded={false}>
              <ul className="divide-y divide-line">
                {engineEntries.map(([name, engine]) => (
                  <li key={name} className="flex items-center justify-between gap-3 px-5 py-2.5">
                    <div className="min-w-0">
                      <p className="text-xs font-medium capitalize text-ink">{name}</p>
                      <p className="truncate font-mono text-[9.5px] text-muted">
                        {String(
                          (engine as Record<string, unknown>).error ??
                            (engine as Record<string, unknown>).path ??
                            (Array.isArray((engine as Record<string, unknown>).models)
                              ? (
                                  (engine as Record<string, unknown>).models as string[]
                                ).slice(0, 2).join(", ")
                              : ""),
                        ) || "—"}
                      </p>
                    </div>
                    <Badge tone={statusTone(String(engine.status))} dot>
                      {statusLabel(String(engine.status))}
                    </Badge>
                  </li>
                ))}
              </ul>
            </Panel>

            <Panel title="Recursos" subtitle="Hardware local" className="xl:col-span-2">
              {resources.isLoading ? (
                <SkeletonRows rows={4} />
              ) : resources.isError ? (
                <ErrorState error={resources.error} onRetry={() => void resources.refetch()} compact />
              ) : resources.data ? (
                <div className="grid gap-5 sm:grid-cols-2">
                  <div className="space-y-4">
                    <Progress
                      value={ramRatio}
                      tone={ramRatio > 0.85 ? "danger" : "accent"}
                      label={`RAM · ${formatBytes(resources.data.ram_available_mb * 1024 * 1024)} libres de ${formatBytes(resources.data.ram_total_mb * 1024 * 1024)}`}
                    />
                    <Progress
                      value={diskRatio}
                      tone={diskRatio > 0.9 ? "danger" : "info"}
                      label={`Disco · ${resources.data.disk_free_gb.toFixed(1)} GB libres`}
                    />
                    <div className="grid grid-cols-3 gap-2 text-[10.5px]">
                      <div className="panel-soft p-2">
                        <p className="text-muted">CPU</p>
                        <p className="font-mono text-ink">{resources.data.cpu_count}</p>
                      </div>
                      <div className="panel-soft p-2">
                        <p className="text-muted">Load 1m</p>
                        <p className="font-mono text-ink">{resources.data.load_1m}</p>
                      </div>
                      <div className="panel-soft p-2">
                        <p className="text-muted">Perfil</p>
                        <p className="font-mono text-ink">{resources.data.profile}</p>
                      </div>
                    </div>
                    {resources.data.backpressure && (
                      <p className="flex items-center gap-1.5 text-[10.5px] text-warn">
                        <TriangleAlert size={12} /> {resources.data.backpressure}
                      </p>
                    )}
                  </div>
                  <div className="space-y-2">
                    <p className="text-[10px] uppercase tracking-[0.14em] text-muted">
                      GPU / VRAM
                    </p>
                    <p className="text-[11px] text-ink">
                      {resources.data.vram_detectable
                        ? `${resources.data.vram_mb ?? 0} MB`
                        : "VRAM no detectable en esta plataforma"}
                    </p>
                    <p className="text-[10.5px] text-muted">
                      {resources.data.gpu_names.length
                        ? resources.data.gpu_names.join(" · ")
                        : "Sin GPU dedicada detectada; perfiles CPU activos."}
                    </p>
                    <p className="mt-2 text-[10px] uppercase tracking-[0.14em] text-muted">
                      Modelos cargados
                    </p>
                    {(resources.data.running_models ?? []).length === 0 ? (
                      <p className="text-[10.5px] text-muted">Ninguno (Ollama no disponible o sin modelos cargados).</p>
                    ) : (
                      (resources.data.running_models ?? []).map((model) => (
                        <p key={model.name} className="truncate font-mono text-[10px] text-ink">
                          {model.name} · {formatBytes(model.size_vram || model.size)}
                        </p>
                      ))
                    )}
                  </div>
                </div>
              ) : null}
            </Panel>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Panel
              title="Modelos y configuración"
              subtitle="Validación antes de aplicar"
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<RefreshCw size={12} />}
                  loading={refreshModels.isPending}
                  onClick={() => refreshModels.mutate()}
                >
                  Descubrir
                </Button>
              }
            >
              {settings.isLoading ? (
                <SkeletonRows rows={6} />
              ) : settings.isError ? (
                <ErrorState error={settings.error} onRetry={() => void settings.refetch()} compact />
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between rounded-lg border border-line bg-white/[0.015] px-3 py-2">
                    <div>
                      <p className="text-[11px] text-ink">
                        Ollama {models.data?.ollama.available ? "disponible" : "no disponible"}
                      </p>
                      <p className="font-mono text-[9.5px] text-muted">
                        {models.data?.ollama.base_url ?? "—"}
                      </p>
                    </div>
                    <Badge tone={models.data?.ollama.available ? "success" : "warning"} dot>
                      {models.data?.ollama.available ? "ok" : "degradado"}
                    </Badge>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Select
                      label="Modelo de chat"
                      value={chatModel}
                      onChange={(event) => setChatModel(event.target.value)}
                      disabled={!models.data?.ollama.available}
                    >
                      {modelOptions("chat", chatModel)}
                    </Select>
                    <Select
                      label="Embeddings"
                      value={embedModel}
                      onChange={(event) => setEmbedModel(event.target.value)}
                      disabled={!models.data?.ollama.available}
                    >
                      {modelOptions("embed", embedModel)}
                    </Select>
                    <Select
                      label="Visión (VLM)"
                      value={vlmModel}
                      onChange={(event) => setVlmModel(event.target.value)}
                      disabled={!models.data?.ollama.available}
                    >
                      {modelOptions("vlm", vlmModel)}
                    </Select>
                    <Select
                      label="Reranker"
                      value={rerankModel}
                      onChange={(event) => setRerankModel(event.target.value)}
                      disabled={!models.data?.ollama.available}
                    >
                      {modelOptions("rerank", rerankModel)}
                    </Select>
                    <Select
                      label="Perfil de recursos"
                      value={profile}
                      onChange={(event) => setProfile(event.target.value)}
                    >
                      {(settings.data?.profiles ?? ["ECO", "BALANCED", "PERFORMANCE", "MANUAL"]).map(
                        (value) => (
                          <option key={value} value={value}>
                            {value}
                          </option>
                        ),
                      )}
                    </Select>
                    <Input
                      label="Top-K de recuperación"
                      type="number"
                      min={1}
                      max={50}
                      value={ragTopK}
                      onChange={(event) => setRagTopK(Number(event.target.value))}
                    />
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Toggle
                      label="OCR selectivo"
                      description="RapidOCR solo en páginas sin texto"
                      checked={ocrEnabled}
                      onChange={setOcrEnabled}
                    />
                    <Select
                      label="Visión"
                      value={vlmEnabled}
                      onChange={(event) => setVlmEnabled(event.target.value)}
                    >
                      <option value="auto">Auto</option>
                      <option value="true">Activada</option>
                      <option value="false">Desactivada</option>
                    </Select>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
                    <Button
                      variant="primary"
                      size="sm"
                      icon={<Save size={13} />}
                      loading={saveSettings.isPending}
                      onClick={() => saveSettings.mutate()}
                    >
                      Guardar configuración
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      icon={<Sparkles size={13} />}
                      loading={reloadEmbeddings.isPending}
                      onClick={() => reloadEmbeddings.mutate()}
                    >
                      Recargar embeddings
                    </Button>
                  </div>
                  {effective && (
                    <p className="text-[9.5px] leading-relaxed text-muted">
                      Límites activos: {settings.data?.limits.max_concurrent_jobs} jobs ·{" "}
                      {settings.data?.limits.max_concurrent_llm_calls} llamadas LLM · batch{" "}
                      {settings.data?.limits.max_embedding_batch_size} · lease{" "}
                      {settings.data?.limits.job_lease_seconds}s
                    </p>
                  )}
                </div>
              )}
            </Panel>

            <Panel title="Mantenimiento" subtitle="Operaciones administrativas auditadas">
              <div className="grid gap-2 sm:grid-cols-2">
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<RefreshCw size={13} />}
                  loading={reconcile.isPending}
                  onClick={() => reconcile.mutate()}
                >
                  Reconciliar índices
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<Layers size={13} />}
                  loading={reindex.isPending}
                  onClick={() => reindex.mutate()}
                >
                  Reindexar corpus
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<Cpu size={13} />}
                  loading={rebuildGraph.isPending}
                  onClick={() => rebuildGraph.mutate()}
                >
                  Reconstruir grafo
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  icon={<Archive size={13} />}
                  loading={backup.isPending}
                  onClick={() => backup.mutate()}
                >
                  Crear backup
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  icon={<Wrench size={13} />}
                  loading={vacuum.isPending}
                  onClick={() => vacuum.mutate()}
                >
                  Compactar SQLite
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  icon={<Activity size={13} />}
                  onClick={() => void health.refetch()}
                >
                  Comprobar salud
                </Button>
              </div>
              <div className="mt-4">
                <p className="mb-1.5 flex items-center gap-1 text-[9.5px] uppercase tracking-[0.14em] text-muted">
                  <ShieldCheck size={11} /> Integridad
                </p>
                {integrity.isLoading ? (
                  <SkeletonRows rows={2} />
                ) : integrity.data ? (
                  <div className="space-y-1.5 rounded-lg border border-line bg-white/[0.015] p-3 text-[10.5px]">
                    <div className="flex items-center justify-between">
                      <span className="text-muted">Consistencia global</span>
                      <Badge tone={integrity.data.consistent ? "success" : "warning"} dot>
                        {integrity.data.consistent ? "consistente" : "revisar"}
                      </Badge>
                    </div>
                    <p className="text-muted">
                      SQLite {integrity.data.chunks_sqlite} · FTS {integrity.data.chunks_fts} · Qdrant{" "}
                      {integrity.data.chunks_qdrant}
                    </p>
                    <p className="text-muted">
                      Documentos READY sin chunks: {integrity.data.documents_ready_without_chunks}
                    </p>
                    <p className="font-mono text-[9px] text-[var(--text-dim)]">
                      {formatDate(integrity.data.timestamp)}
                    </p>
                  </div>
                ) : (
                  <p className="text-[10.5px] text-muted">No se pudo consultar la integridad.</p>
                )}
              </div>
            </Panel>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Panel
              title="Backups"
              subtitle="Snapshots consistentes con manifiesto SHA-256"
              padded={false}
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<Archive size={12} />}
                  loading={backup.isPending}
                  onClick={() => backup.mutate()}
                >
                  Nuevo
                </Button>
              }
            >
              {backups.isLoading ? (
                <div className="p-5">
                  <SkeletonRows rows={4} />
                </div>
              ) : backups.isError ? (
                <div className="p-5">
                  <ErrorState error={backups.error} onRetry={() => void backups.refetch()} compact />
                </div>
              ) : (backups.data?.items.length ?? 0) === 0 ? (
                <div className="p-5 text-xs text-muted">
                  Sin backups todavía. Crea uno antes de operaciones de riesgo.
                </div>
              ) : (
                <ul className="max-h-[330px] divide-y divide-line overflow-y-auto">
                  {(backups.data?.items ?? []).map((item) => (
                    <li key={item.backup_id} className="px-5 py-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate font-mono text-[11px] text-ink">
                            {item.backup_id}
                          </p>
                          <p className="text-[9.5px] text-muted">
                            {formatDate(item.created_at)} · {formatBytes(item.total_bytes)} ·{" "}
                            {item.counts.documents} docs
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge
                            tone={item.verification?.valid === false ? "danger" : "success"}
                            dot
                          >
                            {item.verification?.valid === false ? "inválido" : "verificado"}
                          </Badge>
                          <Button
                            size="sm"
                            variant="ghost"
                            icon={<RotateCcw size={11} />}
                            onClick={() => {
                              setRestoreBackup(item);
                              setRestoreTarget(`restore-${item.backup_id}`);
                              setRestoreReport(null);
                            }}
                          >
                            Restaurar
                          </Button>
                        </div>
                      </div>
                      {item.verification?.problems && item.verification.problems.length > 0 && (
                        <p className="mt-1 text-[9.5px] text-[var(--danger)]">
                          {item.verification.problems.join(" · ")}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel
              title="Logs"
              subtitle="Redactados · sin contenido documental completo"
              padded={false}
              action={
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<RefreshCw size={12} />}
                  onClick={() => void logs.refetch()}
                >
                  Refrescar
                </Button>
              }
            >
              <div className="max-h-[330px] overflow-y-auto bg-[var(--bg-deep)] p-3">
                {logs.isLoading ? (
                  <SkeletonRows rows={6} />
                ) : (
                  <pre className="whitespace-pre-wrap break-all font-mono text-[9.5px] leading-relaxed text-[#9fb5aa]">
                    {(logs.data?.lines ?? []).slice(-160).join("\n") || "Sin logs disponibles."}
                  </pre>
                )}
              </div>
            </Panel>
          </div>

          <Panel
            title="Acceso administrativo"
            subtitle="Sesión local con cookie HttpOnly, CSRF y revocación"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <Input
                label={session?.authenticated ? "Sesión activa" : "Token de administración"}
                type="password"
                placeholder={
                  session?.authenticated
                    ? "Sesión autenticada"
                    : "Se intercambia por una cookie HttpOnly"
                }
                value={token}
                onChange={(event) => setToken(event.target.value)}
                leading={<KeyRound size={13} />}
                hint="POST /session/login"
                className="flex-1"
                disabled={Boolean(session?.authenticated)}
              />
              <div className="flex gap-2 pb-0.5">
                {session?.authenticated ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    icon={<ShieldCheck size={13} />}
                    loading={authBusy}
                    onClick={() => void handleLogout()}
                  >
                    Cerrar sesión
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    icon={<KeyRound size={13} />}
                    loading={authBusy}
                    disabled={Boolean(session?.token_required) && !token.trim()}
                    onClick={() => void handleLogin()}
                  >
                    Iniciar sesión
                  </Button>
                )}
              </div>
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Sesión</p>
                <p className="mt-1 text-[11px] text-ink">
                  {session?.authenticated
                    ? `Activa hasta ${formatDate(session.expires_at)}`
                    : session?.token_required
                      ? "Token requerido por configuración"
                      : "Modo local sin token"}
                </p>
              </div>
              <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                <p className="text-[10px] uppercase tracking-[0.14em] text-muted">CSRF</p>
                <p className="mt-1 text-[11px] text-ink">
                  Cabecera <code>X-CSRF-Token</code> en operaciones mutantes
                </p>
              </div>
            </div>
            <div className="mt-3 flex items-start gap-2 rounded-lg border border-line bg-white/[0.015] p-3">
              <Database size={14} className="mt-0.5 shrink-0 text-muted" />
              <p className="text-[10.5px] leading-relaxed text-muted">
                El token nunca se guarda en <code>localStorage</code>: se canjea por una cookie
                HttpOnly + SameSite=Strict. Los diagnósticos exportados sustituyen secretos por
                asteriscos y las sesiones pueden revocarse de forma inmediata.
              </p>
            </div>
          </Panel>

          <Panel
            title="Postura de seguridad"
            subtitle="Límites de peticiones, sesiones y aislamiento de documentos"
          >
            {security.isLoading ? (
              <SkeletonRows rows={3} />
            ) : security.isError ? (
              <ErrorState error={security.error} compact onRetry={() => void security.refetch()} />
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Rate limit</p>
                  <p className="mt-1 font-mono text-lg text-ink">
                    {security.data?.rate_limit.buckets ?? 0}
                    <span className="ml-1 text-[10px] text-muted">
                      / {security.data?.rate_limit.max_keys ?? 0} claves
                    </span>
                  </p>
                  <p className="text-[10px] text-muted">
                    {security.data?.rate_limit.rejected ?? 0} rechazos ·{" "}
                    {security.data?.rate_limit.evictions ?? 0} expulsiones
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Sesiones</p>
                  <p className="mt-1 font-mono text-lg text-ink">
                    {security.data?.sessions.active ?? 0}
                  </p>
                  <p className="text-[10px] text-muted">
                    {security.data?.sessions.revoked ?? 0} revocadas de{" "}
                    {security.data?.sessions.total ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Sandbox</p>
                  <p className="mt-1 text-[11px] text-ink">
                    {security.data?.parser_sandbox.enabled ? "Activo" : "Desactivado"}
                  </p>
                  <p className="text-[10px] text-muted">
                    {security.data?.parser_sandbox.memory_limit_mb ?? 0} MB ·{" "}
                    {security.data?.parser_sandbox.timeout_seconds ?? 0}s
                  </p>
                </div>
                <div className="rounded-lg border border-line bg-white/[0.015] p-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted">Enlace</p>
                  <p className="mt-1 text-[11px] text-ink">
                    {security.data?.bind.loopback_only ? "Solo loopback" : "Expuesto"}
                  </p>
                  <p className="text-[10px] text-muted">
                    {security.data?.auth.token_configured ? "Token configurado" : "Modo local"}
                  </p>
                </div>
              </div>
            )}
          </Panel>

          <div className="panel flex flex-col items-start justify-between gap-2 p-4 sm:flex-row sm:items-center">
            <p className="flex items-center gap-2 text-[10.5px] text-muted">
              <Gauge size={13} />
              Cobertura RAG y benchmarks disponibles en el laboratorio de evaluación.
            </p>
            <Badge tone="info">
              {percent((data?.embeddings?.dim ?? 0) > 0 ? 1 : 0)} local
            </Badge>
          </div>
        </>
      )}

      <Modal
        open={Boolean(restoreBackup)}
        onClose={() => {
          setRestoreBackup(null);
          setRestoreReport(null);
        }}
        title="Restauración aislada"
        footer={
          <>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setRestoreBackup(null);
                setRestoreReport(null);
              }}
            >
              Cerrar
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={restore.isPending}
              onClick={() => restore.mutate()}
            >
              Restaurar en directorio aislado
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <p className="text-[11.5px] leading-relaxed text-muted">
            Se copiarán SQLite, documentos, assets y el snapshot lógico de Qdrant a{" "}
            <code>storage/backups/restore/</code>. La instalación activa no se modifica.
          </p>
          <p className="font-mono text-[10.5px] text-ink">{restoreBackup?.backup_id}</p>
          <Input
            label="Nombre del directorio destino"
            value={restoreTarget}
            onChange={(event) => setRestoreTarget(event.target.value)}
            hint="sin rutas"
          />
          {restoreReport && (
            <pre className="max-h-48 overflow-auto rounded-lg border border-line bg-[var(--bg-deep)] p-3 font-mono text-[9.5px] text-accent">
              {JSON.stringify(restoreReport, null, 2)}
            </pre>
          )}
        </div>
      </Modal>

      {settings.isFetching && (
        <div className="fixed bottom-4 left-4 flex items-center gap-2 rounded-lg border border-line bg-raised px-3 py-2 text-[10.5px] text-muted">
          <Loader2 size={12} className="animate-spin" /> Sincronizando configuración…
        </div>
      )}
      {!settings.isLoading && effective && (
        <p className="flex items-center gap-1.5 text-[10px] text-[var(--text-dim)]">
          <CheckCircle2 size={11} /> Cambios validados en servidor; nunca se cambia de modelo en
          silencio.
        </p>
      )}
      <p className="flex items-center gap-1.5 text-[10px] text-[var(--text-dim)]">
        <FileClock size={11} /> Auditoría local activa · sin telemetría externa
      </p>
    </div>
  );
}
