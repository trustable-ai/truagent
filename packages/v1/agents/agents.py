"""The agents of the app and their saved results, for the UI. Read only.

GET /api/my/v1/agents                    the agents
GET /api/my/v1/agents?agent=NAME         its runs, newest first, without content
GET /api/my/v1/agents?agent=NAME&run=ID  one run, with its content
"""

import base64
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
RUN = re.compile(r"\d{8}T\d{12}Z")
MAX_RUNS = 50
PAGE = 200


def functions():
    """All the functions of the app. The key of the app must never be returned."""
    key = base64.b64encode(os.environ["__OW_API_KEY"].encode()).decode()
    found = []
    while True:
        request = urllib.request.Request(
            f"{os.environ['__OW_API_HOST']}/api/v1/namespaces/_/actions"
            f"?limit={PAGE}&skip={len(found)}",
            headers={"Authorization": f"Basic {key}"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            page = json.load(response)
        found += page
        if len(page) < PAGE:
            return found


def list_agents():
    agents = {}
    for function in functions():
        notes = {a["key"]: a["value"] for a in function.get("annotations", [])}
        name = notes.get("agent")
        if isinstance(name, str) and NAME.fullmatch(name):
            description = str(notes.get("description") or "")
            agents[name] = {"name": name, "description": description}
    return [agents[name] for name in sorted(agents)]


def read_run(ctx, key):
    body = ctx.S3_CLIENT.get_object(Bucket=ctx.S3_DATA, Key=key)["Body"].read()
    return {"id": key.rsplit("/", 1)[1][: -len(".json")], **json.loads(body)}


def list_runs(ctx, name):
    prefix = f"agents/{name}/"
    found = ctx.S3_CLIENT.list_objects_v2(Bucket=ctx.S3_DATA, Prefix=prefix)
    keys = sorted((o["Key"] for o in found.get("Contents", [])), reverse=True)
    keys = [k for k in keys if RUN.fullmatch(k[len(prefix) :].removesuffix(".json"))]
    with ThreadPoolExecutor(10) as pool:
        runs = list(pool.map(lambda k: read_run(ctx, k), keys[:MAX_RUNS]))
    return [{k: r.get(k) for k in ("id", "time", "status", "title")} for r in runs]


def main(args, ctx=None):
    agents = list_agents()
    name, run = args.get("agent"), args.get("run")
    if name is None:
        return {"agents": agents}
    # Only an existing agent, so nothing outside agents/NAME/ can be read.
    if name not in [agent["name"] for agent in agents]:
        return {"error": "There is no such agent"}
    if run is None:
        return {"runs": list_runs(ctx, name)}
    if not isinstance(run, str) or not RUN.fullmatch(run):
        return {"error": "There is no such run"}
    try:
        return {"run": read_run(ctx, f"agents/{name}/{run}.json")}
    except ctx.S3_CLIENT.exceptions.NoSuchKey:
        return {"error": "There is no such run"}
