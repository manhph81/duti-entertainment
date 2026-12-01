"""A service process for tests/orchestrator/test_gpu_process.py, named like the one whose Lab took the GPU in its own
process (creative, G5.5): it claims the GPU through ports.orchestrator() — over RPC to the gateway's orchestrator — and
can hold it until it is killed.

  python tests/orchestrator/gpu_child.py --port <p>
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Protocol, runtime_checkable

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


@runtime_checkable
class GpuProbe(Protocol):
    def orchestrator_kind(self) -> str: ...

    def claim(self, owner: str) -> bool: ...

    def holder(self) -> str | None: ...

    def release(self, owner: str) -> None: ...


class Probe:
    def orchestrator_kind(self) -> str:
        from libs.common import ports
        return type(ports.orchestrator()).__name__

    def claim(self, owner: str) -> bool:
        from libs.common import ports
        return ports.orchestrator().gpu_claim(owner)

    def holder(self) -> str | None:
        from libs.common import ports
        return ports.orchestrator().gpu_holder()

    def release(self, owner: str) -> None:
        from libs.common import ports
        ports.orchestrator().gpu_release(owner)


if __name__ == "__main__":
    from libs.common import rpc
    rpc.serve("creative", Probe, GpuProbe, sys.argv[1:])
    threading.Event().wait()
