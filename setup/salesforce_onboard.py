# /// script
# dependencies = ["httpx", "snowflake-connector-python"]
# ///
"""Sets up, or checks, the Salesforce side of a firm: a Read Only login for this app.

    uv run setup/salesforce_onboard.py FIRM [--check] [--limit POINTS]
        [--login-url URL] [--client-id ID] [--username NAME] [--email ADDRESS] [--no-authorize]

Both modes first make sure the firm has its own rules: if <settings>/FIRM/firm.json is
missing, it is made from firms/template.json, with --limit as its drift limit if given.
An existing firm.json is never changed.

Setup mode (the default) needs a Salesforce administrator for about two minutes:
  1. The administrator signs in once in a browser. That token stays in memory and is never saved.
  2. The Firm__c text field on Account is created if it is missing.
  3. A permission set that lets the reader see Firm__c (read only) is created and assigned.
  4. The reader user is created on the standard Read Only profile if it is missing. A new user
     gets a random password, printed once; Salesforce makes the person change it at first sign-in.
  5. The reader signs in once (a private window), and its refresh token is saved to this firm's
     salesforce.json. Skip this with --no-authorize.
  Then the check below runs. Every step can be run again: what exists is left alone.

--check needs no administrator. It signs in with the saved login and verifies that the login is
on the Read Only profile, that Salesforce reports no create, update or delete right on Accounts,
and that the firm's households (Accounts with Firm__c set to the firm's name) are visible. The
check only asks; it never writes to Salesforce.

Not done here, because Salesforce does not allow it through the API: creating the External Client
App ("Advisor Desk"; callback http://localhost:1717/callback; scopes api and refresh_token; users
may self-authorize). Its Consumer Key is the --client-id. See docs/ONBOARDING.md.
"""

import argparse
import base64
import hashlib
import http.server
import json
import math
import os
import re
import secrets
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import httpx

CALLBACK_PORT = 1717
REDIRECT_URI = f"http://localhost:{CALLBACK_PORT}/callback"
API_VERSION = "v62.0"
TIMEOUT_SECONDS = 30
WAIT_FOR_BROWSER_SECONDS = 300

READ_ONLY_PROFILE = "Read Only"
PERMISSION_SET = "Advisor_Desk_Firm_Read"
DEFAULT_READER = "advisor.desk.reader@drift-watch.example.com"


# ---- Salesforce sign-in in a browser (OAuth with PKCE) ----


def browser_sign_in(login_url, client_id, scope, who, open_browser):
    """Send `who` to Salesforce's login page and return the token response."""
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    state = secrets.token_urlsafe(16)
    url = f"{login_url}/services/oauth2/authorize?" + urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "scope": scope,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            # always ask for a password, so the wrong person's open session is not used
            "prompt": "login",
        }
    )
    print(f"\nSign in as {who}:\n  {url}\n", flush=True)
    if open_browser:
        webbrowser.open(url)
    code = wait_for_code(state)
    response = httpx.post(
        f"{login_url}/services/oauth2/token",
        timeout=TIMEOUT_SECONDS,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": verifier,
        },
    )
    response.raise_for_status()
    return response.json()


