# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""Read capabilities and status from a running ReflexDesk bridge over stdio."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError


async def read_status(executable: Path) -> dict:
    if executable.suffix.lower() == ".app":
        executable = executable / "Contents" / "MacOS" / "reflexdesk"
    executable = executable.expanduser().resolve(strict=True)
    # The client library starts the relay with a short list of variables. Pass
    # on the ones that decide where Hover keeps its data, so the relay looks
    # in the same folder as the running app: a custom XDG data home on Linux,
    # an isolated profile, or the Windows test fixture's private directory.
    keep = ("RD_TEST_MCP_DIR", "XDG_DATA_HOME", "HOVER_DATA_DIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    launch = StdioServerParameters(command=str(executable), args=["mcp"], env=env)
    async with stdio_client(launch) as streams, ClientSession(*streams) as session:
        server = await session.initialize()
        if server.serverInfo.name != "reflexdesk":
            raise ValueError("Unexpected server")
        tools = await session.list_tools()
        reply = await session.call_tool("status", {})
        if reply.isError or not reply.structuredContent:
            raise ValueError("Status unavailable")
        return {
            "protocol": server.protocolVersion,
            "tools": sorted(tool.name for tool in tools.tools),
            "status": reply.structuredContent,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "executable", type=Path, help="Trusted application or its executable"
    )
    args = parser.parse_args()
    try:
        report = await asyncio.wait_for(read_status(args.executable), timeout=12)
    except (OSError, ValueError, ExceptionGroup, McpError):
        parser.exit(
            1,
            "Check the executable path and start the bridge in Connections > Integrations.\n",
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
