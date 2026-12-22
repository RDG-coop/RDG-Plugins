# RDG Plugins

Central plugin repository for **RDG** QGIS plugins and Blender (4.2+) extensions, hosted on GitHub Pages:

- **Setup page:** `https://rdg-coop.github.io/RDG-Plugins/`
- **QGIS repository URL:** `https://rdg-coop.github.io/RDG-Plugins/qgis/plugins.xml`
- **QGIS experimental URL (optional):** `https://rdg-coop.github.io/RDG-Plugins/qgis/plugins-experimental.xml`
- **Blender (4.2+) repository URL:** `https://rdg-coop.github.io/RDG-Plugins/blender/index.json`

*(Note for AI assistants working in this repo: see [AGENTS.md](AGENTS.md).)*

---

## For Users (Colleagues & Students)

### Installing QGIS Plugins
1. Open QGIS and go to **Plugins → Manage and Install Plugins…**
2. Open the **Settings** tab, click **Add…** under *Plugin Repositories*, give it a name (e.g. `RDG Plugins`), and paste:
   `https://rdg-coop.github.io/RDG-Plugins/qgis/plugins.xml`
3. Click **OK**.
4. Switch to the **All** (or **Not installed**) tab.
5. Search **`RDG`** in the search bar to filter down to plugins from this repository, then click **Install Plugin**.

**Testing pre-releases (optional):** Either check *"Show also experimental plugins"* in QGIS **Settings**, **or** add the separate `plugins-experimental.xml` URL above so you can test RDG beta releases without enabling experimental plugins globally.

### Installing Blender Extensions (Blender 4.2+)
1. Open Blender 4.2+ and go to **Edit → Preferences → Get Extensions**.
2. Click the **Repositories** dropdown (top-right) and choose **+ → Add Remote Repository**.
3. Paste `https://rdg-coop.github.io/RDG-Plugins/blender/index.json` (optionally check *Check for Updates on Startup*) and click **Create**.
4. Install and update extensions directly from the **Get Extensions** list.

---

## For Maintainers: Adding a Plugin or Extension

You do **not** need to build `.zip` files manually or add GitHub Actions to each plugin repo—just add an entry to [`repos.json`](repos.json) and push to `main`.

### 1. Add a QGIS Plugin
Make sure the plugin repo has a valid `metadata.txt` and `__init__.py`, then add an object under `"qgis"` in [`repos.json`](repos.json):

```json
{
  "enabled": true,
  "repo": "owner/my-qgis-plugin",
  "package_name": "my_qgis_plugin",
  "plugin_dir": "",
  "prefer_release": true,
  "include_prereleases": true,
  "fallback_to_default_branch": true,
  "experimental": false
}
```

* **`package_name`**: Must be a valid, lowercase/underscore Python folder name matching the plugin folder (no hyphens).
* **`plugin_dir`**: Leave `""` if `metadata.txt` is at the repo root or 1 folder deep. Set it explicitly for deeper paths (e.g. `"qgis/ridge_qgis"`) or monorepos.
* **Repos with multiple tools** (e.g. Blender + QGIS in one repo): Add `"prefer_release_asset": false` if GitHub Releases attach non-QGIS `.zip` assets so the builder always packages from `plugin_dir`.
* **Plugins with a build step** (e.g. Ridge, whose release zips contain files that are not in the source folder): Set `"release_asset"` to the name of the release `.zip` to use (e.g. `"ridge_qgis-*.zip"`), `"plugin_dir"` to the folder inside that zip, and `"fallback_to_default_branch": false`.

### 2. Add a Blender 4.2+ Extension
Make sure the extension repo has a `blender_manifest.toml` at its root (or 1 folder deep), then add an object under `"blender"` in [`repos.json`](repos.json):

```json
{
  "enabled": true,
  "repo": "owner/my-blender-extension",
  "plugin_dir": "",
  "prefer_release": true,
  "include_prereleases": true,
  "fallback_to_default_branch": true
}
```

