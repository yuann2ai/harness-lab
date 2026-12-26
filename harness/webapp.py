"""Loopback-only UI and read-only export endpoints."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .flow import Run, fixture_call
from .link import Worker, snapshot
from .reports import Store, bundle, report_files
from .suite import TASKS, VERSION, selected

STATIC = Path(__file__).parent / "web"


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["fixture", "live"]
    keys: list[str] = Field(min_length=1, max_length=len(TASKS))


def create_app(data_dir, host=None, labels=None):
    store = Store(data_dir)
    worker = Worker("coder", host, store.update) if host else None
    jobs = set()

    def spawn(coro):
        job = asyncio.create_task(coro)
        jobs.add(job)
        job.add_done_callback(jobs.discard)

    @asynccontextmanager
    async def lifecycle(_):
        if worker:
            spawn(worker.run())
        try:
            yield
        finally:
            for job in list(jobs):
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)

    app = FastAPI(
        title="Harness Lab", lifespan=lifecycle, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin", "")
            if (origin and origin != str(request.base_url).rstrip("/")) or request.headers.get(
                "x-harness"
            ) != "1":
                return Response(status_code=403)
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return Response(status_code=415)
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 5 or int(length) > 4096:
                return Response(status_code=413)
        reply = await call_next(request)
        reply.headers["Cache-Control"] = "no-store"
        reply.headers["X-Content-Type-Options"] = "nosniff"
        reply.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
        )
        return reply

    @app.get("/api/state")
    async def state():
        return {
            "suite": VERSION,
            "labels": dict(zip(("lead", "coder", "reviewer"), labels, strict=True)) if labels else {},
            "tasks": [t.info() for t in TASKS],
            "history": store.history(),
            "current": store.current,
            "connected": bool(worker and worker.connected()),
            "ready": bool(worker and worker.ready()),
            "nodes": worker.nodes if worker and worker.connected() else snapshot({}),
        }

    async def fixture(rid, keys):
        async def emit(evt):
            store.update(rid, evt)

        try:
            await Run(rid, "fixture", fixture_call, emit).execute(keys)
        except Exception as exc:  # noqa: BLE001 - retain the run on a failed task
            store.update(rid, {"type": "error", "error": type(exc).__name__})

    @app.post("/api/runs", status_code=202)
    async def submit(req: Start):
        try:
            selected(req.keys)
        except ValueError:
            raise HTTPException(422, "과제 목록을 확인하세요.") from None
        if store.current:
            raise HTTPException(409, "이미 평가 중입니다.")
        if req.mode == "live" and not (worker and worker.ready()):
            raise HTTPException(503, "세 에이전트 연결과 모델 설치를 확인하세요.")
        rid = store.new(req.mode, req.keys, worker.nodes if worker else [])
        if req.mode == "fixture":
            spawn(fixture(rid, req.keys))
        else:
            try:
                await worker.start(rid, req.keys)
            except (TimeoutError, OSError):
                store.update(rid, {"type": "error", "error": "LinkLost"})
                raise HTTPException(503, "연결이 끊어졌습니다.") from None
        return {"id": rid}

    def record(rid):
        if rid not in store.data:
            raise HTTPException(404, "실행을 찾을 수 없습니다.")
        return store.data[rid]

    @app.get("/api/runs/{rid}")
    async def get(rid: str):
        return record(rid)

    @app.get("/api/runs/{rid}/files/{name}")
    async def download(rid: str, name: str):
        r = record(rid)
        if name == "bundle.zip":
            body = bundle(r)
        else:
            files = report_files(r)
            if name not in files:
                raise HTTPException(404)
            body = files[name].encode("utf-8-sig" if name.endswith("csv") else "utf-8")
        return Response(
            body,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="harness-{rid}-{name}"'},
        )

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC))
    return app
