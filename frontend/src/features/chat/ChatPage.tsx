import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  BookOpen,
  Bot,
  Check,
  ChevronDown,
  FileText,
  Layers,
  Loader2,
  MessageSquarePlus,
  Plus,
  ScanSearch,
  Search,
  ShieldCheck,
  Square,
  Trash2,
  User,
} from "lucide-react";
import { api, streamChat } from "../../api/client";
import type {
  AgentTrace,
  ChatResponse,
  Citation,
  CitationVerification,
  Claim,
  ClaimSummary,
  Conversation,
  Message,
} from "../../api/types";
import {
  useConversations,
  useConversation,
  useDocuments,
} from "../../hooks/useApi";
import { Markdown } from "../../components/Markdown";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input } from "../../components/ui/Fields";
import { EmptyState, SkeletonRows } from "../../components/ui/States";
import { useToast } from "../../components/ui/toast-context";
import { formatDate, percent, truncate } from "../../lib/format";
import { claimCoverageLabel, claimLabel, claimTone } from "../../lib/claims";
import { agentLabel, agentSummary, agentTone } from "../../lib/agents";

const MODES = [
  { value: "HYBRID", label: "Híbrido", hint: "BM25 + vectorial + RRF" },
  { value: "GRAPH_SYNTHESIS", label: "GraphRAG", hint: "Expansión de entidades y relaciones" },
  { value: "CONTRADICTIONS", label: "Contradicciones", hint: "Contrasta posturas y matizaciones" },
  { value: "SCOPED", label: "Con scope", hint: "Restringe a los libros seleccionados" },
];

const SUGGESTIONS = [
  "¿Cuáles son las tesis principales de la biblioteca?",
  "¿Qué documentos coinciden y cuáles se contradicen?",
  "Resume la evidencia sobre recuperación híbrida",
  "¿Qué entidades conectan los distintos libros?",
];

interface UiMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  engine?: string;
  coverage?: number;
  latency?: number;
  limitations?: string[];
  invalid?: string[];
  claims?: Claim[];
  claimSummary?: ClaimSummary;
  verification?: CitationVerification[];
  agents?: AgentTrace;
  streaming?: boolean;
}

function messageFromServer(message: Message): UiMessage {
  return {
    id: message.id,
    role: message.role,
    content: message.content,
    citations: message.citations ?? [],
    engine: typeof message.meta.engine === "string" ? message.meta.engine : undefined,
    coverage: typeof message.meta.coverage === "number" ? message.meta.coverage : undefined,
    claims: Array.isArray(message.meta.claims) ? (message.meta.claims as Claim[]) : undefined,
    claimSummary:
      message.meta.claim_summary && typeof message.meta.claim_summary === "object"
        ? (message.meta.claim_summary as ClaimSummary)
        : undefined,
    agents:
      message.meta.agents && typeof message.meta.agents === "object"
        ? (message.meta.agents as AgentTrace)
        : undefined,
    verification: Array.isArray(message.meta.citation_verification)
      ? (message.meta.citation_verification as CitationVerification[])
      : undefined,
  };
}

function SourceCard({
  citation,
  active,
  onSelect,
}: {
  citation: Citation;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-lg border p-3 text-left transition-colors ${
        active
          ? "border-[var(--accent-border)] bg-accent-soft"
          : "border-line bg-white/[0.015] hover:border-[var(--border-strong)]"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10px] text-accent">{citation.citation_id}</span>
        <span className="truncate text-[10px] text-muted">
          {citation.page_start ? `p. ${citation.page_start}` : "s/p"}
        </span>
      </div>
      <p className="mt-1 line-clamp-2 text-[11.5px] font-medium text-ink">
        {citation.doc_title}
      </p>
      <p className="mt-0.5 text-[10.5px] leading-relaxed text-muted">
        {truncate(citation.excerpt, 110)}
      </p>
    </button>
  );
}