### 3. Push & Publish
1. Commit and push [`repos.json`](repos.json) to `main` (e.g. via GitHub Desktop).
2. The **Sync and Deploy Plugin Repository** GitHub Action runs automatically on push (and daily at `06:00 UTC`), or you can trigger it anytime from GitHub's **Actions** tab (**Run workflow**).

---

## For Maintainers: Releasing a Plugin Update
1. Bump `version=` in the upstream plugin's `metadata.txt` (QGIS) or `blender_manifest.toml` (Blender) and push.
2. On that plugin's GitHub repo, go to **Releases → Draft a new release**, create a matching tag (e.g. `v1.1.0`), and click **Publish release** *(check **Set as a pre-release** if you want it published as an experimental/beta version alongside your latest stable release)*.
3. Wait for the daily sync or click **Actions → Sync and Deploy Plugin Repository → Run workflow** in `RDG-Plugins`.

---

## All `repos.json` Options

| Field | Default | Description |
| :--- | :--- | :--- |
| `repo` | *(required)* | GitHub `owner/name` or full `https://github.com/owner/name` URL. |
| `enabled` | `true` | Set to `false` to skip an entry without deleting it. |
| `ref` | auto | Pin a specific branch or tag (e.g. `"main"`, `"dev"`, `"v1.2.0"`). |
| `prefer_release` | `true` | Use the latest GitHub Release tag when `ref` is omitted. |
| `include_prereleases` | `false` | When `prefer_release` is `true`, also publish any GitHub Pre-release newer than the latest stable release as experimental. |
| `fallback_to_default_branch` | `true` | Build from the repo's default branch (`main`/`master`) if no releases exist yet. |
| `prefer_release_asset` | `true` | Use a release's attached `.zip` asset if present (set `false` for multi-tool repos). |
| `release_asset` | first `.zip` | Name or pattern of the release `.zip` to use when a release has several (e.g. `"ridge_qgis-*.zip"`). The build stops unless exactly one matches. |
| `plugin_dir` | auto | Subdirectory containing `metadata.txt` / `blender_manifest.toml` (auto-detected at root or 1 level deep). |
| `package_name` | auto | *(QGIS)* Folder name inside the `.zip` (must match the Python package name, no hyphens). |
| `experimental` | from release / `metadata.txt` | *(QGIS)* Override `<experimental>` flag in `plugins.xml`. |
| `channel` | `"both"` if experimental, else `"main"` | *(QGIS)* `"main"` (`plugins.xml` only), `"experimental"` (`plugins-experimental.xml` only), or `"both"`. |
| `version_suffix` / `name_suffix` | `""` | Optional suffixes appended to version or display name. |
| `deprecated` | from `metadata.txt` | *(QGIS)* Override `<deprecated>` flag in `plugins.xml`. |
| `tags` | `[]` | Extra tags merged with upstream manifest and top-level `default_tags` (`["rdg"]`). |
| `exclude` | `[]` | Extra folder/file names to omit from the generated `.zip`. |

---

## Testing Locally & Troubleshooting

* **Build & preview locally** (requires Python 3.9+, no extra packages):
  ```bash
  python3 scripts/build_repo.py --base-url http://localhost:8000
  python3 -m http.server 8000 --directory site
  ```
  Then test `http://localhost:8000/qgis/plugins.xml` in QGIS or `http://localhost:8000/blender/index.json` in Blender.
* **Private upstream repo fails with `404`:** GitHub's default `GITHUB_TOKEN` only reads public repos. Add a `PLUGINS_READ_TOKEN` secret in `RDG-coop/RDG-Plugins` (**Settings → Secrets and variables → Actions**) with read access to that repo (note that generated `.zip`s on public GitHub Pages are still publicly downloadable).
* **Changes don't appear immediately after a green Action:** GitHub Pages CDN caches static files for up to ~10 minutes. Check `curl -s "https://rdg-coop.github.io/RDG-Plugins/qgis/plugins.xml?nocache=1"`, then click **Reload all repositories** in QGIS.
