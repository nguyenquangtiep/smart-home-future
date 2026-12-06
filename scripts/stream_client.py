"""Development client for the realtime stream (not the production frontend).

Connects to ``/api/v1/homes/{home}/stream``, feeds every message to the reference
``StreamCache`` (smarthome.realtime.client) and reconnects with the LLD backoff policy.

Usage (local, with the development identity enabled)::

    python scripts/stream_client.py --url ws://127.0.0.1:8000 --home home-demo \
        --origin http://127.0.0.1:8000 --dev-user user-owner

With a real session, pass the cookie value with ``--session`` instead of ``--dev-user``.
The session cookie is sent as a header, never in the URL. Press Ctrl+C to stop.
"""

import argparse
import asyncio
import json
import time

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from smarthome.realtime.client import Applied, ReconnectPolicy, StreamCache

SUBPROTOCOL = "smarthome.realtime.v1"


async def run(args: argparse.Namespace) -> None:
    cache = StreamCache(args.home)
    policy = ReconnectPolicy()
    headers = [("Origin", args.origin)]
    if args.session:
        headers.append(("Cookie", f"smarthome_session={args.session}"))
    if args.dev_user:
        headers.append(("X-Dev-User", args.dev_user))
    url = f"{args.url}/api/v1/homes/{args.home}/stream"
    while True:
        code: int | None = None
        opened = time.monotonic()
        try:
            async with connect(url, subprotocols=[SUBPROTOCOL], additional_headers=headers) as ws:
                cache.connection_opened()
                async for raw in ws:
                    result = cache.apply(json.loads(raw))
                    print(f"{result.value:<12} seq={cache.seq} state={cache.state}")
                    if result in (Applied.DESYNC, Applied.INCOMPATIBLE):
                        print(f"stop applying: {cache.reason}")
                        break
        except InvalidStatus as exc:
            print(f"handshake refused: HTTP {exc.response.status_code}; check the session")
            return
        except ConnectionClosed as exc:
            code = exc.rcvd.code if exc.rcvd else None
            print(f"closed code={code} reason={exc.rcvd.reason if exc.rcvd else ''}")
        cache.connection_lost()
        policy.connected_for(time.monotonic() - opened)
        delay = policy.next_delay(code)
        if delay is None or cache.state == "incompatible":
            print("not reconnecting (authorization or incompatible schema)")
            return
        print(f"reconnecting in {delay:.1f} s")
        await asyncio.sleep(delay)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="ws://127.0.0.1:8000")
    parser.add_argument("--home", default="home-demo")
    parser.add_argument("--origin", required=True)
    parser.add_argument("--session", help="value of the smarthome_session cookie")
    parser.add_argument("--dev-user", help="local/test only, with the dev identity enabled")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
