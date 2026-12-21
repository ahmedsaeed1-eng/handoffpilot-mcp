import asyncio,json,subprocess,sys,unittest
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class EntryPoints(unittest.TestCase):
    def test_cli(self):
        data=Path("examples/create.json").read_bytes()
        r=subprocess.run([sys.executable,"-m","handoffpilot_mcp","create"],input=data,capture_output=True,check=True)
        state=json.loads(r.stdout)
        r=subprocess.run([sys.executable,"-m","handoffpilot_mcp","render"],input=json.dumps({"state":state}).encode(),capture_output=True,check=True)
        self.assertIn(b"# HANDOFF",r.stdout)
        r=subprocess.run([sys.executable,"-m","handoffpilot_mcp","create"],input=b"{}",capture_output=True)
        self.assertEqual(r.returncode,2)

class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio(self):
        async with stdio_client(StdioServerParameters(command=sys.executable,args=["-m","handoffpilot_mcp","serve"])) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                tools=await session.list_tools()
                self.assertEqual(len(tools.tools),10)
                args=json.loads(Path("examples/create.json").read_text())
                r=await session.call_tool("create_handoff",args)
                self.assertFalse(r.isError,r)
                state=r.structuredContent or json.loads(r.content[0].text)
                self.assertIn("head",state)
                updated=await session.call_tool("update_handoff",{"state":state,"expected_head":state["head"],"patch":{"status":"blocked"},"note":"Awaiting preview"})
                self.assertFalse(updated.isError,updated)
                new=updated.structuredContent or json.loads(updated.content[0].text)
                for name,params in [("compare_handoffs",{"before":state,"after":new}),("merge_handoffs",{"left":state,"right":new}),("validate_handoff",{"state":new}),("render_handoff",{"state":new}),("assess_readiness",{"state":new}),("compare_fingerprints",{"state":new,"current":{}}),("build_resume_packet",{"state":new}),("render_resume_packet",{"state":new})]:
                    r=await session.call_tool(name,params)
                    self.assertFalse(r.isError,r)
                    if name == "render_resume_packet":
                        self.assertIn("# Resume checkpoint", r.content[0].text)
                bad=await session.call_tool("update_handoff",{"state":new,"expected_head":state["head"],"patch":{},"note":"Stale"})
                self.assertTrue(bad.isError)
