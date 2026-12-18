"""Pull the endpoint, headers and JSON body out of a pasted curl command."""

import json
import shlex
from urllib.parse import urlparse

from .schema import ENDPOINT_TO_API


def parse_curl(text):
    text = text.replace("\\\n", " ").replace("\\\r\n", " ")
    toks = shlex.split(text)
    url, headers, data = None, {}, None
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in ("-H", "--header") and i + 1 < len(toks):
            k, _, v = toks[i + 1].partition(":")
            headers[k.strip()] = v.strip()
            i += 2
            continue
        if t in ("-d", "--data", "--data-raw", "--data-binary", "--json") and i + 1 < len(toks):
            data = toks[i + 1]
            if t == "--json":
                headers.setdefault("content-type", "application/json")
            i += 2
            continue
        if t.startswith("http"):
            url = t
        elif t in ("--url",) and i + 1 < len(toks):
            url = toks[i + 1]
            i += 1
        i += 1
    if url is None:
        raise ValueError("No URL found in the curl command.")
    path = urlparse(url).path.rstrip("/")
    api = ENDPOINT_TO_API.get(path)
    body = json.loads(data) if data else {}
    return {"url": url, "path": path, "api": api, "headers": headers, "body": body}


def to_curl(path, headers, body):
    parts = [f"curl -X POST 'https://api.crustdata.com{path}'"]
    for k, v in headers.items():
        if k.lower() == "authorization":
            v = "Bearer $CRUSTDATA_API_KEY"
        parts.append(f"  -H '{k}: {v}'")
    parts.append("  -d '" + json.dumps(body, indent=2).replace("'", "'\\''") + "'")
    return " \\\n".join(parts)
