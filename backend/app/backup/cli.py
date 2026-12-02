"""CLI de backup para operar sin la API en ejecución."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from app.backup.service import BackupService
from app.config import get_settings
from app.core.container import ServiceContainer


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    container = ServiceContainer(settings)
    await container.startup()
    service = BackupService(container)
    try:
        if args.command == "create":
            manifest = await service.create_backup()
            print(json.dumps(manifest, indent=2, ensure_ascii=False))
        elif args.command == "list":
            print(json.dumps(service.list_backups(), indent=2, ensure_ascii=False))
        elif args.command == "verify":
            print(json.dumps(service.verify_backup(args.backup_id), indent=2))
        elif args.command == "restore":
            report = await service.restore_backup(args.backup_id, args.target_dir)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print("Comando no soportado", file=sys.stderr)
            return 2
        return 0
    finally:
        await container.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description="Backups de AutoRAG-Forge 3.0")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("create")
    sub.add_parser("list")
    verify = sub.add_parser("verify")
    verify.add_argument("backup_id")
    restore = sub.add_parser("restore")
    restore.add_argument("backup_id")
    restore.add_argument("--target-dir", default=None)
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
