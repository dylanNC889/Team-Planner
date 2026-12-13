"""Push /root/pokemon-planner (minus .gitignore'd .cache) to dylanNC889/Team-Planner main as one commit.

Works on an empty repo: the first file goes in through the contents API (which creates main),
then everything is committed on top through the git data API.
Usage: python3 -I tools/publish.py "commit message"
"""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh  # noqa: E402

ROOT = "/root/pokemon-planner"
REPO = "/repos/dylanNC889/Team-Planner"
SKIP_DIRS = {".cache", ".git", "__pycache__"}


def must(status, data, ok=(200, 201)):
    if status not in ok:
        raise SystemExit(f"GitHub said {status}: {data}")
    return data


def files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            yield os.path.relpath(full, ROOT), full


def main():
    message = sys.argv[1]
    status, ref, _ = gh.call("GET", REPO + "/git/ref/heads/main")
    if status in (404, 409):  # empty repo: create main with the README
        with open(os.path.join(ROOT, "README.md"), "rb") as f:
            content = base64.b64encode(f.read()).decode()
        must(*gh.call("PUT", REPO + "/contents/README.md",
                      {"message": "Start repo\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>",
                       "content": content, "branch": "main"})[:2])
        ref = must(*gh.call("GET", REPO + "/git/ref/heads/main")[:2])
    else:
        must(status, ref)
    parent = ref["object"]["sha"]

    tree = []
    for rel, full in files():
        with open(full, "rb") as f:
            raw = f.read()
        blob = must(*gh.call("POST", REPO + "/git/blobs",
                             {"content": base64.b64encode(raw).decode(), "encoding": "base64"})[:2])
        mode = "100755" if os.access(full, os.X_OK) else "100644"
        tree.append({"path": rel, "mode": mode, "type": "blob", "sha": blob["sha"]})
        print(f"  {rel} ({len(raw):,} bytes)")

    new_tree = must(*gh.call("POST", REPO + "/git/trees", {"tree": tree})[:2])
    commit = must(*gh.call("POST", REPO + "/git/commits",
                           {"message": message, "tree": new_tree["sha"], "parents": [parent]})[:2])
    must(*gh.call("PATCH", REPO + "/git/refs/heads/main", {"sha": commit["sha"]})[:2])
    print(f"pushed {len(tree)} files as {commit['sha'][:10]}")


if __name__ == "__main__":
    main()
