"""One service process of a golden run (ADR-0024, G5), started by golden_guard.start_services(): the port's in-process
adapter behind libs/common/rpc.py, under the golden's guards (no network, no child process), with the channel folder /
config the golden set in its own process. Each call is appended to env DUTI_GOLDEN_RPC_LOG when set (the test checks the
golden really went through RPC).

  python golden_service.py <sandbox> <service> <port> <channels dir> <channel config>
"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

SANDBOX, NAME, PORT, CHANNELS, CONFIG = sys.argv[1:6]
sys.path.insert(0, SANDBOX)

import golden_guard  # noqa: E402,F401  (guards first)

from libs.common import ports, rpc  # noqa: E402
from libs.contracts import channels  # noqa: E402

channels.DIR, channels.CONFIG = Path(CHANNELS), Path(CONFIG)
# The other service processes of this run are reachable (qa asks catalog): their ports, like the golden's own
for _key, _url in os.environ.items():
    if _key.startswith("DUTI_SVC_") and _key.endswith("_URL"):
        golden_guard.ALLOWED_PORTS.add(int(_url.rsplit(":", 1)[1]))
if NAME == "qa" and os.environ.get("DUTI_GOLDEN_LINKS_OK") == "1":   # what the golden patched in its own process
    from services.qa import link_check
    link_check._fetch = lambda url, method, timeout: 200
    link_check._online = lambda: True
LOG = os.environ.get("DUTI_GOLDEN_RPC_LOG")


class Logged:
    def __init__(self, inner):
        self._inner = inner

    def __getattr__(self, name):
        fn = getattr(self._inner, name)

        def call(*a, **kw):
            if LOG:
                with open(LOG, "a", encoding="utf-8") as f:
                    f.write(f"{NAME}.{name}\n")
            return fn(*a, **kw)
        return call


def _adapter():
    module, _, cls = ports.ADAPTERS[NAME].partition(":")
    return Logged(getattr(importlib.import_module(module), cls)())


if __name__ == "__main__":
    module, _, proto = ports.PROTOCOLS[NAME].partition(":")
    rpc.serve(NAME, _adapter, getattr(importlib.import_module(module), proto), ["--port", PORT])
