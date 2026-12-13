# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""A release record for one plugin version, for a person to review.

A firm's AI asset registry could keep a record like this for each version it approves:
the version, the commit, what the plugin can touch, the result of each offline check,
the sha256 of every package file the plugin loads, and blank fields for the reviewer's
decision. Every number in it comes from code. Third-party packages are listed but not
pinned, so their code is not covered by the hashes.

The hashes catch a file changed after review. They do not stop tampering: the record
sits in the same repo as the files. For that, a firm keeps its copy, signed, in its own
registry.

    uv run setup/evidence.py            before publishing: write evidence/<name>-<version>.md
    uv run setup/evidence.py --verify   before installing or sharing: compare with that record
    --root PATH                         work on another copy of the package

Exit status 1 means a check failed, or the files are not the ones that were reviewed.
"""

import argparse
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
# Folders the plugin loads whole. The Python files are found from plugin.json's server and
# what it imports, so a new module is never left out.
PACKAGE_FOLDERS = (".claude-plugin", "skills", "firms")
CHECKS = (
    ["uv", "run", "--quiet", "tests/check.py"],
    ["uv", "run", "--quiet", "setup/check_shareable.py"],
    ["claude", "plugin", "validate", "."],
)
REVIEW_FIELDS = ("Reviewer", "Decision", "Conditions", "Date approved")
# Each rule with the check or code that backs it. A rule nothing backs says so.
RULES = (
    (
        "Read only",
        (
            "server.py has no write tool (the tools above). Login rights are checked live, per firm,"
            " by `setup/salesforce_onboard.py <firm> --check`; the Snowflake role is granted SELECT"
            " only by `setup/snowflake_firm_b.sql`. Neither runs here"
        ),
    ),
    (
        "Code does the math",
        "`tests/check.py` (below): each decision and drift on made-up households",
    ),
    (
        "Each firm sees only its own households",
        (
            "`tests/check.py` (below): another firm's id gets UNKNOWN HOUSEHOLD. Live:"
            " `setup/check_isolation.py`, not run here. The two demo firms share one practice"
            " Salesforce login, so there the split is the Firm__c filter in code"
        ),
    ),
    (
        "Shared files name no household",
        "`setup/check_shareable.py` (below), against the made-up households the repo knows",
    ),
    (
        "A firm's rules and logins stay outside the package",
        (
            "firm.py reads them from the firm's settings folder; `firms/` holds only template.json"
            " (the file list below)"
        ),
    ),
    ("The AI drafts; a person approves", "Not built: there is no draft feature yet"),
    (
        "Audit log per firm",
        (
            "server.py writes `log/<firm>/calls.log` inside the plugin folder, which a plugin update"
            " replaces. Not yet kept in the firm's settings folder"
        ),
    ),
)
HASH_LINE = re.compile(r"^([0-9a-f]{64})  (\S.*)$")


def plugin_info(root):
    return json.loads((root / ".claude-plugin" / "plugin.json").read_text())


def record_path(root):
    info = plugin_info(root)
    return root / "evidence" / f"{info['name']}-{info['version']}.md"


def shipped_files(root):
    """Paths, relative to root, of every package file the plugin loads."""
    todo = [
        arg.replace("${CLAUDE_PLUGIN_ROOT}/", "")
        for server in plugin_info(root).get("mcpServers", {}).values()
        for arg in server.get("args", [])
        if arg.endswith(".py")
    ]
    files = set()
    while todo:  # each server script, and every module of the package it imports
        name = todo.pop()
        if name in files or not (root / name).is_file():
            continue
        files.add(name)
        for node in ast.walk(ast.parse((root / name).read_text())):
            if isinstance(node, ast.Import):
                todo += [f"{alias.name}.py" for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                todo.append(f"{node.module}.py")
    if (root / ".mcp.json").is_file():
        files.add(".mcp.json")
    for folder in PACKAGE_FOLDERS:
        for path in (root / folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                files.add(path.relative_to(root).as_posix())
    return sorted(files)


def hashes(root):
    return {
        n: hashlib.sha256((root / n).read_bytes()).hexdigest()
        for n in shipped_files(root)
    }


def tools(root):
    """Each @mcp.tool() in server.py, with the first line of the description the AI reads."""
    return [
        (node.name, ((ast.get_docstring(node) or "").splitlines() or [""])[0])
        for node in ast.parse((root / "server.py").read_text()).body
        if isinstance(node, ast.FunctionDef)
        and any("tool" in ast.unparse(d) for d in node.decorator_list)
    ]


def dependencies(root):
    """The third-party packages server.py asks uv for, from its script header."""
    text = (root / "server.py").read_text()
    header = re.search(r"^# dependencies = (\[.*\])$", text, re.MULTILINE)
    return json.loads(header.group(1)) if header else []


def run_checks(root):
    """(command, exit status or None if skipped, last line, warnings) for each check."""
    results = []
    for command in CHECKS:
        label = " ".join(word for word in command if word != "--quiet")
        if shutil.which(command[0]) is None:
            results.append((label, None, f"skipped: {command[0]} is not installed", []))
            continue
        run = subprocess.run(
            command, cwd=root, capture_output=True, text=True, check=False
        )
        lines = [
            line.strip() for line in (run.stdout + run.stderr).strip().splitlines()
        ]
        # claude plugin validate prints "⚠ Found N warning(s):", then each one after "❯".
        warnings, in_warning = [], False
        for line in lines:
            if line.startswith("⚠"):
                in_warning = True
            elif in_warning and line.startswith("❯"):
                warnings.append(line.lstrip("❯ "))
            elif line:
                in_warning = False
        results.append((label, run.returncode, lines[-1] if lines else "", warnings))
    return results


def git_commit(root, files):
    def git(*args):
        run = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, check=False
        )
        return run.stdout.strip() if run.returncode == 0 else None

    commit = git("rev-parse", "HEAD") if shutil.which("git") else None
    if not commit:
        return "not a git checkout"
    changed = git("status", "--porcelain", "--", *files)
    return f"{commit} (plus uncommitted changes to these files)" if changed else commit


def table(header, rows):
    """A markdown table with its columns padded to line up."""
    rows = [tuple(cell.replace("|", "/") for cell in row) for row in [header, *rows]]
    widths = [max(len(row[i]) for row in rows) for i in range(len(header))]

    def line(cells):
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"

    rule = "|" + "|".join("-" * (w + 2) for w in widths) + "|"
    return [line(rows[0]), rule, *map(line, rows[1:])]


def write_record(root):
    path, current = record_path(root), hashes(root)
    shown = path.relative_to(root)
    if path.exists():
        if read_record(path) == current:
            print(f"{shown} already records these files. Nothing to do.")
            return 0
        print(
            f"{shown} records other files. Raise the version in plugin.json for a new review."
        )
        return 1
    results = run_checks(root)
    for label, status, last, _ in results:
        print(f"  {label}: exit {'-' if status is None else status}  {last}")
    if any(status not in (0, None) for _, status, _, _ in results):
        print("A check failed. No record written.")
        return 1

    info = plugin_info(root)
    warnings = [(label, w) for label, _, _, found in results for w in found]
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        "\n".join(
            [
                f"# Release record: {info['name']} {info['version']}",
                "",
                "Made by `uv run setup/evidence.py` for a person to review. Check that the files still",
                "match with `uv run setup/evidence.py --verify`.",
                "",
                f"- Plugin: {info['name']}",
                f"- Version: {info['version']}",
                f"- Date: {date.today().isoformat()}",
                f"- Built from commit: {git_commit(root, list(current))}",
                "",
                "## Review (a person fills this in)",
                "",
                *table(("Field", "Value"), [(field, "") for field in REVIEW_FIELDS]),
                "",
                "## What it can touch",
                "",
                "The tools the AI may call, from server.py:",
                "",
                *[f"- `{name}`: {summary}" for name, summary in tools(root)],
                "",
                "## Rules, and what backs each",
                "",
                *table(("Rule", "Backed by"), RULES),
                "",
                "## Checks run (offline)",
                "",
                *table(
                    ("Check", "Exit", "Last line of output"),
                    [
                        (f"`{label}`", "-" if s is None else str(s), last)
                        for label, s, last, _ in results
                    ],
                ),
                "",
                *(
                    [
                        "Warnings:",
                        "",
                        *[f"- `{label}`: {w}" for label, w in warnings],
                        "",
                    ]
                    if warnings
                    else []
                ),
                "## Package files the plugin loads (sha256)",
                "",
                "A change to any of these files needs a new review. `sha256sum -c` can check them too.",
                "The hashes catch a change made after review. They do not stop tampering, because this",
                "record sits in the same repo; a firm keeps its own signed copy in its registry.",
                "",
                "```",
                *[f"{digest}  {name}" for name, digest in current.items()],
                "```",
                "",
                "## Third-party packages (not pinned)",
                "",
                "server.py asks uv for these. Their versions are not locked, so their code is not",
                "covered by the hashes above.",
                "",
                *[f"- `{package}`" for package in dependencies(root)],
                "",
            ]
        )
    )
    print(f"Wrote {shown}: {len(current)} files.")
    return 0


def read_record(path):
    """{file: sha256} from a record."""
    matches = (HASH_LINE.match(line) for line in path.read_text().splitlines())
    return {m.group(2): m.group(1) for m in matches if m}


def verify(root):
    path = record_path(root)
    if not path.exists():
        print(f"No record {path.relative_to(root)}: this version was never reviewed.")
        return 1
    reviewed, current = read_record(path), hashes(root)
    both = sorted(reviewed.keys() & current.keys())
    problems = [f"  changed: {n}" for n in both if current[n] != reviewed[n]]
    problems += [f"  added:   {n}" for n in sorted(current.keys() - reviewed.keys())]
    problems += [f"  removed: {n}" for n in sorted(reviewed.keys() - current.keys())]
    if problems:
        print("\n".join(problems))
        print(
            f"{len(problems)} file(s) changed since review: re-review before sharing."
        )
        return 1
    print(
        f"{len(current)} files match the reviewed release ({path.relative_to(root)})."
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--verify", action="store_true", help="compare the files with the record"
    )
    parser.add_argument(
        "--root", type=Path, default=REPO_DIR, help="the package folder"
    )
    args = parser.parse_args()
    root = args.root.resolve()
    return verify(root) if args.verify else write_record(root)


if __name__ == "__main__":
    sys.exit(main())
