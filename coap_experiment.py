"""
Emulation experiment: real CoAP stacks (aiocoap, RFC 7252 defaults) talking through
a lossy UDP proxy that drops every datagram independently with probability p.

    scale clients (aiocoap) --UDP--> lossy proxy :5684 --UDP--> CoAP server :5683 (/weight)
                            <------- (drops with p) <-------

Everything runs on one machine (localhost): a laptop with Python 3.10+, WSL,
or the Raspberry Pi itself. Only requirement: pip install aiocoap

Usage:
    python coap_experiment.py                          # default sweep, both modes
    python coap_experiment.py --loss 0 0.04 0.1 0.2 --scales 10 --readings 50
Results are printed and written to results/experiment_results.csv.
"""
import argparse
import asyncio
import os
import csv
import random
import time

# IPv4-friendly transports that also work on Windows and macOS
os.environ.setdefault("AIOCOAP_SERVER_TRANSPORT", "simplesocketserver")
os.environ.setdefault("AIOCOAP_CLIENT_TRANSPORT", "simple6")

import aiocoap
import aiocoap.resource as resource
from aiocoap import Code, Message

SERVER_PORT, PROXY_PORT = 5683, 5684


# ---------------------------------------------------------------- server
class Weight(resource.Resource):
    """Gateway resource: stores readings, counts unique ones (duplicates ignored)."""
    def __init__(self):
        super().__init__()
        self.received = set()

    async def render_post(self, request):
        self.received.add(request.payload.decode())
        return Message(code=Code.CHANGED)


# ---------------------------------------------------------------- lossy proxy
class Stats:
    def __init__(self):
        self.up_in = self.up_drop = self.down_in = self.down_drop = 0


class Upstream(asyncio.DatagramProtocol):
    """One socket towards the server per client, so replies find their way back."""
    def __init__(self, proxy, client_addr):
        self.proxy, self.client_addr = proxy, client_addr

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):        # server -> client
        st = self.proxy.stats
        st.down_in += 1
        if self.proxy.rng.random() < self.proxy.loss:
            st.down_drop += 1
            return
        self.proxy.transport.sendto(data, self.client_addr)


class LossyProxy(asyncio.DatagramProtocol):
    def __init__(self, loss, seed):
        self.loss, self.rng, self.stats, self.up = loss, random.Random(seed), Stats(), {}

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):        # client -> server
        self.stats.up_in += 1
        if self.rng.random() < self.loss:
            self.stats.up_drop += 1
            return
        if addr not in self.up:
            self.up[addr] = asyncio.ensure_future(self._open(addr))
        asyncio.ensure_future(self._forward(addr, data))

    async def _open(self, addr):
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: Upstream(self, addr), remote_addr=("127.0.0.1", SERVER_PORT))
        return transport

    async def _forward(self, addr, data):
        (await self.up[addr]).sendto(data)

    def close(self):
        for fut in self.up.values():
            if fut.done():
                fut.result().close()
        self.transport.close()


# ---------------------------------------------------------------- one scale
async def scale(ctx, scale_id, run_id, readings, mode, delays):
    for seq in range(readings):
        payload = f"{run_id}:{scale_id}:{seq}".encode()
        uri = f"coap://127.0.0.1:{PROXY_PORT}/weight"
        if mode == "CON":
            msg = Message(code=Code.POST, uri=uri, payload=payload, transport_tuning=aiocoap.Reliable)
            t0 = time.monotonic()
            try:
                await ctx.request(msg).response
                delays.append(time.monotonic() - t0)
            except Exception:
                pass                                # gave up after MAX_RETRANSMIT
        else:
            # NON + No-Response option (RFC 7967, value 26): pure fire-and-forget
            msg = Message(code=Code.POST, uri=uri, payload=payload, transport_tuning=aiocoap.Unreliable, no_response=26)
            req = ctx.request(msg)
            req.response.add_done_callback(lambda f: f.cancelled() or f.exception())  # silence shutdown noise
            try:
                await asyncio.wait_for(asyncio.shield(req.response), timeout=0.05)
            except Exception:
                pass


async def run_point(proxy, loss, mode, scales, readings, site_res, seed):
    proxy.loss, proxy.rng, proxy.stats = loss, random.Random(seed), Stats()
    run_id = f"{mode}-{loss}"
    clients = [await aiocoap.Context.create_client_context() for _ in range(scales)]
    delays = []
    t0 = time.monotonic()
    await asyncio.gather(*(scale(c, i, run_id, readings, mode, delays) for i, c in enumerate(clients)))
    await asyncio.sleep(0.3)
    elapsed = time.monotonic() - t0
    for c in clients:
        await c.shutdown()

    n = scales * readings
    delivered = sum(1 for r in site_res.received if r.startswith(run_id + ":"))
    st = proxy.stats
    acks_received = st.down_in - st.down_drop
    return {
        "mode": mode, "loss_p": loss, "readings": n,
        "delivered_pct": 100 * delivered / n,
        "lost": n - delivered,
        "sends_per_reading": st.up_in / n,
        "frames_per_reading": (st.up_in + acks_received) / n,
        "mean_delay_s": sum(delays) / len(delays) if delays else 0.0,
        "run_time_s": elapsed,
    }


async def main(args):
    weight = Weight()
    site = resource.Site()
    site.add_resource(["weight"], weight)
    server = await aiocoap.Context.create_server_context(site, bind=("127.0.0.1", SERVER_PORT))
    proxy = LossyProxy(0.0, args.seed)
    await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: proxy, local_addr=("127.0.0.1", PROXY_PORT))
    rows = []
    for i, loss in enumerate(args.loss):
        for mode in args.modes:
            r = await run_point(proxy, loss, mode, args.scales, args.readings, weight, args.seed + i)
            rows.append(r)
            print(f"{mode} p={loss:.2f}: delivered {r['delivered_pct']:6.2f}%  lost {r['lost']:3d}  "
                  f"sends/reading {r['sends_per_reading']:.3f}  frames/reading {r['frames_per_reading']:.3f}  "
                  f"mean delay {r['mean_delay_s']:.2f} s  ({r['run_time_s']:.0f} s)", flush=True)
    proxy.close()
    await server.shutdown()
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print("saved", args.out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--loss", type=float, nargs="+", default=[0.0, 0.04, 0.10, 0.20])
    ap.add_argument("--modes", nargs="+", default=["CON", "NON"], choices=["CON", "NON"])
    ap.add_argument("--scales", type=int, default=10)
    ap.add_argument("--readings", type=int, default=50, help="readings per scale and point")
    ap.add_argument("--seed", type=int, default=7264)
    ap.add_argument("--out", default="results/experiment_results.csv")
    asyncio.run(main(ap.parse_args()))
