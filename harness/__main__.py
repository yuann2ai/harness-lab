"""Run the coordinator, reviewer or local console. No external telemetry or tracing."""

import argparse
import asyncio
import os
from pathlib import Path


def main():
    # Avoid exporting prompts to a preconfigured remote LangSmith project.
    for k in ("LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING", "LANGSMITH_TRACING", "LANGSMITH_TRACING_V2"):
        os.environ[k] = "false"
    from .link import Hub, Worker, peer_ip

    parser = argparse.ArgumentParser(prog="python -m harness")
    commands = parser.add_subparsers(dest="command", required=True)
    hub = commands.add_parser("hub", help="local coordinator behind a Tailscale PROXY-v1 forward")
    hub.add_argument("--coder", required=True)
    hub.add_argument("--reviewer", required=True)
    rev = commands.add_parser("reviewer", help="outbound-only test worker (Python standard library)")
    rev.add_argument("--hub", required=True)
    ui = commands.add_parser("web", help="local dashboard and optional coding worker")
    ui.add_argument("--hub")
    ui.add_argument(
        "--labels",
        nargs=3,
        metavar=("LEAD", "CODER", "REVIEWER"),
        help="private display aliases, not exported",
    )
    ui.add_argument("--port", type=int, default=8911)
    ui.add_argument("--data", type=Path, default=Path(".runs"))
    args = parser.parse_args()
    if args.command == "hub":
        allow = {peer_ip(args.coder): "coder", peer_ip(args.reviewer): "reviewer"}
        asyncio.run(Hub(allow).run())
    elif args.command == "reviewer":
        asyncio.run(Worker("reviewer", peer_ip(args.hub)).run())
    else:
        import uvicorn

        from .webapp import create_app

        uvicorn.run(
            create_app(args.data, peer_ip(args.hub) if args.hub else None, args.labels),
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            proxy_headers=False,
        )


if __name__ == "__main__":
    main()
