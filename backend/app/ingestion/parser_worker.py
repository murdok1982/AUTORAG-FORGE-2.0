"""Worker de parsing aislado.

Se ejecuta en un proceso hijo con límites de CPU, memoria, descriptores y
tamaño de salida. La entrada y la salida son rutas absolutas; el resultado se
serializa a JSON en un directorio temporal privado y el proceso padre aplica
timeout y limpieza.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path


def _apply_limits() -> None:
    try:
        import resource
    except ImportError:  # pragma: no cover - solo Windows
        return
    memory_mb = int(os.environ.get("AUTORAG_SANDBOX_MEMORY_MB", "0") or 0)
    cpu_seconds = int(os.environ.get("AUTORAG_SANDBOX_CPU_SECONDS", "0") or 0)
    output_mb = int(os.environ.get("AUTORAG_SANDBOX_OUTPUT_MB", "256") or 256)
    if memory_mb > 0:
        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    if cpu_seconds > 0:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    file_limit = output_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_limit, file_limit))


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print("uso: parser_worker <fmt> <path> <original_name> <output>", file=sys.stderr)
        return 2
    fmt, raw_path, original_name, raw_output = argv[1:]
    _apply_limits()
    output = Path(raw_output)
    try:
        from app.ingestion.parsers.registry import get_parser

        parser = get_parser(fmt)
        parsed = parser.parse(Path(raw_path), original_name=original_name)
        payload = json.dumps(parsed.to_dict(), ensure_ascii=False)
        if len(payload.encode("utf-8")) > 256 * 1024 * 1024:
            raise RuntimeError("Salida de parsing excesiva")
        output.write_text(payload, encoding="utf-8")
        return 0
    except BaseException as exc:
        with contextlib.suppress(OSError):
            output.write_text(
                json.dumps(
                    {"error": type(exc).__name__, "message": str(exc)[:500]},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
