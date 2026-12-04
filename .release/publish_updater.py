#!/usr/bin/env python3
"""Publish only the reviewed Onion updater; --verify-only makes no HTTP writes."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "gammmana/weeablo"
BRANCH = "release/publish-updater-1.0.1"
TAG = "updater-v1.0.1"
TITLE = "Weeablo Updater 1.0.1"
SOURCE = "2225e4a1db934a6d1b8a86bf17e9b777ad1aff7b"
GAME_TAG = "v0.1.5"
GAME_RELEASE = 468760690
ASSET = "weeablo-updater-onion.zip"
ASSET_BYTES = 18418
ASSET_SHA = "68218409361b1df9cafb05c776c2a901d906c76130a06c346abebd415feb7140"
GAME_ASSETS = {
    "catalog-8de8ab75bfd6847d3a1ec733d4792e22de404e1554bc6250aff252fc78c7b518.json":
        (830797797, 1158, "8de8ab75bfd6847d3a1ec733d4792e22de404e1554bc6250aff252fc78c7b518"),
    "latest.json":
        (830797795, 315, "699098b6dedde71c0b63f426ccb623c29d81ff53a030e7ef1952c2c9505468bd"),
    "weeablo-0.1.4-to-0.1.5-4ec845371168.wpatch":
        (830797799, 70317, "4ec84537116846614dccbfdbc8d0350d713f40d151ba2ed7827b65b0958083ec"),
    "weeablo-updater-onion.zip":
        (830797791, 17274, "b04b50109bd84c85bcc9b1e83e096af3147c50accca39c96d2d6e3c707dde55c"),
}
NOTES = """Updates the Onion updater app. The Weeablo game release remains v0.1.5.

- Records update results before closing the progress display and stops a stuck progress process after a short grace period.
- Prevents terminal software flow control from freezing progress and restores terminal settings on exit.
- Adds timestamped stages and checksum results to the log, plus a BusyBox compatibility guard.

Exit the updater, then extract **weeablo-updater-onion.zip** to the root of the Miyoo SD card, merging the included folders. Open **Apps → Weeablo Updater** as usual.

This app release does not replace the latest game release or its update feed. The game, memory cards and published v0.1.5 assets are unchanged by this download.

Validation: 11 focused updater tests passed, including real-terminal freeze recovery and the BusyBox compatibility guard. Handheld UI validation remains pending.
"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def origin(url):
    parsed = urllib.parse.urlsplit(url)
    return parsed.scheme, parsed.hostname, parsed.port or 443


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(urllib.parse.urlsplit(newurl).scheme == "https", "Refusing an insecure redirect")
        require(req.get_method() == "GET", "Refusing a redirect for an HTTP write")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and origin(req.full_url) != origin(newurl):
            for header_set in (redirected.headers, redirected.unredirected_hdrs):
                for name in list(header_set):
                    if name.lower() == "authorization":
                        del header_set[name]
        return redirected


