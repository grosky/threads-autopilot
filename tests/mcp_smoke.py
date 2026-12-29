import asyncio
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import agents
import app
from accounts import Connections, Profile
from scheduler import Queue


async def check():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        demo = Profile("", "studio", Queue(base / "demo.sqlite3"), None)
        s = app.serve(demo.queue, "studio", False)
        s.hub = Connections(base, demo, lambda p: None)
        threading.Thread(target=s.serve_forever).start()
        try:
            key = agents.issue(s.hub, demo, dict(mode="auto", confirm="studio"))["key"]
            params = StdioServerParameters(
                command=sys.executable,
                args=[
                    str(Path(__file__).resolve().parents[1] / "agent.py"),
                    "--origin",
                    s.origin,
                    "mcp",
                ],
                env={"ITREDS_AGENT_KEY": key},
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    assert {t.name for t in tools.tools} == {
                        "get_profile",
                        "plan_posts",
                        "list_posts",
                        "update_post",
                        "cancel_post",
                        "get_insights",
                    }
                    for name, data in [
                        ("get_profile", {}),
                        (
                            "plan_posts",
                            dict(
                                plan="example",
                                posts=[dict(text="A", at="now", replies=["B"]), dict(text="C")],
                            ),
                        ),
                        ("list_posts", {}),
                        ("update_post", dict(id=2, revision=1, post=dict(text="D"))),
                        ("cancel_post", dict(id=2, revision=2)),
                    ]:
                        result = await session.call_tool(name, data)
                        assert not result.isError, result
            import time

            demo.queue.tick(None, int(time.time()) + 18)
            assert [p["state"] for p in demo.queue.items()] == ["cancelled", "simulated"]
            print("MCP passed after client disconnect")
        finally:
            s.shutdown()
            s.server_close()


asyncio.run(check())
