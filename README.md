# Plugins Sync

Central GitHub Pages repository that packages your QGIS plugins from GitHub and publishes:

- `https://<user-or-org>.github.io/<repo>/qgis/plugins.xml` — QGIS custom plugin repository URL
- `https://<user-or-org>.github.io/<repo>/qgis/zips/...` — Clean QGIS-compatible `.zip` packages
- `https://<user-or-org>.github.io/<repo>/` — Landing page with copy-paste setup instructions for colleagues and students

## 1. Add your QGIS plugin repositories

Edit [`repos.json`](repos.json) and add entries under `"qgis"` (set `"enabled": true` or remove `"enabled"`):

```json
{
  "title": "My Lab QGIS Plugins",
  "description": "Custom QGIS plugins for colleagues and students.",
  "qgis": [
    {
      "repo": "your-username/first-qgis-plugin"
    },
    {
      "repo": "your-username/second-qgis-plugin",
      "package_name": "second_plugin",
      "plugin_dir": "second_plugin",
      "prefer_release": true,
      "fallback_to_default_branch": true
    }
  ]
}
```

### Entry options in `repos.json`
| Field | Default | Description |
| :--- | :--- | :--- |
| `repo` | *(required)* | GitHub `owner/name` of the plugin repository. |
| `enabled` | `true` | Set to `false` to temporarily skip an entry. |
| `ref` | auto | Specific git branch or tag (e.g. `"main"` or `"v1.2.0"`). If omitted, uses the latest GitHub Release (or falls back to the default branch). |
| `prefer_release` | `true` | Use the latest GitHub Release tag when `ref` is omitted. |
| `fallback_to_default_branch` | `true` | If a repo has no GitHub Releases yet, build from its default branch (`main`/`master`). |
| `prefer_release_asset` | `true` | If the latest GitHub Release already has a `.zip` asset, use its contents (keeping any pre-built artifacts). |
| `plugin_dir` | auto | Subdirectory containing `metadata.txt` (auto-detected at repo root or 1 level deep if omitted). |
| `package_name` | auto | Folder name inside the `.zip` (must be a valid Python identifier without hyphens). Defaults to `plugin_dir` name or sanitized repo name. |
| `experimental` | from `metadata.txt` | Override `<experimental>` flag in `plugins.xml`. |
| `deprecated` | from `metadata.txt` | Override `<deprecated>` flag in `plugins.xml`. |
| `exclude` | `[]` | Extra folder/file names to omit from the generated `.zip`. |

## 2. Publish to GitHub

1. Push this folder to a **public** GitHub repository (e.g. `Plugins-Sync` or `<org>.github.io`).
2. On GitHub, go to **Settings → Pages**.
3. Under **Build and deployment**, set **Source** to **GitHub Actions**.
4. Push a commit (or go to **Actions → Sync and Deploy Plugin Repository → Run workflow**).

Once the workflow completes, your repository URL for QGIS is:
`https://<your-github-username>.github.io/<repo-name>/qgis/plugins.xml`

*(If you ever want your DreamHost domain instead of `github.io`, add a custom domain in GitHub **Settings → Pages** and point a `CNAME` DNS record on DreamHost—`plugins.xml` URLs update automatically via `configure-pages`.)*

## 3. Test locally

Requires only Python 3.9+ (no external packages):

```bash
python3 scripts/build_repo.py --base-url http://localhost:8000
```

This generates `site/qgis/plugins.xml`, `site/index.html`, and any `.zip` packages under `site/qgis/zips/`.

## 4. Adding Blender (or other software) plugins later

The workflow publishes everything inside `site/` to GitHub Pages, with QGIS under `site/qgis/`. Later you can add a `site/blender/` build step (generating `index.json` via `blender --command extension server-generate`) alongside `qgis/` without changing any existing QGIS URLs.
