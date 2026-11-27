"""Parser PDF con PyMuPDF: texto, estructura, tablas, fórmulas, imágenes y OCR selectivo."""

from __future__ import annotations

import contextlib
import hashlib
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.contracts import Block, ParsedAsset, ParsedDocument
from app.core.utils import estimate_tokens  # noqa: F401  (parte del contrato de páginas)
from app.ingestion.ocr import get_ocr_engine
from app.ingestion.parsers.base import ParseError

logger = logging.getLogger(__name__)
MATH_SYMBOLS = set("∫∑√±≤≥≠≈∞∂∇∆πμαβγθλσφω×÷")
FORMULA_HINT = re.compile(r"^\s*(\$\$|\\\(|\\\[|[A-Za-z]\s*=\s*.{1,80})$")


def _looks_formula(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) > 300 or len(stripped) < 3:
        return False
    if any(symbol in stripped for symbol in MATH_SYMBOLS):
        return True
    return bool(FORMULA_HINT.match(stripped)) and stripped.count(" ") < 12


def _table_to_text(rows: list[list[str | None]]) -> str:
    cleaned: list[list[str]] = []
    for row in rows:
        cells = [(cell or "").replace("\n", " ").strip() for cell in row]
        if any(cells):
            cleaned.append(cells)
    if not cleaned:
        return ""
    width = max(len(row) for row in cleaned)
    normalized = [row + [""] * (width - len(row)) for row in cleaned]
    header = normalized[0]
    divider = ["---"] * width
    body = normalized[1:]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(divider) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


