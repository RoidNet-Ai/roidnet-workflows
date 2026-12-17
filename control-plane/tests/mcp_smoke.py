import asyncio, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    server = StdioServerParameters(command=sys.executable,args=[str(Path(__file__).resolve().parents[1]/"mcp_server.py")])
    async with stdio_client(server) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            tools = {t.name for t in (await s.list_tools()).tools}
            assert tools == {"get_pilot_status","list_pilot_capabilities","plan_release","find_apps","task_contract","get_pilot_evidence","plan_pilot_run","dispatch_pilot_tests"}, tools
            result = await s.call_tool("plan_release", {"platform":"both"})
            assert not result.isError, result
            result = await s.call_tool("dispatch_pilot_tests", {"expected_sha":"bad"})
            assert result.isError
            result = await s.call_tool("find_apps", {"query":"islamicquiz"})
            assert not result.isError, result
            assert "com.roidnet.islamicquiz" in result.content[0].text
            print("MCP handshake, catalog, dispatch guard, plan passed.")
asyncio.run(main())
