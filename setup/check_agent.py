# /// script
# dependencies = [
#   "langgraph>=1.3,<2",
#   "langchain>=1.6,<2",
#   "langchain-anthropic>=1.9,<2",
#   "langchain-mcp-adapters>=0.3,<1",
#   "mcp>=1.27,<2",
# ]
# ///
"""Checks the LangChain agent's wiring with a scripted stand-in for the model.
No Anthropic key, no spend.

This is NOT offline: for each firm it starts that firm's real read-only server, so it signs in to
the practice Salesforce and Snowflake (reads only, free). The stand-in model calls
list_households and then check_drift for the other firm's household. The check passes only if:
  - the firm sees only its own households,
  - the other firm's household comes back UNKNOWN HOUSEHOLD,
  - the server offers client_context but the agent is not given it (the allowlist works),
  - the server is started with only FIRM and the settings folder, not the caller's secrets.

Run with: uv run setup/check_agent.py
"""

import asyncio
import importlib.util
import logging
import os
import sys
from pathlib import Path

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines would print the org's address

REPO_DIR = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("review", REPO_DIR / "agent" / "langgraph_review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

# firm -> (its own household ids, a household id that belongs to the other firm)
CASES = {"a": ("C001", "B001"), "b": ("B001", "C001")}


class Scripted(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


async def run(firm, own_id, foreign_id):
    script = iter(
        [
            AIMessage(content="", tool_calls=[{"name": "list_households", "args": {}, "id": "1"}]),
            AIMessage(
                content="",
                tool_calls=[{"name": "check_drift", "args": {"client_id": foreign_id}, "id": "2"}],
            ),
            AIMessage(content="done"),
        ]
    )
    client = MultiServerMCPClient({"drift": review.server_connection(firm)})
    async with client.session("drift") as session:
        offered = {tool.name for tool in await load_mcp_tools(session)}
        given = {tool.name for tool in await review.allowed_tools(session)}
        agent = await review.build_agent(Scripted(messages=script), session)
        result = await agent.ainvoke({"messages": [{"role": "user", "content": "who to call"}]})
    return [m for m in result["messages"] if m.type == "tool"], offered, given


def check(firm, own_id, foreign_id):
    tool_messages, offered, given = asyncio.run(run(firm, own_id, foreign_id))
    listed, drift = (str(m.content) for m in tool_messages)
    problems = []
    if "client_context" not in offered:
        problems.append(
            "the server no longer offers client_context, so the allowlist is not being tested"
        )
    if given != review.ALLOWED_TOOLS:
        problems.append(
            f"firm {firm}: the agent got {sorted(given)}, not {sorted(review.ALLOWED_TOOLS)}"
        )
    if own_id not in listed:
        problems.append(f"firm {firm} did not see its own household {own_id}")
    if foreign_id in listed:
        problems.append(f"firm {firm} saw the other firm's household {foreign_id}")
    if "UNKNOWN HOUSEHOLD" not in drift:
        problems.append(f"firm {firm} got a drift answer for {foreign_id}")
    return problems


if __name__ == "__main__":
    os.environ["ANTHROPIC_API_KEY"] = "not-a-real-key"  # must never reach the server
    problems = []
    if "ANTHROPIC_API_KEY" in review.server_connection("a")["env"]:
        problems.append("the server would be started with the caller's ANTHROPIC_API_KEY")
    problems += [p for firm, (own, foreign) in CASES.items() for p in check(firm, own, foreign)]
    for p in problems:
        print("FAIL:", p)
    print("FAILED" if problems else "PASSED")
    sys.exit(1 if problems else 0)
