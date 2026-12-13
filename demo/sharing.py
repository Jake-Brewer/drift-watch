# /// script
# dependencies = ["mcp>=1.27,<2", "httpx", "snowflake-connector-python"]
# ///
"""The cross-firm sharing story in about two minutes, on made-up data.

Offline, no API key and no AI. The real tools in server.py run on the made-up
households in tests/, through tests/fixtures.py, so Salesforce, Snowflake, the real
settings folders and the real audit log are never touched. Each firm runs in its own
process, because a server is one firm for its whole life.

This script prints what the tools return and never works out a number itself. It
stops with exit status 1 if any result is not what the story says.

Run with: ./share_demo.sh [--no-pause] [--install]
    --no-pause  do not wait for Enter between steps (it never waits if stdin is not a terminal)
    --install   really install the plugin, into a throwaway Claude settings folder (needs network)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
SKILL_FILE = REPO_DIR / "skills" / "rebalance-review" / "SKILL.md"
MARKETPLACE = "Jake-Brewer/drift-watch"
PLUGIN = "drift-watch@drift-watch"


class StoryBroken(Exception):
    """A result is not what the demo is about to claim."""


def expect(condition, message):
    if not condition:
        raise StoryBroken(message)


# ---- One firm's process ---------------------------------------------------------------


def run_worker(firm_name, limit_points, ask):
    """Start the real server as firm_name on made-up data and print its answers as JSON."""
    sys.path.insert(0, str(REPO_DIR / "tests"))
    import fixtures

    # start_firm points the server at a scratch settings folder and removes it at exit.
    connect, firm, server = fixtures.start_firm(firm_name, limit_points)
    assert firm.SETTINGS_ROOT.is_relative_to(tempfile.gettempdir()), firm.SETTINGS_ROOT
    fixtures.fake_systems(connect, fixtures.load_households(include_offline=False), firm_name)
    answer = {
        "limit_points": firm.RULES["limit_points"],
        "households": [
            {**household, "result": server.check_drift(household["id"])}
            for household in server.list_households()
        ],
    }
    if ask:
        answer["asked"] = {
            "check_drift": server.check_drift(ask),
            "client_context": server.client_context(ask),
        }
    print(json.dumps(answer))


def ask_firm(firm_name, limit_points=None, ask=None):
    """Run one firm in a process of its own and return what its tools said."""
    command = [sys.executable, __file__, "--worker", firm_name]
    if limit_points is not None:
        command += ["--limit", str(limit_points)]
    if ask:
        command += ["--ask", ask]
    run = subprocess.run(command, capture_output=True, text=True, check=False)
    expect(run.returncode == 0, f"firm {firm_name}'s server failed:\n{run.stderr[-800:]}")
    return json.loads(run.stdout)


# ---- Printing ------------------------------------------------------------------------


def drift_text(result):
    """The drift numbers exactly as check_drift returned them."""
    return ", ".join(f"{name} {points}" for name, points in result.get("drift_points", {}).items())


def household_line(household):
    result = household["result"]
    return f"    {household['id']:<5} {household['name']:<30} {result['decision']:<8} {drift_text(result)}"


def step(number, heading):
    print(f"\nStep {number}. {heading}")


def shell(command, env=None):
    """Run a command; return (exit status, output)."""
    run = subprocess.run(
        command, cwd=REPO_DIR, env=env, capture_output=True, text=True, check=False
    )
    return run.returncode, (run.stdout + run.stderr).strip()


# ---- The steps -----------------------------------------------------------------------


def one_package(install):
    step(1, "One shared package")
    print("  Every firm installs the same plugin with two commands:")
    print(f"    claude plugin marketplace add {MARKETPLACE}")
    print(f"    claude plugin install {PLUGIN}")
    print()
    print(f"    {'Shared, the same for every firm':<38} Kept by each firm, never shared")
    rows = [
        ("skills/rebalance-review/SKILL.md", "its folder ~/.config/advisor-desk/<firm>/"),
        ("server.py, connect.py, firm.py", "firm.json there: its drift limit"),
        ("firms/template.json, to copy", "its Salesforce and Snowflake logins"),
        ("the checks in tests/ and setup/", "its audit log, log/<firm>/calls.log"),
    ]
    for shared, kept in rows:
        print(f"    {shared:<38} {kept}")

    in_firms = sorted(path.name for path in (REPO_DIR / "firms").iterdir())
    expect(in_firms == ["template.json"], f"firms/ should hold only template.json: {in_firms}")
    print("  This copy's firms/ folder holds only template.json: no firm's rules.")

    if install:
        install_for_real()


def install_for_real():
    """Run the two install commands against a throwaway Claude settings folder."""
    expect(shutil.which("claude"), "--install needs the claude command")
    before = installed_plugins(os.environ)
    with tempfile.TemporaryDirectory() as scratch:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": scratch}
        print(f"\n  --install: a throwaway Claude settings folder, CLAUDE_CONFIG_DIR={scratch}")
        for command in (
            ["claude", "plugin", "marketplace", "add", MARKETPLACE],
            ["claude", "plugin", "install", PLUGIN],
        ):
            status, output = shell(command, env)
            last = output.splitlines()[-1] if output else ""
            print(f"    $ {' '.join(command)}")
            print(f"      {'✔' + last.split('✔', 1)[1] if '✔' in last else last}")
            expect(status == 0, f"{' '.join(command)} failed:\n{output}")
        installed = installed_plugins(env)
        expect(PLUGIN in installed, f"{PLUGIN} is not in the throwaway plugin list")
        print(f"    Installed there: {', '.join(installed)}")

        # What GitHub served, not this working copy: the claim must hold for the real install.
        name = PLUGIN.split("@")[0]
        folders = list(Path(scratch).glob(f"plugins/cache/*/{name}/*/firms"))
        expect(folders, "the installed plugin has no firms/ folder")
        for folder in folders:
            files = sorted(path.name for path in folder.iterdir())
            expect(
                files == ["template.json"],
                f"the installed firms/ should hold only template.json, but holds {files}."
                " GitHub has an older version: push this change first.",
            )
        print("    The installed copy's firms/ folder also holds only template.json.")
    expect(installed_plugins(os.environ) == before, "your own plugin list changed")
    print("  Your own Claude plugin list is unchanged.")


def installed_plugins(env):
    """Names under 'Installed plugins' in `claude plugin list`."""
    status, output = shell(["claude", "plugin", "list"], env)
    expect(status == 0, f"claude plugin list failed:\n{output}")
    names, in_section = [], False
    for line in output.splitlines():
        if line.strip().endswith("plugins:"):
            in_section = line.strip() == "Installed plugins:"
        elif in_section and line.strip().startswith("❯"):
            names.append(line.strip().lstrip("❯ ").strip())
    return names


def own_rules(answers):
    step(2, "Same skill and code, each firm's own rule")
    for firm_name, answer in answers.items():
        limit = answer["limit_points"]
        print(f"  Firm {firm_name}: limit_points {limit} in its own firm.json")
        for household in answer["households"]:
            result = household["result"]
            expect(
                result["decision"] in ("CALL", "NO CALL"),
                f"firm {firm_name} {household['id']}: {result['decision']}",
            )
            expect(result["limit"] == limit, f"{household['id']} used limit {result['limit']}")
            print(household_line(household))
    limits = {answer["limit_points"] for answer in answers.values()}
    expect(len(limits) == len(answers), "the firms should have different limits")
    print("  Every decision and number above is check_drift's answer, printed as returned.")


def new_limit(answer_a, new_limit_points):
    step(3, "A different limit needs no code change")
    old = answer_a["limit_points"]
    print(f"  Firm a edits its own firm.json: limit_points {old} -> {new_limit_points}.")
    print("  Same code, restarted.")
    after = {h["id"]: h for h in ask_firm("a", limit_points=new_limit_points)["households"]}
    flipped = [
        h
        for h in answer_a["households"]
        if after[h["id"]]["result"]["decision"] != h["result"]["decision"]
    ]
    expect(flipped, f"no household of firm a changes its decision at limit {new_limit_points}")
    shown = flipped[0]
    later = after[shown["id"]]
    expect(
        later["result"]["drift_points"] == shown["result"]["drift_points"],
        "the drift numbers changed with the limit",
    )
    print(f"    {shown['id']}  {shown['name']}")
    for limit, result in ((old, shown["result"]), (new_limit_points, later["result"])):
        print(f"      limit {limit}: {result['decision']:<8} {drift_text(result)}")
    print(
        f"  Same drift, different decision. {len(flipped)} of firm a's "
        f"{len(answer_a['households'])} households change."
    )


def stay_apart(answer_a, answer_b):
    step(4, "Firms stay apart")
    foreign = answer_a["households"][0]["id"]
    asked = ask_firm("b", ask=foreign)["asked"]
    print(f"  Firm b's server is asked for {foreign}, one of firm a's households:")
    print(f"    check_drift({foreign!r})    -> {json.dumps(asked['check_drift'])}")
    print(f"    client_context({foreign!r}) -> {json.dumps(asked['client_context'])}")
    expect(
        asked["check_drift"].get("decision") == "UNKNOWN HOUSEHOLD",
        f"firm b's check_drift answered for firm a's {foreign}",
    )
    expect(
        asked["client_context"].get("status") == "UNKNOWN HOUSEHOLD",
        f"firm b's client_context answered for firm a's {foreign}",
    )
    ids_a = {h["id"] for h in answer_a["households"]}
    ids_b = {h["id"] for h in answer_b["households"]}
    expect(not ids_a & ids_b, f"both firms list {sorted(ids_a & ids_b)}")
    print(f"  Firm b lists {len(ids_b)} households, none of them firm a's.")


def share_back(answer_a):
    step(5, "Sharing back safely")
    name = answer_a["households"][0]["name"]
    with tempfile.TemporaryDirectory() as scratch:
        change = Path(scratch) / "firm-b-change"
        skill_copy = change / "skills" / "rebalance-review" / "SKILL.md"
        skill_copy.parent.mkdir(parents=True)

        print("  Firm b improves the skill and sends it back. Its example names a household:")
        status, output = check_skill(skill_copy, change, f"Example: {name}")
        expect(status == 1, "check_shareable let a household name through")
        print("  Blocked. Firm b puts a placeholder in place of the name:")
        status, output = check_skill(skill_copy, change, "Example: <household>")
        expect(status == 0, f"check_shareable blocked the clean version:\n{output}")

    print("  And the files every firm installs today:")
    print("    $ uv run setup/check_shareable.py")
    status, output = shell(["uv", "run", "--quiet", "setup/check_shareable.py"])
    print("\n".join(f"      {line}" for line in output.splitlines()))
    expect(status == 0, "the shared files name a household")


def check_skill(skill_copy, change, example):
    """Write the real SKILL.md with one example line added, then run check_shareable on it."""
    lines = SKILL_FILE.read_text().splitlines()
    at = next((n + 1 for n, line in enumerate(lines) if line.startswith("3. ")), len(lines))
    line = f"   {example}: CALL, with the drift numbers exactly as returned."
    lines.insert(at, line)
    skill_copy.write_text("\n".join(lines) + "\n")
    print(f"    + {line.strip()}")
    print("    $ uv run setup/check_shareable.py firm-b-change")
    status, output = shell(["uv", "run", "--quiet", "setup/check_shareable.py", str(change)])
    output = output.replace(f"{change.parent}/", "")
    print("\n".join(f"      {line}" for line in output.splitlines()))
    return status, output


def live_part():
    step(6, "The live part")
    print("  FIRM=a ./demo.sh")
    print('  Then ask: "Who do I need to call this week?"')
    print("  That reads the practice Salesforce and Snowflake, read only.")
    print("  The AI drafts; a person approves. Follow-up drafts are the next thing to build.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-pause", action="store_true", help="never wait for Enter")
    parser.add_argument("--install", action="store_true", help="install into a throwaway folder")
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    parser.add_argument("--limit", type=json.loads, help=argparse.SUPPRESS)
    parser.add_argument("--ask", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.worker:
        run_worker(args.worker, args.limit, args.ask)
        return 0

    pausing = not args.no_pause and sys.stdin.isatty()

    def pause():
        if pausing:
            input("\n  [Enter] next step ")

    print("Drift Watch: one plugin, shared by two firms. Made-up data, offline, no AI.")
    try:
        one_package(args.install)
        pause()
        answers = {name: ask_firm(name) for name in ("a", "b")}
        own_rules(answers)
        pause()
        new_limit(answers["a"], answers["b"]["limit_points"])
        pause()
        stay_apart(answers["a"], answers["b"])
        pause()
        share_back(answers["a"])
        pause()
        live_part()
    except StoryBroken as problem:
        print(f"\nDEMO STOPPED: {problem}")
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nDemo stopped.")
        return 130
    print("\nAll steps checked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
