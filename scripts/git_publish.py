#!/usr/bin/env python3
"""Push Update data commits to main when another merge may have landed first.

The Update data workflow checks out main, scrapes, then spends a few minutes on tests.
A pull request that merges in that window makes `git push` fail with "fetch first", and
`git tag -a` fail when the version tag is already on the remote. This helper fetches,
rebases and retries the push.

    python3 -I scripts/git_publish.py sync
    python3 -I scripts/git_publish.py push
    python3 -I scripts/git_publish.py push-tags
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ATTEMPTS = 5
BACKOFF = (2, 4, 8, 16)


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=check, capture_output=True, text=True)


def sync():
    """Fetch main and tags, then rebase local commits and uncommitted files onto origin/main."""
    fetched = git("fetch", "origin", "main", "--tags", check=False)
    if fetched.returncode != 0:
        sys.stderr.write(fetched.stderr)
        return fetched.returncode
    pulled = git("pull", "--rebase", "--autostash", "-X", "theirs", "origin", "main", check=False)
    if pulled.returncode != 0:
        git("rebase", "--abort", check=False)
        sys.stderr.write(pulled.stderr)
        return pulled.returncode
    return 0


def push_main(attempts=ATTEMPTS, sleeper=time.sleep):
    """Push HEAD to origin/main, rebasing and retrying when the remote moved."""
    last = None
    for i in range(attempts):
        pushed = git("push", "origin", "HEAD:main", check=False)
        if pushed.returncode == 0:
            if pushed.stdout:
                sys.stdout.write(pushed.stdout)
            return 0
        last = pushed
        sys.stderr.write(pushed.stderr)
        if i + 1 == attempts:
            break
        print(f"push rejected; fetch, rebase and retry ({i + 1}/{attempts})", file=sys.stderr)
        sync()
        sleeper(BACKOFF[min(i, len(BACKOFF) - 1)])
    if last and last.stdout:
        sys.stderr.write(last.stdout)
    return 1


def remote_tag_commit(name):
    listed = git("ls-remote", "--tags", "origin", f"refs/tags/{name}", f"refs/tags/{name}^{{}}", check=False)
    if listed.returncode != 0:
        return None
    peeled = None
    raw = None
    for line in listed.stdout.splitlines():
        sha, ref = line.split("\t")
        if ref == f"refs/tags/{name}^{{}}":
            peeled = sha
        elif ref == f"refs/tags/{name}":
            raw = sha
    return peeled or raw


def local_tag_commit(name):
    pointed = git("rev-parse", "-q", "--verify", name + "^{}", check=False)
    return pointed.stdout.strip() if pointed.returncode == 0 else None


def push_tags(attempts=ATTEMPTS, sleeper=time.sleep):
    """Push local version tags the remote does not have. Skip a tag the remote already holds."""
    local = git("tag", "--list", "v*")
    failed = 0
    for name in local.stdout.splitlines():
        remote = remote_tag_commit(name)
        local_sha = local_tag_commit(name)
        if remote:
            if local_sha and remote != local_sha:
                print(f"{name} already on origin at {remote[:7]}; skip", file=sys.stderr)
            continue
        pushed_ok = False
        for i in range(attempts):
            pushed = git("push", "origin", f"refs/tags/{name}", check=False)
            if pushed.returncode == 0:
                print(f"released {name}")
                pushed_ok = True
                break
            sys.stderr.write(pushed.stderr)
            remote = remote_tag_commit(name)
            if remote:
                print(f"{name} already on origin; skip", file=sys.stderr)
                pushed_ok = True
                break
            if i + 1 == attempts:
                break
            print(f"tag push rejected; retry ({i + 1}/{attempts})", file=sys.stderr)
            git("fetch", "origin", "main", "--tags", check=False)
            sleeper(BACKOFF[min(i, len(BACKOFF) - 1)])
        if not pushed_ok:
            failed = 1
    return failed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("sync", "push", "push-tags"))
    a = ap.parse_args()
    if a.cmd == "sync":
        return sync()
    if a.cmd == "push":
        return push_main()
    return push_tags()


if __name__ == "__main__":
    sys.exit(main())
