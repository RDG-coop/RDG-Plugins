# AI Assistant Guide (`RDG-Plugins`)

This repository is a static GitHub Pages aggregator for **RDG** QGIS plugins and Blender (4.2+) extensions. GitHub Actions builds everything from `repos.json` using pure Python (zero external dependencies) and deploys `site/` to GitHub Pages.

## Key Files
- `repos.json` — Declarative catalog of upstream GitHub plugin/extension repositories (`"qgis"` and `"blender"` arrays) plus top-level `"title"`, `"description"`, and `"default_tags"`.
- `scripts/build_repo.py` — Pure Python 3.9+ builder (no `pip install` required). Fetches upstream releases/branches via GitHub's API, packages clean `.zip` archives, and outputs:
  - `site/qgis/plugins.xml` & `site/qgis/zips/*.zip`
  - `site/qgis/plugins-experimental.xml` (auto-generated when any experimental/pre-release entry exists)
  - `site/blender/index.json` & `site/blender/zips/*.zip`
  - `site/index.html` (landing page for colleagues and students)
- `.github/workflows/deploy.yml` — Runs `build_repo.py` on pushes to `main`, daily at `06:00 UTC`, `workflow_dispatch`, and `repository_dispatch` (`sync-plugins`), then deploys `site/` via GitHub Pages.
- `README.md` — Human-facing setup, adding, releasing, and troubleshooting guide.

## Rules for Adding a QGIS Plugin to `repos.json`
1. **Upstream requirements:** The target repo must contain a valid `metadata.txt` (`[general]` section with `name`, `version`, `qgisMinimumVersion`, `description`, etc.) and `__init__.py`.
2. **`package_name` & `plugin_dir`:**
   - `package_name` must be a valid, **case-sensitive** Python identifier (no hyphens; e.g. `"my_plugin"`, matching the folder name inside the repo if imports use that name).
   - Leave `"plugin_dir": ""` if `metadata.txt` sits at the repo root or 1 subfolder deep. Set `"plugin_dir": "path/to/plugin"` explicitly for nested folders (e.g. `"qgis/ridge_qgis"`) or monorepos.
3. **Multi-tool / release-asset repos:** If a repo (such as a combined Blender + QGIS repo) attaches non-QGIS `.zip` assets to its GitHub Releases, set `"prefer_release_asset": false` on the QGIS entry so `build_repo.py` builds from the source tarball instead of inspecting the wrong `.zip` asset. If the plugin has its own build step, so its source folder is incomplete (e.g. `RDG-coop/ridge` and `RDG-coop/ridge-points`), set `"release_asset": "ridge_qgis-*.zip"` instead, with `plugin_dir` as the folder inside that zip and `"fallback_to_default_branch": false`. This works for Blender entries too.
4. **Releases & pre-releases:** Use **one** entry per plugin with `"prefer_release": true` and `"include_prereleases": true`. `build_repo.py` will publish the latest stable release to `qgis/plugins.xml` and any newer GitHub Pre-release as experimental (in both `plugins.xml` and `plugins-experimental.xml`).
5. **QGIS installer filename rule (do not change):** QGIS `pyplugin_installer` splits `<file_name>` at the first `.` to derive the target directory in `python/plugins/`. `build_repo.py` intentionally names zips `{package_name}.{safe_version}.zip` (a dot before the version, never a hyphen).
6. **Search tag:** Top-level `"default_tags": ["rdg"]` in `repos.json` is automatically merged into `<tags>` in `plugins.xml` **and** injected into `metadata.txt` inside the packaged `.zip` so users can filter by `rdg` in QGIS Plugin Manager both before and after installation.

## Rules for Adding a Blender (4.2+) Extension to `repos.json`
1. **Upstream requirements:** Blender's Remote Repository feature (`index.json` v1) requires `blender_manifest.toml` (not legacy `bl_info` alone) with `schema_version`, `id`, `version`, `name`, `tagline`, `maintainer`, `type`, `blender_version_min`, and `license`.
2. **ZIP root rule (do not change):** Unlike QGIS, Blender extensions require `blender_manifest.toml` and `__init__.py` directly at the **root of the `.zip`** (`package_plugin_dir(..., package_name="", ...)`).
3. **`index.json` format:** `build_repo.py` writes `{"version": "v1", "blocklist": [], "data": [...]}` with `archive_url` (`./zips/...`), `archive_size` (exact byte count), and `archive_hash` (`sha256:...`).

## Private Upstream Repositories
- `${{ secrets.GITHUB_TOKEN }}` in `.github/workflows/deploy.yml` only reads **public** repositories.
- To include a private upstream repo, `RDG-coop/RDG-Plugins` needs a `PLUGINS_READ_TOKEN` repository secret with read access to that repo (note: built `.zip` files published to public GitHub Pages will still be publicly downloadable).

## Extending `build_repo.py` for Other Software
- Keep `scripts/build_repo.py` dependency-free (Python 3.9+ stdlib only, no external `pip` packages; note `parse_toml` includes a Python 3.9 fallback for `tomllib`).
- Place new software outputs in their own `site/<software>/` subfolder so existing `/qgis/` and `/blender/` URLs never break.
- Never commit the generated `site/` folder (it is in `.gitignore`).

## Local Verification
Run from inside `RDG-Plugins/`:
```bash
python3 scripts/build_repo.py --base-url http://localhost:8000
python3 -m http.server 8000 --directory site
```
When checking live changes after a GitHub Actions deploy, remember GitHub Pages caches files for up to ~10 minutes (append `?nocache=1` when verifying `plugins.xml` or `index.json` in a browser or `curl`).