class PDFParser:
    name = "pdf"
    version = "pymupdf-v1"

    def parse(self, path: Path, *, original_name: str) -> ParsedDocument:
        try:
            import pymupdf
        except ImportError as exc:  # pragma: no cover
            raise ParseError("PyMuPDF no está instalado") from exc
        settings = get_settings()
        try:
            document = pymupdf.open(str(path))
        except Exception as exc:
            raise ParseError(f"PDF inválido: {type(exc).__name__}") from exc
        if document.is_encrypted and not document.authenticate(""):
            document.close()
            raise ParseError("PDF cifrado: no se puede procesar sin contraseña")
        if document.page_count > settings.max_pdf_pages:
            pages = document.page_count
            document.close()
            raise ParseError(
                f"PDF con {pages} páginas excede el límite de {settings.max_pdf_pages}"
            )

        metadata = dict(document.metadata or {})
        title = (
            (metadata.get("title") or "").strip()
            or Path(original_name).stem.replace("_", " ").strip()
            or "Documento PDF"
        )
        author = (metadata.get("author") or "").strip() or None
        language = (metadata.get("language") or "").strip() or None
        blocks: list[Block] = []
        assets: list[ParsedAsset] = []
        warnings: list[str] = []
        seen_assets: set[str] = set()
        order = 0
        ocr_used_pages = 0
        body_size = 10.0
        with contextlib.suppress(Exception):
            body_size = self._body_font_size(document)

        for page_index in range(document.page_count):
            page = document[page_index]
            page_number = page_index + 1
            raw_text = page.get_text("text").strip()
            used_ocr = False
            ocr_confidence: float | None = None
            if settings.ocr_enabled and len(raw_text) < settings.ocr_min_chars_per_page:
                engine = get_ocr_engine()
                pixmap = page.get_pixmap(dpi=180, colorspace=pymupdf.csRGB, alpha=False)
                result = engine.ocr_image(pixmap.tobytes("png"))
                if result.text.strip():
                    raw_text = result.text
                    ocr_confidence = result.confidence
                    used_ocr = True
                    ocr_used_pages += 1
                elif not result.available:
                    warnings.append(f"Página {page_number}: OCR no disponible ({result.error})")

            page_blocks: list[tuple[float, float, Block]] = []
            table_boxes: list[tuple[float, float, float, float]] = []
            if not used_ocr:
                try:
                    tables = page.find_tables()
                except Exception:  # pragma: no cover
                    tables = None
                for table in getattr(tables, "tables", []) or []:
                    try:
                        content = _table_to_text(table.extract())
                    except Exception:  # pragma: no cover
                        continue
                    if not content:
                        continue
                    raw_table_bbox = tuple(table.bbox)
                    bbox = (
                        float(raw_table_bbox[0]),
                        float(raw_table_bbox[1]),
                        float(raw_table_bbox[2]),
                        float(raw_table_bbox[3]),
                    )
                    table_boxes.append(bbox)
                    page_blocks.append(
                        (
                            bbox[1],
                            bbox[0],
                            Block(
                                text=content,
                                kind="table",
                                page=page_number,
                                order=order,
                                bbox=bbox,
                            ),
                        )
                    )
                    order += 1

                data = page.get_text("dict")
                for raw_block in data.get("blocks", []):
                    if raw_block.get("type") != 0:
                        continue
                    raw_bbox = tuple(raw_block.get("bbox", (0, 0, 0, 0)))
                    bbox = (
                        float(raw_bbox[0]),
                        float(raw_bbox[1]),
                        float(raw_bbox[2]),
                        float(raw_bbox[3]),
                    )
                    if any(self._inside(bbox, table_box) for table_box in table_boxes):
                        continue
                    lines: list[str] = []
                    sizes: list[float] = []
                    for line in raw_block.get("lines", []):
                        span_text = "".join(span.get("text", "") for span in line.get("spans", []))
                        if span_text.strip():
                            lines.append(span_text.strip())
                            sizes.extend(
                                float(span.get("size", 0)) for span in line.get("spans", [])
                            )
                    text = "\n".join(lines).strip()
                    if not text:
                        continue
                    average = sum(sizes) / len(sizes) if sizes else body_size
                    is_heading = (
                        len(text) <= 160
                        and average >= body_size * 1.15
                        and not text.endswith(".")
                    )
                    level = 1 if average >= body_size * 1.45 else 2 if is_heading else 0
                    kind: Any = "heading" if is_heading else "paragraph"
                    if not is_heading and _looks_formula(text):
                        kind = "formula"
                    page_blocks.append(
                        (
                            bbox[1],
                            bbox[0],
                            Block(
                                text=text,
                                kind=kind,
                                page=page_number,
                                level=level,
                                order=order,
                                bbox=bbox,
                            ),
                        )
                    )
                    order += 1
            else:
                page_blocks.append(
                    (
                        0.0,
                        0.0,
                        Block(
                            text=raw_text,
                            kind="paragraph",
                            page=page_number,
                            order=order,
                            ocr_confidence=ocr_confidence,
                        ),
                    )
                )
                order += 1

            page_blocks.sort(key=lambda item: (item[0], item[1]))
            blocks.extend(block for _, _, block in page_blocks)

            try:
                image_infos = page.get_image_info(xrefs=True)
            except Exception:  # pragma: no cover
                image_infos = []
            for info in image_infos[:24]:
                xref = int(info.get("xref", 0) or 0)
                if xref <= 0:
                    continue
                width = int(info.get("width", 0) or 0)
                height = int(info.get("height", 0) or 0)
                if width < 80 or height < 80:
                    continue
                try:
                    extracted = document.extract_image(xref)
                except Exception:  # pragma: no cover
                    continue
                data = extracted.get("image") or b""
                if not data or len(data) > 10 * 1024 * 1024:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen_assets:
                    continue
                seen_assets.add(digest)
                ext = str(extracted.get("ext", "png")).lower()
                if ext not in {"png", "jpg", "jpeg", "webp", "bmp", "tiff"}:
                    ext = "png"
                raw_image_bbox = tuple(info.get("bbox", (0, 0, 0, 0)))
                image_bbox = (
                    float(raw_image_bbox[0]),
                    float(raw_image_bbox[1]),
                    float(raw_image_bbox[2]),
                    float(raw_image_bbox[3]),
                )
                assets.append(
                    ParsedAsset(
                        sha256=digest,
                        data=data,
                        ext=ext,
                        page=page_number,
                        kind="figure",
                        width=width,
                        height=height,
                    )
                )
                blocks.append(
                    Block(
                        text=f"[Figura en página {page_number}]",
                        kind="figure",
                        page=page_number,
                        order=order,
                        bbox=image_bbox,
                        asset_sha=digest,
                    )
                )
                order += 1

        page_count = document.page_count
        document.close()
        if (
            not blocks or sum(len(block.text.strip()) for block in blocks) < 20
        ) and not warnings:
            warnings.append("El documento no contiene texto extraíble")
        if ocr_used_pages:
            warnings.append(f"OCR aplicado en {ocr_used_pages} página(s)")
        metadata["ocr_pages"] = ocr_used_pages
        metadata["parser"] = self.version
        return ParsedDocument(
            title=title[:300],
            author=author,
            language=language,
            format="pdf",
            page_count=page_count,
            blocks=blocks,
            assets=assets,
            metadata=metadata,
            warnings=warnings,
            parser_version=self.version,
        )

    @staticmethod
    def _inside(
        bbox: tuple[float, float, float, float], container: tuple[float, float, float, float]
    ) -> bool:
        x0, y0, x1, y1 = bbox
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return container[0] <= cx <= container[2] and container[1] <= cy <= container[3]

    @staticmethod
    def _body_font_size(document: Any) -> float:
        sizes: Counter[float] = Counter()
        for page_index in range(min(3, document.page_count)):
            data = document[page_index].get_text("dict")
            for block in data.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        size = round(float(span.get("size", 0)), 1)
                        if 6 <= size <= 40:
                            sizes[size] += len(span.get("text", ""))
        if not sizes:
            return 10.0
        return sizes.most_common(1)[0][0]
