"""Private JSON-lines transport. The only inbound socket is a loopback Tailscale Serve target.
The role is selected from the original transport IP, not from a claimed client name.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import re
import subprocess
import time
import uuid

from . import models
from .suite import selected

PORT = 18911
TARGET = 18912
LIMIT = 196608
NETWORK = ipaddress.ip_network("100.64.0.0/10")


def peer_ip(name):
    if not name or not re.fullmatch(r"[A-Za-z0-9-]+", name):
        raise ValueError("use an exact Tailscale machine label")
    raw = subprocess.check_output(["tailscale", "status", "--json"], timeout=12)
    data = json.loads(raw)
    matches = [
        peer
        for peer in data["Peer"].values()
        if peer.get("DNSName", "").split(".")[0].lower() == name.lower()
    ]
    if len(matches) != 1:
        raise ValueError("expected one paired device")
    return next(ip for ip in matches[0]["TailscaleIPs"] if ipaddress.ip_address(ip) in NETWORK)


def source_role(line, allow):
    if not line.endswith(b"\r\n") or len(line) > 108:
        return None
    fields = line.decode("ascii").strip().split()
    if len(fields) != 6 or fields[:2] != ["PROXY", "TCP4"]:
        return None
    if ipaddress.ip_address(fields[2]) not in NETWORK:
        return None
    return allow.get(fields[2])


async def receive(reader, timeout=40):
    raw = await asyncio.wait_for(reader.readline(), timeout)
    if not raw or len(raw) > LIMIT:
        raise ConnectionError("link lost")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise TypeError("message")
    return data


async def send(writer, data):
    packet = (
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        + b"\n"
    )
    if len(packet) > LIMIT:
        raise ValueError("frame too large")
    writer.write(packet)
    await asyncio.wait_for(writer.drain(), 12)


async def close(writer):
    writer.close()
    with contextlib.suppress(Exception):
        await asyncio.wait_for(writer.wait_closed(), 3)


def off(role):
    return {"role": role, "model": models.TAGS[role], "ready": False, "loaded": False, "vram_mib": 0}


def snapshot(nodes):
    return [nodes.get(role, off(role)) for role in models.TAGS]


class Hub:
    def __init__(self, allow):
        if len(allow) != 2 or set(allow.values()) != {"coder", "reviewer"}:
            raise ValueError("two distinct worker addresses required")
        self.allow = allow
        self.workers = {}
        self.pending = {}
        self.nodes = {}
        self.active = None
        self.job = None

    async def heartbeat(self):
        while True:
            self.nodes["lead"] = await asyncio.to_thread(models.status, "lead")
            for w in list(self.workers.values()):
                try:
                    await send(w, {"op": "state", "nodes": snapshot(self.nodes), "active": self.active})
                except (OSError, TimeoutError):
                    w.close()
            await asyncio.sleep(4)

    async def call(self, role, phase, key, context):
        if role == "lead":
            return await asyncio.to_thread(models.infer, role, phase, key, context)
        ident = uuid.uuid4().hex
        result = asyncio.get_running_loop().create_future()
        self.pending[ident] = (role, result)
        try:
            await send(
                self.workers[role],
                {"op": "infer", "action": phase, "key": key, "data": context, "id": ident},
            )
            return await asyncio.wait_for(result, 185)
        finally:
            self.pending.pop(ident, None)

    async def evaluate(self, rid, keys, owner):
        from .flow import Run

        async def emit(event):
            await send(owner, {"op": "event", "run": rid, "event": event})

        self.active = rid
        try:
            self.nodes["lead"] = await asyncio.to_thread(models.status, "lead")
            if not all(n["ready"] for n in snapshot(self.nodes)):
                raise ConnectionError("not ready")
            await Run(rid, "live", self.call, emit).execute(keys)
        except Exception as exc:  # noqa: BLE001 - isolate a run and send only the exception class
            with contextlib.suppress(Exception):
                await emit({"type": "error", "error": type(exc).__name__})
        finally:
            self.active = None

    async def accept(self, reader, writer):
        role = None
        try:
            role = source_role(await asyncio.wait_for(reader.readline(), 5), self.allow)
            if not role or role in self.workers:
                return
            self.workers[role] = writer
            await send(writer, {"op": "welcome", "role": role})
            while True:
                msg = await receive(reader)
                op = msg["op"]
                if op == "node":
                    node = msg["node"]
                    if node.get("model") != models.TAGS[role] or node.get("role") != role:
                        break
                    self.nodes[role] = node
                elif op == "result":
                    pending = self.pending.get(msg["id"])
                    if pending and pending[0] == role and not pending[1].done():
                        if msg.get("error"):
                            pending[1].set_exception(RuntimeError("worker inference failed"))
                        else:
                            pending[1].set_result(msg["answer"])
                elif op == "start" and role == "coder":
                    rid = msg["run"]
                    if not re.fullmatch("[a-f0-9]{16}", rid):
                        break
                    selected(msg["keys"])
                    if self.job and not self.job.done():
                        await send(
                            writer,
                            {"op": "event", "run": rid, "event": {"type": "error", "error": "Busy"}},
                        )
                    else:
                        self.job = asyncio.create_task(self.evaluate(rid, msg["keys"], writer))
                else:
                    break
        except (OSError, TimeoutError, KeyError, ValueError, TypeError, StopIteration, AttributeError):
            pass
        finally:
            if self.workers.get(role) is writer:
                self.workers.pop(role, None)
                self.nodes.pop(role, None)
                for which, fut in list(self.pending.values()):
                    if which == role and not fut.done():
                        fut.set_exception(ConnectionError("worker lost"))
                if role == "coder" and self.job and not self.job.done():
                    self.job.cancel()
            await close(writer)

    async def run(self):
        import langgraph.graph  # noqa: F401

        server = await asyncio.start_server(self.accept, "127.0.0.1", TARGET, limit=LIMIT)
        async with server:
            await asyncio.gather(server.serve_forever(), self.heartbeat())


class Worker:
    """An outbound-only worker. Only the coding worker also carries console requests."""

    def __init__(self, role, host, on_event=None):
        self.role = role
        self.host = host
        self.on_event = on_event
        self.writer = None
        self.nodes = snapshot({})
        self.active = None
        self.last = 0
        self.inflight = None

    def connected(self):
        return self.writer is not None and time.monotonic() - self.last < 25

    def ready(self):
        return self.connected() and all(n["ready"] for n in self.nodes)

    async def start(self, rid, keys):
        if self.role != "coder" or not self.ready() or self.inflight:
            raise ConnectionError("workers unavailable")
        self.inflight = rid
        try:
            await send(self.writer, {"op": "start", "run": rid, "keys": keys})
        except BaseException:
            self.inflight = None
            raise

    async def announce(self, w):
        while True:
            node = await asyncio.to_thread(models.status, self.role)
            await send(w, {"op": "node", "node": node})
            await asyncio.sleep(7)

    async def respond(self, w, msg):
        try:
            answer = await asyncio.to_thread(
                models.infer, self.role, msg["action"], msg["key"], msg["data"]
            )
            response = {"answer": answer}
        except Exception as exc:  # noqa: BLE001 - a failed model call must not stop the worker
            response = {"error": type(exc).__name__}
        with contextlib.suppress(Exception):
            await send(w, {"op": "result", "id": msg["id"], **response})

    async def session(self, reader, w):
        greeting = await receive(reader, 10)
        if greeting != {"op": "welcome", "role": self.role}:
            raise ValueError("wrong worker role")
        self.writer = w
        ping = asyncio.create_task(self.announce(w))
        job = None
        try:
            while True:
                msg = await receive(reader)
                if msg["op"] == "state":
                    self.last = time.monotonic()
                    self.nodes = msg["nodes"]
                    self.active = msg["active"]
                elif msg["op"] == "infer":
                    if job and not job.done():
                        raise RuntimeError("overlapping inference")
                    job = asyncio.create_task(self.respond(w, msg))
                elif msg["op"] == "event" and self.on_event and self.inflight == msg["run"]:
                    if msg["event"]["type"] in ("complete", "error"):
                        self.inflight = None
                    self.on_event(msg["run"], msg["event"])
                else:
                    raise ValueError("unexpected message")
        finally:
            ping.cancel()
            if job:
                job.cancel()
            await asyncio.gather(ping, *([job] if job else []), return_exceptions=True)
            self.writer = None
            self.nodes = snapshot({})
            self.active = None
            if self.inflight and self.on_event:
                self.on_event(self.inflight, {"type": "error", "error": "LinkLost"})
                self.inflight = None

    async def run(self):
        while True:
            try:
                reader, w = await asyncio.wait_for(
                    asyncio.open_connection(self.host, PORT, limit=LIMIT), 10
                )
                try:
                    await self.session(reader, w)
                finally:
                    await close(w)
            except (
                OSError,
                TimeoutError,
                RuntimeError,
                KeyError,
                ValueError,
                TypeError,
                AttributeError,
            ):
                pass
            await asyncio.sleep(4)
