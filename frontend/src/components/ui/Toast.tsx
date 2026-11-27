import { useCallback, useMemo, useState, type ReactNode } from "react";
import { CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { ToastContext, type ToastTone } from "./toast-context";

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const push = useCallback((message: string, tone: ToastTone = "success") => {
    const id = Date.now() + Math.random();
    setItems((current) => [...current.slice(-3), { id, message, tone }]);
    window.setTimeout(() => {
      setItems((current) => current.filter((item) => item.id !== id));
    }, 4600);
  }, []);

  const api = useMemo(() => ({ push }), [push]);
  const icons = {
    success: <CheckCircle2 size={15} className="text-accent" />,
    error: <TriangleAlert size={15} className="text-[var(--danger)]" />,
    info: <Info size={15} className="text-info" />,
  };
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[60] flex w-[min(360px,calc(100vw-2.5rem))] flex-col gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            className="pointer-events-auto flex animate-rise items-start gap-2.5 rounded-xl border border-line bg-raised p-3 shadow-panel"
            role="status"
          >
            <span className="mt-0.5">{icons[item.tone]}</span>
            <p className="flex-1 text-xs leading-relaxed text-ink">{item.message}</p>
            <button
              type="button"
              aria-label="Cerrar notificación"
              className="text-muted hover:text-ink"
              onClick={() => setItems((current) => current.filter((entry) => entry.id !== item.id))}
            >
              <X size={13} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
