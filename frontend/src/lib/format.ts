export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("es-ES", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function relativeTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 45) return "hace instantes";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.round(hours / 24);
  if (days < 30) return `hace ${days} d`;
  return formatDate(value);
}

export function percent(value: number, digits = 0): string {
  return `${(Math.max(0, Math.min(1, value)) * 100).toFixed(digits)}%`;
}

export function truncate(value: string, length = 160): string {
  return value.length > length ? `${value.slice(0, length).trimEnd()}…` : value;
}

export function statusTone(status: string): "success" | "warning" | "danger" | "info" | "neutral" {
  switch (status.toUpperCase()) {
    case "READY":
    case "COMPLETED":
    case "OK":
    case "DONE":
      return "success";
    case "PROCESSING":
    case "RUNNING":
    case "QUEUED":
      return "info";
    case "DEGRADED":
    case "WARNING":
    case "MATIZACIÓN":
      return "warning";
    case "ERROR":
    case "FAILED":
    case "DEAD":
    case "CANCELLED":
    case "CONTRADICCIÓN":
      return "danger";
    default:
      return "neutral";
  }
}

export function stageProgress(stages: Array<{ status: string }> | undefined): {
  done: number;
  total: number;
  ratio: number;
} {
  const total = stages?.length ?? 9;
  const done = stages?.filter((stage) => stage.status === "done").length ?? 0;
  return { done, total, ratio: total ? done / total : 0 };
}

export function formatModelName(name: string): string {
  return name.replace(/:latest$/, "");
}
