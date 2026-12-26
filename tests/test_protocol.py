import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from harness.link import Hub, source_role
from harness.models import infer
from harness.webapp import create_app


def test_source_gate():
    allowed = {"100.100.10.10": "coder"}
    line = b"PROXY TCP4 100.100.10.10 100.100.10.20 34659 18911\r\n"
    assert source_role(line, allowed) == "coder"
    assert source_role(line.replace(b"10.10", b"10.11"), allowed) is None
    assert source_role(b"not a proxy line\r\n", allowed) is None
    assert source_role(b"PROXY UNKNOWN\r\n", allowed) is None
    assert source_role(line.replace(b"TCP4", b"TCP6"), allowed) is None
    with pytest.raises(ValueError):
        Hub(allowed)


def test_action_scope():
    with pytest.raises(ValueError):
        infer("reviewer", "build", "pick", {})


def test_unknown_peer_is_not_admitted():
    async def exercise():
        h = Hub({"100.100.10.10": "coder", "100.100.10.11": "reviewer"})
        server = await asyncio.start_server(h.accept, "127.0.0.1", 0)
        async with server:
            r, w = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
            w.write(b"PROXY TCP4 100.100.10.12 100.100.10.20 33000 18911\r\n")
            await w.drain()
            assert not await asyncio.wait_for(r.read(), 2)
            w.close()
            await w.wait_closed()
            assert not h.workers

    asyncio.run(exercise())


def test_console_contract(tmp_path):
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8911") as c:
        assert c.get("/api/state", headers={"host": "external.invalid"}).status_code == 400
        assert not c.get("/api/state").json()["ready"]
        req = {"mode": "fixture", "keys": ["pick"]}
        hdr = {"x-harness": "1"}
        assert c.post("/api/runs", json=req).status_code == 403
        assert (
            c.post("/api/runs", headers={**hdr, "origin": "http://other.invalid"}, json=req).status_code
            == 403
        )
        assert (
            c.post("/api/runs", headers=hdr, json={"mode": "live", "keys": ["pick"]}).status_code == 503
        )
        assert c.post("/api/runs", headers=hdr, json={**req, "keys": ["ghost"]}).status_code == 422
        assert c.post("/api/runs", headers=hdr, json={**req, "url": "unused"}).status_code == 422
        reply = c.post("/api/runs", headers=hdr, json=req)
        assert reply.status_code == 202
        url = "/api/runs/" + reply.json()["id"]
        deadline = time.monotonic() + 20
        while (report := c.get(url).json())["status"] == "running" and time.monotonic() < deadline:
            time.sleep(0.04)
        assert report["status"] == "done"
        result = c.get(url + "/files/report.json")
        assert json.loads(result.content) == report
        assert c.get(url + "/files/secret").status_code == 404
        assert c.get(url + "/files/bundle.zip").content.startswith(b"PK")