class GitHub:
    def __init__(self, token, readonly):
        self.token = token
        self.readonly = readonly
        self.opener = urllib.request.build_opener(SafeRedirect())

    def request(self, url, *, method="GET", data=None, content_type=None,
                accept="application/vnd.github+json", limit=1024 * 1024):
        require(urllib.parse.urlsplit(url).scheme == "https", "HTTPS is required")
        if method != "GET":
            require(not self.readonly, "Read-only mode refused an HTTP write")
            require(bool(self.token), "Publication requires the job's GitHub token")
            require(url.startswith(f"https://api.github.com/repos/{REPO}/releases")
                    or url.startswith(f"https://uploads.github.com/repos/{REPO}/releases/"),
                    "Refusing an HTTP write outside this repository's releases")
        headers = {"Accept": accept, "User-Agent": "Weeablo-updater-publisher",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if self.token and urllib.parse.urlsplit(url).hostname in ("api.github.com", "uploads.github.com"):
            headers["Authorization"] = "Bearer " + self.token
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with self.opener.open(req, timeout=30) as response:
            result = response.read(limit + 1)
        require(len(result) <= limit, "Response exceeds the expected size limit")
        return result

    def api(self, path, *, method="GET", payload=None, missing=False):
        data = None if payload is None else json.dumps(payload).encode()
        try:
            raw = self.request(f"https://api.github.com/repos/{REPO}/{path}",
                               method=method, data=data,
                               content_type="application/json" if data is not None else None)
        except urllib.error.HTTPError as error:
            if missing and error.code == 404 and method == "GET":
                return None
            raise
        return json.loads(raw)

    def asset(self, item, expected_size, expected_sha):
        require(type(item.get("id")) is int and item["id"] > 0, "Invalid asset ID")
        require(item.get("state") == "uploaded" and item.get("size") == expected_size,
                "Existing asset state or size differs")
        require(item.get("digest") == "sha256:" + expected_sha, "Existing asset digest differs")
        content = self.request(
            f"https://api.github.com/repos/{REPO}/releases/assets/{item['id']}",
            accept="application/octet-stream", limit=expected_size)
        require(len(content) == expected_size and sha(content) == expected_sha,
                "Downloaded asset differs from the reviewed bytes")


def resolve_tag(api, tag, *, missing=False):
    ref = api.api("git/ref/tags/" + tag, missing=missing)
    if ref is None:
        return None
    obj = ref["object"]
    for _ in range(4):
        if obj["type"] == "commit":
            return obj["sha"]
        require(obj["type"] == "tag" and re.fullmatch(r"[0-9a-f]{40}", obj["sha"]),
                "Unexpected tag object")
        obj = api.api("git/tags/" + obj["sha"])["object"]
    raise RuntimeError("Tag nesting exceeds the supported bound")


def check_game(api, *, download=False):
    require(api.api("git/ref/heads/main")["object"]["sha"] == SOURCE,
            "Public main changed; review before publishing")
    require(resolve_tag(api, GAME_TAG) == SOURCE, "The preserved game tag changed")
    latest = api.api("releases/latest")
    require(latest.get("id") == GAME_RELEASE and latest.get("tag_name") == GAME_TAG,
            "Latest game release changed; publication stopped")
    game = api.api(f"releases/{GAME_RELEASE}")
    require(game.get("tag_name") == GAME_TAG and not game.get("draft")
            and not game.get("prerelease"), "The preserved game release changed")
    items = game.get("assets", [])
    require(len(items) == len(GAME_ASSETS)
            and {item["name"] for item in items} == set(GAME_ASSETS),
            "Published game asset names changed")
    for item in items:
        identifier, size, digest = GAME_ASSETS[item["name"]]
        require(item.get("id") == identifier and item.get("size") == size
                and item.get("state") == "uploaded"
                and item.get("digest") == "sha256:" + digest,
                "A published game asset changed")
        if download:
            api.asset(item, size, digest)


def check_package(data):
    require(len(data) == ASSET_BYTES and sha(data) == ASSET_SHA,
            "Updater ZIP differs from the reviewed 1.0.1 payload")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.testzip() is None, "Updater ZIP failed its CRC check")
        manifest = json.loads(archive.read("MANIFEST-Weeablo-Updater.json"))
        require(manifest["version"] == "1.0.1", "Wrong updater manifest version")
        expected = {"MANIFEST-Weeablo-Updater.json"}
        for item in manifest["files"]:
            require(item["path"] not in expected, "Duplicate packaged path")
            expected.add(item["path"])
            content = archive.read(item["path"])
            require(len(content) == item["bytes"] and sha(content) == item["sha256"],
                    "Packaged file differs from the app manifest")
        require(len(archive.namelist()) == len(expected)
                and set(archive.namelist()) == expected, "Unexpected packaged files")
        require(archive.read("App/WeeabloUpdater/custom-version.txt") == b"1.0.1\n",
                "Wrong Onion updater version")


def check_updater_release(api, release, *, allow_missing_tag):
    require(type(release.get("id")) is int and release["id"] != GAME_RELEASE,
            "Unexpected updater release ID")
    require(release.get("tag_name") == TAG and release.get("name") == TITLE
            and not release.get("prerelease"), "Unexpected updater release metadata")
    require(release.get("target_commitish") == SOURCE,
            "Updater release targets an unreviewed commit")
    tag_commit = resolve_tag(api, TAG, missing=True)
    require(tag_commit == SOURCE or (allow_missing_tag and tag_commit is None),
            "Updater tag points to a different commit")
    assets = release.get("assets", [])
    require(len(assets) <= 1 and all(item["name"] == ASSET for item in assets),
            "Unexpected updater release assets")
    return assets


