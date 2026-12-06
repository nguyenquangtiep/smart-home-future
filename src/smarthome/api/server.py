"""Production Uvicorn entry point: ``python -m smarthome.api.server [--host H] [--port P]``.

Pins the realtime transport settings approved in LLD P0-08 §6 (verified against Uvicorn
0.54 with the tests in ``tests/integration/test_s2_stream_uvicorn.py``):

* ``websockets-sansio``: the implementation Uvicorn's ``auto`` already selects. The legacy
  ``websockets`` implementation is deprecated by Uvicorn and is not used.
* Ping every 20 s, close the peer (1011) when no pong arrives within 10 s.
* Per-message deflate disabled (CPU, and compression side channels on presence data).
* Inbound messages above 4 KiB are refused by the protocol layer with 1009; every inbound
  application message is refused by the stream route anyway (1008).
* Graceful shutdown 5 s. On shutdown Uvicorn itself closes open WebSockets with 1012 before the
  application's lifespan shutdown runs; streams still open at lifespan shutdown get 1001.
* ``proxy_headers`` off: forwarded headers are honoured only by the application's
  ``ProxyHeadersMiddleware`` for ``SMARTHOME_TRUSTED_PROXY_IPS``, never by Uvicorn's default
  trust of 127.0.0.1.

TLS (``wss``) is terminated by the reverse proxy; its idle timeout must exceed 60 s so the
20 s ping keeps idle streams open (see docs/10_devops/DEPLOYMENT.md).
"""

import argparse
from typing import Any

import uvicorn

WS_IMPLEMENTATION = "websockets-sansio"
WS_PING_INTERVAL_S = 20.0
WS_PING_TIMEOUT_S = 10.0
WS_MAX_MESSAGE_BYTES = 4096
GRACEFUL_SHUTDOWN_S = 5


def server_config(
    app: Any = "smarthome.api.main:app", host: str = "127.0.0.1", port: int = 8000, **overrides: Any
) -> uvicorn.Config:
    options: dict[str, Any] = {
        "host": host,
        "port": port,
        "ws": WS_IMPLEMENTATION,
        "ws_ping_interval": WS_PING_INTERVAL_S,
        "ws_ping_timeout": WS_PING_TIMEOUT_S,
        "ws_per_message_deflate": False,
        "ws_max_size": WS_MAX_MESSAGE_BYTES,
        "timeout_graceful_shutdown": GRACEFUL_SHUTDOWN_S,
        "proxy_headers": False,
        "server_header": False,
    }
    options.update(overrides)
    return uvicorn.Config(app, **options)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the Smart Home Future API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    uvicorn.Server(server_config(host=args.host, port=args.port)).run()


if __name__ == "__main__":  # pragma: no cover
    main()
