"""The MCP server as a client like Claude Code sees it: spawned over stdio, tools listed and called."""

import asyncio
import json
import sys
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "samples" / "synthetic" / "dead_end_l1.ifc"


async def _session_roundtrip():
    params = StdioServerParameters(command=sys.executable, args=["-m", "egress.mcp_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            result = await session.call_tool("check_model", {"path": str(MODEL)})
            payload = result.structured_content or json.loads(result.content[0].text)
            return tools, payload


def test_server_over_stdio():
    tools, payload = asyncio.run(_session_roundtrip())
    assert {"check_model", "get_finding", "list_doors", "propose_fix", "apply_fixes", "explain_rules"} <= tools
    payload = payload.get("result", payload)  # structured output may be wrapped
    assert payload["counts"]["fail"] >= 1
    assert payload["thresholds_verified"] in (True, False)
