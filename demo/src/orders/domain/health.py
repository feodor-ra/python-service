"""Readiness logic shared by every provider (no framework imports)."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Literal

from pydantic import Field

from .models import ResponseModel

type Probe = Callable[[], Awaitable[None]]
type Status = Literal["ok", "unavailable"]


class LivenessResult(ResponseModel):
    status: Literal["ok"]


class ProbeResult(ResponseModel):
    status: Status
    checks: list[str] | Literal["none"]
    failed: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)


async def run_probes(probes: dict[str, Probe], deadline: timedelta) -> tuple[int, ProbeResult]:
    """Run the probes in parallel under one deadline; report 503 with the failed names."""
    if not probes:  # nothing to probe: the process is ready by definition
        return 200, ProbeResult(status="ok", checks="none")
    results = await asyncio.gather(
        *(asyncio.wait_for(probe(), timeout=deadline.total_seconds()) for probe in probes.values()),
        return_exceptions=True,
    )
    failed = sorted(name for name, result in zip(probes, results, strict=True) if isinstance(result, BaseException))
    if failed:
        return 503, ProbeResult(status="unavailable", checks=sorted(probes), failed=failed)
    return 200, ProbeResult(status="ok", checks=sorted(probes))
