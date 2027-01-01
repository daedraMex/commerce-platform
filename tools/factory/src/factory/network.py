"""Wait for github.com to resolve before a run starts (#429).

The factory's user-level service and its ``Persistent=true`` timer can start
before the network is ready: user units do not wait for
``network-online.target``. Before taking the run lock and doing any work, the
run probes resolution of ``github.com`` every 5 seconds for up to 5 minutes.
The wait is silent when it succeeds and writes no ledger entry; when the limit
runs out it raises, so the run fails through the usual Telegram failure path.
"""

from __future__ import annotations

import socket
import time
from collections.abc import Callable

NETWORK_HOST = "github.com"
PROBE_INTERVAL_SECONDS = 5.0
WAIT_LIMIT_SECONDS = 300.0


class NetworkUnavailable(RuntimeError):
    """github.com did not resolve within the fixed startup wait limit."""


def wait_for_network(
    *,
    probe: Callable[[str], object] = socket.gethostbyname,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    host: str = NETWORK_HOST,
    interval: float = PROBE_INTERVAL_SECONDS,
    limit: float = WAIT_LIMIT_SECONDS,
) -> None:
    started = clock()
    while True:
        try:
            probe(host)
            return
        except OSError:
            pass
        elapsed = clock() - started
        if elapsed >= limit:
            raise NetworkUnavailable(f"{host} did not resolve within {int(limit)} seconds")
        sleep(min(interval, limit - elapsed))
