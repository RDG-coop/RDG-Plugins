#!/usr/bin/env python3
"""Build static QGIS plugin repository (plugins.xml, plugin zips, and index.html)."""

from __future__ import annotations

import argparse
import configparser
import fnmatch
import html
import io
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_EXCLUDES = {
    ".git",
    ".github",
    ".gitignore",
    ".gitattributes",
    ".DS_Store",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".vscode",
    ".idea",
    ".qgis-plugin-ci",
    ".flake8",
    ".pylintrc",
    ".pre-commit-config.yaml",
    "Makefile",
    "makefile",
    "pb_tool.cfg",
    "pylintrc",
    "plugin_upload.py",
    "pyproject.toml",
    "setup.cfg",
    "setup.py",
    "tox.ini",
    "README.md",
    "README.txt",
    "README.html",
    "scripts",
    "help",
    "docs",
    "doc",
    "build",
    "dist",
    "zip_build",
    "tests",
    "test",
}

DEFAULT_EXCLUDE_GLOBS = ("*.pyc", "*.pyo", "*.pyd", "*.zip")


def github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "plugins-sync-builder",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_bytes(url: str, accept: str | None = None) -> bytes:
    headers = github_headers()
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def fetch_json(url: str) -> Any:
    return json.loads(fetch_bytes(url).decode("utf-8"))


def get_repo_info(repo: str) -> dict[str, Any]:
    return fetch_json(f"https://api.github.com/repos/{repo}")


def get_latest_releases(repo: str, include_prereleases: bool = False) -> list[dict[str, Any]]:
    """Return latest stable release, plus a newer pre-release if include_prereleases is True."""
    if not include_prereleases:
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            return [fetch_json(url)]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return []
            raise

    releases = fetch_json(f"https://api.github.com/repos/{repo}/releases?per_page=20")
    published = [rel for rel in releases if not rel.get("draft", False)]
    selected: list[dict[str, Any]] = []
    newer_prerelease: dict[str, Any] | None = None

    for rel in published:
        if rel.get("prerelease", False):
            if newer_prerelease is None:
                newer_prerelease = rel
        else:
            selected.append(rel)
            break

    if newer_prerelease is not None:
        selected.append(newer_prerelease)
    return selected


