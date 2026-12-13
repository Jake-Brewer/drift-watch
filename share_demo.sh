#!/usr/bin/env bash
# The cross-firm sharing story in about two minutes: made-up data, offline, no API key, no AI.
# Options: --no-pause (never wait for Enter), --install (really install into a throwaway Claude settings folder; needs network).
set -euo pipefail
cd "$(dirname "$0")"
exec uv run --quiet demo/sharing.py "$@"
