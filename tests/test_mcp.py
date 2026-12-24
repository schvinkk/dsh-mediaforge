import asyncio
import unittest

try:
    from mcp import Client
except ImportError:
    Client = None

from mediaforge.storage import Database


@unittest.skipIf(Client is None, "optional MCP SDK is not installed")
class MCPServerTests(unittest.TestCase):
    def test_tools_discovery_and_in_memory_calls(self):
        from mediaforge.mcp_server import create_mcp_server

        async def exercise():
            server = create_mcp_server(Database(":memory:"))
            async with Client(server) as client:
                listed = await client.list_tools()
                names = {tool.name for tool in listed.tools}
                self.assertIn("get_dashboard_summary", names)
                self.assertIn("get_topic_research_brief", names)
                self.assertIn("generate_platform_variant", names)
                self.assertNotIn("publish_to_social_platform", names)
                summary = await client.call_tool("get_dashboard_summary", {})
                self.assertTrue(summary.content)
                self.assertIn("sources_total", summary.content[0].text)
                self.assertIn("0", summary.content[0].text)
                platforms = await client.call_tool("list_platforms", {})
                self.assertTrue(platforms.content)
                self.assertIn("wechat", platforms.content[0].text)
                self.assertIn("xiaohongshu", platforms.content[0].text)

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