def wait_for_code(state):
    """Listen on localhost for Salesforce's redirect and return the authorization code."""
    received = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.update(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", CALLBACK_PORT), Handler)
    server.timeout = WAIT_FOR_BROWSER_SECONDS
    server.handle_request()
    server.server_close()
    if received.get("state") != state or "code" not in received:
        sys.exit(
            f"No valid sign-in came back "
            f"({received.get('error_description') or 'timed out or wrong state'})."
        )
    return received["code"]


# ---- Salesforce REST calls ----


class Org:
    """A signed-in Salesforce session. Use it for what the signed-in person may do."""

    def __init__(self, token):
        self.base = f"{token['instance_url']}/services/data/{API_VERSION}"
        self.headers = {"Authorization": f"Bearer {token['access_token']}"}
        self.user_id = token["id"].rsplit("/", 1)[-1]

    def request(self, method, path, **kwargs):
        return httpx.request(
            method, self.base + path, headers=self.headers, timeout=TIMEOUT_SECONDS, **kwargs
        )

    def query(self, soql, tooling=False):
        response = self.request(
            "GET", ("/tooling" if tooling else "") + "/query", params={"q": soql}
        )
        response.raise_for_status()
        return response.json()["records"]

    def count(self, soql):
        response = self.request("GET", "/query", params={"q": soql})
        response.raise_for_status()
        return response.json()["totalSize"]  # a SELECT COUNT() query has no records, only this

    def create(self, sobject, fields, tooling=False):
        response = self.request(
            "POST", f"{'/tooling' if tooling else ''}/sobjects/{sobject}", json=fields
        )
        if response.status_code != 201:
            sys.exit(f"Salesforce refused to create {sobject}: {response.text}")
        return response.json()["id"]


def soql_text(value):
    """Quote a value for a SOQL string."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


# ---- Setup steps. Each returns quietly if the thing already exists. ----


def ensure_firm_field(org):
    fields = org.request("GET", "/sobjects/Account/describe").json()["fields"]
    if any(field["name"] == "Firm__c" for field in fields):
        print("Firm__c field: already there")
        return
    org.create(
        "CustomField",
        {
            "FullName": "Account.Firm__c",
            "Metadata": {
                "label": "Firm",
                "type": "Text",
                "length": 20,
                "description": "Which firm owns this household. "
                "Drift Watch shows an advisor only their firm's.",
            },
        },
        tooling=True,
    )
    print("Firm__c field: created")


def ensure_reader_permission_set(org):
    found = org.query(f"SELECT Id FROM PermissionSet WHERE Name = {soql_text(PERMISSION_SET)}")
    if found:
        set_id, note = found[0]["Id"], "already there"
    else:
        set_id = org.create(
            "PermissionSet", {"Name": PERMISSION_SET, "Label": "Advisor Desk firm read"}
        )
        note = "created"
    if not org.query(
        f"SELECT Id FROM FieldPermissions WHERE ParentId = {soql_text(set_id)} "
        "AND Field = 'Account.Firm__c'"
    ):
        org.create(
            "FieldPermissions",
            {
                "ParentId": set_id,
                "SobjectType": "Account",
                "Field": "Account.Firm__c",
                "PermissionsRead": True,
                "PermissionsEdit": False,
            },
        )
        note += ", field read added"
    print(f"Permission set {PERMISSION_SET}: {note}")
    return set_id


def ensure_reader(org, username, email, permission_set_id):
    """Return the reader's user id, and a new password if the user was just created."""
    profile = org.query(f"SELECT Id FROM Profile WHERE Name = {soql_text(READ_ONLY_PROFILE)}")
    if not profile:
        sys.exit(
            f"This org has no {READ_ONLY_PROFILE!r} profile. "
            "Ask Salesforce support or pick another read-only profile."
        )
    found = org.query(
        f"SELECT Id, IsActive, Profile.Name FROM User WHERE Username = {soql_text(username)}"
    )
    password = None
    if found:
        user = found[0]
        if user["Profile"]["Name"] != READ_ONLY_PROFILE or not user["IsActive"]:
            sys.exit(
                f"{username} exists but is not an active {READ_ONLY_PROFILE!r} user. "
                "Use another --username."
            )
        user_id = user["Id"]
        print(f"Reader {username}: already there")
    else:
        user_id = org.create(
            "User",
            {
                "Username": username,
                "Email": email,
                "LastName": "Advisor Desk Reader",
                "Alias": "adreader",
                "ProfileId": profile[0]["Id"],
                "TimeZoneSidKey": "America/New_York",
                "LocaleSidKey": "en_US",
                "EmailEncodingKey": "UTF-8",
                "LanguageLocaleKey": "en_US",
            },
        )
        password = secrets.token_urlsafe(14) + "aA1!"
        response = org.request(
            "POST", f"/sobjects/User/{user_id}/password", json={"NewPassword": password}
        )
        if response.status_code != 204:
            sys.exit(f"Salesforce refused to set the password: {response.text}")
        print(f"Reader {username}: created on the {READ_ONLY_PROFILE!r} profile")
    if not org.query(
        f"SELECT Id FROM PermissionSetAssignment WHERE AssigneeId = {soql_text(user_id)} "
        f"AND PermissionSetId = {soql_text(permission_set_id)}"
    ):
        org.create(
            "PermissionSetAssignment", {"AssigneeId": user_id, "PermissionSetId": permission_set_id}
        )
        print(f"Permission set assigned to {username}")
    return user_id, password


# ---- The check: what the saved login can and cannot do ----


def check(firm_name):
    import connect  # imported late: it needs FIRM and the settings folder to exist

    problems = []
    token = connect.salesforce_token()
    org = Org(token)
    user = org.query(
        f"SELECT Username, Profile.Name FROM User WHERE Id = {soql_text(org.user_id)}"
    )[0]
    print(f"Signed in as {user['Username']} (profile {user['Profile']['Name']})")
    if user["Profile"]["Name"] != READ_ONLY_PROFILE:
        problems.append(
            f"the login is on profile {user['Profile']['Name']!r}, not {READ_ONLY_PROFILE!r}"
        )

    # Ask Salesforce what this login may do to Accounts. Nothing is written, even if it is wrong.
    account = org.request("GET", "/sobjects/Account/describe").json()
    rights = {name: account[name] for name in ("createable", "updateable", "deletable")}
    print(f"Account rights for this login: {rights}")
    for name, allowed in rights.items():
        if allowed:
            problems.append(
                f"the login can change Accounts ({name}): "
                f"it must be on the {READ_ONLY_PROFILE!r} profile"
            )

    households = connect.query_accounts("AccountNumber", "Name")
    print(f"Households tagged Firm__c = {firm_name!r}: {len(households)}")
    if not households:
        problems.append(f"no households carry Firm__c = {firm_name!r}")
    elif any(not row["AccountNumber"] for row in households):
        problems.append(
            "some households have no AccountNumber, so they cannot match a Snowflake CLIENT_KEY"
        )

    print(
        f"Accounts with no Firm__c tag (never shown to anyone): "
        f"{org.count('SELECT COUNT() FROM Account WHERE Firm__c = null')}"
    )
    others = org.count(f"SELECT COUNT() FROM Account WHERE Firm__c != {soql_text(firm_name)}")
    print(
        f"Other firms' Accounts this login could read in Salesforce: {others} "
        "(the app's filter hides them; "
        "only a separate login per firm, or a separate org, stops the login itself)"
    )

    for problem in problems:
        print("FAIL:", problem)
    print("FAILED" if problems else "PASSED")
    return not problems


# ---- Setup ----


def ensure_firm_rules(rules_file, template_file, limit):
    """Make the firm's firm.json from the template if it is missing; never overwrite one."""
    template = json.loads(template_file.read_text())
    if limit is not None:
        template["limit_points"] = int(limit) if limit.is_integer() else limit
    try:
        handle = os.open(rules_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        note = " (--limit ignored: edit the file to change it)" if limit is not None else ""
        print(f"Rules {rules_file}: already there{note}")
        return
    with os.fdopen(handle, "w") as rules:
        json.dump(template, rules, indent=2)
        rules.write("\n")
    print(f"Rules {rules_file}: created, limit_points {template['limit_points']}")


def positive_number(text):
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number above zero")
    return value


def main():
    parser = argparse.ArgumentParser(
        description="Set up or check a firm's Salesforce login for Drift Watch."
    )
    parser.add_argument("firm")
    parser.add_argument(
        "--check", action="store_true", help="only check the saved login; no administrator needed"
    )
    parser.add_argument(
        "--limit",
        type=positive_number,
        help="drift limit in points for a new firm.json (default: the template's)",
    )
    parser.add_argument(
        "--login-url", help="the org's My Domain URL, e.g. https://yourfirm.my.salesforce.com"
    )
    parser.add_argument("--client-id", help="Consumer Key of the External Client App")
    parser.add_argument(
        "--username",
        default=DEFAULT_READER,
        help="the reader's Salesforce username (unique across all of Salesforce)",
    )
    parser.add_argument(
        "--email", help="where Salesforce sends the reader's mail (default: the username)"
    )
    parser.add_argument(
        "--no-authorize", action="store_true", help="stop before the reader signs in"
    )
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(repo_dir))
    # The same rule as firm.NAME_PATTERN, checked before any folder is made. firm.py cannot be
    # imported yet: it stops start-up when firm.json is missing, and this step may create it.
    if not re.fullmatch(r"[a-z0-9_-]+", args.firm):
        sys.exit(
            f"Firm name {args.firm!r} is not allowed. Use lower-case letters, digits, - or _ only."
        )
    settings_root = Path(
        os.environ.get("ADVISOR_CONFIG_DIR") or Path.home() / ".config" / "advisor-desk"
    )
    (settings_root / args.firm).mkdir(mode=0o700, parents=True, exist_ok=True)
    ensure_firm_rules(
        settings_root / args.firm / "firm.json", repo_dir / "firms" / "template.json", args.limit
    )
    os.environ["FIRM"] = args.firm
    import connect  # imported late: it needs FIRM, the settings folder and firm.json to exist

    if args.check:
        sys.exit(0 if check(args.firm) else 1)

    saved = {}
    saved_path = settings_root / args.firm / "salesforce.json"
    if saved_path.exists():
        saved = json.loads(saved_path.read_text())
    login_url = (args.login_url or saved.get("login_url") or "").rstrip("/")
    client_id = args.client_id or saved.get("client_id")
    if not login_url or not client_id:
        sys.exit("Give --login-url and --client-id (the External Client App's Consumer Key).")

    admin = Org(
        browser_sign_in(
            login_url, client_id, "api", "a Salesforce ADMINISTRATOR", open_browser=True
        )
    )
    ensure_firm_field(admin)
    permission_set_id = ensure_reader_permission_set(admin)
    _, password = ensure_reader(
        admin, args.username, args.email or args.username, permission_set_id
    )
    if password:
        print(
            f"\nPassword for {args.username} (shown once; Salesforce asks for a new one at first "
            f"sign-in):\n  {password}"
        )

    if args.no_authorize:
        print("\nStopped before the reader signs in (--no-authorize).")
        return
    token = browser_sign_in(
        login_url,
        client_id,
        "api refresh_token",
        f"{args.username} (use a private window)",
        open_browser=False,
    )
    if "refresh_token" not in token:
        sys.exit("Salesforce gave no refresh token. Check the app's scopes include refresh_token.")
    connect.store_salesforce_login(
        {"login_url": login_url, "client_id": client_id, "refresh_token": token["refresh_token"]}
    )
    print(f"Saved the reader's login for firm {args.firm}.\n")
    sys.exit(0 if check(args.firm) else 1)


if __name__ == "__main__":
    main()
