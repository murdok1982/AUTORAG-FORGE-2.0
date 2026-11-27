-- Histórico local de métricas de observabilidad (sin secretos ni contenido documental).
CREATE TABLE IF NOT EXISTS metric_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at TEXT NOT NULL,
    metrics_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metric_samples_time ON metric_samples(captured_at DESC);
