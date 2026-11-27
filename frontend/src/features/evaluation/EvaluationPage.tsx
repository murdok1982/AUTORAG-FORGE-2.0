import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  BarChart3,
  ClipboardCheck,
  FlaskConical,
  GitCompareArrows,
  Play,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { api } from "../../api/client";
import type { Evaluation } from "../../api/types";
import {
  useDocuments,
  useEvaluation,
  useEvaluations,
} from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input, Select, Toggle } from "../../components/ui/Fields";
import { PageHeader } from "../../components/ui/PageHeader";
import { Panel } from "../../components/ui/Panel";
import { EmptyState, ErrorState, SkeletonRows } from "../../components/ui/States";
import { useToast } from "../../components/ui/toast-context";
import { formatDate, percent } from "../../lib/format";

const METRIC_LABELS: Record<string, string> = {
  recall_at_k: "Recall@K",
  precision_at_k: "Precision@K",
  mrr: "MRR",
  ndcg_at_k: "nDCG@K",
  citation_accuracy: "Citas válidas",
  queries: "Consultas",
};

function MetricGrid({ metrics }: { metrics: Record<string, number | undefined> }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {Object.entries(metrics)
        .filter(([key]) => key in METRIC_LABELS)
        .map(([key, value]) => (
          <div key={key} className="panel-soft p-3">
            <p className="text-[9.5px] uppercase tracking-[0.12em] text-muted">
              {METRIC_LABELS[key] ?? key}
            </p>
            <p className="mt-1 font-display text-lg font-semibold text-ink">
              {key === "queries" ? value : value !== undefined ? value.toFixed(3) : "—"}
            </p>
          </div>
        ))}
    </div>
  );
}