def publish(api, data):
    existing_tag = resolve_tag(api, TAG, missing=True)
    require(existing_tag in (None, SOURCE), "Existing updater tag differs; refusing to retarget")
    release = api.api("releases/tags/" + TAG, missing=True)
    if release is None:
        release = api.api("releases", method="POST", payload={
            "tag_name": TAG, "target_commitish": SOURCE, "name": TITLE,
            "body": NOTES, "draft": True, "prerelease": False, "make_latest": "false",
        })
    assets = check_updater_release(api, release, allow_missing_tag=release["draft"])
    if assets:
        api.asset(assets[0], ASSET_BYTES, ASSET_SHA)
    else:
        require(release["draft"], "Published updater release is missing its expected asset")
        upload_url = release["upload_url"].split("{", 1)[0]
        require(upload_url == f"https://uploads.github.com/repos/{REPO}/releases/{release['id']}/assets",
                "Unexpected asset upload URL")
        uploaded = json.loads(api.request(
            upload_url + "?name=" + urllib.parse.quote(ASSET, safe=""),
            method="POST", data=data, content_type="application/zip"))
        api.asset(uploaded, ASSET_BYTES, ASSET_SHA)
    # Verify the complete draft remotely before making it public. A rerun also
    # verifies already-published releases, without changing or replacing them.
    release = api.api(f"releases/{release['id']}")
    assets = check_updater_release(api, release, allow_missing_tag=release["draft"])
    require(len(assets) == 1, "Updater release has no verified asset")
    api.asset(assets[0], ASSET_BYTES, ASSET_SHA)
    check_game(api)
    if release["draft"]:
        api.api(f"releases/{release['id']}", method="PATCH",
                payload={"draft": False, "make_latest": "false"})
    result = api.api(f"releases/{release['id']}")
    require(not result["draft"], "Updater release remains a draft")
    assets = check_updater_release(api, result, allow_missing_tag=False)
    require(len(assets) == 1, "Published updater asset is missing")
    api.asset(assets[0], ASSET_BYTES, ASSET_SHA)
    check_game(api)
    print(f"Published and verified {TAG}: {ASSET_BYTES} bytes, SHA-256 {ASSET_SHA}")
    print(f"Game latest remains {GAME_TAG}; its tag, main and four assets are unchanged.")
    print(result["html_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true",
                        help="Check local payload and live public state; HTTP writes are disabled")
    parser.add_argument("--source-asset", type=Path,
                        help="Read a local ZIP; allowed only with --verify-only")
    args = parser.parse_args()
    require(args.verify_only or args.source_asset is None,
            "--source-asset is restricted to read-only verification")
    token = os.environ.get("GH_TOKEN", "")
    api = GitHub(token, readonly=args.verify_only)
    if args.source_asset:
        require(args.source_asset.stat().st_size == ASSET_BYTES, "Wrong local ZIP size")
        data = args.source_asset.read_bytes()
    else:
        commit = os.environ.get("GITHUB_SHA", "")
        require(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "Missing immutable workflow SHA")
        data = api.request(
            f"https://raw.githubusercontent.com/{REPO}/{commit}/.release/updater-1.0.1/{ASSET}",
            limit=ASSET_BYTES)
    check_package(data)
    check_game(api, download=True)
    existing_tag = resolve_tag(api, TAG, missing=True)
    require(existing_tag in (None, SOURCE), "Existing updater tag differs from the reviewed source")
    if args.verify_only:
        print(f"Read-only verification passed: {ASSET_BYTES} bytes, SHA-256 {ASSET_SHA}")
        print(f"Preserved {GAME_TAG}, source commit and all four downloaded game assets verified.")
        return
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_REF") == "refs/heads/" + BRANCH
            and os.environ.get("GITHUB_EVENT_NAME") in ("create", "push"),
            "Publication is restricted to the reviewed repository and branch workflow")
    require(bool(token), "Missing repository job token")
    publish(api, data)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        # Never print request headers, tokens, response bodies or signed URLs.
        print(f"GitHub HTTP {error.code}; no existing asset was overwritten.", file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        print(f"Publication stopped: {error}", file=sys.stderr)
        sys.exit(1)
