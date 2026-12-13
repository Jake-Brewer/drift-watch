# /// script
# dependencies = [
#   "langgraph>=1.3,<2",
#   "langchain>=1.6,<2",
#   "langchain-anthropic>=1.9,<2",
#   "langchain-mcp-adapters>=0.3,<1",
#   "mcp>=1.27,<2",
# ]
# ///
"""The rebalance review as a LangChain agent (built on LangGraph) instead of Claude Code.

It shows that what a firm adopts is shared and portable: the same skill text
(skills/rebalance-review/SKILL.md) and the same read-only MCP server (server.py)
drive either runtime. Nothing here works out a number or reads a firm's data itself.
The server does the math, and FIRM picks the firm exactly as it does for the plugin.

Needs ANTHROPIC_API_KEY, and every run spends API credit. The wiring is checked
without one by build_agent(), which takes any chat model.

Run with: FIRM=a uv run agent/langgraph_review.py ["Who do I need to call this week?"]
"""

import asyncio
import os
import sys
from pathlib import Path

from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

REPO_DIR = Path(__file__).resolve().parent.parent
SKILL_FILE = REPO_DIR / "skills" / "rebalance-review" / "SKILL.md"
MODEL = "claude-sonnet-5-5"

# The review may use only these tools. Any others the server offers are dropped here, in code,
# so a new tool never reaches the agent until someone adds its name.
ALLOWED_TOOLS = {"list_households", "check_drift"}


def skill_instructions():
    """The skill's steps, without its front matter: the same text Claude Code loads."""
    text = SKILL_FILE.read_text()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text


def server_connection(firm):
    """How to start this firm's own read-only server, as the plugin does."""
    return {
        "command": "uv",
        "args": ["run", "--script", str(REPO_DIR / "server.py")],
        "transport": "stdio",
        # Only the firm's name (and where its settings are). The MCP library adds a short safe list
        # (HOME, PATH, ...), so the server never sees ANTHROPIC_API_KEY or other secrets from here.
        "env": {
            "FIRM": firm,
            **{k: os.environ[k] for k in ("ADVISOR_CONFIG_DIR",) if k in os.environ},
        },
    }


async def allowed_tools(session):
    """The server's tools, less any that are not on the allowlist."""
    return [tool for tool in await load_mcp_tools(session) if tool.name in ALLOWED_TOOLS]


async def build_agent(model, session):
    """An agent with the skill as its instructions and only the allowed tools."""
    tools = await allowed_tools(session)
    return create_agent(model, tools, system_prompt=skill_instructions())


async def review(question, firm, model):
    client = MultiServerMCPClient({"drift": server_connection(firm)})
    async with client.session("drift") as session:
        agent = await build_agent(model, session)
        result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})
    return result["messages"][-1].text


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY. Each run spends API credit.")
    question = sys.argv[1] if len(sys.argv) > 1 else "Who do I need to call this week?"
    print(
        asyncio.run(
            review(question, os.environ.get("FIRM", "a"), ChatAnthropic(model=MODEL, temperature=0))
        )
    )
