import asyncio
import config
from fastmcp import Client
from langchain.mcp import MCPAdapter
from langchain.agents import create_agent

client = Client(
    "https://mcp.notion.com/mcp",
    auth="oauth"
)

async with MCPAdapter(client) as adapter:
    notion_tools = await adapter.list_tools()

    selected_names = {
        "notion-create-pages",
    }

    selected_tools = [
        tool for tool in notion_tools
        if tool.name in selected_names
    ]
    return selected_tools