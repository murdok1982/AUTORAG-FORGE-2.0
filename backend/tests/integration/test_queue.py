from __future__ import annotations

from pathlib import Path

import pytest

from app.bootstrap import start_services
from app.config import Settings
from app.core.container import ServiceContainer
from app.ingestion.parsers.documents import TextParser
from app.pipeline.runner import JobCancelled, PipelineRunner


@pytest.mark.asyncio
async def test_lease_recovery_and_dlq(container: ServiceContainer) -> None:
    job = container.jobs.create(job_type="ingest", payload={"x": 1}, max_attempts=2)
    claimed = container.jobs.claim_next("worker-a", lease_seconds=1)
    assert claimed is not None
    assert claimed["id"] == job["id"]
    assert claimed["status"] == "running"
    assert claimed["attempts"] == 1
    container.db.execute(
        "UPDATE jobs SET lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id=?", (job["id"],)
    )
    recovered = container.jobs.recover_expired(retry_limit=2)
    assert recovered["recovered"] == 1
    requeued = container.jobs.get(job["id"])
    assert requeued["status"] == "queued"
    assert requeued["lease_owner"] is None

    container.db.execute(
        "UPDATE jobs SET status='running', attempts=2, "
        "lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id=?",
        (job["id"],),
    )
    recovered = container.jobs.recover_expired(retry_limit=2)
    assert recovered["dead"] == 1
    dead = container.jobs.get(job["id"])
    assert dead["status"] == "dead"
    assert container.jobs.stats()["dead_letters"] == 1


@pytest.mark.asyncio
async def test_fail_retries_then_dead_letter(container: ServiceContainer) -> None:
    job = container.jobs.create(job_type="ingest", max_attempts=2)
    container.jobs.claim_next("w", lease_seconds=30)
    assert container.jobs.fail(job["id"], "boom", retry_limit=2) == "queued"
    container.db.execute(
        "UPDATE jobs SET attempts=2, status='running' WHERE id=?", (job["id"],)
    )
    assert container.jobs.fail(job["id"], "boom final", retry_limit=2) == "dead"
    stats = container.jobs.stats()
    assert stats["dead_letters"] == 1
    assert container.jobs.get(job["id"])["status"] == "dead"


@pytest.mark.asyncio
async def test_resume_after_crash_skips_completed_stages(
    settings: Settings, fixtures: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    container = ServiceContainer(settings)
    await container.startup()
    await start_services(container)
    calls = {"parse": 0}
    original_parse = TextParser.parse

    def counting_parse(self, path, *, original_name):  # type: ignore[no-untyped-def]
        calls["parse"] += 1
        return original_parse(self, path, original_name=original_name)

    monkeypatch.setattr(TextParser, "parse", counting_parse)
    with fixtures["txt"].open("rb") as handle:
        result = await container.ingestion.ingest_upload(handle, "sample.txt")
    job_id = result["job"]["id"]
    runner = PipelineRunner(container)

    async def failing_index(doc, parsed_path, job_id_inner):  # type: ignore[no-untyped-def]
        raise RuntimeError("fallo simulado de embeddings")

    monkeypatch.setattr(runner, "_stage_index", failing_index)
    with pytest.raises(RuntimeError, match="fallo simulado"):
        await runner.run(job_id)
    stages = {stage["stage"]: stage for stage in container.jobs.stages(job_id)}
    assert stages["VALIDATE"]["status"] == "done"
    assert stages["PARSE"]["status"] == "done"
    assert stages["CHUNK"]["status"] == "done"
    assert stages["INDEX"]["status"] == "failed"
    assert calls["parse"] == 1

    resumed = PipelineRunner(container)
    output = await resumed.run(job_id)
    assert calls["parse"] == 1, "el parser no debe repetirse tras reanudar"
    assert output["PARSE"] == {"resumed": True}
    assert output["CHUNK"] == {"resumed": True}
    stages = {stage["stage"]: stage for stage in container.jobs.stages(job_id)}
    assert stages["INDEX"]["status"] == "done"
    assert container.documents.get(result["document"]["id"])["status"] == "READY"
    await container.shutdown()


@pytest.mark.asyncio
async def test_cooperative_cancellation(
    settings: Settings, fixtures: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    container = ServiceContainer(settings)
    await container.startup()
    await start_services(container)
    with fixtures["txt"].open("rb") as handle:
        result = await container.ingestion.ingest_upload(handle, "sample.txt")
    job_id = result["job"]["id"]
    runner = PipelineRunner(container)

    async def validate_then_cancel(doc, parsed_path, job_id_inner):  # type: ignore[no-untyped-def]
        container.jobs.request_cancel(job_id_inner)
        return {"status": "validated"}

    monkeypatch.setattr(runner, "_stage_validate", validate_then_cancel)
    with pytest.raises(JobCancelled):
        await runner.run(job_id)
    stages = {stage["stage"]: stage for stage in container.jobs.stages(job_id)}
    assert stages["VALIDATE"]["status"] == "done"
    assert "PARSE" not in stages
    await container.shutdown()


@pytest.mark.asyncio
async def test_scan_inbox_queues_and_deduplicates(
    settings: Settings, fixtures: dict[str, Path]
) -> None:
    container = ServiceContainer(settings)
    await container.startup()
    await start_services(container)
    container.settings.inbox_path.mkdir(parents=True, exist_ok=True)
    target = container.settings.inbox_path / "inbox.txt"
    target.write_bytes(fixtures["txt"].read_bytes())
    first = await container.ingestion.scan_inbox()
    assert first["queued"] == 1
    second = await container.ingestion.scan_inbox()
    assert second["queued"] == 0
    assert second["duplicates"] == 1
    assert container.documents.stats()["total"] == 1
    await container.shutdown()


@pytest.mark.asyncio
async def test_retry_resets_job(container: ServiceContainer) -> None:
    job = container.jobs.create(job_type="ingest")
    container.jobs.claim_next("w", lease_seconds=30)
    container.jobs.fail(job["id"], "error", retry_limit=5)
    retried = container.jobs.retry(job["id"])
    assert retried["status"] == "queued"
    assert retried["error"] is None
