"""Which firm this server runs for, and everything that must stay separate per firm.

The FIRM environment variable (default "a") names a file in firms/. From that one
name come all of the firm's own places:

    firms/<firm>.json        its rules, such as limit_points
    <settings>/<firm>/       its sign-in settings, see connect.py
    log/<firm>/calls.log     its audit log

so one firm's server does not read another firm's credentials or write to its log,
unless a file is deliberately linked to another's (the demo does this for Salesforce only).
<settings> is ~/.config/advisor-desk unless ADVISOR_CONFIG_DIR names another.
"""

import json
import os
from pathlib import Path

REPO_DIR = Path(__file__).parent
FIRMS_DIR = REPO_DIR / "firms"
SETTINGS_ROOT = Path(
    os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk"
)

NAME = os.environ.get("FIRM", "a")

# An unknown firm or a missing folder stops the server at start-up: it must not guess a firm.
# Matching against the files in firms/ also rules out a name like "../x" reaching other files.
_known_firms = sorted(path.stem for path in FIRMS_DIR.glob("*.json"))
if NAME not in _known_firms:
    raise SystemExit(f"Unknown firm {NAME!r}. Known firms: {', '.join(_known_firms)}")

CONFIG_DIR = SETTINGS_ROOT / NAME
if not CONFIG_DIR.is_dir():
    raise SystemExit(f"No sign-in settings for firm {NAME!r}: expected the folder {CONFIG_DIR}")

RULES = json.loads((FIRMS_DIR / f"{NAME}.json").read_text())
LOG_FILE = REPO_DIR / "log" / NAME / "calls.log"
