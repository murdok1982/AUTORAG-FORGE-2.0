-- Evidencia por afirmación en resultados de evaluación (aditivo).
ALTER TABLE eval_results ADD COLUMN claims_json TEXT NOT NULL DEFAULT '[]';
