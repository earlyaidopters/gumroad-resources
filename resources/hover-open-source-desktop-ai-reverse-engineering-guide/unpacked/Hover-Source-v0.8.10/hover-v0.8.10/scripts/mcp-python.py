# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0", "httpx>=0.28,<1"]
# ///
"""Exercise stdio and Streamable HTTP using the Python client in disposable homes.

The Rust fixture has no input driver or service keys. It starts with each possible
pair of scope switches. Requests are limited to status, stop and validation.
"""

import asyncio
import json
import os
import shutil
import sys
from contextlib import asynccontextmanager
from importlib.metadata import version
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError

if not __debug__:
    raise RuntimeError("Tests require assertions")

WINDOWS = sys.platform == "win32"
SUFFIX = ".exe" if WINDOWS else ""
DEBUG = Path(os.environ.get("CARGO_TARGET_DIR", "src-rust/target")).resolve() / "debug"
APP = Path(os.environ.get("TEST_APP", DEBUG / ("reflexdesk" + SUFFIX))).resolve()
FIXTURE = DEBUG / ("guard_check" + SUFFIX)


@asynccontextmanager
async def server(home, desktop, research):
    directory = home / "ReflexDesk"
    if sys.platform == "darwin":
        directory = home / "Library" / "Application Support" / "ReflexDesk"
    directory.mkdir(parents=True, mode=0o700)
    env = {
        k: str(home)
        for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME")
    }
    env.update(
        {
            k: os.environ[k]
            for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
            if k in os.environ
        }
    )
    if WINDOWS:
        # Windows known folders ignore HOME. Debug builds accept this temporary test directory.
        assert "TEST_APP" not in os.environ
        env["RD_TEST_MCP_DIR"] = str(directory)
    flags = ([] if desktop else ["--no-desktop"]) + (["--research"] if research else [])
    process = await asyncio.create_subprocess_exec(
        str(FIXTURE),
        *flags,
        env={**env, "RD_TEST_PIPE": "1"},
        cwd=home,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        process.stdin.write(b"directory\n")
        await process.stdin.drain()
        path = (
            Path(json.loads(await process.stdout.readline())["directory"])
            / "bridge.json"
        )
        shutil.copy(path, directory / "bridge.json")
        yield env, json.loads(path.read_text())
    finally:
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 3)
        except TimeoutError:
            process.kill()
            await process.wait()


async def exercise(streams, desktop, research, transport):
    async with ClientSession(*streams[:2]) as session:
        initialization = await session.initialize()
        assert initialization.serverInfo.name == "reflexdesk"
        await session.send_ping()
        names = sorted(t.name for t in (await session.list_tools()).tools)
        expected = ["status", "stop"]
        if desktop:
            expected.append("run_desktop_task")
        if research:
            expected.append("research_with_firecrawl")
        assert names == sorted(expected)
        replies = await asyncio.gather(
            *(session.call_tool("status", {}) for _ in range(8))
        )
        for reply in replies:
            assert not reply.isError
            content = reply.structuredContent
            assert content == json.loads(reply.content[0].text)
            assert content["state"] == "idle" and content["localReview"]
            # Both services are unavailable to this driverless, keyless runtime.
            assert not content["desktop"] and not content["research"]

        rejected = [
            ("approve", {}),
            ("save_memory", {"fact": "test"}),
            ("run_desktop_task", {"goal": "Click Preview", "allow": True}),
            ("research_with_firecrawl", {"query_or_url": "Example", "limit": 6}),
            ("stop", {"mode": "drive"}),
        ]
        if not desktop:
            rejected.append(("run_desktop_task", {"goal": "Click Preview"}))
        if not research:
            rejected.append(("research_with_firecrawl", {"query_or_url": "Example"}))
        for name, args in rejected:
            try:
                await session.call_tool(name, args)
            except McpError as exc:
                assert exc.error.code == -32602
            else:
                raise AssertionError("Unexpected tool or invalid parameters accepted")
        stopped = await session.call_tool("stop", {})
        assert not stopped.isError and stopped.structuredContent == {"stopped": True}
        assert (await session.call_tool("status", {})).structuredContent[
            "state"
        ] == "idle"
        return {
            "transport": transport,
            "desktop": desktop,
            "research": research,
            "version": initialization.protocolVersion,
            "tools": names,
            "parallelReads": len(replies),
            "denied": len(rejected),
            "recovered": True,
        }


async def check(desktop, research):
    with TemporaryDirectory(prefix="client test ") as folder:
        async with server(Path(folder), desktop, research) as (env, descriptor):
            params = StdioServerParameters(
                command=str(APP), args=["mcp"], env=env, cwd=folder
            )
            async with stdio_client(params) as pipes:
                first = await exercise(pipes, desktop, research, "stdio")
            url = f"http://127.0.0.1:{descriptor['port']}/mcp"
            authorization = {"Authorization": "Bearer " + descriptor["token"]}
            async with (
                httpx.AsyncClient(
                    headers=authorization, trust_env=False, follow_redirects=False
                ) as http,
                streamable_http_client(url, http_client=http) as streams,
            ):
                second = await exercise(streams, desktop, research, "http")
            probe = Path(__file__).resolve().parents[1] / "examples" / "read_status.py"
            example = await asyncio.create_subprocess_exec(
                sys.executable,
                str(probe),
                str(APP),
                env=env,
                cwd=folder,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, _ = await example.communicate()
            assert example.returncode == 0, "Client example failed"
            answer = json.loads(out)
            assert (
                answer["tools"] == first["tools"]
                and answer["status"]["state"] == "idle"
            )
            assert answer["protocol"] == first["version"]
            first["example"] = True
            return [first, second]


async def main():
    results = []
    for desktop, research in product((False, True), repeat=2):
        async with asyncio.timeout(25):
            results.extend(await check(desktop, research))
    print(
        json.dumps({"scope": "development", "sdk": version("mcp"), "outcomes": results})
    )


if __name__ == "__main__":
    asyncio.run(main())
