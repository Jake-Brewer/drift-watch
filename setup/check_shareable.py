"""Check that the files firms share hold no household's information.

Firms share the skill and the plugin; each firm keeps its own data. Before a skill is
shared, or a firm sends one back, this looks in it for any household id or name the
project knows of: the made-up fixtures, the made-up firms' answer keys in tests/firms
and, when present, the seed files. A hit means the file would carry one firm's client
to every other firm. The default list includes firms/, which every firm installs.

Run with: uv run setup/check_shareable.py [folder or file ...]
    (default: skills .claude-plugin agent firms)
Exit status 1 means a shared file names a household.
"""

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def known_households() -> set[str]:
    found = set()
    for h in json.loads((ROOT / "tests/households.json").read_text()):
        found.update([h["id"], h["name"]])
    for firm_file in (ROOT / "tests/firms").glob("*.json"):
        found.update(json.loads(firm_file.read_text()).get("expect", {}))
    seed = ROOT / "seed/salesforce_accounts.csv"
    if seed.exists():
        for row in csv.DictReader(seed.open()):
            found.update([row["Name"], row["AccountNumber"]])
    for sql in (ROOT / "seed").glob("*.sql"):
        found.update(re.findall(r"'([A-Z]\d{3,})'", sql.read_text()))
    return {f for f in found if f}


def main(targets: list[str]) -> int:
    households = known_households()
    patterns = [
        (h, re.compile(rf"\b{re.escape(h)}\b", re.IGNORECASE)) for h in households
    ]
    files = []
    for t in targets:
        p = (ROOT / t) if not Path(t).is_absolute() else Path(t)
        files += (
            [p]
            if p.is_file()
            else [
                f
                for f in sorted(p.rglob("*"))
                if f.is_file() and "__pycache__" not in f.parts
            ]
        )
    hits = 0
    for f in files:
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for h, pat in patterns:
                if pat.search(line):
                    print(f"{f}:{n}: names household {h!r}")
                    hits += 1
    print(
        f"{len(files)} files checked against {len(households)} household ids and names: "
        + ("OK" if not hits else f"{hits} found")
    )
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["skills", ".claude-plugin", "agent", "firms"]))
