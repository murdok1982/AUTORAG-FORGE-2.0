"""Gestor de recursos locales: RAM, CPU, disco, GPU y perfiles."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Profile = Literal["ECO", "BALANCED", "PERFORMANCE", "MANUAL"]


@dataclass
class ResourceLimits:
    profile: Profile
    max_jobs: int
    max_llm_calls: int
    embedding_batch: int
    num_ctx: int
    rerank_enabled: bool


@dataclass
class ResourceSnapshot:
    ram_total_mb: int
    ram_available_mb: int
    disk_free_gb: float
    disk_total_gb: float
    cpu_count: int
    load_1m: float
    vram_mb: int | None
    vram_detectable: bool
    gpu_names: list[str] = field(default_factory=list)
    profile: str = "BALANCED"

    def as_dict(self) -> dict[str, Any]:
        return {
            "ram_total_mb": self.ram_total_mb,
            "ram_available_mb": self.ram_available_mb,
            "disk_free_gb": round(self.disk_free_gb, 1),
            "disk_total_gb": round(self.disk_total_gb, 1),
            "cpu_count": self.cpu_count,
            "load_1m": round(self.load_1m, 2),
            "vram_mb": self.vram_mb,
            "vram_detectable": self.vram_detectable,
            "gpu_names": self.gpu_names,
            "profile": self.profile,
        }


def _meminfo() -> tuple[int, int]:
    total_kb = 0
    available_kb = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                available_kb = int(line.split()[1])
    if total_kb == 0:  # pragma: no cover - plataformas no Linux
        total_kb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024
        available_kb = total_kb // 2
    return total_kb // 1024, available_kb // 1024


def _gpu_info() -> tuple[int | None, bool, list[str]]:
    names: list[str] = []
    vram_mb: int | None = None
    if Path("/dev/nvidia0").exists():
        names.append("NVIDIA (detectada por /dev/nvidia0; VRAM no legible sin nvidia-smi)")
    amd = Path("/sys/class/drm")
    if amd.exists():
        for card in amd.glob("card[0-9]"):
            vendor = card / "device" / "vendor"
            try:
                if vendor.exists() and vendor.read_text().strip() == "0x1002":
                    names.append("AMD GPU")
            except OSError:
                continue
    return vram_mb, False, names


class ResourceManager:
    def __init__(self, storage_path: Path, profile: str = "BALANCED") -> None:
        self.storage_path = storage_path
        self._limits = self._limits_for(profile)

    def _limits_for(self, profile: str) -> ResourceLimits:
        if profile == "ECO":
            return ResourceLimits("ECO", 1, 1, 4, 2048, False)
        if profile == "PERFORMANCE":
            return ResourceLimits("PERFORMANCE", 2, 2, 32, 8192, True)
        if profile == "MANUAL":
            return ResourceLimits("MANUAL", 1, 1, 8, 4096, True)
        return ResourceLimits("BALANCED", 1, 1, 8, 4096, True)

    @property
    def limits(self) -> ResourceLimits:
        return self._limits

    def apply_profile(self, profile: str) -> ResourceLimits:
        self._limits = self._limits_for(profile)
        return self._limits

    def snapshot(self) -> ResourceSnapshot:
        total_mb, available_mb = _meminfo()
        usage = shutil.disk_usage(self.storage_path)
        vram, detectable, gpus = _gpu_info()
        try:
            load = os.getloadavg()[0]
        except OSError:  # pragma: no cover
            load = 0.0
        return ResourceSnapshot(
            ram_total_mb=total_mb,
            ram_available_mb=available_mb,
            disk_free_gb=usage.free / (1024**3),
            disk_total_gb=usage.total / (1024**3),
            cpu_count=os.cpu_count() or 1,
            load_1m=load,
            vram_mb=vram,
            vram_detectable=detectable,
            gpu_names=gpus,
            profile=self._limits.profile,
        )

    def can_accept_work(self) -> bool:
        snapshot = self.snapshot()
        return snapshot.ram_available_mb > 1024 and snapshot.disk_free_gb > 1.0

    def backpressure_reason(self) -> str | None:
        snapshot = self.snapshot()
        if snapshot.ram_available_mb <= 1024:
            return "RAM disponible por debajo de 1 GiB"
        if snapshot.disk_free_gb <= 1.0:
            return "Espacio en disco por debajo de 1 GiB"
        return None
