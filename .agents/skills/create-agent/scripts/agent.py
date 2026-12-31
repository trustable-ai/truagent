#!/usr/bin/env python3
"""Create, run, schedule and remove the agents of this app.

    agent.py new NAME "DESCRIPTION"   create packages/agents/NAME
    agent.py run NAME                 wait for its deploy, run it once, show the outcome
    agent.py schedule NAME "WHEN"     run it on a schedule with Hermes ("every 2h", "0 9 * * *")
    agent.py unschedule NAME          remove its schedule
    agent.py remove NAME              remove its schedule, its function and its folder
    agent.py list                     the agents of this app and their schedules
"""

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TEMPLATE = Path(__file__).resolve().parents[1] / "template"
AGENTS = ROOT / "packages" / "agents"
APP = ROOT.name
HERMES = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
DEPLOY_WAIT = 90  # seconds


class Failure(Exception):
    pass


def check_name(name):
    if not NAME.fullmatch(name) or len(name) > 40 or name in ("true", "false", "null"):
        raise Failure(
            f"invalid name '{name}': use lowercase letters, numbers and hyphens"
        )
    return name


def existing(name):
    folder = AGENTS / check_name(name)
    if not (folder / "__main__.py").is_file():
        raise Failure(f"there is no agent '{name}' in packages/agents")
    return folder


def new(name, description):
    folder = AGENTS / check_name(name)
    if folder.exists():
        raise Failure(f"{folder.relative_to(ROOT)} already exists")
    # The description goes through the shell-like parser of the deploy.
    if not description.strip() or re.search(r'["\\$`\r\n]', description):
        raise Failure('the description must be one line, without " \\ $ or `')
    main = (TEMPLATE / "main.py.txt").read_text()
    main = main.replace("{{name}}", name).replace("{{description}}", description)
    folder.mkdir(parents=True)
    shutil.copy(TEMPLATE / "agent_run.py", folder)
    shutil.copy(TEMPLATE / "agent.py", folder)
    (folder / "__main__.py").write_text(main)
    print(f"Created {folder.relative_to(ROOT)}. Write the agent in its agent.py.")


def login():
    """The API host and the key of this app, from the current ops login."""
    path = Path.home() / ".wskprops"
    props = {}
    if path.is_file():
        lines = path.read_text().splitlines()
        props = dict(line.split("=", 1) for line in lines if "=" in line)
    # Trustant logs in to the app that is open: another app has another key.
    if props.get("NAMESPACE") != APP or not props.get("AUTH"):
        raise Failure(f"Trustant is not logged in to '{APP}': open this app in Trustant")
    host = props.get("APIHOST", "")
    if "://" not in host:
        host = "https://" + host
    return host.rstrip("/"), props["AUTH"]


def url(host, name):
    return f"{host}/api/v1/namespaces/_/actions/agents/{name}"


def call(method, address, key, body=None, timeout=30):
    request = urllib.request.Request(
        address,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Basic " + base64.b64encode(key.encode()).decode(),
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except ValueError:
            return e.code, {}
    except OSError as e:
        raise Failure(f"cannot reach the API of the app: {e}")


def wait_deployed(name, host, key):
    folder = existing(name)
    changed = max(f.stat().st_mtime for f in folder.glob("*.py")) * 1000
    end = time.monotonic() + DEPLOY_WAIT
    while True:
        status, action = call("GET", url(host, name), key)
        if status == 200 and action.get("updated", 0) >= changed:
            return
        if status not in (200, 404):
            raise Failure(f"cannot read the function: HTTP {status}")
        if time.monotonic() > end:
            state = "its last change is" if status == 200 else "it is"
            raise Failure(f"{state} not deployed: redeploy the app, then try again")
        time.sleep(2)


def run(name):
    host, key = login()
    wait_deployed(name, host, key)
    status, answer = call(
        "POST", url(host, name) + "?blocking=true&result=true", key, {}, timeout=90
    )
    if status == 202:
        print("Still running: its result will appear in the UI.")
        return
    body = answer.get("body")
    if status != 200 or not isinstance(body, dict) or "saved" not in body:
        raise Failure(f"nothing was saved (HTTP {status}): {json.dumps(answer)[:500]}")
    if body["status"] != "done":
        raise Failure(f"the run failed: {body['error']}")
    print(f"Done, saved in {body['saved']}")


def hermes(*args):
    if not shutil.which("hermes"):
        raise Failure("Hermes is not installed here")
    done = subprocess.run(["hermes", "cron", *args], capture_output=True, text=True)
    if done.returncode:
        raise Failure((done.stderr or done.stdout).strip())
    return done.stdout.strip()


def job_name(name):
    return f"truagent-{APP}-{name}"


def jobs():
    path = HERMES / "cron" / "jobs.json"
    return json.loads(path.read_text()).get("jobs", []) if path.is_file() else []


def jobs_of(name):
    return [job["id"] for job in jobs() if job.get("name") == job_name(name)]


def private_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(text)


def schedule(name, when):
    host, key = login()
    wait_deployed(name, host, key)
    # The job keeps the key of its own app, because the login of ops changes
    # when another app is opened. It stays out of the app, of the script and of
    # the output.
    auth = HERMES / "truagent" / f"{APP}.auth"
    private_file(auth, f'user = "{key}"\n')
    private_file(
        HERMES / "scripts" / f"{job_name(name)}.sh",
        "#!/bin/bash\n"
        "# Written by the create-agent skill of truagent\n"
        f"exec curl -sS --fail -m 90 -K '{auth}' -X POST "
        "-H 'Content-Type: application/json' -d '{}' "
        f"'{url(host, name)}?blocking=true&result=true'\n",
    )
    old = jobs_of(name)
    hermes(
        "create", "--name", job_name(name), "--no-agent",
        "--script", f"{job_name(name)}.sh", "--deliver", "local", when,
    )
    for job in old:
        hermes("remove", job)
    print(f"'{name}' is scheduled: {when}")


def unschedule(name):
    check_name(name)
    found = jobs_of(name)
    for job in found:
        hermes("remove", job)
    (HERMES / "scripts" / f"{job_name(name)}.sh").unlink(missing_ok=True)
    if not any(j.get("name", "").startswith(job_name("")) for j in jobs()):
        (HERMES / "truagent" / f"{APP}.auth").unlink(missing_ok=True)
    print(f"'{name}' is no longer scheduled" if found else f"'{name}' had no schedule")


def remove(name):
    folder = existing(name)
    host, key = login()
    unschedule(name)
    shutil.rmtree(folder)
    folder.with_suffix(".zip").unlink(missing_ok=True)
    status, answer = call("DELETE", url(host, name), key)
    if status not in (200, 404):
        raise Failure(f"its function was not removed: HTTP {status}")
    print(f"Removed '{name}'. Its saved results stay in the data bucket.")


def show():
    folders = sorted(AGENTS.glob("*/__main__.py"))
    if not folders:
        print("No agents")
    for path in folders:
        name = path.parent.name
        print(f"{name}: {'scheduled' if jobs_of(name) else 'not scheduled'}")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for command, extra in (
        ("new", "description"),
        ("run", None),
        ("schedule", "when"),
        ("unschedule", None),
        ("remove", None),
    ):
        sub = commands.add_parser(command)
        sub.add_argument("name")
        if extra:
            sub.add_argument(extra)
    commands.add_parser("list")
    args = vars(parser.parse_args())
    command = args.pop("command")
    actions = {
        "new": new, "run": run, "schedule": schedule,
        "unschedule": unschedule, "remove": remove, "list": show,
    }
    try:
        actions[command](**args)
    except Failure as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
