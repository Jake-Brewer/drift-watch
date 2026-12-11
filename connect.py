"""Connections to the two practice systems, Salesforce and Snowflake.

Each system's sign-in settings are a JSON file. To keep secrets out of git, they
live outside the repo, in a folder of their own for each firm (see firm.py):

    ~/.config/advisor-desk/<firm>/
        salesforce.json   login_url, client_id, refresh_token (one org; each Account's Firm__c tag says whose it is)
        snowflake.json    account, user, key_file, role, warehouse, positions_table

Each firm has its own Snowflake user, role, key and table. Only salesforce.json is
shared: firm b's folder links to firm a's, because the demo has a single Salesforce
org, and Salesforce retires the old refresh token each time it issues a new one, so
two separate copies of the same login would lock each other out.

The Salesforce login is a user of its own, advisor.desk.reader, on the standard Read Only
profile, so Salesforce itself refuses any create, update or delete (the Snowflake roles do
the same there). Its refresh token comes from the "Advisor Desk practice" external client
app (scopes api and refresh_token, callback http://localhost:1717/callback).
"""

import fcntl
import json
import logging
import os
import re
import tempfile

import httpx
import snowflake.connector

import firm

SALESFORCE_API_VERSION = "v62.0"
HTTP_TIMEOUT_SECONDS = 30

# DATABASE.SCHEMA.TABLE, or fewer parts. Quoted names are not supported.
TABLE_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*(\.[A-Za-z_][A-Za-z0-9_$]*){0,2}")

# The Salesforce access token, kept for this process. Salesforce allows only a few live tokens
# per login, so signing in on every query lets one busy process retire another's token.
_token = None

FIELD_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
FIRM_NAME_PATTERN = re.compile(r"[a-z0-9_-]+")

# The Snowflake driver logs routine activity at INFO, which would clutter our output.
logging.getLogger("snowflake").setLevel(logging.WARNING)


def query_accounts(*fields):
    """Return the named fields of this firm's households, and only this firm's.

    The firm filter is added here, in one place, from firm.NAME. Callers cannot pass
    their own SOQL, so no tool can ask for another firm's households, whatever the AI
    is told. Each Account carries a Firm__c tag with the name of the firm that owns it.
    """
    if not fields or not all(FIELD_NAME_PATTERN.fullmatch(name) for name in fields):
        raise ValueError(f"not a list of Account field names: {fields!r}")
    if not FIRM_NAME_PATTERN.fullmatch(firm.NAME):
        raise SystemExit(f"Firm name {firm.NAME!r} is not safe to put in a query")
    return _query_salesforce(
        f"SELECT {', '.join(fields)} FROM Account WHERE Firm__c = '{firm.NAME}' ORDER BY Name"
    )


def _query_salesforce(soql):
    """Run a SOQL query and return its records.

    Private on purpose: only query_accounts may call it, so every query has the firm filter.
    Only the first page of results is returned, which is plenty for the practice data.
    """
    global _token
    for attempt in (1, 2):
        token = salesforce_token()
        response = httpx.get(
            f"{token['instance_url']}/services/data/{SALESFORCE_API_VERSION}/query",
            params={"q": soql},
            headers={"Authorization": f"Bearer {token['access_token']}"},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        if response.status_code == 401 and attempt == 1:
            _token = None  # expired or retired: sign in once more and retry
            continue
        response.raise_for_status()
        return response.json()["records"]


def salesforce_token():
    """The Salesforce access token for this process: signs in the first time, then reuses it.

    The setup checks use it to ask who the login is. Queries go through query_accounts.
    """
    global _token
    if _token is None:
        _token = _sign_in()
    return _token


def store_salesforce_login(settings):
    """Save a new salesforce.json (login_url, client_id, refresh_token) for this firm.

    Used once, when a firm is onboarded. It takes the same lock as _sign_in, so it cannot
    overwrite a token that a running server has just rotated.
    """
    path = _settings_path("salesforce")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path.with_name("salesforce.lock"), "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        _save_settings("salesforce", settings)


def query_snowflake(sql, *params):
    """Run a query, filling each `?` in `sql` from `params`, and return all rows.

    Signs in as a service user with a key pair, not a password. Nothing here
    stops a write: read-only access comes from the role named in the settings.
    """
    settings = _load_settings("snowflake")
    with snowflake.connector.connect(
        account=settings["account"],
        user=settings["user"],
        private_key_file=settings["key_file"],
        role=settings["role"],
        warehouse=settings["warehouse"],
        paramstyle="qmark",
    ) as connection:
        return connection.cursor().execute(sql, params).fetchall()


def snowflake_table(setting):
    """Return the table name this firm's snowflake.json gives under `setting`.

    Each firm has its own Snowflake, so its database and schema names differ. A
    bind `?` cannot stand in for a table name, so the name is checked here before
    anyone puts it into a query. It comes from the settings file, never from the AI.
    """
    name = _load_settings("snowflake").get(setting)
    if not name or not TABLE_NAME_PATTERN.fullmatch(name):
        raise SystemExit(
            f"snowflake.json for firm {firm.NAME!r} needs {setting!r}, "
            f"a table name like DATABASE.SCHEMA.TABLE (got {name!r})"
        )
    return name


def _sign_in():
    """Trade the stored refresh token for a short-lived Salesforce access token.

    Salesforce may rotate the refresh token, which retires the old one. The lock
    lets only one process refresh at a time, so two never spend the same token,
    and the new token is saved before the next process can read the settings.
    """
    # The lock sits beside the real settings file, so firms that share a login share a lock.
    lock_path = _settings_path("salesforce").with_name("salesforce.lock")
    with open(lock_path, "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)  # released when the file closes
        settings = _load_settings("salesforce")
        response = httpx.post(
            f"{settings['login_url']}/services/oauth2/token",
            data={
                "grant_type": "refresh_token",
                "client_id": settings["client_id"],
                "refresh_token": settings["refresh_token"],
            },
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        token = response.json()
        if token.get("refresh_token"):
            _save_settings("salesforce", {**settings, "refresh_token": token["refresh_token"]})
        return token


def _load_settings(system):
    """Read `<system>.json` from the settings folder."""
    return json.loads(_settings_path(system).read_text())


def _save_settings(system, settings):
    """Replace `<system>.json` in one step.

    Writing a temporary file and renaming it means a crash cannot leave a
    half-written file. `mkstemp` also keeps the file readable by its owner only.
    A link is followed, so the real file is updated and the link stays a link.
    """
    path = _settings_path(system)
    handle, temp_path = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "w") as temp_file:
        json.dump(settings, temp_file)
    os.replace(temp_path, path)


def _settings_path(system):
    """Where `<system>.json` really is: this firm's folder, or wherever a link leads."""
    return (firm.CONFIG_DIR / f"{system}.json").resolve()
