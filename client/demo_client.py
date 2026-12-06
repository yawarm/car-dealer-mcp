"""Scripted demo client for the car dealer MCP server.

Runs on the host (outside Docker) and talks to the server over Streamable HTTP:

    docker compose up -d
    python client/demo_client.py

If your server is somewhere else, set the MCP_URL environment variable to that address."""

from __future__ import annotations

import asyncio
import os
import sys

from mcp import Client

MCP_URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")

DEMO_CALLS: list[tuple[str, dict]] = [
    ("most_fuel_efficient", {"x": 5}),
    ("most_powerful", {"x": 5}),
    ("origin_statistics", {}),
    ("compare_cars", {"name_a": "Ford Pinto", "name_b": "Toyota Corolla"}),
    ("car_highlights", {"name": "Datsun 280-ZX"}),
    ("recommend_cars", {"priority": "family", "x": 3}),
    ("car_details", {"name": "toyota corola"}),  # typo on purpose
]


def banner(text: str) -> None:
    print("\n" + "=" * 78)
    print(text)
    print("=" * 78)


async def run() -> None:
    async with Client(MCP_URL) as client:
        info = client.server_info
        banner(f"Connected to {info.name if info else 'server'} at {MCP_URL}")

        tools = (await client.list_tools()).tools
        print(f"{len(tools)} tools available:")
        for tool in tools:
            print(f"  - {tool.name}: {tool.description}")

        for name, args in DEMO_CALLS:
            arg_text = ", ".join(f"{k}={v!r}" for k, v in args.items())
            banner(f">>> {name}({arg_text})")
            result = await client.call_tool(name, args)
            text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
            print(("[tool error] " if result.is_error else "") + text)


def main() -> int:
    try:
        asyncio.run(run())
    except Exception as exc:  # connection refused, server down, etc.
        root = exc
        while isinstance(root, BaseExceptionGroup) and root.exceptions:
            root = root.exceptions[0]
        print(
            f"\nCould not talk to the MCP server at {MCP_URL}: {type(root).__name__}: {root}\n"
            "Is it running? Start it with:  docker compose up -d",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
