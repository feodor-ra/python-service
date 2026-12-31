"""Readiness logic shared by every provider (no framework imports)."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Literal, NotRequired, TypedDict

type Probe = Callable[[], Awaitable[None]]
type Status = Literal["ok", "unavailable"]


class ProbeResult(TypedDict):
    status: Status
    checks: list[str] | str
    failed: NotRequired[list[str]]


async def run_probes(probes: dict[str, Probe], deadline: timedelta) -> tuple[int, ProbeResult]:
    """Run the probes in parallel under one deadline; report 503 with the failed names."""
    if not probes:  # nothing to probe: the process is ready by definition
        return 200, {"status": "ok", "checks": "none"}
    results = await asyncio.gather(
        *(asyncio.wait_for(probe(), timeout=deadline.total_seconds()) for probe in probes.values()),
        return_exceptions=True,
    )
    failed = sorted(name for name, result in zip(probes, results, strict=True) if isinstance(result, BaseException))
    if failed:
        return 503, {"status": "unavailable", "failed": failed, "checks": sorted(probes)}
    return 200, {"status": "ok", "checks": sorted(probes)}
