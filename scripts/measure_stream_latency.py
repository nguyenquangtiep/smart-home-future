"""Local development latency probe for the realtime stream. NOT an M-08 measurement.

Boundaries follow LLD P0-08 §7: ``t0`` just before the simulator delivers a StateReport to
ControlService (on the server's event loop), ``t1`` when the client has parsed the matching
``device.view`` frame. Server and client run in this one process on one machine, so both read
the same high-resolution monotonic clock (``time.perf_counter``). There is no LAN, no target
hardware and not the M-08 workload (10 devices, 8 connections, 10 reports/s for 10 minutes):
treat the output as a smoke check of the delivery path only.

Usage: python scripts/measure_stream_latency.py [--reports 200] [--rate 20] [--connections 2]
"""

import argparse
import asyncio
import json
import statistics
import threading
import time

import uvicorn
from websockets.asyncio.client import connect

from smarthome.api.main import create_app
from smarthome.api.server import server_config
from smarthome.core.config import Settings
from smarthome.domain.capabilities import CapabilityKind

ORIGIN = "https://measure.local"
HOME = "home-demo"
DEVICE = "dev-living-light"


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


async def main(args: argparse.Namespace) -> None:
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            dev_identity_enabled=True,
            allowed_origins=(ORIGIN,),
            log_level="WARNING",
        )  # fmt: skip
    )
    server = uvicorn.Server(server_config(app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    loop = server.servers[0].get_loop()
    url = f"ws://127.0.0.1:{port}/api/v1/homes/{HOME}/stream"
    headers = [("Origin", ORIGIN), ("X-Dev-User", "user-owner")]
    sent: dict[int, float] = {}
    latencies: list[list[float]] = [[] for _ in range(args.connections)]

    async def reader(index: int, ws) -> None:
        await ws.recv()  # snapshot
        while True:
            raw = await ws.recv()
            t1 = time.perf_counter()
            message = json.loads(raw)
            if message["type"] != "device.view" or message["data"]["device"]["id"] != DEVICE:
                continue
            caps = {c["kind"]: c for c in message["data"]["device"]["capabilities"]}
            value = caps["brightness"]["value"]
            if value in sent:
                latencies[index].append((t1 - sent[value]) * 1000)
            if len(latencies[index]) >= args.reports:
                return

    async def report(value: int) -> None:
        sim = app.state.control.gateways["simulator"]
        sent[value] = time.perf_counter()  # t0
        await sim.report(DEVICE, {CapabilityKind.BRIGHTNESS: value})

    sockets = []
    for _ in range(args.connections):
        protocols = ["smarthome.realtime.v1"]
        sockets.append(await connect(url, subprotocols=protocols, additional_headers=headers))
    readers = [asyncio.ensure_future(reader(i, ws)) for i, ws in enumerate(sockets)]
    for i in range(args.reports):
        value = i % 100
        sent.pop(value, None)
        asyncio.run_coroutine_threadsafe(report(value), loop).result(5)
        await asyncio.sleep(1 / args.rate)
        if i % 100 == 99:
            await asyncio.sleep(0.2)  # let readers consume before values repeat
    await asyncio.wait(readers, timeout=10)
    for task in readers:
        task.cancel()
    await asyncio.gather(*readers, return_exceptions=True)
    for ws in sockets:
        await ws.close()
    server.should_exit = True
    thread.join(10)
    samples = [v for per in latencies for v in per]
    print(f"local probe (not M-08): {len(samples)} samples, {args.connections} connections")
    if samples:
        print(
            f"p50={statistics.median(samples):.2f} ms p95={percentile(samples, 95):.2f} ms "
            f"p99={percentile(samples, 99):.2f} ms max={max(samples):.2f} ms"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local stream latency probe (not M-08).")
    parser.add_argument("--reports", type=int, default=100)
    parser.add_argument("--rate", type=float, default=20.0)
    parser.add_argument("--connections", type=int, default=2)
    asyncio.run(main(parser.parse_args()))