def sanitize_package_name(raw_name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", raw_name).strip("_")
    if not cleaned:
        raise ValueError(f"Could not derive a valid Python package name from {raw_name!r}")
    if cleaned[0].isdigit():
        cleaned = f"plugin_{cleaned}"
    return cleaned


def find_metadata_dir(root: Path, configured_dir: str) -> Path:
    if configured_dir:
        candidate = root / configured_dir.strip("/")
        if (candidate / "metadata.txt").is_file():
            return candidate
        raise FileNotFoundError(
            f"metadata.txt not found in configured plugin_dir {configured_dir!r}"
        )

    if (root / "metadata.txt").is_file():
        return root

    matches = sorted(
        p.parent
        for p in root.glob("*/metadata.txt")
        if p.parent.name not in DEFAULT_EXCLUDES
    )
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(m.name for m in matches)
        raise ValueError(
            f"Multiple subdirectories contain metadata.txt ({names}); set 'plugin_dir' in repos.json"
        )
    raise FileNotFoundError("Could not find metadata.txt at repo root or 1 level deep")


def parse_metadata(metadata_path: Path) -> dict[str, str]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(metadata_path, encoding="utf-8")
    if "general" not in parser:
        raise ValueError(f"{metadata_path} is missing a [general] section")
    return {k.lower(): v.strip() for k, v in parser["general"].items()}


def should_exclude(rel_parts: tuple[str, ...], extra_excludes: set[str]) -> bool:
    for part in rel_parts:
        if part in DEFAULT_EXCLUDES or part in extra_excludes:
            return True
    name = rel_parts[-1]
    return any(fnmatch.fnmatch(name, pat) for pat in DEFAULT_EXCLUDE_GLOBS)


def package_plugin_dir(
    plugin_src: Path,
    package_name: str,
    dest_zip: Path,
    extra_excludes: set[str],
) -> None:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(plugin_src.rglob("*")):
            if item.is_dir():
                continue
            rel = item.relative_to(plugin_src)
            if should_exclude(rel.parts, extra_excludes):
                continue
            arcname = Path(package_name) / rel
            zf.write(item, arcname.as_posix())


def normalize_bool(value: Any, default: bool = False) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return "True"
        if lowered in {"false", "0", "no"}:
            return "False"
    return "True" if default else "False"


def normalize_repo_slug(raw_repo: str) -> str:
    """Accept 'owner/repo' or a full https://github.com/owner/repo(.git) URL."""
    repo = raw_repo.strip().rstrip("/")
    match = re.match(r"^https?://github\.com/([^/]+/[^/]+?)(?:\.git)?$", repo)
    if match:
        return match.group(1)
    if repo.endswith(".git"):
        repo = repo[:-4]
    if repo.count("/") != 1:
        raise ValueError(
            f"Invalid GitHub repo {raw_repo!r}; expected 'owner/repo' or a GitHub URL"
        )
    return repo


def merge_tags(*sources: Any) -> str:
    """Merge comma-separated tag strings or lists into a deduplicated comma-separated string."""
    seen: set[str] = set()
    merged: list[str] = []
    for src in sources:
        if not src:
            continue
        items = src.split(",") if isinstance(src, str) else src
        for raw in items:
            tag = str(raw).strip()
            key = tag.lower()
            if tag and key not in seen:
                seen.add(key)
                merged.append(tag)
    return ", ".join(merged)


def build_plugin_from_ref(
    entry: dict[str, Any],
    repo: str,
    ref: str,
    release: dict[str, Any] | None,
    base_url: str,
    qgis_dir: Path,
    work_dir: Path,
    default_tags: Any = (),
) -> dict[str, str]:
    repo_slug = repo.split("/")[-1]
    repo_web_url = f"https://github.com/{repo}"
    extract_dir = Path(tempfile.mkdtemp(dir=work_dir, prefix=f"{repo_slug}_"))

    # If a release has a single/matching .zip asset, extract it first so pre-built
    # plugins (e.g., with compiled resources/translations) keep their build artifacts.
    used_release_asset = False
    if release and entry.get("prefer_release_asset", True):
        zip_assets = [
            a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".zip")
        ]
        if zip_assets:
            asset = zip_assets[0]
            raw_zip = fetch_bytes(asset["url"], accept="application/octet-stream")
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
                zf.extractall(extract_dir)
            used_release_asset = True

    if not used_release_asset:
        zip_url = f"https://api.github.com/repos/{repo}/zipball/{ref}"
        raw_zip = fetch_bytes(zip_url)
        tmp_extract = extract_dir / "_raw"
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            zf.extractall(tmp_extract)
        top_dirs = [p for p in tmp_extract.iterdir() if p.is_dir()]
        if len(top_dirs) != 1:
            raise RuntimeError(f"{repo}: unexpected archive layout")
        source_root = top_dirs[0]
    else:
        source_root = extract_dir

    plugin_src = find_metadata_dir(source_root, entry.get("plugin_dir", ""))
    meta = parse_metadata(plugin_src / "metadata.txt")

    if entry.get("package_name"):
        package_name = sanitize_package_name(entry["package_name"])
    elif plugin_src != source_root:
        package_name = sanitize_package_name(plugin_src.name)
    else:
        package_name = sanitize_package_name(repo_slug)

    version = meta.get("version") or ref.lstrip("v")
    version_suffix = entry.get("version_suffix", "")
    if version_suffix and not version.endswith(version_suffix):
        version = f"{version}{version_suffix}"

    name = meta.get("name") or package_name
    name_suffix = entry.get("name_suffix", "")
    if name_suffix and not name.endswith(name_suffix):
        name = f"{name}{name_suffix}"

    description = meta.get("description") or f"{name} plugin"
    qgis_min = meta.get("qgisminimumversion") or "3.0"
    qgis_max = meta.get("qgismaximumversion", "")
    author = meta.get("author") or repo.split("/")[0]
    about = meta.get("about", "")
    homepage = meta.get("homepage") or repo_web_url
    repository = meta.get("repository") or repo_web_url
    tracker = meta.get("tracker") or f"{repo_web_url}/issues"
    tags = merge_tags(meta.get("tags", ""), default_tags, entry.get("tags"), entry.get("extra_tags"))
    category = meta.get("category", "")
    is_prerelease = bool(release and release.get("prerelease"))
    experimental = normalize_bool(
        True if is_prerelease else entry.get("experimental", meta.get("experimental")),
        default=False,
    )
    deprecated = normalize_bool(
        entry.get("deprecated", meta.get("deprecated")), default=False
    )
    default_channel = "both" if experimental == "True" else "main"
    channel = (entry.get("channel") or default_channel).strip().lower()
    if channel not in {"main", "experimental", "both"}:
        raise ValueError(f"Invalid channel {channel!r}; expected 'main', 'experimental', or 'both'")

    safe_version = re.sub(r"[^a-zA-Z0-9._-]", "_", version)
    # QGIS pyplugin_installer splits file_name at the first '.' to determine the target plugin directory.
    zip_filename = f"{package_name}.{safe_version}.zip"
    zip_dest = qgis_dir / "zips" / zip_filename
    extra_excludes = set(entry.get("exclude", []))
    package_plugin_dir(plugin_src, package_name, zip_dest, extra_excludes)

    icon_url = ""
    icon_rel = meta.get("icon", "").lstrip("/")
    if icon_rel:
        icon_src = plugin_src / icon_rel
        if icon_src.is_file():
            icon_dest = qgis_dir / "icons" / package_name / Path(icon_rel).name
            icon_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(icon_src, icon_dest)
            icon_url = f"{base_url}/qgis/icons/{package_name}/{icon_dest.name}"

    return {
        "name": name,
        "package_name": package_name,
        "version": version,
        "description": description,
        "about": about,
        "qgis_minimum_version": qgis_min,
        "qgis_maximum_version": qgis_max,
        "file_name": zip_filename,
        "download_url": f"{base_url}/qgis/zips/{zip_filename}",
        "author_name": author,
        "homepage": homepage,
        "repository": repository,
        "tracker": tracker,
        "tags": tags,
        "category": category,
        "experimental": experimental,
        "deprecated": deprecated,
        "icon": icon_url,
        "ref": ref,
        "channel": channel,
    }


