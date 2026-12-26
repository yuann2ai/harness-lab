"""Exercise transport roles, parallel calls and event order on ephemeral loopback sockets."""

import asyncio
import contextlib
import threading

from harness import models
from harness.fixtures import respond
from harness.link import Hub, Worker, send
from harness.reports import Store
from harness.verify import verify


def test_pair_of_workers_and_real_state_graph(monkeypatch, tmp_path):
    # Model outputs are test doubles. Both branches must run before either can finish.
    fork = threading.Barrier(2, timeout=12)

    def infer(agent, action, key, context):
        assert models.ACTIONS[action] == agent
        if action in ("design", "build"):
            fork.wait()
        return respond(action, key)

    def inventory(role):
        return {"role": role, "model": models.TAGS[role], "digest": "unit", "ready": True}

    monkeypatch.setattr(models, "infer", infer)
    monkeypatch.setattr(models, "status", inventory)

    async def integration():
        store = Store(tmp_path)
        left = Worker("coder", "unused", store.update)
        right = Worker("reviewer", "unused")
        hub = Hub({"100.100.10.10": "coder", "100.100.10.11": "reviewer"})
        hub.nodes["lead"] = inventory("lead")
        listener = await asyncio.start_server(hub.accept, "127.0.0.1", 0)
        clients = []

        async def attach(ip, worker):
            r, w = await asyncio.open_connection("127.0.0.1", listener.sockets[0].getsockname()[1])
            w.write(f"PROXY TCP4 {ip} 100.100.10.20 33000 18911\r\n".encode())
            await w.drain()
            session = asyncio.create_task(worker.session(r, w))
            clients.append((session, w))

        async def until(check):
            async with asyncio.timeout(20):
                while not check():
                    await asyncio.sleep(0.01)

        async with listener:
            try:
                await attach("100.100.10.10", left)
                await attach("100.100.10.11", right)
                await until(lambda: len(hub.nodes) == 3)
                ping = asyncio.create_task(hub.heartbeat())
                await until(left.ready)
                rid = store.new("live", ["pick"], left.nodes)
                await left.start(rid, ["pick"])
                await until(lambda: store.current is None)
                run = store.data[rid]
                assert verify(run)["recovered"] == 1
                assert not hub.pending
                # The validation role cannot initiate jobs, even on a valid connection.
                await send(clients[1][1], {"op": "start", "run": "0" * 16, "keys": ["pick"]})
                await until(lambda: "reviewer" not in hub.workers)
                ping.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await ping
            finally:
                for session, w in clients:
                    session.cancel()
                    w.close()
                await asyncio.gather(*(s for s, _ in clients), return_exceptions=True)
                for _, w in clients:
                    await w.wait_closed()

    asyncio.run(integration())
