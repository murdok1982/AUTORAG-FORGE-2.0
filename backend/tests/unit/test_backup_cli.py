from __future__ import annotations

import argparse
import asyncio
import json

import pytest

from app.backup import cli


class FakeContainer:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    async def startup(self) -> None:
        self.started = True

    async def shutdown(self) -> None:
        self.stopped = True


class FakeService:
    def __init__(self, container: FakeContainer) -> None:
        self.container = container

    async def create_backup(self) -> dict[str, str]:
        return {"id": "bkp_1"}

    def list_backups(self) -> list[dict[str, str]]:
        return [{"id": "bkp_1"}]

    def verify_backup(self, backup_id: str) -> dict[str, object]:
        return {"id": backup_id, "valid": True}

    async def restore_backup(self, backup_id: str, target: str | None) -> dict[str, object]:
        return {"id": backup_id, "target": target, "restored": True}


@pytest.fixture
def fake_cli(monkeypatch: pytest.MonkeyPatch) -> FakeContainer:
    container = FakeContainer()
    monkeypatch.setattr(cli, "get_settings", lambda: object())
    monkeypatch.setattr(cli, "ServiceContainer", lambda settings: container)
    monkeypatch.setattr(cli, "BackupService", FakeService)
    return container


def _args(**kwargs: object) -> argparse.Namespace:
    base = {"command": "list", "backup_id": None, "target_dir": None}
    base.update(kwargs)
    return argparse.Namespace(**base)


@pytest.mark.parametrize("command", ["create", "list"])
def test_cli_commands_without_backup_id(
    fake_cli: FakeContainer, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    assert asyncio.run(cli._run(_args(command=command))) == 0
    output = json.loads(capsys.readouterr().out)
    assert output
    assert fake_cli.started and fake_cli.stopped


def test_cli_verify_and_restore(
    fake_cli: FakeContainer, capsys: pytest.CaptureFixture[str]
) -> None:
    assert asyncio.run(cli._run(_args(command="verify", backup_id="bkp_1"))) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True
    assert (
        asyncio.run(
            cli._run(_args(command="restore", backup_id="bkp_1", target_dir="/tmp/restore"))
        )
        == 0
    )
    restored = json.loads(capsys.readouterr().out)
    assert restored["restored"] is True
    assert fake_cli.stopped


def test_cli_unsupported_command(fake_cli: FakeContainer) -> None:
    assert asyncio.run(cli._run(_args(command="explode"))) == 2
    assert fake_cli.stopped


def test_main_parses_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    called: dict[str, object] = {}

    async def fake_run(args: argparse.Namespace) -> int:
        called["command"] = args.command
        called["backup_id"] = args.backup_id
        return 0

    monkeypatch.setattr(cli, "_run", fake_run)
    monkeypatch.setattr("sys.argv", ["autorag-backup", "verify", "bkp_7"])
    assert cli.main() == 0
    assert called == {"command": "verify", "backup_id": "bkp_7"}
