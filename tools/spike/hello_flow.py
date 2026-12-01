"""G4.1 spike: a workflow shaped like one job (AGENTS.md rule 5: deterministic — timers and activities only).

Three short activities (like intake → research → proposal), a durable timer (like waiting for a quota reset) and a
signal it waits for (like a person approving), with a timeout (5 min) so a forgotten workflow ends by itself.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from temporalio import activity, workflow

TIMER_S = 1                                         # the durable timer of each workflow (latency = total − this)


@activity.defn
async def step(name: str) -> str:
    await asyncio.sleep(0.05)                       # a tiny bit of work; the real ones are subprocesses (G4.2)
    return f"{name}:ok"


@workflow.defn
class HelloJob:
    def __init__(self) -> None:
        self.approved = False

    @workflow.signal
    def approve(self) -> None:
        self.approved = True

    @workflow.query
    def state(self) -> str:
        return "approved" if self.approved else "waiting"

    @workflow.run
    async def run(self, job: str) -> list[str]:
        out = []
        for name in ("intake", "research", "proposal"):
            out.append(await workflow.execute_activity(step, f"{job}/{name}", start_to_close_timeout=timedelta(seconds=30)))
        await workflow.sleep(timedelta(seconds=TIMER_S))               # durable timer
        try:
            await workflow.wait_condition(lambda: self.approved, timeout=timedelta(minutes=5))
        except asyncio.TimeoutError:
            out.append("not-approved")
        return out
