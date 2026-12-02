import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type {
  BackupManifest,
  ChatResponse,
  Conversation,
  Dashboard,
  DocumentDetail,
  DocumentRecord,
  EntityRecord,
  Evaluation,
  GraphPayload,
  Health,
  Insight,
  Job,
  MasterIndex,
  ModelsResponse,
  Paginated,
  ResourceSnapshot,
  SecurityInfo,
  SettingsResponse,
  TopicDetail,
} from "../api/types";

export function useSecurity() {
  return useQuery({
    queryKey: ["security"],
    queryFn: () => api.get<SecurityInfo>("/system/security"),
    refetchInterval: 15_000,
  });
}

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => api.get<Health>("/system/health"),
    refetchInterval: 15_000,
  });
}

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<Dashboard>("/system/dashboard"),
    refetchInterval: 12_000,
  });
}

export function useDocuments(params: {
  page?: number;
  page_size?: number;
  q?: string;
  status?: string;
  format?: string;
  sort?: string;
} = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "" && value !== null) query.set(key, String(value));
  });
  return useQuery({
    queryKey: ["documents", params],
    queryFn: () => api.get<Paginated<DocumentRecord>>(`/documents?${query.toString()}`),
    placeholderData: keepPreviousData,
  });
}

export function useDocument(docId: string | undefined) {
  return useQuery({
    queryKey: ["document", docId],
    queryFn: () => api.get<DocumentDetail>(`/documents/${docId}`),
    enabled: Boolean(docId),
    refetchInterval: (query) => {
      const status = query.state.data?.document.status;
      return status === "QUEUED" || status === "PROCESSING" ? 2_500 : false;
    },
  });
}

export function useJobs(status?: string) {
  const query = new URLSearchParams({ page_size: "50" });
  if (status) query.set("status", status);
  return useQuery({
    queryKey: ["jobs", status],
    queryFn: () =>
      api.get<Paginated<Job>>(`/ingestion/jobs?${query.toString()}`),
    refetchInterval: 2_500,
  });
}

export function useJob(jobId: string | undefined) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.get<Job>(`/jobs/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: 2_500,
  });
}

export function useGraph(params: {
  entity_type?: string;
  relation_type?: string;
  community?: string;
  q?: string;
  as_of?: string;
  limit?: number;
} = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value) query.set(key, String(value));
  });
  return useQuery({
    queryKey: ["graph", params],
    queryFn: () => api.get<GraphPayload>(`/graph?${query.toString()}`),
    placeholderData: keepPreviousData,
  });
}

export function useEntity(entityId: string | null) {
  return useQuery({
    queryKey: ["entity", entityId],
    queryFn: () => api.get<EntityRecord>(`/entities/${entityId}`),
    enabled: Boolean(entityId),
  });
}

export function useEntities(params: { q?: string; type?: string; page?: number } = {}) {
  const query = new URLSearchParams({ page_size: "50" });
  if (params.q) query.set("q", params.q);
  if (params.type) query.set("type", params.type);
  return useQuery({
    queryKey: ["entities", params],
    queryFn: () => api.get<Paginated<EntityRecord>>(`/entities?${query.toString()}`),
    placeholderData: keepPreviousData,
  });
}

export function useMasterIndex() {
  return useQuery({
    queryKey: ["master-index"],
    queryFn: () => api.get<MasterIndex>("/master-index"),
    refetchInterval: 30_000,
  });
}

export function useTopic(topicId: string | null) {
  return useQuery({
    queryKey: ["topic", topicId],
    queryFn: () => api.get<TopicDetail>(`/master-index/topics/${topicId}`),
    enabled: Boolean(topicId),
  });
}

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => api.get<SettingsResponse>("/settings"),
  });
}

export function useModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: () => api.get<ModelsResponse>("/system/models"),
  });
}

export function useResources() {
  return useQuery({
    queryKey: ["resources"],
    queryFn: () => api.get<ResourceSnapshot>("/system/resources"),
    refetchInterval: 10_000,
  });
}

export function useLogs(lines = 300) {
  return useQuery({
    queryKey: ["logs", lines],
    queryFn: () =>
      api.get<{ lines: string[] }>(`/system/logs?lines=${lines}`),
    refetchInterval: 5_000,
  });
}

export function useIntegrity() {
  return useQuery({
    queryKey: ["integrity"],
    queryFn: () =>
      api.get<{
        database: string;
        chunks_sqlite: number;
        chunks_fts: number;
        chunks_qdrant: number;
        documents_ready_without_chunks: number;
        outbox: Record<string, number>;
        consistent: boolean;
        timestamp: string;
      }>("/system/integrity"),
    refetchInterval: 30_000,
  });
}

export function useBackups() {
  return useQuery({
    queryKey: ["backups"],
    queryFn: () =>
      api.get<{ items: BackupManifest[]; total: number }>("/maintenance/backups"),
  });
}

export function useConversations() {
  return useQuery({
    queryKey: ["conversations"],
    queryFn: () =>
      api.get<{ items: Conversation[] }>("/conversations?limit=100"),
  });
}

export function useConversation(conversationId: string | null) {
  return useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.get<Conversation>(`/conversations/${conversationId}`),
    enabled: Boolean(conversationId),
  });
}

export function useInsights(params: { classification?: string; doc_id?: string } = {}) {
  const query = new URLSearchParams({ limit: "200" });
  if (params.classification) query.set("classification", params.classification);
  if (params.doc_id) query.set("doc_id", params.doc_id);
  return useQuery({
    queryKey: ["insights", params],
    queryFn: () => api.get<{ items: Insight[]; total: number }>(`/insights?${query.toString()}`),
  });
}

export function useEvaluations() {
  return useQuery({
    queryKey: ["evaluations"],
    queryFn: () =>
      api.get<{ items: Evaluation[] }>("/evaluation?limit=100"),
    refetchInterval: 10_000,
  });
}

export function useEvaluation(id: string | null) {
  return useQuery({
    queryKey: ["evaluation", id],
    queryFn: () => api.get<Evaluation>(`/evaluation/${id}`),
    enabled: Boolean(id),
  });
}

export function useChatQuery() {
  return useQuery({
    queryKey: ["chat-ready"],
    queryFn: () => api.get<ChatResponse>("/system/health"),
    enabled: false,
  });
}
