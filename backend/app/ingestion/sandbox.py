"""Ejecución de parsers en subproceso aislado con límites de recursos.

Los documentos son entradas no confiables: PDF/EPUB/DOCX/imágenes pueden ser
políglotas, bombas de descompresión o explotar bugs nativos. El parser se
ejecuta en un proceso hijo con:

  - directorio de trabajo y de salida temporales privados (0700);
  - límite de memoria (RLIMIT_AS), CPU (RLIMIT_CPU), descriptores y tamaño;
  - timeout supervisado por el padre y terminación de todo el grupo;
  - entorno mínimo y sin secretos;
  - salida JSON acotada leída por el padre.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.config import REPO_ROOT, Settings
from app.contracts import ParsedDocument
from app.ingestion.parsers.base import ParseError

logger = logging.getLogger(__name__)

MAX_OUTPUT_BYTES = 256 * 1024 * 1024
BACKEND_ROOT = REPO_ROOT / "backend"


def _child_env(settings: Settings, home: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "TMPDIR": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONPATH": str(BACKEND_ROOT),
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "AUTORAG_SANDBOX_MEMORY_MB": str(settings.parser_memory_limit_mb),
        "AUTORAG_SANDBOX_CPU_SECONDS": str(settings.parser_cpu_limit_seconds),
        "AUTORAG_SANDBOX_OUTPUT_MB": str(MAX_OUTPUT_BYTES // (1024 * 1024)),
        "OCR_ENABLED": "true" if settings.ocr_enabled else "false",
        "OCR_MIN_CHARS_PER_PAGE": str(settings.ocr_min_chars_per_page),
        "MAX_PDF_PAGES": str(settings.max_pdf_pages),
        "VLM_ENABLED": settings.vlm_enabled,
    }
    return env


def parse_in_sandbox(
    fmt: str,
    path: Path,
    *,
    original_name: str,
    settings: Settings,
) -> ParsedDocument:
    """Parsea ``path`` en un subproceso con límites estrictos de recursos."""
    settings.tmp_path.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix="autorag-parse-", dir=str(settings.tmp_path)))
    os.chmod(workdir, 0o700)
    output_path = workdir / "result.json"
    command = [
        sys.executable,
        "-B",
        "-m",
        "app.ingestion.parser_worker",
        fmt,
        str(path),
        original_name,
        str(output_path),
    ]
    timeout = max(1.0, float(settings.parser_timeout_seconds))
    process: subprocess.Popen[bytes] | None = None
    try:
        process = subprocess.Popen(
            command,
            cwd=str(workdir),
            env=_child_env(settings, workdir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            _, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _kill_group(process)
            process.communicate()
            raise ParseError(
                f"El parser excedió el timeout de {timeout:.0f}s y fue terminado"
            ) from exc
        payload = _read_output(output_path)
        if process.returncode != 0 or payload.get("error"):
            message = str(payload.get("message") or "")
            kind = str(payload.get("error") or "ParserError")
            if not payload:
                detail = (stderr or b"")[-500:].decode("utf-8", errors="replace")
                message = detail or f"El parser terminó con código {process.returncode}"
            raise ParseError(f"{kind}: {message}"[:600])
        return ParsedDocument.from_dict(payload)
    finally:
        if process is not None and process.poll() is None:
            _kill_group(process)
        _cleanup(workdir)


def _kill_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # pragma: no cover
        with contextlib.suppress(ProcessLookupError):
            process.kill()


def _read_output(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    size = path.stat().st_size
    if size > MAX_OUTPUT_BYTES:
        raise ParseError("La salida del parser excede el límite permitido")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ParseError("Salida de parsing ilegible") from exc
    if not isinstance(data, dict):
        raise ParseError("Salida de parsing inválida")
    return data


def _cleanup(directory: Path) -> None:
    if not shutil.rmtree(directory, ignore_errors=True) and directory.exists():
        logger.warning("No se pudo limpiar el sandbox de parsing %s", directory)


def sandbox_status(settings: Settings) -> dict[str, Any]:
    return {
        "enabled": settings.parser_sandbox_enabled,
        "timeout_seconds": settings.parser_timeout_seconds,
        "memory_limit_mb": settings.parser_memory_limit_mb,
        "cpu_limit_seconds": settings.parser_cpu_limit_seconds,
        "python": sys.executable,
        "isolation": "subprocess + setrlimit + process group kill",
        "temp_root": str(settings.tmp_path),
    }