export default function ChatPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState("HYBRID");
  const [selectedDocs, setSelectedDocs] = useState<string[]>([]);
  const [docFilter, setDocFilter] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [retrieval, setRetrieval] = useState<ChatResponse["retrieval"] | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [showScope, setShowScope] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const conversations = useConversations();
  const documents = useDocuments({ page_size: 100 });
  const conversation = useConversation(conversationId);

  useEffect(() => {
    if (!conversationId || !conversation.data || streaming) return;
    const loaded = (conversation.data.messages ?? []).map(messageFromServer);
    setMessages(loaded);
    const lastAssistant = [...loaded].reverse().find((message) => message.role === "assistant");
    setActiveCitation(lastAssistant?.citations[0] ?? null);
  }, [conversationId, conversation.data, streaming]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const deleteConversation = useMutation({
    mutationFn: (id: string) => api.delete(`/conversations/${id}`),
    onSuccess: () => {
      toast.push("Conversación eliminada", "success");
      setConversationId(null);
      setMessages([]);
      void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
    onError: (error) => toast.push(error.message, "error"),
  });

  const refreshConversations = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["conversations"] });
    if (conversationId) {
      void queryClient.invalidateQueries({ queryKey: ["conversation", conversationId] });
    }
  }, [conversationId, queryClient]);

  const send = useCallback(async () => {
    const question = input.trim();
    if (!question || streaming) return;
    if (mode === "SCOPED" && selectedDocs.length === 0) {
      toast.push("Selecciona al menos un documento para el modo con scope", "info");
      return;
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setInput("");
    setStreaming(true);
    setRetrieval(null);
    const userMessage: UiMessage = {
      id: `local-user-${Date.now()}`,
      role: "user",
      content: question,
      citations: [],
    };
    const assistantId = `local-assistant-${Date.now()}`;
    const assistant: UiMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      citations: [],
      claims: [],
      streaming: true,
    };
    setMessages((current) => [...current, userMessage, assistant]);
    try {
      await streamChat(
        {
          question,
          mode,
          conversation_id: conversationId,
          scope: selectedDocs.length ? { doc_ids: selectedDocs } : undefined,
        },
        (event, data) => {
          if (event === "retrieval") {
            setRetrieval(data as unknown as ChatResponse["retrieval"]);
          } else if (event === "tokens") {
            const text = typeof data.text === "string" ? data.text : "";
            setMessages((current) =>
              current.map((message) =>
                message.id === assistantId
                  ? { ...message, content: message.content + text }
                  : message,
              ),
            );
          } else if (event === "citations") {
            const items = (data.items as Citation[] | undefined) ?? [];
            setMessages((current) =>
              current.map((message) =>
                message.id === assistantId ? { ...message, citations: items } : message,
              ),
            );
            if (items[0]) setActiveCitation(items[0]);
          } else if (event === "done") {
            const finalMessageId = String(data.message_id ?? assistantId);
            const newConversationId = String(data.conversation_id ?? conversationId ?? "");
            setMessages((current) =>
              current.map((message) =>
                message.id === assistantId
                  ? {
                      ...message,
                      id: finalMessageId,
                      content: String(data.answer ?? message.content),
                      engine: String(data.engine ?? "extractive"),
                      coverage:
                        typeof data.coverage === "number" ? data.coverage : undefined,
                      latency:
                        typeof data.latency_ms === "number" ? data.latency_ms : undefined,
                      limitations: (data.limitations as string[] | undefined) ?? [],
                      invalid: (data.invalid_citations as string[] | undefined) ?? [],
                      claims: (data.claims as Claim[] | undefined) ?? [],
                      claimSummary: data.claim_summary as ClaimSummary | undefined,
                      verification: Array.isArray(data.citation_verification)
                        ? (data.citation_verification as CitationVerification[])
                        : [],
                      agents: data.agents as AgentTrace | undefined,
                      streaming: false,
                    }
                  : message,
              ),
            );
            if (newConversationId) setConversationId(newConversationId);
            window.setTimeout(() => {
              void queryClient.invalidateQueries({ queryKey: ["conversations"] });
              if (newConversationId) {
                void queryClient.invalidateQueries({
                  queryKey: ["conversation", newConversationId],
                });
              }
              void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
            }, 50);
          } else if (event === "error") {
            toast.push(String(data.message ?? "Error en la consulta"), "error");
          }
        },
        controller.signal,
      );
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        toast.push("Consulta detenida", "info");
      } else {
        toast.push(error instanceof Error ? error.message : "Error en la consulta", "error");
        setMessages((current) =>
          current.map((message) =>
            message.id === assistantId
              ? {
                  ...message,
                  streaming: false,
                  content:
                    message.content ||
                    "No se pudo completar la consulta. Revisa el estado del sistema.",
                }
              : message,
          ),
        );
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
      refreshConversations();
    }
  }, [
    conversationId,
    input,
    mode,
    queryClient,
    refreshConversations,
    selectedDocs,
    streaming,
    toast,
  ]);

  const stop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const newConversation = useCallback(() => {
    abortRef.current?.abort();
    setConversationId(null);
    setMessages([]);
    setRetrieval(null);
    setActiveCitation(null);
  }, []);

  const filteredDocuments = useMemo(() => {
    const list = documents.data?.items ?? [];
    if (!docFilter.trim()) return list.slice(0, 40);
    const needle = docFilter.toLowerCase();
    return list
      .filter(
        (document) =>
          document.title.toLowerCase().includes(needle) ||
          (document.author ?? "").toLowerCase().includes(needle),
      )
      .slice(0, 40);
  }, [docFilter, documents.data]);

  const lastAssistant = [...messages].reverse().find((message) => message.role === "assistant");
  const sourceCitations = lastAssistant?.citations ?? [];
  const conversationItems = conversations.data?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-accent">
            03 · Reasoning
          </p>
          <h1 className="font-display text-[26px] font-semibold leading-tight tracking-[-0.03em] text-ink sm:text-[30px]">
            Knowledge Chat
          </h1>
          <p className="mt-1 max-w-2xl text-[13px] text-muted">
            Consultas fundamentadas con citas verificables. Cada respuesta declara su motor,
            cobertura de evidencia y limitaciones.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Modo de razonamiento"
            value={mode}
            onChange={(event) => setMode(event.target.value)}
            className="h-9 rounded-[10px] border border-line bg-[var(--bg-deep)] px-3 text-xs text-ink"
          >
            {MODES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label} — {item.hint}
              </option>
            ))}
          </select>
          <Button variant="secondary" size="sm" icon={<Plus size={14} />} onClick={newConversation}>
            Nueva
          </Button>
        </div>
      </div>

      <div className="grid min-h-[calc(100vh-220px)] gap-4 lg:grid-cols-[230px_1fr_300px]">
        <aside className="panel hidden max-h-[calc(100vh-220px)] flex-col overflow-hidden lg:flex">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted">
              <Layers size={12} /> Historial
            </span>
            <span className="font-mono text-[10px] text-[var(--text-dim)]">
              {conversationItems.length}
            </span>
          </div>
          <div className="flex-1 space-y-1 overflow-y-auto p-2">
            {conversations.isLoading && <SkeletonRows rows={4} />}
            {conversationItems.map((item: Conversation) => (
              <div
                key={item.id}
                className={`group flex items-start gap-1 rounded-lg p-2 ${
                  item.id === conversationId ? "bg-accent-soft" : "hover:bg-white/[0.03]"
                }`}
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  onClick={() => setConversationId(item.id)}
                >
                  <p className="line-clamp-2 text-[11.5px] leading-snug text-ink">{item.title}</p>
                  <p className="mt-0.5 text-[9.5px] text-muted">
                    {item.mode} · {formatDate(item.updated_at)}
                  </p>
                </button>
                <button
                  type="button"
                  aria-label="Eliminar conversación"
                  className="hidden text-muted hover:text-[var(--danger)] group-hover:block"
                  onClick={() => deleteConversation.mutate(item.id)}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
            {!conversations.isLoading && conversationItems.length === 0 && (
              <p className="p-3 text-[11px] leading-relaxed text-muted">
                Aún no hay conversaciones. Formula la primera pregunta para crear una.
              </p>
            )}
          </div>
        </aside>

        <section className="panel flex min-h-[520px] flex-col overflow-hidden">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
            <div className="flex items-center gap-2">
              <Badge tone="accent">{mode}</Badge>
              {selectedDocs.length > 0 && (
                <Badge tone="info">{selectedDocs.length} docs en scope</Badge>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowScope((value) => !value)}
              className="flex items-center gap-1.5 text-[10.5px] text-muted hover:text-ink"
            >
              <ScanSearch size={12} /> Scope
              <ChevronDown size={12} className={showScope ? "rotate-180" : ""} />
            </button>
          </div>

          {showScope && (
            <div className="border-b border-line bg-white/[0.015] p-3">
              <Input
                placeholder="Filtrar documentos…"
                value={docFilter}
                onChange={(event) => setDocFilter(event.target.value)}
                leading={<Search size={13} />}
                aria-label="Filtrar documentos del scope"
              />
              <div className="mt-2 max-h-40 space-y-1 overflow-y-auto">
                {filteredDocuments.map((document) => {
                  const checked = selectedDocs.includes(document.id);
                  return (
                    <label
                      key={document.id}
                      className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1 text-[11px] hover:bg-white/[0.03]"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedDocs((current) =>
                            checked
                              ? current.filter((id) => id !== document.id)
                              : [...current, document.id],
                          )
                        }
                        className="accent-[var(--accent)]"
                      />
                      <FileText size={11} className="shrink-0 text-muted" />
                      <span className="truncate text-ink">{document.title}</span>
                      <span className="ml-auto shrink-0 font-mono text-[9px] uppercase text-muted">
                        {document.format}
                      </span>
                    </label>
                  );
                })}
                {filteredDocuments.length === 0 && (
                  <p className="px-2 py-2 text-[11px] text-muted">Sin documentos disponibles.</p>
                )}
              </div>
            </div>
          )}

          <div className="flex-1 space-y-5 overflow-y-auto p-4 sm:p-5">
            {conversationId && conversation.isLoading && <SkeletonRows rows={6} />}
            {!conversationId && messages.length === 0 && (
              <div className="flex h-full min-h-[340px] flex-col items-center justify-center">
                <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--accent-border)] bg-accent-soft text-accent">
                  <Bot size={22} />
                </div>
                <h2 className="font-display text-lg font-semibold text-ink">
                  Pregunta a tu biblioteca
                </h2>
                <p className="mt-1 max-w-md text-center text-xs leading-relaxed text-muted">
                  Respuestas fundamentadas en fragmentos reales, con citas verificables y
                  contraste de fuentes. Sin modelos en la nube.
                </p>
                <div className="mt-5 grid w-full max-w-lg gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => setInput(suggestion)}
                      className="rounded-lg border border-line bg-white/[0.015] p-2.5 text-left text-[11.5px] leading-snug text-muted transition-colors hover:border-[var(--border-strong)] hover:text-ink"
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((message) => (
              <div key={message.id} className="flex gap-3">
                <div
                  className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border ${
                    message.role === "user"
                      ? "border-line bg-raised text-muted"
                      : "border-[var(--accent-border)] bg-accent-soft text-accent"
                  }`}
                >
                  {message.role === "user" ? <User size={13} /> : <Bot size={13} />}
                </div>
                <div className="min-w-0 flex-1">
                  {message.role === "user" ? (
                    <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink">
                      {message.content}
                    </p>
                  ) : (
                    <>
                      {message.content ? (
                        <Markdown content={message.content} />
                      ) : (
                        <div className="flex items-center gap-2 text-xs text-muted">
                          <Loader2 size={13} className="animate-spin" /> Recuperando evidencia…
                        </div>
                      )}
                      {message.streaming && message.content && (
                        <span className="ml-0.5 inline-block h-3.5 w-1.5 animate-pulseSoft bg-accent align-middle" />
                      )}
                      {!message.streaming && message.content && (
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          {message.engine && (
                            <Badge tone={message.engine === "ollama" ? "accent" : "warning"}>
                              {message.engine === "ollama" ? "Ollama local" : "Extractivo"}
                            </Badge>
                          )}
                          {message.coverage !== undefined && (
                            <Badge tone="info">Cobertura {percent(message.coverage)}</Badge>
                          )}
                          {message.latency !== undefined && (
                            <span className="font-mono text-[9.5px] text-muted">
                              {Math.round(message.latency)} ms
                            </span>
                          )}
                          {message.citations.length > 0 && (
                            <span
                              data-testid="citations-verified"
                              className="flex items-center gap-1 text-[10px] text-accent"
                            >
                              <Check size={10} /> {message.citations.length} citas verificadas
                            </span>
                          )}
                        </div>
                      )}
                      {message.limitations && message.limitations.length > 0 && (
                        <details className="mt-2 rounded-lg border border-line bg-white/[0.015] px-3 py-2">
                          <summary className="cursor-pointer text-[10.5px] text-muted">
                            Limitaciones y avisos
                          </summary>
                          <ul className="mt-1.5 space-y-1">
                            {message.limitations.map((limitation) => (
                              <li key={limitation} className="text-[10.5px] leading-relaxed text-muted">
                                · {limitation}
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          <div className="border-t border-line p-3">
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void send();
                  }
                }}
                placeholder="Escribe una pregunta sobre tu biblioteca…"
                aria-label="Pregunta"
                rows={2}
                maxLength={4000}
                className="min-h-[44px] flex-1 resize-none rounded-[10px] border border-line bg-[var(--bg-deep)] px-3 py-2.5 text-sm text-ink placeholder:text-[var(--text-dim)] focus:border-[var(--accent-border)] focus:outline-none"
              />
              {streaming ? (
                <Button variant="danger" size="md" icon={<Square size={13} />} onClick={stop}>
                  Detener
                </Button>
              ) : (
                <Button
                  variant="primary"
                  size="md"
                  icon={<ArrowUp size={15} />}
                  onClick={() => void send()}
                  disabled={!input.trim()}
                >
                  Enviar
                </Button>
              )}
            </div>
            <p className="mt-1.5 flex items-center justify-between px-1 text-[9.5px] text-[var(--text-dim)]">
              <span>Enter envía · Shift+Enter salto de línea</span>
              <span className="font-mono">{input.length}/4000</span>
            </p>
          </div>
        </section>

        <aside className="panel flex max-h-[520px] flex-col overflow-hidden lg:max-h-[calc(100vh-220px)]">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted">
              <BookOpen size={12} /> Fuentes
            </span>
            <span className="font-mono text-[10px] text-[var(--text-dim)]">
              {sourceCitations.length}
            </span>
          </div>
          <div className="flex-1 space-y-2 overflow-y-auto p-3">
            {sourceCitations.length === 0 ? (
              <p className="p-2 text-[11px] leading-relaxed text-muted">
                Las citas aparecerán aquí con su documento, página y fragmento exacto. Podrás
                abrirlas en el visor.
              </p>
            ) : (
              sourceCitations.map((citation) => (
                <SourceCard
                  key={citation.citation_id}
                  citation={citation}
                  active={activeCitation?.citation_id === citation.citation_id}
                  onSelect={() => setActiveCitation(citation)}
                />
              ))
            )}
          </div>
          {activeCitation && (
            <div className="border-t border-line p-3">
              <p className="font-mono text-[9.5px] text-accent">{activeCitation.citation_id}</p>
              <p className="mt-1 text-[11.5px] font-medium text-ink">
                {activeCitation.doc_title}
              </p>
              <p className="text-[10px] text-muted">
                {activeCitation.chapter ?? "Sin sección"} · p.{" "}
                {activeCitation.page_start ?? "n/d"}
                {activeCitation.page_end && activeCitation.page_end !== activeCitation.page_start
                  ? `–${activeCitation.page_end}`
                  : ""}
              </p>
              <blockquote className="mt-2 rounded-md border-l-2 border-accent bg-accent-soft px-2.5 py-2 text-[10.5px] leading-relaxed text-muted">
                {activeCitation.excerpt}
              </blockquote>
              <Button
                variant="secondary"
                size="sm"
                className="mt-2 w-full"
                icon={<BookOpen size={12} />}
              >
                <Link
                  to={`/library/${activeCitation.doc_id}?page=${
                    activeCitation.page_start ?? 1
                  }&chunk=${activeCitation.chunk_id}`}
                >
                  Abrir en el visor
                </Link>
              </Button>
            </div>
          )}
          {lastAssistant?.agents && lastAssistant.agents.steps.length > 0 && (
            <div className="border-t border-line px-3 py-2.5">
              <div className="flex items-center justify-between">
                <p className="flex items-center gap-1 text-[9px] uppercase tracking-[0.14em] text-muted">
                  <Bot size={10} /> Agentes
                </p>
                <Badge tone={lastAssistant.agents.security_failed ? "danger" : lastAssistant.agents.approved ? "success" : "warning"}>
                  {agentSummary(
                    lastAssistant.agents.approved,
                    lastAssistant.agents.security_failed,
                  )}
                </Badge>
              </div>
              <ul className="mt-1.5 space-y-1">
                {lastAssistant.agents.steps.map((step) => (
                  <li
                    key={step.agent}
                    className="flex items-start justify-between gap-2 rounded-md border border-line px-2 py-1"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-[10px] font-medium text-ink">
                        {agentLabel(step.agent)}
                      </p>
                      <p className="truncate text-[9px] text-muted">{step.detail}</p>
                    </div>
                    <Badge tone={agentTone(step.status)}>{step.status}</Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {lastAssistant?.claims && lastAssistant.claims.length > 0 && (
            <div className="border-t border-line px-3 py-2.5">
              <div className="flex items-center justify-between">
                <p className="flex items-center gap-1 text-[9px] uppercase tracking-[0.14em] text-muted">
                  <ShieldCheck size={10} /> Evidencia
                </p>
                <span className="font-mono text-[9.5px] text-[var(--text-dim)]">
                  {claimCoverageLabel(
                    lastAssistant.claimSummary?.supported ?? 0,
                    lastAssistant.claimSummary?.total ?? lastAssistant.claims.length,
                  )}
                </span>
              </div>
              <div className="mt-1.5 space-y-1.5">
                {lastAssistant.claims.slice(0, 4).map((claim) => (
                  <div key={claim.claim_id} className="rounded-md border border-line px-2 py-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <Badge tone={claimTone(claim.support_status ?? claim.status)}>
                        {claimLabel(claim.support_status ?? claim.status)}
                      </Badge>
                      <span className="font-mono text-[9px] text-[var(--text-dim)]">
                        {claim.claim_type}
                      </span>
                    </div>
                    <p className="mt-1 text-[10px] leading-relaxed text-muted">
                      {truncate(claim.text, 120)}
                    </p>
                  </div>
                ))}
              </div>
              <p className="mt-1.5 text-[9px] leading-relaxed text-[var(--text-dim)]">
                Respaldo léxico sobre la evidencia citada; no es probabilidad de verdad.
              </p>
            </div>
          )}
          {lastAssistant?.verification?.some((item) => !item.valid) && (
            <div className="border-t border-line px-3 py-2.5">
              <p className="flex items-center gap-1 text-[9px] uppercase tracking-[0.14em] text-muted">
                <ShieldCheck size={10} /> Citas rechazadas
              </p>
              <ul className="mt-1.5 space-y-1">
                {lastAssistant.verification
                  .filter((item) => !item.valid)
                  .slice(0, 3)
                  .map((item) => (
                    <li
                      key={item.citation_id}
                      className="rounded-md border border-line px-2 py-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[9px] text-ink">
                          {item.citation_id}
                        </span>
                        <span className="font-mono text-[9px] text-[var(--danger)]">
                          {item.rejection_code ?? "INVALID"}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[9px] leading-relaxed text-muted">
                        {item.rejection_reason ?? "La cita no superó la verificación."}
                      </p>
                    </li>
                  ))}
              </ul>
            </div>
          )}
          {retrieval && (
            <div className="border-t border-line px-3 py-2.5">
              <p className="mb-1 text-[9px] uppercase tracking-[0.14em] text-muted">
                Recuperación
              </p>
              <div className="grid grid-cols-3 gap-1 font-mono text-[9.5px]">
                <span className="text-muted">BM25</span>
                <span className="text-muted">Vector</span>
                <span className="text-muted">RRF</span>
                <span className="text-ink">{retrieval.bm25.length}</span>
                <span className="text-ink">{retrieval.vector.length}</span>
                <span className="text-ink">{retrieval.fused.length}</span>
              </div>
              {retrieval.plan && (
                <p className="mt-1.5 text-[9.5px] leading-relaxed text-muted">
                  Plan: {retrieval.plan.profile.intent.toLowerCase()} ·{" "}
                  {retrieval.plan.profile.complexity.toLowerCase()} ·{" "}
                  {Object.entries(retrieval.plan.steps)
                    .filter(([, active]) => active)
                    .map(([step]) => step)
                    .join(", ")}
                </p>
              )}
              {retrieval.graph_used && (
                <p className="mt-1.5 flex items-center gap-1 text-[9.5px] text-accent">
                  <Layers size={10} /> Grafo expandido ({retrieval.graph_evidence.length} aristas)
                </p>
              )}
            </div>
          )}
        </aside>
      </div>

      {conversationId && messages.length === 0 && !conversation.isLoading && (
        <EmptyState
          compact
          icon={<MessageSquarePlus size={18} />}
          title="Conversación sin mensajes visibles"
          description="Inicia una nueva consulta para reconstruir el contexto."
        />
      )}
    </div>
  );
}