def process_qgis_entry(
    entry: dict[str, Any],
    base_url: str,
    qgis_dir: Path,
    work_dir: Path,
    default_tags: Any = (),
) -> list[dict[str, str]]:
    repo = normalize_repo_slug(entry["repo"])
    prefer_release = entry.get("prefer_release", True)
    include_prereleases = entry.get("include_prereleases", False)
    fallback_to_default = entry.get("fallback_to_default_branch", True)
    explicit_ref = (entry.get("ref") or "").strip()

    if explicit_ref:
        return [
            build_plugin_from_ref(
                entry, repo, explicit_ref, None, base_url, qgis_dir, work_dir, default_tags
            )
        ]

    if prefer_release:
        releases = get_latest_releases(repo, include_prereleases=include_prereleases)
        if releases:
            return [
                build_plugin_from_ref(
                    entry, repo, rel["tag_name"], rel, base_url, qgis_dir, work_dir, default_tags
                )
                for rel in releases
            ]

    if not fallback_to_default:
        raise RuntimeError(f"{repo}: no release found and fallback_to_default_branch is false")
    default_branch = get_repo_info(repo)["default_branch"]
    return [
        build_plugin_from_ref(
            entry, repo, default_branch, None, base_url, qgis_dir, work_dir, default_tags
        )
    ]


def write_plugins_xml(plugins: list[dict[str, str]], output_path: Path) -> None:
    root = ET.Element("plugins")

    for plugin in plugins:
        attrs = {"name": plugin["name"], "version": plugin["version"]}
        node = ET.SubElement(root, "pyqgis_plugin", attrs)

        ordered_tags = [
            "description",
            "about",
            "version",
            "qgis_minimum_version",
            "qgis_maximum_version",
            "homepage",
            "file_name",
            "icon",
            "author_name",
            "download_url",
            "experimental",
            "deprecated",
            "tracker",
            "repository",
            "tags",
            "category",
        ]
        for tag in ordered_tags:
            val = plugin.get(tag, "")
            if val:
                child = ET.SubElement(node, tag)
                child.text = val

    ET.indent(root, space="  ")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    output_path.write_bytes(xml_bytes + b"\n")


