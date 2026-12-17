"""Generate the FnDepot V2 source index from published GitHub Releases."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

from scripts.fpk import APPS, ROOT, Category, package_filename, release_version, versions


# Moo reads labels first and preserves canonical keys before keyword classification.
MOO_CATEGORY_KEYS = {
    Category.MEDIA: "media",
    Category.SYSTEM_TOOLS: "devtools",
    Category.DEVELOPMENT: "devtools",
    Category.AI: "ai",
    Category.LIFESTYLE: "lifestyle",
    Category.SMART_HOME: "lifestyle",
    Category.EDUCATION: "lifestyle",
    Category.GAMES: "game",
    Category.DRIVERS: "driver",
}


def version_key(version):
    core, _, rev = version.partition("-")
    return tuple(int(part) for part in core.split(".")), int(rev) if rev else 0


def release_packages(app, upstream_version, revision, release, repo_url):
    assets = {asset["name"]: asset for asset in release["assets"] if asset["state"] == "uploaded"}
    packages = {}
    for arch in app.assets:
        name = package_filename(app, upstream_version, arch, revision)
        asset = assets.get(name, {})
        digest = asset.get("digest") or ""
        size = asset.get("size")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest) or not isinstance(size, int) or size <= 0:
            return {}
        packages[arch] = {
            "download_url": f"{repo_url}/releases/download/{release['tag_name']}/{quote(name, safe='')}",
            "sha256": digest.removeprefix("sha256:"),
            "size": size,
        }
    return packages


def generate_index(repository, releases):
    owner = repository.split("/", 1)[0]
    repo_url = f"https://github.com/{repository}"
    app_releases = {slug: {} for slug in APPS}

    for release in sorted(releases, key=lambda item: (item.get("published_at") or "", item["tag_name"])):
        if release["draft"] or release["prerelease"] or not release.get("published_at"):
            continue
        slug, _, raw = release["tag_name"].rpartition("-v")
        if slug not in APPS:
            continue
        upstream_tag, sep, rev_str = raw.partition("-")
        if sep and not re.fullmatch(r"[1-9][0-9]*", rev_str):
            continue
        revision = int(rev_str) if sep else 0
        try:
            upstream_version, version = versions(slug, upstream_tag, revision)
        except ValueError:
            continue
        full_version = release_version(upstream_version, revision)
        if release["tag_name"] != f"{slug}-v{full_version}" or version in app_releases[slug]:
            continue
        packages = release_packages(APPS[slug], upstream_version, revision, release, repo_url)
        if packages:
            app_releases[slug][version] = {
                "updated_at": release["published_at"],
                "changelog": f"Upstream v{full_version}",
                "packages": packages,
            }

    apps = {}
    for slug, app in APPS.items():
        app_versions = app_releases[slug]
        if not app_versions:
            continue
        ordered = sorted(app_versions, key=version_key, reverse=True)
        entry = {
            "display_name": app.display_name,
            "desc": app.description,
            "platform": list(app.assets),
            "categories": app.categories,
            "labels": [MOO_CATEGORY_KEYS[category] for category in app.categories],
            "icon_url": f"apps/{slug}/icon-256.png",
            "maintainer": app.maintainer,
            "maintainer_url": f"https://github.com/{app.repo}",
            "distributor": owner,
            "distributor_url": repo_url,
            "run_as": "package",
            "install_type": "",
            "is_docker": False,
            "service_port": "" if app.port is None else str(app.port),
            "releases": {version: app_versions[version] for version in ordered[:100]},
        }
        if (ROOT / "apps" / slug / "README.md").is_file():
            entry["readme_url"] = f"apps/{slug}/README.md"
        apps[app.package_id] = entry

    return {
        "schema_version": "2",
        "source_info": {"name": "Jadeiin", "author": "Jadeiin", "homepage": repo_url},
        "apps": apps,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", metavar="OWNER/REPO")
    parser.add_argument("releases", type=Path, help="JSON array from the GitHub Releases REST API")
    parser.add_argument("--out", type=Path, default=Path("fnpack.json"))
    args = parser.parse_args()
    try:
        with args.releases.open(encoding="utf-8") as source:
            releases = json.load(source)
        index = generate_index(args.repository, releases)
        args.out.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
