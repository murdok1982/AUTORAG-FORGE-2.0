"""Gestión de assets multimodales por SHA-256 con VLM opcional."""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from app.config import Settings
from app.contracts import ParsedAsset
from app.core.errors import NotFoundError
from app.core.security import ensure_secure_permissions, safe_join, sha256_bytes
from app.core.utils import new_id, utcnow
from app.db.connection import Database
from app.llm.ollama import OllamaClient

logger = logging.getLogger(__name__)


class AssetService:
    def __init__(self, settings: Settings, db: Database, llm: OllamaClient) -> None:
        self.settings = settings
        self.db = db
        self.llm = llm

    def store(self, doc_id: str, asset: ParsedAsset) -> dict[str, Any]:
        asset_dir = safe_join(self.settings.assets_path, asset.sha256)
        asset_dir.mkdir(parents=True, exist_ok=True)
        ext = asset.ext if asset.ext.isalnum() else "bin"
        filename = f"image.{ext}"
        target = safe_join(asset_dir, filename)
        if not target.exists():
            fd, tmp_name = tempfile.mkstemp(dir=str(asset_dir), prefix=".asset-")
            os.close(fd)
            tmp = Path(tmp_name)
            try:
                tmp.write_bytes(asset.data)
                ensure_secure_permissions(tmp, 0o600)
                os.replace(tmp, target)
            finally:
                tmp.unlink(missing_ok=True)
        relative = target.relative_to(self.settings.storage_path).as_posix()
        asset_id = new_id("ast")
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM document_assets WHERE doc_id=? AND sha256=?",
                (doc_id, asset.sha256),
            ).fetchone()
            if existing:
                asset_id = str(existing["id"])
                conn.execute(
                    """
                    UPDATE document_assets SET page=?, width=?, height=?, ocr_text=?,
                        vision_description=?, vision_model=? WHERE id=?
                    """,
                    (
                        asset.page,
                        asset.width,
                        asset.height,
                        asset.ocr_text,
                        asset.vision_description,
                        asset.vision_model,
                        asset_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO document_assets(id, doc_id, sha256, path, page, kind,
                        width, height, ocr_text, vision_description, vision_model, created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        asset_id,
                        doc_id,
                        asset.sha256,
                        relative,
                        asset.page,
                        asset.kind,
                        asset.width,
                        asset.height,
                        asset.ocr_text,
                        asset.vision_description,
                        asset.vision_model,
                        utcnow(),
                    ),
                )
        return {
            "id": asset_id,
            "sha256": asset.sha256,
            "page": asset.page,
            "width": asset.width,
            "height": asset.height,
            "path": relative,
        }

    async def store_all(
        self, doc_id: str, assets: list[ParsedAsset], *, describe_visual: bool = False
    ) -> list[dict[str, Any]]:
        stored: list[dict[str, Any]] = []
        vlm_enabled = self.settings.vlm_enabled in {"auto", "true"} and describe_visual
        descriptions_budget = 8
        for asset in assets:
            if vlm_enabled and descriptions_budget > 0:
                try:
                    asset.vision_description = await self.llm.describe_image(
                        self._temporary_path(asset),
                        "Describe de forma factual esta figura de un documento: tipo de gráfico, "
                        "ejes, etiquetas legibles y mensaje principal. No inventes datos.",
                    )
                    asset.vision_model = self.settings.ollama_vlm_model
                    descriptions_budget -= 1
                except Exception as exc:
                    logger.info("VLM no disponible para asset: %s", type(exc).__name__)
            stored.append(self.store(doc_id, asset))
        return stored

    @staticmethod
    def _temporary_path(asset: ParsedAsset) -> Path:
        directory = Path(tempfile.mkdtemp(prefix="autorag-vlm-"))
        path = directory / f"image.{asset.ext}"
        path.write_bytes(asset.data)
        return path

    def list_for_doc(self, doc_id: str) -> list[dict[str, Any]]:
        return self.db.query_all(
            "SELECT * FROM document_assets WHERE doc_id=? ORDER BY page, id", (doc_id,)
        )

    def resolve(self, doc_id: str, sha256: str) -> Path:
        row = self.db.query_one(
            "SELECT * FROM document_assets WHERE doc_id=? AND sha256=?", (doc_id, sha256)
        )
        if not row:
            raise NotFoundError("Asset no encontrado")
        path = safe_join(self.settings.storage_path, row["path"])
        if not path.is_file():
            raise NotFoundError("Archivo de asset no encontrado")
        if sha256_bytes(path.read_bytes()) != sha256:
            raise NotFoundError("Asset corrupto")
        return path

    def extract_ocr(self, asset_row: dict[str, Any]) -> None:
        path = safe_join(self.settings.storage_path, asset_row["path"])
        from app.ingestion.ocr import get_ocr_engine

        if not path.is_file():
            return
        result = get_ocr_engine().ocr_image(path.read_bytes())
        if result.text:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE document_assets SET ocr_text=? WHERE id=?",
                    (result.text[:8000], asset_row["id"]),
                )
