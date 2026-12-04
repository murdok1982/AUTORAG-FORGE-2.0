export type DocumentStatus =
  | "QUEUED"
  | "PROCESSING"
  | "READY"
  | "ERROR"
  | "CANCELLED"
  | "DUPLICATE";

export interface DocumentRecord {
  id: string;
  sha256: string;
  title: string;
  author: string | null;
  language: string | null;
  format: string;
  category: string | null;
  published_at: string | null;
  file_path: string;
  file_size: number;
  page_count: number;
  status: DocumentStatus;
  duplicate_of: string | null;
  summary: string | null;
  parser_version: string | null;
  chunking_version: string | null;
  embedding_version: string | null;
  metadata: Record<string, unknown>;
  error: string | null;
  created_at: string;
  updated_at: string;
  chunk_count?: number;
}

export interface Chapter {
  id: string;
  doc_id: string;
  idx: number;
  title: string;
  page_start: number | null;
  page_end: number | null;
}

export interface SummaryRecord {
  id: string;
  doc_id: string;
  kind: string;
  chapter_id: string | null;
  chapter_title: string | null;
  content: string;
  model: string;
  sources: string[];
  created_at: string;
}

export interface EntityRecord {
  id: string;
  name: string;
  canonical_name: string;
  type: string;
  description: string | null;
  confidence: number;
  mention_count: number;
  degree?: number;
  doc_mentions?: number;
  aliases?: string[];
  mentions?: EntityMention[];
  relations?: RelationRecord[];
  documents?: Array<{ id: string; title: string }>;
  communities?: Array<{ id: string; label: string; size: number }>;
}

export interface EntityMention {
  id: string;
  entity_id: string;
  doc_id: string;
  doc_title?: string;
  chunk_id: string;
  page: number | null;
  excerpt: string;
  confidence: number;
  extractor_model: string;
}

export interface RelationRecord {
  id: string;
  source_entity_id: string;
  target_entity_id: string;
  source_name?: string;
  target_name?: string;
  relation_type: string;
  description: string | null;
  confidence: number;
  doc_id: string;
  chunk_id: string;
  page: number | null;
  excerpt: string;
  doc_title?: string;
  valid_from?: string | null;
  valid_to?: string | null;
}

export interface TemporalHistoryItem {
  id: string;
  kind: string;
  observed_at: string;
  valid_from: string | null;
  valid_to: string | null;
  text: string;
  doc_id: string;
  chunk_id: string;
  page: number | null;
  confidence: number;
  source_name: string | null;
  target_name: string | null;
}

export interface Insight {
  id: string;
  kind: string;
  doc_a: string;
  doc_b: string;
  doc_a_title?: string;
  doc_b_title?: string;
  claim_a: string;
  claim_b: string;
  classification: string;
  explanation: string;
  confidence: number;
  limitations: string;
  evidence_a: { doc_id: string; chunk_id: string; page: number | null; text: string };
  evidence_b: { doc_id: string; chunk_id: string; page: number | null; text: string };
  model: string;
  created_at: string;
}

export interface Citation {
  citation_id: string;
  doc_id: string;
  doc_title: string;
  chapter: string | null;
  page_start: number | null;
  page_end: number | null;
  chunk_id: string;
  excerpt: string;
  score: number;
  valid: boolean;
  chunk_hash?: string | null;
  doc_sha256?: string | null;
  doc_version?: number | null;
  source?: string | null;
}

export interface CitationVerification {
  citation_id: string;
  doc_id: string;
  chunk_id: string;
  valid: boolean;
  source_valid: boolean;
  integrity_valid: boolean;
  excerpt_valid: boolean;
  page_valid: boolean;
  section_valid: boolean;
  scope_valid: boolean;
  semantic_support: number;
  rejection_code: string | null;
  rejection_reason: string | null;
  verified_at: string;
}

export interface ClaimEvidence {
  citation_id: string;
  chunk_id: string;
  doc_id: string;
  level: number;
  excerpt: string;
  support: number;
  secondary_support?: number;
  contradiction?: string | null;
}

export type ClaimSupportStatus =
  | "SUPPORTED"
  | "PARTIALLY_SUPPORTED"
  | "CONTRADICTED"
  | "INSUFFICIENT_EVIDENCE"
  | "UNVERIFIED";

export type ClaimStatus =
  | ClaimSupportStatus
  | "INSUFFICIENT_EVIDENCE"
  | "LEVEL1_SOURCE"
  | "LEVEL2_INTEGRITY"
  | "LEVEL3_SUPPORTED"
  | "LEVEL3_PARTIAL";

export interface Claim {
  claim_id: string;
  text: string;
  claim_type:
    | "FACT"
    | "INFERENCE"
    | "HYPOTHESIS"
    | "CONTRADICTION"
    | "TEMPORAL_CLAIM"
    | "UNKNOWN";
  status: ClaimStatus;
  support_status?: ClaimSupportStatus;
  confidence: number;
  citation_ids: string[];
  evidence_ids?: string[];
  evidence: ClaimEvidence[];
  contradictions?: Array<{ citation_id: string; reason: string; support: number }>;
  secondary_support?: number;
  agreement?: boolean;
  method: string;
  verification_method?: string;
}

