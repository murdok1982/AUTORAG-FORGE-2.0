"""OCR selectivo con RapidOCR (opcional, con estado honesto)."""

from __future__ import annotations

import io
import logging
import threading
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class OCRResult:
    text: str
    confidence: float
    lines: int
    engine: str = "rapidocr"
    available: bool = True
    error: str | None = None


class OCREngine:
    """Envoltorio perezoso de RapidOCR. No se ejecuta en páginas con texto suficiente."""

    def __init__(self) -> None:
        self._engine: Any | None = None
        self._lock = threading.Lock()
        self._attempted = False
        self._error: str | None = None

    @property
    def available(self) -> bool:
        self._ensure()
        return self._engine is not None

    @property
    def error(self) -> str | None:
        self._ensure()
        return self._error

    def _ensure(self) -> None:
        if self._attempted:
            return
        with self._lock:
            if self._attempted:
                return
            self._attempted = True
            try:
                from rapidocr_onnxruntime import RapidOCR

                self._engine = RapidOCR()
            except Exception as exc:  # pragma: no cover - depende del entorno
                self._error = f"{type(exc).__name__}: {exc}"
                logger.warning("OCR no disponible: %s", self._error)

    def ocr_image(self, image_bytes: bytes) -> OCRResult:
        self._ensure()
        if self._engine is None:
            return OCRResult(
                text="",
                confidence=0.0,
                lines=0,
                available=False,
                error=self._error or "OCR no disponible",
            )
        try:
            import numpy as np
            from PIL import Image

            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            array = np.array(image)
            raw = self._engine(array)
            # RapidOCR 1.4 devuelve (result, elapse) donde result es lista de [box, text, score]
            result = raw[0] if isinstance(raw, tuple) else raw
            if not result:
                return OCRResult(text="", confidence=0.0, lines=0)
            texts: list[str] = []
            scores: list[float] = []
            for item in result:
                if isinstance(item, (list, tuple)) and len(item) >= 3:
                    texts.append(str(item[1]))
                    scores.append(float(item[2]))
            confidence = sum(scores) / len(scores) if scores else 0.0
            return OCRResult(
                text="\n".join(texts),
                confidence=round(confidence, 4),
                lines=len(texts),
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Fallo de OCR: %s", exc)
            return OCRResult(
                text="",
                confidence=0.0,
                lines=0,
                available=False,
                error=f"{type(exc).__name__}: {exc}",
            )


_ENGINE: OCREngine | None = None
_ENGINE_LOCK = threading.Lock()


def get_ocr_engine() -> OCREngine:
    global _ENGINE
    if _ENGINE is None:
        with _ENGINE_LOCK:
            if _ENGINE is None:
                _ENGINE = OCREngine()
    return _ENGINE
