#!/usr/bin/env python3
"""Which ophub kernel to build, and under which tag.

  build/upstream.py [kernel_version]      (default: newest $KERNEL_LINE.x)

Prints KERNEL_VERSION, KERNEL_SHA256, TAG and NEW=true|false as KEY=VALUE lines.

ophub rebuilds kernels in place: same version, same file name, new content. A
kernel is therefore told apart by the SHA-256 GitHub publishes for the asset,
not by its version. Each release here names the digest it was built from in its
notes, so "is there something new" needs no other state.
"""
import json
import os
import re
import sys
import urllib.request

UPSTREAM = "ophub/kernel/releases/tags/kernel_rk35xx"
OWN = os.environ.get("GITHUB_REPOSITORY", "neomikanagi/panther-x2-npu-vpu")


def key(version):
    return [int(n) for n in version.split(".")]


def pick(assets, releases, line, want=""):
    """assets/releases: GitHub API objects. Returns (version, sha256, tag, new)."""
    found = {}
    for a in assets:
        m = re.fullmatch(r"(\d+\.\d+\.\d+)\.tar\.gz", a["name"])
        if m and m[1].startswith(line + "."):
            found[m[1]] = a
    if not found:
        raise SystemExit(f"upstream: ophub has no {line}.x kernel")
    version = want or max(found, key=key)
    if version not in found:
        raise SystemExit(f"upstream: ophub has no {version}")
    if not want:
        # An asset is missing for a moment while ophub replaces it; never take
        # an older kernel for an update.
        ours = [m[1] for r in releases if (m := re.match(r"k(\d+\.\d+\.\d+)", r["tag_name"]))]
        if ours and key(version) < key(max(ours, key=key)):
            raise SystemExit(f"upstream: newest is {version}, older than the released {max(ours, key=key)}")
    asset = found[version]
    m = re.fullmatch(r"sha256:([0-9a-f]{64})", asset.get("digest") or "")
    if not m:
        raise SystemExit(f"upstream: no SHA-256 published for {version}")
    sha = m[1]
    built = [r["tag_name"] for r in releases if sha in (r.get("body") or "")]
    if built:
        return version, sha, min(built, key=len), False
    # First build of a version: k6.1.174. ophub rebuilt it: k6.1.174-20261217.
    day, clock = asset["updated_at"].replace("-", "").replace(":", "").rstrip("Z").split("T")
    tags = {r["tag_name"] for r in releases}
    for tag in (f"k{version}", f"k{version}-{day}", f"k{version}-{day}-{clock}"):
        if tag not in tags:
            return version, sha, tag, True
    raise SystemExit(f"upstream: no free tag for {version}")


def api(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{path}",
                                 headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GH_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


if __name__ == "__main__":
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "versions.env")) as f:
        line = re.search(r"^KERNEL_LINE=(\S+)", f.read(), re.M)[1]
    version, sha, tag, new = pick(api(UPSTREAM)["assets"], api(f"{OWN}/releases?per_page=100"),
                                  line, sys.argv[1] if len(sys.argv) > 1 else "")
    print(f"KERNEL_VERSION={version}\nKERNEL_SHA256={sha}\nTAG={tag}\nNEW={str(new).lower()}")
