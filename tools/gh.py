"""Tiny GitHub REST helper for the planner. Reads the token from its file and never prints it.

Usage: python3 -I gh.py METHOD PATH [JSON-BODY]
Prints the HTTP status and the JSON reply.
"""
import json
import sys
import urllib.error
import urllib.request

TOKEN_FILE = "/root/.config/pokemon-planner/token"


def call(method, path, body=None):
    with open(TOKEN_FILE) as f:
        token = f.read().strip()
    req = urllib.request.Request(
        "https://api.github.com" + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pokemon-planner-publish",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None), dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw.decode(errors="replace")
        return e.code, data, dict(e.headers)


if __name__ == "__main__":
    method, path = sys.argv[1], sys.argv[2]
    body = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    status, data, _ = call(method, path, body)
    print(status)
    print(json.dumps(data, indent=1)[:4000])