export default function EvaluationPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const documents = useDocuments({ status: "READY", page_size: 100 });
  const evaluations = useEvaluations();
  const [docId, setDocId] = useState("");
  const [limit, setLimit] = useState(8);
  const [name, setName] = useState("benchmark-local");
  const [topK, setTopK] = useState(8);
  const [generateAnswers, setGenerateAnswers] = useState(true);
  const [dataset, setDataset] = useState<Array<{ query: string; relevant_chunk_ids: string[] }>>(
    [],
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [compareId, setCompareId] = useState("");
  const detail = useEvaluation(selectedId);

  useEffect(() => {
    if (!docId && documents.data?.items[0]) setDocId(documents.data.items[0].id);
  }, [docId, documents.data]);

  const synthetic = useMutation({
    mutationFn: () =>
      api.post<{ items: Array<{ query: string; relevant_chunk_ids: string[] }> }>(
        "/evaluation/synthetic",
        { doc_id: docId, limit },
      ),
    onSuccess: (result) => {
      setDataset(result.items);
      toast.push(`Dataset sintético: ${result.items.length} consultas`, "success");
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const run = useMutation({
    mutationFn: () =>
      api.post<Evaluation>("/evaluation/run", {
        name,
        dataset,
        top_k: topK,
        generate_answers: generateAnswers,
      }),
    onSuccess: (result) => {
      toast.push(`Evaluación completada: ${result.id}`, "success");
      setSelectedId(result.id);
      void queryClient.invalidateQueries({ queryKey: ["evaluations"] });
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const items = evaluations.data?.items ?? [];
  const selected = detail.data;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="07 · Evaluación"
        title="Laboratorio RAG"
        description="Benchmarks reproducibles de recuperación y calidad de citas. Los datasets sintéticos se generan desde chunks reales y pueden compararse entre ejecuciones."
        actions={
          <>
            <Badge tone="accent">{items.length} ejecuciones</Badge>
            <Button
              variant="secondary"
              size="sm"
              icon={<RefreshCw size={13} />}
              onClick={() => void evaluations.refetch()}
            >
              Refrescar
            </Button>
          </>
        }
      />

      <div className="grid gap-4 xl:grid-cols-[1fr_1.25fr]">
        <Panel title="Nueva evaluación" subtitle="Dataset sintético o importado">
          <div className="space-y-3">
            <Select
              label="Documento base"
              value={docId}
              onChange={(event) => setDocId(event.target.value)}
            >
              {(documents.data?.items ?? []).map((document) => (
                <option key={document.id} value={document.id}>
                  {document.title}
                </option>
              ))}
            </Select>
            <div className="grid grid-cols-2 gap-2">
              <Input
                label="Consultas"
                type="number"
                min={1}
                max={50}
                value={limit}
                onChange={(event) => setLimit(Number(event.target.value))}
              />
              <Input
                label="Top-K"
                type="number"
                min={1}
                max={50}
                value={topK}
                onChange={(event) => setTopK(Number(event.target.value))}
              />
            </div>
            <Input
              label="Nombre del benchmark"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Toggle
              label="Generar respuestas y validar citas"
              description="Añade citation_accuracy a las métricas"
              checked={generateAnswers}
              onChange={setGenerateAnswers}
            />
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                icon={<Sparkles size={13} />}
                loading={synthetic.isPending}
                disabled={!docId}
                onClick={() => synthetic.mutate()}
              >
                Generar dataset
              </Button>
              <Button
                variant="primary"
                size="sm"
                icon={<Play size={13} />}
                loading={run.isPending}
                disabled={dataset.length === 0}
                onClick={() => run.mutate()}
              >
                Ejecutar benchmark
              </Button>
            </div>
            {dataset.length > 0 && (
              <div className="max-h-40 overflow-y-auto rounded-lg border border-line bg-white/[0.015] p-2">
                {dataset.slice(0, 12).map((item, index) => (
                  <p
                    key={`${item.query}-${index}`}
                    className="truncate border-b border-line/50 py-1 text-[10px] text-muted last:border-0"
                  >
                    {index + 1}. {item.query}
                  </p>
                ))}
              </div>
            )}
            <p className="text-[9.5px] leading-relaxed text-[var(--text-muted)]">
              Métricas calculadas por fórmula (recall, precision, MRR, nDCG). La calidad
              semántica depende del modelo de embeddings activo; se declara en cada informe.
            </p>
          </div>
        </Panel>

        <Panel
          title="Ejecuciones"
          subtitle="Historial comparable"
          padded={false}
          action={
            <Select
              aria-label="Comparar con"
              value={compareId}
              onChange={(event) => setCompareId(event.target.value)}
              className="w-44"
            >
              <option value="">Comparar…</option>
              {items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </Select>
          }
        >
          {evaluations.isLoading ? (
            <div className="p-5">
              <SkeletonRows rows={5} />
            </div>
          ) : items.length === 0 ? (
            <div className="p-5">
              <EmptyState
                compact
                icon={<FlaskConical size={17} />}
                title="Sin benchmarks"
                description="Genera un dataset sintético a partir de un documento listo y ejecuta el primer benchmark."
              />
            </div>
          ) : (
            <ul className="max-h-[380px] divide-y divide-line overflow-y-auto">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(item.id)}
                    className={`flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-white/[0.025] ${
                      selectedId === item.id ? "bg-accent-soft" : ""
                    }`}
                  >
                    <span className="flex h-7 w-7 items-center justify-center rounded-md border border-line bg-raised text-[var(--text-dim)]">
                      <BarChart3 size={13} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium text-ink">{item.name}</p>
                      <p className="text-[9.5px] text-muted">
                        {formatDate(item.created_at)} · {item.metrics.queries ?? 0} consultas ·{" "}
                        top-{item.config.top_k ?? "?"}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-[10px] text-ink">
                        R {item.metrics.recall_at_k?.toFixed(2) ?? "—"}
                      </p>
                      <p className="font-mono text-[9px] text-muted">
                        P {item.metrics.precision_at_k?.toFixed(2) ?? "—"}
                      </p>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {selectedId && (
        <Panel
          title={selected?.name ?? "Detalle de evaluación"}
          subtitle={`${selected?.status ?? ""} · ${selected?.id ?? ""}`}
          action={
            <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
              Cerrar detalle
            </Button>
          }
        >
          {detail.isLoading ? (
            <SkeletonRows rows={6} />
          ) : detail.isError || !selected ? (
            <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
          ) : (
            <div className="space-y-4">
              <MetricGrid metrics={selected.metrics} />
              {compareId && (
                <div className="rounded-lg border border-[var(--border-strong)] bg-white/[0.02] p-3">
                  <p className="mb-1 flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted">
                    <GitCompareArrows size={11} /> Comparación
                  </p>
                  <div className="grid grid-cols-3 gap-2 text-[10.5px]">
                    <span className="text-muted">Métrica</span>
                    <span className="text-muted">Actual</span>
                    <span className="text-muted">Referencia</span>
                    {Object.keys(selected.metrics)
                      .filter((key) => key in METRIC_LABELS)
                      .map((key) => {
                        const other = items.find((item) => item.id === compareId);
                        return (
                          <div key={key} className="contents">
                            <span className="text-muted">{METRIC_LABELS[key]}</span>
                            <span className="font-mono text-ink">
                              {selected.metrics[key]?.toFixed(3)}
                            </span>
                            <span className="font-mono text-ink">
                              {other?.metrics[key]?.toFixed(3) ?? "—"}
                            </span>
                          </div>
                        );
                      })}
                  </div>
                </div>
              )}
              <div className="overflow-x-auto rounded-lg border border-line">
                <table className="w-full border-collapse text-left text-[10.5px]">
                  <thead>
                    <tr className="border-b border-line bg-raised text-muted">
                      <th className="px-3 py-2 font-medium">Consulta</th>
                      <th className="px-3 py-2 font-medium">Recall</th>
                      <th className="px-3 py-2 font-medium">MRR</th>
                      <th className="px-3 py-2 font-medium">nDCG</th>
                      <th className="px-3 py-2 font-medium">Citas</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(selected.results ?? []).map((result) => (
                      <tr key={result.id} className="border-b border-line/60 last:border-0">
                        <td className="max-w-[360px] truncate px-3 py-2 text-ink">
                          {result.query}
                        </td>
                        <td className="px-3 py-2 font-mono">
                          {result.metrics.recall_at_k?.toFixed(2) ?? "—"}
                        </td>
                        <td className="px-3 py-2 font-mono">
                          {result.metrics.mrr?.toFixed(2) ?? "—"}
                        </td>
                        <td className="px-3 py-2 font-mono">
                          {result.metrics.ndcg_at_k?.toFixed(2) ?? "—"}
                        </td>
                        <td className="px-3 py-2">
                          <Badge tone={result.citations.length ? "success" : "neutral"}>
                            {result.citations.length}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="flex items-center gap-1.5 text-[9.5px] text-muted">
                <ClipboardCheck size={11} /> Reproducible: mismo dataset, mismo top_k, misma
                versión de embeddings. Compara siempre ejecuciones equivalentes.
              </p>
            </div>
          )}
        </Panel>
      )}

      <Panel title="Definición de métricas" subtitle="Sin cajas negras">
        <div className="grid gap-2 text-[10.5px] text-muted sm:grid-cols-2 lg:grid-cols-3">
          <p>
            <strong className="text-ink">Recall@K</strong>: proporción de chunks relevantes
            recuperados.
          </p>
          <p>
            <strong className="text-ink">Precision@K</strong>: proporción de los K resultados que
            son relevantes.
          </p>
          <p>
            <strong className="text-ink">MRR</strong>: inversa de la posición del primer acierto.
          </p>
          <p>
            <strong className="text-ink">nDCG@K</strong>: ganancia descontada por posición,
            normalizada.
          </p>
          <p>
            <strong className="text-ink">Citas válidas</strong>: excerpt verificado contra el
            chunk original.
          </p>
          <p>
            <strong className="text-ink">Cobertura</strong>: términos de la pregunta presentes en
            el contexto; no es probabilidad de verdad.
          </p>
        </div>
        <div className="mt-3 flex items-center gap-2 border-t border-line pt-3 text-[10px] text-muted">
          <Sparkles size={12} className="text-accent" />
          {selected ? (
            <span>
              Cobertura léxica media de la última consulta:{" "}
              {percent(selected.metrics.citation_accuracy ?? 0)}
            </span>
          ) : (
            <span>Selecciona una ejecución para ver el detalle por consulta.</span>
          )}
        </div>
      </Panel>
    </div>
  );
}