export interface ClaimSummary {
  total: number;
  supported: number;
  partial: number;
  unsupported: number;
  contradicted?: number;
  insufficient_evidence?: number;
  unverified?: number;
  rejected?: number;
  coverage: number;
  method: string;
  verification_method?: string;
  note: string;
}

export type AgentStatus = "OK" | "WARN" | "FAILED" | "SKIPPED";

export interface AgentStep {
  agent: string;
  status: AgentStatus;
  detail: string;
  latency_ms: number;
}

export interface AgentTrace {
  engine: string;
  steps: AgentStep[];
  approved: boolean;
  security_failed: boolean;
  iterations: number;
  budget_steps: number;
  model_calls: number;
  note: string;
}

export interface RetrievalPlan {
  engine: string;
  profile: {
    intent: string;
    complexity: string;
    token_count: number;
    needs_temporal: boolean;
    needs_relations: boolean;
    needs_comparison: boolean;
    needs_multi_doc: boolean;
    scope_active: boolean;
    language: string;
    signals: string[];
  };
  steps: {
    bm25: boolean;
    vector: boolean;
    rerank: boolean;
    expand_neighbors: boolean;
    graph_expansion: boolean;
  };
  candidates: number;
  top_k: number;
  weights: { bm25: number; vector: number };
  reasons: string[];
}

export interface RetrievalSummary {
  bm25: Array<{ chunk_id: string; doc_id: string; score: number; page: number | null }>;
  vector: Array<{ chunk_id: string; score: number }>;
  fused: Array<{ chunk_id: string; score: number }>;
  coverage: number;
  top_k: number;
  candidates: number;
  scope_ids: string[] | null;
  warnings: string[];
  graph_used: boolean;
  graph_evidence: Array<{
    source: string;
    target: string;
    type: string;
    confidence?: number;
    doc_id?: string;
  }>;
  plan?: RetrievalPlan | null;
}

export interface ChatResponse {
  message_id: string;
  conversation_id: string;
  answer: string;
  answer_engine: string;
  model: string | null;
  citations: Citation[];
  citation_verification: CitationVerification[];
  claims: Claim[];
  claim_summary: ClaimSummary;
  agents: AgentTrace;
  retrieval: RetrievalSummary;
  limitations: string[];
  latency_ms: number;
  coverage: number;
}

export interface Conversation {
  id: string;
  title: string;
  mode: string;
  scope: Record<string, unknown>;
  message_count?: number;
  created_at: string;
  updated_at: string;
  messages?: Message[];
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  mode: string | null;
  citations: Citation[];
  meta: Record<string, unknown>;
  created_at: string;
}

export interface DocumentDetail {
  document: DocumentRecord;
  chapters: Chapter[];
  summaries: SummaryRecord[];
  glossary: Array<{ term: string; definition: string }>;
  assets: Array<{
    id: string;
    sha256: string;
    url: string;
    page: number | null;
    kind: string;
    width: number | null;
    height: number | null;
    ocr_text: string | null;
    vision_description: string | null;
  }>;
  entities: EntityRecord[];
  insights: Insight[];
  counts: { chunks: number; entities: number; relations: number; insights: number };
}

export interface Chunk {
  id: string;
  doc_id: string;
  section: string | null;
  page_start: number | null;
  page_end: number | null;
  chunk_type: string;
  ordinal: number;
  content: string;
  token_count: number;
}

export interface JobStage {
  id: string;
  job_id: string;
  stage: string;
  status: string;
  attempt: number;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  checkpoint: Record<string, unknown>;
  error: string | null;
  version: string | null;
}

export interface Job {
  id: string;
  type: string;
  status: string;
  priority: number;
  doc_id: string | null;
  payload: Record<string, unknown>;
  result: Record<string, unknown>;
  attempts: number;
  max_attempts: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  cancel_requested: boolean;
  document_title?: string | null;
  document_status?: string | null;
  document?: DocumentRecord | null;
  stages?: JobStage[];
  events?: Array<{
    id: number;
    stage: string;
    level: string;
    message: string;
    created_at: string;
  }>;
}

export interface Health {
  status: "ok" | "degraded";
  version: string;
  started_at: string;
  uptime_s: number;
  engines: Record<string, { status: string; [key: string]: unknown }>;
  embeddings: {
    version: string;
    backend: string;
    dim: number;
    fallback: boolean;
  };
  resources: ResourceSnapshot;
  counts: { documents?: number; chunks?: number; jobs_queued?: number };
  outbox: Record<string, number>;
  dead_letters: number;
}

export interface ResourceSnapshot {
  ram_total_mb: number;
  ram_available_mb: number;
  disk_free_gb: number;
  disk_total_gb: number;
  cpu_count: number;
  load_1m: number;
  vram_mb: number | null;
  vram_detectable: boolean;
  gpu_names: string[];
  profile: string;
  running_models?: Array<{ name: string; size: number; size_vram: number }>;
  backpressure?: string | null;
}

