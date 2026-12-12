#!/usr/bin/env bash
# Check the drift decisions against made-up households, and that the shared files name no household; stop here if either fails.
uv run --quiet "$(dirname "$0")/tests/check.py" || exit 1
uv run --quiet "$(dirname "$0")/setup/check_shareable.py" || exit 1

# Start Claude with only this plugin: no personal connectors, memory or instructions. Safe to screen share.
cd "$(dirname "$0")"
export ENABLE_CLAUDEAI_MCP_SERVERS=false CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 CLAUDE_CODE_DISABLE_CLAUDE_MDS=1
exec claude --plugin-dir . --setting-sources project,local \
  --allowedTools "mcp__plugin_drift-watch_drift" "$@"