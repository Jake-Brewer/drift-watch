#!/usr/bin/env bash
# Check the drift decisions against made-up households, and that the shared files name no household; stop here if either fails.
uv run --quiet "$(dirname "$0")/tests/check.py" || exit 1
uv run --quiet "$(dirname "$0")/setup/check_shareable.py" || exit 1

# Start Claude with only this plugin: no personal connectors, memory or instructions. Safe to screen share.
# --tools Skill removes Bash, Read, Grep and the other built-in tools, so the AI cannot open the
# repo's files (which hold every firm's made-up households); it can only use the skill and the
# drift tools. client_context is switched off here: it needs Salesforce fields this demo never creates.
cd "$(dirname "$0")"
export ENABLE_CLAUDEAI_MCP_SERVERS=false CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 CLAUDE_CODE_DISABLE_CLAUDE_MDS=1
# "$@" comes before --allowedTools, which would otherwise swallow a typed prompt as a tool name.
exec claude "$@" --plugin-dir . --setting-sources project,local \
  --tools Skill \
  --disallowedTools "mcp__plugin_drift-watch_drift__client_context" \
  --allowedTools "mcp__plugin_drift-watch_drift__list_households" \
  "mcp__plugin_drift-watch_drift__check_drift" Skill
