import json
import logging
import ssl
import urllib.request
import urllib.error
import os

import certifi

logger = logging.getLogger("dombot.convex_http")

CONVEX_URL = os.getenv("CONVEX_URL", "")
_TIMEOUT = 8
_ssl_ctx = ssl.create_default_context(cafile=certifi.where())


def _call(endpoint: str, path: str, args: dict) -> dict:
    if not CONVEX_URL:
        return {"status": "error", "message": "CONVEX_URL not set"}

    url = f"{CONVEX_URL}/api/{endpoint}"
    payload = json.dumps({
        "path": path,
        "format": "convex_encoded_json",
        "args": args,
    }).encode()

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT, context=_ssl_ctx) as resp:
            body = json.loads(resp.read())
            return {"status": "success", "data": body}
    except Exception as e:
        logger.debug(f"Convex call failed: {e}")
        return {"status": "error", "message": str(e)}


def mutation(path: str, args: dict) -> dict:
    return _call("mutation", path, args)


def query(path: str, args: dict | None = None) -> dict:
    return _call("query", path, args or {})
