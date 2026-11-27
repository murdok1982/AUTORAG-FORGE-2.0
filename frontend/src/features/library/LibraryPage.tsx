import { useDeferredValue, useState } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  CircleSlash,
  FileText,
  Filter,
  Library,
  Search,
  UploadCloud,
} from "lucide-react";
import type { DocumentRecord } from "../../api/types";
import { useDocuments } from "../../hooks/useApi";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Input, Select } from "../../components/ui/Fields";
import { PageHeader } from "../../components/ui/PageHeader";
import { EmptyState, ErrorState, Skeleton } from "../../components/ui/States";
import { formatDate, statusTone, truncate } from "../../lib/format";

const PAGE_SIZE = 12;

function DocumentCard({ document }: { document: DocumentRecord }) {
  return (
    <Link
      to={`/library/${document.id}`}
      className="panel group flex flex-col overflow-hidden transition-all hover:-translate-y-0.5 hover:border-[var(--border-strong)]"
    >
      <div className="relative flex h-24 items-end overflow-hidden border-b border-line bg-[var(--bg-deep)] p-3">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(61,220,151,0.12),transparent_55%)]" />
        <div className="absolute right-3 top-3 flex items-center gap-1.5">
          <Badge tone={statusTone(document.status)} dot>
            {document.status}
          </Badge>
        </div>
        <span className="relative font-mono text-[10px] uppercase tracking-[0.18em] text-accent">
          {document.format}
        </span>
        <FileText
          size={54}
          className="absolute bottom-2 right-2 text-white/[0.045] transition-colors group-hover:text-accent/10"
        />
      </div>
      <div className="flex flex-1 flex-col p-4">
        <h3 className="line-clamp-2 font-display text-[13.5px] font-semibold leading-snug text-ink group-hover:text-accent-hover">
          {document.title}
        </h3>
        <p className="mt-1 text-[10.5px] text-muted">
          {document.author ?? "Autor desconocido"} · {document.page_count} pág.
        </p>
        <p className="mt-2 line-clamp-2 flex-1 text-[11px] leading-relaxed text-muted">
          {document.summary ? truncate(document.summary, 150) : "Sin resumen generado todavía."}
        </p>
        <div className="mt-3 flex items-center justify-between border-t border-line pt-2.5">
          <span className="flex items-center gap-1 text-[9.5px] text-[var(--text-dim)]">
            <CalendarDays size={10} /> {formatDate(document.created_at)}
          </span>
          <span className="font-mono text-[9.5px] text-muted">
            {document.chunk_count ?? 0} chunks
          </span>
        </div>
      </div>
    </Link>
  );
}

export default function LibraryPage() {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [status, setStatus] = useState("");
  const [format, setFormat] = useState("");
  const [sort, setSort] = useState("created_at_desc");
  const [page, setPage] = useState(1);
  const documents = useDocuments({
    page,
    page_size: PAGE_SIZE,
    q: deferredSearch,
    status,
    format,
    sort,
  });

  const total = documents.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const items = documents.data?.items ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="04 · Biblioteca"
        title="Biblioteca documental"
        description="Cada documento conserva su copia inmutable, metadatos, resumen, entidades y conexiones con el resto del corpus."
        actions={
          <Button variant="primary" size="sm" icon={<UploadCloud size={14} />}>
            <Link to="/ingestion">Importar documento</Link>
          </Button>
        }
      />

      <div className="panel flex flex-col gap-3 p-3 sm:flex-row sm:items-center">
        <Input
          placeholder="Buscar por título, autor o resumen…"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
          leading={<Search size={14} />}
          aria-label="Buscar documentos"
          className="flex-1"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Estado"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            className="w-32"
          >
            <option value="">Todos los estados</option>
            <option value="READY">Listos</option>
            <option value="PROCESSING">Procesando</option>
            <option value="QUEUED">En cola</option>
            <option value="ERROR">Con error</option>
          </Select>
          <Select
            aria-label="Formato"
            value={format}
            onChange={(event) => {
              setFormat(event.target.value);
              setPage(1);
            }}
            className="w-28"
          >
            <option value="">Formato</option>
            {["pdf", "epub", "docx", "txt", "md"].map((value) => (
              <option key={value} value={value}>
                {value.toUpperCase()}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Orden"
            value={sort}
            onChange={(event) => setSort(event.target.value)}
            className="w-40"
          >
            <option value="created_at_desc">Más recientes</option>
            <option value="created_at_asc">Más antiguos</option>
            <option value="title_asc">Título A–Z</option>
            <option value="pages_desc">Más páginas</option>
          </Select>
          <span className="flex items-center gap-1.5 px-1 text-[10.5px] text-muted">
            <Filter size={11} /> {total} documentos
          </span>
        </div>
      </div>

      {documents.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="panel overflow-hidden">
              <Skeleton className="h-24 rounded-none" />
              <div className="space-y-2 p-4">
                <Skeleton className="h-3.5 w-3/4" />
                <Skeleton className="h-2.5 w-1/2" />
                <Skeleton className="h-2.5 w-full" />
                <Skeleton className="h-2.5 w-5/6" />
              </div>
            </div>
          ))}
        </div>
      ) : documents.isError ? (
        <ErrorState error={documents.error} onRetry={() => void documents.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Library size={20} />}
          title={search || status || format ? "Sin resultados con estos filtros" : "Biblioteca vacía"}
          description={
            search || status || format
              ? "Ajusta la búsqueda o limpia los filtros para ver más documentos."
              : "Importa PDF, EPUB, DOCX, TXT o Markdown. El sistema conservará la procedencia y construirá el conocimiento conectado."
          }
          action={
            search || status || format ? (
              <Button
                variant="secondary"
                size="sm"
                icon={<CircleSlash size={13} />}
                onClick={() => {
                  setSearch("");
                  setStatus("");
                  setFormat("");
                  setPage(1);
                }}
              >
                Limpiar filtros
              </Button>
            ) : (
              <Button variant="primary" size="sm" icon={<UploadCloud size={14} />}>
                <Link to="/ingestion">Importar ahora</Link>
              </Button>
            )
          }
        />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((document) => (
              <DocumentCard key={document.id} document={document} />
            ))}
          </div>
          <div className="flex items-center justify-between rounded-xl border border-line bg-white/[0.012] px-4 py-2.5">
            <span className="text-[11px] text-muted">
              Página {page} de {pages} · {total} documentos
            </span>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="secondary"
                icon={<ChevronLeft size={13} />}
                disabled={page <= 1}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                Anterior
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={page >= pages}
                onClick={() => setPage((current) => Math.min(pages, current + 1))}
              >
                Siguiente <ChevronRight size={13} />
              </Button>
            </div>
          </div>
        </>
      )}

      <div className="panel flex items-start gap-3 p-4">
        <BookOpen size={16} className="mt-0.5 shrink-0 text-accent" />
        <p className="text-[11.5px] leading-relaxed text-muted">
          La biblioteca es local: los archivos se guardan como copias inmutables por SHA-256 y
          nunca se envían a servicios externos. El visor usa el archivo original; el texto
          extraído conserva página, sección y hash de cada fragmento.
        </p>
      </div>
    </div>
  );
}