export interface Dashboard {
  documents: {
    total: number;
    ready: number;
    pending: number;
    errors: number;
    by_status: Record<string, number>;
    by_format: Record<string, number>;
  };
  graph: {
    entities: number;
    relations: number;
    claims: number;
    communities: number;
    by_type: Record<string, number>;
    by_relation: Record<string, number>;
  };
  jobs: {
    total: number;
    queued: number;
    running: number;
    errors: number;
    by_status: Record<string, number>;
    stages: Array<{ stage: string; status: string; count: number }>;
    dead_letters: number;
  };
  chunks: { total: number; by_type: Record<string, number> };
  queries: number;
  conversations: number;
  resources: ResourceSnapshot;
  engines: { qdrant: boolean; ollama: boolean; embeddings: string; worker: boolean };
  recent_documents: DocumentRecord[];
  activity: Array<{
    id: number;
    action: string;
    target: string | null;
    details: Record<string, unknown>;
    created_at: string;
  }>;
  outbox: Record<string, number>;
}

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  community: string | null;
  degree: number;
  confidence: number;
  mentions: number;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: string;
  confidence: number;
  doc_id: string;
  evidence?: string;
}

export interface GraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats: {
    nodes: number;
    edges: number;
    total_entities: number;
    entity_types: string[];
    relation_types: string[];
  };
  communities: Array<{
    id: string;
    label: string;
    size: number;
    summary: string;
    members: Array<{ id: string; name: string; type: string; mention_count: number }>;
  }>;
}

export interface MasterIndex {
  taxonomy: Array<{
    id: string;
    name: string;
    parent_id: string | null;
    description: string | null;
    doc_count: number;
    docs: number;
    sample_docs: string | null;
    children: MasterIndex["taxonomy"];
  }>;
  topics_total: number;
  bridge_entities: Array<{
    id: string;
    name: string;
    type: string;
    mention_count: number;
    doc_count: number;
    relation_count: number;
  }>;
  contradictions: Insight[];
  authors: Array<{ author: string; n: number }>;
  stats: Dashboard["graph"];
  documents: Dashboard["documents"];
}

export interface TopicDetail {
  topic: { id: string; name: string; description: string | null; doc_count: number };
  documents: Array<{
    id: string;
    title: string;
    author: string | null;
    format: string;
    status: string;
    weight: number;
  }>;
  entities: Array<{ id: string; name: string; type: string; mentions: number }>;
  children: Array<{ id: string; name: string }>;
}

export interface SettingsResponse {
  runtime: Record<string, unknown>;
  effective: {
    chat_model: string;
    embed_model: string;
    vlm_model: string;
    rerank_model: string;
    vlm_enabled: string;
    ocr_enabled: boolean;
    resource_profile: string;
    rag_top_k: number;
    crosslink_threshold: number;
  };
  limits: {
    max_concurrent_jobs: number;
    max_concurrent_llm_calls: number;
    max_embedding_batch_size: number;
    job_lease_seconds: number;
    job_retry_limit: number;
  };
  profiles: string[];
}

export interface ModelsResponse {
  ollama: { available: boolean; base_url: string; error: string | null };
  installed: Array<{
    name: string;
    size: number | null;
    modified_at: string | null;
    parameters: string | null;
    quantization: string | null;
  }>;
  configured: Record<string, string>;
  active_embeddings: { version: string; backend: string; dim: number; fallback: boolean };
  registry: Array<Record<string, unknown>>;
}

export interface EvaluationMetrics {
  recall_at_k?: number;
  precision_at_k?: number;
  mrr?: number;
  ndcg_at_k?: number;
  citation_accuracy?: number;
  queries?: number;
  [key: string]: number | undefined;
}

export interface Evaluation {
  id: string;
  name: string;
  status: string;
  created_at: string;
  finished_at: string | null;
  metrics: EvaluationMetrics;
  config: { top_k?: number; generate_answers?: boolean };
  dataset?: Array<{ query: string; relevant_chunk_ids: string[] }>;
  results?: Array<{
    id: string;
    query: string;
    expected: string[];
    retrieved: string[];
    metrics: EvaluationMetrics;
    answer: string | null;
    citations: Citation[];
    created_at: string;
  }>;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface BackupManifest {
  backup_id: string;
  created_at: string;
  sqlite_integrity: string;
  qdrant_snapshot: boolean;
  counts: { documents: number; chunks: number; entities: number; relations: number };
  files: Array<{ path: string; size: number; sha256: string }>;
  total_bytes: number;
  verification?: { valid: boolean; problems: string[] };
}

export interface SecurityInfo {
  rate_limit: {
    buckets: number;
    max_keys: number;
    per_minute: number;
    allowed: number;
    rejected: number;
    evictions: number;
    sweeps: number;
    calls: number;
  };
  sessions: { active: number; revoked: number; total: number };
  auth: {
    token_configured: boolean;
    session_ttl_minutes: number;
    cookie: string;
    csrf: string;
  };
  bind: {
    host: string;
    loopback_only: boolean;
    public_bind_acknowledged: boolean;
  };
  parser_sandbox: {
    enabled: boolean;
    timeout_seconds: number;
    memory_limit_mb: number;
    cpu_limit_seconds: number;
  };
}
