"""Run an agent and save its result in the data bucket.

Copied by the create-agent skill into every agent: change the copy in the
skill's template folder, not the one of a single agent.
"""

import json
import re
from datetime import datetime, timezone

KEEP = 50  # results kept for each agent
MAX_CONTENT = 100_000  # characters
SECRET_NAME = re.compile(r"KEY|SECRET|TOKEN|PASS")
SECRET_URL = re.compile(r"\w+://[^/\s]*@")  # with a user or a password


def run(name, builder, agent, args, ctx):
    now = datetime.now(timezone.utc)
    result = {
        "agent": name,
        "time": now.isoformat(),
        "status": "done",
        "title": "",
        "content": "",
        "error": None,
    }
    try:
        for connect in builder:
            connect(args, ctx)
        output = agent(args, ctx=ctx)
        if isinstance(output, str):
            output = {"content": output}
        if not isinstance(output, dict) or not output.get("content"):
            raise ValueError("the agent returned no content")
        result["title"] = str(output.get("title") or "")
        result["content"] = str(output["content"])[:MAX_CONTENT]
    except Exception as e:
        import traceback

        traceback.print_exc()
        result.update(status="failed", error=str(e) or type(e).__name__)

    # The results are shown in the UI: no credential must get there, for example
    # in the text of an error.
    secrets = [
        v
        for k, v in args.items()
        if isinstance(v, str)
        and (SECRET_NAME.search(k) and len(v) >= 6 or SECRET_URL.match(v))
    ]
    for field in ("title", "content", "error"):
        for secret in sorted(secrets, key=len, reverse=True):
            if result[field]:
                result[field] = result[field].replace(secret, "***")

    if not hasattr(ctx, "S3_CLIENT"):
        raise RuntimeError(f"no data bucket, result not saved: {result['error']}")
    prefix = f"agents/{name}/"
    key = f"{prefix}{now.strftime('%Y%m%dT%H%M%S%fZ')}.json"
    ctx.S3_CLIENT.put_object(
        Bucket=ctx.S3_DATA,
        Key=key,
        Body=json.dumps(result).encode(),
        ContentType="application/json",
    )
    found = ctx.S3_CLIENT.list_objects_v2(Bucket=ctx.S3_DATA, Prefix=prefix)
    for old in sorted(o["Key"] for o in found.get("Contents", []))[:-KEEP]:
        ctx.S3_CLIENT.delete_object(Bucket=ctx.S3_DATA, Key=old)
    return {"saved": key, "status": result["status"], "error": result["error"]}