def write_index_html(
    config: dict[str, Any],
    main_plugins: list[dict[str, str]],
    exp_plugins: list[dict[str, str]],
    base_url: str,
    output_path: Path,
) -> None:
    title = html.escape(config.get("title") or "Plugin Repository")
    description = html.escape(
        config.get("description") or "Custom QGIS plugin repository."
    )
    qgis_xml_url = html.escape(f"{base_url}/qgis/plugins.xml")
    qgis_exp_url = html.escape(f"{base_url}/qgis/plugins-experimental.xml")
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    all_plugins: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for p in main_plugins + exp_plugins:
        key = (p["package_name"], p["version"], p["channel"])
        if key not in seen_keys:
            seen_keys.add(key)
            all_plugins.append(p)

    cards_html = []
    for p in all_plugins:
        badges = [f"v{html.escape(p['version'])}", f"QGIS {html.escape(p['qgis_minimum_version'])}+"]
        if p["experimental"] == "True" or p["channel"] == "experimental":
            badges.append("Experimental")
        if p["deprecated"] == "True":
            badges.append("Deprecated")
        badge_markup = " ".join(f'<span class="badge">{b}</span>' for b in badges)
        icon_markup = (
            f'<img src="{html.escape(p["icon"])}" alt="" class="plugin-icon">'
            if p["icon"]
            else ""
        )
        cards_html.append(
            f"""
            <article class="card">
              <div class="card-header">
                {icon_markup}
                <div>
                  <h3>{html.escape(p['name'])}</h3>
                  <div class="meta">by {html.escape(p['author_name'])} · {badge_markup}</div>
                </div>
              </div>
              <p>{html.escape(p['description'])}</p>
              <div class="links">
                <a href="{html.escape(p['repository'])}">Source on GitHub</a>
                <a href="{html.escape(p['download_url'])}">Download ZIP</a>
              </div>
            </article>
            """
        )

    plugins_section = (
        "\n".join(cards_html)
        if cards_html
        else '<p class="empty">No plugins enabled yet. Add entries to <code>repos.json</code>.</p>'
    )

    exp_url_block = ""
    if exp_plugins:
        exp_url_block = f"""
    <p><strong>Experimental / Beta channel</strong> (optional—add this URL to test pre-releases without enabling experimental plugins globally in QGIS):</p>
    <div class="url-row">
      <code class="repo-url" id="qgis-exp-url">{qgis_exp_url}</code>
      <button class="copy-btn" type="button" onclick="navigator.clipboard.writeText(document.getElementById('qgis-exp-url').textContent)">Copy URL</button>
    </div>"""

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    :root {{ color-scheme: light dark; --bg: #f8fafc; --fg: #0f172a; --muted: #475569; --card: #ffffff; --border: #e2e8f0; --accent: #2563eb; }}
    @media (prefers-color-scheme: dark) {{
      :root {{ --bg: #0f172a; --fg: #f1f5f9; --muted: #94a3b8; --card: #1e293b; --border: #334155; --accent: #60a5fa; }}
    }}
    body {{ font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--fg); max-width: 860px; margin: 2.5rem auto; padding: 0 1.25rem; line-height: 1.55; }}
    h1 {{ margin-bottom: 0.25rem; }}
    .subtitle {{ color: var(--muted); margin-top: 0; }}
    .setup-box {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 1.1rem 1.25rem; margin: 1.5rem 0; }}
    .url-row {{ display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; margin: 0.6rem 0; }}
    code.repo-url {{ background: var(--bg); border: 1px solid var(--border); padding: 0.45rem 0.7rem; border-radius: 6px; font-size: 0.92rem; word-break: break-all; }}
    button.copy-btn {{ background: var(--accent); color: #fff; border: 0; padding: 0.48rem 0.85rem; border-radius: 6px; cursor: pointer; font-weight: 600; }}
    .grid {{ display: grid; gap: 1rem; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 1rem 1.2rem; }}
    .card-header {{ display: flex; gap: 0.75rem; align-items: center; }}
    .plugin-icon {{ width: 36px; height: 36px; object-fit: contain; border-radius: 6px; }}
    .card h3 {{ margin: 0; }}
    .meta {{ color: var(--muted); font-size: 0.9rem; margin-top: 0.15rem; }}
    .badge {{ display: inline-block; border: 1px solid var(--border); border-radius: 999px; padding: 0.05rem 0.5rem; font-size: 0.78rem; }}
    .links {{ display: flex; gap: 1rem; font-size: 0.92rem; }}
    .links a {{ color: var(--accent); text-decoration: none; font-weight: 500; }}
    .links a:hover {{ text-decoration: underline; }}
    footer {{ color: var(--muted); font-size: 0.85rem; margin-top: 2rem; }}
  </style>
</head>
<body>
  <h1>{title}</h1>
  <p class="subtitle">{description}</p>

  <section class="setup-box">
    <h2>How to add this repository in QGIS</h2>
    <div class="url-row">
      <code class="repo-url" id="qgis-url">{qgis_xml_url}</code>
      <button class="copy-btn" type="button" onclick="navigator.clipboard.writeText(document.getElementById('qgis-url').textContent)">Copy URL</button>
    </div>{exp_url_block}
    <ol>
      <li>Open QGIS and go to <strong>Plugins → Manage and Install Plugins…</strong></li>
      <li>Select the <strong>Settings</strong> tab, then click <strong>Add…</strong> under <em>Plugin Repositories</em>.</li>
      <li>Give it a name and paste the URL above, then click <strong>OK</strong>.</li>
      <li>Switch to the <strong>All</strong> (or <strong>Not installed</strong>) tab to install and update plugins.</li>
      <li>Searching for <strong>RDG</strong> should filter out most of the non RDG plugins.</li>
    </ol>
  </section>

  <h2>Available QGIS Plugins ({len(all_plugins)})</h2>
  <section class="grid">
    {plugins_section}
  </section>

  <footer>Last synced: {updated_at}</footer>
</body>
</html>
"""
    output_path.write_text(page, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build QGIS plugin repository.")
    parser.add_argument("--config", default="repos.json", help="Path to repos.json")
    parser.add_argument("--output-dir", default="site", help="Output directory for Pages")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("BASE_URL", "http://localhost:8000"),
        help="Public base URL where the output directory will be hosted",
    )
    args = parser.parse_args()

    config_path = Path(args.config)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    base_url = args.base_url.rstrip("/")

    out_dir = Path(args.output_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    qgis_dir = out_dir / "qgis"
    qgis_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    default_tags = config.get("default_tags", [])
    main_plugins: list[dict[str, str]] = []
    exp_plugins: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        work_dir = Path(tmp)
        for entry in config.get("qgis", []):
            if not entry.get("enabled", True):
                print(f"Skipping disabled entry: {entry.get('repo')}")
                continue
            print(f"Syncing QGIS plugin: {entry['repo']}")
            for plugin in process_qgis_entry(entry, base_url, qgis_dir, work_dir, default_tags):
                channel = plugin["channel"]
                if channel in {"main", "both"}:
                    main_plugins.append(plugin)
                if channel in {"experimental", "both"}:
                    # Set experimental=False inside the dedicated experimental feed so
                    # testers can opt into it without enabling experimental plugins globally.
                    exp_plugins.append({**plugin, "experimental": "False"})
                print(
                    f"  -> {plugin['name']} v{plugin['version']} "
                    f"({plugin['file_name']}, channel={channel}, experimental={plugin['experimental']})"
                )

    write_plugins_xml(main_plugins, qgis_dir / "plugins.xml")
    if exp_plugins:
        write_plugins_xml(exp_plugins, qgis_dir / "plugins-experimental.xml")
    write_index_html(config, main_plugins, exp_plugins, base_url, out_dir / "index.html")
    print(
        f"Built {len(main_plugins)} main and {len(exp_plugins)} experimental QGIS plugin entry/entries into {out_dir}/"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
